"""
Hosted site: RepoDoctor's read-only copy on the web, kept fresh by GitHub.

The phone snapshot (snapshot.py + netlify_publish.py) is a passphrase-locked,
read-only copy of RepoDoctor on a Netlify site, published from the Mac. This
module lets GitHub Actions rebuild that same site on a schedule, with the Mac
switched off (hosted_build.py is the program the workflow runs):

  setup key    ONE string the owner pastes into the repodoctor2 repo as the
               Actions secret REPODOCTOR_HOSTED. It holds the GitHub token,
               the Netlify token, the passphrase and where to publish. Made on
               the Mac (Settings -> Hosted site), read by hosted_build.py.
  notes sync   the Mac's own notes (tags and groups, tracker files, cached AI
               summaries and recaps, excluded repos) are compressed, ENCRYPTED
               with the passphrase, and published as state.bin on a second,
               tiny Netlify site. The GitHub build downloads and decrypts it,
               so the hosted copy matches the Mac. The Mac is the only writer.
  Actions API  what the Mac uses to start a run, list recent runs, turn the
               schedule off, and fetch + decrypt the last run's build log.

Sealed blobs (state.bin, the build log) use the snapshot's crypto: PBKDF2-
SHA256 (600,000 iterations) from the passphrase, AES-256-GCM, fresh salt and
nonce each time, zlib-compressed first. Nothing here prints or logs a secret.
Every event goes to data/logs/hosted.log, one JSON object per line.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import io
import json
import logging
import os
import re
import subprocess
import time
import urllib.parse
import zipfile
import zlib

import requests
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import models
import snapshot

logger = logging.getLogger(__name__)

SECRET_NAME = "REPODOCTOR_HOSTED"
KEY_PREFIX = "rdh1."
WORKFLOW_FILE = "hosted-site.yml"
# The GitHub Environment the workflow's job runs in. RepoDoctor creates it
# limited to the default branch, and the setup key is stored as ITS secret,
# so only workflow runs from main can read the key (a pushed branch can't).
ENVIRONMENT = "hosted-site"
ARTIFACT_NAME = "hosted-log"
STATE_FILE = "state.bin"
LOG_FILE = "log.bin"
GITHUB_API = "https://api.github.com"
SCHEDULE_LABEL = ("GitHub rebuilds this copy about every two hours (GitHub sometimes runs a "
                  "scheduled build a little late).")

# Resume packets: the most recently pushed projects, up to this many.
PACKET_LIMIT = 20
PACKET_MAX_AGE_DAYS = 60

# Size guards: a sealed blob may not unpack past this (a corrupt or hostile
# file can't eat the runner's memory), and downloads are capped.
MAX_UNSEALED_BYTES = 60 * 1024 * 1024
MAX_DOWNLOAD_BYTES = 30 * 1024 * 1024
REQUEST_TIMEOUT = (10, 30)

STATE_VERSION = 1
SEAL_FORMAT = "zlib+aes-256-gcm"

# The notes the hosted copy needs, by models path attribute. Read at call
# time so REPODOCTOR_HOME (tests, the GitHub runner) re-roots them.
STATE_JSON_FILES = {
    "groups": "GROUPS_PATH",                       # tags, groups, categories
    "infra_homes": "INFRA_HOMES_PATH",
    "project_summaries": "SUMMARIES_PATH",         # one-liners, planned steps
    "selector_blurbs": "SELECTOR_BLURBS_PATH",
    "portfolio_summaries": "PORTFOLIO_SUMMARIES_PATH",  # Portfolio export summaries
    "briefs": "BRIEFS_PATH",
    "session_recaps": "SESSION_RECAPS_PATH",       # Left off recaps
    "activity_summaries": "ACTIVITY_SUMMARIES_PATH",  # "What we shipped"
    "components": "COMPONENTS_PATH",
    # Focus tasks and decisions, for the phone's read-only digest. Sealed with
    # the passphrase like every other note; the digest shows titles, counts
    # and dates only.
    "continuity": "CONTINUITY_PATH",
}
STATE_PREFS = ("excluded_repos", "ai_model")


class HostedError(Exception):
    """A plain-English problem the owner can act on."""

    def __init__(self, message: str, status: int | None = None, kind: str = ""):
        super().__init__(message)
        self.message = message
        self.status = status
        self.kind = kind


# ----------------------------------------------------------------------
# Logging (data/logs/hosted.log; never a secret)
# ----------------------------------------------------------------------

def _log_path() -> str:
    return os.path.join(models.DATA_DIR, "logs", "hosted.log")


def log_event(event: str, **fields) -> None:
    """Append one JSON line to data/logs/hosted.log. Never raises."""
    try:
        models._append_log_event(_log_path(), event, fields)
    except Exception as e:  # noqa: BLE001 - logging must never break a build
        logger.warning("hosted: log write failed: %s", e)


def tail_log(n: int = 100) -> list[dict]:
    try:
        return models._tail_log(_log_path(), n)
    except Exception as e:  # noqa: BLE001
        logger.warning("hosted: log read failed: %s", e)
        return []


# ----------------------------------------------------------------------
# Setup key (the one GitHub secret)
# ----------------------------------------------------------------------

_KEY_FIELDS = {"gh": "github_token", "nt": "netlify_token", "pp": "passphrase",
               "site": "site_id", "url": "site_url", "state": "state_url", "repo": "repo"}
_REPO_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}")


def parse_repo(value) -> str:
    """'owner/name' from 'owner/name', a github.com URL, or a git remote
    (https or ssh). "" when it isn't one."""
    text = str(value or "").strip()
    m = re.match(r"^(?:git@github\.com:|ssh://git@github\.com/|https://github\.com/)?"
                 r"([^/\s:]+/[^/\s]+?)(?:\.git)?/?$", text)
    if not m:
        return ""
    repo = m.group(1)
    return repo if _REPO_RE.fullmatch(repo) and ".." not in repo else ""


def detect_repo(app_dir: str, github_user: str = "") -> str:
    """The GitHub repo this copy of RepoDoctor was cloned from (where the
    workflow lives): git's origin remote, else <github_user>/repodoctor2."""
    try:
        out = subprocess.run(["git", "-C", app_dir, "remote", "get-url", "origin"],
                             capture_output=True, text=True, timeout=5)
        repo = parse_repo(out.stdout) if out.returncode == 0 else ""
        if repo:
            return repo
    except (OSError, subprocess.SubprocessError) as e:
        logger.info("hosted: no git origin (%s)", type(e).__name__)
    user = re.sub(r"[^A-Za-z0-9-]", "", github_user or "")
    return f"{user}/repodoctor2" if user else ""


def _https(value) -> bool:
    try:
        parts = urllib.parse.urlsplit(str(value or ""))
    except ValueError:
        return False
    return parts.scheme == "https" and bool(parts.hostname) and "@" not in parts.netloc


def make_setup_key(*, github_token: str, netlify_token: str, passphrase: str, site_id: str,
                   site_url: str, state_url: str, repo: str) -> str:
    cfg = {"github_token": github_token, "netlify_token": netlify_token, "passphrase": passphrase,
           "site_id": site_id, "site_url": site_url, "state_url": state_url, "repo": repo}
    _check_key_fields(cfg)
    body = {short: cfg[long] for short, long in _KEY_FIELDS.items()}
    body["v"] = 1
    raw = json.dumps(body, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return KEY_PREFIX + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _check_key_fields(cfg: dict) -> None:
    for name in ("github_token", "netlify_token", "passphrase", "site_id"):
        value = cfg.get(name)
        if not isinstance(value, str) or not value.strip() or len(value) > 4096:
            raise ValueError(f"The setup key is missing its {name.replace('_', ' ')}.")
    for name in ("site_url", "state_url"):
        if not _https(cfg.get(name)):
            raise ValueError(f"The setup key's {name.replace('_', ' ')} isn't an https link.")
    if not parse_repo(cfg.get("repo")):
        raise ValueError("The setup key doesn't name the GitHub repo.")


def parse_setup_key(raw) -> dict:
    """The setup key's fields, or ValueError with a plain message that never
    quotes the key."""
    text = re.sub(r"\s+", "", str(raw or ""))
    if not text:
        raise ValueError(f"The {SECRET_NAME} secret is empty.")
    if not text.startswith(KEY_PREFIX):
        raise ValueError(f"The {SECRET_NAME} secret isn't a RepoDoctor setup key. Copy it again from "
                         "Settings -> Hosted site on your Mac.")
    try:
        b64 = text[len(KEY_PREFIX):]
        body = json.loads(base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4)).decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise ValueError(f"The {SECRET_NAME} secret is cut off or damaged. Copy it again from "
                         "Settings -> Hosted site on your Mac.") from e
    if not isinstance(body, dict) or body.get("v") != 1:
        raise ValueError(f"The {SECRET_NAME} secret is from a different RepoDoctor version. Copy it "
                         "again from Settings -> Hosted site on your Mac.")
    cfg = {long: body.get(short) for short, long in _KEY_FIELDS.items()}
    _check_key_fields(cfg)
    cfg["repo"] = parse_repo(cfg["repo"])
    return cfg


def key_fingerprint(key: str) -> str:
    """Short, one-way tag of a setup key: tells "the key changed" without
    storing the key."""
    return hashlib.sha256(str(key or "").encode("utf-8")).hexdigest()[:16]


def secret_values(cfg: dict) -> list[str]:
    """Every secret inside a parsed key, for GitHub's ::add-mask:: (the whole
    key is masked by GitHub; the decoded parts are not, unless we say so)."""
    return [cfg[k] for k in ("github_token", "netlify_token", "passphrase") if cfg.get(k)]


# ----------------------------------------------------------------------
# Sealed blobs (state.bin, the build log)
# ----------------------------------------------------------------------

def seal(raw: bytes, passphrase: str) -> bytes:
    """Compress, then encrypt with the passphrase. Returns JSON bytes."""
    if not isinstance(raw, (bytes, bytearray)):
        raise TypeError("seal() takes bytes")
    snapshot._require_passphrase(passphrase)
    salt = os.urandom(snapshot.SALT_BYTES)
    iv = os.urandom(snapshot.NONCE_BYTES)
    key = snapshot._derive_key(passphrase, salt, snapshot.KDF_ITERATIONS)
    ct = AESGCM(key).encrypt(iv, zlib.compress(bytes(raw), 6), None)
    payload = {"v": snapshot.FORMAT_VERSION, "kdf": snapshot.KDF_NAME, "iter": snapshot.KDF_ITERATIONS,
               "salt": snapshot._b64(salt), "iv": snapshot._b64(iv), "ct": snapshot._b64(ct),
               "fmt": SEAL_FORMAT}
    return json.dumps(payload, separators=(",", ":")).encode("ascii")


def unseal(blob: bytes, passphrase: str) -> bytes:
    """Inverse of seal(). ValueError on a wrong passphrase, a damaged blob,
    or one that would unpack past MAX_UNSEALED_BYTES."""
    try:
        payload = json.loads(bytes(blob).decode("ascii"))
    except (ValueError, UnicodeDecodeError, TypeError) as e:
        raise ValueError("The file isn't a RepoDoctor sealed file.") from e
    if not isinstance(payload, dict) or payload.get("fmt") != SEAL_FORMAT:
        raise ValueError("The file isn't a RepoDoctor sealed file.")
    it, salt, iv, ct = snapshot.validate_payload({k: v for k, v in payload.items() if k != "fmt"})
    if not isinstance(passphrase, str) or not passphrase:
        raise ValueError("No passphrase.")
    key = snapshot._derive_key(passphrase, salt, it)
    try:
        packed = AESGCM(key).decrypt(iv, ct, None)
    except InvalidTag as e:
        raise ValueError("Wrong passphrase, or the file was changed.") from e
    d = zlib.decompressobj()
    out = d.decompress(packed, MAX_UNSEALED_BYTES)
    if d.unconsumed_tail or not d.eof:
        raise ValueError("The sealed file is too large or damaged.")
    return out


# ----------------------------------------------------------------------
# Notes sync (the Mac's state for the GitHub build)
# ----------------------------------------------------------------------

def export_state() -> dict:
    """Everything the hosted copy needs from the Mac's own files."""
    files: dict = {}
    for name, attr in STATE_JSON_FILES.items():
        data = models._load_json(getattr(models, attr))
        files[name] = data if isinstance(data, dict) else {}
    prefs = models.get_preferences()
    files["prefs"] = {k: prefs.get(k) for k in STATE_PREFS if k in prefs}
    files["trackers"] = models.list_trackers()
    return {"v": STATE_VERSION, "saved_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "files": files}


def import_state(state: dict) -> dict:
    """Write a synced state into this machine's data dir (the GitHub runner's
    throwaway one). Bad parts are skipped, never fatal. Returns counts for
    the log: {"files": n, "trackers": n, "skipped": [names]}."""
    if not isinstance(state, dict) or state.get("v") != STATE_VERSION:
        raise ValueError("The synced notes are from a different RepoDoctor version. Open Settings -> "
                         "Hosted site on your Mac and press RUN NOW to sync them again.")
    files = state.get("files") if isinstance(state.get("files"), dict) else {}
    written, skipped, trackers = 0, [], 0
    for name, attr in STATE_JSON_FILES.items():
        data = files.get(name)
        if isinstance(data, dict):
            os.makedirs(os.path.dirname(getattr(models, attr)), exist_ok=True)
            models._save_json(getattr(models, attr), data)
            written += 1
        elif data is not None:
            skipped.append(name)
    prefs = files.get("prefs")
    if isinstance(prefs, dict):
        def mutate(p):
            excluded = prefs.get("excluded_repos")
            if isinstance(excluded, list):
                p["excluded_repos"] = [x for x in excluded if isinstance(x, str)][:500]
            if isinstance(prefs.get("ai_model"), str):
                p["ai_model"] = prefs["ai_model"]
        models.update_preferences(mutate)
        written += 1
    for key, tracker in (files.get("trackers") or {}).items() if isinstance(files.get("trackers"), dict) else []:
        owner, _, repo = str(key).partition("/")
        if owner and repo and isinstance(tracker, dict):
            models.save_tracker(owner, repo, tracker)
            trackers += 1
        else:
            skipped.append("tracker")
    return {"files": written, "trackers": trackers, "skipped": skipped,
            "saved_at": state.get("saved_at") if isinstance(state.get("saved_at"), str) else ""}


def seal_state(state: dict, passphrase: str) -> bytes:
    return seal(json.dumps(state, separators=(",", ":")).encode("utf-8"), passphrase)


def open_state(blob: bytes, passphrase: str) -> dict:
    data = json.loads(unseal(blob, passphrase).decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("The synced notes are damaged.")
    return data


_STATE_HEADERS = (
    "/*\n"
    "  Content-Security-Policy: default-src 'none'; frame-ancestors 'none'\n"
    "  X-Robots-Tag: noindex, nofollow\n"
    "  Referrer-Policy: no-referrer\n"
    "  X-Content-Type-Options: nosniff\n"
    "  Cache-Control: no-store\n"
)


def state_site_files(blob: bytes) -> dict[str, bytes]:
    """The notes site: the sealed state and nothing readable."""
    return {STATE_FILE: bytes(blob), "robots.txt": snapshot.ROBOTS_TXT.encode("ascii"),
            "_headers": _STATE_HEADERS.encode("ascii")}


def state_url(site_url: str) -> str:
    return site_url.rstrip("/") + "/" + STATE_FILE


def notes_digest(state: dict) -> str:
    """A hash of the notes themselves (not when they were saved), so the
    Mac can skip re-uploading notes that haven't changed."""
    files = state.get("files") if isinstance(state, dict) else None
    raw = json.dumps(files or {}, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def publish_notes(client, site_id: str, passphrase: str, state: dict | None = None) -> dict:
    """Seal the Mac's notes and deploy them to the notes site. Returns
    {"bytes", "digest", "trackers"}. Raises netlify_publish.NetlifyError."""
    state = state if state is not None else export_state()
    blob = seal_state(state, passphrase)
    client.deploy_zip(site_id, snapshot.build_zip(state_site_files(blob)))
    files = state.get("files") or {}
    return {"bytes": len(blob), "digest": notes_digest(state), "trackers": len(files.get("trackers") or {})}


# ----------------------------------------------------------------------
# The Mac's record of the hosted site (user/hosted.json; no secrets)
# ----------------------------------------------------------------------

def _state_path() -> str:
    return os.path.join(models.USER_DATA_DIR, "hosted.json")


def get_settings() -> dict:
    data = models._load_json(_state_path())
    return data if isinstance(data, dict) else {}


def save_settings(data: dict) -> dict:
    os.makedirs(models.USER_DATA_DIR, exist_ok=True)
    models._save_json(_state_path(), data)
    return data


def update_settings(**changes) -> dict:
    """Merge `changes` into the saved record (a None value removes a key)."""
    data = get_settings()
    for k, v in changes.items():
        if v is None:
            data.pop(k, None)
        else:
            data[k] = v
    return save_settings(data)


def clear_settings() -> None:
    path = _state_path()
    if os.path.exists(path):
        os.remove(path)


def secrets_page_url(repo: str) -> str:
    """Where the owner adds the REPODOCTOR_HOSTED secret."""
    return f"https://github.com/{parse_repo(repo)}/settings/secrets/actions"


def new_secret_url(repo: str) -> str:
    return secrets_page_url(repo) + "/new"


def environment_url(repo: str, env_id) -> str:
    """The hosted-site environment's settings page (where its secret goes);
    the repo's environment list when the id isn't known."""
    base = f"https://github.com/{parse_repo(repo)}/settings/environments"
    if isinstance(env_id, int) and not isinstance(env_id, bool) and env_id > 0:
        return f"{base}/{env_id}/edit"
    return base


def _ts(value) -> datetime.datetime | None:
    try:
        t = datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)


# A key counts as in GitHub when the secret was saved after the key was
# shown, give or take this much clock difference between the Mac and GitHub.
CLOCK_SLACK = datetime.timedelta(seconds=60)


def secret_state(secret: dict | None, key_changed_at: str) -> str:
    """'ok', 'missing' (GitHub has no setup key), 'stale' (it was saved
    before the current key was first shown), or 'unknown'."""
    if secret is None:
        return "unknown"
    if not secret.get("scope"):
        return "missing"
    saved, changed = _ts(secret.get("updated_at")), _ts(key_changed_at)
    if saved and changed and saved < changed - CLOCK_SLACK:
        return "stale"
    return "ok"


def actions_url(repo: str) -> str:
    return f"https://github.com/{parse_repo(repo)}/actions/workflows/{WORKFLOW_FILE}"


def github_session(token: str) -> requests.Session:
    """A session for the Actions API on the owner's token. requests drops
    the Authorization header when GitHub redirects a download elsewhere."""
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                      "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "RepoDoctor"})
    return s


def fetch_state(url: str, passphrase: str, session=None) -> dict:
    """Download and open the notes. HostedError (plain message) when it
    can't be had; the build carries on without them."""
    sess = session or requests
    try:
        resp = sess.get(url, timeout=REQUEST_TIMEOUT, stream=True,
                        headers={"Cache-Control": "no-cache"})
    except requests.RequestException as e:
        raise HostedError(f"Couldn't download your synced notes ({type(e).__name__}).", kind="network") from e
    if resp.status_code == 404:
        raise HostedError("Your synced notes aren't online. Press RUN NOW in Settings -> Hosted site on your "
                          "Mac to sync them.", status=404, kind="missing")
    if resp.status_code != 200:
        raise HostedError(f"Couldn't download your synced notes (HTTP {resp.status_code}).",
                          status=resp.status_code, kind="http")
    try:
        blob = _read_capped(resp)
    except requests.RequestException as e:  # the connection dropped mid-download
        raise HostedError(f"Couldn't download your synced notes ({type(e).__name__}).", kind="network") from e
    try:
        return open_state(blob, passphrase)
    except ValueError as e:
        raise HostedError("Your synced notes didn't open with the passphrase in the setup key. If you "
                          "changed the passphrase, copy the new setup key into GitHub (Settings -> Hosted "
                          "site on your Mac).", kind="passphrase") from e


def _read_capped(resp) -> bytes:
    buf = io.BytesIO()
    for chunk in resp.iter_content(64 * 1024):
        buf.write(chunk)
        if buf.tell() > MAX_DOWNLOAD_BYTES:
            raise HostedError("The download is larger than RepoDoctor allows.", kind="too_large")
    return buf.getvalue()


# ----------------------------------------------------------------------
# Which projects get a Resume packet
# ----------------------------------------------------------------------

def _pushed(repo: dict) -> datetime.datetime | None:
    raw = repo.get("pushed_at") or repo.get("updated_at") or ""
    try:
        dt = datetime.datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=datetime.timezone.utc)


def packet_repos(repos: list[dict], now: datetime.datetime | None = None,
                 limit: int = PACKET_LIMIT,
                 max_age_days: int = PACKET_MAX_AGE_DAYS) -> tuple[list[dict], int, int]:
    """(repos to build a packet for, newest push first; how many were left
    out for being quiet, i.e. no push in max_age_days; how many recent ones
    were left out by the limit). Archived repos and failed scan rows never
    count."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    cutoff = now - datetime.timedelta(days=max_age_days)
    live = [r for r in repos if isinstance(r, dict) and not r.get("archived") and not r.get("error")]
    recent = [r for r in live if (_pushed(r) or cutoff) > cutoff]
    recent.sort(key=lambda r: _pushed(r) or cutoff, reverse=True)
    picked = recent[:limit]
    return picked, len(live) - len(recent), len(recent) - len(picked)


# ----------------------------------------------------------------------
# GitHub Actions API (the Mac's side)
# ----------------------------------------------------------------------

_RUN_KEYS = ("id", "run_number", "status", "conclusion", "event", "created_at", "updated_at",
             "html_url")


class Actions:
    """The few Actions endpoints the Settings card needs, on the owner's
    token (a classic token with the 'repo' scope covers all of them)."""

    def __init__(self, session: requests.Session, repo: str):
        if not parse_repo(repo):
            raise HostedError("RepoDoctor couldn't tell which GitHub repo holds the hosted-site workflow.",
                              kind="repo")
        self.session = session
        self.repo = parse_repo(repo)

    def _url(self, path: str) -> str:
        return f"{GITHUB_API}/repos/{self.repo}{path}"

    def _call(self, method: str, path: str, *, action: str, ok=(200,), **kw) -> requests.Response:
        t0 = time.monotonic()
        try:
            resp = self.session.request(method, self._url(path), timeout=REQUEST_TIMEOUT, **kw)
        except requests.RequestException as e:
            log_event("actions_error", action=action, error=type(e).__name__)
            raise HostedError(f"Couldn't reach GitHub to {action} ({type(e).__name__}). Check your internet "
                              "connection and try again.", kind="network") from e
        log_event("actions_call", action=action, status=resp.status_code,
                  elapsed_ms=int((time.monotonic() - t0) * 1000))
        if resp.status_code in ok:
            return resp
        raise self._error(resp, action)

    def _error(self, resp, action: str) -> HostedError:
        status = resp.status_code
        if status == 401:
            msg = ("GitHub rejected your token. Log out, then log back in with a working token "
                   "(Reset Credentials on the login page).")
        elif status == 404 and "workflow" in action:
            msg = (f"The hosted-site workflow isn't on {self.repo}'s main branch yet. Merge the branch that "
                   "adds .github/workflows/hosted-site.yml into main on GitHub, then try again.")
        elif status == 404:
            msg = (f"GitHub can't find {self.repo}, or your token can't see it. Your token needs the 'repo' "
                   "scope.")
        elif status == 403:
            msg = ("GitHub refused. Your token needs the 'repo' scope, and Actions must be allowed for "
                   f"{self.repo} (repo Settings -> Actions -> General).")
        elif status == 422:
            msg = ("GitHub refused to start the workflow. Make sure the workflow is enabled on the repo's "
                   "Actions tab.")
        else:
            msg = f"GitHub answered HTTP {status} when RepoDoctor tried to {action}. Try again in a minute."
        return HostedError(msg, status=status, kind="http")

    def default_branch(self) -> str:
        data = self._call("GET", "", action="read the repo").json()
        return str((data or {}).get("default_branch") or "main")

    def workflow(self) -> dict:
        """The workflow's id and state. HostedError (kind http, status 404)
        when it isn't on the default branch yet."""
        data = self._call("GET", f"/actions/workflows/{WORKFLOW_FILE}", action="find the workflow").json()
        return {"id": data.get("id"), "state": data.get("state", ""), "html_url": data.get("html_url", "")}

    def enable(self) -> None:
        self._call("PUT", f"/actions/workflows/{WORKFLOW_FILE}/enable", action="turn on the workflow",
                   ok=(204, 200))

    def disable(self) -> None:
        self._call("PUT", f"/actions/workflows/{WORKFLOW_FILE}/disable", action="turn off the workflow",
                   ok=(204, 200))

    def dispatch(self, ref: str) -> None:
        self._call("POST", f"/actions/workflows/{WORKFLOW_FILE}/dispatches", action="start the workflow",
                   ok=(204, 200), json={"ref": ref})

    def ensure_environment(self, branch: str) -> dict:
        """Create (or update) the hosted-site environment so only `branch`
        (the default branch) can deploy from it, i.e. read its secret.
        Returns {"id"}. HostedError when GitHub refuses (then the caller
        falls back to a repository secret)."""
        data = self._call("PUT", f"/environments/{ENVIRONMENT}", action="set up the hosted-site environment",
                          json={"deployment_branch_policy": {"protected_branches": False,
                                                             "custom_branch_policies": True}}).json() or {}
        have = self._call("GET", f"/environments/{ENVIRONMENT}/deployment-branch-policies",
                          action="read the environment's branch rule", params={"per_page": 100}).json() or {}
        names = {p.get("name") for p in have.get("branch_policies") or [] if isinstance(p, dict)}
        if branch not in names:
            self._call("POST", f"/environments/{ENVIRONMENT}/deployment-branch-policies",
                       action="limit the environment to your main branch", ok=(200, 201, 303),
                       json={"name": branch, "type": "branch"})
        env_id = data.get("id")
        return {"id": env_id if isinstance(env_id, int) and not isinstance(env_id, bool) else None}

    def secret_info(self) -> dict:
        """Where GitHub holds REPODOCTOR_HOSTED and when it was last saved:
        {"scope": "environment" | "repo" | "", "updated_at"}. Never its value
        (GitHub doesn't give it out)."""
        for scope, path in (("environment", f"/environments/{ENVIRONMENT}/secrets/{SECRET_NAME}"),
                            ("repo", f"/actions/secrets/{SECRET_NAME}")):
            resp = self._call("GET", path, action="look up the setup key secret", ok=(200, 404))
            if resp.status_code == 200:
                data = resp.json() or {}
                return {"scope": scope, "updated_at": str(data.get("updated_at") or "")}
        return {"scope": "", "updated_at": ""}

    def run_artifact(self, run_id) -> dict | None:
        """The run's sealed build log artifact, or None (the run stopped
        before writing one, or it expired)."""
        data = self._call("GET", f"/actions/runs/{int(run_id)}/artifacts", action="list the build logs",
                          params={"name": ARTIFACT_NAME}).json() or {}
        arts = [a for a in data.get("artifacts") or []
                if isinstance(a, dict) and a.get("name", ARTIFACT_NAME) == ARTIFACT_NAME]
        return arts[0] if arts else None

    def runs(self, n: int = 5) -> list[dict]:
        data = self._call("GET", f"/actions/workflows/{WORKFLOW_FILE}/runs",
                          action="read the workflow runs", params={"per_page": max(1, min(n, 20))}).json()
        out = []
        for r in (data or {}).get("workflow_runs") or []:
            if isinstance(r, dict):
                out.append({k: r.get(k) for k in _RUN_KEYS})
        return out

    def latest_log(self, passphrase: str) -> dict:
        """The build log of the newest FINISHED run, decrypted: {"text",
        "run_id", "run_number", "created_at", "run_url"}. Always that run's
        own log, never an older run's. HostedError (plain message) when
        there's no finished run, or that run left no log (it stopped before
        writing one: usually a missing or damaged setup key), or it won't
        open."""
        finished = [r for r in self.runs(10) if r.get("status") == "completed" and r.get("id")]
        if not finished:
            raise HostedError("GitHub hasn't finished a rebuild yet. Press RUN NOW, wait about five minutes, "
                              "then try again.", kind="no_run")
        run = finished[0]
        num = run.get("run_number")
        run_url = str(run.get("html_url") or "")
        run_url = run_url if run_url.startswith("https://github.com/") else ""
        art = self.run_artifact(run["id"])
        if not art or art.get("expired") or not art.get("archive_download_url"):
            where = f" Its public log on GitHub says why (it never holds your secrets): {run_url}" if run_url else ""
            if art and art.get("expired"):
                raise HostedError(f"The build log of the latest rebuild (#{num}) has expired (GitHub keeps them "
                                  "7 days). Press RUN NOW for a fresh one.", kind="expired")
            raise HostedError(f"The latest rebuild (#{num}) stopped before writing a build log. That usually "
                              f"means GitHub doesn't have the {SECRET_NAME} secret, or it's cut off or "
                              f"damaged: SHOW SETUP KEY and paste it again.{where}", kind="no_log")
        if int(art.get("size_in_bytes") or 0) > MAX_DOWNLOAD_BYTES:
            raise HostedError("The build log is larger than RepoDoctor allows.", kind="too_large")
        url = str(art["archive_download_url"])
        if not url.startswith(GITHUB_API + "/"):
            raise HostedError("GitHub returned an unexpected download link.", kind="url")
        try:
            resp = self.session.get(url, timeout=REQUEST_TIMEOUT, stream=True)
        except requests.RequestException as e:
            raise HostedError(f"Couldn't download the build log ({type(e).__name__}).", kind="network") from e
        if resp.status_code != 200:
            raise self._error(resp, "download the build log")
        try:
            blob = _read_capped(resp)
        except requests.RequestException as e:
            raise HostedError(f"Couldn't download the build log ({type(e).__name__}).", kind="network") from e
        try:
            with zipfile.ZipFile(io.BytesIO(blob)) as zf:
                sealed = zf.read(LOG_FILE)
        except (zipfile.BadZipFile, KeyError) as e:
            raise HostedError("The build log download is damaged.", kind="damaged") from e
        try:
            text = unseal(sealed, passphrase).decode("utf-8", errors="replace")
        except ValueError as e:
            raise HostedError("The build log didn't open with your current passphrase (it was written with an "
                              "older one). Copy the new setup key into GitHub and run it again.",
                              kind="passphrase") from e
        return {"text": text, "run_id": run.get("id"), "run_number": num, "run_url": run_url,
                "created_at": run.get("created_at") or art.get("created_at") or ""}


def describe_run(run: dict | None) -> dict:
    """{"label", "tone"} for a run in the Settings card."""
    if not run:
        return {"label": "No runs yet.", "tone": "none"}
    status, conclusion = run.get("status") or "", run.get("conclusion") or ""
    if status in ("queued", "waiting", "requested", "pending"):
        return {"label": "Waiting to start", "tone": "busy"}
    if status == "in_progress":
        return {"label": "Running now", "tone": "busy"}
    if conclusion == "success":
        return {"label": "Succeeded", "tone": "good"}
    if conclusion in ("failure", "timed_out", "startup_failure"):
        return {"label": "Failed", "tone": "bad"}
    if conclusion == "cancelled":
        return {"label": "Cancelled", "tone": "warn"}
    return {"label": (conclusion or status or "unknown").replace("_", " ").capitalize(), "tone": "none"}
