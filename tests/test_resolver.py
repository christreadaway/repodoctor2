"""Stage 1 of the continuity plan: the same answer on every screen.

Synthetic fixtures only (personal/demo and org/demo). No network.
"""
import datetime
from unittest.mock import Mock, patch

import pytest

import app as app_module
import github_client as gh
import inflight
import models
import nextup
import resolver
import resume
import sessions
import snapshot
import tracker_data

PERSONAL = dict(owner="personal", name="demo", full_name="personal/demo", id=101, default_branch="main",
                html_url="https://github.com/personal/demo")
ORG = dict(owner="org", name="demo", full_name="org/demo", id=202, default_branch="main",
           html_url="https://github.com/org/demo")
SOLO = dict(owner="personal", name="solo", full_name="personal/solo", id=303, default_branch="main")
NOW = datetime.datetime(2026, 12, 16, 15, 0, tzinfo=datetime.timezone.utc)


def _pr(number, head, base="main", **extra):
    return dict(number=number, state="open", title=f"PR {number}", html_url=f"https://github.com/x/pull/{number}",
                head={"ref": head, "sha": f"sha-{head}"}, base={"ref": base}, body="", **extra)


# --- identity ------------------------------------------------------------------

def test_repo_key_prefers_id_and_never_uses_bare_name():
    assert resolver.repo_key(PERSONAL) == "id:101"
    assert resolver.repo_key(dict(owner="A", name="B")) == "full:a/b"
    assert resolver.repo_key({"name": "demo"}) == ""
    assert resolver.repo_key(dict(PERSONAL, id=True)) == "full:personal/demo"  # bool is not an id


def test_ambiguous_names_and_find_repo():
    repos = [PERSONAL, ORG, SOLO]
    assert resolver.ambiguous_names(repos) == {"demo"}
    assert resolver.find_repo(repos, full_name="ORG/demo") is ORG
    assert resolver.find_repo(repos, key="id:101") is PERSONAL
    assert resolver.find_repo(repos) is None


def test_lookup_by_repo_never_attributes_a_shared_bare_name():
    store = {"demo": {"x": 1}, "org/demo": {"x": 2}, "solo": {"x": 3}}
    shared = {"demo"}
    assert resolver.lookup_by_repo(store, ORG, shared) == {"x": 2}
    assert resolver.lookup_by_repo(store, PERSONAL, shared) is None
    assert resolver.lookup_by_repo(store, SOLO, shared) == {"x": 3}


# --- two owners, either scan order -----------------------------------------------

@pytest.mark.parametrize("order", [(PERSONAL, ORG), (ORG, PERSONAL)])
def test_do_next_planned_steps_same_owner_in_either_scan_order(order):
    summaries = {"org/demo": {"next_steps": ["Ship org thing"]}, "demo": {"next_steps": ["Legacy"]}}
    result = nextup.build_do_next([], {}, summaries, list(order))
    planned = [i for i in result["items"] if i["tier"] == "planned"]
    assert [(i["owner"], i["title"]) for i in planned] == [("org", "Ship org thing")]
    assert result["unassigned"] == ["demo"]
    assert planned[0]["repo_key"] == "id:202"


@pytest.mark.parametrize("order", [(PERSONAL, ORG), (ORG, PERSONAL)])
def test_session_tokens_and_recap_keys_are_owner_specific(order):
    window = sessions.resolve_window({"date": "2026-12-08"})
    built = [sessions._build_session(r, "feature", False, [], window, None, 1, 0) for r in order]
    assert len({b["token"] for b in built}) == 2
    assert {sessions.decode_token(b["token"])[0] for b in built} == {"personal/demo", "org/demo"}
    assert all("2026-12-08" in b["recap_key"] for b in built)


@pytest.fixture
def client():
    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as c:
        with c.session_transaction() as s:
            s["authenticated"] = True
            s["github_user"] = "tester"
        yield c


@pytest.mark.parametrize("order", [(PERSONAL, ORG), (ORG, PERSONAL)])
def test_summarize_route_picks_the_owner_named_in_the_token(client, order, monkeypatch):
    monkeypatch.setattr(app_module, "_scan_results", {"repos": [dict(r) for r in order]})
    monkeypatch.setattr(app_module, "_github_client", Mock())
    monkeypatch.setattr(app_module, "_credentials", {"anthropic_key": "k"})
    seen = []

    def gather(client_, repo, branch, window):
        seen.append(repo["full_name"])
        return None  # "gone": nothing to summarize, no AI call

    monkeypatch.setattr(app_module.sessions, "gather_one_session", gather)
    tok = sessions.session_token("org/demo", "feature")
    assert client.post(f"/api/yesterday/summarize/{tok}", json={}).status_code == 200
    assert seen == ["org/demo"]


def test_bare_name_lookup_refuses_a_shared_name(monkeypatch):
    monkeypatch.setattr(app_module, "_scan_results", {"repos": [PERSONAL, ORG, SOLO]})
    assert app_module._find_repo_by_name("demo") is None
    assert app_module._find_repo_by_name("org/demo")["id"] == 202
    assert app_module._find_repo_by_name("solo")["id"] == 303
    assert app_module._store_key(ORG) == "org/demo"
    assert app_module._store_key(SOLO) == "solo"


def test_projects_summary_route_accepts_owner_and_name(client, monkeypatch):
    monkeypatch.setattr(app_module, "_scan_results", {"repos": [PERSONAL, ORG]})
    monkeypatch.setattr(app_module, "_github_client", Mock())
    monkeypatch.setattr(app_module, "_credentials", {"anthropic_key": "k"})
    got = []
    monkeypatch.setattr(app_module, "_generate_summary_for_repo", lambda c, cr, repo: got.append(repo["id"]))
    assert client.post("/api/projects/summary/demo").status_code == 404
    assert client.post("/api/projects/summary/org%2Fdemo").status_code == 200
    assert got == [202]


# --- PR lifecycle and recap staleness -------------------------------------------

def _session_with(pr, sha="abc"):
    window = sessions.resolve_window({"date": "2026-12-08"})
    return dict(sessions._build_session(PERSONAL, "feature", False, [], window, pr, 1, 0), last_sha=sha)


def test_recap_goes_stale_when_draft_becomes_ready_with_same_head():
    draft = resolver.pr_view(_pr(4, "feature", draft=True))
    ready = resolver.pr_view(_pr(4, "feature"))
    recap = {"_source_sha": "abc", "_fingerprint": resolver.recap_fingerprint(_session_with(draft))}
    assert not sessions.is_recap_stale(recap, _session_with(draft))
    assert sessions.is_recap_stale(recap, _session_with(ready))


def test_recap_goes_stale_when_open_pr_merges_with_same_head():
    opened = resolver.pr_view(_pr(4, "feature"))
    merged = resolver.pr_view(dict(_pr(4, "feature"), state="closed", merged_at="2026-12-09T00:00:00Z"))
    recap = {"_source_sha": "abc", "_fingerprint": resolver.recap_fingerprint(_session_with(opened))}
    assert sessions.is_recap_stale(recap, _session_with(merged))
    # A legacy recap (sha only) written while the PR was open stays fresh.
    assert not sessions.is_recap_stale({"_source_sha": "abc"}, _session_with(opened))


def test_window_identity_uses_the_real_date_not_the_preset_word():
    win = sessions.resolve_window({})
    assert win.key == "yesterday"
    assert sessions.window_identity(win).startswith("yesterday:20")


def test_legacy_recap_used_only_for_unshared_name():
    s1 = _session_with(None)
    legacy = s1["legacy_recap_key"]
    recaps = {legacy: {"_source_sha": "abc", "headline": "Old"}}
    sess = [dict(s1)]
    sessions.attach_recaps(sess, recaps)
    assert sess[0]["recap"]["headline"] == "Old"
    sess = [dict(s1)]
    sessions.attach_recaps(sess, recaps, ambiguous={"demo"})
    assert sess[0]["recap"] is None and sess[0]["needs_summary"]


# --- partial reads --------------------------------------------------------------

def _resp(code, body=None):
    r = Mock(status_code=code, headers={})
    r.text = "" if code == 200 else "boom"
    r.json.return_value = body if body is not None else []
    return r


@pytest.mark.parametrize("failing", ["branches", "pulls"])
def test_failed_second_page_marks_repo_failed(failing):
    c = gh.GitHubClient("fixture")
    page_one = [{"name": f"b{i}", "head": {"ref": f"b{i}"}} for i in range(100)]

    def fake_get(url, **kw):
        page = (kw.get("params") or {}).get("page", 1)
        if failing in url and page == 2:
            return _resp(503)
        if failing in url:
            return _resp(200, page_one)
        return _resp(200, [])

    c._get = fake_get
    result = inflight.gather_inflight(c, [PERSONAL], NOW, scan_fresh=False)
    assert result["failed_repos"] == ["personal/demo"]
    assert result["items"] == []


def test_failed_repo_keeps_its_rows_marked_stale_and_blocks_cleanup(client, monkeypatch):
    previous = {"gathered_at": "2026-12-15T12:00:00+00:00", "failed_repos": [], "items": [
        {"owner": "personal", "repo": "demo", "branch": "old", "kind": "complete"},
        {"owner": "personal", "repo": "solo", "branch": "x", "kind": "continue"}]}
    models.save_inflight(previous)
    fresh = {"items": [], "gathered_at": NOW.isoformat(), "repos_checked": 2, "repos_skipped": 0,
             "failed_repos": ["personal/demo"], "truncated_repos": {}}
    monkeypatch.setattr(app_module.inflight, "gather_inflight", lambda *a, **k: dict(fresh))
    monkeypatch.setattr(app_module, "_scan_results", {"repos": [PERSONAL, SOLO]})
    monkeypatch.setattr(app_module, "_github_client", Mock())
    data = app_module._refresh_inflight(Mock())
    kept = [i for i in data["items"] if i["repo"] == "demo"]
    assert kept and kept[0]["stale_since"] == "2026-12-15T12:00:00+00:00"
    assert not [i for i in data["items"] if i["repo"] == "solo"]

    gh_client = Mock()
    gh_client.compare_branches.return_value = {"ahead_by": 0}
    gh_client.get_pulls.return_value = []
    monkeypatch.setattr(app_module, "_github_client", gh_client)
    monkeypatch.setattr(app_module, "_reject_bad_reset_token", lambda *a: None)
    client.post("/inflight/delete-merged", data={"target": "personal/demo:old"})
    gh_client.delete_branch.assert_not_called()


def test_delete_merged_refuses_when_open_pr_read_fails(client, monkeypatch):
    models.save_inflight({"gathered_at": NOW.isoformat(), "failed_repos": [], "items": []})
    gh_client = Mock()
    gh_client.compare_branches.return_value = {"ahead_by": 0}
    gh_client.get_pulls.side_effect = gh.GitHubFetchError("pulls page 1: HTTP 503")
    monkeypatch.setattr(app_module, "_github_client", gh_client)
    monkeypatch.setattr(app_module, "_scan_results", {"repos": [SOLO]})
    monkeypatch.setattr(app_module, "_reject_bad_reset_token", lambda *a: None)
    client.post("/inflight/delete-merged", data={"target": "personal/solo:merged"})
    gh_client.delete_branch.assert_not_called()


# --- draft in every view ------------------------------------------------------------

def test_draft_reads_as_draft_everywhere():
    pr = resolver.pr_view(_pr(9, "feature", draft=True))
    assert pr["draft"] and resolver.pr_lifecycle(pr) == "draft"
    assert sessions.classify_next({"pr": pr, "ahead_by": 1})[0] == "finish"
    assert inflight.classify({"pr": pr, "ahead_by": 1, "behind_by": 0})[0] == "finish"
    assert snapshot._pr_link(pr)["state"] == "draft"
    item = dict(repo="demo", owner="personal", branch="feature", kind="finish", topic="t", base="main", pr=pr,
                text="", last_activity_at="")
    dn = nextup.build_do_next([item], {}, {}, [PERSONAL])["items"][0]
    assert dn["tier"] == "finish" and dn["action_type"] == "finish"
    assert "ready for review" in dn["prompt"]
    packet = dict(repo=PERSONAL, inflight=[item], tracker_actions=[], planned_steps=[])
    assert resolver.primary_action(packet)["type"] == "finish"
    assert "mark PR #9 ready for review" in resume.suggest_first_prompt(packet)


def test_fork_pr_never_attaches_to_same_named_local_branch():
    fork = _pr(7, "feature")
    fork["head"]["repo"] = {"full_name": "stranger/demo"}
    fork["base"]["repo"] = {"full_name": "personal/demo"}
    c = Mock()
    c.get_branches.return_value = [{"name": "main"}, {"name": "feature"}]
    c.get_pulls.side_effect = [[fork], []]
    c.compare_branches.return_value = {"ahead_by": 2, "behind_by": 0, "commits": []}
    rows = inflight.gather_repo_inflight(c, PERSONAL, NOW)
    assert rows[0]["branch"] == "feature" and rows[0]["pr"] is None


def test_open_pr_compares_against_its_own_base():
    c = Mock()
    c.get_branches.return_value = [{"name": "main"}, {"name": "hotfix"}]
    c.get_pulls.side_effect = [[_pr(5, "hotfix", base="release")], []]
    c.compare_branches.return_value = {"ahead_by": 1, "behind_by": 0, "commits": []}
    inflight.gather_repo_inflight(c, PERSONAL, NOW)
    c.compare_branches.assert_called_once_with("personal", "demo", "release", "hotfix")


# --- tracker decisions --------------------------------------------------------------

def _tracker_with(*actions):
    t = tracker_data.empty_tracker("personal", "demo")
    t["next_actions"] = [dict(a) for a in actions]
    return t


def _act(aid, status="todo", note="", **kw):
    return dict(id=aid, title=f"Do {aid}", status=status, status_note=note, priority="P1", **kw)


def test_regeneration_carries_decisions_and_drops_plain_todos(monkeypatch):
    prior = _tracker_with(_act("N1", "blocked", "Waiting on a rule"), _act("N2"),
                          _act("N3", "in_progress", depends_on=["N2"]), _act("N4", "shipped"))
    saved = [prior]
    monkeypatch.setattr(models, "get_tracker", lambda *a: saved[-1])
    monkeypatch.setattr(models, "save_tracker", lambda o, n, t: saved.append(t))
    new = _tracker_with(_act("N5"))
    app_module._save_generated_tracker("personal", "demo", new, prior)
    rows = {a["id"]: a for a in saved[-1]["next_actions"]}
    assert set(rows) == {"N5", "N1", "N3"}
    assert rows["N1"]["carried"] and rows["N1"]["status_note"] == "Waiting on a rule"
    assert rows["N3"]["depends_on"] == []  # N2 is gone; the reference is dropped
    # No dangling cross-references after the carry (the other fields of these
    # minimal fixture rows aren't what this checks).
    assert not [e for e in tracker_data.validate_tracker(saved[-1]) if "not a real ID" in e or "cycle" in e]


def test_regeneration_reusing_an_id_keeps_the_existing_carry(monkeypatch):
    prior = _tracker_with(_act("N1"))
    disk = _tracker_with(_act("N1", "blocked", "Changed while generating"))
    saved = [disk]
    monkeypatch.setattr(models, "get_tracker", lambda *a: saved[-1])
    monkeypatch.setattr(models, "save_tracker", lambda o, n, t: saved.append(t))
    app_module._save_generated_tracker("personal", "demo", _tracker_with(_act("N1")), prior)
    (row,) = saved[-1]["next_actions"]
    assert row["status"] == "blocked" and "carried" not in row


def test_prompts_follow_user_status_with_structured_type():
    raw = [_act("N1", "blocked", "Need the rule", prompt="Implement everything from scratch now please."),
           _act("N2", "awaiting_deploy", prompt="Implement everything from scratch now please."),
           _act("N3", prompt="Implement everything from scratch now please."),
           _act("N4", depends_on=["N3"])]
    result = nextup.build_do_next([], {"personal/demo": {"next_actions": raw}}, {}, [PERSONAL])
    by = {i["action_id"]: i for i in result["items"]}
    assert by["N1"]["action_type"] == "decide" and "Don't change any code" in by["N1"]["prompt"]
    assert by["N2"]["action_type"] == "verify" and by["N2"]["tier"] == "deploy"
    assert by["N3"]["action_type"] == "start" and by["N3"]["prompt"].startswith("Implement")
    assert by["N4"]["action_type"] == "wait" and by["N4"]["tier"] == "blocked"
    assert by["N4"]["why"] == "Waiting on N3."
