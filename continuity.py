"""
Continuity: outcomes you intend to verify, the decisions behind them, and
where you left off. State transitions only. No Flask, no GitHub, no file
I/O: callers load the store with models.get_continuity() /
models.update_continuity() and pass it in.

The unit of work is a TASK: one outcome you intend to verify. A repository
can have many. A task survives branch deletion, agent changes and machine
changes, because it lives in ~/.repodoctor/continuity.json (user-authored,
never regenerated) and not in a cache.

Rules this module enforces (see RepoDoctor2-continuity-plan.md and
RepoDoctor2-focus-spec.md):
  - Viewing never changes anything. Nothing here runs on a GET.
  - Every edit names the revision it was made against. A stale revision
    (a second tab, a browser refresh resubmitting a form) changes nothing
    and is kept in store["conflicts"] for the owner to reconcile.
  - Decisions are appended, never edited or deleted. A correction points
    at the decision it supersedes; handoffs include only current ones.
  - A swap (park one project, start another) lands whole or not at all,
    and can be undone until a later edit touches either task.
  - Nothing here merges, deploys, charges, cancels an agent or deletes a
    branch.
"""

from __future__ import annotations

import copy
import datetime
import hashlib
import re
import secrets
import uuid

SCHEMA = 1

ACTION_TYPES = ("decision", "review", "verify", "continue")
ACTION_LABELS = {"decision": "Decision", "review": "Review", "verify": "Verify", "continue": "Continue"}
STATES = ("open", "parked", "waiting_other", "with_agent", "done", "cancelled")
# Owner minutes by action type, labeled as estimates. Never taken from the
# tracker's effort field, which measures build effort (mostly agent time).
DEFAULT_MINUTES = {"decision": 5, "review": 15, "verify": 20, "continue": None}
BUDGETS = (5, 20, 60)
DEFAULT_SETTINGS = {"limit": 3, "advice": True, "snoozed_until": "", "budget": 20, "landing": "repos"}
LIMIT_RANGE = (1, 6)

MAX_TEXT = 1000          # decision / checkpoint / note text
MAX_TITLE = 160
MAX_ACCEPTANCE = 12
MAX_UNDO = 20
MAX_CONFLICTS = 50
MAX_IDEAS = 200

_REF_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # Crockford base32: no I L O U
REF_RE = re.compile(r"\bRD-[0-9A-HJKMNP-TV-Z]{4}\b")


class Conflict(Exception):
    """The task changed since the form was rendered. Nothing was written to
    the task; the attempted change is recorded in store["conflicts"]."""


class NotAllowed(Exception):
    """The change breaks a rule (closing without acceptance, a task owned by
    another login). The message is safe to show the owner."""


# ----------------------------------------------------------------------
# Time
# ----------------------------------------------------------------------

def _local_tz():
    import sessions
    return sessions._LOCAL_TZ or datetime.timezone.utc


def now_utc() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def iso(dt: datetime.datetime) -> str:
    return dt.astimezone(datetime.timezone.utc).isoformat(timespec="seconds")


def parse_iso(value) -> datetime.datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        dt = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=datetime.timezone.utc)


def local_date(now: datetime.datetime) -> datetime.date:
    """Today in America/Chicago: every day boundary in Focus uses it."""
    return now.astimezone(_local_tz()).date()


def parse_date(value) -> datetime.date | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def end_of_local_day(d: datetime.date) -> datetime.datetime:
    tz = _local_tz()
    nxt = datetime.datetime.combine(d + datetime.timedelta(days=1), datetime.time(0, 0), tzinfo=tz)
    return nxt.astimezone(datetime.timezone.utc)


# ----------------------------------------------------------------------
# Store shape
# ----------------------------------------------------------------------

def empty_store() -> dict:
    return {"schema": SCHEMA, "settings": {}, "active": {}, "tasks": {}, "ideas": [],
            "intents": {}, "undo": [], "conflicts": [], "deliveries": {}}


def _s(value, limit: int = MAX_TEXT) -> str:
    return value.strip()[:limit] if isinstance(value, str) else ""


def _int_or_none(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def _norm_deadline(d) -> dict | None:
    if not isinstance(d, dict):
        return None
    date = parse_date(d.get("date"))
    if not date:
        return None
    lead = _int_or_none(d.get("lead_days"))
    return {"date": date.isoformat(), "zone": "America/Chicago",
            "lead_days": min(lead or 0, 60), "protected": bool(d.get("protected", True)),
            "note": _s(d.get("note"), 200)}


TASK_DEFAULTS = {
    "id": "", "ref": "", "rev": 1, "owner_login": "",
    "project_id": "", "repo_key": "", "repo_full_name": "", "branch": "",
    "title": "", "goal": "", "plan": {"url": "", "path": "", "revision": "", "version": 1},
    "acceptance": [], "verified": [], "next_action": "", "action_type": "continue",
    "owner_minutes": None, "priority_reason": "", "pinned": False,
    "deadline": None, "state": "open", "waiting_on": "", "waiting_until": "",
    "snooze_until": "", "snooze_signature": "", "revisit_on": "",
    "others_waiting": False, "releases_agent": False,
    "ack_signature": "", "acknowledged_at": "", "last_acted_at": "",
    "linked_prs": [], "session_urls": [], "checkpoint": {"text": "", "at": "", "machine": ""},
    "decisions": [], "verification": None, "handed_off_at": "", "source": {},
    "created_at": "", "updated_at": "", "closed_reason": "",
}


def normalize_task(raw) -> dict | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or not raw["id"]:
        return None
    t = copy.deepcopy(TASK_DEFAULTS)
    for k in t:
        if k in raw:
            t[k] = copy.deepcopy(raw[k])
    for k in ("id", "ref", "owner_login", "project_id", "repo_key", "repo_full_name", "branch",
              "title", "goal", "next_action", "priority_reason", "waiting_on", "waiting_until",
              "snooze_until", "snooze_signature", "revisit_on", "ack_signature", "acknowledged_at",
              "last_acted_at", "handed_off_at", "created_at", "updated_at", "closed_reason"):
        t[k] = t[k] if isinstance(t[k], str) else ""
    t["title"] = t["title"][:MAX_TITLE]
    t["rev"] = t["rev"] if isinstance(t["rev"], int) and not isinstance(t["rev"], bool) and t["rev"] > 0 else 1
    if t["action_type"] not in ACTION_TYPES:
        t["action_type"] = "continue"
    if t["state"] not in STATES:
        t["state"] = "open"
    t["owner_minutes"] = _int_or_none(t["owner_minutes"])
    t["deadline"] = _norm_deadline(t["deadline"])
    t["pinned"] = bool(t["pinned"])
    t["others_waiting"] = bool(t["others_waiting"])
    t["releases_agent"] = bool(t["releases_agent"])
    t["acceptance"] = [_s(x, 300) for x in t["acceptance"] if isinstance(x, str) and x.strip()][:MAX_ACCEPTANCE] \
        if isinstance(t["acceptance"], list) else []
    t["verified"] = sorted({i for i in t["verified"] if isinstance(i, int) and 0 <= i < len(t["acceptance"])}) \
        if isinstance(t["verified"], list) else []
    t["plan"] = t["plan"] if isinstance(t["plan"], dict) else {}
    t["plan"] = {"url": _s(t["plan"].get("url"), 500), "path": _s(t["plan"].get("path"), 300),
                 "revision": _s(t["plan"].get("revision"), 80),
                 "version": _int_or_none(t["plan"].get("version")) or 1}
    t["linked_prs"] = [{"repo_key": _s(p.get("repo_key"), 80), "number": p["number"]}
                       for p in t["linked_prs"] if isinstance(p, dict) and isinstance(p.get("number"), int)] \
        if isinstance(t["linked_prs"], list) else []
    t["session_urls"] = [u for u in t["session_urls"] if isinstance(u, str)][:10] \
        if isinstance(t["session_urls"], list) else []
    cp = t["checkpoint"] if isinstance(t["checkpoint"], dict) else {}
    t["checkpoint"] = {"text": _s(cp.get("text")), "at": _s(cp.get("at"), 40), "machine": _s(cp.get("machine"), 80)}
    t["decisions"] = [{"id": _s(d.get("id"), 20), "at": _s(d.get("at"), 40), "text": _s(d.get("text")),
                       "supersedes": _s(d.get("supersedes"), 20)}
                      for d in t["decisions"] if isinstance(d, dict) and _s(d.get("text"))] \
        if isinstance(t["decisions"], list) else []
    t["source"] = t["source"] if isinstance(t["source"], dict) else {}
    if not isinstance(t["verification"], dict):
        t["verification"] = None
    return t


def normalize_store(raw) -> dict:
    """Coerce a loaded store to the shapes everything expects. A hand-edited
    or half-written file must not 500 Next Up; bad rows are dropped."""
    store = empty_store()
    if not isinstance(raw, dict):
        return store
    for k in ("settings", "active", "intents", "deliveries"):
        if isinstance(raw.get(k), dict):
            store[k] = {str(a): b for a, b in raw[k].items()}
    tasks = raw.get("tasks") if isinstance(raw.get("tasks"), dict) else {}
    for tid, t in tasks.items():
        nt = normalize_task(t)
        if nt and nt["id"] == tid:
            store["tasks"][tid] = nt
    for k, cap in (("ideas", MAX_IDEAS), ("undo", MAX_UNDO), ("conflicts", MAX_CONFLICTS)):
        if isinstance(raw.get(k), list):
            store[k] = [x for x in raw[k] if isinstance(x, dict)][-cap:]
    return store


def settings_for(store: dict, login: str) -> dict:
    s = dict(DEFAULT_SETTINGS)
    got = store.get("settings", {}).get(login)
    if isinstance(got, dict):
        s.update({k: got[k] for k in DEFAULT_SETTINGS if k in got})
    lim = _int_or_none(s.get("limit"))
    s["limit"] = min(max(DEFAULT_SETTINGS["limit"] if lim is None else lim, LIMIT_RANGE[0]), LIMIT_RANGE[1])
    s["advice"] = bool(s.get("advice"))
    s["budget"] = s["budget"] if s.get("budget") in BUDGETS else DEFAULT_SETTINGS["budget"]
    s["landing"] = s["landing"] if s.get("landing") in ("repos", "next") else "repos"
    s["snoozed_until"] = s["snoozed_until"] if isinstance(s.get("snoozed_until"), str) else ""
    return s


def update_settings(store: dict, login: str, **changes) -> dict:
    cur = settings_for(store, login)
    for k, v in changes.items():
        if k in DEFAULT_SETTINGS and v is not None:
            cur[k] = v
    store.setdefault("settings", {})[login] = cur
    return settings_for(store, login)


def tasks_for(store: dict, login: str) -> list[dict]:
    """A login's tasks. History is kept per GitHub login."""
    return [t for t in store.get("tasks", {}).values() if t.get("owner_login") == login]


# ----------------------------------------------------------------------
# Creating
# ----------------------------------------------------------------------

def new_ref(existing: set[str]) -> str:
    """A short, non-sensitive task reference like RD-7K4Q, unique in the store."""
    for _ in range(1000):
        ref = "RD-" + "".join(secrets.choice(_REF_ALPHABET) for _ in range(4))
        if ref not in existing:
            return ref
    raise RuntimeError("could not allocate a unique task reference")


def normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip().lower())


def idea_project_id(name: str) -> str:
    return "idea:" + hashlib.sha256(normalize_name(name).encode("utf-8")).hexdigest()[:12]


def new_task(store: dict, login: str, *, title: str, now: datetime.datetime,
             project_id: str = "", repo_key: str = "", repo_full_name: str = "", branch: str = "",
             goal: str = "", action_type: str = "continue", next_action: str = "",
             owner_minutes=None, acceptance=None, plan=None, deadline=None,
             priority_reason: str = "", source: dict | None = None, pinned: bool = False) -> dict:
    title = _s(title, MAX_TITLE)
    if not title:
        raise NotAllowed("Give the task a short title.")
    if action_type not in ACTION_TYPES:
        action_type = "continue"
    minutes = _int_or_none(owner_minutes)
    if minutes is None and owner_minutes in (None, ""):
        minutes = DEFAULT_MINUTES[action_type]
    refs = {t.get("ref") for t in store["tasks"].values()}
    tid = "t_" + uuid.uuid4().hex[:12]
    stamp = iso(now)
    task = normalize_task({
        **TASK_DEFAULTS, "id": tid, "ref": new_ref(refs), "rev": 1, "owner_login": login,
        "project_id": project_id or repo_key, "repo_key": repo_key, "repo_full_name": repo_full_name,
        "branch": _s(branch, 200), "title": title, "goal": _s(goal), "action_type": action_type,
        "next_action": _s(next_action), "owner_minutes": minutes,
        "acceptance": acceptance or [], "plan": plan or {}, "deadline": deadline,
        "priority_reason": _s(priority_reason, 300), "source": source or {}, "pinned": pinned,
        "created_at": stamp, "updated_at": stamp,
    })
    store["tasks"][tid] = task
    return task


# ----------------------------------------------------------------------
# Editing (every change goes through edit_task)
# ----------------------------------------------------------------------

def _record_conflict(store: dict, task: dict, attempted: dict, now: datetime.datetime) -> None:
    store.setdefault("conflicts", []).append({
        "task_id": task["id"], "ref": task.get("ref", ""), "at": iso(now),
        "stored_rev": task["rev"], "attempted": attempted,
    })
    store["conflicts"] = store["conflicts"][-MAX_CONFLICTS:]


def get_task(store: dict, login: str, task_id: str) -> dict:
    task = store.get("tasks", {}).get(task_id)
    if not task or task.get("owner_login") != login:
        raise KeyError(task_id)
    return task


def edit_task(store: dict, login: str, task_id: str, expected_rev, now: datetime.datetime,
              change, attempted: dict | None = None) -> dict:
    """Apply change(task) when expected_rev is the stored revision. Raises
    Conflict (recording the attempt) or KeyError (no such task for login)."""
    task = get_task(store, login, task_id)
    rev = _int_or_none(expected_rev)
    if rev != task["rev"]:
        _record_conflict(store, task, attempted or {}, now)
        raise Conflict(f"{task['ref']} changed since this page was loaded.")
    change(task)
    task["rev"] += 1
    task["updated_at"] = iso(now)
    return task


def current_decisions(task: dict) -> list[dict]:
    superseded = {d.get("supersedes") for d in task.get("decisions") or [] if d.get("supersedes")}
    return [d for d in task.get("decisions") or [] if d.get("id") not in superseded]


def decide(store, login, task_id, rev, now, text: str, supersedes: str = "") -> dict:
    text = _s(text)
    if not text:
        raise NotAllowed("Write the decision first.")

    def change(t):
        ids = {d["id"] for d in t["decisions"]}
        if supersedes and supersedes not in ids:
            raise NotAllowed("That earlier decision isn't on this task.")
        n = len(t["decisions"]) + 1
        t["decisions"].append({"id": f"d{n}", "at": iso(now), "text": text, "supersedes": supersedes})
        t["last_acted_at"] = iso(now)
        if t["action_type"] == "decision":
            # Answered: the task moves on to its next step.
            t["action_type"] = "continue"
            t["releases_agent"] = False
            t["others_waiting"] = False
    return edit_task(store, login, task_id, rev, now, change, {"action": "decide", "text": text})


def save_checkpoint(store, login, task_id, rev, now, text: str, machine: str = "") -> dict:
    text = _s(text)

    def change(t):
        if text:
            t["checkpoint"] = {"text": text, "at": iso(now), "machine": _s(machine, 80)}
        t["last_acted_at"] = iso(now)
    return edit_task(store, login, task_id, rev, now, change, {"action": "checkpoint", "text": text})


def defer(store, login, task_id, rev, now, until: str, waiting_on: str = "",
          signature: str = "") -> dict:
    """Snooze until a local date, or wait on another person until a follow-up
    date. A snooze also ends when this task's own evidence changes
    (signature), never on an unrelated push."""
    day = parse_date(until)
    today = local_date(now)
    if not day or day < today or (day == today and not waiting_on):
        raise NotAllowed("Pick a later date." if not waiting_on else "Pick a date from today on.")

    def change(t):
        if waiting_on:
            t["state"] = "waiting_other"
            t["waiting_on"] = _s(waiting_on, 120)
            t["waiting_until"] = day.isoformat()
        else:
            # Back at the start of that local day.
            t["snooze_until"] = iso(datetime.datetime.combine(day, datetime.time(0, 0), tzinfo=_local_tz()))
            t["snooze_signature"] = signature
        t["last_acted_at"] = iso(now)
    return edit_task(store, login, task_id, rev, now, change,
                     {"action": "defer", "until": day.isoformat(), "waiting_on": waiting_on})


def acknowledge(store, login, task_id, rev, now, signature: str) -> dict:
    def change(t):
        t["ack_signature"] = signature
        t["acknowledged_at"] = iso(now)
    return edit_task(store, login, task_id, rev, now, change, {"action": "ack"})


def verify(store, login, task_id, rev, now, checked: list[int], environment: str = "",
           version: str = "", close: bool = False) -> dict:
    """Record what was checked. Closing needs every acceptance item checked;
    with no acceptance criteria it needs an explicit environment note."""
    def change(t):
        valid = sorted({i for i in checked if isinstance(i, int) and 0 <= i < len(t["acceptance"])})
        t["verified"] = valid
        t["verification"] = {"at": iso(now), "environment": _s(environment, 200),
                             "version": _s(version, 80), "checked": valid}
        t["last_acted_at"] = iso(now)
        if close:
            if t["acceptance"] and len(valid) < len(t["acceptance"]):
                raise NotAllowed("Check every acceptance item before closing, or cancel the task with a reason.")
            if not t["acceptance"] and not _s(environment):
                raise NotAllowed("Say where you checked it (environment or version) before closing.")
            t["state"] = "done"
            t["closed_reason"] = "verified"
    return edit_task(store, login, task_id, rev, now, change,
                     {"action": "verify", "checked": checked, "close": close})


def cancel(store, login, task_id, rev, now, reason: str) -> dict:
    reason = _s(reason, 300)
    if not reason:
        raise NotAllowed("Say why you're cancelling it.")

    def change(t):
        t["state"] = "cancelled"
        t["closed_reason"] = reason
        t["last_acted_at"] = iso(now)
    return edit_task(store, login, task_id, rev, now, change, {"action": "cancel", "reason": reason})


def update_fields(store, login, task_id, rev, now, **fields) -> dict:
    def change(t):
        for k in ("title", "goal", "next_action", "priority_reason"):
            if fields.get(k) is not None:
                t[k] = _s(fields[k], MAX_TITLE if k == "title" else MAX_TEXT)
        if not t["title"]:
            raise NotAllowed("The title can't be empty.")
        if fields.get("action_type") in ACTION_TYPES:
            t["action_type"] = fields["action_type"]
        if "owner_minutes" in fields:
            t["owner_minutes"] = _int_or_none(fields["owner_minutes"])
        if "pinned" in fields:
            t["pinned"] = bool(fields["pinned"])
        if "others_waiting" in fields:
            t["others_waiting"] = bool(fields["others_waiting"])
        if "deadline" in fields:
            t["deadline"] = _norm_deadline(fields["deadline"])
        if fields.get("acceptance") is not None:
            items = [_s(x, 300) for x in fields["acceptance"] if isinstance(x, str) and x.strip()]
            t["acceptance"] = items[:MAX_ACCEPTANCE]
            t["verified"] = [i for i in t["verified"] if i < len(t["acceptance"])]
        if fields.get("plan_url") is not None:
            t["plan"]["url"] = _s(fields["plan_url"], 500)
            t["plan"]["version"] = t["plan"].get("version", 1) + (1 if fields.get("bump_plan") else 0)
        if fields.get("branch") is not None:
            t["branch"] = _s(fields["branch"], 200)
    return edit_task(store, login, task_id, rev, now, change, {"action": "edit"})


def hand_off(store, login, task_id, rev, now) -> dict:
    """The owner says they sent the assignment. Copying is not proof of
    starting: this reads "Sent · start unconfirmed" until evidence arrives."""
    def change(t):
        t["state"] = "with_agent"
        t["handed_off_at"] = iso(now)
        t["last_acted_at"] = iso(now)
    return edit_task(store, login, task_id, rev, now, change, {"action": "hand_off"})


def take_back(store, login, task_id, rev, now) -> dict:
    def change(t):
        t["state"] = "open"
        t["last_acted_at"] = iso(now)
    return edit_task(store, login, task_id, rev, now, change, {"action": "take_back"})


# ----------------------------------------------------------------------
# Park, restore, swap, undo
# ----------------------------------------------------------------------

def _push_undo(store: dict, label: str, before: dict, created: list[str], after: dict,
               now: datetime.datetime) -> str:
    uid = "u_" + uuid.uuid4().hex[:10]
    store.setdefault("undo", []).append({"id": uid, "at": iso(now), "label": label, "before": before,
                                         "created": created, "after_revs": after})
    store["undo"] = store["undo"][-MAX_UNDO:]
    return uid


def park(store, login, task_id, rev, now, checkpoint: str, revisit_on: str = "",
         machine: str = "") -> tuple[dict, str]:
    """Park with a saved return instruction. Returns (task, undo_id)."""
    checkpoint = _s(checkpoint)
    if not checkpoint:
        raise NotAllowed("Write where to pick this up before parking it.")
    revisit = parse_date(revisit_on) if revisit_on else None
    before = copy.deepcopy(get_task(store, login, task_id))

    def change(t):
        t["state"] = "parked"
        t["checkpoint"] = {"text": checkpoint, "at": iso(now), "machine": _s(machine, 80)}
        t["revisit_on"] = revisit.isoformat() if revisit else ""
        t["last_acted_at"] = iso(now)
    task = edit_task(store, login, task_id, rev, now, change, {"action": "park", "checkpoint": checkpoint})
    uid = _push_undo(store, f"Parked {task['title']}", {task_id: before}, [], {task_id: task["rev"]}, now)
    if store.get("active", {}).get(login) == task_id:
        store["active"].pop(login, None)
    return task, uid


def restore(store, login, task_id, rev, now) -> dict:
    def change(t):
        if t["state"] not in ("parked", "waiting_other", "with_agent"):
            raise NotAllowed("Only parked or waiting tasks can be restored.")
        t["state"] = "open"
        t["revisit_on"] = ""
        t["last_acted_at"] = iso(now)
    return edit_task(store, login, task_id, rev, now, change, {"action": "restore"})


def swap(store, login, out_id, out_rev, now, checkpoint: str, revisit_on: str,
         new_task_kwargs: dict, machine: str = "") -> tuple[dict, str]:
    """Park out_id and create the new task, in one change to the store: the
    caller saves the store once, so both land or neither does. A conflict on
    the outgoing task raises before anything is created (the caller still
    saves the idea, so the new project is never lost)."""
    checkpoint = _s(checkpoint)
    if not checkpoint:
        raise NotAllowed("Write where to pick the parked project up before swapping.")
    before = copy.deepcopy(get_task(store, login, out_id))
    revisit = parse_date(revisit_on) if revisit_on else None

    def change(t):
        if t["state"] != "open":
            raise NotAllowed("That project is no longer open, so it can't be parked.")
        t["state"] = "parked"
        t["checkpoint"] = {"text": checkpoint, "at": iso(now), "machine": _s(machine, 80)}
        t["revisit_on"] = revisit.isoformat() if revisit else ""
        t["last_acted_at"] = iso(now)
    out = edit_task(store, login, out_id, out_rev, now, change, {"action": "swap_out", "checkpoint": checkpoint})
    created = new_task(store, login, now=now, **new_task_kwargs)
    uid = _push_undo(store, f"Parked {out['title']} and started {created['title']}",
                     {out_id: before}, [created["id"]], {out_id: out["rev"], created["id"]: created["rev"]}, now)
    store.setdefault("active", {})[login] = created["id"]
    return created, uid


def undo(store, login, undo_id, now) -> str:
    """'ok', or 'conflict' when a later edit touched an affected task (then
    nothing changes), or 'missing'."""
    entry = next((u for u in store.get("undo", []) if u.get("id") == undo_id), None)
    if not entry:
        return "missing"
    tasks = store.get("tasks", {})
    for tid, after_rev in (entry.get("after_revs") or {}).items():
        t = tasks.get(tid)
        if not t or t.get("owner_login") != login or t.get("rev") != after_rev:
            return "conflict"
    for tid in entry.get("created") or []:
        tasks.pop(tid, None)
        if store.get("active", {}).get(login) == tid:
            store["active"].pop(login, None)
    for tid, snapshot in (entry.get("before") or {}).items():
        restored = normalize_task(snapshot)
        if restored:
            restored["rev"] = tasks[tid]["rev"] + 1
            restored["updated_at"] = iso(now)
            tasks[tid] = restored
    store["undo"] = [u for u in store.get("undo", []) if u.get("id") != undo_id]
    return "ok"


def latest_undo(store: dict, login: str) -> dict | None:
    """The newest undo entry still applicable for this login (no later edit)."""
    tasks = store.get("tasks", {})
    for entry in reversed(store.get("undo", [])):
        ok = all(tasks.get(tid, {}).get("rev") == r and tasks.get(tid, {}).get("owner_login") == login
                 for tid, r in (entry.get("after_revs") or {}).items())
        if ok:
            return entry
    return None


def select(store: dict, login: str, task_id: str) -> None:
    """Mark the task the owner intends to work on. Doesn't bump its
    revision: selecting is not an edit of the task."""
    get_task(store, login, task_id)
    store.setdefault("active", {})[login] = task_id


# ----------------------------------------------------------------------
# Ideas and start intents
# ----------------------------------------------------------------------

def save_idea(store: dict, login: str, name: str, now: datetime.datetime, note: str = "") -> dict:
    name = _s(name, 120)
    if not name:
        raise NotAllowed("Name the idea first.")
    key = normalize_name(name)
    for idea in store.setdefault("ideas", []):
        if idea.get("owner_login") == login and normalize_name(idea.get("name", "")) == key:
            if note:
                idea["note"] = _s(note)
            return idea
    idea = {"id": "i_" + uuid.uuid4().hex[:10], "name": name, "note": _s(note), "created_at": iso(now),
            "owner_login": login}
    store["ideas"].append(idea)
    store["ideas"] = store["ideas"][-MAX_IDEAS:]
    return idea


def ideas_for(store: dict, login: str) -> list[dict]:
    return [i for i in store.get("ideas", []) if i.get("owner_login") == login]


def drop_idea(store: dict, login: str, name: str) -> None:
    key = normalize_name(name)
    store["ideas"] = [i for i in store.get("ideas", [])
                      if not (i.get("owner_login") == login and normalize_name(i.get("name", "")) == key)]


def intent_id(login: str, name: str, now: datetime.datetime) -> str:
    """Same person, same project name, same local day: one intent. A refresh
    or a second tab never re-asks about an intent already answered."""
    raw = f"{login}|{normalize_name(name)}|{local_date(now).isoformat()}"
    return "n_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def record_intent(store: dict, iid: str, name: str, decided: str, now: datetime.datetime) -> None:
    store.setdefault("intents", {})[iid] = {"name": _s(name, 120), "decided": decided, "at": iso(now)}
    if len(store["intents"]) > 500:
        for k in sorted(store["intents"], key=lambda k: store["intents"][k].get("at", ""))[:100]:
            store["intents"].pop(k, None)


# ----------------------------------------------------------------------
# Evidence, return card and handoff (read only)
# ----------------------------------------------------------------------

def evidence_signature(ev: dict | None) -> str:
    """What the owner has seen. Changes when the head, PR lifecycle, CI
    result or agent report changes; not on observation time alone."""
    if not ev:
        return ""
    report = ev.get("report") or {}
    parts = [str(ev.get("head_sha") or ""), str((ev.get("pr") or {}).get("lifecycle") or ""),
             str((ev.get("ci") or {}).get("state") or ""), str(report.get("hash") or "")]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16] if any(parts) else ""


def snooze_active(task: dict, ev: dict | None, now: datetime.datetime) -> bool:
    until = parse_iso(task.get("snooze_until"))
    if not until or now >= until:
        return False
    sig = evidence_signature(ev)
    # A change in THIS task's own evidence ends the snooze early.
    return not (sig and task.get("snooze_signature") and sig != task["snooze_signature"])


def return_card(task: dict, ev: dict | None, now: datetime.datetime) -> dict:
    """Why now, what we decided, what changed since you last acted, what
    remains unverified, one recommended action. Viewing it changes nothing."""
    decided = current_decisions(task)
    changed: list[str] = []
    sig = evidence_signature(ev)
    if ev and not ev.get("complete", True):
        changed.append("GitHub couldn't be read on the last refresh. Showing what was seen "
                       f"{ev.get('observed_label') or 'earlier'}.")
    if ev and sig and sig != task.get("ack_signature"):
        changed.extend(ev.get("changes") or ["New activity since you last acknowledged this task."])
    if not changed:
        changed.append("Nothing new since your last checkpoint." if task.get("checkpoint", {}).get("text")
                       else "No new evidence.")
    unverified = [a for i, a in enumerate(task.get("acceptance") or []) if i not in set(task.get("verified") or [])]
    report = (ev or {}).get("report") or {}
    if report and report.get("tests_stale"):
        unverified.append("Tests were reported on an earlier revision; the branch moved since.")
    if task.get("state") == "with_agent" and not (ev or {}).get("pr"):
        unverified.append("No evidence the assignment started (no PR or report yet).")
    reason = task.get("priority_reason") or _default_reason(task, now)
    has_news = bool(ev and sig and sig != task.get("ack_signature"))
    return {
        "why_now": reason,
        "decided": decided[-3:],
        "decided_more": max(0, len(decided) - 3),
        "changed": changed,
        "has_news": has_news,
        "unverified": unverified,
        "next_action": task.get("next_action") or "Write the next step.",
        "checkpoint": task.get("checkpoint") or {},
        "collapsed": not has_news and not unverified and task.get("action_type") not in ("decision", "verify"),
        "signature": sig,
    }


def _default_reason(task: dict, now: datetime.datetime) -> str:
    dl = task.get("deadline")
    if dl:
        days = (parse_date(dl["date"]) - local_date(now)).days
        when = "today" if days == 0 else (f"{-days} day{'s' if days != -1 else ''} overdue" if days < 0
                                         else f"in {days} day{'s' if days != 1 else ''}")
        return f"Due {when}."
    return {"decision": "An answer from you lets this move.",
            "review": "Work is waiting for your review.",
            "verify": "Shipped in code; confirm it works.",
            "continue": "You chose to work on this."}[task.get("action_type", "continue")]


def build_handoff(task: dict, stop_condition: str = "") -> str:
    """The assignment text for Claude Code on the web: ref, goal, plan,
    acceptance criteria, current decisions, the report format and the stop
    condition. Only text meant for pasting; checkpoints stay local."""
    lines = [
        "Work only on the approved assignment below. Before editing, report the outcome, target "
        "repository and branch, acceptance criteria, decisions you are preserving and what you will "
        "do first. If the plan conflicts with a newer instruction, flag that explicitly.",
        "",
        "At the first working milestone, when blocked and at the end, give me a brief progress report. "
        "Say what is done, what you have tested, what remains, what needs my decision and what you "
        "recommend next. If blocked, ask one precise question and tell me which independent parts you "
        "can still complete within scope.",
        "",
        "Implement and test the approved change. Open or update a draft PR if available. Put the task "
        "reference and the report block below in the PR body. Keep sensitive decisions in our private "
        "conversation. If you cannot create a draft PR, give me the branch, commit and exact remaining "
        "step. Do not substitute a ready-for-review PR. Stop after the report. Do not merge, deploy, "
        "charge anyone or begin another assignment.",
        "",
        f"Task reference: {task.get('ref')}",
        f"Outcome: {task.get('title')}",
    ]
    if task.get("repo_full_name"):
        lines.append(f"Repository: {task['repo_full_name']}" + (f" (branch {task['branch']})" if task.get("branch") else ""))
    if task.get("goal"):
        lines.append(f"Goal: {task['goal']}")
    plan = task.get("plan") or {}
    if plan.get("url") or plan.get("path"):
        lines.append(f"Approved plan (version {plan.get('version', 1)}): {plan.get('url') or plan.get('path')}"
                     + (f" at {plan['revision']}" if plan.get("revision") else ""))
    if task.get("next_action"):
        lines.append(f"Next step: {task['next_action']}")
    if task.get("acceptance"):
        lines += ["", "Acceptance criteria:"] + [f"- {a}" for a in task["acceptance"]]
    decided = current_decisions(task)
    if decided:
        lines += ["", "Current decisions to preserve:"] + [f"- {d['text']}" for d in decided]
    lines += ["", f"Stop condition: {stop_condition or 'draft PR open with the report block filled in.'}",
              "", "Report block for the PR body (keep the marker lines):",
              f"<!-- repodoctor-report {task.get('ref')} -->",
              f"- Task: {task.get('ref')}, {task.get('title')}",
              "- Status: ",
              "- Tested commit: ",
              "- Completed: ",
              "- Tests: passed 0, failed 0, skipped 0",
              "- Remaining: ",
              "- Decision needed: none",
              "- Next:  (0 min review)",
              "<!-- /repodoctor-report -->"]
    return "\n".join(lines)


def task_markdown(task: dict, card: dict) -> str:
    """The selected task as Markdown, for the Next Up export and COPY."""
    lines = [f"## Selected task {task.get('ref')}: {task.get('title')}", ""]
    if task.get("repo_full_name"):
        lines.append(f"- Repository: {task['repo_full_name']}")
    lines.append(f"- Why now: {card['why_now']}")
    for d in card["decided"]:
        lines.append(f"- Decided ({d['at'][:10]}): {d['text']}")
    for c in card["changed"]:
        lines.append(f"- Since you last acted: {c}")
    for u in card["unverified"]:
        lines.append(f"- Unverified: {u}")
    lines.append(f"- Next action: {card['next_action']}")
    return "\n".join(lines) + "\n"


def link_pr(store, login, task_id, rev, now, number: int) -> dict:
    """The owner confirms a PR belongs to this task (from a "Link this PR?"
    prompt). One PR links to one outcome."""
    for other in store.get("tasks", {}).values():
        if other["id"] != task_id and other.get("repo_key") and any(p["number"] == number for p in other["linked_prs"]):
            mine = store["tasks"].get(task_id) or {}
            if other.get("repo_key") == mine.get("repo_key"):
                raise NotAllowed(f"PR #{number} is already linked to {other['ref']}.")

    def change(t):
        if not any(p["number"] == number for p in t["linked_prs"]):
            t["linked_prs"].append({"repo_key": t["repo_key"], "number": number})
    return edit_task(store, login, task_id, rev, now, change, {"action": "link", "number": number})
