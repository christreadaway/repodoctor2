"""Stage 4 long-tail cases. Open Focus tasks stay visible as compact cards
whatever Resume's 14-day window and the hosted packet caps (20 projects,
60 days) do: a long absence, a 61-day-old project, 21 active projects, a
run interrupted before its first push, a changed requirement, two tasks in
one repo, a stale device and a dead session link."""
import datetime
import re

import pytest

import app as app_mod
import continuity
import focus
import hosted
import models
import report
import resume

LOGIN = "tester"
NOW = continuity.now_utc()


def repo(owner, name, rid):
    return {"owner": owner, "name": name, "full_name": f"{owner}/{name}", "id": rid, "default_branch": "main",
            "html_url": f"https://github.com/{owner}/{name}", "pushed_at": "2026-12-15T00:00:00Z"}


REPOS = [repo("personal", f"proj{i:02d}", 1000 + i) for i in range(25)] + [repo("personal", "demo", 101)]


@pytest.fixture
def client(tmp_path, monkeypatch):
    for p in ("CONTINUITY_PATH", "CONTINUITY_EVIDENCE_PATH", "CONTINUITY_LOG_PATH", "PILOT_LOG_PATH",
              "INFLIGHT_PATH", "GROUPS_PATH", "_LEGACY_GROUPS_PATH", "PREFS_PATH", "TRACKERS_DIR",
              "SUMMARIES_PATH", "NEXTUP_LOG_PATH", "INFLIGHT_LOG_PATH"):
        monkeypatch.setattr(models, p, str(tmp_path / p.lower().strip("_")))
    monkeypatch.setattr(app_mod, "_scan_results", {"repos": REPOS, "scanned_at": continuity.iso(NOW)})
    models.save_inflight({"gathered_at": continuity.iso(NOW), "items": []})
    app_mod.app.config["TESTING"] = True
    c = app_mod.app.test_client()
    with c.session_transaction() as s:
        s["authenticated"] = True
        s["github_user"] = LOGIN
    return c


def seed(title, full, days_ago=0, **kw):
    """A task created and last touched `days_ago` days ago."""
    when = NOW - datetime.timedelta(days=days_ago)
    holder = {}

    def fn(s):
        t = continuity.new_task(s, LOGIN, title=title, now=when, repo_full_name=full,
                                repo_key=f"full:{full}", project_id=f"full:{full}", **kw)
        holder["t"] = t
    models.update_continuity(fn)
    return holder["t"]


def update(tid, **fields):
    def fn(s):
        s["tasks"][tid].update(fields)
    models.update_continuity(fn)


def test_long_absence_keeps_the_card_and_checkpoint(client):
    assert resume.RECENT_DAYS == 14
    t = seed("Roster export", "personal/demo", days_ago=30, owner_minutes=15)
    update(t["id"], checkpoint={"text": "Stopped at the totals check", "at": continuity.iso(NOW - datetime.timedelta(days=30)),
                                "machine": "office-mac"})
    body = client.get("/next").data.decode()
    assert "Roster export" in body
    body = client.get(f"/next?task={t['id']}").data.decode()
    assert "Stopped at the totals check" in body and "office-mac" in body


def test_61_day_old_project_still_on_phone_and_strip(client):
    assert hosted.PACKET_MAX_AGE_DAYS == 60
    seed("Old grant report", "personal/proj01", days_ago=61, owner_minutes=5,
         deadline={"date": (continuity.local_date(NOW) + datetime.timedelta(days=3)).isoformat()})
    assert "Old grant report" in client.get("/next").data.decode()
    with app_mod.app.test_request_context("/"):
        app_mod.session["github_user"] = LOGIN
        d = app_mod._focus_digest()
    assert [x["title"] for x in d["dates"]] == ["Old grant report"]


def test_21_active_projects_all_listed(client):
    assert hosted.PACKET_LIMIT == 20
    ts = [seed(f"Task {i:02d}", f"personal/proj{i:02d}", owner_minutes=5) for i in range(21)]
    body = client.get("/next").data.decode()
    assert "All open tasks (21)" in body
    for t in ts:
        assert t["ref"] in body
    assert "21 / 3 projects" in body


def test_run_interrupted_before_first_push(client):
    t = seed("Billing fix", "personal/demo", branch="claude/billing")
    store = models.get_continuity()
    models.update_continuity(lambda s: continuity.hand_off(s, LOGIN, t["id"], store["tasks"][t["id"]]["rev"], NOW))
    t = models.get_continuity()["tasks"][t["id"]]
    assert report.agent_status(t, None, NOW) == "Sent · start unconfirmed"
    assert report.agent_status(t, None, NOW + datetime.timedelta(hours=25)) == "No recent update"
    body = client.get(f"/next?task={t['id']}").data.decode()
    assert "Sent · start unconfirmed" in body
    assert "No evidence the assignment started" in body
    assert "TAKE IT BACK" in body
    # The workload doesn't count it, and nothing offers to relaunch it.
    assert "0 / 3 projects" in body and "RELAUNCH" not in body.upper().replace("RELAUNCHES", "")


def test_changed_requirement_updates_the_handoff(client):
    t = seed("Export format", "personal/demo", acceptance=["CSV opens in Excel"])
    s = models.get_continuity()
    models.update_continuity(lambda st: continuity.decide(st, LOGIN, t["id"], s["tasks"][t["id"]]["rev"], NOW, "Use CSV"))
    s = models.get_continuity()
    models.update_continuity(lambda st: continuity.decide(st, LOGIN, t["id"], s["tasks"][t["id"]]["rev"], NOW,
                                                          "Use XLSX instead", supersedes="d1"))
    s = models.get_continuity()
    models.update_continuity(lambda st: continuity.update_fields(st, LOGIN, t["id"], s["tasks"][t["id"]]["rev"], NOW,
                                                                 acceptance=["XLSX opens in Excel"]))
    h = continuity.build_handoff(models.get_continuity()["tasks"][t["id"]])
    assert "- Use XLSX instead" in h and "- Use CSV" not in h
    assert "- XLSX opens in Excel" in h and "CSV opens" not in h


def test_two_open_tasks_in_one_repo(client):
    a = seed("Fix login", "personal/demo", branch="login", owner_minutes=5)
    b = seed("Fix export", "personal/demo", branch="export", owner_minutes=5)
    r = focus.select_focus(continuity.tasks_for(models.get_continuity(), LOGIN), {}, continuity.settings_for(
        models.get_continuity(), LOGIN), NOW, budget_minutes=20)
    assert r["project_count"] == 1 and r["action_count"] == 2
    assert len(r["picks"]) == 1   # one pick per project
    with app_mod.app.test_request_context("/"):
        app_mod.session["github_user"] = LOGIN
        idx = app_mod._focus_tasks_index(models.get_continuity())
    assert idx["full:personal/demo|b|login"] == a["id"] and idx["full:personal/demo|b|export"] == b["id"]


def test_stale_device_shows_where_and_when(client):
    t = seed("Report", "personal/demo", branch="report")
    update(t["id"], checkpoint={"text": "Halfway through", "at": "2026-11-01T15:00:00+00:00", "machine": "home-pc"})
    models.save_inflight({"gathered_at": continuity.iso(NOW), "failed_repos": ["personal/demo"], "items": [
        {"owner": "personal", "repo": "demo", "full_name": "personal/demo", "branch": "report", "base": "main",
         "ahead_by": 1, "commits": [{"sha": "abc1234"}], "stale_since": "2026-12-01T00:00:00+00:00"}]})
    body = client.get(f"/next?task={t['id']}").data.decode()
    assert "home-pc" in body and "Halfway through" in body
    assert "couldn&#39;t be read" in body or "couldn't be read" in body
    assert "counts may be off" in body


def test_dead_or_tampered_session_link_never_renders(client):
    t = seed("Linked", "personal/demo")
    update(t["id"], session_urls=["javascript:alert(1)"])
    body = client.get(f"/next?task={t['id']}").data.decode()
    assert "javascript:alert" not in body
    update(t["id"], session_urls=["https://claude.ai/code/session_01AbCdEfGhIjKlMnOpQrStUv"])
    body = client.get(f"/next?task={t['id']}").data.decode()
    assert 'href="https://claude.ai/code/session_01AbCdEfGhIjKlMnOpQrStUv"' in body


def test_resume_shows_focus_card_selected_first(client):
    a = seed("First task", "personal/demo")
    b = seed("Second task", "personal/demo")
    seed("Other repo task", "personal/proj01")
    import unittest.mock as um
    packet = {"repo": REPOS[-1], "built_at": continuity.iso(NOW), "history": {}, "errors": [], "inflight": [],
              "tracker_actions": [], "first_prompt": "", "session_url": "", "other_sessions": []}
    with um.patch.object(app_mod, "_build_resume_packet", return_value=(packet, None)), \
            um.patch.object(resume, "compose_markdown", return_value=""):
        r = client.get(f"/resume/personal/demo?task={b['id']}")
    body = r.data.decode()
    assert r.status_code == 200
    assert body.index("Second task") < body.index("First task")
    assert "Other repo task" not in body and "OPEN IN NEXT UP" in body
