"""Hosted site: setup key, sealed notes and logs, notes sync, packet choice,
the Actions API wrapper, the new snapshot screens, and hosted_build.py run
end to end in its own process (as GitHub runs it) against fakes."""

import datetime
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import hosted
import models
import snapshot

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASS = "correct horse battery staple"
GH = "ghp_SECRETgithubTOKEN0123456789abcdef"
NT = "nfp_SECRETnetlifyTOKEN0123456789"
UTC = datetime.timezone.utc


def key(**over):
    args = dict(github_token=GH, netlify_token=NT, passphrase=PASS, site_id="site-123",
                site_url="https://abc.netlify.app", state_url="https://notes.netlify.app/state.bin",
                repo="octo/repodoctor2")
    args.update(over)
    return hosted.make_setup_key(**args)


# ----------------------------------------------------------------------
# Setup key
# ----------------------------------------------------------------------

class TestSetupKey(unittest.TestCase):

    def test_round_trip(self):
        k = key()
        self.assertTrue(k.startswith("rdh1."))
        cfg = hosted.parse_setup_key(k)
        self.assertEqual(cfg["github_token"], GH)
        self.assertEqual(cfg["netlify_token"], NT)
        self.assertEqual(cfg["passphrase"], PASS)
        self.assertEqual(cfg["repo"], "octo/repodoctor2")
        self.assertEqual(sorted(hosted.secret_values(cfg)), sorted([GH, NT, PASS]))
        # Pasted with a line break or spaces (GitHub's box, a phone): still fine.
        self.assertEqual(hosted.parse_setup_key("  " + k[:20] + "\n" + k[20:] + " \n")["site_id"], "site-123")

    def test_errors_never_quote_the_key(self):
        good = key()
        cases = ["", "hello", "rdh1.!!!notbase64", good[:30], "rdh1." + "e30",  # {} -> wrong version
                 good.replace("rdh1.", "rdh2.")]
        for raw in cases:
            with self.subTest(raw=raw[:12]):
                with self.assertRaises(ValueError) as cm:
                    hosted.parse_setup_key(raw)
                msg = str(cm.exception)
                self.assertNotIn(GH, msg)
                self.assertNotIn(PASS, msg)
                self.assertIn("REPODOCTOR_HOSTED" if raw.strip() else "empty", msg)

    def test_make_refuses_bad_fields(self):
        for over in ({"github_token": ""}, {"passphrase": " "}, {"site_url": "http://x"},
                     {"state_url": "javascript:alert(1)"}, {"repo": "not a repo"}):
            with self.subTest(over=over):
                with self.assertRaises(ValueError):
                    key(**over)

    def test_fingerprint(self):
        a, b = key(), key(passphrase=PASS + "!")
        self.assertEqual(hosted.key_fingerprint(a), hosted.key_fingerprint(a))
        self.assertNotEqual(hosted.key_fingerprint(a), hosted.key_fingerprint(b))
        self.assertNotIn(PASS, hosted.key_fingerprint(a))

    def test_parse_repo(self):
        for raw, want in [("octo/repodoctor2", "octo/repodoctor2"),
                          ("https://github.com/octo/repodoctor2.git", "octo/repodoctor2"),
                          ("https://github.com/octo/repodoctor2/", "octo/repodoctor2"),
                          ("git@github.com:octo/repodoctor2.git", "octo/repodoctor2"),
                          ("https://gitlab.com/octo/x", ""), ("octo/../x", ""), ("", ""), ("a b/c", "")]:
            with self.subTest(raw=raw):
                self.assertEqual(hosted.parse_repo(raw), want)

    def test_detect_repo_falls_back_to_user(self):
        self.assertEqual(hosted.detect_repo(tempfile.mkdtemp(), "octo"), "octo/repodoctor2")
        self.assertEqual(hosted.detect_repo(tempfile.mkdtemp(), ""), "")


# ----------------------------------------------------------------------
# Sealed blobs
# ----------------------------------------------------------------------

class TestSeal(unittest.TestCase):

    def test_round_trip_fresh_salt_and_compression(self):
        raw = ("ZEBRA secret notes " * 2000).encode()
        a, b = hosted.seal(raw, PASS), hosted.seal(raw, PASS)
        self.assertNotEqual(a, b)
        self.assertNotIn(b"ZEBRA", a)
        self.assertLess(len(a), len(raw) // 5)  # compressed before encryption
        self.assertEqual(hosted.unseal(a, PASS), raw)

    def test_wrong_passphrase_tamper_and_junk(self):
        blob = hosted.seal(b"hello", PASS)
        with self.assertRaises(ValueError):
            hosted.unseal(blob, "wrong passphrase here")
        payload = json.loads(blob)
        payload["ct"] = payload["ct"][:-4] + ("AAAA" if not payload["ct"].endswith("AAAA") else "BBBB")
        with self.assertRaises(ValueError):
            hosted.unseal(json.dumps(payload).encode(), PASS)
        for junk in (b"", b"not json", b"{}", json.dumps({**payload, "fmt": "other"}).encode(), b"\xff\xfe"):
            with self.subTest(junk=junk[:10]):
                with self.assertRaises(ValueError):
                    hosted.unseal(junk, PASS)
        with self.assertRaises(ValueError):
            hosted.seal(b"x", "")

    def test_zip_bomb_is_refused(self):
        with patch.object(hosted, "MAX_UNSEALED_BYTES", 1000):
            blob = hosted.seal(b"\0" * 50_000, PASS)
            with self.assertRaises(ValueError):
                hosted.unseal(blob, PASS)


# ----------------------------------------------------------------------
# Notes sync (export on the Mac, import on the runner)
# ----------------------------------------------------------------------

class TestStateSync(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        names = list(hosted.STATE_JSON_FILES.values()) + ["PREFS_PATH", "TRACKERS_DIR", "_LEGACY_GROUPS_PATH"]
        self._saved = {n: getattr(models, n) for n in names}
        for n in names:
            setattr(models, n, os.path.join(self.tmp, "a", n.lower().strip("_")))
        os.makedirs(models.TRACKERS_DIR, exist_ok=True)

    def tearDown(self):
        for n, v in self._saved.items():
            setattr(models, n, v)

    def point_at(self, sub):
        for n in self._saved:
            setattr(models, n, os.path.join(self.tmp, sub, n.lower().strip("_")))
        os.makedirs(models.TRACKERS_DIR, exist_ok=True)

    def test_export_seal_open_import_round_trip(self):
        models.save_groups({"School": ["zebra"], "Church": []})
        models._save_json(models.SUMMARIES_PATH, {"zebra": {"what_it_does": "Zebra does things.",
                                                            "next_steps": ["Ship it"]}})
        models.update_preferences(lambda p: p.update(excluded_repos=["octo/hidden"], ai_model="x"))
        models.save_tracker("octo", "zebra", {"next_actions": [{"id": "A1", "priority": "P0", "title": "Fix"}]})
        state = hosted.export_state()
        self.assertEqual(state["v"], 1)
        blob = hosted.seal_state(state, PASS)
        self.assertNotIn(b"zebra", blob)
        files = hosted.state_site_files(blob)
        self.assertEqual(sorted(files), ["_headers", "robots.txt", "state.bin"])
        self.assertIn(b"no-store", files["_headers"])

        self.point_at("b")  # a fresh machine (the GitHub runner)
        self.assertEqual(models.get_groups(), {})
        got = hosted.import_state(hosted.open_state(blob, PASS))
        self.assertEqual(got["trackers"], 1)
        self.assertEqual(models.get_groups()["School"], ["zebra"])
        self.assertEqual(models.get_project_summaries()["zebra"]["next_steps"], ["Ship it"])
        self.assertEqual(models.get_preferences()["excluded_repos"], ["octo/hidden"])
        self.assertEqual(models.get_tracker("octo", "zebra")["next_actions"][0]["id"], "A1")

    def test_import_skips_bad_parts_and_refuses_other_versions(self):
        with self.assertRaises(ValueError):
            hosted.import_state({"v": 99})
        got = hosted.import_state({"v": 1, "files": {"groups": ["not", "a", "dict"], "trackers": {
            "no-slash": {}, "octo/ok": {"a": 1}, "octo/bad": "x"}, "prefs": {"excluded_repos": [1, "a"]}}})
        self.assertEqual(got["trackers"], 1)
        self.assertIn("groups", got["skipped"])
        self.assertEqual(models.get_preferences()["excluded_repos"], ["a"])


class FakeResp:
    def __init__(self, status, body=b""):
        self.status_code = status
        self._body = body

    def iter_content(self, n):
        for i in range(0, len(self._body), n):
            yield self._body[i:i + n]


class TestFetchState(unittest.TestCase):

    def test_outcomes(self):
        good = hosted.seal_state({"v": 1, "files": {}}, PASS)
        sess = type("S", (), {})()
        for status, body, kind in [(200, good, None), (404, b"", "missing"), (500, b"", "http"),
                                   (200, b"junk", "passphrase")]:
            sess.get = lambda url, **kw: FakeResp(status, body)
            with self.subTest(status=status, kind=kind):
                if kind is None:
                    self.assertEqual(hosted.fetch_state("https://n.netlify.app/state.bin", PASS, sess)["v"], 1)
                else:
                    with self.assertRaises(hosted.HostedError) as cm:
                        hosted.fetch_state("https://n.netlify.app/state.bin", PASS, sess)
                    self.assertEqual(cm.exception.kind, kind)
        with patch.object(hosted, "MAX_DOWNLOAD_BYTES", 10):
            sess.get = lambda url, **kw: FakeResp(200, good)
            with self.assertRaises(hosted.HostedError) as cm:
                hosted.fetch_state("https://n.netlify.app/state.bin", PASS, sess)
            self.assertEqual(cm.exception.kind, "too_large")


# ----------------------------------------------------------------------
# Which projects get a packet
# ----------------------------------------------------------------------

class TestPacketRepos(unittest.TestCase):

    def test_recent_live_newest_first_capped(self):
        now = datetime.datetime(2026, 12, 6, tzinfo=UTC)

        def r(name, days, **kw):
            return {"name": name, "pushed_at": (now - datetime.timedelta(days=days)).isoformat(), **kw}
        repos = [r("old", 90), r("new", 1), r("mid", 10), r("arch", 0, archived=True),
                 r("err", 0, error="boom"), {"name": "nodate"}, "junk"]
        picked, quiet = hosted.packet_repos(repos, now=now)
        self.assertEqual([x["name"] for x in picked], ["new", "mid"])
        self.assertEqual(quiet, 2)  # old + nodate (archived / failed rows never count)
        picked, quiet = hosted.packet_repos(repos, now=now, limit=1)
        self.assertEqual([x["name"] for x in picked], ["new"])
        self.assertEqual(quiet, 3)


# ----------------------------------------------------------------------
# Actions API
# ----------------------------------------------------------------------

class FakeSession:
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw.get("json")))
        for (m, suffix), resp in self.routes.items():
            if m == method and url.endswith(suffix):
                return resp(kw) if callable(resp) else resp
        return JsonResp(404, {})

    def get(self, url, **kw):
        return self.request("GET", url, **kw)


class JsonResp(FakeResp):
    def __init__(self, status, data, body=b""):
        super().__init__(status, body)
        self._data = data

    def json(self):
        return self._data


class TestActions(unittest.TestCase):

    def test_repo_required(self):
        with self.assertRaises(hosted.HostedError):
            hosted.Actions(FakeSession({}), "nope")

    def test_runs_dispatch_enable(self):
        run = {"id": 5, "run_number": 9, "status": "completed", "conclusion": "success", "event": "schedule",
               "created_at": "2026-12-06T10:00:00Z", "updated_at": "", "html_url": "https://github.com/x",
               "extra": "dropped"}
        s = FakeSession({("GET", "/runs"): JsonResp(200, {"workflow_runs": [run, "junk"]}),
                         ("POST", "/dispatches"): JsonResp(204, None),
                         ("PUT", "/enable"): JsonResp(204, None),
                         ("GET", "octo/repodoctor2"): JsonResp(200, {"default_branch": "trunk"})})
        a = hosted.Actions(s, "https://github.com/octo/repodoctor2.git")
        runs = a.runs()
        self.assertEqual(len(runs), 1)
        self.assertNotIn("extra", runs[0])
        self.assertEqual(hosted.describe_run(runs[0])["tone"], "good")
        self.assertEqual(a.default_branch(), "trunk")
        a.dispatch("trunk")
        a.enable()
        self.assertIn(("POST", "https://api.github.com/repos/octo/repodoctor2/actions/workflows/"
                               "hosted-site.yml/dispatches", {"ref": "trunk"}), s.calls)

    def test_error_messages(self):
        a = hosted.Actions(FakeSession({}), "octo/repodoctor2")
        with self.assertRaises(hosted.HostedError) as cm:
            a.workflow()
        self.assertIn("main branch", cm.exception.message)
        for status, needle in [(401, "rejected your token"), (403, "'repo' scope"), (422, "enabled"),
                               (500, "HTTP 500")]:
            a = hosted.Actions(FakeSession({("POST", "/dispatches"): JsonResp(status, {})}), "octo/r")
            with self.subTest(status=status):
                with self.assertRaises(hosted.HostedError) as cm:
                    a.dispatch("main")
                self.assertIn(needle, cm.exception.message)

    def test_describe_run(self):
        self.assertEqual(hosted.describe_run(None)["tone"], "none")
        self.assertEqual(hosted.describe_run({"status": "in_progress"})["label"], "Running now")
        self.assertEqual(hosted.describe_run({"status": "completed", "conclusion": "failure"})["tone"], "bad")
        self.assertEqual(hosted.describe_run({"status": "completed", "conclusion": "cancelled"})["tone"], "warn")

    def test_latest_log_round_trip_and_errors(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("log.bin", hosted.seal(b"build log ZEBRA", PASS))
        art = {"archive_download_url": "https://api.github.com/repos/octo/r/actions/artifacts/1/zip",
               "created_at": "2026-12-06T10:00:00Z", "expired": False, "size_in_bytes": 100,
               "workflow_run": {"id": 77}}
        old = {**art, "created_at": "2026-12-01T10:00:00Z", "archive_download_url": art["archive_download_url"] + "x"}
        s = FakeSession({("GET", "/actions/artifacts"): JsonResp(200, {"artifacts": [old, art]}),
                         ("GET", "/artifacts/1/zip"): JsonResp(200, None, buf.getvalue())})
        got = hosted.Actions(s, "octo/r").latest_log(PASS)
        self.assertEqual(got["text"], "build log ZEBRA")
        self.assertEqual(got["run_id"], 77)
        with self.assertRaises(hosted.HostedError) as cm:
            hosted.Actions(s, "octo/r").latest_log("another passphrase")
        self.assertEqual(cm.exception.kind, "passphrase")
        s2 = FakeSession({("GET", "/actions/artifacts"): JsonResp(200, {"artifacts": [{**art, "expired": True}]})})
        with self.assertRaises(hosted.HostedError) as cm:
            hosted.Actions(s2, "octo/r").latest_log(PASS)
        self.assertEqual(cm.exception.kind, "no_log")
        evil = {**art, "archive_download_url": "https://evil.example/zip"}
        s3 = FakeSession({("GET", "/actions/artifacts"): JsonResp(200, {"artifacts": [evil]})})
        with self.assertRaises(hosted.HostedError) as cm:
            hosted.Actions(s3, "octo/r").latest_log(PASS)
        self.assertEqual(cm.exception.kind, "url")


# ----------------------------------------------------------------------
# The new snapshot screens
# ----------------------------------------------------------------------

XSS = '<img src=x onerror=alert(1)>'
BAD_URL = "javascript:alert(1)"
SESSION = "https://claude.ai/code/session_01AbCdEfGhIjKlMnOpQrStUv"


def hosted_data():
    now = datetime.datetime(2026, 12, 6, 18, 0, tzinfo=UTC)
    pr = {"number": 7, "title": "PR " + XSS, "state": "open", "html_url": "https://github.com/o/zebra/pull/7"}
    packet = {
        "repo": {"owner": "o", "name": "zebra", "html_url": "https://github.com/o/zebra",
                 "description": "desc"},
        "full_name": "o/zebra", "category": "School", "groups": ["School"], "last_push": now.isoformat(),
        "languages": ["Python"], "docs_missing": ["PRODUCT_SPEC.md"],
        "summary": {"what_it_does": "Zebra summary."}, "blurb": "",
        "tracker_actions": [{"id": "A1", "priority": "p0", "title": "Fix " + XSS}],
        "planned_steps": ["Step one"],
        "inflight": [{"kind": "merge", "label": "READY TO MERGE", "branch": "claude/x", "topic": "T",
                      "text": "Merge it", "pr": pr, "session_url": SESSION}],
        "recent_sessions": [{"next_kind": "merge", "next_label": "MERGE TO MAIN", "topic": "Topic",
                             "branch": "claude/x", "last_activity_at": now.isoformat(), "commit_count": 2,
                             "session_url": "https://evil.example/session_x"}],
        "recent_label": "the last 14 days",
        "status_excerpt": "# Status " + XSS, "notes_excerpt": "## Notes", "status_source": "PROJECT_STATUS.md",
        "errors": [], "first_prompt": "Pick up claude/x " + XSS, "session_url": SESSION,
    }
    return {
        "built_at": now.isoformat(), "built_label": "Dec 06, 2026 12:00:00 PM CST", "built_by": "github",
        "left_off": {"label": "the last 14 days", "failed": ["o/broken"], "sessions": [
            {"owner": "o", "repo": "zebra", "branch": "claude/x", "is_default": False, "topic": "Old topic",
             "next_kind": "merge", "next_label": "MERGE TO MAIN", "next_text": "Merge " + XSS,
             "last_activity_at": (now - datetime.timedelta(days=2)).isoformat(), "commit_count": 3, "pr": pr,
             "recap": {"headline": "Headline " + XSS, "what_you_did": "Did", "whats_next": "Next"},
             "session_url": SESSION},
            {"owner": "o", "repo": "yak", "branch": "main", "is_default": True, "topic": "Main work",
             "next_kind": "review", "next_label": "CONFIRM LIVE", "next_text": "Confirm",
             "last_activity_at": now.isoformat(), "commit_count": 1, "pr": None, "recap": None,
             "session_url": BAD_URL}, "junk"]},
        "inflight_list": {"gathered_at": (now - datetime.timedelta(days=3)).isoformat(), "failed": [], "items": [
            {"owner": "o", "repo": "zebra", "kind": "stale", "label": "STALE", "branch": "old-branch",
             "topic": "Old", "text": "Stale", "pr": None, "branch_url": BAD_URL, "commits": [], "age_days": 30},
            {"owner": "o", "repo": "zebra", "kind": "merge", "label": "READY TO MERGE", "branch": "claude/x",
             "topic": "T", "text": "Merge", "pr": pr, "branch_url": "https://github.com/o/zebra/tree/claude/x",
             "commits": [{"summary": "Last " + XSS}], "age_days": 0, "session_url": SESSION}]},
        "projects": {"items": [{"packet": packet, "markdown": "# Resume: zebra " + XSS,
                                "one_liner": "Zebra does things."}, {"packet": {}}, "junk"],
                     "quiet": 4, "days": 60},
        "portfolio": [{"tag": "School", "rows": [{"name": "zebra", "full_name": "o/zebra", "grade": "A",
                                                  "tone": "good", "summary": "ok",
                                                  "html_url": "https://github.com/o/zebra"},
                                                 {"name": "yak", "full_name": "o/yak", "grade": "B"}]}],
        "status": {"trigger": "scheduled", "schedule": hosted.SCHEDULE_LABEL,
                   "actions_url": "https://github.com/o/repodoctor2/actions/workflows/hosted-site.yml",
                   "elapsed_ms": 12345, "phases": [{"name": "scan", "ms": 2000, "ok": True, "note": ""},
                                                   {"name": "publish", "ms": 10, "ok": False}],
                   "warnings": ["Built without your synced notes"], "counts": [{"label": "Repos", "n": 3}],
                   "log": "LOGLINE " + XSS},
    }


class TestHostedScreens(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.page = snapshot.render_body(hosted_data())
        cls.view = snapshot.build_view(hosted_data())

    def test_no_raw_markup_scripts_or_bad_links(self):
        self.assertNotIn(XSS, self.page)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", self.page)
        self.assertNotIn("<script", self.page)
        self.assertNotIn("javascript:", self.page)
        self.assertNotIn("evil.example", self.page)

    def test_every_screen_has_a_view_and_a_tab(self):
        for sid in ("sn-next", "sn-left", "sn-flight", "sn-review", "sn-changed", "sn-portfolio",
                    "sn-projects", "sn-status"):
            with self.subTest(sid=sid):
                self.assertRegex(self.page, rf'<section class="sn-section[^"]*" id="{sid}" data-view')
        tabs = re.findall(r'data-nav="([^"]+)"', self.page)
        self.assertEqual(tabs, ["sn-next", "sn-left", "sn-flight", "sn-review", "sn-changed",
                                "sn-portfolio", "sn-projects"])

    def test_left_off_newest_first_with_recap_and_packet_link(self):
        lo = self.view["left_off"]
        self.assertEqual([r["repo"] for r in lo["items"]], ["yak", "zebra"])
        zebra = lo["items"][1]
        self.assertEqual(zebra["headline"], "Headline " + XSS)
        self.assertTrue(zebra["packet"].startswith("pj-"))
        self.assertEqual(lo["items"][0]["session_url"], "")  # javascript: dropped
        self.assertEqual(lo["items"][0]["branch"], "")       # default branch not shown
        self.assertEqual(lo["failed"], ["o/broken"])

    def test_in_flight_grouped_in_decision_order(self):
        fl = self.view["inflight_list"]
        self.assertEqual([g["kind"] for g in fl["groups"]], ["merge", "stale"])
        self.assertEqual(fl["groups"][1]["chip"], "aged")
        self.assertEqual(fl["groups"][1]["items"][0]["branch_url"], "")
        self.assertEqual(fl["fresh"]["days"], 3)
        self.assertIn('id="sn-fl-merge"', self.page)

    def test_projects_and_packet(self):
        pj = self.view["projects"]
        self.assertEqual(len(pj["items"]), 1)  # the empty and junk entries are dropped
        x = pj["items"][0]
        self.assertEqual(x["id"], snapshot.packet_id("o/zebra"))
        self.assertRegex(x["id"], r"^pj-[0-9a-f]{12}$")
        self.assertEqual(x["one_liner"], "Zebra does things.")
        self.assertEqual(x["actions"][0]["priority"], "P0")
        self.assertEqual(x["sessions"][0]["session_url"], "")
        self.assertEqual(x["open_count"], 1)
        self.assertIn(f'href="#{x["id"]}"', self.page)
        self.assertIn(f'data-nav-parent="sn-projects"', self.page)
        self.assertIn("COPY PACKET", self.page)
        self.assertIn("4 quieter projects", self.page)
        # Portfolio rows link to the packet only when there is one.
        rows = self.view["portfolio"]["themes"][0]["rows"]
        self.assertEqual(rows[0]["packet"], x["id"])
        self.assertEqual(rows[1]["packet"], "")

    def test_status_view(self):
        st = self.view["status"]
        self.assertEqual(st["built_by"], "GitHub")
        self.assertEqual(st["elapsed"], 12.3)
        self.assertFalse(st["phases"][1]["ok"])
        self.assertTrue(st["log_copy"].startswith("RepoDoctor hosted site build log"))
        self.assertIn("REFRESH NOW ON GITHUB", self.page)
        self.assertIn("COPY FOR CLAUDE CODE", self.page)
        self.assertIn("Rebuilt automatically by GitHub", self.page)

    def test_long_log_keeps_the_end(self):
        data = hosted_data()
        data["status"]["log"] = "START " + "x" * (snapshot.STATUS_LOG_CHARS + 50) + " THE END"
        st = snapshot.build_view(data)["status"]
        self.assertTrue(st["log"].endswith("THE END"))
        self.assertNotIn("START", st["log"])

    def test_missing_screens_say_so_and_mac_footer(self):
        page = snapshot.render_body({"built_label": "x"})
        self.assertIn("Recent sessions weren't included", page)
        self.assertIn("Branches and PRs weren't read for this snapshot.", page)
        self.assertIn("Resume packets weren't included", page)
        self.assertIn("This copy was published from your Mac", page)
        self.assertIn("Published from RepoDoctor on your Mac.", page)

    def test_shell_routes_views(self):
        script = snapshot.SHELL_SCRIPT
        for needle in ("[data-view]", "data-nav-parent", "aria-current", "hashchange"):
            self.assertIn(needle, script)
        self.assertTrue(all(ord(c) < 128 for c in script))


# ----------------------------------------------------------------------
# hosted_build.py end to end, in its own process, as GitHub runs it
# ----------------------------------------------------------------------

class TestHostedBuildEndToEnd(unittest.TestCase):

    def run_build(self, mode="", state=True, setup_key=None, extra_args=(), trigger="schedule"):
        out = tempfile.mkdtemp()
        env = {k: v for k, v in os.environ.items() if k not in ("REPODOCTOR_HOME", "FLASK_SECRET_KEY")}
        env.update(E2E_OUT=out, E2E_MODE=mode, RD_TRIGGER=trigger, RD_LOG_OUT=os.path.join(out, "log"),
                   GITHUB_SHA="abcdef1234567")
        env["REPODOCTOR_HOSTED"] = key() if setup_key is None else setup_key
        if state:
            sf = os.path.join(out, "state.bin")
            with open(sf, "wb") as f:
                f.write(hosted.seal_state({"v": 1, "saved_at": "2026-12-06T00:00:00Z", "files": {
                    "groups": {"Zebras": ["zebra-secret-app"]},
                    "project_summaries": {"zebra-secret-app": {"what_it_does": "ZEBRA SUMMARY does it.",
                                                               "next_steps": ["ZEBRA PLANNED STEP"]}},
                    "trackers": {"octo/zebra-secret-app": {"next_actions": [
                        {"id": "A1", "priority": "P0", "title": "ZEBRA TRACKER ACTION", "status": "todo"}]}}}},
                    PASS))
            env["E2E_STATE_FILE"] = sf
        proc = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "hosted_e2e_runner.py"),
                               *extra_args], cwd=ROOT, env=env, capture_output=True, text=True, timeout=300)
        return proc, out

    def assert_public_output_is_clean(self, proc):
        public = proc.stdout + proc.stderr
        masked = re.sub(r"::add-mask::.*", "", public)
        for secret in (GH, NT, PASS, "zebra", "ZEBRA", "yak", "xenops", "octo/", "SECRET"):
            self.assertNotIn(secret, masked, f"{secret!r} leaked into the public log:\n{public}")

    def open_site(self, out):
        with zipfile.ZipFile(os.path.join(out, "deployed.zip")) as zf:
            files = {n: zf.read(n) for n in zf.namelist()}
        page = files["index.html"].decode()
        payload = json.loads(re.search(r'id="rd-payload">(.*?)</script>', page, re.S).group(1))
        return files, snapshot.decrypt(payload, PASS)

    def open_log(self, out):
        with open(os.path.join(out, "log", "log.bin"), "rb") as f:
            return hosted.unseal(f.read(), PASS).decode()

    def test_full_build_publishes_everything_and_keeps_the_log_private(self):
        proc, out = self.run_build()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assert_public_output_is_clean(proc)
        self.assertIn("Done in", proc.stdout)
        for value in (GH, NT, PASS):
            self.assertIn(f"::add-mask::{value}", proc.stdout)
        deploy = json.load(open(os.path.join(out, "deploy.json")))
        self.assertEqual(deploy, {"site_id": "site-123", "token": NT})
        self.assertEqual(open(os.path.join(out, "state_url.txt")).read(), "https://notes.netlify.app/state.bin")

        files, body = self.open_site(out)
        self.assertEqual(sorted(files), ["_headers", "index.html", "robots.txt"])
        self.assertNotIn(b"zebra", files["index.html"])
        # Every screen made it, with the synced notes applied.
        for needle in ("zebra-secret-app", "ZEBRA PR TITLE", "ZEBRA TRACKER ACTION", "ZEBRA PLANNED STEP",
                       "ZEBRA SUMMARY does it.", "ZEBRA STATUS TEXT", "ZEBRA NOTES TEXT", "Zebras",
                       "COPY PACKET", "OPEN SESSION", "Rebuilt automatically by GitHub", "Build log",
                       'id="sn-left"', 'id="sn-flight"', 'id="sn-projects"', 'id="sn-status"'):
            with self.subTest(needle=needle):
                self.assertIn(needle, body)
        self.assertIn(snapshot.packet_id("octo/zebra-secret-app"), body)
        # The quiet repo (200 days) gets no packet; the archived one is never counted.
        self.assertNotIn(snapshot.packet_id("octo/yak-quiet-tool"), body)
        self.assertIn("1 quieter project", body)

        log = self.open_log(out)
        self.assertIn("Hosted build started", log)
        self.assertIn("===== hosted.log =====", log)
        self.assertIn("state_imported", log)
        self.assertIn("published", log)
        for secret in (GH, NT, PASS):
            self.assertNotIn(secret, log)

    def test_without_synced_notes_it_still_builds_and_says_why(self):
        proc, out = self.run_build(state=False)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assert_public_output_is_clean(proc)
        self.assertIn("Built without your synced notes", proc.stdout)
        _, body = self.open_site(out)
        self.assertIn("Built without your synced notes", body)
        self.assertNotIn("ZEBRA TRACKER ACTION", body)

    def test_no_secret_is_a_quiet_no_op(self):
        proc, out = self.run_build(setup_key="")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("isn't set up", proc.stdout)
        self.assertFalse(os.path.exists(os.path.join(out, "deployed.zip")))
        # Started by hand (RUN NOW) without the secret: a failed run, so the
        # Mac's CHECK doesn't say "Succeeded" for a build that never happened.
        proc, out = self.run_build(setup_key="", trigger="workflow_dispatch")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("started by hand", proc.stdout)

    def test_damaged_secret_fails_without_echoing_it(self):
        proc, out = self.run_build(setup_key=key()[:40])
        self.assertEqual(proc.returncode, 1)
        self.assertIn("cut off or damaged", proc.stdout)
        self.assertNotIn(key()[:40], proc.stdout)

    def test_rejected_github_token(self):
        proc, out = self.run_build(mode="auth_fail")
        self.assertEqual(proc.returncode, 1)
        self.assert_public_output_is_clean(proc)
        self.assertIn("GitHub rejected the token", proc.stdout)
        self.assertFalse(os.path.exists(os.path.join(out, "deployed.zip")))
        self.assertIn("Build failed during github", self.open_log(out))

    def test_site_gone(self):
        proc, out = self.run_build(mode="site_gone")
        self.assertEqual(proc.returncode, 1)
        self.assert_public_output_is_clean(proc)
        self.assertIn("no longer exists", proc.stdout)

    def test_unexpected_crash_keeps_details_private(self):
        proc, out = self.run_build(mode="crash_scan")
        # One repo failing is that repo's error row, not a crash: every repo
        # raising still finishes, with every repo marked unreadable.
        self.assert_public_output_is_clean(proc)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("SECRET-REPO-NAME-IN-ERROR", self.open_log(out))

    def test_dry_run_writes_files(self):
        dest = tempfile.mkdtemp()
        proc, out = self.run_build(extra_args=("--dry-run", dest))
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(sorted(os.listdir(dest)), ["_headers", "index.html", "robots.txt"])
        self.assertFalse(os.path.exists(os.path.join(out, "deployed.zip")))


if __name__ == "__main__":
    unittest.main()
