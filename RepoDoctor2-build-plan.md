# RepoDoctor2 • Build plan for Focus and work continuity

Handoff for the coding session | Written December 16, 2026 against `docs/focus-spec` at `d50083c` (main at `27a8f48`)

Read these first, in this order. This plan turns them into exact work.

1. `RepoDoctor2-continuity-plan.md` (what and why, four delivery stages)
2. `RepoDoctor2-focus-spec.md` (when to challenge a new start)
3. `RepoDoctor2-focus.html` (offline prototype of the intended screen)
4. `tests/test_work_continuity.py` (12 acceptance tests, red on purpose)

## Verified baseline

Checked on this branch before writing the plan.

- `python -m pytest -q` gives **1,175 passed, 12 failed**. All 12 failures are in `tests/test_work_continuity.py`. Nothing else is broken.
- The scan rows built by `github_client.scan_repo_lite` and `github_client.scan_repo` carry `owner`, `name` and `full_name` but **no GitHub repository ID**. Every ID-based rule in the two specs depends on adding it.
- `app._find_repo_by_name` (app.py:362) returns the first repo with a matching bare name. `nextup.build_do_next` builds `by_name` (nextup.py:158) where the last one wins. Summaries, briefs, categories and recaps are all keyed by bare name. Two owners with the same repo name get mixed today.
- POST routes are already protected by `_local_only_guard` (app.py:266, Host, Origin and Sec-Fetch-Site checks). New POST routes inherit it. No new CSRF scheme is needed.
- User-authored data that must survive a re-clone lives in `models.USER_DATA_DIR` (`~/.repodoctor`). Regenerable caches live in `models.DATA_DIR`. Every write goes through `models._STORE_LOCK` and `models._atomic_write`.

## Product decisions made in this plan

The specs leave five things open. I picked an answer for each so the build is not blocked. Number 1 changes what the owner sees most, so confirm it before Stage 2 ships.

1. **Workload counts chosen work, not inventory.** "Projects that need me" counts projects with at least one continuity task in an owner state (needs decision, review, verify, continue). It does not count every repo with an open branch. With 50+ repos the inventory count would sit far above three forever and the challenge would fire on every start, which trains the owner to click through it. Do next inventory rows become workload only when the owner selects one, or when linked evidence (a draft PR, a reported question) turns an existing task into an owner action.
2. **"Start a new project" gets one explicit entry point.** RepoDoctor has no such action today, so there is nothing to interrupt. Add a `+ NEW PROJECT` button on Next Up that takes either a scanned repo or a free-text idea name. That button is the only place the challenge can appear.
3. **Owner minutes never come from tracker effort.** Tracker `effort` (XS to XL) is build effort, which is mostly agent time. Owner minutes default by action type (decision 5, review 15, verify 20) and are labeled as estimates. `continue` tasks default to unknown. The owner can override any value. Unknowns are counted separately and never summed.
4. **History is kept per GitHub login.** `session["github_user"]` scopes selections, decisions and acknowledgments.
5. **Repository identity is `id:<github id>`**, falling back to `full:<owner>/<name>` (lowercased) for rows from a scan saved before the ID existed. Bare names are never an identity again.

## Stage order and stop points

Four stages on one branch, matching the four PRs in the continuity plan. Each stage ends with the full suite green and one commit group, so the owner can merge at any stop point. Do not start a stage with the previous one red.

| Stage | Outcome | Size |
| --- | --- | --- |
| 1 | Same answer on every screen. The 12 red tests pass. | Medium, mostly edits |
| 2 | Continuity store, focus selector, strip on Next Up, challenge flow | Large, mostly new files |
| 3 | Task references and report blocks read back from GitHub PRs | Medium |
| 4 | Pilot timing, long-absence and cap tests, docs | Small |

---

## Stage 1 • Same answer on every screen

### 1.1 New module `resolver.py` (pure, no I/O)

One place for identity and PR state. `sessions`, `inflight`, `nextup`, `resume`, `snapshot` and `app` all import from it.

```python
repo_key(repo: dict) -> str                # "id:123" or "full:owner/name"
repo_full_name(repo: dict) -> str          # "owner/name"
ambiguous_names(repos: list[dict]) -> set[str]   # bare names owned by 2+ owners
find_repo(repos, *, key=None, full_name=None) -> dict | None   # never by bare name
pr_view(pr_raw: dict) -> dict              # the ONE compact PR shape
pr_lifecycle(pr: dict | None) -> str       # none|draft|open|review_requested|merged|closed|unknown
recap_fingerprint(session: dict, window) -> str
primary_action(packet: dict) -> dict       # structured action, see 1.4
```

`pr_view` is today's `sessions._pr_view` plus `draft`, `requested_reviewers` (count), `head_repo` (`full_name` of `head.repo`, `""` when the fork was deleted) and `is_fork` (head repo differs from the base repo). `sessions._pr_view` and `inflight._pr_view_with_draft` become thin aliases so existing imports keep working.

`pr_lifecycle` returns `unknown` when the PR dict is missing `state`. "Verified" is a task state from Stage 2, not a PR state. Nothing in this module returns "ready to merge" for a draft.

### 1.2 Carry the repository ID

- `github_client.scan_repo_lite` and `scan_repo`: add `"id": repo.get("id")` to the returned row. Error rows too.
- `models._clean_inflight_item` (models.py:910): keep `repo_id` and `repo_key`.
- `inflight._build_item` and `sessions._build_session`: add `repo_id`, `repo_key`, `full_name`.
- `nextup.build_do_next` items: add `repo_key`.
- `hosted.export_state` / `import_state` and `snapshot._item` / `_packet_view`: pass `repo_key` through. `snapshot.packet_id` already keys on full name, leave it.

### 1.3 Fix map for the 12 red tests

| Test | Root cause | Fix |
| --- | --- | --- |
| `test_no_unrelated_session_as_primary` | `resume.primary_session` (resume.py:197) falls through to any linked branch | Link only the item `primary_action` targets. Other links go to a new `packet["other_sessions"]` list |
| `test_blocked_work_is_not_a_start_instruction` | `resume.suggest_first_prompt` (resume.py:243) says "start" for any P0/P1 | Render from `primary_action`. Blocked gives a decision prompt, `awaiting_deploy` gives a verify prompt |
| `test_old_prompt_cannot_override_user_status` (x2) | `nextup._prompt_for_action` (nextup.py:114) returns the stored AI prompt whatever the status | Stored prompt is used only for `todo` and `in_progress`. Blocked and `awaiting_deploy` get status-specific prompts |
| `test_prerequisite_blocks_next_action` | `depends_on` is dropped by `briefing.open_tracker_actions` and never read | Read `depends_on` from the raw tracker row. An action with an open prerequisite goes to tier `blocked` with why "Waiting on N1" |
| `test_unattributed_legacy_summary_stays_unassigned` | `by_name` (nextup.py:158) attributes a bare-name summary to whichever repo came last | Skip planned steps for any name in `ambiguous_names`. Return them in `result["unassigned"]` with a count |
| `test_same_name_projects_have_distinct_recap_identity` | `session_token(name, branch)` and `recap_key(name, branch, window)` (sessions.py:341, 358) | Both take the full name. `decode_token` returns `(full_name, branch)` |
| `test_pr_lifecycle_change_invalidates_sha_only_summary` | `is_recap_stale` (sessions.py:841) compares SHA only | Compare `recap_fingerprint`. See 1.5 |
| `test_draft_is_not_merge_ready_in_yesterday` | `sessions._pr_view` drops `draft` and `classify_next` (sessions.py:380) has no draft branch | `pr_view` keeps `draft`. `classify_next` returns `("finish", ...)` for a draft |
| `test_read_failure_is_not_empty_success` | `_get_paginated` logs a non-200 and returns `[]`, so a 503 reads as "no branches" | `gather_repo_inflight` reads branches and pulls strictly. See 1.6 |
| `test_release_pr_does_not_disappear_against_main` | `inflight.gather_repo_inflight` (inflight.py:231) always compares against the default branch | Compare against the PR's own base when there is an open PR |
| `test_manual_decision_survives_omitted_generated_row` | `app._save_generated_tracker` (app.py:5444) only carries status onto IDs the new generation still has | Carry forward omitted rows that hold a user decision. See 1.7 |

### 1.4 Structured primary action

`resolver.primary_action(packet)` returns one dict. `resume.suggest_first_prompt` and `resume.primary_session` both render from it, so the button and the prompt can never point at different work.

```python
{"type": "finish"|"open_pr"|"merge"|"decide"|"verify"|"start"|"plan"|"orient",
 "source": "inflight"|"tracker"|"summary"|"none",
 "branch": "", "pr_number": None, "action_id": "",
 "session_url": "",          # exact match only, "" otherwise
 "reason": "one sentence"}
```

Order stays as today (unfinished branch, then ready PR, then tracker P0/P1, then planned step, then orient) with three changes. A blocked action yields `decide`, never `start`. An `awaiting_deploy` action yields `verify`. An action with an open prerequisite is skipped.

`tests/test_session_links.py` currently endorses the old fallback. Rewrite `test_primary_session_priority` and `test_primary_session_skips_items_without_a_link` to assert the new contract (exact match or empty, fallbacks in `other_sessions`). Keep every URL validation test as is. `templates/resume.html` shows `other_sessions` under a plain "Other sessions in this repo" label so the links are not lost.

Add `action_type` to every `nextup` item and assert on it in tests. Keep the string assertions too.

### 1.5 Recap identity and staleness

- New key `owner/name::branch::<window.since_iso[:10]>..<window.until_iso[:10]>`. Today the key uses `window.key`, which is the literal word `yesterday` for the default range, so Tuesday's recap can be served for Wednesday when the SHA has not moved. Keying on the real date range fixes that.
- `recap_fingerprint` = `last_sha | pr_lifecycle | pr.base`. Store it as `_fingerprint` beside the existing `_source_sha` in `app.yesterday_summarize_one` (app.py:2260).
- `is_recap_stale`: stale when the fingerprint differs. A legacy recap with no `_fingerprint` is treated as written against lifecycle `open` when the session has a PR and `none` when it does not. That costs at most one regeneration per old recap.
- Legacy keys (`name::branch::window`) are read as a fallback only when the bare name is not in `ambiguous_names`. `attach_recaps` takes the ambiguous set as a new argument. Ambiguous legacy recaps are left on disk untouched and never shown.
- `app.yesterday_summarize_one` and `templates/yesterday.html` switch from `_find_repo_by_name` to `resolver.find_repo(..., full_name=)`. Old tokens in an open tab decode to a bare name. Answer those with the existing "Unrecognized session id, reload the page" 400.

### 1.6 Partial reads are explicit

- `github_client.get_pulls` gains `strict: bool = False`, mirroring `get_branches`. Strict mode returns `(items, truncated)` through `_get_paginated_strict`.
- `inflight.gather_repo_inflight` calls both strictly. A `GitHubFetchError` propagates to `gather_inflight`, which already records `failed_repos`.
- Key open PRs by `(head_repo, head_ref)`. A fork PR whose head branch shares a name with a local branch must not attach to the local branch.
- `gather_inflight` result gains `capped_repos` (hit `MAX_BRANCH_COMPARES`, today `truncated_repos`, keep both keys) and `skipped_repos` (tidy-scan skip). `failed_repos` stays.
- `app._refresh_inflight` (app.py:4065, shared by REFRESH and the hosted build): when a repo fails, keep its rows from the previous cache and mark each with `stale_since`. Today the new result replaces the cache whole, so a failed repo's rows vanish and it reads as "all merged".
- `app.inflight_delete_merged` (app.py:4111): refuse to delete in any repo listed in `failed_repos` or `capped_repos`, and refuse rows carrying `stale_since`. Tell the owner why.
- `tests/test_session_links.FakeGitHub.get_branches` and `get_pulls` need the `strict` keyword. Same for any other fake client the suite uses. Update the adapters, do not weaken the tests.

### 1.7 Tracker decisions survive regeneration

In `app._save_generated_tracker`, after the existing carry loop, append every on-disk action that the new generation omitted and that holds a user decision: status in `blocked`, `in_progress`, `awaiting_deploy`, or a non-empty `status_note`. Mark it `"carried": True`. Strip any `related_ids` or `depends_on` entry that no longer exists so `tracker_data.validate_tracker` still passes. Log `carry_forward` with the IDs to `tracker.log`. `shipped` and `dismissed` rows are not carried, they are history.

### 1.8 Name lookups to replace

Each of these picks an owner by bare name today. Move every one to `resolver.find_repo` or `repo_key`.

- app.py:1311, 2078, 2275, 4480, 4596 (`_find_repo_by_name` callers). Delete `_find_repo_by_name` when the last caller is gone.
- app.py:2083, 4241 and 4242 (`get_briefs().get(name)`, `get_project_summaries().get(name)`).
- nextup.py:158 and 229 to 248 (`by_name`, planned steps).
- resume.py:82 and 109 (`categories.get(name)`, groups by name).

Summaries, briefs and categories stay keyed by bare name on disk in this stage. Read them through one helper, `resolver.lookup_by_repo(store, repo, ambiguous)`, which tries `full_name` first, then the bare name only when it is unambiguous. New writes use `full_name`. Do not bulk-migrate the files. Ambiguous legacy entries stay on disk for manual reconciliation.

### 1.9 Stage 1 tests to add

Put these in `tests/test_resolver.py` and `tests/test_continuity_routes.py`.

- Two owners with the same repo name, scan order A then B and B then A. Do next, Resume, Recent sessions and the summarize route give the same owner both ways.
- Same head SHA, PR goes open to merged, then draft to ready. Recap goes stale each time.
- Second API page returns 503 for branches, then for pulls. Repo lands in `failed_repos`, previous rows are retained with `stale_since`, delete-merged is refused.
- A draft PR renders as draft in Recent sessions, In flight, Resume, Do next, the Markdown exports and the hosted snapshot (`snapshot._pr_link`).
- A fork PR with a head ref equal to a local branch name stays separate.
- A PR based on `release` with a default of `main` is not "complete".
- Regeneration that omits a blocked action, one that omits a plain todo (dropped), and one that reuses the ID (existing carry behavior unchanged).

Exit check for Stage 1: `python -m pytest -q` shows 0 failed, and the count is above 1,187.

---

## Stage 2 • The daily workflow

### 2.1 Storage in `models.py`

Two files, because the specs require observed evidence to be stored apart from explicit decisions.

`~/.repodoctor/continuity.json` (user-authored, survives a re-clone, never regenerated):

```python
{"schema": 1,
 "settings": {"<login>": {"limit": 3, "advice": True, "snoozed_until": "", "budget": 20,
                           "landing": "next"}},
 "tasks": {"<task_id>": {
     "id": "t_<uuid4 hex>", "ref": "RD-7K4Q", "rev": 4, "owner_login": "<login>",
     "project_id": "id:123", "repo_key": "id:123", "repo_full_name": "owner/name",
     "goal": "", "plan": {"url": "", "path": "", "revision": "", "version": 1},
     "acceptance": [""], "next_action": "", "action_type": "decision|review|verify|continue",
     "owner_minutes": None, "priority_reason": "", "pinned": False,
     "deadline": {"date": "2026-12-23", "zone": "America/Chicago", "lead_days": 0, "protected": True},
     "state": "open|parked|waiting_other|with_agent|done|cancelled",
     "waiting_until": "", "snooze_until": "", "revisit_on": "",
     "last_acted_rev": "", "last_acted_at": "", "acknowledged_at": "",
     "linked_prs": [{"repo_key": "", "number": 0}], "session_urls": [""],
     "checkpoint": {"text": "", "at": "", "machine": ""},
     "decisions": [{"id": "d1", "at": "", "text": "", "supersedes": ""}],
     "created_at": "", "updated_at": ""}},
 "ideas": [{"id": "", "name": "", "note": "", "created_at": "", "owner_login": ""}],
 "intents": {"<intent_id>": {"name": "", "decided": "start_anyway|swap|saved|opened", "at": ""}},
 "undo": [{"id": "", "at": "", "before": {"<task_id>": {...}}, "label": ""}],
 "conflicts": [{"task_id": "", "at": "", "yours": {...}, "theirs": {...}}]}
```

`data/continuity_evidence.json` (regenerable): per task, the last observed head SHA, PR lifecycle, CI state, report block, `observed_at` and `complete: bool`.

Functions, all under `_STORE_LOCK` with `_atomic_write`:

```python
get_continuity() -> dict
update_continuity(mutate) -> dict
update_task(task_id, expected_rev, mutate) -> tuple[dict | None, str]   # "ok"|"conflict"|"missing"
get_continuity_evidence() / save_continuity_evidence(data)
log_continuity_event(event, **fields) / tail_continuity_log(n=200)
```

`update_task` compares `expected_rev` with the stored `rev`. On mismatch it writes nothing to the task, appends the attempted change to `conflicts`, and returns `"conflict"`. That is how "a browser refresh cannot overwrite an answer" and "preserve conflicts" are met. A swap (park one, start another) is one `update_continuity` call so both transitions land or neither does.

Add `continuity` to `hosted.STATE_JSON_FILES` so the encrypted notes sync carries it to the hosted build. Add `continuity.log` to the list in `hosted_build.collect_log` (hosted_build.py:107).

### 2.2 `continuity.py` (state transitions, no Flask)

```python
new_task(login, *, repo=None, idea_name="", goal="", action_type="continue", ...) -> dict
new_ref(existing: set[str]) -> str        # "RD-" + 4 chars of Crockford base32, unique in the store
select(task, now) / decide(task, text, supersedes, now) / defer(task, until, now)
acknowledge(task, evidence, now) / verify(task, checked: list[str], env, version, now)
park(task, checkpoint, revisit_on, now) / restore(task, now) / cancel(task, reason, now)
swap(store, out_id, new_task, checkpoint, revisit_on, now) -> undo_id
undo(store, undo_id) -> "ok"|"conflict"
return_card(task, evidence, now) -> dict  # why_now, decided, changed, unverified, next_action
build_handoff(task) -> str                # current decisions only, includes ref and stop condition
```

Rules that are easy to get wrong:

- A GET never calls any of these. Viewing does not advance `last_acted_at` or `acknowledged_at`.
- `decide` appends. It never edits or deletes an earlier decision. A correction sets `supersedes`. `build_handoff` includes only decisions that nothing supersedes.
- `verify` refuses to close a task unless every acceptance item is checked or a cancel reason is given.
- `undo` restores the stored `before` snapshot only if each affected task's `rev` is still the one the action produced. Otherwise it returns `conflict` and changes nothing.
- A snooze ends at its time or when evidence for that same task changes. A push to another task or repo never ends it.

### 2.3 `focus.py` (the pure selector)

```python
select_focus(tasks, evidence, settings, now, *, budget_minutes=20,
             evidence_complete=True, proposed_start=None) -> dict
```

Returns:

```python
{"owner_actions": [...], "project_count": 0, "limit": 3,
 "known_minutes": 0, "unknown_estimates": 0,
 "protected_dates": [...],          # overdue or approaching, includes parked tasks
 "picks": [...],                    # at most 3, at most one per project
 "with_agent": [...], "waiting_other": [...],
 "eligible_swaps": [...],
 "advice": {"show": False, "reason": "under_limit|advice_off|snoozed|incomplete_scan|"
                                     "same_intent|urgent|existing_project|over_limit"},
 "as_of": "<observed_at of the oldest evidence used>", "complete": True}
```

Counting, straight from the focus spec table:

- `open` tasks with an owner action type count. `with_agent` does not. `waiting_other` does not until `waiting_until` passes. `parked`, `done`, `cancelled` do not.
- Several tasks in one `project_id` count as one project and N actions.
- `known_minutes` sums `owner_minutes` where set. `unknown_estimates` counts the rest. Agent runtime is never added.

Picks: deadline at risk, then an answer that releases waiting work, then a review that completes a deliverable, then pinned or intentionally paused. Ties break on waiting time, then task ID. A task is a pick only if `owner_minutes <= budget_minutes`. A task with unknown minutes is never offered as fitting a 5 minute window. If nothing fits, `picks` is empty and the template says so.

Deadline at risk means `date - lead_days` is today or earlier in America/Chicago, or the owner pinned it. Seven days out with no lead time is a reminder in `protected_dates`, not the top pick. Reuse `sessions._LOCAL_TZ` for day boundaries.

Advice is shown only when all of these hold: `proposed_start` is set, the project is not already in the workload, `project_count + 1 > limit`, advice is on and not snoozed, `evidence_complete` is true, the start is not flagged urgent, and this `intent_id` has no recorded decision. Every suppressed case returns its reason so the log explains itself.

Eligible swap, all required: one remaining owner task in that project, a saved checkpoint, no protected deadline, no decision another person is waiting on, no `with_agent` task in the project.

### 2.4 Routes in `app.py`

All behind `_require_auth`. Each POST takes `task_id` and `rev` where it edits a task, logs to `continuity.log`, and redirects back to `/next` with the selected task preserved.

| Route | Does |
| --- | --- |
| `GET /next?task=<id>&budget=5|20|60` | Existing page plus the strip. Read only |
| `POST /focus/task` | Create a task from a Do next row or a plan link |
| `POST /focus/task/<id>/select` | Mark as the active outcome |
| `POST /focus/task/<id>/decide` | Append a decision |
| `POST /focus/task/<id>/defer` | Snooze or set `waiting_until` |
| `POST /focus/task/<id>/ack` | Acknowledge current evidence |
| `POST /focus/task/<id>/verify` | Record the checklist result, close or keep open |
| `POST /focus/task/<id>/park` and `/restore` | Park with checkpoint, restore |
| `POST /focus/start` | The only place the challenge can appear |
| `POST /focus/idea` | Save an idea without starting |
| `POST /focus/undo` | Undo the last swap or park |
| `POST /focus/settings` | Limit, advice on or off, snooze, landing page |
| `GET /next/debug` | Selector output, last 200 log lines, COPY FOR CLAUDE CODE |

`POST /focus/start` flow: build an `intent_id` from the login plus the normalized project name plus the local date. Call `select_focus` with `proposed_start`. If advice is suppressed, create the task and go. If shown, render the four choices in spec order (save and open a fitting action, park a named project and start, save the idea only, start anyway). The chosen answer is stored in `intents` so a refresh or a second tab does not ask again. "Start anyway" needs no reason. An urgent start is always allowed and never parks anything.

`/` honors `settings.landing == "next"` by redirecting to `/next`.

### 2.5 Templates

- `templates/_macros.html`: add `focus_strip`, `focus_card`, `return_card`, `challenge_dialog`. Every Resume link, export link and COPY button takes the task ID so a selection survives navigation, Markdown export and copy.
- `templates/next.html`: render the strip above the existing list. Order: Needs me, Continue, Working (collapsed), Verify, Backlog. Workload meter, dates to protect, saved ideas, parked tasks, settings, all per the prototype. The existing ranked list stays below, unchanged, as the full inventory. Add a "Work on this" button to `do_next_item` that posts to `/focus/task`.
- `templates/resume.html`: when `?task=` is present, show the return card above the packet.
- `templates/snapshot/body.html` and `snapshot.build_view`: a read-only digest (picks, dates to protect, with Claude) with each observation time. No forms.
- `static/css/style.css`: new `focus-*` classes only. Follow the existing dark theme tokens. Buttons at least 44px tall under 740px wide.
- `static/js/app.js`: dialog open and close, time budget buttons, copy handoff. No client-side state that the server does not also hold.

When evidence is incomplete, the strip shows the last known workload with its time and no count-based advice.

### 2.6 Privacy boundaries

- `portfolio.py` export and the protected share page must not read `continuity.json`. Add a test that scans the rendered export for a known decision string.
- Decisions and checkpoints are local notes. `build_handoff` output is the only text meant for pasting elsewhere, and it carries the ref, goal, acceptance criteria and current decisions.
- On a second machine, or in the hosted build, label continuity data as a snapshot with its saved time. Never present two local stores as synchronized.

### 2.7 Stage 2 tests

`tests/test_focus.py` (pure selector), `tests/test_continuity.py` (transitions), `tests/test_continuity_routes.py` (Flask client).

- One test per row of the focus spec table, nine rows.
- Stale observation, partial scan, duplicate report delivery (Stage 3 wires the delivery, write the selector side now).
- Two owners with identical repo names produce two projects.
- A deadline crossing midnight Central changes "at risk" exactly at local midnight, including across the DST change.
- Reload after "Start anyway" does not ask again. Same in a second tab.
- A swap interrupted by a concurrent edit: nothing half-applied, the new idea is preserved, a conflict record exists.
- Undo works until a later edit, then returns conflict.
- A GET to every focus page leaves `continuity.json` byte-identical.
- A 45 minute task is absent from the 5 and 20 minute picks.
- Mobile width: run the existing Chromium pattern at 390px and 1280px, no horizontal scroll, no console errors.

---

## Stage 3 • Reports back through GitHub

### 3.1 `report.py` (pure parser)

The agent writes this block in the draft PR body. Markers make it findable without guessing.

```
<!-- repodoctor-report RD-7K4Q -->
- Task: RD-7K4Q, <outcome>
- Status: <text>
- Tested commit: <sha>
- Completed: <text>
- Tests: passed 10, failed 2, skipped 0
- Remaining: <text>
- Decision needed: <one question or "none">
- Next: <text> (<minutes> min review)
<!-- /repodoctor-report -->
```

```python
parse_report(pr_body: str) -> dict | None
find_ref(text: str) -> str            # first RD-XXXX, "" if none
```

Hard rules. Imported text is data. Strip bidi controls with `sessions.strip_bidi`, cap each field at 500 characters, escape on render (Jinja autoescape, never `|safe`). No field is ever executed, followed as a link without `snapshot._https_url` style validation, or used to trigger an action. A report whose ref does not match the task is ignored and logged.

### 3.2 Linking and refresh

- Match a PR to a task only when the ref appears in the PR body, the PR is in the task's repository, and the head branch is the expected one or unset. One PR links to one outcome. Anything ambiguous goes to a "Link this PR?" prompt and waits for the owner.
- Store the report with `source` (PR URL), `observed_at` and `tested_sha`. When the PR head moves past `tested_sha`, show "Previous revision passed", never "Tests passed". CI results come from the commit status API and are shown in their own line, labeled as verified.
- Delivery is idempotent on `(task_id, pr number, report hash)`. The same report read twice adds one action, not two.
- A report with "Decision needed" turns a `with_agent` task into an owner action. If that pushes the workload over the limit, update the digest quietly. No interruption.
- Refresh on opening Next Up: selected task first, then linked active PRs in batches of 5 with backoff on any rate-limit response. Skip inactive inventory. Add `GET /api/focus/refresh` for the visible-page poll, minimum 60 seconds between runs.
- A task that was handed off with no PR and no report reads "Sent · start unconfirmed". After the expected interval with no update it reads "No recent update" with a direct link to check. Never relaunch.
- Copy handoff adds the "Paste into Claude Code on the web now" text from the continuity plan with the ref and plan filled in.

### 3.3 Stage 3 tests

Report parsing with hostile input (script tags, bidi, a fake closing marker, a second block, instructions addressed to the reader), ref in the wrong repo, two tasks claiming one PR, head moved after tested SHA, duplicate delivery, rate-limit backoff, a draft never shown as ready.

---

## Stage 4 • Pilot proof and long-tail cases

- `data/logs/pilot.log`: timing and outcome codes only. Events: `open_next`, `first_action` (with ms since open), `wrong_session_open`, `repeat_decision`, `unacked_report`, `no_next_step`, `advice_shown`, `advice_choice`. No task text.
- Weekly review gets a Friday pilot panel: completed, ideas preserved, median open-to-action time, share under 30 seconds, repeated decisions, dismissed alerts. The limit changes only through `/focus/settings`.
- Tests for a 14 day absence (`resume.RECENT_DAYS`), a 61 day old unresolved project (`hosted.PACKET_MAX_AGE_DAYS`), 21 recently active projects (`hosted.PACKET_LIMIT`), a run interrupted before its first push, a changed requirement, two open tasks in one repo, a stale device, and a session link that no longer works. Open continuity tasks must stay visible as compact cards whatever those three caps do.

---

## Logging and debugging (required in every stage)

- Every state change, selector run and refused action writes one JSON line to `data/logs/continuity.log` through `models._append_log_event`. Selector lines carry the advice reason, counts and `as_of`. Never log decision text, checkpoint text, tokens or passphrases. Log IDs, refs, states and lengths.
- `/next/debug` mirrors `/tracker/<owner>/<name>/debug`: current selector output as JSON, the last 200 log lines and a COPY FOR CLAUDE CODE button that copies both with the app version and scan time.
- Every `except` in the new modules logs with `logger.warning` or `logger.exception` and re-raises `gh.GitHubAuthError`, matching the existing pattern in `inflight.gather_inflight`.

## Guardrails

- No route added here merges, deploys, charges, cancels an agent, deletes a branch or starts an assignment. `inflight_delete_merged` stays the only destructive GitHub write and gets stricter (1.6).
- Leave `netlify/` alone. It is the decommissioned Express port.
- No new Python packages. If one becomes unavoidable, install with `sfw pip install` and add the exact hash-pinned line to `requirements-hosted.txt`.
- Fixtures use synthetic names only (`personal/demo`, `org/demo`, Sample Club). No real institution, person or repo names in tests, logs or docs.
- Do not change the hosted two hour schedule or the `hosted-site` environment.

## Documentation to update when the code is done

- `PROJECT_STATUS.md`: overwrite as a snapshot. Fix the stale "Session 27 not yet on main" line, it is on main.
- `SESSION_NOTES.md`: new entry at the top, per `PROJECT_RULES.md`.
- `README.md` and `PRODUCT_SPEC.md`: Next Up strip, challenge flow, task references, the new logs and `/next/debug`.
- `RUN_LOCAL.md`: the new `~/.repodoctor/continuity.json` file and that it is not a backup of working files.

## Definition of done

1. `python -m pytest -q` shows 0 failed. The 12 acceptance tests pass unmodified except for adapter signatures.
2. Every row of the focus spec table has a named passing test.
3. Chromium at 390px and 1280px against the fake GitHub: Next Up strip, challenge dialog, swap, undo, Resume with a task, hosted digest. No console errors, no horizontal scroll.
4. A GET never writes. Proven by the byte-identical test.
5. `/next/debug` copy output is enough to diagnose a wrong pick without opening a file.
6. The four docs above are current.

## As built (Session 28)

All four stages are built on `docs/focus-spec`. Where the build differs from the plan above:

- Recap key uses the window preset plus its local start date, not the raw window key.
- Delete merged branches refuses failed repos and stale rows but not capped repos, because each branch is checked live before deletion.
- "Decision needed" is derived from stored evidence on every read (`focus.effective_task`) instead of written to the task, so a page view never writes.
- Refresh is `POST /focus/refresh` (JSON with `js=1`) instead of `GET /api/focus/refresh`, for the same reason. Report evidence lives in `data/continuity_evidence.json`.
- The Friday pilot panel also has its own page, `/next/pilot`.
- Landing on Next Up applies only to a fresh open of the app, so the My Repos link keeps working.

## Questions for the owner

Only the first one should hold up Stage 2.

1. Decision 1 above: count chosen work rather than all open inventory. Agreed?
2. Default owner minutes (decision 5, review 15, verify 20). Keep or change?
3. Should the hosted phone digest show decision text, or only titles and counts? This plan shows titles and counts only until you say otherwise.
