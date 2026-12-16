"""Focus selector (focus.select_focus) against the focus spec table, plus
budgets, deadlines across local midnight and DST, two owners with one repo
name, and stale or partial evidence. Pure: no Flask, no disk."""
import datetime

import pytest

import continuity
import focus

UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 16, 18, 0, tzinfo=UTC)   # noon in Austin
ME = "me"


@pytest.fixture
def store():
    return continuity.empty_store()


def mk(store, title="Task", project="p1", **kw):
    kw.setdefault("owner_minutes", 15)
    return continuity.new_task(store, ME, title=title, now=kw.pop("now", NOW), project_id=project, **kw)


def run(store, now=NOW, settings=None, **kw):
    s = continuity.settings_for(store, ME)
    s.update(settings or {})
    kw.setdefault("budget_minutes", 60)
    return focus.select_focus(continuity.tasks_for(store, ME), kw.pop("evidence", {}), s, now,
                              intents=store["intents"], **kw)


def start(name, store=None, urgent=False, project_id=None):
    return {"name": name, "project_id": project_id or continuity.idea_project_id(name), "urgent": urgent,
            "intent_id": continuity.intent_id(ME, name, NOW)}


def three_projects(store):
    for p in ("p1", "p2", "p3"):
        mk(store, f"Work {p}", p)


# --- The nine rows of the focus spec table ------------------------------------

def test_row1_idea_inspect_switch_or_reopen_never_challenges(store):
    three_projects(store)
    mk(store, "Fourth", "p4")
    # Opening the page, inspecting, switching tabs: no proposed start.
    assert run(store)["advice"] == {"show": False, "reason": "no_start"}
    # Reopening existing work, even over the limit.
    assert run(store, proposed_start=start("p4", project_id="p4"))["advice"]["reason"] == "existing_project"


def test_row2_fourth_project_offers_alternative_and_override(store):
    three_projects(store)
    r = run(store, proposed_start=start("New idea"))
    assert r["advice"]["show"] is True
    assert r["advice"]["count"] == 3 and r["advice"]["would_be"] == 4
    fit = focus.best_fitting_action(r)
    assert fit and fit["task"]["owner_minutes"] <= r["budget"]


def test_row3_agent_thread_without_input_is_excluded(store):
    three_projects(store)
    t = mk(store, "Agent work", "p4")
    continuity.hand_off(store, ME, t["id"], t["rev"], NOW)
    r = run(store)
    assert r["project_count"] == 3
    assert [x["id"] for x in r["with_agent"]] == [t["id"]]
    assert r["advice"]["show"] is False


def test_row4_decision_from_agent_adds_one_action_quietly(store):
    three_projects(store)
    t = mk(store, "Agent work", "p4")
    continuity.hand_off(store, ME, t["id"], t["rev"], NOW)
    before = run(store)
    # Claude asks a decision: the task comes back to the owner as a decision.
    t = continuity.take_back(store, ME, t["id"], t["rev"], NOW)
    continuity.update_fields(store, ME, t["id"], t["rev"], NOW, action_type="decision")
    after = run(store)
    assert after["action_count"] == before["action_count"] + 1
    assert after["over_limit"] is True
    # Over capacity, but nothing interrupts: no start, no advice.
    assert after["advice"] == {"show": False, "reason": "no_start"}


def test_row5_another_decision_in_same_project_increments_actions_only(store):
    three_projects(store)
    before = run(store)
    mk(store, "Second decision", "p2", action_type="decision")
    after = run(store)
    assert after["project_count"] == before["project_count"] == 3
    assert after["action_count"] == before["action_count"] + 1


def test_row6_waiting_on_person_excluded_until_follow_up_and_date_stays_visible(store):
    three_projects(store)
    t = mk(store, "Needs the treasurer", "p4", deadline={"date": "2026-12-20"})
    continuity.defer(store, ME, t["id"], t["rev"], NOW, "2026-12-18", waiting_on="[Staff Name]")
    r = run(store)
    assert r["project_count"] == 3
    assert [x["id"] for x in r["waiting_other"]] == [t["id"]]
    assert any(p["task"]["id"] == t["id"] for p in r["protected_dates"])
    # On the follow-up day (Austin time) it counts again.
    follow = datetime.datetime(2026, 12, 18, 6, 1, tzinfo=UTC)   # 00:01 Central
    assert run(store, now=follow)["project_count"] == 4
    just_before = datetime.datetime(2026, 12, 18, 5, 59, tzinfo=UTC)
    assert run(store, now=just_before)["project_count"] == 3


def test_row7_urgent_start_always_allowed(store):
    three_projects(store)
    r = run(store, proposed_start=start("Outage fix", urgent=True))
    assert r["advice"] == {"show": False, "reason": "urgent"}


def test_row8_incomplete_scan_shows_last_known_without_count_advice(store):
    three_projects(store)
    r = run(store, proposed_start=start("New idea"), evidence_complete=False,
            evidence_as_of="2026-12-10T12:00:00+00:00")
    assert r["advice"] == {"show": False, "reason": "incomplete_scan"}
    assert r["project_count"] == 3 and r["complete"] is False
    assert r["as_of"] == "2026-12-10T12:00:00+00:00"


@pytest.mark.parametrize("settings,reason", [
    ({"advice": False}, "advice_off"),
    ({"snoozed_until": "2026-12-20T00:00:00+00:00"}, "snoozed"),
])
def test_row9_snoozed_or_off_never_interrupts_but_keeps_dates(store, settings, reason):
    three_projects(store)
    mk(store, "Board packet", "p2", deadline={"date": "2026-12-19"})
    r = run(store, settings=settings, proposed_start=start("New idea"))
    assert r["advice"] == {"show": False, "reason": reason}
    assert [p["task"]["title"] for p in r["protected_dates"]] == ["Board packet"]


def test_expired_snooze_advises_again(store):
    three_projects(store)
    r = run(store, settings={"snoozed_until": "2026-12-01T00:00:00+00:00"}, proposed_start=start("New idea"))
    assert r["advice"]["show"] is True


def test_answered_intent_is_never_asked_again(store):
    three_projects(store)
    p = start("New idea")
    continuity.record_intent(store, p["intent_id"], "New idea", "start_anyway", NOW)
    assert run(store, proposed_start=p)["advice"]["reason"] == "same_intent"


def test_intent_resets_on_the_next_local_day():
    a = continuity.intent_id(ME, "New idea", datetime.datetime(2026, 12, 17, 5, 59, tzinfo=UTC))
    b = continuity.intent_id(ME, "  new   IDEA ", datetime.datetime(2026, 12, 17, 5, 0, tzinfo=UTC))
    c = continuity.intent_id(ME, "New idea", datetime.datetime(2026, 12, 17, 6, 0, tzinfo=UTC))
    assert a == b != c


def test_under_limit_needs_no_advice(store):
    mk(store, "One", "p1")
    assert run(store, proposed_start=start("Second"))["advice"]["reason"] == "under_limit"


# --- Budgets and picks --------------------------------------------------------

def test_45_minute_task_only_fits_the_60_minute_window(store):
    t = mk(store, "Long review", "p1", owner_minutes=45, action_type="review")
    for budget, fits in ((5, False), (20, False), (60, True)):
        r = run(store, budget_minutes=budget)
        assert (t["id"] in [p["task"]["id"] for p in r["picks"]]) is fits, budget
        assert r["too_long_for_budget"] == (0 if fits else 1)


def test_unknown_estimate_never_fits_but_is_counted(store):
    mk(store, "Explore", "p1", action_type="continue", owner_minutes=None)   # continue has no default minutes
    r = run(store, budget_minutes=60)
    assert r["picks"] == []
    assert r["unknown_estimates"] == 1 and r["known_minutes"] == 0


def test_at_most_three_picks_one_per_project(store):
    for p in ("p1", "p2", "p3", "p4"):
        mk(store, f"A {p}", p, owner_minutes=5)
        mk(store, f"B {p}", p, owner_minutes=5)
    picks = run(store, budget_minutes=20)["picks"]
    assert len(picks) == 3
    assert len({p["task"]["project_id"] for p in picks}) == 3


def test_pick_order_deadline_then_release_then_review(store):
    mk(store, "Plain", "p1", owner_minutes=5)
    review = mk(store, "Review", "p2", owner_minutes=5, action_type="review")
    rel = mk(store, "Answer", "p3", owner_minutes=5, action_type="decision")
    continuity.update_fields(store, ME, rel["id"], rel["rev"], NOW, others_waiting=True)
    due = mk(store, "Due today", "p4", owner_minutes=5, deadline={"date": "2026-12-16"})
    picks = run(store, budget_minutes=20)["picks"]
    assert [p["task"]["id"] for p in picks] == [due["id"], rel["id"], review["id"]]
    assert picks[0]["rank_reason"] == "Deadline at risk"


def test_known_minutes_never_include_agent_time(store):
    mk(store, "Mine", "p1", owner_minutes=15)
    t = mk(store, "Agent", "p2", owner_minutes=90)
    continuity.hand_off(store, ME, t["id"], t["rev"], NOW)
    assert run(store)["known_minutes"] == 15


def test_snoozed_task_drops_out_until_its_own_evidence_changes(store):
    t = mk(store, "Later", "p1", owner_minutes=5)
    ev = {"head_sha": "aaa", "pr": {"lifecycle": "draft"}}
    sig = continuity.evidence_signature(ev)
    continuity.defer(store, ME, t["id"], t["rev"], NOW, "2026-12-18", signature=sig)
    assert run(store, evidence={t["id"]: ev})["picks"] == []
    moved = {"head_sha": "bbb", "pr": {"lifecycle": "draft"}}
    assert [p["task"]["id"] for p in run(store, evidence={t["id"]: moved})["picks"]] == [t["id"]]


# --- Deadlines across local midnight and DST ---------------------------------

@pytest.mark.parametrize("due,last_before,first_at", [
    # Spring forward: midnight CST = 06:00 UTC.
    ("2026-03-08", datetime.datetime(2026, 3, 8, 5, 59, 59, tzinfo=UTC), datetime.datetime(2026, 3, 8, 6, 0, tzinfo=UTC)),
    # Fall back: midnight CDT = 05:00 UTC.
    ("2026-11-01", datetime.datetime(2026, 11, 1, 4, 59, 59, tzinfo=UTC), datetime.datetime(2026, 11, 1, 5, 0, tzinfo=UTC)),
    # The day after DST starts: midnight CDT = 05:00 UTC.
    ("2026-03-09", datetime.datetime(2026, 3, 9, 4, 59, 59, tzinfo=UTC), datetime.datetime(2026, 3, 9, 5, 0, tzinfo=UTC)),
])
def test_deadline_becomes_at_risk_exactly_at_local_midnight(store, due, last_before, first_at):
    t = mk(store, "Due", "p1", deadline={"date": due}, now=last_before - datetime.timedelta(days=3))
    assert focus.deadline_at_risk(t, last_before) is False
    assert focus.deadline_at_risk(t, first_at) is True


def test_lead_days_pull_risk_forward_and_week_out_is_only_a_reminder(store):
    t = mk(store, "Grant", "p1", deadline={"date": "2026-12-23", "lead_days": 2})
    assert focus.deadline_at_risk(t, NOW) is False
    r = run(store)
    assert r["protected_dates"][0]["days"] == 7 and r["protected_dates"][0]["at_risk"] is False
    assert focus.deadline_at_risk(t, datetime.datetime(2026, 12, 21, 6, 0, tzinfo=UTC)) is True


# --- Identity and evidence ---------------------------------------------------

def test_two_owners_with_the_same_repo_name_are_two_projects(store):
    import resolver
    a = resolver.repo_key({"owner": "personal", "name": "demo", "id": 101})
    b = resolver.repo_key({"owner": "org", "name": "demo", "id": 202})
    mk(store, "Personal", a, repo_key=a, repo_full_name="personal/demo")
    mk(store, "Org", b, repo_key=b, repo_full_name="org/demo")
    assert run(store)["project_count"] == 2


def inflight_row(full, branch, **kw):
    owner, name = full.split("/")
    return dict(owner=owner, repo=name, full_name=full, branch=branch, base="main", ahead_by=2,
                commits=[{"sha": "abc1234"}], **kw)


def test_evidence_complete_from_a_fresh_read(store):
    t = mk(store, "Billing", "p1", repo_full_name="personal/demo", branch="billing")
    cache = {"gathered_at": continuity.iso(NOW - datetime.timedelta(hours=3)),
             "items": [inflight_row("personal/demo", "billing", pr={"number": 7, "state": "open", "draft": True})]}
    ev, complete, as_of = focus.build_evidence([t], cache, {}, NOW)
    assert complete is True and as_of == cache["gathered_at"]
    assert ev[t["id"]]["pr"]["lifecycle"] == "draft"
    assert ev[t["id"]]["changes"] == ["PR #7 is a draft."]


def test_evidence_matches_owner_not_just_repo_name(store):
    t = mk(store, "Billing", "p1", repo_full_name="org/demo", branch="billing")
    cache = {"gathered_at": continuity.iso(NOW), "items": [inflight_row("personal/demo", "billing")]}
    ev, _, _ = focus.build_evidence([t], cache, {}, NOW)
    assert t["id"] not in ev


@pytest.mark.parametrize("cache", [
    None,
    {"gathered_at": continuity.iso(NOW - datetime.timedelta(days=3)), "items": []},
    {"gathered_at": continuity.iso(NOW), "items": [], "failed_repos": ["personal/demo"]},
    {"gathered_at": continuity.iso(NOW),
     "items": [inflight_row("personal/demo", "billing", stale_since="2026-12-10T00:00:00+00:00")]},
])
def test_stale_missing_or_partial_evidence_is_incomplete(store, cache):
    t = mk(store, "Billing", "p1", repo_full_name="personal/demo", branch="billing")
    ev, complete, _ = focus.build_evidence([t], cache, {}, NOW)
    assert complete is False
    if ev.get(t["id"]):
        assert ev[t["id"]]["complete"] is False


def test_stale_row_shows_its_own_observation_time(store):
    t = mk(store, "Billing", "p1", repo_full_name="personal/demo", branch="billing")
    cache = {"gathered_at": continuity.iso(NOW),
             "items": [inflight_row("personal/demo", "billing", stale_since="2026-12-10T00:00:00+00:00")]}
    ev, _, _ = focus.build_evidence([t], cache, {}, NOW)
    assert ev[t["id"]]["observed_at"] == "2026-12-10T00:00:00+00:00"
    card = continuity.return_card(t, ev[t["id"]], NOW)
    assert "couldn't be read" in card["changed"][0]


def test_duplicate_stored_report_counts_once(store):
    """Stage 3 stores one evidence entry per task, so reading the same
    report twice can't create a second owner action."""
    t = mk(store, "Billing", "p1", repo_full_name="personal/demo", branch="billing", action_type="review")
    stored = {"tasks": {t["id"]: {"observed_at": continuity.iso(NOW), "report": {"hash": "r1"}}}}
    first = run(store, evidence=focus.build_evidence([t], None, stored, NOW)[0])
    again = run(store, evidence=focus.build_evidence([t], None, stored, NOW)[0])
    assert first["action_count"] == again["action_count"] == 1


# --- Swaps ---------------------------------------------------------------------

def test_eligible_swaps_need_checkpoint_and_no_protected_or_agent_work(store):
    ok = mk(store, "Ready", "p1")
    continuity.save_checkpoint(store, ME, ok["id"], ok["rev"], NOW, "Resume at step 3")
    no_cp = mk(store, "No checkpoint", "p2")
    dated = mk(store, "Dated", "p3", deadline={"date": "2027-02-01"})
    continuity.save_checkpoint(store, ME, dated["id"], dated["rev"], NOW, "x")
    agent_proj = mk(store, "Mine", "p4")
    continuity.save_checkpoint(store, ME, agent_proj["id"], agent_proj["rev"], NOW, "x")
    other = mk(store, "Agent", "p4")
    continuity.hand_off(store, ME, other["id"], other["rev"], NOW)
    waiting = mk(store, "Others wait", "p5")
    w = continuity.save_checkpoint(store, ME, waiting["id"], waiting["rev"], NOW, "x")
    continuity.update_fields(store, ME, w["id"], w["rev"], NOW, others_waiting=True)
    ids = [t["id"] for t in focus.eligible_swaps(continuity.tasks_for(store, ME), NOW)]
    assert ids == [ok["id"]]
    assert no_cp["id"] not in ids
