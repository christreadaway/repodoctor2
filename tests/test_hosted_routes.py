"""Settings -> Hosted site on the Mac: TURN ON, the setup key page, RUN NOW,
CHECK, VIEW BUILD LOG, SHOW SETUP KEY, TURN OFF, the notes sync after a
publish or scan, and the phone snapshot's TAKE DOWN turning it off too.

Netlify and GitHub's Actions API are faked; the crypto, the notes export and
the setup key are real."""

import datetime
import io
import json
import os
import sys
import tempfile
import threading
import unittest
import zipfile
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import hosted
import models
import netlify_publish as nf
import security
from tests.test_snapshot_routes import FakeNetlify, PASSWORD, PASSPHRASE, TOKEN

GH_PAT = "ghp_SECRETpatVALUE0123456789abcdefABCD"
REPO = "tester/repodoctor2"


class Resp:
    def __init__(self, status, data=None, body=b""):
        self.status_code = status
        self._data = data
        self._body = body

    def json(self):
        return self._data

    def iter_content(self, n):
        for i in range(0, len(self._body), n):
            yield self._body[i:i + n]


class FakeGitHubActions:
    """GitHub's Actions API for one repo. Behavior set per test."""

    def __init__(self):
        self.calls = []
        self.workflow_status = 200
        self.workflow_state = "active"
        self.dispatch_status = 204
        self.default_branch = "main"
        self.runs = []
        self.artifacts = []
        self.artifact_zip = b""
        self.tokens = []

    def session(self, token):
        self.tokens.append(token)
        return self

    def request(self, method, url, **kw):
        path = url.split(f"/repos/{REPO}", 1)[-1]
        self.calls.append((method, path, kw.get("json")))
        if method == "GET" and path == "":
            return Resp(200, {"default_branch": self.default_branch})
        if method == "GET" and path.endswith("/actions/workflows/hosted-site.yml"):
            return Resp(self.workflow_status, {"id": 9, "state": self.workflow_state, "html_url": "https://github.com/x"})
        if method == "PUT" and path.endswith("/enable"):
            self.workflow_state = "active"
            return Resp(204)
        if method == "PUT" and path.endswith("/disable"):
            self.workflow_state = "disabled_manually"
            return Resp(204)
        if method == "POST" and path.endswith("/dispatches"):
            return Resp(self.dispatch_status, {})
        if method == "GET" and path.endswith("/runs"):
            return Resp(200, {"workflow_runs": self.runs})
        if method == "GET" and path == "/actions/artifacts":
            return Resp(200, {"artifacts": self.artifacts})
        return Resp(404, {})

    def get(self, url, **kw):
        self.calls.append(("GET", url, None))
        return Resp(200, None, self.artifact_zip)


class TestHostedRoutes(unittest.TestCase):

    def setUp(self):
        import app as app_mod
        self.m = app_mod
        app_mod.app.config["TESTING"] = True
        self.client = app_mod.app.test_client()
        with self.client.session_transaction() as s:
            s["authenticated"] = True
            s["github_user"] = "tester"
        self.tmp = tempfile.mkdtemp()
        self._sec = (security.CREDENTIALS_PATH, security.SNAPSHOT_SECRETS_PATH)
        security.CREDENTIALS_PATH = os.path.join(self.tmp, "credentials.enc")
        security.SNAPSHOT_SECRETS_PATH = os.path.join(self.tmp, "snapshot.enc")
        security.encrypt_credentials(PASSWORD, GH_PAT, "sk-ant-api03-" + "k" * 30)
        names = ("USER_DATA_DIR", "DATA_DIR", "SNAPSHOT_STATE_PATH", "SNAPSHOT_LOG_PATH", "INFLIGHT_PATH",
                 "GROUPS_PATH", "_LEGACY_GROUPS_PATH", "PREFS_PATH", "TRACKERS_DIR", "SUMMARIES_PATH",
                 "ACTIVITY_SUMMARIES_PATH", "ACTIVITY_LOG_PATH", "NEXTUP_LOG_PATH", "HEALTH_LOG_PATH",
                 "INFRA_HOMES_PATH", "SELECTOR_BLURBS_PATH", "BRIEFS_PATH", "SESSION_RECAPS_PATH",
                 "COMPONENTS_PATH")
        self._paths = {p: getattr(models, p) for p in names}
        for p in names:
            setattr(models, p, os.path.join(self.tmp, p.lower().strip("_")))
        os.makedirs(models.TRACKERS_DIR, exist_ok=True)
        self._orig = (app_mod._scan_results, app_mod._github_client, app_mod._credentials,
                      app_mod._snapshot_secrets, app_mod._activity_cache, app_mod._activity_ranges)
        app_mod._scan_results = None
        app_mod._github_client = None
        app_mod._credentials = {"github_pat": GH_PAT, "anthropic_key": "sk-ant-api03-" + "k" * 30}
        app_mod._snapshot_secrets = {"netlify_token": TOKEN, "passphrase": PASSPHRASE}
        security.encrypt_snapshot_secrets(PASSWORD, app_mod._snapshot_secrets)
        models.save_snapshot_state({"site_id": "phone-site", "url": "https://phone.netlify.app",
                                    "admin_url": "https://app.netlify.com/sites/phone"})
        FakeNetlify.calls, FakeNetlify.deployed, FakeNetlify.sites = [], [], {}
        FakeNetlify.verify_error = FakeNetlify.get_site_error = FakeNetlify.create_error = None
        FakeNetlify.deploy_error = FakeNetlify.delete_error = None
        FakeNetlify.delete_outcome, FakeNetlify.sites_made, FakeNetlify.hook = "deleted", 0, None
        FakeNetlify.revoked, FakeNetlify.create_no_url = set(), False
        self.gh = FakeGitHubActions()
        self.patchers = [patch.object(nf, "NetlifyClient", FakeNetlify),
                         patch.object(hosted, "github_session", self.gh.session),
                         patch.object(hosted, "detect_repo", lambda app_dir, user="": f"{user}/repodoctor2")]
        for p in self.patchers:
            p.start()

    def tearDown(self):
        for p in self.patchers:
            p.stop()
        (self.m._scan_results, self.m._github_client, self.m._credentials, self.m._snapshot_secrets,
         self.m._activity_cache, self.m._activity_ranges) = self._orig
        security.CREDENTIALS_PATH, security.SNAPSHOT_SECRETS_PATH = self._sec
        for p, v in self._paths.items():
            setattr(models, p, v)

    # --- helpers ------------------------------------------------------------

    def flashes(self, prefix="hosted-"):
        with self.client.session_transaction() as sess:
            out = list(sess.get("_flashes", []))
            sess.pop("_flashes", None)
        return [(c[len(prefix):], m) for c, m in out if c.startswith(prefix)]

    def turn_on(self, **over):
        data = {"password": PASSWORD, "repo": REPO}
        data.update(over)
        return self.client.post("/hosted/turn-on", data=data)

    def notes_deploys(self, site_id):
        return [c for c in FakeNetlify.calls if c[0] == "deploy_zip" and c[1] == site_id]

    def open_notes(self, zip_bytes):
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            self.assertEqual(sorted(zf.namelist()), ["_headers", "robots.txt", "state.bin"])
            return hosted.open_state(zf.read("state.bin"), PASSPHRASE)

    def key_from(self, resp):
        html = resp.get_data(as_text=True)
        start = html.index('id="hosted-key" value="') + len('id="hosted-key" value="')
        return html[start:html.index('"', start)]

    # --- Settings card ------------------------------------------------------

    def test_card_off_shows_steps_and_form_with_detected_repo(self):
        html = self.client.get("/settings").get_data(as_text=True)
        card = html[html.index('id="hosted"'):]
        self.assertIn("TURN ON", card)
        self.assertIn('value="tester/repodoctor2"', card)
        self.assertIn("REPODOCTOR_HOSTED", card)
        self.assertIn("hosted (hosted site", html)  # Debug log list names the new log

    def test_card_off_without_phone_snapshot_explains_first(self):
        self.m._snapshot_secrets = None
        security.delete_snapshot_secrets()
        html = self.client.get("/settings").get_data(as_text=True)
        card = html[html.index('id="hosted"'):]
        self.assertIn("Set up the phone snapshot above first", card)
        self.assertNotIn('action="/hosted/turn-on"', card)
        # Locked after a restart: says to unlock.
        security.encrypt_snapshot_secrets(PASSWORD, {"netlify_token": TOKEN, "passphrase": PASSPHRASE})
        html = self.client.get("/settings").get_data(as_text=True)
        self.assertIn("locked because the app restarted", html[html.index('id="hosted"'):])

    # --- TURN ON ------------------------------------------------------------

    def test_turn_on_refusals_change_nothing(self):
        cases = [
            (lambda: None, {"password": "wrong"}, "Wrong app password"),
            (lambda: setattr(self.gh, "workflow_status", 404), {}, "isn't on tester/repodoctor2's main branch"),
            (lambda: setattr(self.gh, "workflow_status", 401), {}, "rejected your token"),
            (lambda: setattr(FakeNetlify, "create_error", nf.NetlifyError("Netlify is down.", status=503)), {},
             "Netlify is down."),
            (lambda: setattr(self.m, "_snapshot_secrets", None), {}, "locked because the app restarted"),
            (lambda: setattr(self.m, "_credentials", None), {}, "Log out and back in"),
        ]
        for prep, over, needle in cases:
            with self.subTest(needle=needle):
                self.setUp_again()
                prep()
                r = self.turn_on(**over)
                self.assertEqual(r.status_code, 302)
                self.assertTrue(r.headers["Location"].endswith("/settings#hosted"))
                (cat, msg), = self.flashes()
                self.assertEqual(cat, "error")
                self.assertIn(needle, msg)
                self.assertEqual(hosted.get_settings(), {})
                self.assertNotIn(GH_PAT, msg)

    def setUp_again(self):
        self.tearDown()
        self.setUp()

    def test_turn_on_makes_notes_site_syncs_and_shows_the_key(self):
        models.save_tracker("tester", "zebra", {"next_actions": [{"id": "A1", "title": "ZEBRA", "status": "todo"}]})
        models.save_groups({"School": ["zebra"]})
        self.gh.workflow_state = "disabled_inactivity"
        r = self.turn_on()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        self.assertEqual(r.headers["Referrer-Policy"], "same-origin")
        # Never no-referrer on an app page: the browser would post its forms
        # (RUN NOW on this page) as Origin "null", and the guard refuses those.
        src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py")).read()
        self.assertNotIn('headers["Referrer-Policy"] = "no-referrer"', src)
        r2 = self.client.post("/hosted/run", headers={"Origin": "null"})
        self.assertEqual(r2.status_code, 403)
        r2 = self.client.post("/hosted/run", headers={"Origin": "http://localhost"})
        self.assertEqual(r2.status_code, 302)
        self.flashes()
        html = r.get_data(as_text=True)
        self.assertIn("one last step", html)
        self.assertIn("https://github.com/tester/repodoctor2/settings/secrets/actions/new", html)
        # The key holds exactly what GitHub needs.
        cfg = hosted.parse_setup_key(self.key_from(r))
        self.assertEqual(cfg["github_token"], GH_PAT)
        self.assertEqual(cfg["netlify_token"], TOKEN)
        self.assertEqual(cfg["passphrase"], PASSPHRASE)
        self.assertEqual(cfg["site_id"], "phone-site")
        self.assertEqual(cfg["site_url"], "https://phone.netlify.app")
        self.assertEqual(cfg["state_url"], "https://repodoctor-snapshot-abc123.netlify.app/state.bin")
        self.assertEqual(cfg["repo"], REPO)
        # The notes went to the NEW notes site, never the phone site, encrypted.
        self.assertIn(("create_site",), FakeNetlify.calls)
        self.assertEqual(len(self.notes_deploys("site-123")), 1)
        self.assertEqual(self.notes_deploys("phone-site"), [])
        blob = FakeNetlify.deployed[-1]
        self.assertNotIn(b"ZEBRA", blob)
        state = self.open_notes(blob)
        self.assertEqual(state["files"]["trackers"]["tester/zebra"]["next_actions"][0]["title"], "ZEBRA")
        self.assertEqual(state["files"]["groups"]["School"], ["zebra"])
        # GitHub's paused schedule was turned back on; the token went only to GitHub.
        self.assertIn(("PUT", "/actions/workflows/hosted-site.yml/enable", None), self.gh.calls)
        self.assertEqual(set(self.gh.tokens), {GH_PAT})
        hs = hosted.get_settings()
        self.assertTrue(hs["on"])
        self.assertEqual(hs["repo"], REPO)
        self.assertEqual(hs["key_fp"], hosted.key_fingerprint(self.key_from(r)))
        on_disk = json.dumps(hs) + open(os.path.join(models.USER_DATA_DIR, "hosted.json")).read()
        for secret in (GH_PAT, TOKEN, PASSPHRASE):
            self.assertNotIn(secret, on_disk)
        log = open(os.path.join(models.DATA_DIR, "logs", "hosted.log")).read()
        self.assertIn('"turn_on"', log)
        for secret in (GH_PAT, TOKEN, PASSPHRASE):
            self.assertNotIn(secret, log)

        # Turning on again reuses the notes site.
        FakeNetlify.calls = []
        self.assertEqual(self.turn_on().status_code, 200)
        self.assertNotIn(("create_site",), FakeNetlify.calls)
        self.assertIn(("get_site", "site-123"), FakeNetlify.calls)

    def test_turn_on_removes_a_notes_site_it_could_not_fill(self):
        FakeNetlify.deploy_error = nf.NetlifyError("Upload failed.", status=500)
        self.turn_on()
        (cat, msg), = self.flashes()
        self.assertEqual(cat, "error")
        self.assertIn("Upload failed.", msg)
        self.assertIn(("delete_site", "site-123", TOKEN), FakeNetlify.calls)
        self.assertEqual(hosted.get_settings(), {})

    def test_repo_from_the_form_is_validated(self):
        self.turn_on(repo="https://github.com/tester/repodoctor2.git")
        self.assertEqual(hosted.get_settings()["repo"], REPO)
        self.flashes()
        hosted.clear_settings()
        self.turn_on(repo="not a repo at all")
        (cat, msg), = self.flashes()
        self.assertIn("like yourname/repodoctor2", msg)

    # --- On: card, RUN NOW, CHECK, log, key ---------------------------------

    def test_card_on(self):
        self.turn_on()
        html = self.client.get("/settings").get_data(as_text=True)
        card = html[html.index('id="hosted"'):html.index("<!-- Credentials -->")]
        for needle in ("On. GitHub rebuilds it from", "RUN NOW", "CHECK", "VIEW BUILD LOG", "TURN OFF",
                       "Notes synced", "No rebuild checked yet", "SHOW SETUP KEY"):
            self.assertIn(needle, card)
        self.assertNotIn("setup key changed", card)
        self.assertNotIn(GH_PAT, html)
        # A new passphrase (or token) makes GitHub's copy of the key stale.
        self.m._snapshot_secrets = {"netlify_token": TOKEN, "passphrase": "violet harbor eleven candle"}
        html = self.client.get("/settings").get_data(as_text=True)
        self.assertIn("Your setup key changed since you put it in GitHub", html)

    def test_run_now_syncs_changed_notes_and_dispatches(self):
        self.turn_on()
        FakeNetlify.calls = []
        self.gh.calls = []
        self.client.post("/hosted/run")
        (cat, msg), = self.flashes()
        self.assertEqual(cat, "success")
        self.assertIn("3 to 5 minutes", msg)
        self.assertIn(("POST", "/actions/workflows/hosted-site.yml/dispatches", {"ref": "main"}), self.gh.calls)
        self.assertEqual(self.notes_deploys("site-123"), [])  # unchanged notes aren't re-sent
        models.save_groups({"Church": ["yak"]})
        self.client.post("/hosted/run")
        self.flashes()
        self.assertEqual(len(self.notes_deploys("site-123")), 1)
        self.assertEqual(self.open_notes(FakeNetlify.deployed[-1])["files"]["groups"], {"Church": ["yak"]})
        self.assertTrue(hosted.get_settings()["last_run_requested_at"])

    def test_run_now_turns_a_paused_schedule_back_on_and_reports_refusals(self):
        self.turn_on()
        self.gh.workflow_state = "disabled_inactivity"
        self.gh.calls = []
        self.client.post("/hosted/run")
        self.flashes()
        seq = [(c[0], c[1].rsplit("/", 1)[-1]) for c in self.gh.calls]
        self.assertLess(seq.index(("PUT", "enable")), seq.index(("POST", "dispatches")))
        self.gh.dispatch_status = 403
        self.client.post("/hosted/run")
        (cat, msg), = self.flashes()
        self.assertEqual(cat, "error")
        self.assertIn("'repo' scope", msg)

    def test_run_now_warns_when_the_key_changed(self):
        self.turn_on()
        self.m._snapshot_secrets = {"netlify_token": TOKEN, "passphrase": "violet harbor eleven candle"}
        self.client.post("/hosted/run")
        (cat, msg), = self.flashes()
        self.assertIn("this run uses the old one", msg)

    def test_check_records_runs(self):
        self.turn_on()
        self.gh.runs = [{"id": 2, "run_number": 12, "status": "completed", "conclusion": "failure",
                         "event": "schedule", "created_at": "2026-12-06T10:00:00Z",
                         "html_url": "https://github.com/tester/repodoctor2/actions/runs/2"},
                        {"id": 1, "run_number": 11, "status": "completed", "conclusion": "success",
                         "event": "workflow_dispatch", "created_at": "2026-12-06T08:00:00Z",
                         "html_url": "javascript:alert(1)"}]
        self.client.post("/hosted/check")
        (cat, msg), = self.flashes()
        self.assertEqual(cat, "error")
        self.assertIn("#12", msg)
        self.assertIn("VIEW BUILD LOG", msg)
        runs = hosted.get_settings()["last_check"]["runs"]
        self.assertEqual([r["label"] for r in runs], ["Failed", "Succeeded"])
        self.assertEqual(runs[1]["url"], "")
        self.assertEqual(runs[1]["trigger"], "by RUN NOW")
        html = self.client.get("/settings").get_data(as_text=True)
        self.assertIn("Latest rebuild #12", html)
        self.assertNotIn("javascript:", html)
        # Success, and a paused schedule.
        self.gh.runs = self.gh.runs[1:]
        self.gh.workflow_state = "disabled_inactivity"
        self.client.post("/hosted/check")
        cats = dict(self.flashes())
        self.assertIn("succeeded", cats["success"])
        self.assertIn("paused", cats["warning"])
        self.gh.runs = []
        self.client.post("/hosted/check")
        self.assertIn("hasn't run", self.flashes()[-1][1])

    def test_build_log_page(self):
        self.turn_on()
        r = self.client.get("/hosted/log", headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(r.status_code, 403)
        r = self.client.get("/hosted/log")
        self.assertEqual(r.status_code, 302)
        self.assertIn("no build log yet", self.flashes()[0][1])
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("log.bin", hosted.seal(b"Hosted build started\n<b>step</b> ok", PASSPHRASE))
        self.gh.artifact_zip = buf.getvalue()
        self.gh.artifacts = [{"archive_download_url": "https://api.github.com/repos/tester/repodoctor2/actions/"
                                                      "artifacts/5/zip", "created_at": "2026-12-06T10:00:00Z",
                              "expired": False, "size_in_bytes": 10, "workflow_run": {"id": 777}}]
        r = self.client.get("/hosted/log")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        html = r.get_data(as_text=True)
        self.assertIn("Hosted build started", html)
        self.assertIn("&lt;b&gt;step&lt;/b&gt;", html)
        self.assertIn("https://github.com/tester/repodoctor2/actions/runs/777", html)
        self.assertIn("COPY FOR CLAUDE CODE", html)

    def test_show_key_again_needs_the_password_and_resyncs_for_a_new_key(self):
        self.turn_on()
        r = self.client.post("/hosted/key", data={"password": "wrong"})
        self.assertEqual(r.status_code, 302)
        self.assertIn("Wrong app password", self.flashes()[0][1])
        new_pass = "violet harbor eleven candle"
        self.m._snapshot_secrets = {"netlify_token": TOKEN, "passphrase": new_pass}
        FakeNetlify.calls = []
        r = self.client.post("/hosted/key", data={"password": PASSWORD})
        self.assertEqual(r.status_code, 200)
        self.assertIn("Update secret", r.get_data(as_text=True))
        key = self.key_from(r)
        self.assertEqual(hosted.parse_setup_key(key)["passphrase"], new_pass)
        self.assertEqual(hosted.get_settings()["key_fp"], hosted.key_fingerprint(key))
        # The notes were re-sealed for the new passphrase, so GitHub can open them.
        self.assertEqual(len(self.notes_deploys("site-123")), 1)
        with zipfile.ZipFile(io.BytesIO(FakeNetlify.deployed[-1])) as zf:
            hosted.open_state(zf.read("state.bin"), new_pass)
        html = self.client.get("/settings").get_data(as_text=True)
        self.assertNotIn("Your setup key changed", html)

    # --- TURN OFF -----------------------------------------------------------

    def test_turn_off(self):
        self.turn_on()
        self.flashes()
        r = self.client.post("/hosted/turn-off", data={})
        self.assertIn("nothing was changed", self.flashes()[0][1])
        self.assertTrue(hosted.get_settings()["on"])
        r = self.client.post("/hosted/turn-off", data={"reset_token": self.m._RESET_TOKEN})
        self.assertEqual(r.status_code, 302)
        msgs = self.flashes()
        self.assertEqual(msgs[0][0], "success")
        self.assertTrue(any("delete the REPODOCTOR_HOSTED secret" in m and
                            "https://github.com/tester/repodoctor2/settings/secrets/actions" in m for _, m in msgs))
        self.assertIn(("PUT", "/actions/workflows/hosted-site.yml/disable", None), self.gh.calls)
        self.assertIn(("delete_site", "site-123", TOKEN), FakeNetlify.calls)
        self.assertNotIn(("delete_site", "phone-site", TOKEN), FakeNetlify.calls)  # the phone site stays
        self.assertEqual(hosted.get_settings(), {})
        self.client.post("/hosted/turn-off", data={"reset_token": self.m._RESET_TOKEN})
        self.assertIn("already off", self.flashes()[0][1])

    def test_turn_off_while_locked_waits_for_unlock(self):
        self.turn_on()
        self.flashes()
        self.m._snapshot_secrets = None
        self.client.post("/hosted/turn-off", data={"reset_token": self.m._RESET_TOKEN})
        (cat, msg), = self.flashes()
        self.assertEqual(cat, "error")
        self.assertIn("Unlock the phone snapshot", msg)
        self.assertTrue(hosted.get_settings()["on"])

    # --- Hooks: publish, scan, snapshot TAKE DOWN ---------------------------

    def test_snapshot_takedown_turns_hosted_off_too(self):
        self.turn_on()
        self.flashes()
        self.client.post("/snapshot/takedown", data={"reset_token": self.m._RESET_TOKEN})
        msgs = self.flashes("snapshot-")
        self.assertTrue(any("hosted site is turned off too" in m for _, m in msgs), msgs)
        self.assertIn(("delete_site", "phone-site", TOKEN), FakeNetlify.calls)
        self.assertIn(("delete_site", "site-123", TOKEN), FakeNetlify.calls)
        self.assertIn(("PUT", "/actions/workflows/hosted-site.yml/disable", None), self.gh.calls)
        self.assertEqual(hosted.get_settings(), {})

    def test_mac_publish_syncs_notes_and_flags_a_stale_key(self):
        self.turn_on()
        self.flashes()
        models.save_groups({"Changed": ["x"]})
        FakeNetlify.calls = []
        self.m._hosted_after_publish()
        self.assertEqual(len(self.notes_deploys("site-123")), 1)
        self.assertEqual(self.flashes("snapshot-"), [])
        self.m._snapshot_secrets = {"netlify_token": TOKEN, "passphrase": "violet harbor eleven candle"}
        with self.m.app.test_request_context():
            self.m._hosted_after_publish()
            from flask import get_flashed_messages
            msgs = get_flashed_messages(with_categories=True)
        self.assertTrue(any("setup key changed" in m for _, m in msgs), msgs)

    def test_sync_failure_is_recorded_not_raised(self):
        self.turn_on()
        models.save_groups({"Changed": ["x"]})
        FakeNetlify.deploy_error = nf.NetlifyError("Netlify is down.", status=503)
        note = self.m._hosted_sync_notes("test")
        self.assertEqual(note[1], "warning")
        self.assertEqual(hosted.get_settings()["notes_error"], "Netlify is down.")
        FakeNetlify.deploy_error = nf.NetlifyError("gone", status=404, kind="site_gone")
        self.assertIn("TURN ON again", self.m._hosted_sync_notes("test")[0])
        FakeNetlify.deploy_error = None
        self.assertIsNone(self.m._hosted_sync_notes("test"))
        self.assertNotIn("notes_error", hosted.get_settings())

    def test_background_sync_after_scan(self):
        self.m._hosted_sync_in_background("scan")  # off: no thread
        self.assertFalse(any(t.name == "hosted-notes-sync" for t in threading.enumerate()))
        self.turn_on()
        models.save_groups({"Changed": ["x"]})
        FakeNetlify.calls = []
        self.m._hosted_sync_in_background("scan")
        for t in threading.enumerate():
            if t.name == "hosted-notes-sync":
                t.join(10)
        self.assertEqual(len(self.notes_deploys("site-123")), 1)

    def test_hosted_messages_render_inside_the_card_only(self):
        self.turn_on(password="wrong")
        html = self.client.get("/settings").get_data(as_text=True)
        self.assertEqual(html.count("Wrong app password. Nothing was changed."), 1)
        self.assertGreater(html.index("Wrong app password"), html.index('id="hosted"'))
        self.assertIn('<div class="flash flash-error">Wrong app password. Nothing was changed.</div>', html)


if __name__ == "__main__":
    unittest.main()
