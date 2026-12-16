"""
One answer on every screen: repository identity, PR state and the primary
action for a project, shared by sessions, inflight, nextup, resume, snapshot
and app.

Pure functions only. Nothing here reads files, calls GitHub or logs.

Identity. A repo is `id:<github id>` when the scan carried GitHub's numeric
id, else `full:<owner>/<name>` (lowercased) for rows saved before the id was
scanned. A bare repo name is NEVER an identity: two owners can both have a
repo called `demo` (a personal repo and an org repo), and picking "the first
one named demo" made two screens disagree about which project you meant.
"""

from __future__ import annotations

import hashlib

# Copies of sessions.strip_bidi / safe_session_url's checks would drift; import
# them lazily instead, because sessions imports this module at load time.


def strip_bidi(text):
    import sessions
    return sessions.strip_bidi(text)


def safe_session_url(value) -> str:
    import sessions
    return sessions.safe_session_url(value)


# ----------------------------------------------------------------------
# Identity
# ----------------------------------------------------------------------

def repo_full_name(repo: dict) -> str:
    """'owner/name' for a scan row, an In Flight item or a session (which
    carry the name under 'repo' rather than 'name')."""
    if not isinstance(repo, dict):
        return ""
    full = repo.get("full_name")
    if isinstance(full, str) and "/" in full:
        return full
    owner = repo.get("owner")
    if isinstance(owner, dict):  # a raw GitHub repo object
        owner = owner.get("login")
    name = repo.get("name") if isinstance(repo.get("name"), str) else repo.get("repo")
    if not isinstance(owner, str) or not isinstance(name, str) or not owner or not name:
        return ""
    return f"{owner}/{name}"


def repo_key(repo: dict) -> str:
    """Stable identity: id:<n> when known, else full:<owner>/<name>."""
    if not isinstance(repo, dict):
        return ""
    rid = repo.get("repo_id", repo.get("id"))
    if isinstance(rid, int) and not isinstance(rid, bool) and rid > 0:
        return f"id:{rid}"
    full = repo_full_name(repo)
    return f"full:{full.lower()}" if full else ""


def ambiguous_names(repos: list[dict]) -> set[str]:
    """Bare names that two or more different owners use. Anything stored by
    bare name alone (old summaries, briefs, recaps) can't be attributed to
    one of them."""
    owners: dict[str, set[str]] = {}
    for r in repos or []:
        if not isinstance(r, dict) or not isinstance(r.get("name"), str):
            continue
        owner = r.get("owner") if isinstance(r.get("owner"), str) else ""
        owners.setdefault(r["name"], set()).add(owner.lower())
    return {name for name, o in owners.items() if len(o) > 1}


def find_repo(repos: list[dict], *, key: str = "", full_name: str = "") -> dict | None:
    """Look a repo up by identity or by owner/name. Never by bare name."""
    if not key and not full_name:
        return None
    want_full = full_name.lower()
    for r in repos or []:
        if not isinstance(r, dict):
            continue
        if key and repo_key(r) == key:
            return r
        if want_full and repo_full_name(r).lower() == want_full:
            return r
    return None


def lookup_by_repo(store: dict | None, repo: dict, ambiguous: set[str] | None = None):
    """Read a per-project store (summaries, briefs, categories) that may be
    keyed by 'owner/name' (new) or by bare name (legacy). The bare-name entry
    is used only when no other owner has a repo with that name."""
    if not isinstance(store, dict) or not isinstance(repo, dict):
        return None
    full = repo_full_name(repo)
    if full and full in store:
        return store[full]
    name = repo.get("name") if isinstance(repo.get("name"), str) else repo.get("repo")
    if isinstance(name, str) and name in store and name not in (ambiguous or set()):
        return store[name]
    return None


# ----------------------------------------------------------------------
# Pull requests
# ----------------------------------------------------------------------

def pr_view(pr: dict) -> dict:
    """The ONE compact, JSON-safe PR shape every screen uses. Keeps draft
    (Recent sessions used to drop it and call a draft ready to merge) and
    the head repository, so a fork's PR never attaches to a local branch
    that happens to share its name."""
    pr = pr if isinstance(pr, dict) else {}
    head = pr.get("head") if isinstance(pr.get("head"), dict) else {}
    base = pr.get("base") if isinstance(pr.get("base"), dict) else {}
    head_repo = head.get("repo") if isinstance(head.get("repo"), dict) else {}
    base_repo = base.get("repo") if isinstance(base.get("repo"), dict) else {}
    head_full = head_repo.get("full_name") if isinstance(head_repo.get("full_name"), str) else ""
    base_full = base_repo.get("full_name") if isinstance(base_repo.get("full_name"), str) else ""
    reviewers = pr.get("requested_reviewers")
    return {
        "number": pr.get("number"),
        "title": strip_bidi((pr.get("title") or "").strip()),
        "state": pr.get("state"),
        "draft": bool(pr.get("draft")),
        "merged": bool(pr.get("merged_at")),
        "merged_at": pr.get("merged_at") or "",
        "closed_at": pr.get("closed_at") or "",
        "merge_commit_sha": pr.get("merge_commit_sha") or "",
        "created_at": pr.get("created_at") or "",
        "updated_at": pr.get("updated_at") or "",
        "html_url": pr.get("html_url", ""),
        "base": base.get("ref", ""),
        "head": head.get("ref", ""),
        "head_sha": head.get("sha", ""),
        "head_repo": head_full,
        "is_fork": bool(head_full and base_full and head_full.lower() != base_full.lower()),
        "requested_reviewers": len(reviewers) if isinstance(reviewers, list) else 0,
    }


PR_LIFECYCLES = ("none", "draft", "open", "review_requested", "merged", "closed", "unknown")


def pr_lifecycle(pr: dict | None) -> str:
    """Where a PR is in its life. An open PR is never "ready to merge" by
    itself: that takes a review, which this can't see."""
    if not pr:
        return "none"
    if not isinstance(pr, dict):
        return "unknown"
    if pr.get("merged") or pr.get("merged_at"):
        return "merged"
    state = pr.get("state")
    if state == "closed":
        return "closed"
    if state != "open":
        return "unknown"
    if pr.get("draft"):
        return "draft"
    if pr.get("requested_reviewers"):
        return "review_requested"
    return "open"


def recap_fingerprint(session: dict) -> str:
    """What a session recap was written against: the branch tip, the PR's
    lifecycle and its base. A merge or a draft→ready flip changes the story
    even when no new commit landed."""
    pr = session.get("pr") if isinstance(session, dict) else None
    parts = [str(session.get("last_sha") or ""), pr_lifecycle(pr),
             str((pr or {}).get("base") or "") if isinstance(pr, dict) else ""]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]


def legacy_recap_fingerprint(recap: dict, session: dict) -> str:
    """A recap written before fingerprints existed only stored _source_sha.
    Assume it was written while the PR was open (or with no PR), so a merge,
    close or draft since then reads as stale; this costs at most one
    regeneration per old recap."""
    pr = session.get("pr") if isinstance(session, dict) else None
    assumed = "open" if pr else "none"
    parts = [str(recap.get("_source_sha") or ""), assumed,
             str((pr or {}).get("base") or "") if isinstance(pr, dict) else ""]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]


# ----------------------------------------------------------------------
# Tracker actions
# ----------------------------------------------------------------------

_DONE_STATUSES = ("shipped", "dismissed")


def open_prerequisites(action: dict, all_actions: list[dict]) -> list[str]:
    """IDs this action depends on that aren't shipped or dismissed yet. A
    prerequisite that isn't in the tracker at all is treated as unknown and
    ignored (the validator already flags dangling references)."""
    deps = action.get("depends_on") if isinstance(action, dict) else None
    if not isinstance(deps, list):
        return []
    status = {a.get("id"): a.get("status") for a in all_actions or [] if isinstance(a, dict)}
    return [d for d in deps if isinstance(d, str) and d in status and status[d] not in _DONE_STATUSES]


def action_prompt(repo_name: str, action: dict, raw_prompt, waiting_on: list[str] | None = None) -> tuple[str, str]:
    """(action_type, prompt) for one tracker action. The AI-written prompt is
    only trusted while the action is actually startable: a user's 'blocked'
    or 'awaiting deploy' click must not be overridden by an old "implement
    the whole feature" prompt."""
    aid, title = action.get("id"), action.get("title")
    status = action.get("status")
    note = action.get("status_note") or ""
    orient = "Read PROJECT_STATUS.md and the latest SESSION_NOTES.md entry first."
    if waiting_on:
        return ("wait", f"In {repo_name}, tracker action {aid} ({title}) is waiting on "
                        f"{', '.join(waiting_on)}. Don't start it. Tell me what is left on "
                        f"{', '.join(waiting_on)} and whether anything blocks it.")
    if status == "blocked":
        why = f" The note says: {note}" if note else ""
        return ("decide", f"In {repo_name}, tracker action {aid} ({title}) is blocked.{why} "
                          f"Don't change any code. {orient} Then tell me the exact decision or "
                          f"input needed to unblock it, and what each option would change.")
    if status == "awaiting_deploy":
        return ("verify", f"In {repo_name}, tracker action {aid} ({title}) is shipped in code and "
                          f"awaiting deploy. Don't change any code. {orient} Then give me a short "
                          f"checklist to confirm it is live and working.")
    if isinstance(raw_prompt, str) and len(raw_prompt.strip()) >= 20:
        return ("start", raw_prompt.strip())
    return ("start", f"In {repo_name}, start tracker action {aid} ({action.get('priority')}): "
                     f"{title}. {orient}")


# ----------------------------------------------------------------------
# Primary action for one project (Resume packet)
# ----------------------------------------------------------------------

def _empty_action(type_: str = "orient", source: str = "none", reason: str = "") -> dict:
    return {"type": type_, "source": source, "branch": "", "pr_number": None,
            "action_id": "", "session_url": "", "reason": reason, "topic": "", "base": ""}


def primary_action(packet: dict) -> dict:
    """The one thing to do first in a project, as structured data. The Resume
    page's OPEN SESSION button and its first prompt both render from this,
    so they can never point at different work.

    session_url is set only when the session link belongs to the exact item
    picked; an unrelated branch's session is never offered instead."""
    inflight_items = [i for i in (packet.get("inflight") or []) if isinstance(i, dict)]
    for i in inflight_items:
        if i.get("kind") in ("finish", "continue"):
            pr = i.get("pr") or {}
            return {**_empty_action("finish" if i.get("kind") == "finish" else "open_pr", "inflight",
                                    i.get("text", "")),
                    "branch": i.get("branch", ""), "pr_number": pr.get("number") if pr else None,
                    "session_url": safe_session_url(i.get("session_url")),
                    "topic": i.get("topic", ""), "base": i.get("base") or "main"}
    merges = [i for i in inflight_items if i.get("kind") == "merge"]
    if merges:
        first = merges[0]
        return {**_empty_action("merge", "inflight", first.get("text", "")),
                "branch": first.get("branch", ""),
                "pr_number": (first.get("pr") or {}).get("number"),
                "session_url": safe_session_url(first.get("session_url")),
                "topic": first.get("topic", ""), "base": first.get("base") or "main",
                "pr_numbers": [(i.get("pr") or {}).get("number") for i in merges if i.get("pr")]}
    actions = [a for a in (packet.get("tracker_actions") or []) if isinstance(a, dict)]
    raw_actions = packet.get("tracker_raw_actions") or actions
    for a in actions:
        if a.get("priority") not in ("P0", "P1"):
            continue
        waiting = open_prerequisites(a, raw_actions)
        if waiting:
            continue
        if a.get("status") == "blocked":
            return {**_empty_action("decide", "tracker", a.get("status_note") or "Blocked."),
                    "action_id": a.get("id", ""), "topic": a.get("title", "")}
        if a.get("status") == "awaiting_deploy":
            return {**_empty_action("verify", "tracker", "Shipped in code; confirm it is live."),
                    "action_id": a.get("id", ""), "topic": a.get("title", "")}
        return {**_empty_action("start", "tracker", f"{a.get('priority')} tracker action."),
                "action_id": a.get("id", ""), "topic": a.get("title", "")}
    steps = packet.get("planned_steps") or []
    if steps:
        return {**_empty_action("plan", "summary", "First planned step."), "topic": str(steps[0])}
    return _empty_action()


def other_sessions(packet: dict, primary: dict) -> list[dict]:
    """Every other linked session in the packet, newest first by kind order,
    for a plainly labeled fallback list. Never the primary one twice."""
    seen = {primary.get("session_url")} if primary.get("session_url") else set()
    out = []
    pool = list(packet.get("inflight") or []) + list(packet.get("recent_sessions") or [])
    for c in pool:
        if not isinstance(c, dict):
            continue
        url = safe_session_url(c.get("session_url"))
        if url and url not in seen:
            seen.add(url)
            out.append({"session_url": url, "branch": c.get("branch", ""), "topic": c.get("topic", "")})
    return out
