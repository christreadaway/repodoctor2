"""
Focus: what deserves your time, and when to question a new start.

One pure function, select_focus(). Input: one login's persisted tasks, the
evidence observed for them, that login's settings, the current time, how
complete the evidence is and (optionally) a proposed new start. Output:
the workload, up to three picks, dates to protect, eligible swaps and
whether advice should be shown, with the reason either way.

Rules (RepoDoctor2-focus-spec.md):
  - Workload counts DISTINCT PROJECTS with an action for the owner. Several
    tasks in one project count once (and as several actions).
  - Work with an agent is excluded. Work waiting on another person is
    excluded until its follow-up date. Parked, done and cancelled work is
    excluded.
  - Known owner minutes are summed; unknown estimates are counted
    separately; agent runtime is never added.
  - Advice appears only for an explicit start of a NEW project that would
    take the count past the limit, never on launch or refresh, never when
    advice is off or snoozed, never on incomplete evidence, never twice for
    the same intent, never for an urgent start.
  - Picks: at most three, at most one per project, only actions that fit
    the time budget. A task with an unknown estimate never "fits".
"""

from __future__ import annotations

import datetime

import continuity as c

APPROACHING_DAYS = 7     # a dated task this close shows under "Dates to protect"

# Rank order of a pick (lower first).
_RANK_DEADLINE, _RANK_RELEASES, _RANK_REVIEW, _RANK_PINNED, _RANK_OTHER = range(5)
_RANK_REASONS = {
    _RANK_DEADLINE: "Deadline at risk",
    _RANK_RELEASES: "Your answer releases waiting work",
    _RANK_REVIEW: "Review or check completes a deliverable",
    _RANK_PINNED: "Pinned or intentionally paused",
    _RANK_OTHER: "Next in line",
}


def _days_until(task: dict, now: datetime.datetime) -> int | None:
    dl = task.get("deadline")
    if not dl:
        return None
    d = c.parse_date(dl.get("date"))
    return None if d is None else (d - c.local_date(now)).days


def deadline_at_risk(task: dict, now: datetime.datetime) -> bool:
    """Due within its lead time (or overdue), in America/Chicago days. A
    date a week out with no lead time is a reminder, not the top pick."""
    days = _days_until(task, now)
    return days is not None and days <= (task["deadline"].get("lead_days") or 0)


def is_owner_action(task: dict, now: datetime.datetime) -> bool:
    state = task.get("state")
    if state == "open":
        return True
    if state == "waiting_other":
        follow = c.parse_date(task.get("waiting_until"))
        return follow is not None and c.local_date(now) >= follow
    return False


def _rank(task: dict, now: datetime.datetime, active_id: str) -> int:
    if deadline_at_risk(task, now):
        return _RANK_DEADLINE
    if task.get("action_type") == "decision" and (task.get("releases_agent") or task.get("others_waiting")):
        return _RANK_RELEASES
    if task.get("action_type") in ("review", "verify"):
        return _RANK_REVIEW
    if task.get("pinned") or task.get("id") == active_id or task.get("checkpoint", {}).get("text"):
        return _RANK_PINNED
    return _RANK_OTHER


def _waiting_since(task: dict) -> str:
    return task.get("last_acted_at") or task.get("created_at") or ""


def fits(task: dict, budget: int) -> bool:
    m = task.get("owner_minutes")
    return isinstance(m, int) and m <= budget


def effective_task(task: dict, ev: dict | None) -> dict:
    """A handed-off task whose latest agent report asks a decision, and that
    the owner hasn't answered since, is an owner decision right now. Derived
    from evidence on every read, so no page view writes anything; answering
    (a decision recorded after the report) hands it back to the agent."""
    rep = (ev or {}).get("report") or {}
    if task.get("state") != "with_agent" or not rep.get("decision_needed"):
        return task
    seen = (ev or {}).get("observed_at") or ""
    last_decided = max((d.get("at") or "" for d in task.get("decisions") or []), default="")
    if last_decided and last_decided >= (rep.get("first_seen_at") or seen):
        return task
    t = dict(task)
    t.update(state="open", action_type="decision", releases_agent=True, agent_question=rep["decision_needed"],
             owner_minutes=task.get("owner_minutes") if isinstance(task.get("owner_minutes"), int)
             else c.DEFAULT_MINUTES["decision"])
    return t


def select_focus(tasks: list[dict], evidence: dict, settings: dict, now: datetime.datetime, *,
                 budget_minutes: int | None = None, evidence_complete: bool = True,
                 evidence_as_of: str = "", proposed_start: dict | None = None,
                 intents: dict | None = None, active_id: str = "") -> dict:
    budget = budget_minutes if budget_minutes in c.BUDGETS else settings.get("budget", 20)
    evidence = evidence or {}
    tasks = [effective_task(t, evidence.get(t["id"])) for t in tasks]
    owner = [t for t in tasks if is_owner_action(t, now)]
    snoozed = [t for t in owner if c.snooze_active(t, evidence.get(t["id"]), now)]
    snoozed_ids = {t["id"] for t in snoozed}
    projects = {t.get("project_id") or t["id"] for t in owner}
    known = sum(t["owner_minutes"] for t in owner if isinstance(t.get("owner_minutes"), int))
    unknown = sum(1 for t in owner if not isinstance(t.get("owner_minutes"), int))

    protected = []
    for t in tasks:
        if t.get("state") in ("done", "cancelled") or not t.get("deadline"):
            continue
        days = _days_until(t, now)
        lead = t["deadline"].get("lead_days") or 0
        if days is not None and days <= max(APPROACHING_DAYS, lead):
            protected.append({"task": t, "days": days, "overdue": days < 0, "at_risk": deadline_at_risk(t, now),
                              "parked": t.get("state") == "parked"})
    protected.sort(key=lambda p: (p["days"], p["task"]["id"]))

    ranked = sorted(
        (t for t in owner if t["id"] not in snoozed_ids),
        key=lambda t: (_rank(t, now, active_id), _waiting_since(t) or "9999", t["id"]))
    picks, seen_projects, skipped_too_long = [], set(), 0
    for t in ranked:
        proj = t.get("project_id") or t["id"]
        if proj in seen_projects:
            continue
        if not fits(t, budget):
            skipped_too_long += 1
            continue
        seen_projects.add(proj)
        r = _rank(t, now, active_id)
        picks.append({"task": t, "rank_reason": _RANK_REASONS[r], "rank": r})
        if len(picks) == 3:
            break

    with_agent = [t for t in tasks if t.get("state") == "with_agent"]
    waiting_other = [t for t in tasks if t.get("state") == "waiting_other" and not is_owner_action(t, now)]
    parked = [t for t in tasks if t.get("state") == "parked"]

    swaps = eligible_swaps(tasks, now)
    advice = _advice(len(projects), settings, now, evidence_complete, proposed_start, intents or {}, projects)
    return {
        "owner_actions": owner,
        "action_count": len(owner),
        "project_count": len(projects),
        "limit": settings.get("limit", 3),
        "over_limit": len(projects) > settings.get("limit", 3),
        "known_minutes": known,
        "unknown_estimates": unknown,
        "budget": budget,
        "protected_dates": protected,
        "picks": picks,
        "too_long_for_budget": skipped_too_long,
        "snoozed": snoozed,
        "with_agent": with_agent,
        "waiting_other": waiting_other,
        "parked": parked,
        "eligible_swaps": swaps,
        "advice": advice,
        "as_of": evidence_as_of,
        "complete": evidence_complete,
    }


def eligible_swaps(tasks: list[dict], now: datetime.datetime) -> list[dict]:
    """Projects safe to park for a new start: exactly one remaining owner
    task, a saved checkpoint, no protected deadline, nobody else waiting on a
    decision in it, and no task with an agent (which parking would abandon)."""
    by_project: dict[str, list[dict]] = {}
    for t in tasks:
        if t.get("state") in ("done", "cancelled"):
            continue
        by_project.setdefault(t.get("project_id") or t["id"], []).append(t)
    out = []
    for proj, ts in by_project.items():
        open_ts = [t for t in ts if is_owner_action(t, now)]
        if len(open_ts) != 1:
            continue
        t = open_ts[0]
        if t.get("state") != "open" or not t.get("checkpoint", {}).get("text"):
            continue
        if any(x.get("state") == "with_agent" for x in ts):
            continue
        if any(x.get("deadline") and x["deadline"].get("protected") for x in ts):
            continue
        if any(x.get("others_waiting") for x in ts):
            continue
        out.append(t)
    out.sort(key=lambda t: (_waiting_since(t) or "9999", t["id"]))
    return out


def _advice(project_count: int, settings: dict, now: datetime.datetime, complete: bool,
            proposed: dict | None, intents: dict, projects: set[str]) -> dict:
    def no(reason: str) -> dict:
        return {"show": False, "reason": reason}
    if not proposed:
        return no("no_start")
    if proposed.get("urgent"):
        return no("urgent")
    if proposed.get("project_id") in projects:
        return no("existing_project")
    if (intents.get(proposed.get("intent_id", "")) or {}).get("decided"):
        return no("same_intent")
    if not settings.get("advice", True):
        return no("advice_off")
    snooze = c.parse_iso(settings.get("snoozed_until"))
    if snooze and now < snooze:
        return no("snoozed")
    if not complete:
        return no("incomplete_scan")
    if project_count + 1 <= settings.get("limit", 3):
        return no("under_limit")
    return {"show": True, "reason": "over_limit", "count": project_count, "would_be": project_count + 1}


def best_fitting_action(result: dict) -> dict | None:
    """The shortcut for choice 1 of the challenge: the top pick that fits the
    time budget, with whether finishing it frees a project slot."""
    if not result["picks"]:
        return None
    t = result["picks"][0]["task"]
    proj = t.get("project_id") or t["id"]
    same = [x for x in result["owner_actions"] if (x.get("project_id") or x["id"]) == proj]
    return {"task": t, "frees_slot": len(same) == 1}


# ----------------------------------------------------------------------
# Evidence (read only): what GitHub last showed for each task
# ----------------------------------------------------------------------

EVIDENCE_STALE_DAYS = 2   # an In Flight read older than this can't vouch for counts


def _pr_change_text(number, lifecycle: str) -> str:
    return {"draft": f"PR #{number} is a draft.", "open": f"PR #{number} is open.",
            "review_requested": f"PR #{number} is waiting for review.",
            "merged": f"PR #{number} was merged.", "closed": f"PR #{number} was closed without merging.",
            }.get(lifecycle, f"PR #{number}: state unknown.")


def build_evidence(tasks: list[dict], inflight_cache: dict | None, stored: dict | None,
                   now: datetime.datetime) -> tuple[dict, bool, str]:
    """(evidence by task id, complete, as_of ISO). Merges the In Flight cache
    (branch + PR state for every repo) with what a Focus refresh stored from
    linked PRs (report blocks, CI). Newest observation of each part wins.
    complete is False when there is no In Flight read, it is older than
    EVIDENCE_STALE_DAYS, or a task's repo failed to read."""
    import resolver
    stored_tasks = (stored or {}).get("tasks") or {}
    cache = inflight_cache or {}
    gathered = cache.get("gathered_at") or ""
    failed = set(cache.get("failed_repos") or [])
    gathered_dt = c.parse_iso(gathered)
    complete = bool(gathered_dt) and (now - gathered_dt).days < EVIDENCE_STALE_DAYS
    items = cache.get("items") or []
    out: dict[str, dict] = {}
    for t in tasks:
        if t.get("state") in ("done", "cancelled"):
            continue
        full = (t.get("repo_full_name") or "").lower()
        numbers = {p.get("number") for p in t.get("linked_prs") or []}
        row = None
        for i in items:
            ifull = (i.get("full_name") or f"{i.get('owner')}/{i.get('repo')}").lower()
            if not full or ifull != full:
                continue
            pr = i.get("pr") or {}
            if (t.get("branch") and i.get("branch") == t["branch"]) or (pr.get("number") in numbers and pr):
                row = i
                break
        ev: dict = {}
        if row:
            pr = row.get("pr") or row.get("merged_pr") or {}
            sha = ((row.get("commits") or [{}])[0] or {}).get("sha") or pr.get("head_sha") or ""
            lifecycle = resolver.pr_lifecycle(pr) if pr else "none"
            changes = []
            if pr:
                changes.append(_pr_change_text(pr.get("number"), lifecycle))
            elif row.get("ahead_by"):
                changes.append(f"{row['ahead_by']} commit{'s' if row['ahead_by'] != 1 else ''} on "
                               f"{row.get('branch')} not on {row.get('base') or 'main'}, no PR yet.")
            ok = full not in {f.lower() for f in failed} and not row.get("stale_since")
            ev = {"source": "inflight", "observed_at": row.get("stale_since") or gathered,
                  "complete": ok, "head_sha": sha,
                  "pr": {"number": pr.get("number"), "lifecycle": lifecycle, "url": pr.get("html_url", "")}
                  if pr else None,
                  "changes": changes}
            if not ok:
                complete = False
        elif t.get("repo_full_name") and t["repo_full_name"].lower() in {f.lower() for f in failed}:
            complete = False
        got = stored_tasks.get(t["id"]) if isinstance(stored_tasks.get(t["id"]), dict) else None
        if got and (got.get("observed_at") or "") >= (ev.get("observed_at") or ""):
            merged = dict(ev)
            merged.update({k: v for k, v in got.items() if v not in (None, "", [])})
            merged["changes"] = list(got.get("changes") or []) or ev.get("changes") or []
            ev = merged
        elif got:
            for k in ("report", "ci", "link_prompts"):
                if got.get(k):
                    ev[k] = got[k]
        if ev:
            when = c.parse_iso(ev.get("observed_at"))
            ev["observed_label"] = when.astimezone(c._local_tz()).strftime("%b %d, %I:%M %p").replace(" 0", " ") \
                if when else ""
            out[t["id"]] = ev
    return out, complete, gathered
