"""Focus routes through the Flask client: create, decide, park, swap, undo,
the new-project challenge (once per intent, never on a reload or second
tab), refusals, GETs that never write, the debug and pilot pages, and the
privacy boundary for the portfolio export."""
import datetime
import json
import os
import re

import pytest

import app as app_mod
import continuity
import models

LOGIN = "tester"
PATHS = ("CONTINUITY_PATH", "CONTINUITY_EVIDENCE_PATH", "CONTINUITY_LOG_PATH", "PILOT_LOG_PATH",
         "INFLIGHT_PATH", "GROUPS_PATH", "_LEGACY_GROUPS_PATH", "PREFS_PATH", "TRACKERS_DIR",
         "SUMMARIES_PATH", "NEXTUP_LOG_PATH", "INFLIGHT_LOG_PATH")


def repo(owner, name, rid):
    return {"owner": owner, "name": name, "full_name": f"{owner}/{name}", "id": rid, "default_branch": "main",
            "html_url": f"https://github.com/{owner}/{name}", "pushed_at": "2026-12-15T00:00:00Z"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    for p in PATHS:
        monkeypatch.setattr(models, p, str(tmp_path / p.lower().strip("_")))
    now = datetime.datetime.now(datetime.timezone.utc)
    monkeypatch.setattr(app_mod, "_scan_results", {
        "repos": [repo("personal", "demo", 101), repo("org", "demo", 202), repo("personal", "alpha", 303),
                  repo("personal", "beta", 404), repo("personal", "gamma", 505)],
        "scanned_at": now.isoformat()})
    models.save_inflight({"gathered_at": now.isoformat(), "items": [], "failed_repos": []})
    app_mod.app.config["TESTING"] = True
    c = app_mod.app.test_client()
    with c.session_transaction() as s:
        s["authenticated"] = True
        s["github_user"] = LOGIN
    return c


def store():
    return models.get_continuity()


def tasks():
    return continuity.tasks_for(store(), LOGIN)


def make(client, title="Task", full_name="", **form):
    r = client.post("/focus/task", data={"title": title, "full_name": full_name, **form})
    assert r.status_code == 302, r.data
    return max(tasks(), key=lambda t: t["created_at"] + t["id"]) if tasks() else None


def act(client, t, action, **form):
    t = store()["tasks"][t["id"]]
    return client.post(f"/focus/task/{t['id']}/{action}", data={"rev": t["rev"], **form})


def flashes(client):
    with client.session_transaction() as s:
        return [m for _, m in s.get("_flashes", [])]


def three_projects(client):
    for name in ("alpha", "beta", "gamma"):
        make(client, f"Work {name}", f"personal/{name}", owner_minutes="15")


# --- Basics ----------------------------------------------------------------

def test_next_renders_strip_empty_and_with_task(client):
    body = client.get("/next").data.decode()
    assert "What deserves your time?" in body
    t = make(client, "Fix roster export", "personal/demo", owner_minutes="5", next_action="Check the totals")
    body = client.get(f"/next?task={t['id']}").data.decode()
    assert t["ref"] in body and "Fix roster export" in body and "Check the totals" in body
    assert "COPY HANDOFF" in body


def test_create_from_do_next_selects_existing_instead_of_duplicating(client):
    a = make(client, "A", "personal/demo", branch="roster")
    make(client, "A again", "personal/demo", branch="roster")
    assert len(tasks()) == 1 and store()["active"][LOGIN] == a["id"]


def test_unknown_or_ambiguous_repo_is_refused(client):
    client.post("/focus/task", data={"title": "x", "full_name": "personal/nope"})
    assert tasks() == []
    client.post("/focus/task", data={"title": "x", "full_name": "demo"})   # two owners use "demo"
    assert tasks() == []
    assert any("isn't in the latest scan" in m for m in flashes(client))


def test_same_name_repos_are_separate_projects(client):
    make(client, "P", "personal/demo")
    make(client, "O", "org/demo")
    assert len({t["project_id"] for t in tasks()}) == 2


def test_decide_checkpoint_and_stale_rev_conflict(client):
    t = make(client, "Decide", "personal/demo", action_type="decide")
    assert act(client, t, "decide", text="Keep the CSV format").status_code == 302
    r = client.post(f"/focus/task/{t['id']}/checkpoint", data={"rev": 1, "text": "old tab"})
    assert r.status_code == 302
    got = store()["tasks"][t["id"]]
    assert got["checkpoint"]["text"] == "" and got["decisions"][0]["text"] == "Keep the CSV format"
    assert store()["conflicts"][-1]["attempted"]["text"] == "old tab"
    assert any("changed since this page was loaded" in m for m in flashes(client))
    body = client.get(f"/next?task={t['id']}").data.decode()
    assert "weren&#39;t applied" in body or "weren't applied" in body


def test_unknown_action_404_and_missing_task_flash(client):
    t = make(client, "T")
    assert client.post(f"/focus/task/{t['id']}/explode", data={"rev": 1}).status_code == 404
    client.post("/focus/task/t_nope/decide", data={"rev": 1, "text": "x"})
    assert any("no longer exists" in m for m in flashes(client))


def test_other_login_cannot_edit(client):
    t = make(client, "Mine")
    with client.session_transaction() as s:
        s["github_user"] = "someone-else"
    client.post(f"/focus/task/{t['id']}/cancel", data={"rev": 1, "reason": "x"})
    assert store()["tasks"][t["id"]]["state"] == "open"


def test_park_undo_and_restore(client):
    t = make(client, "Park me", "personal/demo")
    act(client, t, "park", checkpoint="Pick up at step 3")
    assert store()["tasks"][t["id"]]["state"] == "parked"
    uid = continuity.latest_undo(store(), LOGIN)["id"]
    client.post("/focus/undo", data={"undo_id": uid})
    assert store()["tasks"][t["id"]]["state"] == "open"
    act(client, t, "park", checkpoint="again")
    act(client, t, "restore")
    assert store()["tasks"][t["id"]]["state"] == "open"


def test_verify_refuses_partial_close(client):
    t = make(client, "Check", acceptance="One\nTwo", action_type="verify")
    act(client, t, "verify", checked="0", close="1")
    assert store()["tasks"][t["id"]]["state"] == "open"
    assert any("Check every acceptance item" in m for m in flashes(client))
    client.post(f"/focus/task/{t['id']}/verify",
                data={"rev": store()["tasks"][t["id"]]["rev"], "checked": ["0", "1"], "close": "1"})
    assert store()["tasks"][t["id"]]["state"] == "done"


def test_edit_fields(client):
    t = make(client, "Old title")
    act(client, t, "edit", title="New title", owner_minutes="45", acceptance="A\n\nB", deadline="2027-01-10",
        lead_days="3", pinned="1")
    got = store()["tasks"][t["id"]]
    assert (got["title"], got["owner_minutes"], got["acceptance"], got["pinned"]) == ("New title", 45, ["A", "B"], True)
    assert got["deadline"]["date"] == "2027-01-10" and got["deadline"]["lead_days"] == 3


# --- The challenge -------------------------------------------------------------

def test_start_under_limit_just_starts(client):
    client.post("/focus/start", data={"name": "personal/alpha"})
    assert [t["repo_full_name"] for t in tasks()] == ["personal/alpha"]


def test_fourth_start_challenges_with_four_choices_in_order(client):
    three_projects(client)
    r = client.post("/focus/start", data={"name": "Volunteer portal"})
    body = r.data.decode()
    assert r.status_code == 200 and "Before you add another project" in body
    i_open, i_save, i_anyway = (body.index(f'name="choice" value="{c}"') for c in ("open", "save", "anyway"))
    assert i_open < i_save < i_anyway
    assert len(tasks()) == 3   # nothing started yet
    assert models.tail_continuity_log(5)[-1]["event"] in ("start_check", "view")


def test_start_anyway_then_reload_and_second_tab_never_ask_again(client):
    three_projects(client)
    client.post("/focus/start", data={"name": "Volunteer portal"})
    client.post("/focus/start", data={"name": "Volunteer portal", "choice": "anyway"})
    assert len(tasks()) == 4
    # Reload (re-POST) and a second tab that still shows the dialog.
    for data in ({"name": "Volunteer portal"}, {"name": "volunteer  PORTAL", "choice": "anyway"}):
        r = client.post("/focus/start", data=data)
        assert r.status_code == 302
    assert len(tasks()) == 4


def test_saved_idea_is_not_asked_again_today(client):
    three_projects(client)
    client.post("/focus/start", data={"name": "Volunteer portal", "choice": "save"})
    assert [i["name"] for i in store()["ideas"]] == ["Volunteer portal"]
    r = client.post("/focus/start", data={"name": "Volunteer portal"})
    assert r.status_code == 302 and len(tasks()) == 4
    assert store()["ideas"] == []    # starting it takes it off the idea list


def test_open_fitting_choice_saves_idea_and_selects(client):
    three_projects(client)
    target = tasks()[0]
    client.post("/focus/start", data={"name": "Volunteer portal", "choice": "open", "task_id": target["id"]})
    s = store()
    assert s["active"][LOGIN] == target["id"] and [i["name"] for i in s["ideas"]] == ["Volunteer portal"]
    assert len(tasks()) == 3


def test_swap_and_undo(client):
    three_projects(client)
    out = tasks()[0]
    act(client, out, "checkpoint", text="Resume at step 2")
    out = store()["tasks"][out["id"]]
    body = client.post("/focus/start", data={"name": "Volunteer portal"}).data.decode()
    assert 'value="swap"' in body and out["id"] in body
    client.post("/focus/start", data={"name": "Volunteer portal", "choice": "swap", "out_id": out["id"],
                                      "out_rev": out["rev"], "checkpoint": "Resume at step 2"})
    s = store()
    assert s["tasks"][out["id"]]["state"] == "parked" and len(tasks()) == 4
    client.post("/focus/undo", data={"undo_id": continuity.latest_undo(s, LOGIN)["id"]})
    assert store()["tasks"][out["id"]]["state"] == "open" and len(tasks()) == 3


def test_swap_against_a_concurrent_edit_keeps_the_idea(client):
    three_projects(client)
    out = tasks()[0]
    act(client, out, "checkpoint", text="tab B")
    client.post("/focus/start", data={"name": "Volunteer portal", "choice": "swap", "out_id": out["id"],
                                      "out_rev": 1, "checkpoint": "tab A"})
    s = store()
    assert s["tasks"][out["id"]]["state"] == "open" and len(tasks()) == 3
    assert [i["name"] for i in s["ideas"]] == ["Volunteer portal"]
    assert s["conflicts"][-1]["task_id"] == out["id"]


@pytest.mark.parametrize("data", [
    {"name": "Outage fix", "urgent": "1"},
])
def test_urgent_start_is_never_questioned_and_parks_nothing(client, data):
    three_projects(client)
    r = client.post("/focus/start", data=data)
    assert r.status_code == 302
    assert len(tasks()) == 4 and all(t["state"] == "open" for t in tasks())


def test_advice_off_and_snooze_skip_the_challenge(client):
    three_projects(client)
    client.post("/focus/settings", data={"advice": "0"})
    assert client.post("/focus/start", data={"name": "One"}).status_code == 302
    client.post("/focus/settings", data={"advice": "1", "snooze_days": "7"})
    assert client.post("/focus/start", data={"name": "Two"}).status_code == 302
    client.post("/focus/settings", data={"snooze_days": "0"})
    assert client.post("/focus/start", data={"name": "Three"}).status_code == 200


def test_stale_scan_never_challenges(client):
    three_projects(client)
    models.save_inflight({"gathered_at": "2026-01-01T00:00:00+00:00", "items": []})
    assert client.post("/focus/start", data={"name": "New"}).status_code == 302
    assert "counts may be off" in client.get("/next").data.decode()


def test_settings_limit(client):
    client.post("/focus/settings", data={"limit": "5", "landing": "next"})
    s = continuity.settings_for(store(), LOGIN)
    assert s["limit"] == 5 and s["landing"] == "next"


# --- GETs never write -----------------------------------------------------------

def test_every_focus_get_leaves_the_store_byte_identical(client):
    t = make(client, "T", "personal/demo", acceptance="A")
    act(client, t, "decide", text="x")
    path = models.CONTINUITY_PATH
    before = open(path, "rb").read()
    mtime = os.stat(path).st_mtime_ns
    for url in ("/next", f"/next?task={t['id']}", f"/next?task={t['id']}&budget=5", "/next/debug",
                "/next/pilot", "/next/export.md", f"/next/export.md?task={t['id']}", "/review"):
        r = client.get(url)
        assert r.status_code in (200, 302), url
    assert open(path, "rb").read() == before and os.stat(path).st_mtime_ns == mtime


def test_get_with_no_store_does_not_create_one(client):
    client.get("/next")
    client.get("/next/debug")
    assert not os.path.exists(models.CONTINUITY_PATH)


# --- Debug, pilot, export, privacy ----------------------------------------------

def test_debug_page_has_selector_output_and_no_decision_text(client):
    t = make(client, "Debug me", "personal/demo", owner_minutes="5")
    act(client, t, "decide", text="SECRET-DECISION-TEXT")
    act(client, store()["tasks"][t["id"]], "checkpoint", text="SECRET-CHECKPOINT")
    body = client.get("/next/debug").data.decode()
    assert "COPY FOR CLAUDE CODE" in body and t["ref"] in body and "project_count" in body
    assert "SECRET-DECISION-TEXT" not in body and "SECRET-CHECKPOINT" not in body
    log = open(models.CONTINUITY_LOG_PATH).read()
    assert "SECRET-DECISION-TEXT" not in log and "SECRET-CHECKPOINT" not in log


def test_pilot_log_has_codes_not_text_and_pilot_page_renders(client):
    client.get("/next")
    t = make(client, "Pilot", "personal/demo")
    client.post(f"/focus/task/{t['id']}/decide", data={"rev": 1, "text": "PILOT-SECRET", "opened_at": "1"})
    body = client.get("/next/pilot").data.decode()
    assert "Focus pilot" in body and "tasks completed" in body
    raw = open(models.PILOT_LOG_PATH).read()
    assert "PILOT-SECRET" not in raw and '"open_next"' in raw and '"first_action"' in raw


def test_export_md_carries_selected_task(client):
    t = make(client, "Export me", "personal/demo")
    md = client.get(f"/next/export.md?task={t['id']}").data.decode()
    assert md.startswith(f"## Selected task {t['ref']}: Export me")


def test_portfolio_export_never_reads_continuity(client):
    t = make(client, "Private", "personal/demo")
    act(client, t, "decide", text="PORTFOLIO-SECRET-DECISION")
    import portfolio
    src = open(portfolio.__file__).read()
    assert "continuity" not in src
    for url in ("/portfolio/export.md", "/portfolio/export", "/portfolio"):
        r = client.get(url)
        if r.status_code == 200:
            assert "PORTFOLIO-SECRET-DECISION" not in r.data.decode(), url


def test_do_next_row_shows_work_on_this_then_in_focus(client):
    models.save_inflight({"gathered_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "items": [
        {"repo": "alpha", "owner": "personal", "full_name": "personal/alpha", "branch": "claude/feature-x",
         "kind": "finish", "topic": "alpha finish", "base": "main", "pr": None, "ahead_by": 2, "text": "t",
         "last_activity_at": "2026-12-15T00:00:00Z", "age_days": 1, "branch_url": "", "session_url": ""}]})
    body = client.get("/next").data.decode()
    assert "WORK ON THIS" in body
    m = re.search(r'name="full_name" value="([^"]+)"[\s\S]*?name="branch" value="([^"]+)"', body)
    assert m and m.group(1) == "personal/alpha" and m.group(2) == "claude/feature-x"
    make(client, "personal/alpha finish", "personal/alpha", branch="claude/feature-x", action_type="finish")
    assert "IN FOCUS" in client.get("/next").data.decode()


def test_landing_preference(client):
    client.post("/focus/settings", data={"landing": "next"})
    with app_mod.app.test_request_context():
        from flask import session as fsession
        fsession["github_user"] = LOGIN
        assert app_mod._landing_url() == "/next"


def test_root_lands_on_next_only_for_a_fresh_open(client):
    assert client.get("/").status_code == 200
    client.post("/focus/settings", data={"landing": "next"})
    r = client.get("/")
    assert r.status_code == 302 and r.headers["Location"].endswith("/next")
    assert client.get("/", headers={"Referer": "http://127.0.0.1:5001/next"}).status_code == 200
