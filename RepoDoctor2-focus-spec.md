# RepoDoctor2 • When to challenge a new start

Companion to the continuity plan, based on main at 27a8f48. The HTML prototype uses fictional states and a fixed sample date. The rules below specify production behavior.

## Product objective

Help the owner finish important work while staying free to capture any idea. A successful intervention preserves the new idea, identifies a concrete alternative and keeps the owner in control. Do not optimize for how often the owner accepts advice.

## Count what needs a person

Start with an adjustable limit of three distinct projects that have an actionable step for the owner. Group outcomes under a project ID, defaulting to repository ID until grouped intentionally. Count multiple outcomes in the same project once. Also show the number of actions and the sum of known human effort estimates. Show the unknown count separately. Never add agent runtime to human effort.

| Event | Expected result |
| --- | --- |
| Capture an idea, inspect a repo, switch tabs or reopen existing work | No challenge |
| Start a fourth project with a planning or review task | Offer one alternative and a one-click override |
| A Claude thread continues without needing input | Exclude it from owner workload |
| Claude reports a draft PR or asks a decision | Add one action. If now over capacity, quietly update the digest |
| Another task in the same project needs a decision | Increment actions only |
| Work depends on another person | Exclude until follow-up is due. Keep the date visible |
| Owner starts an urgent exception | Always allow. Keep the prior checkpoint |
| Scan fails or is incomplete | Show last known workload and time. Avoid a definitive count-based interruption |
| Owner snoozes advice or turns it off | No interruption. Continue recording deadlines |

## When to interrupt

Only interrupt an explicit attempt to start a new project in RepoDoctor when the projected count exceeds the selected limit. No pop-ups on launch or refresh. Work started directly in Claude can only be recognized later from evidence. Put it in the next digest. Never imply that RepoDoctor can intercept an external action.

Offer these choices in order.

1. Save this idea and open the most valuable action that fits the current time budget. Say whether it will actually free a slot. If no action fits, offer a smaller verifiable step or omit the shortcut.
2. Park a named project and start this one. Only suggest a swap when the outgoing project has one remaining owner task, a saved checkpoint, no protected deadline, no outstanding decision holding up someone else and no running assignment that would be abandoned. Never cancel an agent or erase a branch.
3. Save the idea without starting work.
4. Start anyway. Do not require a justification. Suppress repeat challenges on the same intent across tabs and refreshes.

Before a swap, show the exact saved return instruction and offer a revisit date. Store both transitions atomically. Keep Undo available until a later edit conflicts. If a competing update arrives, preserve the new idea and ask the owner to reconcile the conflicting task.

## Choosing the three cards

Always surface overdue or approaching deadlines separately, including parked projects. For normal cards, select feasible actions by an explicit deadline at risk, an answer that releases waiting work, a review that completes a deliverable, then a pinned or intentionally paused task. Break ties by waiting time then stable task ID. Choose at most one card per project. Use the 5, 20 and 60 minute controls to filter estimated owner time. Never pretend a 45-minute task fits a five-minute window. Show the reason, estimate, evidence time and one next action. Keep the complete list accessible.

A deadline seven days away may deserve a reminder. It should outrank everything only when remaining dependencies, required lead time or an explicit owner instruction justify it. Use America/Chicago for day boundaries. Never schedule or perform a charge based on a reminder.

## Coding handoff

- Add a pure focus selector alongside nextup.py. Input consists of persisted outcomes, preferences, current time, evidence completeness and proposed start. Return owner actions, distinct count, known minutes, unknown estimate count, protected dates, three picks, eligible swaps and a reason for showing or suppressing advice.
- Use the continuity plan's durable IDs and decision history. Persist settings, captured ideas, start intent IDs, checkpoints and undo records in models.py. Keep user decisions independent from AI regeneration. Do not silently overwrite a prior decision when recording a note.
- Add the strip to templates/next.html and use the same task-specific links for Resume, exports and Markdown. Keep existing safe session URL handling. Render a read-only digest on the hosted snapshot with observation timestamps. Keep private decisions out of public portfolio output.
- For Claude Code on the web, use the approved task reference and report format in the continuity plan. Show reported progress separately from verified CI. The agent stops after implementation, tests, draft PR and report. No automatic assignment, merge or deployment follows a focus choice.
- Test each table row, stale observations, duplicate report deliveries, partial scans, two owners with identical repo names, a deadline crossing midnight, reloading after override, a swap interrupted by a concurrent edit and the same flow at mobile width.

## One-week pilot

Start with three projects. On Friday review what was completed, which ideas were preserved, how often the owner resumed within 30 seconds, which decisions were repeatedly requested and which alerts were dismissed as irrelevant. Adjust the limit only with owner approval. If a recommendation frequently gets ignored, examine its reason and evidence before changing the threshold.
