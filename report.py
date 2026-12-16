"""
Reports back through GitHub (Stage 3).

The handoff asks Claude Code on the web to put a report block in its draft
PR body:

    <!-- repodoctor-report RD-7K4Q -->
    - Task: RD-7K4Q, <outcome>
    - Status: <text>
    - Tested commit: <sha>
    - Completed: <text>
    - Tests: passed 10, failed 2, skipped 0
    - Remaining: <text>
    - Decision needed: <one question or "none">
    - Next: <text> (<minutes> min review)
    <!-- /repodoctor-report -->

Everything read from a PR is DATA. Nothing here is executed, followed as a
link or used to trigger an action. Bidi controls are stripped, each field is
capped at 500 characters, templates autoescape. A block whose ref does not
match the task is ignored (and logged by the caller).

parse_report and find_ref are pure. refresh() talks to GitHub through the
client it is given and returns what it saw; the caller stores it.
"""

from __future__ import annotations

import hashlib
import logging
import re
import time

import continuity
import resolver

logger = logging.getLogger(__name__)

FIELD_MAX = 500
_OPEN_RE = re.compile(r"<!--\s*repodoctor-report\s+(RD-[0-9A-HJKMNP-TV-Z]{4})\s*-->")
_CLOSE = re.compile(r"<!--\s*/repodoctor-report\s*-->")
_LINE_RE = re.compile(r"^\s*[-*]\s*([A-Za-z ]{3,20}):\s?(.*)$")
_SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")
_TESTS_RE = re.compile(r"passed\s+(\d{1,6})\D+failed\s+(\d{1,6})(?:\D+skipped\s+(\d{1,6}))?", re.I)
_MINUTES_RE = re.compile(r"\((\d{1,3})\s*min(?:ute)?s?\b[^)]*\)\s*$", re.I)
_FIELDS = {"task": "task", "status": "status", "tested commit": "tested_sha", "completed": "completed",
           "tests": "tests", "remaining": "remaining", "decision needed": "decision_needed", "next": "next"}
_NONE_WORDS = {"", "none", "no", "n/a", "na", "-", "nothing"}

BATCH = 5                 # linked PRs read per batch
MAX_TASKS = 25            # per refresh
MIN_INTERVAL_S = 60       # between automatic refreshes
HANDOFF_QUIET_HOURS = 24  # handed off, nothing seen: "No recent update"


def _clean(text) -> str:
    import sessions
    if not isinstance(text, str):
        return ""
    text = sessions.strip_bidi(text)
    text = "".join(ch for ch in text if ch == "\n" or ch == "\t" or ord(ch) >= 32)
    return text.strip()[:FIELD_MAX]


def find_ref(text) -> str:
    """The first RD-XXXX in text, '' if none."""
    m = continuity.REF_RE.search(_clean_long(text))
    return m.group(0) if m else ""


def _clean_long(text) -> str:
    import sessions
    return sessions.strip_bidi(text) if isinstance(text, str) else ""


def _blocks(body: str) -> list[tuple[str, str]]:
    """(ref, inner text) for each well-formed block, in order. A block ends
    at its FIRST closing marker; an unclosed block is ignored."""
    out = []
    pos = 0
    while True:
        m = _OPEN_RE.search(body, pos)
        if not m:
            return out
        close = _CLOSE.search(body, m.end())
        if not close:
            return out
        # A second opening marker before the close means the first was a decoy.
        nested = _OPEN_RE.search(body, m.end(), close.start())
        if nested:
            pos = nested.start()
            continue
        out.append((m.group(1), body[m.end():close.start()]))
        pos = close.end()


def parse_report(pr_body, expected_ref: str = "") -> dict | None:
    """The report block for expected_ref (or the first block when no ref is
    expected), as plain data. None when there is no usable block, or the
    block's Task line names a different ref than its marker."""
    body = _clean_long(pr_body)
    if not body:
        return None
    blocks = _blocks(body)
    if expected_ref:
        blocks = [b for b in blocks if b[0] == expected_ref]
    if not blocks:
        return None
    ref, inner = blocks[0]
    fields: dict[str, str] = {}
    for line in inner.splitlines():
        m = _LINE_RE.match(line)
        if not m:
            continue
        key = _FIELDS.get(m.group(1).strip().lower())
        if key and key not in fields:      # first occurrence wins; no overrides later in the block
            fields[key] = _clean(m.group(2))
    task_line = fields.get("task", "")
    task_ref = find_ref(task_line)
    if task_ref and task_ref != ref:
        return None
    outcome = task_line.split(",", 1)[1].strip() if "," in task_line else ""
    sha = fields.get("tested_sha", "").lower()
    tests = None
    tm = _TESTS_RE.search(fields.get("tests", ""))
    if tm:
        tests = {"passed": int(tm.group(1)), "failed": int(tm.group(2)), "skipped": int(tm.group(3) or 0)}
    decision = fields.get("decision_needed", "")
    if decision.strip().strip(".").lower() in _NONE_WORDS:
        decision = ""
    nxt = fields.get("next", "")
    minutes = None
    mm = _MINUTES_RE.search(nxt)
    if mm:
        minutes = int(mm.group(1))
        nxt = nxt[:mm.start()].strip()
    rep = {
        "ref": ref,
        "outcome": outcome[:FIELD_MAX],
        "status": fields.get("status", ""),
        "tested_sha": sha if _SHA_RE.match(sha) else "",
        "completed": fields.get("completed", ""),
        "tests": tests,
        "remaining": fields.get("remaining", ""),
        "decision_needed": decision,
        "next": nxt,
        "next_minutes": minutes if minutes else None,
    }
    if tests and not any(tests.values()):
        rep["tests"] = None    # "passed 0, failed 0, skipped 0" is the blank template, not a result
    if not any(rep[k] for k in ("status", "completed", "remaining", "decision_needed", "next", "tests",
                                "tested_sha")):
        return None   # the empty template the handoff ships: nothing reported yet
    rep["hash"] = hashlib.sha256(repr(sorted(rep.items())).encode("utf-8")).hexdigest()[:16]
    return rep


# ----------------------------------------------------------------------
# Refresh (reads GitHub; stores nothing itself)
# ----------------------------------------------------------------------

class RateLimited(Exception):
    pass


def _check(resp, label: str):
    if resp.status_code in (403, 429) and ("rate limit" in resp.text.lower() or resp.status_code == 429):
        raise RateLimited(label)
    return resp


def ci_state(client, owner: str, name: str, sha: str) -> dict:
    """Combined commit status plus check runs for one commit: success,
    failure, pending or none. Read from GitHub, so labeled verified."""
    import github_client as gh
    if not sha:
        return {"state": "none", "total": 0}
    states = []
    r = _check(client._get(f"{gh.GITHUB_API}/repos/{owner}/{name}/commits/{sha}/status"), "status")
    if r.status_code == 200:
        data = r.json() if isinstance(r.json(), dict) else {}
        for s in data.get("statuses") or []:
            states.append({"success": "success", "pending": "pending"}.get(s.get("state"), "failure"))
    r = _check(client._get(f"{gh.GITHUB_API}/repos/{owner}/{name}/commits/{sha}/check-runs",
                           params={"per_page": 100}), "check-runs")
    if r.status_code == 200:
        data = r.json() if isinstance(r.json(), dict) else {}
        for c in data.get("check_runs") or []:
            if c.get("status") != "completed":
                states.append("pending")
            elif c.get("conclusion") in ("success", "neutral", "skipped"):
                states.append("success")
            else:
                states.append("failure")
    state = "none"
    if "failure" in states:
        state = "failure"
    elif "pending" in states:
        state = "pending"
    elif states:
        state = "success"
    return {"state": state, "total": len(states), "sha": sha}


def _owner_name(full: str) -> tuple[str, str]:
    owner, _, name = (full or "").partition("/")
    return owner, name


def _refresh_order(tasks: list[dict], selected_id: str) -> list[dict]:
    """Selected task first, then active work that can have a PR. Parked,
    done and cancelled tasks (inactive inventory) are skipped."""
    live = [t for t in tasks if t["state"] in ("open", "with_agent", "waiting_other") and t.get("repo_full_name")]
    live.sort(key=lambda t: (t["id"] != selected_id, t["state"] != "with_agent", not t.get("linked_prs"),
                             t.get("updated_at", ""), t["id"]))
    return live[:MAX_TASKS]


def refresh(client, tasks: list[dict], all_tasks: list[dict], now, selected_id: str = "",
            sleep=time.sleep) -> dict:
    """Read linked (or linkable) PRs for the given tasks.

    Returns {"evidence": {task_id: ev}, "links": {task_id: [pr numbers]},
    "prompts": {task_id: [{number, title, url}]}, "ignored": [...],
    "rate_limited": bool, "read": n, "errors": n}.
    A PR is linked only when the task's ref is in its body, it is in the
    task's repository (not a fork), its head branch is the task's branch (or
    the task has none) and no other task already claims it. Anything else
    that mentions the ref becomes a "Link this PR?" prompt."""
    import github_client as gh
    out = {"evidence": {}, "links": {}, "prompts": {}, "ignored": [], "rate_limited": False, "read": 0,
           "errors": 0}
    claimed: dict[tuple[str, int], str] = {}
    for t in all_tasks:
        for p in t.get("linked_prs") or []:
            claimed[((t.get("repo_full_name") or "").lower(), p["number"])] = t["id"]
    listing: dict[str, list[dict]] = {}
    order = _refresh_order(tasks, selected_id)
    stamp = continuity.iso(now)
    for i, t in enumerate(order):
        if i and i % BATCH == 0:
            sleep(1)   # spread batches; the client itself waits out rate limits
        owner, name = _owner_name(t["repo_full_name"])
        full = t["repo_full_name"].lower()
        try:
            prs = []
            numbers = [p["number"] for p in t.get("linked_prs") or []]
            if numbers:
                for n in numbers[:3]:
                    r = _check(client._get(f"{gh.GITHUB_API}/repos/{owner}/{name}/pulls/{n}"), "pull")
                    if r.status_code == 200 and isinstance(r.json(), dict):
                        prs.append(r.json())
                    elif r.status_code != 404:
                        raise gh.GitHubFetchError(f"pull {owner}/{name}#{n}: HTTP {r.status_code}")
            else:
                if full not in listing:
                    r = _check(client._get(f"{gh.GITHUB_API}/repos/{owner}/{name}/pulls",
                                           params={"state": "all", "sort": "updated", "direction": "desc",
                                                   "per_page": 50}), "pulls")
                    if r.status_code != 200:
                        raise gh.GitHubFetchError(f"pulls {owner}/{name}: HTTP {r.status_code}")
                    listing[full] = r.json() if isinstance(r.json(), list) else []
                mentions = [p for p in listing[full]
                            if isinstance(p, dict) and t["ref"] in _clean_long(p.get("body") or "")]
                good = []
                for p in mentions:
                    v = resolver.pr_view(p)
                    other = claimed.get((full, v["number"]))
                    if v["is_fork"] or (t.get("branch") and v["head"] != t["branch"]) or (other and other != t["id"]):
                        out["prompts"].setdefault(t["id"], []).append(
                            {"number": v["number"], "title": v["title"][:200], "url": v["html_url"],
                             "why": "fork" if v["is_fork"] else ("claimed" if other and other != t["id"] else "branch")})
                        continue
                    good.append(p)
                if len(good) == 1:
                    prs = good
                    out["links"][t["id"]] = [good[0]["number"]]
                    claimed[(full, good[0]["number"])] = t["id"]
                elif len(good) > 1:
                    for p in good:
                        v = resolver.pr_view(p)
                        out["prompts"].setdefault(t["id"], []).append(
                            {"number": v["number"], "title": v["title"][:200], "url": v["html_url"], "why": "several"})
            out["read"] += 1
            if not prs:
                continue
            pr = prs[0]
            v = resolver.pr_view(pr)
            lifecycle = resolver.pr_lifecycle(v)
            body = pr.get("body") or ""
            rep = parse_report(body, expected_ref=t["ref"])
            if rep is None and _OPEN_RE.search(_clean_long(body)) and not _blocks_for(body, t["ref"]):
                out["ignored"].append({"task": t["id"], "pr": v["number"], "reason": "ref_mismatch"})
            ci = ci_state(client, owner, name, v["head_sha"]) if v["head_sha"] else {"state": "none", "total": 0}
            changes = [_pr_line(v["number"], lifecycle)]
            if rep:
                rep["tests_stale"] = bool(rep["tested_sha"] and v["head_sha"]
                                          and not v["head_sha"].lower().startswith(rep["tested_sha"]))
                if rep["status"]:
                    changes.append(f"Claude reported: {rep['status']}")
                if rep["decision_needed"]:
                    changes.append(f"Decision needed: {rep['decision_needed']}")
            if ci["state"] != "none":
                changes.append({"success": "CI passed on the current head (read from GitHub).",
                                "failure": "CI failed on the current head (read from GitHub).",
                                "pending": "CI is still running."}[ci["state"]])
            out["evidence"][t["id"]] = {
                "source": "refresh", "observed_at": stamp, "complete": True,
                "head_sha": v["head_sha"], "pr_updated_at": v["updated_at"],
                "pr": {"number": v["number"], "lifecycle": lifecycle, "url": v["html_url"],
                       "draft": v["draft"]},
                "report": rep, "ci": ci, "changes": changes,
            }
        except RateLimited:
            out["rate_limited"] = True
            logger.warning("focus refresh: rate limited after %d task(s)", i)
            break
        except gh.GitHubAuthError:
            raise
        except Exception:  # noqa: BLE001 - one repo's failure must not stop the rest
            out["errors"] += 1
            logger.exception("focus refresh: %s failed", t.get("ref"))
            out["evidence"][t["id"]] = {"source": "refresh", "observed_at": stamp, "complete": False,
                                        "changes": []}
    return out


def _blocks_for(body: str, ref: str) -> bool:
    return any(r == ref for r, _ in _blocks(_clean_long(body)))


def _pr_line(number, lifecycle: str) -> str:
    return {"draft": f"PR #{number} is a draft, not ready to merge.", "open": f"PR #{number} is open.",
            "review_requested": f"PR #{number} is waiting for review.",
            "merged": f"PR #{number} was merged.", "closed": f"PR #{number} was closed without merging.",
            }.get(lifecycle, f"PR #{number}: state unknown.")


def delivery_key(task_id: str, ev: dict) -> str:
    rep = (ev or {}).get("report") or {}
    pr = ((ev or {}).get("pr") or {}).get("number")
    return f"{task_id}|{pr}|{rep.get('hash', '')}" if rep.get("hash") else ""


def agent_status(task: dict, ev: dict | None, now) -> str:
    """For a handed-off task: what we actually know. Copying the handoff is
    not proof the work started."""
    if task.get("state") != "with_agent":
        return ""
    ev = ev or {}
    if ev.get("report"):
        return "Report received"
    since = continuity.parse_iso(ev.get("pr_updated_at") or task.get("handed_off_at"))
    quiet = bool(since and (now - since).total_seconds() > HANDOFF_QUIET_HOURS * 3600)
    if ev.get("pr"):
        return "No recent update" if quiet else "Draft PR open"
    return "No recent update" if quiet else "Sent · start unconfirmed"
