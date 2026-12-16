"""
The hosted site's build: what the GitHub Actions workflow
(.github/workflows/hosted-site.yml) runs about every two hours, and on demand.

It runs the real RepoDoctor app with no browser and no Mac:
  1. read the REPODOCTOR_HOSTED secret (the setup key from Settings on the Mac)
  2. download and open the Mac's synced notes (tags, trackers, AI summaries)
  3. scan every repo and re-read every open branch and PR
  4. build the same encrypted site the Mac's PUBLISH builds, plus a Status
     view with this build's log
  5. publish it to the same Netlify site (same link, same passphrase)

The repodoctor2 repo is PUBLIC, so this run's Actions log is public too. This
program prints only step names, counts and fixed plain-English messages:
never a repo name, a token, or an error text from GitHub or Netlify. Every
detail goes to the app's log files in a throwaway folder; those are encrypted
with the passphrase and saved (1) in the published site's Status view and
(2) as the run's "hosted-log" artifact, which Settings -> Hosted site on the
Mac downloads, decrypts and shows with COPY FOR CLAUDE CODE.

Run locally for a dry run (writes the site files instead of publishing):
    REPODOCTOR_HOSTED='rdh1....' python hosted_build.py --dry-run OUT_DIR
"""

from __future__ import annotations

import contextlib
import datetime
import logging
import os
import platform
import secrets
import sys
import tempfile
import time
import traceback

WORKFLOW_URL = "https://github.com/{repo}/actions/workflows/hosted-site.yml"
LOG_CAP_CHARS = 400_000
_TRIGGERS = {"schedule": "on its schedule", "workflow_dispatch": "started by hand"}


def say(message: str) -> None:
    """The ONLY way this program writes to the public Actions log."""
    print(message, flush=True)


class Build:
    """Step timings, counts and warnings for the Status view and the log."""

    def __init__(self):
        self.t0 = time.monotonic()
        self.phases: list[dict] = []
        self.warnings: list[str] = []
        self.counts: list[dict] = []
        self.current = "starting"

    @contextlib.contextmanager
    def phase(self, name: str, public: str):
        self.current = name
        say(f"- {public}")
        t = time.monotonic()
        entry = {"name": name, "ms": 0, "ok": True, "note": ""}
        self.phases.append(entry)
        try:
            yield entry
        except BaseException:
            entry["ok"] = False
            raise
        finally:
            entry["ms"] = int((time.monotonic() - t) * 1000)

    def warn(self, message: str) -> None:
        """A problem that didn't stop the build. message must be a fixed,
        plain sentence (it is printed to the public log)."""
        self.warnings.append(message)
        say(f"  ! {message}")

    def count(self, label: str, n) -> None:
        self.counts.append({"label": label, "n": int(n or 0)})

    def elapsed_ms(self) -> int:
        return int((time.monotonic() - self.t0) * 1000)


def _read(path: str, tail_chars: int | None = None) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return ""
    return text[-tail_chars:] if tail_chars and len(text) > tail_chars else text


def collect_log(models_mod, build: Build, header: list[str]) -> str:
    """This run's log: a header, the step list, then the app log and the
    JSON event logs that matter here (all from the throwaway folder, so only
    this run's lines)."""
    logs_dir = os.path.join(models_mod.DATA_DIR, "logs")
    parts = list(header)
    parts.append("Steps: " + "; ".join(
        f"{p['name']} {p['ms'] / 1000:.1f}s{'' if p['ok'] else ' FAILED'}" for p in build.phases))
    if build.warnings:
        parts.append("Warnings: " + " | ".join(build.warnings))
    if build.counts:
        parts.append("Counts: " + ", ".join(f"{c['label']}={c['n']}" for c in build.counts))
    for name in ("app.log", "hosted.log", "snapshot.log", "inflight.log", "sessions.log",
                 "activity.log", "nextup.log", "health.log", "resume.log", "continuity.log"):
        text = _read(os.path.join(logs_dir, name), tail_chars=150_000)
        if text.strip():
            parts.append(f"\n===== {name} =====\n{text.rstrip()}")
    out = "\n".join(parts) + "\n"
    return out[-LOG_CAP_CHARS:]


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    dry_out = ""
    if argv[:1] == ["--dry-run"]:
        if len(argv) < 2:
            say("Usage: python hosted_build.py --dry-run OUT_DIR")
            return 2
        dry_out = argv[1]

    raw = os.environ.get("REPODOCTOR_HOSTED", "")
    if not raw.strip():
        say("The hosted site isn't set up: this repo has no REPODOCTOR_HOSTED secret, so there is "
            "nothing to build. Set it up in RepoDoctor on your Mac: Settings -> Hosted site.")
        # A scheduled run on a repo that never set this up is quietly fine. A
        # run someone started (RUN NOW) expected a build: fail it, so the Mac's
        # CHECK says so instead of "Succeeded".
        if os.environ.get("RD_TRIGGER", "") == "workflow_dispatch":
            say("This run was started by hand, so it is marked failed: add the secret (Name: "
                "REPODOCTOR_HOSTED) under the repo's Settings -> Secrets and variables -> Actions.")
            return 1
        return 0

    # Everything the app writes (scan cache, logs, synced notes) goes to a
    # throwaway folder. Set BEFORE importing anything that imports models.
    home = tempfile.mkdtemp(prefix="repodoctor-hosted-")
    os.environ["REPODOCTOR_HOME"] = home
    os.environ.setdefault("FLASK_SECRET_KEY", secrets.token_hex(32))
    logging.captureWarnings(True)  # Python warnings go to the log file, not stdout

    import hosted
    try:
        cfg = hosted.parse_setup_key(raw)
    except ValueError as e:
        say(str(e))  # parse_setup_key's messages never quote the key
        return 1
    for value in hosted.secret_values(cfg):
        print(f"::add-mask::{value}", flush=True)

    build = Build()
    trigger = _TRIGGERS.get(os.environ.get("RD_TRIGGER", ""), "")
    sha = (os.environ.get("GITHUB_SHA") or "")[:7]
    header = [f"RepoDoctor hosted build, {datetime.datetime.now(datetime.timezone.utc).isoformat()}",
              f"Trigger: {trigger or 'manual run'}; code {sha or 'local'}; Python {platform.python_version()}"]
    say(f"RepoDoctor hosted build ({trigger or 'manual run'}).")
    code = 1
    models_mod = None
    try:
        code, models_mod = _build(cfg, build, trigger, header, dry_out)
    except Exception as e:  # noqa: BLE001 - say which step, keep details private
        logging.getLogger("hosted_build").error("Build failed during %s:\n%s", build.current,
                                                traceback.format_exc())
        say(_public_failure(build.current, e))
        code = 1
    finally:
        _save_sealed_log(hosted, cfg, build, header, models_mod)
    say(f"Done in {build.elapsed_ms() / 1000:.0f} seconds." if code == 0 else
        "The build did not finish. Your site still shows the previous copy.")
    return code


class GitHubUnavailable(Exception):
    """GitHub answered the sign-in check with something other than 200 or
    401: an outage or rate limit, not a bad token."""

    def __init__(self, status):
        super().__init__(f"GitHub answered HTTP {status}")
        self.status = status


def _public_failure(phase: str, e: Exception) -> str:
    """A fixed, safe sentence for the public log: the step and the error's
    type, never its text (GitHub and Netlify errors can name repos)."""
    try:
        import github_client as gh
        import requests
    except Exception:  # noqa: BLE001 - the import itself may be what failed
        return f"The build failed during the {phase} step ({type(e).__name__})."
    if isinstance(e, gh.GitHubAuthError):
        return ("GitHub rejected the token in the setup key (expired, revoked, or missing the 'repo' "
                "scope). Log in to RepoDoctor on your Mac with a working token, then copy the new setup "
                "key into GitHub (Settings -> Hosted site -> SHOW SETUP KEY).")
    if isinstance(e, GitHubUnavailable):
        return (f"GitHub didn't answer the sign-in check (HTTP {int(e.status)}). That's usually a short GitHub "
                "outage or rate limit, not your token. The next run will retry.")
    if isinstance(e, requests.RequestException):
        return (f"A network request failed during the {phase} step ({type(e).__name__}). The next run will "
                "retry.")
    return (f"The build failed during the {phase} step ({type(e).__name__}). The details are in the "
            "encrypted build log: in RepoDoctor on your Mac, open Settings -> Hosted site and press "
            "VIEW BUILD LOG.")


def _build(cfg: dict, build: Build, trigger: str, header: list[str], dry_out: str):
    log = logging.getLogger("hosted_build")
    with build.phase("start", "Starting RepoDoctor"):
        import app as rd  # file logging into the throwaway folder starts here
        import github_client as gh
        import hosted
        import models
        import netlify_publish as nf
        log.info("Hosted build started (%s)", trigger or "manual run")
    passphrase = cfg["passphrase"]

    with build.phase("notes", "Reading your synced notes"):
        try:
            state = hosted.fetch_state(cfg["state_url"], passphrase)
            got = hosted.import_state(state)
            hosted.log_event("state_imported", **got)
            build.count("Tracker files from your synced notes", got["trackers"])
            log.info("Synced notes from %s: %s", got.get("saved_at") or "unknown time", got)
        except (hosted.HostedError, ValueError) as e:
            msg = e.message if isinstance(e, hosted.HostedError) else str(e)
            hosted.log_event("state_unavailable", error=msg)
            build.warn("Built without your synced notes (tags, trackers, AI summaries): " + msg)

    with build.phase("github", "Signing in to GitHub"):
        client = gh.GitHubClient(cfg["github_token"])
        user = client.verify_token()
        if not user or not user.get("login"):
            status = getattr(client, "last_verify_status", None)
            if status not in (None, 401):  # GitHub down or rate limiting: the token may be fine
                raise GitHubUnavailable(status)
            raise gh.GitHubAuthError("verify_token returned nothing")
        scopes = {s.strip() for s in (user.get("_scopes") or "").split(",") if s.strip()}
        if scopes and "repo" not in scopes:
            build.warn("The GitHub token has no 'repo' scope, so private repos are missing.")
        rd._github_client = client

    with build.phase("scan", "Scanning every repo") as ph:
        scan = rd._perform_scan(client)
        errors = sum(1 for r in scan.get("repos", []) if r.get("error"))
        build.count("Repos scanned", scan.get("total_repos"))
        if errors:
            build.count("Repos GitHub couldn't read", errors)
            ph["note"] = f"{errors} unreadable"
        say(f"  {scan.get('total_repos', 0)} repos")

    with build.phase("inflight", "Reading open branches and PRs") as ph:
        data_if = rd._refresh_inflight(client)
        build.count("Open branches and PRs", len(data_if.get("items") or []))
        if data_if.get("failed_repos"):
            ph["note"] = f"{len(data_if['failed_repos'])} unreadable"

    with build.phase("gather", "Gathering sessions, stats and Resume packets"):
        with rd.app.test_request_context("/"):
            rd.session["github_user"] = user["login"]
            data = rd._snapshot_data(scan, built_by="github")
        vc = data.get("view_counts") or {}
        build.count("Sessions (last 14 days)", vc.get("sessions"))
        build.count("Resume packets", vc.get("packets"))
        if vc.get("packet_errors"):
            build.warn(f"{vc['packet_errors']} Resume packet(s) couldn't be built; see the build log.")
        if data.get("left_off") is None:
            build.warn("Recent sessions couldn't be read this time; see the build log.")

    with build.phase("render", "Building the encrypted site"):
        data["status"] = {
            "trigger": trigger,
            "schedule": hosted.SCHEDULE_LABEL,
            "actions_url": WORKFLOW_URL.format(repo=cfg["repo"]),
            "elapsed_ms": build.elapsed_ms(),
            "phases": build.phases,
            "warnings": build.warnings,
            "counts": build.counts,
            "log": collect_log(models, build, header),
        }
        files = rd._snapshot_files(data, passphrase)
        say(f"  {files['bytes'] // 1024:,} KB, encrypted")

    if dry_out:
        with build.phase("write", "Writing the site files (dry run)"):
            os.makedirs(dry_out, exist_ok=True)
            for name, content in files["files"].items():
                with open(os.path.join(dry_out, name), "wb") as f:
                    f.write(content)
        return 0, models

    with build.phase("publish", "Publishing to Netlify"):
        try:
            dep = nf.NetlifyClient(cfg["netlify_token"], log_event=hosted.log_event).deploy_zip(
                cfg["site_id"], files["zip"])
            hosted.log_event("published", deploy_id=dep.get("deploy_id", ""), bytes=files["bytes"])
        except nf.NetlifyError as e:
            hosted.log_event("publish_error", status=e.status, kind=e.kind, error=e.message)
            if e.kind == "deploy_timeout" or (e.deploy_id and e.kind != "deploy_failed"):
                build.warn("Netlify took the upload but is still processing it; it usually goes live on its own.")
                return 0, models
            say(_netlify_message(e))
            return 1, models
    return 0, models


def _netlify_message(e) -> str:
    if e.kind == "site_gone" or e.status == 404:
        return ("The Netlify site in the setup key no longer exists (it was deleted, or a passphrase change "
                "made a new one). Copy the new setup key into GitHub: Settings -> Hosted site on your Mac.")
    if e.status in (401, 403):
        return ("Netlify rejected the token in the setup key. Update the token in Settings -> Phone snapshot "
                "on your Mac, then copy the new setup key into GitHub.")
    return (f"Netlify didn't take the upload (HTTP {e.status or 'no answer'}). The next run will retry; "
            "details are in the encrypted build log.")


def _save_sealed_log(hosted, cfg: dict, build: Build, header: list[str], models_mod) -> None:
    """Encrypt this run's log for the "hosted-log" artifact (RD_LOG_OUT).
    Never raises: a failed log save must not change the run's result."""
    out_dir = os.environ.get("RD_LOG_OUT", "")
    if not out_dir:
        return
    try:
        if models_mod is None:
            import models as models_mod  # noqa: PLW0621 - the import may have failed earlier
        text = collect_log(models_mod, build, header)
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, hosted.LOG_FILE), "wb") as f:
            f.write(hosted.seal(text.encode("utf-8"), cfg["passphrase"]))
    except Exception as e:  # noqa: BLE001
        say(f"  ! The encrypted build log couldn't be saved ({type(e).__name__}).")


if __name__ == "__main__":
    sys.exit(main())
