"""Focus pilot week: turns data/logs/pilot.log and continuity.json into the
handful of numbers the owner reviews on Friday.

Pure and read only. pilot.log holds timing and outcome codes only (never
task text); continuity.json supplies what was completed and which ideas
were kept. Nothing here writes, so opening the panel never changes state.
"""
from __future__ import annotations

import datetime
import statistics

import continuity

WINDOW_DAYS = 7
QUICK_MS = 30_000          # "under 30 seconds" from opening Next Up to an action
ACTION_EVENTS_IGNORED = {"select"}   # just looking at a task is not a decision


def _in_window(rec: dict, since: datetime.datetime) -> bool:
    ts = continuity.parse_iso(rec.get("ts"))
    return bool(ts and ts >= since)


def summarize(events: list[dict], store: dict, login: str, now: datetime.datetime,
              days: int = WINDOW_DAYS) -> dict:
    """The Friday numbers for the last `days` days.

    completed        tasks closed as done in the window
    cancelled        tasks closed without doing them
    ideas_kept       ideas saved in the window and still saved (not started)
    opens            times Next Up was opened
    median_ms        median time from opening Next Up to a deliberate action
    quick_share      share of those actions under 30 seconds (0-100, or None)
    advice_shown     times the new-project challenge appeared
    advice_choices   how each challenge was answered
    repeat_decisions decisions recorded that repeat a current one
    no_next_step     opens where the selected task had no next step written
    dismissed        evidence acknowledged without acting (alerts dismissed)
    conflicts        edits refused because another tab changed the task first
    """
    since = now - datetime.timedelta(days=days)
    recent = [e for e in events if isinstance(e, dict) and _in_window(e, since)]

    timings = [e["ms_since_open"] for e in recent
               if e.get("event") == "first_action" and isinstance(e.get("ms_since_open"), int)
               and e.get("action") not in ACTION_EVENTS_IGNORED]
    choices: dict[str, int] = {}
    for e in recent:
        if e.get("event") == "advice_choice":
            key = str(e.get("choice") or "unknown")[:20]
            choices[key] = choices.get(key, 0) + 1

    def count(name: str) -> int:
        return sum(1 for e in recent if e.get("event") == name)

    completed = cancelled = 0
    for t in continuity.tasks_for(store, login):
        closed = continuity.parse_iso(t.get("updated_at"))  # closing is the last edit
        if not closed or closed < since:
            continue
        if t["state"] == "done":
            completed += 1
        elif t["state"] == "cancelled":
            cancelled += 1
    ideas_kept = sum(1 for i in continuity.ideas_for(store, login)
                     if (continuity.parse_iso(i.get("created_at")) or since) >= since)

    return {
        "days": days,
        "since": continuity.iso(since),
        "completed": completed,
        "cancelled": cancelled,
        "ideas_kept": ideas_kept,
        "opens": count("open_next"),
        "actions": len(timings),
        "median_ms": int(statistics.median(timings)) if timings else None,
        "quick_share": round(100 * sum(1 for t in timings if t < QUICK_MS) / len(timings)) if timings else None,
        "advice_shown": count("advice_shown"),
        "advice_choices": choices,
        "repeat_decisions": count("repeat_decision"),
        "no_next_step": count("no_next_step"),
        "wrong_session": count("wrong_session_open"),
        "unacked_reports": count("unacked_report"),
        "dismissed": count("dismissed_alert"),
        "conflicts": sum(1 for c in store.get("conflicts", []) if _in_window({"ts": c.get("at")}, since)),
    }


def format_seconds(ms) -> str:
    if ms is None:
        return "–"
    s = ms / 1000
    if s < 90:
        return f"{s:.0f}s"
    return f"{s / 60:.1f} min"


def is_friday(now: datetime.datetime) -> bool:
    return continuity.local_date(now).weekday() == 4
