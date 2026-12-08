"""Runs hosted_build.py exactly as the GitHub workflow does (its own process,
its own throwaway REPODOCTOR_HOME), with GitHub, Netlify and the notes
download faked. Used by tests/test_hosted.py; not a test module itself.

Environment:
  REPODOCTOR_HOSTED   the setup key (as the workflow passes the secret)
  E2E_OUT             where the fake Netlify writes the deployed zip and the
                      fakes write call records
  E2E_STATE_FILE      sealed notes to serve at the setup key's state URL
                      (absent = the notes site answers 404)
  E2E_MODE            "", "auth_fail", "github_down", "site_gone", "crash_scan",
                      "notes_drop" (the notes download breaks mid-read)
"""

import datetime
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

OUT = os.environ["E2E_OUT"]
MODE = os.environ.get("E2E_MODE", "")
NOW = datetime.datetime.now(datetime.timezone.utc)


def ts(hours=0, days=0):
    return (NOW - datetime.timedelta(hours=hours, days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


SESSION = "https://claude.ai/code/session_01AbCdEfGhIjKlMnOpQrStUv"
REPOS = [
    # (name, private, pushed days ago, has feature branch)
    ("zebra-secret-app", True, 0, True),
    ("yak-quiet-tool", False, 200, False),
    ("xenops-archive", False, 1, False),
]


def raw_repo(name, private, days):
    return {"owner": {"login": "octo"}, "name": name, "full_name": f"octo/{name}", "default_branch": "main",
            "private": private, "archived": name == "xenops-archive", "fork": False,
            "html_url": f"https://github.com/octo/{name}", "description": f"{name} DESCRIPTION",
            "created_at": ts(days=400), "updated_at": ts(days=days), "pushed_at": ts(days=days, hours=1)}


def commit(sha, msg, hours):
    return {"sha": sha, "html_url": "", "parents": [{}],
            "commit": {"message": msg, "author": {"name": "c", "date": ts(hours=hours)},
                       "committer": {"date": ts(hours=hours)}}}


class FakeGitHub:
    def __init__(self, pat):
        self.pat = pat

    def verify_token(self):
        if MODE == "auth_fail":
            self.last_verify_status = 401
            return None
        if MODE == "github_down":
            self.last_verify_status = 503
            return None
        return {"login": "octo", "_scopes": "repo, read:org"}

    def get_repos(self):
        return [raw_repo(n, p, d) for n, p, d, _ in REPOS]

    def _feature(self, name):
        return any(n == name and f for n, _, _, f in REPOS)

    def get_branches(self, owner, name, strict=False):
        if MODE == "crash_scan":
            raise RuntimeError("SECRET-REPO-NAME-IN-ERROR zebra-secret-app")
        out = [{"name": "main", "commit": {"sha": "m1"}}]
        if self._feature(name):
            out.append({"name": "claude/zebra-feature", "commit": {"sha": "f1"}})
        return out

    def check_required_files(self, owner, name, ref=None, strict=False):
        files = {"CLAUDE.md": True, "PROJECT_STATUS.md": True, "SESSION_NOTES.md": True,
                 "PRODUCT_SPEC.md": False, "README.md": True}
        return files, {k: k for k, v in files.items() if v}

    def get_language_bytes(self, owner, name):
        return {"Python": 12000}

    def get_last_commit_date(self, owner, name, ref=None):
        return ts(hours=3)

    def get_last_commit_for_path(self, owner, name, path, ref=None):
        return ts(hours=3)

    def get_pulls(self, owner, name, state="open", sort=None, direction=None, max_pages=None):
        if not self._feature(name) or state == "closed":
            return []
        return [{"number": 7, "title": "ZEBRA PR TITLE add the thing", "state": "open", "draft": False,
                 "html_url": f"https://github.com/octo/{name}/pull/7", "created_at": ts(hours=5),
                 "updated_at": ts(hours=2), "merged_at": None, "closed_at": None,
                 "base": {"ref": "main"}, "head": {"ref": "claude/zebra-feature", "sha": "f1"},
                 "body": f"Made in {SESSION}"}]

    def compare_branches(self, owner, name, base, head):
        return {"ahead_by": 2, "behind_by": 0, "status": "ahead",
                "commits": [commit("f1", f"ZEBRA COMMIT wire it up\n\nClaude-Session: {SESSION}", 2)]}

    def get_pull_commits(self, owner, name, number, max_pages=3):
        return [commit("f1", f"ZEBRA COMMIT wire it up\n\nClaude-Session: {SESSION}", 2)]

    def get_commits_since(self, owner, name, since_iso, ref=None, max_pages=3, until_iso=None):
        return [commit("m1", "ZEBRA MAIN COMMIT ship it", 4)] if self._feature(name) else []

    def get_commits_range(self, owner, name, since_iso, ref=None, until_iso=None, max_pages=50):
        return ([commit("m1", "ZEBRA MAIN COMMIT ship it", 4)] if self._feature(name) else []), False

    def get_merged_pulls_since(self, owner, name, since_iso, max_pages=10):
        return [], False, ""

    def get_file_content(self, owner, name, path, ref=None):
        if path.endswith("PROJECT_STATUS.md"):
            return "# Status\n\nZEBRA STATUS TEXT: halfway there.\n\n## Next\n- finish it\n"
        if path.endswith("SESSION_NOTES.md"):
            return "# Notes\n\n## Session 3\nZEBRA NOTES TEXT: did the thing.\n"
        if path.endswith("README.md"):
            return "# Readme\n"
        return None


class FakeNetlify:
    def __init__(self, token, session=None, log_event=None):
        self.token = token

    def deploy_zip(self, site_id, zip_bytes):
        import netlify_publish as nf
        if MODE == "site_gone":
            raise nf.NetlifyError("SECRET netlify text site-abc gone", status=404, kind="site_gone")
        with open(os.path.join(OUT, "deployed.zip"), "wb") as f:
            f.write(zip_bytes)
        with open(os.path.join(OUT, "deploy.json"), "w") as f:
            json.dump({"site_id": site_id, "token": self.token}, f)
        return {"deploy_id": "dep-1", "state": "ready", "url": "https://x.netlify.app", "elapsed_s": 1.0}


class FakeResp:
    def __init__(self, status, body=b""):
        self.status_code = status
        self._body = body

    def iter_content(self, n):
        if MODE == "notes_drop":
            import requests
            yield self._body[:10]
            raise requests.exceptions.ChunkedEncodingError("connection broken mid-download")
        for i in range(0, len(self._body), n):
            yield self._body[i:i + n]


def fake_get(url, **kw):
    path = os.environ.get("E2E_STATE_FILE", "")
    with open(os.path.join(OUT, "state_url.txt"), "w") as f:
        f.write(url)
    if path and os.path.exists(path):
        with open(path, "rb") as f:
            return FakeResp(200, f.read())
    return FakeResp(404)


def install():
    import github_client
    import netlify_publish
    import requests
    github_client.GitHubClient = FakeGitHub
    netlify_publish.NetlifyClient = FakeNetlify
    requests.get = fake_get  # hosted.fetch_state's download (nothing else uses bare requests.get here)


if __name__ == "__main__":
    install()
    import hosted_build
    sys.exit(hosted_build.main(sys.argv[1:]))
