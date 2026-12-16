"""continuity.py transitions and models.update_continuity: revision checks,
append-only decisions, verification rules, atomic swap, undo until a later
edit, hostile store contents, and the pilot summary."""
import datetime
import json
import os

import pytest

import continuity
import models
import pilot

UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 16, 18, 0, tzinfo=UTC)
ME = "me"


@pytest.fixture
def store():
    return continuity.empty_store()


@pytest.fixture
def disk(tmp_path, monkeypatch):
    monkeypatch.setattr(models, "CONTINUITY_PATH", str(tmp_path / "continuity.json"))
    return tmp_path / "continuity.json"


def mk(store, title="Task", project="p1", **kw):
    return continuity.new_task(store, ME, title=title, now=NOW, project_id=project, **kw)


def test_ref_format_and_uniqueness(store):
    refs = {mk(store, f"T{i}")["ref"] for i in range(200)}
    assert len(refs) == 200
    assert all(continuity.REF_RE.fullmatch(r) for r in refs)


def test_default_minutes_by_type(store):
    assert [mk(store, a, action_type=a)["owner_minutes"] for a in ("decision", "review", "verify", "continue")] \
        == [5, 15, 20, None]
    assert mk(store, "x", action_type="review", owner_minutes="45")["owner_minutes"] == 45


def test_empty_title_refused(store):
    with pytest.raises(continuity.NotAllowed):
        mk(store, "   ")


def test_stale_revision_is_a_recorded_conflict_and_changes_nothing(store):
    t = mk(store)
    continuity.save_checkpoint(store, ME, t["id"], 1, NOW, "first")
    with pytest.raises(continuity.Conflict):
        continuity.save_checkpoint(store, ME, t["id"], 1, NOW, "second tab")
    assert store["tasks"][t["id"]]["checkpoint"]["text"] == "first"
    c = store["conflicts"][-1]
    assert c["task_id"] == t["id"] and c["stored_rev"] == 2
    assert c["attempted"] == {"action": "checkpoint", "text": "second tab"}


def test_another_login_cannot_touch_a_task(store):
    t = mk(store)
    with pytest.raises(KeyError):
        continuity.decide(store, "someone-else", t["id"], t["rev"], NOW, "x")
    assert continuity.tasks_for(store, "someone-else") == []


def test_decisions_are_append_only_with_supersedes(store):
    t = mk(store, action_type="decision", owner_minutes=5)
    t = continuity.decide(store, ME, t["id"], t["rev"], NOW, "Use the Sunday roster")
    assert t["action_type"] == "continue"   # answered: the task moves on
    t = continuity.decide(store, ME, t["id"], t["rev"], NOW, "Use the Saturday roster", supersedes="d1")
    assert [d["text"] for d in t["decisions"]] == ["Use the Sunday roster", "Use the Saturday roster"]
    assert [d["text"] for d in continuity.current_decisions(t)] == ["Use the Saturday roster"]
    with pytest.raises(continuity.NotAllowed):
        continuity.decide(store, ME, t["id"], t["rev"], NOW, "x", supersedes="d9")
    with pytest.raises(continuity.NotAllowed):
        continuity.decide(store, ME, t["id"], t["rev"], NOW, "   ")


def test_verify_close_needs_every_item_or_an_environment(store):
    t = mk(store, acceptance=["Totals match", "Export opens"], action_type="verify")
    with pytest.raises(continuity.NotAllowed):
        continuity.verify(store, ME, t["id"], t["rev"], NOW, [0], close=True)
    assert store["tasks"][t["id"]]["state"] == "open"
    t = continuity.verify(store, ME, t["id"], t["rev"], NOW, [0, 1, 7, -1], close=True)
    assert t["state"] == "done" and t["verified"] == [0, 1]
    bare = mk(store, "No criteria", action_type="verify")
    with pytest.raises(continuity.NotAllowed):
        continuity.verify(store, ME, bare["id"], bare["rev"], NOW, [], close=True)
    assert continuity.verify(store, ME, bare["id"], bare["rev"], NOW, [], environment="staging",
                             close=True)["state"] == "done"


def test_cancel_needs_a_reason(store):
    t = mk(store)
    with pytest.raises(continuity.NotAllowed):
        continuity.cancel(store, ME, t["id"], t["rev"], NOW, "")
    assert continuity.cancel(store, ME, t["id"], t["rev"], NOW, "Superseded")["state"] == "cancelled"


@pytest.mark.parametrize("until,waiting,ok", [
    ("2026-12-15", "", False), ("2026-12-16", "", False), ("2026-12-17", "", True),
    ("2026-12-16", "[Staff Name]", True), ("garbage", "", False),
])
def test_defer_dates(store, until, waiting, ok):
    t = mk(store)
    if ok:
        t = continuity.defer(store, ME, t["id"], t["rev"], NOW, until, waiting)
        assert t["state"] == ("waiting_other" if waiting else "open")
    else:
        with pytest.raises(continuity.NotAllowed):
            continuity.defer(store, ME, t["id"], t["rev"], NOW, until, waiting)


def test_snooze_ends_at_local_midnight(store):
    t = mk(store)
    t = continuity.defer(store, ME, t["id"], t["rev"], NOW, "2026-12-18")
    assert continuity.snooze_active(t, None, datetime.datetime(2026, 12, 18, 5, 59, tzinfo=UTC))
    assert not continuity.snooze_active(t, None, datetime.datetime(2026, 12, 18, 6, 0, tzinfo=UTC))


def test_park_requires_checkpoint_and_clears_active(store):
    t = mk(store)
    continuity.select(store, ME, t["id"])
    with pytest.raises(continuity.NotAllowed):
        continuity.park(store, ME, t["id"], t["rev"], NOW, "")
    t, uid = continuity.park(store, ME, t["id"], t["rev"], NOW, "Pick up at the export step", "2027-01-05")
    assert t["state"] == "parked" and t["revisit_on"] == "2027-01-05"
    assert ME not in store["active"]
    assert continuity.latest_undo(store, ME)["id"] == uid


def test_select_does_not_bump_revision(store):
    t = mk(store)
    continuity.select(store, ME, t["id"])
    assert store["tasks"][t["id"]]["rev"] == 1 and store["active"][ME] == t["id"]


def swap_kwargs(title="New project"):
    return {"title": title, "project_id": continuity.idea_project_id(title), "owner_minutes": 20}


def test_swap_parks_and_creates_in_one_change(store):
    out = mk(store, "Old")
    created, uid = continuity.swap(store, ME, out["id"], out["rev"], NOW, "Resume at step 2", "", swap_kwargs())
    assert store["tasks"][out["id"]]["state"] == "parked"
    assert store["active"][ME] == created["id"]
    assert continuity.undo(store, ME, uid, NOW) == "ok"
    assert created["id"] not in store["tasks"]
    assert store["tasks"][out["id"]]["state"] == "open"
    assert ME not in store["active"]


def test_undo_works_until_a_later_edit(store):
    out = mk(store, "Old")
    created, uid = continuity.swap(store, ME, out["id"], out["rev"], NOW, "Resume", "", swap_kwargs())
    continuity.save_checkpoint(store, ME, created["id"], created["rev"], NOW, "started")
    assert continuity.latest_undo(store, ME) is None
    snapshot = json.dumps(store, sort_keys=True)
    assert continuity.undo(store, ME, uid, NOW) == "conflict"
    assert json.dumps(store, sort_keys=True) == snapshot   # nothing changed
    assert continuity.undo(store, ME, "u_nope", NOW) == "missing"


def test_swap_interrupted_by_concurrent_edit_is_not_half_applied(disk):
    """Tab A shows the challenge; tab B edits the outgoing task; tab A
    swaps. Nothing is parked, nothing is created, a conflict is recorded,
    and the caller can still save the idea."""
    out = models.update_continuity(lambda s: mk(s, "Old"))
    models.update_continuity(lambda s: continuity.save_checkpoint(s, ME, out["id"], out["rev"], NOW, "tab B"))

    def tab_a(s):
        continuity.save_idea(s, ME, "half applied?", NOW)   # changed before the conflict surfaces
        return continuity.swap(s, ME, out["id"], out["rev"], NOW, "tab A", "", swap_kwargs())
    with pytest.raises(continuity.Conflict):
        models.update_continuity(tab_a)
    s = models.get_continuity()
    assert len(s["tasks"]) == 1
    assert s["tasks"][out["id"]]["state"] == "open"
    assert s["tasks"][out["id"]]["checkpoint"]["text"] == "tab B"
    assert s["ideas"] == []                       # the pre-conflict change was dropped
    assert s["conflicts"][-1]["attempted"]["action"] == "swap_out"
    models.update_continuity(lambda st: continuity.save_idea(st, ME, "New project", NOW))
    assert [i["name"] for i in models.get_continuity()["ideas"]] == ["New project"]


def test_mutate_error_saves_nothing(disk):
    models.update_continuity(lambda s: mk(s, "Kept"))
    before = disk.read_bytes()

    def boom(s):
        mk(s, "Lost")
        raise continuity.NotAllowed("no")
    with pytest.raises(continuity.NotAllowed):
        models.update_continuity(boom)
    assert disk.read_bytes() == before


def test_reading_a_missing_store_never_creates_it(disk):
    assert models.get_continuity()["tasks"] == {}
    assert not os.path.exists(disk)


@pytest.mark.parametrize("raw", [
    None, [], "text", {"tasks": []}, {"tasks": {"x": "y"}}, {"tasks": {"a": {"id": "b"}}},
    {"tasks": {"a": {"id": "a", "rev": True, "state": "exploded", "action_type": 7, "decisions": "x",
                     "acceptance": [1, "ok", ""], "verified": [5, "1", 0], "owner_minutes": -3,
                     "deadline": {"date": "not a date"}, "checkpoint": "x", "linked_prs": [{"number": "1"}],
                     "title": "T" * 999}}},
    {"ideas": "x", "undo": {"a": 1}, "conflicts": [1, {"ok": 1}], "settings": [], "intents": None},
])
def test_hostile_store_contents_normalize_without_crashing(disk, raw):
    disk.write_text(json.dumps(raw))
    s = models.get_continuity()
    for t in s["tasks"].values():
        assert t["state"] in continuity.STATES and t["action_type"] in continuity.ACTION_TYPES
        assert t["rev"] == 1 and len(t["title"]) <= continuity.MAX_TITLE
        assert t["acceptance"] == ["ok"] and t["verified"] == [0]
        assert t["owner_minutes"] is None and t["deadline"] is None and t["linked_prs"] == []
    assert continuity.settings_for(s, ME)["limit"] == 3


def test_settings_clamp_limit_and_budget(store):
    continuity.update_settings(store, ME, limit=99, budget=7, landing="elsewhere")
    s = continuity.settings_for(store, ME)
    assert s["limit"] == 6 and s["budget"] == 20 and s["landing"] == "repos"
    continuity.update_settings(store, ME, limit=0)
    assert continuity.settings_for(store, ME)["limit"] == 1


def test_ideas_dedupe_by_normalized_name(store):
    continuity.save_idea(store, ME, "Volunteer  Portal", NOW)
    continuity.save_idea(store, ME, "volunteer portal", NOW, note="later")
    assert len(continuity.ideas_for(store, ME)) == 1
    continuity.drop_idea(store, ME, "VOLUNTEER PORTAL")
    assert continuity.ideas_for(store, ME) == []


def test_handoff_carries_ref_goal_acceptance_decisions_but_not_checkpoint(store):
    t = mk(store, "Fix the roster export", goal="Export matches the screen", acceptance=["Totals match"],
           repo_full_name="personal/demo", branch="roster")
    t = continuity.decide(store, ME, t["id"], t["rev"], NOW, "Keep CSV, not XLSX")
    t = continuity.save_checkpoint(store, ME, t["id"], t["rev"], NOW, "private note about [Staff Name]")
    h = continuity.build_handoff(t)
    for s in (t["ref"], "Export matches the screen", "- Totals match", "- Keep CSV, not XLSX",
              f"<!-- repodoctor-report {t['ref']} -->", "<!-- /repodoctor-report -->", "Do not merge"):
        assert s in h
    assert "private note" not in h


def test_return_card_news_and_acknowledge(store):
    t = mk(store, "Review billing", action_type="review")
    ev = {"head_sha": "abc", "pr": {"lifecycle": "draft", "number": 3}, "changes": ["PR #3 is a draft."],
          "complete": True}
    card = continuity.return_card(t, ev, NOW)
    assert card["has_news"] and card["changed"] == ["PR #3 is a draft."]
    t = continuity.acknowledge(store, ME, t["id"], t["rev"], NOW, card["signature"])
    card = continuity.return_card(t, ev, NOW)
    assert not card["has_news"] and card["changed"] == ["No new evidence."]


def test_handed_off_without_pr_is_unconfirmed(store):
    t = mk(store)
    t = continuity.hand_off(store, ME, t["id"], t["rev"], NOW)
    assert "No evidence the assignment started" in " ".join(continuity.return_card(t, None, NOW)["unverified"])


# --- Pilot summary -----------------------------------------------------------

def test_pilot_summary_counts_only_the_last_week(store):
    def ev(event, days_ago, **kw):
        return {"ts": continuity.iso(NOW - datetime.timedelta(days=days_ago)), "event": event, **kw}
    events = [ev("open_next", 1), ev("open_next", 2), ev("open_next", 9),
              ev("first_action", 1, action="decide", ms_since_open=12000),
              ev("first_action", 1, action="park", ms_since_open=48000),
              ev("first_action", 1, action="select", ms_since_open=1000),   # looking, not acting
              ev("first_action", 10, action="decide", ms_since_open=1),
              ev("advice_shown", 1), ev("advice_choice", 1, choice="save"), ev("advice_choice", 2, choice="save"),
              ev("repeat_decision", 3), ev("dismissed_alert", 3), "garbage", {"ts": "bad", "event": "open_next"}]
    done = mk(store, "Done")
    continuity.verify(store, ME, done["id"], done["rev"], NOW, [], environment="prod", close=True)
    continuity.save_idea(store, ME, "Later", NOW)
    p = pilot.summarize(events, store, ME, NOW)
    assert p["opens"] == 2 and p["actions"] == 2
    assert p["median_ms"] == 30000 and p["quick_share"] == 50
    assert p["advice_shown"] == 1 and p["advice_choices"] == {"save": 2}
    assert p["repeat_decisions"] == 1 and p["dismissed"] == 1
    assert p["completed"] == 1 and p["ideas_kept"] == 1


def test_pilot_summary_empty():
    p = pilot.summarize([], continuity.empty_store(), ME, NOW)
    assert p["median_ms"] is None and p["quick_share"] is None and p["opens"] == 0
    assert pilot.format_seconds(None) == "–" and pilot.format_seconds(12000) == "12s"
    assert pilot.format_seconds(150000) == "2.5 min"
