"""Proposed acceptance tests for RepoDoctor2 at 27a8f48.
Copy into tests/ and run python -m pytest tests/test_work_continuity.py -q.
Expected to fail before fixes. No network, real accounts or persistent writes.
"""
from unittest.mock import Mock
import pytest
import app
import github_client
import inflight
import models
import nextup
import resume
import sessions
import tracker_data

REPO = dict(owner="personal", name="demo", id=101, default_branch="main")
ORG = dict(REPO, owner="org", id=202)
LINK = "https://claude.ai/code/session_01NewNewNewNewNewNewNew01"


def action(key="N1", status="blocked", **extra):
    return dict(id=key, title="Reconcile rosters", status=status, priority="P0",
                status_note="Awaiting decision" if status=="blocked" else "", **extra)


def queue(*rows):
    return nextup.build_do_next([], {"personal/demo": {"next_actions":list(rows)}},
                                {}, [REPO])["items"]


def test_no_unrelated_session_as_primary():
    a = dict(branch="billing",kind="finish",base="main",topic="billing")
    b = dict(branch="calendar",kind="continue",base="main",topic="calendar",session_url=LINK)
    packet = dict(repo=REPO,inflight=[a,b])
    assert "billing" in resume.suggest_first_prompt(packet)
    assert not resume.primary_session(packet)["session_url"]


def test_blocked_work_is_not_a_start_instruction():
    packet = dict(repo=REPO,tracker_actions=[action()])
    assert "start tracker action N1" not in resume.suggest_first_prompt(packet)


@pytest.mark.parametrize("status", ["blocked","awaiting_deploy"])
def test_old_prompt_cannot_override_user_status(status):
    old = "Implement the entire feature from scratch and open a PR."
    assert queue(action(status=status,prompt=old))[0]["prompt"] != old


def test_prerequisite_blocks_next_action():
    items = queue(action(), action("N2","todo",depends_on=["N1"]))
    assert not any(i["title"].startswith("N2 ") and i["tier"] in ("p0","p1") for i in items)


def test_unattributed_legacy_summary_stays_unassigned():
    result = nextup.build_do_next([],{},{"demo":{"next_steps":["Fix rosters"]}},[REPO,ORG])
    assert not any(i["tier"]=="planned" for i in result["items"])


def session(repo):
    window = sessions.resolve_window({"date":"2026-12-08"})
    return sessions._build_session(repo,"feature",False,[],window,None,1,0)


def test_same_name_projects_have_distinct_recap_identity():
    a,b = session(REPO),session(ORG)
    assert a["token"] != b["token"]
    assert a["recap_key"] != b["recap_key"]


def test_pr_lifecycle_change_invalidates_sha_only_summary():
    old = {"_source_sha":"abc","headline":"Ready to review"}
    now = dict(session(REPO),last_sha="abc",pr={"number":2,"merged":True,"state":"closed"})
    assert sessions.is_recap_stale(old, now)


def test_draft_is_not_merge_ready_in_yesterday():
    pr = sessions._pr_view(dict(number=3,state="open",draft=True,base={"ref":"main"}))
    assert sessions.classify_next({"pr":pr,"ahead_by":1})[0] != "merge"


def test_read_failure_is_not_empty_success(monkeypatch):
    client = github_client.GitHubClient("fixture")
    monkeypatch.setattr(client,"_get",Mock(return_value=Mock(status_code=503)))
    result = inflight.gather_inflight(client,[REPO],scan_fresh=False)
    assert "personal/demo" in result["failed_repos"]


def test_release_pr_does_not_disappear_against_main():
    client = Mock()
    client.get_branches.return_value = [{"name":"feature"}]
    client.get_pulls.side_effect = [[dict(number=5,state="open",head={"ref":"feature"},
                                          base={"ref":"release"})],[]]
    client.compare_branches.side_effect = lambda owner,name,base,head: dict(
        ahead_by=int(base=="release"),behind_by=0,commits=[])
    rows = inflight.gather_repo_inflight(client,REPO)
    assert any(i["pr"] and i["pr"]["number"]==5 and i["kind"]!="complete" for i in rows)


def test_manual_decision_survives_omitted_generated_row(monkeypatch):
    prior = tracker_data.empty_tracker("personal","demo")
    prior["next_actions"] = [action()]
    saved = [prior]
    monkeypatch.setattr(models,"get_tracker",lambda *args:saved[-1])
    monkeypatch.setattr(models,"save_tracker",lambda owner,name,obj:saved.append(obj))
    app._save_generated_tracker("personal","demo",tracker_data.empty_tracker("personal","demo"),prior)
    assert any(x["id"]=="N1" and x["status_note"]=="Awaiting decision"
               for x in saved[-1]["next_actions"])
