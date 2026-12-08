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
        self.run_artifacts = {}        # run id -> that run's artifacts
        self.artifact_zip = b""
        self.tokens = []
        self.env_status = 200          # PUT /environments/hosted-site
        self.env_id = 42
        self.branch_policies = []
        # When each scope's REPODOCTOR_HOSTED secret was last saved: None
        # (not there), "now" (saved just now) or a timestamp.
        self.secret_at = {"environment": "now", "repo": None}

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
        if method == "GET" and path.startswith("/actions/runs/") and path.endswith("/artifacts"):
            run_id = int(path.split("/")[3])
            return Resp(200, {"artifacts": self.run_artifacts.get(run_id, [])})
        if method == "PUT" and path == "/environments/hosted-site":
            return Resp(self.env_status, {"id": self.env_id, "name": "hosted-site"})
        if path == "/environments/hosted-site/deployment-branch-policies":
            if method == "GET":
                return Resp(200, {"branch_policies": [{"name": n} for n in self.branch_policies]})
            self.branch_policies.append(kw["json"]["name"])
            return Resp(200, {"name": kw["json"]["name"]})
        for scope, secret_path in (("environment", "/environments/hosted-site/secrets/REPODOCTOR_HOSTED"),
                                   ("repo", "/actions/secrets/REPODOCTOR_HOSTED")):
            if method == "GET" and path == secret_path:
                at = self.secret_at.get(scope)
                if at is None:
                    return Resp(404, {})
                if at == "now":
                    at = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                return Resp(200, {"name": "REPODOCTOR_HOSTED", "updated_at": at})
        return Resp(404, {})

    def get(self, url, **kw):
        self.calls.append(("GET", url, None))
        return Resp(200, None, self.artifact_zip)

    def log_zip(self, text: bytes, passphrase: str = PASSPHRASE) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("log.bin", hosted.seal(text, passphrase))
        return buf.getvalue()


def artifact(run_id: int, expired: bool = False) -> dict:
    return {"name": "hosted-log", "expired": expired, "size_in_bytes": 10, "created_at": "2026-12-06T10:05:00Z",
            "archive_download_url": f"https://api.github.com/repos/{REPO}/actions/artifacts/{run_id}5/zip",
            "workflow_run": {"id": run_id}}


def run(run_id: int, number: int, conclusion: str = "success", status: str = "completed",
        event: str = "schedule") -> dict:
    return {"id": run_id, "run_number": number, "status": status, "conclusion": conclusion, "event": event,
            "created_at": "2026-12-06T10:00:00Z", "html_url": f"https://github.com/{REPO}/actions/runs/{run_id}"}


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
        html = r.get_data(as_text=True)
        self.assertIn("one last step", html)
        # The key goes into the hosted-site environment, which only the
        # default branch can read; the page links straight to it.
        self.assertIn(("PUT", "/environments/hosted-site",
                       {"deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True}}),
                      self.gh.calls)
        self.assertIn(("POST", "/environments/hosted-site/deployment-branch-policies",
                       {"name": "main", "type": "branch"}), self.gh.calls)
        self.assertIn("https://github.com/tester/repodoctor2/settings/environments/42/edit", html)
        self.assertIn("Add environment secret", html)
        self.assertNotIn("/settings/secrets/actions/new", html)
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
        self.assertEqual((hs["secret_target"], hs["env_id"], hs["branch"]), ("environment", 42, "main"))
        self.assertTrue(hs["key_changed_at"])
        on_disk = json.dumps(hs) + open(os.path.join(models.USER_DATA_DIR, "hosted.json")).read()
        for secret in (GH_PAT, TOKEN, PASSPHRASE):
            self.assertNotIn(secret, on_disk)
        log = open(os.path.join(models.DATA_DIR, "logs", "hosted.log")).read()
        self.assertIn('"turn_on"', log)
        for secret in (GH_PAT, TOKEN, PASSPHRASE):
            self.assertNotIn(secret, log)

        # Never no-referrer on an app page: the browser would post its forms
        # (RUN NOW on this page) as Origin "null", and the guard refuses those.
        src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py")).read()
        self.assertNotIn('headers["Referrer-Policy"] = "no-referrer"', src)
        r2 = self.client.post("/hosted/run", headers={"Origin": "null"})
        self.assertEqual(r2.status_code, 403)
        r2 = self.client.post("/hosted/run", headers={"Origin": "http://localhost"})
        self.assertEqual(r2.status_code, 302)
        self.flashes()

        # Turning on again reuses the notes site, the environment's branch
        # rule, and (same key) when the key was first shown.
        FakeNetlify.calls, self.gh.calls = [], []
        self.assertEqual(self.turn_on().status_code, 200)
        self.assertNotIn(("create_site",), FakeNetlify.calls)
        self.assertIn(("get_site", "site-123"), FakeNetlify.calls)
        self.assertFalse([c for c in self.gh.calls if c[0] == "POST" and "branch-policies" in c[1]])
        self.assertEqual(hosted.get_settings()["key_changed_at"], hs["key_changed_at"])

    def test_turn_on_falls_back_to_a_repository_secret(self):
        # e.g. a private repo on a free plan: GitHub won't make environments.
        self.gh.env_status = 403
        r = self.turn_on()
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        self.assertIn("https://github.com/tester/repodoctor2/settings/secrets/actions/new", html)
        self.assertNotIn("Add environment secret", html)
        hs = hosted.get_settings()
        self.assertEqual(hs["secret_target"], "repo")
        self.assertNotIn("env_id", hs)
        # The warning shows on the key page itself (it's not a redirect).
        warn = html[html.index('<div class="flash flash-warning">'):]
        self.assertIn("repository secret instead", warn[:warn.index("</div>")])
        self.assertEqual(self.flashes(), [])
        # RUN NOW finds it there.
        self.gh.secret_at = {"environment": None, "repo": "now"}
        self.client.post("/hosted/run")
        (cat, msg), = self.flashes()
        self.assertEqual(cat, "success")
        self.assertEqual(hosted.get_settings()["secret"]["scope"], "repo")
        html = self.client.get("/settings").get_data(as_text=True)
        self.assertIn("GitHub has your setup key", html)
        self.assertIn("as a repository secret", html)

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
        # RUN NOW always re-sends the notes (the one way to repair a copy
        # that went missing on Netlify), even unchanged.
        self.assertEqual(len(self.notes_deploys("site-123")), 1)
        models.save_groups({"Church": ["yak"]})
        self.client.post("/hosted/run")
        self.flashes()
        self.assertEqual(len(self.notes_deploys("site-123")), 2)
        self.assertEqual(self.open_notes(FakeNetlify.deployed[-1])["files"]["groups"], {"Church": ["yak"]})
        self.assertTrue(hosted.get_settings()["last_run_requested_at"])
        # The scan's background sync still skips unchanged notes.
        FakeNetlify.calls = []
        self.assertIsNone(self.m._hosted_sync_notes("scan"))
        self.assertEqual(self.notes_deploys("site-123"), [])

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

    def test_run_now_refuses_when_the_key_changed(self):
        self.turn_on()
        self.flashes()
        self.m._snapshot_secrets = {"netlify_token": TOKEN, "passphrase": "violet harbor eleven candle"}
        self.gh.calls = []
        self.client.post("/hosted/run")
        (cat, msg), = self.flashes()
        self.assertEqual(cat, "error")
        self.assertIn("a run now would use the old one", msg)
        self.assertFalse([c for c in self.gh.calls if c[1].endswith("/dispatches")])

    def test_run_now_refuses_until_github_has_the_current_key(self):
        self.turn_on()
        self.flashes()
        # Not in GitHub at all.
        self.gh.secret_at = {"environment": None, "repo": None}
        self.gh.calls = []
        self.client.post("/hosted/run")
        (cat, msg), = self.flashes()
        self.assertEqual(cat, "error")
        self.assertIn("GitHub doesn't have your setup key yet", msg)
        self.assertFalse([c for c in self.gh.calls if c[1].endswith("/dispatches")])
        html = self.client.get("/settings").get_data(as_text=True)
        self.assertIn("GitHub doesn't have your setup key yet (checked", html)
        # Saved before this key was first shown: an older key.
        self.gh.secret_at = {"environment": "2026-01-01T00:00:00Z", "repo": None}
        self.client.post("/hosted/run")
        (cat, msg), = self.flashes()
        self.assertEqual(cat, "error")
        self.assertIn("GitHub still has an older setup key", msg)
        self.assertFalse([c for c in self.gh.calls if c[1].endswith("/dispatches")])
        html = self.client.get("/settings").get_data(as_text=True)
        self.assertIn("GitHub has an older setup key (saved", html)
        # Replaced on GitHub: RUN NOW goes, and the card says it's there.
        self.gh.secret_at = {"environment": "now", "repo": None}
        self.client.post("/hosted/run")
        (cat, msg), = self.flashes()
        self.assertEqual(cat, "success")
        self.assertTrue([c for c in self.gh.calls if c[1].endswith("/dispatches")])
        html = self.client.get("/settings").get_data(as_text=True)
        self.assertIn("GitHub has your setup key", html)
        self.assertIn("readable only by runs from your main branch", html)
        # GitHub couldn't be asked: carry on rather than block (the build
        # log says what went wrong if the key really is bad).
        self.gh.secret_at = {"environment": "now", "repo": None}
        with patch.object(hosted.Actions, "secret_info", side_effect=hosted.HostedError("x", status=500)):
            self.client.post("/hosted/run")
        (cat, msg), = self.flashes()
        self.assertEqual(cat, "success")
        log = open(os.path.join(models.DATA_DIR, "logs", "hosted.log")).read()
        self.assertIn('"secret_check_error"', log)

    def test_a_new_passphrase_pauses_github_until_it_has_the_new_key(self):
        self.turn_on()
        self.flashes()
        self.gh.secret_at = {"environment": "2026-01-01T00:00:00Z", "repo": None}  # GitHub has the old key
        new_pass = "violet harbor eleven candle"
        self.gh.calls = []
        r = self.client.post("/snapshot/setup", data={"netlify_token": "", "passphrase": new_pass,
                                                      "passphrase_confirm": new_pass, "password": PASSWORD})
        self.assertEqual(r.status_code, 302)
        msgs = self.flashes("snapshot-")
        self.assertTrue(any("rebuilds of your hosted site are paused" in m for _, m in msgs), msgs)
        self.assertIn(("PUT", "/actions/workflows/hosted-site.yml/disable", None), self.gh.calls)
        self.assertTrue(hosted.get_settings()["paused_for_key"])
        html = self.client.get("/settings").get_data(as_text=True)
        self.assertIn("GitHub's rebuilds are paused: your passphrase or site changed", html)
        # The "key changed" line isn't repeated on top of the paused one.
        self.assertNotIn("Your setup key changed since you put it in GitHub", html)
        # RUN NOW: the key changed, so nothing starts and nothing is re-enabled.
        self.gh.calls = []
        self.client.post("/hosted/run")
        self.assertIn("a run now would use the old one", self.flashes()[0][1])
        self.assertFalse([c for c in self.gh.calls if c[0] in ("PUT", "POST")])
        # TURN ON while paused shows the key but leaves the schedule paused.
        self.turn_on()
        self.flashes()
        self.assertNotIn(("PUT", "/actions/workflows/hosted-site.yml/enable", None), self.gh.calls)
        self.assertTrue(hosted.get_settings()["paused_for_key"])
        # The new key is shown; GitHub still has the old one: refused.
        r = self.client.post("/hosted/key", data={"password": PASSWORD})
        self.assertEqual(hosted.parse_setup_key(self.key_from(r))["passphrase"], new_pass)
        self.flashes()
        self.client.post("/hosted/run")
        self.assertIn("GitHub still has an older setup key", self.flashes()[0][1])
        self.assertFalse([c for c in self.gh.calls if c[1].endswith("/dispatches")])
        # Pasted into GitHub: RUN NOW turns the schedule back on and starts.
        self.gh.secret_at = {"environment": "now", "repo": None}
        self.gh.calls = []
        self.client.post("/hosted/run")
        (cat, msg), = self.flashes()
        self.assertEqual(cat, "success")
        seq = [(c[0], c[1].rsplit("/", 1)[-1]) for c in self.gh.calls]
        self.assertLess(seq.index(("PUT", "enable")), seq.index(("POST", "dispatches")))
        self.assertNotIn("paused_for_key", hosted.get_settings())
        html = self.client.get("/settings").get_data(as_text=True)
        self.assertNotIn("GitHub's rebuilds are paused", html)

    def test_a_recreated_phone_site_pauses_github_too(self):
        self.turn_on()
        self.flashes()
        models.save_snapshot_state({})
        self.gh.calls = []
        self.client.post("/snapshot/recreate")
        self.assertIn(("PUT", "/actions/workflows/hosted-site.yml/disable", None), self.gh.calls)
        self.assertTrue(hosted.get_settings()["paused_for_key"])
        # When GitHub won't pause, the owner is told how to do it by hand.
        hosted.update_settings(paused_for_key=None)
        models.save_snapshot_state({})
        self.gh.workflow_status = 200
        with patch.object(hosted.Actions, "disable", side_effect=hosted.HostedError("GitHub is down.", status=503)):
            self.client.post("/snapshot/recreate")
        msgs = self.flashes("snapshot-")
        self.assertTrue(any("couldn't pause GitHub's rebuilds" in m and "/actions/workflows/hosted-site.yml" in m
                            for _, m in msgs), msgs)
        self.assertNotIn("paused_for_key", hosted.get_settings())

    def test_check_records_runs(self):
        self.turn_on()
        self.gh.runs = [{"id": 2, "run_number": 12, "status": "completed", "conclusion": "failure",
                         "event": "schedule", "created_at": "2026-12-06T10:00:00Z",
                         "html_url": "https://github.com/tester/repodoctor2/actions/runs/2"},
                        {"id": 1, "run_number": 11, "status": "completed", "conclusion": "success",
                         "event": "workflow_dispatch", "created_at": "2026-12-06T08:00:00Z",
                         "html_url": "javascript:alert(1)"}]
        self.gh.run_artifacts = {1: [artifact(1)]}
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

    def test_check_spots_a_green_run_that_built_nothing(self):
        # With no REPODOCTOR_HOSTED secret, a scheduled run exits green
        # without building; only its missing build log gives it away.
        self.turn_on()
        self.flashes()
        self.gh.secret_at = {"environment": None, "repo": None}
        self.gh.runs = [run(3, 13)]
        self.client.post("/hosted/check")
        msgs = self.flashes()
        self.assertIn(("warning", "GitHub doesn't have your setup key yet, so its rebuilds build nothing. Open "
                       "Show the setup key again below, paste it into GitHub as REPODOCTOR_HOSTED, then RUN NOW."),
                      msgs)
        err = [m for c, m in msgs if c == "error"]
        self.assertEqual(len(err), 1)
        self.assertIn("(#13) finished without building anything", err[0])
        self.assertFalse([m for c, m in msgs if c == "success"])
        self.assertEqual(hosted.get_settings()["last_check"]["runs"][0]["label"], "Built nothing (no setup key)")
        html = self.client.get("/settings").get_data(as_text=True)
        self.assertIn("Built nothing (no setup key)", html)
        # Once the run leaves its log, it counts as built.
        self.gh.secret_at = {"environment": "now", "repo": None}
        self.gh.run_artifacts = {3: [artifact(3)]}
        self.client.post("/hosted/check")
        msgs = self.flashes()
        self.assertEqual([c for c, _ in msgs], ["success"])
        # A run still in progress isn't judged by its (not yet written) log.
        self.gh.runs = [run(4, 14, conclusion=None, status="in_progress")]
        self.gh.calls = []
        self.client.post("/hosted/check")
        self.assertFalse([c for c in self.gh.calls if "/actions/runs/" in c[1]])
        self.assertIn("is running now", self.flashes()[-1][1])

    def test_check_discards_its_result_if_turned_off_meanwhile(self):
        self.turn_on()
        self.flashes()
        self.gh.runs = [run(3, 13)]
        self.gh.run_artifacts = {3: [artifact(3)]}
        real_runs = hosted.Actions.runs

        def runs_then_turn_off(actions, n=5):
            out = real_runs(actions, n)
            hosted.clear_settings()  # TURN OFF lands while CHECK talks to GitHub
            return out
        with patch.object(hosted.Actions, "runs", runs_then_turn_off):
            self.client.post("/hosted/check")
        self.assertEqual(hosted.get_settings(), {})
        self.assertEqual(self.flashes(), [])

    def test_build_log_page(self):
        self.turn_on()
        r = self.client.get("/hosted/log", headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(r.status_code, 403)
        r = self.client.get("/hosted/log")
        self.assertEqual(r.status_code, 302)
        self.assertIn("GitHub hasn't finished a rebuild yet", self.flashes()[0][1])
        # The newest finished run (#21) left no log: say why, and never show
        # an older run's log in its place.
        self.gh.runs = [run(800, 22, conclusion=None, status="in_progress"), run(777, 21), run(700, 20)]
        self.gh.run_artifacts = {700: [artifact(700)]}
        self.gh.artifact_zip = self.gh.log_zip(b"OLD RUN LOG")
        r = self.client.get("/hosted/log")
        self.assertEqual(r.status_code, 302)
        (cat, msg), = self.flashes()
        self.assertEqual(cat, "error")
        self.assertIn("The latest rebuild (#21) stopped before writing a build log", msg)
        self.assertIn("https://github.com/tester/repodoctor2/actions/runs/777", msg)
        html = self.client.get("/settings").get_data(as_text=True)
        self.assertNotIn("OLD RUN LOG", html)
        # Expired.
        self.gh.run_artifacts = {777: [artifact(777, expired=True)]}
        self.client.get("/hosted/log")
        self.assertIn("has expired", self.flashes()[0][1])
        # Its own log.
        self.gh.run_artifacts = {777: [artifact(777)], 700: [artifact(700)]}
        self.gh.artifact_zip = self.gh.log_zip(b"Hosted build started\n<b>step</b> ok")
        r = self.client.get("/hosted/log")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        html = r.get_data(as_text=True)
        self.assertIn("Hosted build started", html)
        self.assertIn("&lt;b&gt;step&lt;/b&gt;", html)
        self.assertIn("(#21,", html)
        self.assertIn('href="https://github.com/tester/repodoctor2/actions/runs/777"', html)
        self.assertIn("COPY FOR CLAUDE CODE", html)
        self.assertIn(("GET", "https://api.github.com/repos/tester/repodoctor2/actions/artifacts/7775/zip", None),
                      self.gh.calls)
        # Written under an older passphrase.
        self.gh.artifact_zip = self.gh.log_zip(b"x", passphrase="an older passphrase entirely")
        self.client.get("/hosted/log")
        self.assertIn("didn't open with your current passphrase", self.flashes()[0][1])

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
