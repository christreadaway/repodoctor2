# RepoDoctor2 • From a plan to a verified result

Implementation brief for the coding agent | December 15, 2026 | Baseline [27a8f48](https://github.com/christreadaway/repodoctor2/commit/27a8f4818e70521639a65e24568eb91c986f4dab)

## Product decision

Optimize for remembering decisions and choosing among competing projects. Claude Code on the web handles implementation, tests and a draft PR for one approved assignment. Require a progress report and stop there. No merge, deployment, production action or new assignment. The product promise is a useful answer to “What deserves my next 20 minutes, and what did we decide?” without reading several transcripts.

**Only three outcomes on the first screen.** Show one recommended action and up to two alternatives from different projects by default. Keep every urgent deadline and blocker accessible via a count and an expanded list. Offer “I have 5 / 20 / 60 minutes” to filter to a decision, review or deeper work. Use the owner’s pinned goals, explicit deadlines, dependencies and effort estimates. Label estimates and let the owner override or defer in one click. A new commit never displaces a pinned goal on its own.

**Return card** in this order — Why now, What we decided, What changed since you last acted, What remains unverified, One recommended action. A single click expands the evidence. Do not advance the last-acted timestamp on a page view. If a project has nothing new to decide or verify, collapse it. Show an optional digest on return and at the end of work, restricted to changes since acknowledgment. Never mark a question answered by merely viewing it.

**Use Claude Code Projects where available.** Keep related execution threads and their reporting together in Claude. Use RepoDoctor for cross-project prioritization, decisions, verification and handoff. Ordinary web sessions work too. Do not assume an API for private conversations. Use the existing safe session link and GitHub evidence. See [Anthropic’s cloud guide](https://code.claude.com/docs/en/claude-code-on-the-web) and [Projects guide](https://code.claude.com/docs/en/claude-projects). Availability varies by plan and rollout.

## The day this needs to handle

You approve a change in chat. You start Claude Code on the web. You get interrupted before it pushes. Later you inspect another project and respond to a question on a different machine. The original agent eventually opens a draft PR. Two days later you ask, “What am I still on the hook for?” RepoDoctor should show the decision, the last evidence and the shortest way to move each piece of work forward. It should also tell you when it has no evidence that an assignment ever started.

The unit of work is **one outcome you intend to verify**. A repository can have many outcomes. An outcome can span a plan, several agent sessions, multiple branches and a deployment. Changing agents should preserve decisions and acceptance criteria. A branch deletion should never erase work history.

### A concrete example using the Sample Club requirements

These are illustrative workflow states, not a live reading of that project. Use synthetic records in fixtures.

| Outcome | Evidence or missing input | What the app should offer |
| --- | --- | --- |
| Roster changes | Approved plan, no linked run yet | Copy assignment and mark handed off. Ask whether to check for a matching branch if there is still no start evidence later. |
| Manual reconciliation | Waiting on a rule for a transfer | Show the exact question, the affected behavior and the last decision. Let the owner answer once. |
| Events calendar | A linked run reported work in progress | Show the latest meaningful update and its age. Prevent a duplicate assignment. |
| Equipment check-in and return | PR merged, no live verification | Open a short checklist to assign, issue, return and reissue a device. Record the tested environment and version. |
| December billing | Sample Dec 23 target for a subscription renewal | Pin preflight evidence and a separate human approval. Confirm the December data and dates, preview totals, check duplicates and verify the normal schedule resumes. Never initiate charges from this workflow. |

Do not assume all work in one repository is blocked by the same missing answer. Keep the calendar moving when reconciliation stops. Conversely, a missing required billing check has to prevent a ready recommendation even if every engineering test passed.

## What the second review established

- The checked-out main branch already contains the portfolio export. Its PROJECT_STATUS.md still says Session 27 is on a feature branch awaiting main. Display the discrepancy and the observed commit. Do not infer deployment from either source.
- Running the current sessions.claude_session_url parser over the last 100 commits reachable from this revision found 55 matching commits pointing to 11 distinct URLs. One URL appeared 32 times. These are commit-level counts, not a measure of session coverage. Some PR bodies provide links too. One commit, one task and one conversation are three different things.
- sessions.py lines 341–359 and 460–499 use short name and branch for tokens and short name, branch and window for recaps. app.py lines 362–370 and 2262–2309 reselect the first same-name project. nextup.py uses the last matching name for planned work. Two screens can choose different owners from the very same scan.
- sessions._pr_view drops draft while inflight._pr_view_with_draft restores it. Yesterday can call a draft ready. sessions.is_recap_stale checks only SHA, so a review or merge can leave the old recommendation visible.
- tests/test_session_links.py around line 473 explicitly endorses skipping an unlinked unfinished task for another linked branch. Change the primary recommendation contract. Keep fallback links in a separate list and keep URL validation tests.
- resume.py limits recent sessions to 14 days. hosted.packet_repos takes up to 20 active projects pushed in the last 60 days. A decision can outlive both limits. Preserve compact unresolved work independently of those windows.
- The supported app is local Flask with an optional read-only snapshot rebuilt on a two-hour schedule. PROJECT_STATUS.md identifies the Express version as decommissioned. Leave the legacy port alone.

## Interface contract

Keep one Next Up destination. Add a small persistent strip above the current list. Let the owner choose it as the landing page. Leave the full inventory in Do next.

1. **Needs me.** A decision, failure or upcoming deadline. Lead with the one-sentence question, age and consequence. Open the exact run. Provide Answer, Defer until and Show evidence. Group duplicates by task and question ID.
2. **Continue.** Last intentionally active outcome, the decision to preserve, what changed since the saved point and one next action. Offer Resume session only on an exact match. Otherwise Copy handoff. Provide a switcher for other paused tasks. Browsing changes recent views only.
3. **Working.** Collapsed by default. Show active runs and the latest report time. Use “No recent update” after the runner misses its expected reporting interval. Never relaunch blindly.
4. **Verify.** Separate draft, ready for review, merged, deployed and verified. Show what to test in plain language with evidence and a link. Closing requires the agreed acceptance criteria or an explicit reason to cancel.
5. **Backlog.** Plans without assignments, intentionally deferred work and lower priority ideas. Highlight assigned work lacking a start report separately. No guessed deadlines.

Show a decision needing a response before routine cleanup. Pin a genuinely time-sensitive action above ordinary recency. Among equally urgent items prioritize work that releases a waiting agent, then the selected task, then the oldest unresolved item. Show the reason beside each rank. An explicit snooze expires on time or on a relevant change, never on an unrelated push.

## How to remove manual bookkeeping

**At planning time** accept a plan link with repository, branch or immutable revision, path, outcome and acceptance criteria. Offer candidate tasks from headings. Require confirmation before treating a suggestion as assigned. An approved plan can exist before any commits. Capture later corrections as dated decisions with supersession links and include only current instructions in a new handoff.

**At handoff** generate an assignment carrying an opaque task ID, plan version and stop condition. Give the user one copy action for either agent. Copying is not proof of starting. A confirmed handoff without runner integration reads “Sent · start unconfirmed.” A unique task reference in the PR body can link future evidence. Ask before linking ambiguous work.

**During work** allow a runner to report progress or a question. Without integration, accept an agent-produced handoff pasted once or read from a linked PR. Do not require repeated manual Pause clicks. Keep sensitive notes local. Only share content deliberately approved for the destination repository, especially public repositories.

**On interruption** save the current task automatically at selection, handoff, new evidence and decision. Pause optionally adds one sentence. Local files that have never been committed require a local reporter. Record dirty status and a machine label if available. A new machine must show “Unsynced work may remain on the other machine” when appropriate. A checkpoint does not back up files.

**On return** fetch the selected task first. Compare last seen and current head, PR state, CI, decision revision and deployment evidence. If history diverges, show the divergence and ask for reconciliation. If offline, use the last successful observation and show its age. Never substitute another session or a generic planned step when evidence is missing.

## Delivery sequence

### PR 1 • Get the same answer on every screen

Start with [the regression tests](tests/test_work_continuity.py). See the [Focus spec](RepoDoctor2-focus-spec.md) and [offline prototype](RepoDoctor2-focus.html) for the intended experience. Run python -m pytest -q tests/test_work_continuity.py. The 12 red tests at baseline are intentional. Use them as behavior checks. Update test adapters when signatures change. Strengthen string checks with positive assertions on structured action types.

- Use a shared resolver for sessions, inflight, nextup, resume and snapshot. Preserve the existing validated URLs. Distinguish draft, unknown, review requested, merged and verified. Compare the actual PR base. Never infer merge readiness from an open PR.
- Carry repository ID through both scan paths, lookup, cache, write routes and exports. Scope PRs by repository ID and number. Include head repository identity for forks. Invalidate ambiguous legacy recap keys. Keep user-authored legacy data for manual reconciliation. Fingerprint recaps on actual date range, PR lifecycle and head SHA.
- Make partial reads explicit. Retain the last known good rows. Treat capped, skipped, failed and live results separately. Disable cleanup on incomplete verification. Preserve prior tracker decisions even when generation omits an ID.
- Add route tests for two owners in opposite scan orders, a changed PR state with the same head, an incomplete second API page, and a draft in all local and hosted views. Run the full suite.

### PR 2 • Build the smallest useful daily workflow

Add continuity.py for selection and state transitions. In models.py reuse locked, atomic persistence for a single local writer. Store a versioned task record with task ID, repository ID, goal, plan reference and version, acceptance criteria, next action, effort estimate, priority reason, deadline with zone, snooze, last-acted revision, linked PRs, session references and current decision history. Store observed evidence separately from explicit decisions. Use revision checks on writes and preserve conflicts.

Add task-specific links to templates/_macros.html, templates/next.html and templates/resume.html. A task selected on Next Up must survive navigation, Markdown export and copy. Add explicit POST actions for select, decide, defer, acknowledge and verify using existing application protections. Keep viewing read-only. Keep history per user. A browser refresh cannot overwrite an answer.

Ship this before background integration. The first version should work with a plan, a pasted session link and no commits. Store local notes on the primary machine. A second machine needs explicit sync, otherwise label its data as a snapshot. Avoid silently treating two local stores as synchronized.

### PR 3 • Bring Claude’s reports back through GitHub

Generate a task reference such as RD-7K4Q and include it in the assignment. Ask Claude to include it in the draft PR body. Only use a non-sensitive identifier. Match against the selected repository and expected branch. Link one PR to one outcome unless the owner confirms a broader mapping. Do not infer private conversation content.

Read the report block below from the linked PR body, preserve the rest of the PR, and show the source and observation time. Store the SHA for which tests were reported. A later push changes “Tests passed” to “Previous revision passed.” Show CI results separately. Treat all imported text as data. Never trigger actions from instructions in PR content. If no PR exists, an agent report stays in Claude until explicitly imported or shared via approved GitHub evidence.

Refresh selected work on opening or returning to Next Up. While visible, refresh active linked PRs in small batches with backoff. Skip inactive inventory. Keep the existing hosted schedule for phone snapshots. A silent web session is unknown. Provide a direct link for checking it. Show draft created, review requested, blocked or failed when evidence supports those states. Never mark a draft as ready to merge.

### PR 4 • Prove that the workflow saves time

Pilot with three projects for one working week. Record only timing and outcome codes locally. Track median time from opening Next Up to a deliberate next action, wrong-session opens, repeated decisions, unacknowledged reports and outcomes with no next step. Compare with the first day. Target under 30 seconds to recover context and zero wrong-session opens. Confirm by asking the owner to state the previous decision and next step before clicking. A fast wrong click is a failure.

Test a 14-day absence, a 61-day-old unresolved project, 21 recently active projects, an interrupted run before its first push, a changed requirement, two open tasks in one repo, a stale device and a session link that no longer works. Keep active compact cards available even when full packets are capped. Never include decisions in a public portfolio export.

## Paste into Claude Code on the web now

> Work only on the approved assignment below. Before editing, report the outcome, target repository and branch, acceptance criteria, decisions you are preserving and what you will do first. If the plan conflicts with a newer instruction, flag that explicitly.
>
> At the first working milestone, when blocked and at the end, give me a brief progress report. Say what is done, what you have tested, what remains, what needs my decision and what you recommend next. If blocked, ask one precise question and tell me which independent parts you can still complete within scope.
>
> Implement and test the approved change. Open or update a draft PR if available. Put the task reference and a shareable report in the PR body. Keep sensitive decisions in our private conversation. If you cannot create a draft PR, give me the branch, commit and exact remaining step. Do not substitute a ready-for-review PR. Stop after the report. Do not merge, deploy, charge anyone or begin another assignment.
>
> Task reference and approved plan — [insert here]

### Shareable PR report format

- Task reference and outcome
- Status and latest tested commit
- Completed work
- Tests passed, failed or skipped
- Remaining work or specific decision needed
- Suggested next action and estimated review time
- Draft PR link if available in the chat report

This brief specifies proposed changes. No agent integration, scheduled report or repository change has been enabled.
