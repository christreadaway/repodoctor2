# REPODOCTOR2 - Session History & Project Status

**Repository:** `repodoctor2`
**Total Sessions Logged:** 28
**Date Range:** 2025-02-14 to 2026-12-16
**Last Updated:** 2026-12-16 (Session 28)

This file contains a complete history of Claude Code sessions for this repository and current project status. Sessions are listed in reverse chronological order (most recent first).

---

## Session 28 — 2026-12-16 (Focus: one answer on every screen, the Next Up strip, reports back from Claude)

Branch: `docs/focus-spec`. Asked to plan the improvements in `RepoDoctor2-focus-spec.md` and `RepoDoctor2-continuity-plan.md`, then "3 project limit?" (answered: count chosen work, not every repo with an open branch), then "build out everything I need here". Built all four stages of `RepoDoctor2-build-plan.md`.

### Decisions
- **The limit counts chosen work.** A project counts when it has a task that needs you: open, or waiting on someone whose follow-up date has come. Work with Claude, parked work and the wider inventory don't count. Default 3, adjustable 1 to 6.
- **Identity is the GitHub id, then owner/name.** A bare name is never an identity; stores keyed by name write owner/name only when two owners share it, so existing data keeps working.
- **Recap key** is owner/name, branch and the window preset plus its local start date (not the raw window key, which changed every day).
- **A "Decision needed" report is derived on read,** not written: the selector treats a handed-off task whose report asks a question (and that you haven't answered since) as your decision. That keeps "a GET never writes" true.
- **Report evidence lives in `data/continuity_evidence.json`** (regenerable cache). PR links and delivery records live in `~/.repodoctor/continuity.json`, written only by POSTs.
- **Delete merged branches does not refuse capped repos** (each branch is verified live), only failed repos and stale rows. Deviation from the plan, on purpose.
- **Land on Next Up** applies only to a fresh open of the app (no Referer), so the My Repos link still works.

### What we built
- `resolver.py` (Stage 1): repo keys, PR view and lifecycle, recap fingerprint, `action_prompt`, `primary_action`, `other_sessions`. Used by sessions, inflight, nextup, resume, briefing, program and portfolio.
- `continuity.py`: task store with `RD-XXXX` refs, revision-checked edits, conflicts, decisions with supersedes, defer, verify, cancel, park, restore, swap, undo, ideas, start intents, return card, handoff, PR linking.
- `focus.py`: the pure selector, evidence from In Flight plus refresh reads, `effective_task`.
- `report.py`: `parse_report`, `find_ref`, `refresh`, `ci_state`, `agent_status`.
- `pilot.py`: the Friday numbers from `pilot.log`.
- `app.py`: `/focus/task`, `/focus/task/<id>/<action>` (select, decide, checkpoint, defer, ack, verify, cancel, park, restore, handoff, take-back, edit, link), `/focus/start`, `/focus/idea`, `/focus/undo`, `/focus/settings`, `/focus/refresh`, `/next/debug`, `/next/pilot`, Focus cards on Resume, the phone digest (`_focus_digest`), landing preference.
- Templates: `_focus_strip.html`, `focus_debug.html`, `focus_pilot.html`, `_pilot_panel.html`; Focus screen in `snapshot/body.html`; Friday panel on `review.html`.
- Logs: `data/logs/continuity.log`, `data/logs/pilot.log` (ids, refs, codes only).

### Current status
- ✅ 1,356 tests passing (was 1,175), including the 12 acceptance tests unmodified.
- ✅ Chromium at 390px and 1280px: strip, challenge, save, debug and pilot pages; no horizontal scroll, no console errors.
- 🚧 Not yet run against the real GitHub accounts or a real report from Claude Code on the web.

### Next steps
1. On the Mac: WORK ON THIS on a Do next row, COPY HANDOFF into Claude Code on the web, then REFRESH REPORTS after the draft PR appears. Check the report shows and the PR links.
2. Run the pilot week. On Friday, read the panel on Weekly review: is the median time to a first action under 30 seconds, and did ideas wait instead of starting?
3. Decide whether groups and category badges should also move to owner/name keys.

### Questions / blockers
- Default owner minutes (decision 5, review 15, verify 20): keep or change?
- The phone digest shows titles and counts only. Say so if it should ever show decision text.

---

## Session 27 — 2026-12-08 (Portfolio export: current summaries of every project, plus a password-protected share page)

Branch: `claude/serene-thompson-l1m4aq`. Asked for "a portfolio export in the product that scans everything for updates and provides a 2-3 line, accurate summary of each project", then mid-build: "what if we password protected this somehow and allowed people to access the summaries list" and "it should show all projects" (personal account and the organization).

### Decisions
- **A new summary, not the Selector blurb.** The blurb is written once and never refreshed, reads only docs, and guesses "how finished". The export summary has its own store and a fingerprint of the repo state it was written against (`portfolio.summary_fingerprint`: last push, description, default branch, archived, prompt version). Fingerprint mismatch = "changed", and the export always says so.
- **"Scans everything" = the real scan**, run strict: `get_repos(strict=True)` raises on a failed page, so a GitHub hiccup can't quietly shrink the list. The old scan stays in place when that happens.
- **Accuracy over coverage.** Strict reads for the tree, each doc, the README and the commits (`fetch_summary_sources`); one failure means no summary. Commits with dates go in the prompt so stale docs can't pass as current state. CLAUDE.md is excluded as a source. The system prompt forbids invented features, numbers and completion percentages, treats repo text as material and not instructions, and keeps private names and contact details out.
- **Every project once.** A repo with two tags is written out under the first and is a "see X above" pointer under the second.
- **Sharing = an encrypted file, not a new public site.** Reuses `snapshot.encrypt` and `build_shell` (now with optional lock-screen wording; the phone snapshot's output is unchanged). Where the file goes is the owner's call. A hosted link for it would be a follow-on.
- **Both accounts.** The scan already asks for owner, collaborator and organization repos. The export now shows per-account counts, the owner on each line, and a plain note when only one account is visible (token not authorized for the organization).

### What we built
- `github_client.py`: `get_repos(strict=)`, `read_text_strict`, `recent_commits_strict`, `fetch_summary_sources`.
- `portfolio.py`: fingerprint and status, prompt, `clean_summary`, `export_stats`, `export_sections`, the new `compose_markdown`, `share_body_html`. Dates are Central.
- `models.py`: `portfolio_summaries.json` store with prune.
- `app.py`: `POST /api/portfolio/export/scan`, `POST /api/portfolio/summary/<owner>/<name>`, `POST /portfolio/share.html`, the Export tab, `_pf_event` (portfolio.log + app.log).
- `static/js/app.js`: `runGenerationQueue` gained `prepare`, `concurrency` and `onDone`; it also stops early on a rejected API key or a GitHub rate limit.
- `templates/portfolio.html`: Export tab (stats, CHECK FOR UPDATES, share form, preview, export log).
- `hosted.py`: export summaries added to the notes sync.

### Current status
- ✅ 1,175 tests passing; browser run at 390px and 1280px against a fake GitHub.
- 🚧 Not run against a live Anthropic key or the real GitHub accounts from this session.

### Next steps
1. On the Mac: Portfolio → Export → CHECK FOR UPDATES, then read a dozen summaries against the repos and tune the prompt if any overstate.
2. Confirm the organization's repos are counted in the header; if not, authorize the token for the organization on GitHub.
3. Decide whether the protected page should also publish to a link (second Netlify site) instead of being a file.

---

## Session 26 — 2026-12-06 (Hosted site: GitHub keeps the phone copy fresh with the Mac off)

Branch: `claude/fervent-tesla-2deufw`. Asked "is this deployed on Netlify so I can see where I am on all projects and where I left off?", then "I'd really like this to be Netlify deployed", then "rebuild this as a hosted version" and, mid-build, "give me that option ALSO". Read as: keep the Mac app exactly as it is AND add a hosted version on top, from one codebase.

### Decisions
- **Netlify can't run this app** (Python, 30-90 s scans, local files), so the Python runs on **GitHub Actions** instead: `hosted_build.py` runs the real app headless every ~2 hours and on demand, and publishes the same passphrase-encrypted snapshot to the phone snapshot's Netlify site. Same link, same passphrase, no new hosting account, free.
- **Read-only.** Editing (tags, trackers, AI generation) stays on the Mac; the Mac syncs those notes, encrypted, to a second ciphertext-only Netlify site (`state.bin`) that the build reads.
- **More on the phone copy:** Left off (Claude Code sessions from the last 14 days, with AI recaps), In flight, Projects with a Resume packet for each project pushed in the last 60 days (up to 20), Status (build time, how it was built, decrypted build log). The Mac's PUBLISH NOW builds the same views.
- **One GitHub secret** (`REPODOCTOR_HOSTED`, an `rdh1.` setup key made in Settings → Hosted site) holding the GitHub token, Netlify token, passphrase and site ids. It lives in a `hosted-site` **environment limited to the default branch**, so a workflow on another branch can't read it; a repository secret is the fallback where GitHub won't make environments.
- **The repo is public, so its Actions logs are too.** `hosted_build.py` prints only fixed step names and counts; the detailed log is sealed with the passphrase (zlib + AES-256-GCM), uploaded per run as the `hosted-log` artifact, and opened on the Mac (VIEW BUILD LOG) or the phone (Status).
- **The job installs only exact, hash-checked packages** (`requirements-hosted.txt`, compiled for Python 3.12 x86_64 Linux, `--require-hashes`), never a fresh release, because it holds the tokens.
- **The Mac knows whether GitHub has the current key** without ever reading it: it compares when the secret was saved with when the current key was first shown (60 s clock slack). RUN NOW refuses a missing or older key; a new passphrase or phone site pauses GitHub's schedule until the new key is in.

### What we built
- `hosted.py`: setup key, seal/unseal, notes export/import and sync, which projects get packets, the Actions API (workflow, enable/disable, dispatch, environment + branch rule, secret metadata, runs, per-run log artifact), settings in `~/.repodoctor/hosted.json` (never a secret).
- `hosted_build.py`: the headless build (scan, In flight, sessions, packets, notes, publish), with fixed public messages and the sealed log; a RUN NOW without the secret fails loudly, a scheduled one exits quietly.
- `.github/workflows/hosted-site.yml`: schedule `17 */2 * * *` + workflow_dispatch, `contents: read`, the `hosted-site` environment, one concurrency group, actions pinned to current majors (checked).
- Settings → Hosted site: TURN ON, the setup key page (COPY KEY, COPY NAME, environment link, RUN NOW), RUN NOW, CHECK, VIEW BUILD LOG, SHOW SETUP KEY, TURN OFF; snapshot TAKE DOWN turns it off too; notes sync after each scan and publish.
- Snapshot renderer: the four new views, tab nav, Resume packets with COPY PACKET.
- Logging: the Mac side to `data/logs/hosted.log` (JSON lines, never a secret), the build to the sealed per-run log; both have COPY FOR CLAUDE CODE.

### Fresh-eyes review (agent): 1 high, 3 medium, 3 low, all fixed with tests
- **High:** a passphrase change didn't stop GitHub refreshing the OLD site under the retired passphrase. Now a new passphrase or site pauses GitHub's schedule (`paused_for_key`) before anything is published; RUN NOW turns it back on only after GitHub has the new key.
- **Medium:** the secret was readable from any branch, and the job re-resolved unpinned packages every 2 hours. Now a branch-limited environment and hash-locked packages.
- **Medium:** the Mac couldn't tell why a run failed. A scheduled run with no key looked green; VIEW BUILD LOG either looped ("no log yet, RUN NOW") or showed an older run's log. Now the log is always the newest finished run's own; a run without one says why and links its public log; CHECK marks a green run with no log "Built nothing (no setup key)"; RUN NOW and CHECK read the secret's saved time.
- **Medium:** RUN NOW never re-sent notes that went missing on Netlify. It always re-sends now.
- **Low:** a GitHub outage at the sign-in check was blamed on the token (only a 401 is now); a connection dropped mid-download failed the whole build (now it builds without notes); a CHECK racing TURN OFF recreated the settings file (now re-checked under the lock); recent projects past the 20-packet limit were called "quiet" (now counted separately).
- **Found in the browser:** RUN NOW on the key page was refused, because `Referrer-Policy: no-referrer` makes the browser send `Origin: null`, which the app's cross-site guard rejects. Now `same-origin`, with a regression test.

### Tests
**1,141 passing, 472 subtests** (was 1,072):
- `test_hosted.py` (43): setup key, sealing, notes sync, packet selection, the Actions API (per-run logs, environment, secret freshness), headless end-to-end builds through `tests/hosted_e2e_runner.py` (no notes, no key on a schedule vs on RUN NOW, a cut-off key, token rejected, GitHub down, notes dropped mid-download, phone site gone, a scan crash, dry run), and guards that the lock file covers every runtime package with hashes and the workflow keeps its safety settings.
- `test_hosted_routes.py` (26): every Settings action, the environment and repository-secret paths, refusals for a missing / older / changed key, the pause on a new passphrase or recreated site, CHECK's "built nothing" and its race, the build log page (no run, no log, expired, older passphrase).
- Chromium at 375px and 1280px: every hosted view on the phone page, the Settings card and the key page (COPY KEY copies the key, RUN NOW posts); no console errors, no horizontal scroll.
- The hash-locked install was run for real on Python 3.12.
- Not run here: `sfw` and `pip-audit` aren't available in this container. No new packages were added to the app.

### Next Steps
1. Merge `claude/fervent-tesla-2deufw` into `main` on GitHub (the workflow has to be on `main` for TURN ON to find it), then pull and launch the Mac app as usual.
2. Settings → Hosted site: app password → TURN ON. On the next page: COPY KEY → open your `hosted-site` environment → Add environment secret → name `REPODOCTOR_HOSTED` → paste → Add secret. Back in RepoDoctor: RUN NOW, then CHECK about five minutes later.
3. If you ever change the phone snapshot passphrase: SHOW SETUP KEY → replace the secret on GitHub → RUN NOW.
4. On your Mac, run `pip-audit` against `requirements-hosted.txt` now and then (checks the locked versions for known CVEs).

---

## Session 25 — 2026-11-09 (Phone snapshot: encrypted read-only copy on Netlify)

Branch: `claude/sweet-fermi-yt1v9m`. Asked "is this set up to run on Netlify?" — no: the `netlify/` folder is an old Node.js port of the first few screens, decommissioned 2026-07-23, and the real app can't run on Netlify as-is (10–26 s function limit vs 30–90 s scans / reads, local files + in-memory caches, and it kept the GitHub token online). Offered three options; chose **1, the read-only snapshot**: "use multiple agents, fix low→critical bugs, then update .md files."

### Decisions
- **Encrypt on the Mac, decrypt in the phone's browser.** Netlify password protection is a paid feature and still leaves plaintext on Netlify; client-side encryption keeps Netlify ciphertext-only on the free plan. AES-256-GCM, PBKDF2-SHA256 600k iterations, fresh salt + nonce every publish.
- **Netlify zip deploy through its API** (no Netlify CLI, no Node, no git link): the app creates the site, uploads, waits until ready.
- **Secrets on the Mac only,** encrypted with the app password in `config/snapshot.enc`, same scheme as the GitHub / Anthropic keys, unlocked at login.
- **Read-only and self-contained:** in-app links (Tracker, In Flight) dropped; OPEN SESSION and GitHub links kept; COPY PROMPT works on the phone.
- "Remember on this device" is opt-in and stores a non-extractable key in the phone's IndexedDB, never the passphrase.
- **Getting it onto the phone:** a QR code in the card. No new dependency: `qr.py` is a small spec-exact encoder, checked against a reference library.
- **Keep the phone link stable.** Only a new passphrase changes it, because Netlify keeps every old deploy at its own address, so the old site has to go. The new site goes live first; the old one is deleted after.
- **Never forget a live site.** If RepoDoctor can't delete an old site (another Netlify account, revoked token), the card keeps listing it with where to delete it.
- Asked before touching `main` this time (the request didn't mention it).

### How it was built
- Two builder agents in worktrees, new files only: the renderer (`snapshot.py`, `templates/snapshot/`, 46 tests + a 112-check browser run proving WebCrypto decrypts what Python encrypts under the hash-pinned CSP) and the Netlify client (`netlify_publish.py`, 68 tests, checked against Netlify's published OpenAPI spec).
- This session: encrypted secrets storage, Settings card with step-by-step token instructions, setup / publish / preview / takedown routes, `_snapshot_data` (one Stats read widened to YTD serves all four ranges), PUBLISH TO PHONE on Weekly review, 18 route tests; merged both branches.
- Fixed while integrating: the Netlify client retried a POST /sites after a 502/504, which could leave a stray empty site → POSTs retry only on 429/503; one snapshot log path for app + renderer.
- Fix rounds used two more helper agents in worktrees: the passphrase-strength rewrite plus phone-page polish, and `qr.py`. The settings card, the publish / replace / recover flow and their tests were done here. The one cross-agent change: the app now takes its build label from `snapshot.make_built_label`, which shows seconds.

### Review round 1: security (agent)
0 critical, 0 high, 3 medium, 5 low. All fixed in `a418f60`, with tests:
- M1: a page on another 127.0.0.1 port could POST through a 307 with `Origin: null`. The guard now refuses `null` / foreign origins and any `Sec-Fetch-Site` other than same-origin / none.
- M2: a credential reset left `snapshot.enc` encrypted with the old password, so it could never unlock and the site couldn't be taken down. A reset now deletes it and marks the snapshot as needing setup.
- M3: weak passphrases were accepted, including the app password itself. Added strength rules and SUGGEST.
- L4–L8:
  - orphaned site on a token change;
  - plaintext passphrase in localStorage (now a non-extractable PBKDF2 key in IndexedDB, with the old copy migrated and removed);
  - a labeled site name (now 24 random characters);
  - size leak (padded to 32 KB) and old deploys surviving a passphrase change (new site);
  - autocomplete off;
  - TAKE DOWN needs the per-boot form token.

### Review round 2: end-to-end in Chromium (agent, fake Netlify, 11 scripts)
3 high, 5 medium, 14 low, all fixed:
- **H1:** every snapshot message was drawn at the top of Settings while the redirect scrolled to the card. Messages now carry a `snapshot-` category and render inside the card; the heading clears the sticky nav; a setup problem reopens the form.
- **H2:** a passphrase or token change DELETED the live site before creating the new one, and a failed create then said "Nothing was changed". Now it's create → publish → delete the old one.
- **H3:** a site deleted on Netlify silently turned the card back into first-time setup. Now the card explains it and offers CREATE NEW SITE & PUBLISH with the saved token and passphrase.
- **M1:** `password12345678` and similar passed. Guessable pieces are now stripped in a loop and only the rest is scored (helper agent).
- **M2:** a blank token now keeps the saved one.
- **M3:** a token-only change keeps the site and link.
- **M4:** a deploy timeout is kept as pending, with CHECK.
- **M5:** COPY LINK, and a QR code in an "Open it on your phone" panel (helper agent: `qr.py`).
- **LOWs:**
  - Settings card: URL wrap, SUGGEST nowrap, honest locked / reset / taken-down wording, UNLOCK in the card, a stale TAKE DOWN explains itself, a single charset, 44px buttons.
  - Phone page: trims and NFC-normalizes the typed passphrase, build time to the second, the preview hint aligned, 44px tap targets.
  - Weekly review: the overview wraps, and PUBLISH TO PHONE says it covers all repos.

### Review round 3: fresh-eyes code review of the round-2 fixes (agent)
2 high, 2 medium, 6 low, all fixed in `c562fe5`:
- **H1:** a 404 from a token on another account counted as "deleted", so an old site could stay live and be forgotten. `verify()` now returns an account fingerprint (a hash of the user id). Deletes only use tokens from the site's own account, and only that account's 404 counts. Sites that can't be deleted stay listed with a Netlify link and I DELETED IT.
- **H2:** TAKE DOWN claimed all was deleted. It now names what it couldn't delete and keeps it listed.
- **M3:** the card no longer promises a later publish will delete a site on another account.
- **M4:** the strength rules ran at build time, so tightening them broke publishing a saved passphrase and logged part of it. They now run only when a passphrase is chosen.
- **L5:** logout mid-publish caused a 500. The secrets are read once, and a credential reset waits for the lock.
- **L6:** a status check that failed after upload is now pending, not a failure.
- **L7:** the no-site card gets TAKE DOWN, the old-site list, and why there's no site.
- **L8:** messages only name buttons that are on the page.
- **L9:** a new site never inherits the old link.
- **L10:** a failed save removes the new site and keeps the secrets in step.

### Tests
**1,072 passing, 410 subtests** (was 867):
- `test_snapshot.py`: render, crypto, passphrase rules incl. 2,000 SUGGEST samples, shell.
- `test_netlify_publish.py`: client, retries, scrubbing, account fingerprint.
- `test_snapshot_routes.py`: 53 tests for setup, change, replace order, accounts, recovery, CHECK, UNLOCK, TAKE DOWN, guard, card states.
- `test_qr.py`: 13 known answers matching a reference QR library, plus structure.

Chromium at 375px and 1280px against a fake Netlify:
- 172 checks (each message in view, setup / change / failure / recovery flows, no horizontal scroll, buttons at least 44px, no console errors);
- the Settings QR code decodes to the exact link with zxing-cpp and OpenCV;
- the phone page: 42 checks, plus unlock with trailing spaces;
- all 1,536 card state combinations render balanced HTML with the right buttons.

### Next Steps
1. Merge the branch to `main` on GitHub, pull, and launch as usual. There are no new dependencies.
2. In Netlify, go to User settings → Applications → Personal access tokens → New access token, and pick the longest expiration it offers. Then in Settings → Phone snapshot, paste it, click SUGGEST (or pick your own passphrase), enter your app password, and click SET UP & PUBLISH.
3. Scan the QR code in the card with your phone, enter the passphrase, and tick Remember on this device. Add it to your home screen.
4. Mondays: Weekly review → PUBLISH TO PHONE.

---

## Session 24 — 2026-11-09 (Do next, Weekly review, OPEN SESSION, health grade, What we shipped, parallel scan, key check)

Branch: `claude/sweet-fermi-yt1v9m`, pushed to `main` on request. Asked for ideas to improve the app, then: "let's do 1, 2, 4, 5, 6, 7, 12 … test comprehensively and fix low→critical bugs, then update .md files and push to main … use multiple agents if helpful."

### How it was built
- Four builder agents in separate git worktrees (scan + key check; OPEN SESSION; health grade; What we shipped), this session built Do next + Weekly review, then merged all four branches and integrated them. Merge anchors (`[S24-x]` START/END blocks in `style.css` / `models.py` / `app.py`) kept parallel edits apart; the worktrees branched from the last pushed commit, so the CSS block conflicts were resolved by moving each block into its anchor.
- Then two independent reviewers: one on backend correctness + security, one adversarial browser sweep of every touched screen at 375px and 1280px.

### Decisions
- **Do next replaces Recent sessions as the Next Up landing page.** Ranking is deterministic (MERGE oldest-first because PRs rot; FINISH / OPEN A PR / DECIDE newest-first because context is warm). P2/P3 tracker actions are counted, not listed. PLANNED only for repos with nothing else, capped at 12. Merged-branch cleanup is one row, not one per branch.
- **Weekly review = last 7 days**, reusing the Stats 90-day cache (no extra GitHub read). "Gone quiet" = active in the last 90 days, silent for 21+.
- **OPEN SESSION**: newest commit with a link wins; In Flight/Resume newest overall, Recent sessions newest within the card's window. One shared `open_session` macro.
- **Health grade** weights activity and branch hygiene over doc freshness, so neglect drives the grade; unknown checks are rescaled out, not failed. A repo tagged "Archived" is not graded (a way to park repos).
- **What we shipped** is keyed by content (commit SHAs + PR numbers), not dates, so rolling presets reuse paragraphs; buttons live in a panel (the header would wrap on a phone).
- **Anthropic key**: GitHub stays the login gate; an invalid key warns, never blocks. Settings gained Update Anthropic key (re-encrypts with the app password) because the only option before was resetting every credential.

### What We Built
- `nextup.py` + `/next`, `/review` (+ `.md`), `templates/next.html`, `templates/review.html`, `do_next_item` macro, Next Up sub-tabs (wrap on phones), In Flight REFRESH `next` redirect, `data/logs/nextup.log`.
- `sessions.claude_session_url` / `safe_session_url`; `session_url` + `session_count` on In Flight items and Recent-sessions cards; Resume `primary_session`; OPEN SESSION chips and export lines; link counts in existing logs.
- `health.py` + Health column / tile on My Repos, chips on Portfolio, `health_breakdown` macro, `data/logs/health.log`; scan now carries GitHub's `archived` / `fork` flags.
- Stats "What we shipped": prompts, capping, fingerprints, `attach_summaries`, `data/activity_summaries.json`, two POST endpoints, panel + per-card paragraphs + STALE, Markdown; Weekly review shows them.
- `_scan_repos_parallel`; `ai_analyzer.verify_anthropic_key`; login warning; Settings key status + Update Anthropic key + CHECK KEY.

### Bugs fixed while building
- Next Up's five sub-tabs pushed every Next Up page 10px wider than a 375px phone → wrap on narrow screens.
- Recent sessions: the direct-to-main card truncated before removing commits already shown on PR cards, hiding real direct pushes; PR commits beyond the 30 shown could reappear as direct pushes.
- Resume first prompt clipped a long session URL at 375px.
- My Repos 500'd on a scan row missing branch counts / file lists; a missing doc-freshness value read "Current? No" instead of "—".
- Adding the Health column overflowed the table by 24px at 1280px; 28px-tall chips and a sticky tap highlight on phones.
- Stats panel title color lost to a later selector; `.btn-sm` 23.7px tall on phones (now 40px under 640px).
- Health's archived/fork exemptions could never fire (the scan dropped the flags) → carried through.

### Independent reviews — every finding fixed, each with a regression test
**Backend + security (0 critical, 1 high, 2 medium, 5 low):**
- High: health graded a repo with 8 open branches "A, No branches besides main" whenever the In Flight cache existed but hadn't read that repo → In Flight data is used only when it saw every branch the scan lists and didn't cap the repo; otherwise the scan count with a refresh note.
- Medium: a rate-limited / 5xx file-tree read during the scan read as "no files" → a confident F; the parallel scan makes that likelier → the scan's branch and tree reads are strict, so the repo becomes an ungraded error row.
- Medium: Update Anthropic key saved any text when Anthropic was unreachable, replacing a working key → refuses non-`sk-ant-` text; unverified keys are held unless "Save even if it can't be checked" is ticked.
- Low: key check broke on SDKs without `client.models` → plain GET /v1/models fallback; redaction ran after truncation (partial key in logs) → redact first, shared redactor; Do next: a blocked item hid the planned step, P2/P3 awaiting deploy never reached CONFIRM LIVE; hand-edited `inflight.json` / summaries in the wrong shape 500'd pages → cleaned at load; old scans can't exempt archived repos → re-scan hint.

**Browser sweep, 15 screens × 375 / 1280, adversarial fixture (0 critical, 4 high, 2 medium, 9 low):**
- High: In Flight treated a scan-error row as "tidy" and skipped it, so that repo's PRs vanished from Do next / Weekly review (made likelier by the stricter scan) → error rows are always read.
- High: Weekly review, Resume, Recent sessions, In Flight and Do next said "nothing" for repos GitHub couldn't read → each names the unread repos ("couldn't read"), page and Markdown; `gather_sessions(failures=…)`; Resume tracks failures per section.
- High: one long word in a commit/PR title widened Recent sessions / In Flight / Portfolio to 557–672px on a phone → wrap rules (and fixing my own first attempt, which squeezed timestamps until they spilled).
- High: Portfolio 500 before the first scan (pre-existing) → guarded.
- Medium: SUMMARIZE 401 sent you to Reset Credentials (wipes the GitHub token) → Update Anthropic key; Stats warns up front after a bad-key login; the overlay stops spinning on failure. Do next ranked planned steps for archived repos and forks → archived out, forks keep real work but no planned steps.
- Low: strict URL check in the OPEN SESSION macro; In Flight REFRESH kept `?kind`; tap targets 21–27px → 36–40px on phones; phone nav hid the active tab → scrolled into view + "more tabs" fade; Settings `#credentials` anchor; "fix-mobile-layout" lost its last word → only session branches drop the suffix; U+202E could spoof titles → bidi controls stripped; sort headers keyboard-operable; buttons / tag chips wrap instead of overflowing.
- Not fixed (known limitations): same-named repos under two owners share name-keyed storage; In Flight's refresh flash counts the whole portfolio on a filtered page.

### Tests
**867 passing** (was 560). New: `tests/test_nextup.py` (Do next + Weekly review), `tests/test_session_links.py`, `tests/test_health.py`, `tests/test_activity_summaries.py`, `tests/test_scan_and_keys.py`, `tests/test_session24_review.py` (every review finding). After the fixes, the reviewer's own harness re-ran clean: 15 screens × 2 viewports, no console / page errors, no dialogs, no horizontal scroll with realistic or adversarial data, keyboard reaches 100% of controls; copy, download, health breakdown, SUMMARIZE (incl. the 401 path), tier jumps, refresh round-trips and nav all pass.

### Next Steps
1. Pull `main` and launch as usual (no new dependencies). Next Up now opens on **Do next**; press REFRESH FROM GITHUB once so branches and PRs are current.
2. Monday: **Weekly review**. For plain-English paragraphs, Stats → Week → SUMMARIZE first.
3. My Repos: sort by **Health** and open the breakdown on the lowest grades; tag repos you've parked as "Archived" to stop grading them.
4. If you change the Anthropic key, use Settings → Update Anthropic key.

---

## Session 23 — 2026-11-09 (Stats: what changed across every repo, any date range)

Branch: `claude/sweet-fermi-yt1v9m`, pushed to `main` on request. The ask: "a view in my metrics to look across all my repositories to see what we've updated in the last week, month, quarter, YTD, or any custom date range — does this exist? If not, build it out, test comprehensively, fix low→critical bugs, push to main."

### Did it exist?
No. Stats had fixed 1d / 3d / 1w / 2w / 1m / 2m chips, showed commit COUNTS only, and reached back 60 days at most. Next Up covered Today / Yesterday / Last 3 / Last 7 or one single day. Nothing showed quarter, YTD, a custom range, or WHAT changed.

### Decisions
- **Lives on Stats, not a new tab** (the nav stays at ten). One range picker drives the whole page; "What changed" is the default view.
- **Rolling presets:** Week = last 7 days, Month = last 30, Quarter = last 90, YTD = Jan 1 → today. Calendar month/quarter is one Custom range away. Days are whole local (Central) days, both ends inclusive, same as Next Up.
- **What counts as "updated":** commits that landed on the default branch + PRs merged in range. Merge commits excluded (double counting). Unmerged branches stay in In flight.
- **One 90-day read** serves Week / Month / Quarter (and YTD in Jan-Mar); YTD later in the year and custom ranges through today widen it once; a custom range in the past gets its own bounded since→until read. Hourly expiry.
- **Fail loud, not quiet:** a new strict paginator raises on any failed page, so a rate-limited repo is reported as unreadable instead of quietly showing fewer commits. The existing lenient `_get_paginated` (used by every other screen) is unchanged.
- Dropped the 1d / 3d / 2w / 2m chips on the Commits chart (Custom covers them).

### What We Built
- `activity.py`: `DateRange` + `resolve_range` (presets, custom, notices for every adjustment: swapped, future, pre-2008, unreadable), `fetch_floor`, `fetch_repo` / `gather` (parallel, auth errors cancel the rest), `build_report` (rows, updated / idle / failed kept disjoint, totals, timeline in day / week / month buckets), `compose_markdown`.
- `github_client.py`: `_get_paginated_strict`, `get_commits_range`, `get_merged_pulls_since` (closed PRs newest-updated first, stops at the first page older than the window), `_parse_iso`.
- `app.py`: `/stats` rebuilt on a lock-guarded activity cache (scan-keyed, hourly, self-heals failed repos, serves a stale read marked offline when the app lost its GitHub connection), REFRESH as redirect-after-fetch, `/stats/export.md`. Old `_stats_cache`, `PERIOD_DAYS`, `_collect_repo_activity` removed. Stats now uses the shared saved group like every other screen.
- `templates/stats.html` + CSS: range chips + Custom form, KPI tiles, accessible timeline (hover or keyboard focus shows each bucket), What changed cards, idle disclosure, range-driven Commits chart with By group rollup, loading message after 400 ms on slow reads, view remembered in localStorage.
- `models.log_activity_event` → `data/logs/activity.log` (fetch, fetch_error, view, export, range_adjusted).

### Bugs fixed along the way
- **Low (test):** `tests/test_inflight.py::test_packet_composes_all_sections` started failing on its own on 2026-11-07: its Oct 24 fixture commit aged past the 14-day STALE line under the real clock. Clock pinned to the fixture date.
- **Low:** Stats ignored the saved group (every other screen honors it) → now uses `_resolve_active_group`.
- Caught in my own browser pass before commit: hidden timeline tooltips still widened the page by 23px on a 375px phone → kept out of layout until hover/focus and anchored by thirds.

### Independent review (separate agent, each finding reproduced with a script) — all fixed
- **High:** when GitHub couldn't be read, the page still said "Nothing landed in this range" under the red banner (and KPI "0 of 3"). → Empty state now says "No activity found in the repos GitHub could read" and that it is not a claim about the unread repos; KPI reads "of N read".
- **Medium:** failed repos were re-read on EVERY view while holding the fetch lock; behind a secondary rate limit each preset click stalled 60s, and REFRESH retried twice. → 5-minute per-repo backoff, a widening read carries the failure instead of re-reading, the GET after REFRESH doesn't retry. 403 now says "access denied (SAML / policy / scope)" unless GitHub actually says rate limit.
- **Medium:** truncation wasn't tied to the range: an old custom range on a repo with 5,000 newer commits showed it as "Not updated"; afterwards Week falsely said "partial". → Past custom ranges get a bounded read with `until`; capped reads record how far back they are complete, and only ranges starting before that are marked partial ("Only partly read" list + banner + Markdown), never idle.
- **Medium:** Code Size showed "n/a" for a repo whose commit read failed (size comes from the scan). → n/a only on the Commits view.
- **Low:** a merge pushed without a PR (branch commits older than the range) left the repo "Not updated". → merges count toward "updated", active days and last update; card shows "Merges (no PR)".
- **Low:** REFRESH forwarded every query arg into `url_for` (`&endpoint=x` → 500, `&_scheme=https` → dead redirect). → only `range`/`from`/`to`/`group` are carried.
- **Low:** 2008→today drew 227 monthly columns: blank chart and off-screen on a phone, and 227 tab stops. → quarter / year buckets past 2 / 6 years (≤31 columns), the plot is one tab stop with arrow / Home / End keys, and the loading caption is `aria-live`.
- **Low:** a scan finishing mid-read could key the cache to the new scan without its new repos, which then showed as idle. → each request uses one scan snapshot for the repo list and the cache key; a repo with no read at all shows "Not read yet".
- **Low:** the default first read reached back to Jan 1 (313 days in November) every hour. → 90-day default read; YTD widens on demand.

### Tests
**560 passing** (was 484 + 1 failing). New `tests/test_activity.py` (~75): range presets / custom / every bad-input path / DST day / cross-year labels / half-open local bounds / fetch floor; strict pagination (409, 403/404/5xx raise, truncation, PR early stop); fetch + gather (failure isolation, auth error propagates); report (merge exclusion, PR-only repos, idle vs failed disjoint, sorting, portfolio active days, truncation); timeline day / week / month incl. year end; Markdown; routes (one fetch serves every preset, earlier custom refetch, failed repo retried alone, refresh redirect, TTL, new scan, not connected with and without cache, auth error, bad range notice, group scope + links keep range, export, logging, POST /scan clears cache, plus a regression test per review finding: retry backoff, REFRESH arg allow-list, all-failed empty state, range-aware partial reads, merge-only repos, bounded past ranges + LRU cap, snapshot keying, 403 cause wording, ≤31 timeline columns). Three old Stats tests rewritten for the new client. Chromium at 375 / 1280: 32 interaction checks (view switching + persistence, by-group rollup, custom swap, group keeps range, copy to clipboard, download, keyboard tooltip, refresh, bad date notice), 3 loading-message checks, 12 checks for the review fixes (one tab stop + arrow keys, aria-live, 2008→today on a phone = 19 visible yearly bars inside 375px, Code Size for an unread repo), no console errors, no horizontal scroll. The reviewer's five repro scripts re-run clean.

### Next Steps
1. Pull `main` and launch as usual (no new dependencies). Open **Stats**: the first visit reads every repo back 90 days (5-30s on a big account), then Week / Month / Quarter are instant; YTD widens the read once.
2. Try **Quarter** and **YTD**, then COPY FOR CLAUDE to paste a portfolio "what changed" report into a chat.
3. Possible follow-ups: an optional AI one-paragraph summary per repo for the range; calendar presets (This month / This quarter) if rolling windows don't match how you report.

---

## Session 22 — 2026-10-26 (Portfolio: themes, editable tags, infrastructure map)

Chris asked for three things: run it on Netlify; a screen that summarizes all repos at a high level and puts like projects together (investing / personal finance, marketing / GTM, school, church, infrastructure) to help context switching, with tags he can change and add; and a set of functional infrastructure repos (marketing, video production, security, messaging, BI / data viz, courseware, others as found) to tie any new build to.

### Decisions
- **Netlify: "not now."** Asked with three options (read-only static snapshot, full rebuild as Netlify functions + Google sign-in + Firestore, or defer). Context: the hosted site was taken down 2026-07-23 because it kept the GitHub PAT online 24/7, the Node port is ~20 features behind, and Netlify's 10-26s function limit can't run 30-90s scans / AI calls. Recommendation for later: the static snapshot (no secrets leave the Mac).
- **Tags = groups.** No second data model: a theme picked on Portfolio filters every screen, which is the context-switching payoff. Categories stay single-select.
- **AI suggests, never applies.** Suggestions are reviewed and ticked first.
- **Components folded under Portfolio** so the nav stays at ten tabs (an 11th wrapped Settings onto a second line at 1280px).

### What We Built
- `portfolio.py`: `build_view` (sections per tag, Untagged, open-branch / active counts, one-liner from blurb → summary → description), `infrastructure_view` (17 functional areas → Components capabilities → top sources + assigned home), Markdown export, suggestion prompt + `normalize_suggestions` (known repos only, case-folds onto existing tags, flags NEW tags, skips tags a repo already has).
- Routes: `/portfolio` (`?tab=infra`), `/api/portfolio/tag`, `/portfolio/tags`, `/api/portfolio/suggest`, `/portfolio/suggestions`, `/portfolio/infra-home`, `/portfolio/export.md`. Logged to `data/logs/portfolio.log`.
- `models.py`: `tag_repo`, `create_tag`, suggestion and infra-home storage.
- `components.py`: Video Production, Audio & Transcription, Courseware, CRM & Contacts, Privacy & PII Redaction (+2 buckets: Media / Video, Courseware / Learning).
- `templates/portfolio.html` + styles; `portfolio_subnav` macro shared with Components.
- `COMPONENTIZATION_PLAN.md`: infrastructure area table with likely source repos from the real repo list (CRM and PII redaction surfaced from the list itself).

### Tests
**485 passing** (+15 in `tests/test_portfolio.py`: pure functions, seeding once, tag API incl. category single-select, tag manager, suggest → apply only ticked + forged pair ignored, AI failure saves nothing, infra home + export). Chromium: both tabs at 390 / 1280, no console errors, no horizontal scroll; real add-tag / new-tag / remove-tag round trip.

### Next Steps
1. Pull and launch, RE-SCAN, open **Portfolio** → SUGGEST TAGS → review and APPLY TICKED.
2. Portfolio → Components scan → SCAN COMPONENTS, then Infrastructure: pick a home repo per area.
3. Netlify later: read-only snapshot is the recommended path when you want it.

---

## Session 21 — 2026-10-25 (Delete merged branches + full bug sweep, critical → low)

Branch: `claude/confident-wright-gfnscy`, pushed to `main` at Chris's request ("build against the plan, fix low→critical bugs, update .md files, push to main"). The plan was Session 20's Next Steps: the one held-back write (delete merged branches) plus a bug sweep before first real use.

### What We Built
- **In Flight → delete merged branches** (`/inflight/delete-merged`, `GitHubClient.delete_branch`). Per-card DELETE BRANCH and a bulk DELETE ALL N MERGED bar, both `data-confirm`. Server re-verifies every target live (compare shows 0 ahead, no open PR on that head, not the default branch, repo in scan), caps at 50, requires the per-boot token, drops deleted items from the cache under a lock, logs `delete_merged` with deleted + refused lists. 422 / 403 / 404 map to plain reasons.
- **Generic form helpers in app.js:** `data-confirm` on any form; the loading relabel now applies to every submit button with `data-loading-text` (In Flight REFRESH, RE-SCAN NOW, Program GENERATE, Components SCAN were silent before).

### Bug sweep
Four review agents (new modules / app core / data + GitHub modules / frontend in Chromium) each had to reproduce every finding; two fix agents took md_render and the session/brief modules while app.py, In Flight, Resume, Components and the GitHub client were fixed here. Everything below reproduced and has a regression test unless noted.

**Critical**
- md_render stored XSS: a code span inside a link URL was restored into `href="…"` unescaped (`[x](\`" autofocus onfocus=…\`)` fired on page load). Now: placeholders can't be forged, code spans escaped with quotes, generated anchors stashed, link schemes allow-listed (http/https/mailto/relative; entity- and control-char tricks rejected).

**High**
- `_safe_next` open redirect (`/\evil.com`, `/\t/evil.com`) → reject backslash, whitespace/control chars, any scheme or netloc.
- Branch names not URL-encoded in compare / tree calls (`fix#12` → `fix`). Would have let delete verify one branch and delete another.
- `start.command`: `lsof -ti:5001` also matched the browser's client sockets and killed it → `-sTCP:LISTEN`. Deps stamp never refreshed → reinstall when `requirements.txt` is newer. `start.ps1` uses `-State Listen`.
- `config/preferences.json` is tracked but the app rewrote it on every group switch → `git pull` in the launchers failed once upstream touched it. App now writes gitignored `config/preferences.local.json`, seeded once from the tracked file.
- Tests wrote into the real `data/logs/app.log`, `data/`, and `~/.repodoctor` → `conftest.py` + `REPODOCTOR_HOME` re-root every path during a run (verified: a full run leaves real files untouched).
- Console logging silent (basicConfig no-op after the file handler; `REPODOCTOR_DEBUG` ignored) → explicit console handler + level in `__main__`.
- Yesterday pruned repos on the cached scan's `pushed_at` even when the scan predates the window → prune only when `scanned_at` ≥ window end.
- Refusal/truncation from the AI saved an empty brief/recap/program brief as fresh → generators raise; routes already return 502 without saving.
- DNS rebinding could read the reset token and wipe credentials; cross-site POSTs from other localhost ports weren't blocked → `before_request` Host allow-list + Origin check.

**Medium**
- In Flight: compare cap hid PR branches (PR branches now first and uncapped; banner names truncated repos); failed compares claimed "0 commits" (new CHECK ON GITHUB status); squash/rebase merges never MERGED (closed-PR page + tip == PR head); tidy-repo skip never fired (scan stores `["main"]`), and is skipped entirely when the scan is a day+ old.
- Components scan: dead PAT / rate limit recorded as "no files" and overwrote the cache → `strict` tree fetch, auth re-raised, failed repos keep their last detection and are named in the flash. Same for Firestore scan and Docs (auth re-raised; failed repo keeps its prior row).
- Resume: README fallback skipped when any spec doc existed; draft-PR first prompt said "open a PR"; Docs link could open a same-named repo or the group's first repo (owner now passed and matched on Docs).
- `"repo" in scopes` substring let `public_repo` through → exact scope match.
- CREATE GROUP overwrote an existing group; saving a group dropped members not in the scan; category groups could be renamed/deleted (emptying categories); rename orphaned Program notes/briefs.
- `_load_json` renamed a good file to `.corrupt` on a transient OSError → retry once then raise; only parse errors rename.
- Tracker regenerate lost status clicks made during the 30-60s AI call → statuses changed on disk since the read are carried onto the new tracker under the lock.
- Sessions: closed-unmerged PRs never surfaced (`closed_at` missing); squash-merged PRs double-counted as direct-to-main work; main-branch recaps always looked stale.
- `tzdata` added to requirements (Windows has no tz database; day windows silently used UTC), with a warning on fallback.
- Tracker validator raised TypeError on list/dict ids (skipping the retry) → validation errors instead.
- Rate limit exhausted → each call slept 60s then failed; now fails fast with a "resets in N min" log line.
- API routes got an HTML redirect on GitHub/network errors → JSON 401/503 for `/api/` paths.

**Low**
- md_render: dropped list items on kind change/dedent, RecursionError on deep `>`, quadratic link/table/heading regexes (35s render), emphasis breaking generated links.
- Selector/Resume search and filters hid nothing (`display:flex` beat `[hidden]`) → global `[hidden]{display:none!important}`; Selector JS TypeError with no scan; empty group trapped the user with no group bar.
- Copy buttons stuck on COPIED! after a double click; tracker debug copy always claimed success; tracker "Open" filter not applied on load; tracker toolbar and debug page overflowed at 390px; long repo names stretched cards; failed category save left the dropdown on the unsaved value; Briefing COPY SECTION ids collided for same-named repos.
- Exports: Yesterday download ignored the group; In Flight download ignored the status filter; briefing filename with non-Latin-1 group names hung the request; export dates were UTC; resume filename not slugged.
- Stats cache never expired (now hourly); `?date=9999-12-31` 500'd; `1 commit aren't`; vendor-dir skip was case-sensitive; files over 1 MB rendered empty; spec_cleaner image/roadmap regexes; project_mapper matched "ParentPoint EDU" to `parentpoint`; briefing action sort TypeError.

### Tests
**470 passing** (was 395). New: `tests/test_session21_app.py`, `tests/test_session21_fixes.py`, +20 in `test_md_render.py`, new In Flight / guard / delete tests in `test_inflight.py`. Every page re-crawled in Chromium at 390px and 1200px with XSS fixture data: no console errors, no horizontal scroll; hidden-filter, double-click-copy and tracker-filter probes all pass.

### Not fixed (deliberately)
- Bare-name keying of briefs / summaries / groups / categories across owners (storage migration).
- Logout via GET; per-form CSRF tokens on every POST (the Origin check covers browsers).
- Reviewer's Sonnet pricing claim in `ai_analyzer.py` — not verified, left as is.

### Next Steps
1. On the Mac: double-click `start.command` (pulls main, installs the new `tzdata` dependency automatically), log in, RE-SCAN.
2. Next Up → In flight → READ FROM GITHUB. Try DELETE BRANCH on one MERGED card, then DELETE ALL.
3. Components → SCAN COMPONENTS, then start extraction #1 from `COMPONENTIZATION_PLAN.md`.
4. If you ran the test suite on the Mac before today, `data/logs/app.log` may hold fake test errors: Settings → Debug log will show them; they stop from here on.

---

## Session 20 — 2026-10-25 (In Flight, Resume packets, Components inventory, app-wide log, usability fixes)

Branch: `claude/confident-wright-gfnscy`. Chris came back to the product after two months with one ask ("review where we are, find usability fixes, help me run it and see exactly where we are across projects") and three goals for the coming weeks: componentize infrastructure across repos, see what coding he has kicked off across repos, and make context switching between campaigns easier.

### Where we were
- Branch equal to `main` at `4e568e9`; 327 tests green; docs current as of Session 19. Nothing broken, nothing half-finished.

### What We Built

**1. In Flight (`inflight.py`, `/inflight`).** Goal 2. Next Up answers "what did I do in this window?"; In Flight answers "what have I started that isn't finished?" — every unmerged non-default branch + open PR across every repo, window-independent. Deterministic classifier (`classify`): READY TO MERGE (open PR; notes if behind base), FINISH IT (draft PR or WIP-looking last commit, reusing `sessions._looks_unfinished`), NEEDS PR, STALE (14+ days, no PR), MERGED (0 ahead → delete). Gather skips repos whose cached scan shows only the default branch (zero calls), caps compares at 40/repo, isolates per-repo failures and surfaces them in a banner. Cached in `data/inflight.json` so the page opens instantly; REFRESH regathers the whole portfolio and the view scopes by group + `?kind=`. COPY FOR CLAUDE / DOWNLOAD .MD. Honest limit stated on the page: a session that hasn't pushed can't appear.

**2. Resume (`resume.py`, `/resume`, `/resume/<owner>/<name>`).** Goal 3. A deterministic, zero-AI context-switch packet per project: what it is (brief → summary → blurb fallback), stage, last push, groups, languages, docs present/missing; this repo's in-flight branches (live); last 14 days of sessions (live via `sessions.gather_sessions`); top of PROJECT_STATUS.md cut at a section boundary; latest SESSION_NOTES.md entry (first `## `); open tracker actions P0-first; planned next steps; and a **suggested first prompt** chosen from the most pressing fact. Picker: group-scoped, searchable, newest-push-first, open-branch counts from the In Flight cache, "recently resumed" chips from `data/resume_history.json`. GitHub failures in any section leave it empty and listed under "Gaps in this packet" rather than failing the page.

**3. Components (`components.py`, `/components`) + `COMPONENTIZATION_PLAN.md`.** Goal 1. Built by a parallel agent against a precise brief, then integrated. Path-based detection (one tree call per repo, vendor dirs skipped, no contents read — the page says so) of 20 capabilities in 9 buckets matching Chris's list. Per capability: best source (hits, then most recent push), evidence paths, other repos, GAP marker; "Suggested extraction order" = repo count × spread. Cached in `data/components.json`. The plan doc compares submodules/packages vs. Claude Code plugins vs. a template repo and recommends plugins for knowledge/process components, packages for runnable code, a thin template for boilerplate; first three extractions: Claude docs management, logging, testing.

**4. Nav.** The three pick-back-up screens share the **Next Up** tab via a `next_up_subnav` macro (Recent sessions · In flight · Resume a project). Components is a tenth top-level tab (Chris can fold it later; it will be a weeks-long working surface).

**5. App-wide log.** `_configure_file_logging()` attaches a rotating file handler (`data/logs/app.log`, 2 MB × 3) to the root logger at import — every module's logger, Werkzeug request lines, and Flask's unhandled-exception reports land there. Settings gained a **Debug log** panel (tail 150 lines, COPY FOR CLAUDE CODE wraps it in a fenced block). Per CLAUDE.md's logging mandate; previously only per-feature JSON event logs existed.

**6. Usability fixes found by rendering every page in Chromium (desktop + 390px) with fixture data.**
- Reconnect banner said "log out and back in". Now links to `/login?next=<this page>` — password only, no logout, scan kept, lands you back where you were. `_safe_next()` accepts same-site relative paths only. Next Up and Docs not-connected states use the same link.
- Stale-scan banner (quiet slate style) once the scan is 2+ days old, with RE-SCAN NOW, on every page except the dashboard (which already shows the scan time + button).
- Mobile nav stacked the tabs in a vertical column beside the logo (the ≤900px rule kept `flex-wrap: wrap` on `.nav-links`). Now one horizontally scrollable row.
- `btn-outline` had no CSS rule although app.js emitted it on every inline COPY button. Added.
- Caught in the first render: the In Flight stat row printed `<built-in method items of dict…>` because Jinja resolves `counts.items` to `dict.items`. Renamed the key to `total`.

### Tests
**395 passing** (was 327). New `tests/test_inflight.py` (40: classifier, gather incl. tidy-repo skip + failure isolation + sort, counts/filter/markdown, resume excerpt helpers, first-prompt priority, packet composition + failure isolation + README fallback, storage round-trips, all new routes, stale banner, reconnect link, `_safe_next`, log handler idempotence) and `tests/test_components.py` (28). Every screen screenshot-verified; no console errors, no horizontal scroll at 390px.

### Decisions Made
- In Flight is **cached** (REFRESH) rather than live like Next Up: it spans every branch in every repo, and it's a glance-often page.
- Resume is **deterministic** (no AI) so it's free and instant; the AI brief is used when one is already cached.
- Components detection is path-based by design; a content scan is a later feature (see plan's out-of-scope).
- Did not land on `main` directly: Chris merges online himself (his standing preference), so this branch needs a PR.

### Current Status
- ✅ In Flight, Resume, Components built, tested, screenshot-verified
- ✅ App-wide log + Debug log panel
- ✅ Usability fixes (reconnect, stale scan, mobile nav)
- 🚧 Branch `claude/confident-wright-gfnscy` not yet merged — open the PR on GitHub and merge
- 🚧 First real run: RE-SCAN (two months of new repos/branches), then In Flight → READ FROM GITHUB, then Components → SCAN COMPONENTS

### Next Steps
1. Merge, pull on the Mac (`./start.command` pulls main automatically), re-scan, read In Flight and Components with real data, and sanity-check the classifications against what you know.
2. Start the first extraction from `COMPONENTIZATION_PLAN.md` (Claude docs management as a Claude Code plugin) using the inventory's best-source repo.
3. Decide whether Components stays a top-level tab or folds under Projects once the inventory is familiar.
4. Optional: a "Mark as done / delete branch" action on MERGED items in In Flight (needs a delete-branch GitHub call — a write, so deliberately not added without asking).

### Questions/Blockers
- None blocking. Branch delete from In Flight is the one write action deferred for an explicit yes.

---

## Session 19 — 2026-08-21 (Repo Selector: pick repos, 3-sentence blurbs, copy/paste; org repos now scanned)

Branch: `claude/repo-selector-summaries-gck5md`. One request: "a place in the interface that lets me choose from all my repos (personal, private, public, in my organizations), tags each private or public, summarizes the project in three sentences, and lets me select projects easily then generate output I can copy/paste into other documents." Building it surfaced a real gap in the scan, which was the other half of the work.

### What We Did

**1. Repo Selector (`/selector`, nav: Selector).**
A new screen to pick from every reachable repo and copy a clean summary sheet elsewhere.
- Lists all scanned repos, each with a `PUBLIC`/`PRIVATE` badge and its owner, newest-push-first. Visibility filter (All / Public / Private) + a name/owner search; SELECT ALL / CLEAR act on the visible rows.
- **Three-sentence blurbs.** Tick repos, click GENERATE SUMMARIES, and the configured AI model writes a three-sentence plain-English blurb (what it is / who it's for / how finished) for each selected repo that lacks one. `_generate_blurb_for_repo` reads spec docs and **falls back to the README** (`include_readme="if_no_docs"`), so org/public repos without RepoDoctor's spec files still summarize. One repo per request via `POST /api/selector/blurb/<owner>/<name>`, on the shared client-side queue (live progress, CANCEL, per-repo errors that never overwrite a good blurb). Existing blurbs skip unless `{force:true}` — no double-billing.
- **Copy/paste out.** Output preview rebuilds live from the selection with a Markdown / Plain text toggle; COPY to clipboard, DOWNLOAD .MD via a client-side Blob (newlines preserved). Selection persists per-device in `localStorage`, so it survives the reload after generation.
- **Storage:** `data/selector_blurbs.json`, keyed by `owner/name` (NOT bare name) so an org repo can't collide with a personal one — the documented name-collision limitation that org repos make real. Every generation logs to `data/logs/selector.log`.

**2. Org repos now included in the scan.** Root cause of "my org repos aren't here": `github_client.get_repos()` requested `affiliation=owner,collaborator`, which silently drops every repo living under an organization. Changed to `owner,collaborator,organization_member`, so org repos now appear everywhere — dashboard, Projects, Stats, Briefing, and the Selector. (Requires a fresh scan to populate.)

**3. Henry tab — confirmed already gone.** Chris asked to remove the Henry tab "if you haven't already." It was fully removed in Session 18b (commit `53ddc36`): no route, no nav link, no template, and its AI engine deleted from `ai_analyzer.py`. Left in place (not a tab): the dashboard branch-count logic that hides branches named `henry` from the count — that's working functionality, and removing it would change the displayed branch numbers, so it's flagged for Chris rather than changed unasked.

### Tests
**320 passing** (was 313). Added 7 in `tests/test_app.py`: Selector route (unauth redirect, no-scan onboarding, org-repos-with-badges render + JSON blob), the full-name-keyed blurb model, the API skip-existing and generate paths, and coverage that `get_repos()` requests `organization_member`. Verified the page in a real browser (Playwright + the pre-installed Chromium), including the Markdown/Plain toggle output.

### Docs
Updated README.md (description + Selector paragraph), PROJECT_STATUS.md (snapshot + Session 19 block), and PRODUCT_SPEC.md (new §4.7f Repo Selector, scanner affiliation note, nav list, API endpoints).

### Nav consolidation (19b)
Chris asked to consolidate the top nav (it had grown to 12 tabs, wrapping to two rows). Walked him through what each tab does, then trimmed to **9** by folding three into logical parents — each still reachable, all old URLs preserved:
- **What's Next → Next Up.** His insight: What's Next (planned next-steps from Projects summaries) and Yesterday (live session reconstruction from git) answer the same question — "where do I pick back up?" Merged them. Yesterday renamed **Next Up**; its `_next_up_items()` now renders a **Planned next steps** section below the session cards. `/whats-next` → 302 to `/yesterday`; `whats_next.html` deleted; the 6 group-filter tests replaced with 4 merge tests.
- **Program → Briefing.** Program is Briefing scoped to a group; reached via a "Program rollup →" link in Briefing's group bar (shows when groups exist). `/program` still serves the page (back-to-Briefing breadcrumb); program.py + data untouched, so its tests stay green.
- **Mac Setup → Settings.** A "Setup & Running" card in Settings links to the guide (same pattern as the Firestore fleet view already in Settings → Tools). `/mac-setup` still serves it (back-to-Settings breadcrumb).
- Final nav: My Repos · Projects · Selector · Stats · Next Up · Briefing · Docs · Tracker · Settings. Verified the rendered pages in a real browser (Playwright + Chromium). **318 tests passing.**

### Categories + flow-through (19c)
- **Reconnect fix.** Chris hit "Not connected to GitHub" generating a Selector blurb after pulling. Root cause: on restart the signed session cookie + the disk-restored scan survive, but the in-memory GitHub client (keys decrypted with his password, never stored) doesn't — so pages render while actions 401. Fixed app-wide: a `github_connected` context flag drives an amber reconnect banner on every page (consistent with the existing not_connected onboarding on Next Up/Docs). Kept the soft-state design rather than force-redirect (which would have fought that design and broken ~26 legit onboarding tests).
- **Project categories.** Church/School/Combined/Personal as a single-select tag per project. Built ON the groups system (the 4 are seeded groups) so they flow through every group filter, but assigned one-per-repo via a Projects "Categorize" panel (one dropdown each, `POST /api/categorize`, instant save, single-select enforced — picking one drops the repo from the other three). A `category_badge` macro + context-injected `repo_categories` map put a colored badge on My Repos, Projects, Selector, and Next Up, and the category rides into the Selector's copy/paste output.
- **Groups flow through.** Added the group filter tab bar to My Repos, Selector, Next Up, and Docs (Docs needed care — its template already uses `groups` for file directories, so repo-groups pass as `repo_groups`). All share `active_group` via the existing `_resolve_active_group` + a new `_filter_by_group`, so one selection scopes the whole app. **327 tests.**

### Where it left off
Built, tested, documented. Landed on `main` this session at Chris's request (docs + feature together). Run a fresh scan to pull in the org repos.

---

## Session 18 — 2026-07-29 (Yesterday session-recap screen + Markdown Docs Explorer)

Branch: `claude/yesterday-work-summary-zqlr51`. Two new screens from one request each. The unifying insight: Chris runs every project through Claude Code on the web, and each web session becomes a `claude/<slug>-<id>` branch (usually with a PR). So GitHub already holds a faithful record of "what I was doing" — no transcript access needed.

### What We Did

**1. Yesterday — "what was I doing, and where did I leave off?" (`/yesterday`).**
A cross-repo, per-session recap. A session = one branch's activity inside a time window. New module `sessions.py` gathers them:
- Prunes repos cheaply by the cached scan's `pushed_at` (a repo not pushed since the window opened can't have commits in it).
- Per candidate repo, lists branches + PRs (sorted newest-updated, stops paging once older than the window) and builds sessions three ways: **PRs** (merged/open/closed — commits pulled from the PR-commits endpoint so a branch that merged yesterday still shows its work), **bare branches** with in-window commits (via compare, capped at 40/repo with a logged warning so a repo full of stale branches can't run away), and **direct-to-default** commits (merge commits dropped, PR-covered shas deduped).
- Deterministic **what's-next** classifier — a pure function of the git facts, so the page works with zero AI: MERGE TO MAIN (open PR, with a rebase note if behind), CONTINUE, FINISH IT (WIP heuristic on the last commit message), DONE (merged or already in main), DECIDE (closed-unmerged PR), CONFIRM LIVE (direct-to-main).
- Optional per-session AI recap (what you did / how you directed Claude — inferred from the commit arc + PR title and honestly hedged, since no transcript is read / what's next). Driven by the shared client-side generation queue, one POST per session (`/api/yesterday/summarize/<token>`, token = base64url of `repo\x1fbranch` so branch slashes don't break the URL). Cached in `data/session_recaps.json` keyed `repo::branch::window`, stale when the branch tip sha moves.
- Range presets (Yesterday / Today / Last 3 / Last 7) + a date picker; days are computed in America/Chicago so "yesterday" is Chris's yesterday. **COPY FOR CLAUDE** / **DOWNLOAD .MD** (`/yesterday/export.md`) produce a paste-ready "where I left off" doc. Every gather + generation logs to `data/logs/sessions.log`.

**2. Docs Explorer — read each repo's Markdown in the browser (`/docs`).**
Repo picker + folder-grouped sidebar (root docs first, README/PRODUCT_SPEC/PROJECT_STATUS/SESSION_NOTES/CLAUDE ahead of the rest), RAW/RENDERED toggle, ON GITHUB link. One tree call lists the `.md` files (vendor dirs excluded, `docs_explorer.py`); one content call fetches the selected file. A crafted `?path=` only renders if it's in the repo's own md listing — verified in a test that the crafted path is never fetched.

**3. Dependency-free, XSS-safe Markdown renderer (`md_render.py`).**
Deliberately NOT the `markdown` package: the Mac launcher installs requirements exactly once (a `venv/.deps-installed` stamp), so a new import would throw `ModuleNotFoundError` on every existing install's next launch — breaking the "one command that always works" promise. So it's stdlib-only. Safety is by construction: every line is HTML-escaped BEFORE any Markdown token is applied (no raw HTML/`<script>` survives), and link targets are scheme-checked (http/https/mailto/relative only, so `[x](javascript:…)` renders as inert text). Handles headings, fenced/inline code, bold/italic, links, nested lists, blockquotes, tables, and rules.

### GitHub client additions
`get_pull_commits()` (commits of a PR regardless of merge state); `get_pulls()` gained `sort`/`direction`/`max_pages`; `get_commits_since()` gained `until_iso` to bound a single-day window on the recent side.

### Tests
**308 passing** (was 223). New: `tests/test_sessions.py` (48), `tests/test_md_render.py` (21), `tests/test_docs.py` (16). Ran the full suite in a venv (system had a `blinker` conflict; `python3 -m venv .venv` sidesteps it).

### Where it left off
Both screens built, tested, and wired into the nav (Yesterday next to What's Next; Docs after Briefing). Not yet merged to `main` — open a PR from `claude/yesterday-work-summary-zqlr51`.

---

## Session 17 — 2026-07-23 (Local-setup fix, security hardening, full bug audit, Netlify decommission)

Branch: `claude/local-setup-instructions-vgxwrp`. Started from a real failure — the run-local directions broke on a brand-new Windows PC — then expanded into a security review, a comprehensive bug audit, and bringing the docs current.

### What We Did

**1. Fixed local setup so one command works everywhere.**
The failure: on a new PC, `cd ~\repodoctor2; .\start.ps1` errored with "Cannot find path" because the repo wasn't cloned yet. Root cause: every setup doc split "first time on a new computer" from "every session," and it was easy to grab the wrong one. Fix: a single self-healing command per OS (clones if the folder is missing, otherwise pulls `main` and launches) across `README.md` (new — the front door), `RUN_LOCAL.md`, `SETUP_PC.md`, `SETUP_MAC.md`, `GET_LATEST_PC.md`. `start.ps1` now checks for Git up front and stops with a clear message if `git pull` fails instead of silently continuing.

**2. Security hardening (from a security review).**
- Netlify port: per-IP login brute-force throttle (5 tries, 15-min lockout) + constant-time password compare; throttle keyed on the trusted `x-nf-client-connection-ip` (not the spoofable `X-Forwarded-For`) with map pruning; Secure + HttpOnly session cookie (relaxed only under `netlify dev`).
- Local Flask: Werkzeug debug mode **OFF by default** (was on — it exposes an interactive code console on error pages); opt in with `REPODOCTOR_DEBUG=1`. `SESSION_COOKIE_SAMESITE=Lax` + `HttpOnly` set explicitly (Safari doesn't default to Lax). `/logout`'s global client wipe gated behind an authenticated session (a cross-origin GET could otherwise knock the user offline). Escaped remaining unescaped data in the tracker overlay.
- Patched 4 Netlify dependency CVEs (1 high: `path-to-regexp` ReDoS) — Express 4.21.0 → 4.22.2, lockfile only. Python app deps (Flask, requests, anthropic, cryptography) audited clean.

**3. Comprehensive bug audit — 5 parallel review agents, every finding verified with a runtime repro before fixing.**
- **HIGH:** `tracker_data.validate_tracker` / `sort_recent_changes` crashed (Attribute/TypeError) on a non-string prompt, id, or date from the LLM — bypassing the generator's retry loop and 500ing the tracker page. `project_mapper` persisted a null conversation `project` and crashed `.lower()`, 500ing every repo-detail page. Both fixed (coerce/report at source + consumers).
- **MEDIUM/LOW:** global `requests.RequestException` handler (transient GitHub errors no longer 500 the scan); `update_preferences`/`update_tracker` locked get-modify-save (lost-update races); corrupt-file tolerance for scan/action-log JSON; firestore per-file fetch isolation; null-committer + directory-shape guards in `github_client`; null-safe status sort + empty-brief fallback in briefing/program; exact per-model pricing table (Fable 5 was mispriced as Haiku); event-log rotation + O(n) tail; broadened atomic-write cleanup in `security.py`.
- Added `tests/test_bug_fixes.py` (14 regression tests). Full suite **223 passing** (was 209).

**4. Decommissioned the hosted Netlify deployment** (user runs local primarily; a live deployment kept the GitHub PAT reachable 24/7). The site takedown is a Netlify-dashboard action the user performs; the serverless **code stays in the repo** (user's call) but no longer auto-deploys once the site is deleted. Recommended rotating the GitHub PAT.

**5. Brought docs current** — this entry, `PROJECT_STATUS.md` (header, Netlify-decommissioned notes, fixed stale CSRF item, test count, one-command run flow), and the setup docs above.

### Technical Details

**Files changed (code):** `app.py`, `models.py`, `security.py`, `tracker_data.py`, `project_mapper.py`, `briefing.py`, `tracker_generator.py`, `program.py`, `github_client.py`, `ai_analyzer.py`, `firestore_detector.py`, `start.ps1`, `netlify/functions/api/api.js`, `static/js/app.js`, `netlify/functions/api/views/dashboard.html`, `package-lock.json`, `tests/test_bug_fixes.py`.
**Files changed (docs):** `README.md` (new), `RUN_LOCAL.md`, `SETUP_PC.md`, `SETUP_MAC.md`, `GET_LATEST_PC.md`, `PROJECT_STATUS.md`, `SESSION_NOTES.md`.

Commits (this branch): local-setup fix; security hardening; dependency patch; Python audit fixes + tests; JS audit fixes; docs.

### Current Status
- ✅ One-command local run works on a fresh computer and an existing one
- ✅ Security hardening complete; 223 tests green; 0 dependency vulnerabilities
- ✅ Two HIGH crash bugs fixed + verified; medium/low batch fixed
- ✅ Docs current
- 🚧 Branch not yet merged to `main` — the local-setup fix only helps future new-computer setups once merged (fresh clones pull from `main`)
- 🚧 Netlify site takedown + PAT rotation are user-side dashboard actions

### Decisions Made
- **One self-healing command over separate "first-time" instructions** — the split was the actual failure mode.
- **Keep the Netlify code, decommission only the live site** — user runs local; preserves the redeploy option without the always-on attack surface.
- **Deferred (documented) low-severity items, to avoid regressions from invasive changes:** repo lookups keyed by name alone can collide on same-named collaborator repos; the Netlify port's in-memory scan state isn't shared across serverless instances (moot while decommissioned); GitHub pagination can silently truncate on a mid-list rate-limit (rare for a personal account); `_no_cycles` is recursive (only a ~1000-deep dependency chain would hit the limit).

### Next Steps
1. Merge this branch to `main` so the local-setup fix reaches new-computer clones.
2. On Netlify: delete the site (removes the URL, functions, and stored env vars) and rotate the GitHub PAT.
3. Everything under PROJECT_STATUS "Next Steps" still applies (generate briefs/trackers across the portfolio, wire tracker actions into What's Next).

### Questions / Blockers
- None blocking. Open user decisions: whether to open a PR for this branch, and confirming the Netlify site takedown is done on their end.

---

## Session 16 — 2026-07-11 (Comprehensive review + fixes; new Program tab)

Branch: `claude/codebase-review-fixes-ptbchh`. Two phases: a full-codebase bug hunt (5 parallel review agents, every finding verified before fixing) followed by an 8-angle adversarial self-review of the fix branch itself, then a new feature.

### Review fixes (highlights — see commit messages for the full list)

- **Security:** anti-CSRF token on both credential-reset endpoints (any web page could previously wipe stored credentials cross-origin); spec-name path traversal closed; 8-char password minimum; Netlify port — removed hardcoded fallback cookie-signing key (forgeable session), refuse login when `SITE_PASSWORD` unset, 401s now surface PAT remediation instead of a silent 0-repo scan
- **Correctness:** brief staleness + "last push" now use `pushed_at` (GitHub doesn't bump `updated_at` on push — stale briefs never regenerated); required-file detection respects extensions (`claude.yml` no longer counts as CLAUDE.md and feeds YAML into prompts); compare-API 250-commit cap no longer misclassifies big active branches as STALE; session-cost pricing corrected (Haiku $1/$5, Opus 4.6 $5/$25 per MTok); Claude-export date parsing fixed (everything was stamped "today")
- **Robustness:** timeouts + 429 retry + pagination logging on every GitHub call (one `_get_paginated` helper replaces five copies, `_post` wrapper for writes); auth errors re-raised from Stats/Firestore thread pools instead of caching garbage over good data; thread locks on all JSON stores; `extract_response_text()` guards refusal-shaped AI responses everywhere; Flask secret key persisted (restarts no longer log you out); Express async routes wrapped (no more hung-until-timeout requests) with full error logging
- **UI:** tracker priority chips render (`chip-pp0` never matched CSS); dismissed-status styling + consistent open counts; group-delete confirm no longer bypassed by apostrophes; saved trackers reachable and regenerable after a restart with no scan
- **Tests:** 2 tests no longer pollute real `data/` files; assertions strengthened; suite grew 190 → 207, all green

### New: Program tab

One screen that rolls a group of repos up as a single initiative — built for the Education suite (parentpoint + teacherAIde + beacon, plus the local LLM running familygraph and beacon's own local LLM) and works for any group (Subject Apps seeded empty for the subject-specific apps):

- `program.py` + `templates/program.html` + `/program` routes; nav tab between Briefing and Tracker
- Membership = existing Groups (managed on Projects); "Education" auto-seeded once from scan matches (case-insensitive: parentpoint, parentpointedu, teacheraide, beacon, familygraph); deliberately deleted groups stay deleted
- Free-text **infrastructure notes** per program capture the non-repo pieces (local LLMs, shared services) — pre-seeded with the familygraph/beacon LLM notes; the AI reads them when writing the brief
- **Program brief**: one API call composed entirely from cached data (per-repo chat briefs, summaries, tracker facts) — what the program is, how the pieces fit, program-wide what's-left, owner decisions, cross-project risks; cached in `data/program_briefs.json`, stale when membership changes or any member is pushed; COPY FOR CLAUDE CHAT exports markdown
- Logging per project rules: every seed/notes-save/generation (start, done, error) appends to `data/logs/program.log`
- 15 new tests (normalization, staleness, context/markdown composition, routes, seeding)

---

## Session 15b — 2026-06-12 (Refactor pass: atomic writes, incremental generation, shared doc-fetch, model constants)

Five behavior-preserving (or strictly-improving) refactors, each its own commit with the full suite green between commits. No architecture change — still Flask + local JSON + vanilla JS.

### 1. Atomic file writes (data-safety)

`models._save_json`, `models.save_spec`, and `security.encrypt_credentials` now write to a temp file, fsync, then rename over the target. A crash or full disk mid-write can no longer leave a truncated JSON/credentials file — the exact corruption `_load_json`'s `.corrupt` rename existed to clean up. Failures are logged and re-raised instead of silent. Closes the `_save_json` Known Issue.

### 2. Incremental per-repo AI generation with live progress

Chat briefs and project summaries no longer run the whole portfolio inside ONE multi-minute POST (browser-timeout risk, zero progress visibility, one failure could kill the batch):

- New per-repo endpoints: `POST /api/briefing/generate/<name>` (server re-checks staleness; `force` overrides) and `POST /api/projects/summary/<name>`
- Shared client-side queue (`runGenerationQueue` in `app.js`): sequential requests, full-screen overlay with "3 of 12 — repo" progress, elapsed timer, CANCEL (stops after the in-flight repo), and per-repo error reporting with a RELOAD button — errors stay readable
- A failed generation now returns 502 and **keeps the existing good summary/brief** (the old bulk loop overwrote summaries with error text)
- Summary generation is now scoped to the group in view and feeds the session cost footer (it previously did the whole account regardless of group, untracked)
- API endpoints use `_require_auth_api` → 401 JSON instead of a login redirect, so the queue can abort with a clear "session expired" message

### 3. Shared doc-fetch path

`github_client.fetch_repo_docs()` replaces three near-identical implementations (project summaries, tracker generator, chat briefs) of "fetch PRODUCT_SPEC / PROJECT_STATUS / SESSION_NOTES / CLAUDE.md (+ README) for a repo." Truncation, recursive path lookup, README variants, and failure handling now behave identically everywhere; callers pass `actual_paths` to skip a second tree walk.

### 4. Model constants in one place

`ai_analyzer` now owns `DEFAULT_MODEL` / `MODEL_CHOICES` / `VALID_MODELS`. The Settings dropdown, the tracker's per-generation override dropdown, preference validation (unknown ids are rejected on save now), `models.DEFAULT_PREFS`, and every generation default read from it — a new Claude model is a one-line change instead of a six-file hunt.

### 5. Temporary group seeding removed

`DEFAULT_USER_GROUPS`, `seed_default_groups_if_missing`, the `_init_session` call, and their tests are gone, per the removal note the code carried since April 2026. Groups persist at `~/.repodoctor/groups.json`.

### Deliberately NOT done (bigger moves, better as their own session)

- **Blueprint split of app.py + deleting the commented-out legacy routes** — pure reorganization but touches every route; doing it bundled with feature work would muddy review and bisects.
- **Scan-history slimming** (50 full scans → latest + slim history) — changes stored data shape and touches Stats; needs its own focused pass.

**Tests: 190 pass** (4 seed-group tests removed with their feature; 9 added across atomic writes + per-repo endpoints + doc fetcher).

---

## Session 15 — 2026-06-12 (Chat Briefing — portfolio snapshot for Claude Chat)

### What We Built

A new **Briefing** screen at `/briefing` (top-nav link between What's Next and Tracker) that summarizes every project comprehensively and composes ONE Markdown document to paste into a Claude chat session — answering "where am I across all my projects?" in a single read. Modeled on parentpoint's CHAT_BRIEFING.md format.

Each project gets an AI-generated **chat brief** with: what it is (the business problem, not the tech), stack, stage (Idea / Requirements / Building / Testing / Live / Paused, with one sentence of evidence), where we are (current-state narrative), what's built (grouped by audience when docs allow), what's left (sequenced), open decisions (owner calls), and constraints a chat session must respect (privacy/security/operational rules). The screen merges each brief with hard facts the app already has: last push, branch count, docs X/5 (+ which are missing), code size, languages, groups, and the repo's tracker (open next actions P0-first with status notes, open questions).

- **COPY FOR CLAUDE CHAT** — one button copies the whole portfolio document (purpose preamble + At-a-Glance table + one section per project, newest-push-first)
- **DOWNLOAD .MD** — same document as a file at `/briefing/export.md`, for attaching instead of pasting
- **Per-card COPY SECTION** — just that project's section
- **Smart generation** — UPDATE STALE + MISSING only generates briefs for repos with no brief or pushed-to since their brief was generated; REGENERATE ALL (with confirm) forces everything in view. Group tabs filter both the screen and what gets generated/exported.
- Repos without a brief still render and export using the Projects-page summary or GitHub description as fallback, marked "No AI brief yet"
- STALE badge on cards when the repo was pushed after its brief was generated; same note in the export footer
- Full-screen generation overlay (reuses the Tracker overlay pattern) with elapsed timer

### Technical Details

- **New module `briefing.py`:** input gathering (docs fetched recursively via the GitHub API + README fallback + compact tracker facts), Haiku generation with strict-JSON system prompt, `normalize_brief()` (stage enum enforcement, bullet caps: 10 built / 10 left / 5 decisions / 4 constraints), staleness check, project assembly, and Markdown composition
- **Briefs cached** in `data/briefs.json` keyed by repo name with `_generated_at` (mirrors `project_summaries.json`)
- **Event log** at `data/logs/briefing.log` — one JSON object per line (`generate_start` / `generate_done` / `generate_error` with token counts), same grep-able format as `tracker.log`; the log writer in `models.py` was generalized to `_append_log_event()` / `_tail_log()` serving both logs
- **Routes:** `GET /briefing`, `POST /briefing/generate` (`force=1` to regenerate all), `GET /briefing/export.md` (download with date- and group-stamped filename)
- **Refactor:** the group-filter resolution duplicated across Projects and What's Next was extracted into `_resolve_active_group()` and reused by Briefing (generation/export read the group without persisting it)
- **Costs:** ~$0.005–$0.01 per project on Haiku (2,500-token output budget); token usage feeds the session cost footer
- **Tests:** 32 new in `tests/test_briefing.py` (normalization, staleness, tracker-action extraction, assembly, Markdown content, mocked input gathering, storage round-trip, route auth) — 176 total pass
- `.gitignore` now covers `data/briefs.json`, `data/trackers/`, `data/logs/`

---

## Session 14 — 2026-05-19 (Codebase Tracker + Firestore relocated to Settings)

### What We Built

A per-repo Codebase Tracker page at `/tracker`, accessible from a new top-nav link. Pick any of your scanned repos from a dropdown, click Generate, and Claude reads the repo's docs + file tree + last 30 days of commits and produces a structured tracker with eight tabs:

- **Overview** — what's open right now (P0 next actions) + what changed recently + recommended build & rollout sequences
- **Recent** — newest-first changelog with kind chips (shipped / unblocked / doc / fix / blocked)
- **Next Actions** — copy-paste-ready Claude Code prompts, filterable by priority + status (hides shipped by default)
- **Modules** — grouped by category, status chip (functional / prototype / visual / missing), with route paths
- **Infra Gaps** — pieces of infrastructure that block ≥2 modules
- **Features** — proposed/shipped feature specs with separate build vs. rollout priorities
- **External Systems** — third-party deps with mode (Core / Integrate / Replace / Optional)
- **Questions** — open questions the code can't answer

Every row carries a stable monotonic ID (`M*`, `I*`, `F*`, `E*`, `Q*`, `N*`) preserved across regenerations. The generator passes the prior tracker into the model with explicit "LOAD-BEARING IDS" instructions; new rows get max+1 per prefix.

### Codes — what each prefix means

- **M\*** — Module. A real surface in the app (a route, a domain, a page).
- **I\*** — Infra gap. Missing infrastructure that blocks two or more modules.
- **F\*** — Feature spec. Something proposed or recently shipped, with a doc.
- **E\*** — External system. Third-party services (Anthropic, Firebase, Stripe).
- **Q\*** — Open question. A decision the code can't make on its own.
- **N\*** — Next action. One Claude Code session's worth of work, with copy-paste prompt.

### Technical Details

- **8 files added / changed:**
  - New: `tracker_data.py` (schema constants + §5.5 integrity validation + monotonic ID minting)
  - New: `tracker_generator.py` (Anthropic prompt construction, retry loop, prior-tracker context for ID preservation)
  - New: `templates/tracker.html` (single 8-tab template handling index / view / debug modes)
  - New: `static/js/tracker.js` (tab switching, filters, copy-prompt with server-side event logging)
  - New: `tests/test_tracker.py` (39 tests covering every PRD §5.5 invariant + storage round-trip + path safety + template render edge cases)
  - Modified: `models.py` (per-repo tracker storage at `data/trackers/<owner>__<repo>.json` + structured event log at `data/logs/tracker.log`)
  - Modified: `app.py` (5 new routes: `/tracker`, `/tracker/<owner>/<name>`, `/tracker/<owner>/<name>/generate`, `/tracker/<owner>/<name>/debug`, `/api/tracker/<owner>/<name>/copy-event`)
  - Modified: `templates/base.html` (nav link), `templates/settings.html` (Tools card), `static/css/style.css` (~500 lines of tracker styles)

- **AI model:** uses configured `ai_model` preference (Haiku 4.5 default, $0.02-$0.05 per generation depending on repo size). Surfaced in the tracker toolbar before clicking Generate.

- **Validation runs at save time AND in unit tests.** Invalid AI output triggers one retry with the validation errors fed back to the model; if it still fails, generation fails cleanly with a flash message instead of saving a corrupt tracker.

- **Firestore detection auto-runs during generation.** When `firestore_detector` finds Firebase signals in a repo, the detection (status, project ID, indicators, missing config) gets fed to the prompt with explicit instructions to emit an E-row for Firestore + I-rows for any missing config + N-rows with copy-paste fix prompts. No more manual Firestore page needed for per-project setup — it's surfaced automatically in each project's tracker.

- **Firestore page moved from main nav to Settings → Tools.** The page still works at `/firestore` for the fleet view, just no longer crowding the nav.

- **Logging infrastructure** per CLAUDE.md mandate: `data/logs/tracker.log` captures generation start/done/error, validation pass/fail, copy-prompt events. The debug surface at `/tracker/<owner>/<name>/debug` shows a live integrity check + tail-100 of the log + a "Copy for Claude Code" button that formats the buffer as a markdown block for paste-back debugging.

### Bugs Found and Fixed (Mid-Session Audit)

After initial implementation, a comprehensive test pass surfaced three bugs:

1. **(Critical)** Template rendered status counts with a direct dict subscript — any module status outside the four known values (e.g. typoed AI response) crashed the page with UndefinedError → 500. Fixed by guarded `.get()` lookup; unknown statuses simply don't contribute to the headline counts and the validation banner still flags them.
2. **(UX)** `/tracker` landing page didn't auto-route to the most recently generated tracker. Now redirects when at least one tracker is saved.
3. **(UX)** Repo dropdown only listed scanned repos. After a fresh Flask restart with no in-memory scan, you couldn't reach a saved tracker via the dropdown. Now merges saved trackers in.

Test count grew from 28 to 39 covering the fixes + storage round-trip + path-traversal safety + Firestore prompt inclusion / omission.

### Dashboard Cellpadding Fix (Pre-Tracker)

Also fixed a long-standing dashboard spacing bug surfaced this session: the summary-stats div (`40 Repositories / 48 Total Branches / 29 Missing Required Files`) and the file-legend chip row beneath it had no CSS — they rendered as raw blocks with no gap, colliding visually. Added a proper flex card with explicit margins.

### Current Status

- ✅ Tracker generates from docs + code + commits + (optional) prior tracker
- ✅ 8 tabs render with color-coded chips (red/orange/amber/sky/slate departing from all-green palette per user feedback)
- ✅ ID stability across regenerations
- ✅ Firestore auto-detection plumbed into tracker generation
- ✅ Debug surface with copy-for-Claude-Code formatter
- ✅ 39/39 tracker tests passing (5 skipped — anthropic SDK not in remote env, runs locally)
- ✅ Dashboard cellpadding bug fixed
- ⚠️ Netlify version still behind Flask (per Session 13 backlog)

### Branch Info

- Branch: `claude/add-project-tracker-L4awW`
- Status: pushed, second merge to `main` needed after Session 14b production hardening

---

## Session 14d — 2026-05-19 (Tracker UX: clickable stats, block/dismiss, Shipped tab, row prompts)

First real-use feedback after the tracker rendered cleanly for parentpoint. Chris flagged four enhancements that turned the tracker from a read-only view into something he could actually drive work from.

### 1. Clickable headline stats

Every chip in the page header (Functional / Prototype / Visual / Missing / P0 open / Infra gaps) is now a button. Click it and the tracker jumps to the relevant tab AND pre-applies the matching filter — so "9 P0 open" lands on Next Actions filtered to P0 + Open. No more "I see there are 9 P0s but where are they."

### 2. Block / dismiss next actions

The Next Actions list was including items Chris was actually blocked on (waiting for a decision, or where the AI misinterpreted something). Now each card carries a status form: dropdown (Todo / In progress / Awaiting deploy / Shipped / Blocked / Dismissed) + an optional note input + UPDATE button. The new statuses get distinct card treatments — blocked cards get a red left-rule + tinted background, dismissed cards ghost-fade. New filter chips for "Blocked only" and "Dismissed". The default Open filter now excludes both shipped and dismissed.

The AI is told to preserve user-set statuses (blocked / dismissed / in_progress / awaiting_deploy) AND the existing status_note on regeneration. So when Chris marks N12 as "blocked — waiting on Chris to decide custody model," the next regenerate keeps that exact state. Otherwise the AI is free to flip todo→in_progress→shipped based on session notes evidence.

### 3. Shipped tab

Shipped next-actions move out of the Next Actions panel into a dedicated Shipped tab with its own count badge. The Next Actions count badge reflects open work only, which is what Chris actually cares about at a glance.

### 4. Per-row Claude Code prompts on every actionable tab

Modules / Infra Gaps / Features / External Systems each had no actionable next step. Now every row carries the same COPY PROMPT / SHOW PROMPT button pair Next Actions already had. The prompt is generated server-side by Jinja macros (`module_prompt`, `infra_prompt`, `feature_prompt`, `external_prompt`) — context-aware, references the row's ID + current state + the rows it touches, lists numbered steps, closes with an acceptance criterion. Same clipboard + server-side copy-event logging path Next Actions uses.

### Technical details

- `NEXT_ACTION_STATUSES` extended to 6 values (added `blocked`, `dismissed`).
- New chip classes `chip-tone-blocked` / `chip-tone-dismissed` + per-card body treatments (`.tracker-next-card.status-blocked`, `.status-dismissed`).
- New Flask route `POST /tracker/<owner>/<name>/action/<action_id>/status` updates one action's status + status_note, re-saves the tracker, logs `action_status_update` to the tracker log.
- System prompt extended with rule 2a: "preserve user-set statuses." `_compact_prior` now includes `status_note` in keep_fields so the AI sees the human's reason on the next generation.
- Filter logic scoped per-panel via `chip.closest('.tracker-panel')` so the new BLOCKED / DISMISSED filter chips on Next Actions don't fight the status filters on Modules.
- Next Actions tab uses a Jinja `render_next_card(n)` macro so the same renderer powers both the Next Actions tab and the Shipped tab without duplication.

### Tests

- 47 unit tests pass (up from 43). 6 of those skip in the remote test env because anthropic SDK isn't installed there.
- New tests: `blocked` and `dismissed` accepted by validator, unknown statuses still rejected, both new statuses registered in NEXT_ACTION_STATUS_META with correct labels.
- Render stress test exercised a tracker containing all 6 next-action statuses + verified every new feature renders (clickable stats, shipped tab, status form, blocked note display, all four row-prompt macros).

### Commits

- `cf58ee9` — clickable stats + block/dismiss + Shipped tab + row prompts

### Lessons

- A view-only tracker is half a product. The minute the user can act on rows, "make progress" stops being friction.
- Status enums on user-editable rows are user-facing. Naming them well (Todo / Blocked / Dismissed) > raw enum values (todo / blocked / dismissed) — used both via the META lookup.
- AI regeneration must respect user decisions. Without rule 2a in the system prompt, the next regenerate would clobber every status_note Chris had set.

---

## Session 14c — 2026-05-19 (Validation leniency + type guards)

The Session 14b streaming + 32K bump fixed truncation but exposed a different problem on parentpoint: the validator was too strict for what Claude actually emits. Three categories of failure surfaced, all of them my over-strict reads of the PRD, not real data problems.

### What Was Wrong

1. **`next_action.related_ids` rejected Q-IDs.** Claude was emitting `"related_ids": ["Q1"]` to mean "this action answers question Q1," which is semantically sensible. The PRD §5.5 says M/F/I-only, but in practice the model has a richer mental model. Validation kept failing on perfectly good output.

2. **`next_action.depends_on` rejected anything but N-IDs.** Same story — Claude emits `"depends_on": ["I3"]` to mean "can't ship N5 until I3 is fixed." Architecturally that's true; the validator was just narrow.

3. **`recent_changes` order rejected when the model interleaved dates.** When grouping commits into themes, Claude sometimes emits 2026-05-19, 2026-05-08, 2026-05-12 (i.e., not strictly newest-first). The validator treated this as an error. It's a cosmetic issue — fixable by sorting server-side.

### What We Fixed

1. **`related_ids` and `recent_changes.related_ids`** now accept any in-tracker ID type (M / I / F / E / Q / N). Still rejects IDs that don't exist anywhere in the tracker.
2. **`depends_on`** accepts any row type, not just N. Cycle detection still walks only N→N edges (other row types can't form action cycles).
3. **`recent_changes` order** is no longer a validation failure. New `sort_recent_changes()` helper sorts newest-first in place; the generator calls it after parsing and before validating, so save data is always clean.

### Bonus Robustness (audit-found)

A comprehensive audit pass also caught two robustness gaps unrelated to the validation leniency work:

4. **Type-guard AI output.** If Claude ever returned a non-list for a list-typed section (`modules: 42` or `modules: "string"`), the validator would crash on iteration. Now each section is type-checked; a non-list value falls back to the empty default and is logged at warn level. A non-dict top-level response (rare but possible) fails the attempt cleanly with a clear error.

5. **Type-guard `_compact_prior`.** The prior-tracker compaction (which feeds existing IDs to the next generation so they stay stable) was iterating whatever shape was in the loaded tracker file. A hand-edited tracker file with a malformed section would crash here. Now defensively skips non-list sections and non-dict rows.

### Tests

- 43 unit tests pass (up from 39 in Session 14, +1 from 14b). 6 of those skip in the remote test env because the anthropic SDK isn't installed there.
- New tests cover: Q-IDs in related_ids, mixed-type depends_on, cycle detection across mixed-type graphs, sort idempotency, sort with missing dates, type-guard on malformed sections, _compact_prior on malformed input.
- Comprehensive audit script (29 checks) exercises validator edge cases, lenient cases, cycle detection, sort helper, and a full storage roundtrip — all green.
- Template stress test renders a 20-module / 15-action / 18-change tracker (the prompt caps in 14b) cleanly at 91K chars.

### Commits

- `a43a2a2` — validation leniency (related_ids accepts Q/E, depends_on accepts any type, recent_changes auto-sort)
- `78bf2da` — type guards on AI output and `_compact_prior`

### Lessons

- A strict validator wastes API tokens on retries the model can't satisfy. Lenient where the data is semantically reasonable; strict where it's actually broken.
- "Cosmetic" issues (sort order, formatting) should be auto-fixed server-side, not bounced back at the user.
- AI outputs can be malformed in low-frequency but real ways. Type-guarding the parse step costs nothing and prevents 500s.

---

## Session 14b — 2026-05-19 (Production hardening after first real generation)

After merging Session 14 to main and trying the tracker against parentpoint, three real-world failures surfaced. None of them showed up in unit tests because they were all about the AI's behavior under load.

### What Broke

1. **Output truncation.** First generation against parentpoint came back with "Unbalanced braces in AI response" — the JSON cut off mid-content. Root cause: `max_tokens=8000` was way too tight for a repo with a dense PRODUCT_SPEC and many modules. The model wanted to emit ~12K tokens of output.
2. **Streaming-required error.** Bumping `max_tokens` to 32K triggered "Streaming is required for operations that may take longer than 10 minutes." The Anthropic SDK refuses non-streaming calls at high token counts because the HTTP connection could time out.
3. **Silent loading state.** Clicking GENERATE TRACKER did nothing visible for 20-90 seconds. The button had a `data-loading-text` attribute but no JS to read it. Users wondered if anything was happening.

### What We Fixed

1. **Bumped output budget 8K → 16K → 32K** in two steps (Haiku 4.5 supports up to 64K; 32K is safe headroom).
2. **Added hard scope caps to the system prompt** — max 25 modules, 8 infra_gaps, 12 features, 12 external_systems, 15 questions, 15 next_actions, 20 recent_changes. Plus a priority order for when the model can't fit everything: P0/P1 actions over P2/P3, non-functional modules over functional, infra blocking more modules over fewer. Prose fields capped at 1-3 sentences.
3. **Switched to the streaming API.** `client.messages.stream()` accumulates chunks via `stream.text_stream`, then pulls usage + stop_reason off `stream.get_final_message()`. Same cost as non-streaming — just a transport change.
4. **Per-generation model override dropdown** on the toolbar. Pick Haiku / Sonnet / Opus for one specific generation without touching global Settings. Whitelisted server-side so a bad form submission falls back to the default. Useful when parentpoint specifically needs Sonnet while everything else stays on cheaper Haiku.
5. **Fail-fast on truncation.** Detect `stop_reason == "max_tokens"` after the stream completes; raise immediately instead of retrying (the next call would truncate the same way). Error message includes token counts so the user sees how close they got, and points at the model dropdown.
6. **Loading overlay.** Centered card with an animated cyan spinner, "ANALYZING…" with pulsing dots, repo name, model in use, live elapsed-time counter, and a "Typical: 20-90 seconds. Don't close this tab." footer. Triggers on form submit, stays until the page reloads with the result.

### Commits

- `ea1560a` — truncation detection + slimmer input budgets + 16K cap
- `86ccd83` — hard scope caps in prompt + 32K cap
- `773bb53` — per-generation model override dropdown
- `8939c27` — streaming API
- (pending) — loading overlay + docs update

### Lessons

- AI-driven features need production debugging time, not just unit tests. Real repos surface output sizes that synthetic test data never will.
- A `data-loading-text` attribute without JS to read it is a lie. Either wire it up everywhere or remove it.
- The Anthropic SDK's streaming threshold isn't obvious — bumping max_tokens past ~16K silently changes the required API surface. Worth documenting.

---

## Session 13 — 2026-05-15 (Exclude henry branches from dashboard branch count)

### What We Built
Same-day follow-up to Session 12. Chris asked to stop counting branches whose name contains "henry" toward the dashboard's branch count. Henry branches still need to be discoverable by the Henry page, and still visible in the per-repo expandable branch list — they just shouldn't inflate the headline number.

1. **New `non_henry_branch_count` field on every scanned repo.** `scan_repo_lite` now also computes `henry_branch_count` (case-insensitive substring match, default branch never qualifies as henry even if its name happens to contain "henry") and `non_henry_branch_count = total - henry_count`.
2. **Dashboard switched to the new field.** The per-repo "Branches" column, the cross-repo "Total Branches" summary stat, and the table sort order all read `non_henry_branch_count`. `total_branch_count` and `branch_names` are untouched so the Henry page still finds henry branches by iterating `branch_names`.
3. **Expandable branch list now marks henry branches visibly.** Faded + italic styling (`.branch-henry`), trailing `(henry)` suffix, and a tooltip explaining "Excluded from branch count (henry branch)" so users aren't confused when they expand the row and count more branches than the column shows.

### Technical Details
- **Case-insensitive match** — `"henry" in bname.lower()` matches `Henry-A`, `HENRY-B`, `feat-henry-c`, etc. Tests cover all three casing variants.
- **Default-branch carve-out** — if the default branch is itself named `henry-main`, it stays counted. Same logic as the existing `_find_henry_branches` helper, so the dashboard count and Henry page agree on what "counts as henry" means.
- **Error-fallback symmetry** — the per-repo error dict in `/scan` (rendered when `scan_repo_lite` raises a non-auth exception) gained `henry_branch_count: 0` and `non_henry_branch_count: 0` so the template doesn't see undefined fields on error rows.
- **5 new tests** in `TestHenryBranchExclusion` cover: basic exclusion, case-insensitive match, default-branch-named-henry edge case, zero-henry no-op, and end-to-end `/scan` summary stat.
- **Template defensiveness** — `repo.non_henry_branch_count if repo.non_henry_branch_count is defined else repo.total_branch_count` so the dashboard still renders against pre-this-session cached scan data (Chris's in-memory `_scan_results` from before he restarts the app).

### Current Status
- ✅ Per-repo Branches column excludes henry branches
- ✅ Cross-repo Total Branches summary stat excludes henry branches
- ✅ Henry branches still appear in the expandable list, marked as `(henry)` and faded
- ✅ Henry page still works (uses `branch_names`, which is unchanged)
- ✅ 97/97 tests passing (92 from Session 12 + 5 new for henry exclusion)

### Branch Info
- Working branch: `claude/fix-flask-display-issue-1yxlq` (same branch as Session 12)
- Pushed: yes — single commit on top of Session 12's commits
- Not merged to `main` yet — Chris merges via local clone

### Decisions Made
- **New field rather than mutating `total_branch_count`** — Henry page and the expandable list both depend on the full count being known. Adding a parallel field keeps every caller's intent explicit.
- **Visible-but-faded styling for henry branches in the expanded list** rather than hiding them entirely. The user might still want to see them; hiding would just create a different confusion ("where did my branches go?").
- **Tooltip on the count cell** mentions how many henry branches are hidden. Cheap to add, prevents the "the expand shows more branches than the count" surprise.

### Next Steps
1. **Chris merges `claude/fix-flask-display-issue-1yxlq` into `main`** on his local PC.
2. **Pull main on the PC** and re-scan so the new field gets populated for his real repos.
3. **Confirm the count looks right** for repos that have henry branches. If the henry keyword should be expanded (e.g. to other contributor names), promote `HENRY_KEYWORD` to a preference.

### Questions / Blockers
None. The change is additive and non-breaking.

---

## Session 12 — 2026-05-15 (Surface GitHub 401s with remediation, fix silent-failure crashes)

### What We Built
Chris's dashboard came up blank after launching the app. Werkzeug logs showed `GET /user HTTP/1.1 401` and `GET /user/repos … 401` — GitHub had revoked or expired his saved PAT, but the app silently treated 401 as "no repos" and rendered an empty table with no indication of what went wrong. This session replaced the silent-failure paths with a centralized auth-error pipeline and fixed a handful of related edge-case crashes uncovered by a parallel bug audit.

1. **Auth-error pipeline (the main fix).** `github_client._get` now raises a new `GitHubAuthError` on 401 by default. `verify_token` opts out via `raise_on_auth_error=False` because it's a probe. Every other client method (`get_repos`, `get_branches`, `get_pulls`, `get_file_content`, `get_commits_since`, …) automatically surfaces 401s without per-method changes. A global `@app.errorhandler(gh.GitHubAuthError)` in `app.py` flashes a 4-step remediation message (generate new PAT → logout → reset credentials → re-enter) and redirects to the dashboard.
2. **Login verifies the saved PAT.** When Chris unlocks with an existing password, `/login` now calls `verify_token` BEFORE granting access. A 401 or missing `repo` scope keeps the user on the login page with a specific error instead of letting them through to an empty dashboard.
3. **New `/login/reset` endpoint + RESET CREDENTIALS button.** Accessible without authentication so a user locked out by a revoked PAT can recover from the login screen in one click. Deletes `config/credentials.enc` and falls through to first-time setup.
4. **Inner try/except blocks re-raise `GitHubAuthError`.** `/scan` and `/henry/generate` had `except Exception` blocks that would have converted the auth error into "this repo failed, continuing…" per-repo dummy rows. Now they re-raise, letting the global handler abort the whole operation with the right message.
5. **Henry commit-metadata defensive access.** A parallel Explore agent flagged that `lc["commit"]["committer"]["date"]` and `c["commit"]["message"].split("\n")[0]` access keys without `.get()` checks; rare-but-possible GitHub commits with null author/committer/message would KeyError. Switched to defensive `.get()` chains with sensible fallbacks ("Unknown", "(no message)").
6. **`models._load_json` corruption recovery.** If `preferences.json` / `groups.json` / etc. is corrupted (disk full mid-write, manual edit, etc.), the file is now renamed to `.corrupt` and an empty dict is returned. Previous behavior was to crash every request until the user manually deleted the file.

### Technical Details
- **`_get(raise_on_auth_error=True)`** — flag-based opt-out keeps the API minimal. The check is right after the rate-limit retry so the centralized log message and exception include the URL that failed.
- **Global error handler** — uses `session.get("authenticated")` to decide whether to redirect to `/` or `/login`. Locked-out users land on login with the remedy already flashed.
- **`GITHUB_AUTH_REMEDY` constant** — single source of truth for the remediation message, used by both the global handler and any explicit catches.
- **9 new tests in `TestGitHubAuthErrorHandling`** — exercise `get_repos` raising 401, `verify_token` returning None on 401, login rejecting bad PAT, login rejecting missing `repo` scope, `/login/reset` end-to-end, `/scan` redirecting with remedy, `/repo/<owner>/<name>` redirecting on 401, non-401 errors still returning [] gracefully.
- **Parallel bug audit** — spawned an Explore agent in parallel with test-writing. Returned 15 ranked bugs; we acted on the 3 that were both real and reachable from the main user flow (commit metadata KeyError, JSON corruption crash, plus the auth-error path already in progress). Skipped: CSRF on `/login/reset` (localhost-only app, would need Flask-WTF dependency); auto-escape "XSS" finding (false positive — Jinja2 escapes by default).

### Current Status
- ✅ Login rejects invalid/revoked saved PATs with a clear remediation message
- ✅ All GitHub client methods surface 401s through one centralized error handler
- ✅ RESET CREDENTIALS button on the login page works without authentication
- ✅ Henry generation no longer crashes on commits with null author/committer metadata
- ✅ Corrupted JSON files in `~/.repodoctor/` don't take the app down
- ✅ 92/92 tests passing (83 existing + 9 new for auth-error handling)
- ⚠️ Working branch is `claude/fix-flask-display-issue-1yxlq` (cloud-trigger forced) — Chris needs to merge to `main` on his machine

### Branch Info
- Working branch: `claude/fix-flask-display-issue-1yxlq`
- Pushed: yes (two commits — initial 401 fix + centralization/crash fixes)
- Not merged to `main` yet — Chris merges via his local clone

### Decisions Made
- **Centralized 401 handling in `_get`** rather than per-method 401 checks. Single point of behavior, opt-out only for the probe path.
- **Global Flask error handler** rather than per-route try/except. Routes added later automatically inherit the right behavior; the remediation message is consistent.
- **Reset endpoint accessible without auth** because the user is by definition locked out when they need it. Localhost-only deployment makes CSRF risk minimal; documented for revisit if the app ever leaves localhost.
- **Skipped the CSRF and XSS findings from the audit** — CSRF requires a new dependency (Flask-WTF) for a localhost tool; the XSS finding was a false positive because Jinja2 autoescapes by default.

### Next Steps
1. **Chris's immediate fix:** generate a new PAT on github.com/settings/tokens with `repo` scope, then either delete `config/credentials.enc` manually (this version) or click RESET CREDENTIALS on the login page (after merging).
2. Chris merges `claude/fix-flask-display-issue-1yxlq` into `main` on his local PC, then pulls (PowerShell one-liner provided in chat).
3. Future polish: the parallel audit also flagged `_save_json` having no disk-full/perm error handling and the Anthropic key being unverified at login. Both are real but low-frequency; revisit if they actually bite.

### Questions / Blockers
None — the auth-error path is the headline fix and is fully covered by tests. Chris just needs to rotate his PAT.

---

## Session 11 — 2026-05-11 (Beacon visibility, AI JSON parsing, Henry rendering, Unassigned projects)

### What We Built
Chris reported three issues with the live dashboard and asked for one new feature on the Manage Groups panel; all four were resolved this session.

1. **`BUSINESS_SPEC.md` now satisfies the `PRODUCT_SPEC.md` slot.** The `check_required_files` matcher in `github_client.py` was rewritten to accept multiple stems per required file. `business_spec` is a second accepted alias for `product_spec`. Beacon's spec file is now detected (3/5 → was 2/5) and its contents are pulled into the AI summary context. When both files exist, `PRODUCT_SPEC.md` still wins because the matcher sorts by `(depth, path-length)` and `PRODUCT_SPEC.md` is shorter.
2. **Robust AI-JSON extraction (`ai_analyzer.extract_json_object`).** The old logic in `app.generate_project_summaries` ran `if raw.startswith("\`\`\`"): split[1]` — which produced an empty string when the model returned an empty fenced block. That's what triggered Chris's `Expecting value: line 1 column 1 (char 0)` on beacon. The new helper finds the first `{`, walks brace depth (respecting string literals and escapes), and returns the JSON object — ignoring leading prose, code fences, and trailing commentary. Henry's `analyze_branch` flow uses the same helper, which fixes the cards that displayed raw JSON + a `**Key observations:**` postscript whenever the model wrapped output in fences. Empty/whitespace responses now raise a clear `ValueError` that the caller handles with a meaningful fallback message instead of dumping the raw text into `plain_english_summary`.
3. **Unassigned-projects list on Manage Groups.** `projects()` now computes `unassigned_repos` (every repo whose name doesn't appear in any group's member list) and the template renders them as readonly chips at the bottom of the Manage Groups panel. When every project belongs to at least one group, the section shows an empty-state message instead.

### Technical Details
- **Multi-stem matcher** — `required` dict in `github_client.check_required_files` changed from `display_name → stem` to `display_name → [stems]`. The match loop concatenates path matches across all stems, then applies the existing `(depth, len(path))` sort, so the existing root-preferred / shortest-path tiebreakers still work unchanged.
- **`extract_json_object` state machine** — tracks `depth`, `in_string`, and `escape` flags. Backslashes inside string literals consume the next character regardless of what it is; closing brace at `depth == 0` terminates the slice and hands it to `json.loads`. Smoke-tested against five real-world response shapes: clean JSON, fenced JSON + trailing commentary, fenced JSON only, leading prose, and braces inside string values.
- **Unassigned set** — `assigned = {name for member_list in groups.values() for name in member_list}`. Iterates `all_repos` (already sorted by `updated_at` desc) and filters by membership. Cost is O(R + total-group-members); fine for the scales we care about.
- **Fallback messages** — when `extract_json_object` fails in `analyze_branch`, `plain_english_summary` is set to `"AI response could not be parsed — see Claude Code instructions for manual review."` instead of the prior behavior (dumping the raw response into the summary, which is exactly what Chris saw on the Henry cards).

### Current Status
- ✅ Beacon's `BUSINESS_SPEC.md` is recognized as a product spec (rescan + regenerate summaries to see it)
- ✅ Project-summary JSON parsing no longer crashes on fenced/empty responses
- ✅ Henry cards parse fenced-with-commentary responses; no more raw-JSON dumps
- ✅ Manage Groups panel shows an "Unassigned projects" section with readonly chips
- ✅ 83/83 tests passing (3 new for `BUSINESS_SPEC.md` aliasing, 3 new for unassigned-projects rendering)
- ⚠️ Push to `main` is blocked by the sandbox git server (HTTP 403). All work was pushed to `claude/fix-beacon-visibility-LXO09`; Chris needs to merge that branch into main on his own machine.

### Branch Info
- Working branch in this session: `claude/fix-beacon-visibility-LXO09` (sandbox forced this — local `main` push returned 403)
- Local `main` has the same commits and is up to date with the feature branch
- Not merged yet — Chris merges to `main` via his local clone or the GitHub UI

### Decisions Made
- **`BUSINESS_SPEC.md` aliases `PRODUCT_SPEC.md`** rather than becoming a separate 6th required slot. Same intent, fewer columns to render, and a repo with one or the other still scores correctly.
- **`extract_json_object` lives in `ai_analyzer.py`** (where the henry path already uses it) and is imported by `app.py` rather than duplicated. Single source of truth for "parse JSON from a flaky model response."
- **Unassigned chips are readonly** (no checkbox) — the existing per-group editor forms are the right place to assign a repo to a group. The unassigned list is just a visibility surface, not another edit path.

### Next Steps
1. Chris merges `claude/fix-beacon-visibility-LXO09` into `main` from his local machine.
2. Rescan from My Repos so beacon picks up the `BUSINESS_SPEC.md` detection, then regenerate Projects and Henry summaries.
3. The mid-session comprehensive bug audit was paused before I got past `models.py`. Items flagged but not yet acted on: `models._load_json` doesn't catch corrupt JSON (any data file crash takes the app down); no file-locking on concurrent JSON writes (browser-tab race conditions); `security.decrypt_credentials` only catches `InvalidToken`, not generic corruption. Worth a follow-up session.

### Questions / Blockers
- The sandbox git server refuses `git push origin main` with HTTP 403. Either an ACL needs adjustment or Chris just keeps merging feature branches manually.

---

## Session 10 — 2026-04-24 (Projects sort, Stats groups, persistence, bug audit)

### What We Built
Chris surfaced five UX/stability issues with the April 24 feature drop; I addressed all of them, hardened the group-storage layer, added 12 new tests, and did a comprehensive bug audit that caught one real migration bug.

1. **Projects list sorts by most recently updated (desc)** — `app.py` `projects()` now sorts the repo list by `updated_at` desc before group filtering. Repos with missing or null `updated_at` sink to the bottom deterministically.
2. **Stats: filter by group + "By group" rollup** — new group tab bar on `/stats` (same UX as Projects) plus a "By repo / By group" toggle that aggregates commits or code‑size across each group. Repos in no group roll up under "Ungrouped" so nothing disappears. The mode toggle is hidden server-side when no groups exist or when a single group is already selected (the rollup would be a one-row degenerate view).
3. **Groups persist across codebase wipes** — storage moved from `config/groups.json` (inside the repo) to `~/.repodoctor/groups.json`. A one-shot migration copies any existing legacy file the first time `get_groups()` runs. The old path stays gitignored.
4. **"Lines Added" removed** — was broken (always showed 0 on cold repos because `/stats/code_frequency` is async). Removed the tab, the LOC pro-rating logic, and the now-unused `get_code_frequency` client helper.
5. **200-commit cap lifted** — `_collect_repo_activity` now pages through up to 5000 commits per repo (was capped at 200); the truncation flag is gone so the bar scales with the real count.
6. **Default group seeding on login (temporary)** — `models.seed_default_groups_if_missing()` hard-codes Chris's 5 groups (School, Church, Catholic Games, Infrastructure, Fun) as a one-shot recovery after a codebase wipe. Called from `_init_session` after password verification. Only adds groups that don't already exist, so hand-edits are preserved and re-runs are no-ops.

### Technical Details

- **Sort key**: `lambda r: r.get("updated_at") or ""` — coerces None and missing to empty string so the `reverse=True` sort pushes them last.
- **Stats group filter**: tab bar is server-rendered with the active tab highlighted via `active_group` query param; rollup is client-side in `stats.html` (`rollupByGroup`), so switching views doesn't re-hit GitHub.
- **Groups persistence**: `GROUPS_PATH = os.path.join(os.path.expanduser("~"), ".repodoctor", "groups.json")`. `_save_json` now creates `os.path.dirname(path)` rather than relying on a hard-coded `_ensure_dirs()`, so any storage path just works.
- **Migration bug caught by tests**: `_migrate_legacy_groups` originally called `os.makedirs(USER_DATA_DIR)` — but `USER_DATA_DIR` is fixed to `~/.repodoctor`, so if `GROUPS_PATH` is ever moved (or monkey-patched in tests), migration silently failed. Fixed to `os.makedirs(os.path.dirname(GROUPS_PATH), exist_ok=True)`.
- **Seeding**: `DEFAULT_USER_GROUPS` is a flat dict of group name → sorted repo-name list. `seed_default_groups_if_missing()` returns the list of groups added, which `_init_session` logs via `log_action` so the activity log shows the recovery event.

### Current Status
- ✅ All 5 reported issues fixed (projects sort, stats groups, groups persistence, LOC removed, commit cap lifted)
- ✅ Chris's 5 default groups seeded on login (temporary; flagged in CLAUDE.md for removal)
- ✅ 72/72 tests passing (12 new tests across `TestDefaultGroupSeeding`, `TestLegacyGroupsMigration`, `TestProjectsSortAndStatsFilter`)
- ✅ 1 real bug caught + fixed (legacy-groups migration path mismatch)
- ✅ Test suite doesn't pollute real `~/.repodoctor/` or `config/groups.json`

### Branch Info
- Branch: `claude/sort-projects-group-stats-yXxvE`
- 3 commits pushed to origin
- Not merged yet — awaiting Chris's OK and verification on his local machines

### Decisions Made
- **Seeding is setdefault-per-name**, not all-or-nothing. If Chris has already created some groups but not all, only the missing ones get added.
- **Mode toggle hidden** (server-side) when a specific group is active — rolling up a single group is a useless one-row chart.
- **Removed `get_code_frequency`** entirely rather than leaving it as dead code; its only caller was the deleted Lines Added view.
- **Kept the old `config/groups.json` entry in `.gitignore`** with an updated comment — harmless belt-and-braces in case a pre-migration clone is lying around somewhere.

### Next Steps
1. Chris pulls `claude/sort-projects-group-stats-yXxvE`, logs in locally, and verifies the 5 fixes behave as expected on his real data.
2. Merge to main once verified.
3. Next product rebuild: remove `DEFAULT_USER_GROUPS`, `seed_default_groups_if_missing()`, and its call in `_init_session` — see "Tech Debt" section in `CLAUDE.md`.
4. Still outstanding from earlier sessions: port these features to the Netlify version, parallelize the initial scan.

### Questions / Blockers
None.

---

## Current Project Status

**Overall Progress:** 92%

**What's Working:**
- Secure credential storage (Fernet + PBKDF2 encryption)
- GitHub PAT authentication with scope verification
- Full repo scanning — branch counts, required file checks, **code size (bytes via /languages)**
- Dashboard table with sortable columns (now includes **Size column, numeric-aware sort**), retro terminal UI, sticky headers
- Required files detection — 5 files: CLAUDE.md, LICENSE, PRODUCT_SPEC.md, PROJECT_STATUS.md, SESSION_NOTES.md
- **Recursive spec-file search** — finds spec files anywhere in the tree, skipping vendor dirs, preferring root-level then shallowest path
- Clickable repo detail pages with Product Spec, Project Status, and Session Notes panels
- "Current?" column — detects if docs are fresh (within 7 days of last commit)
- **Project Groups** — create/rename/delete named groups, filter Projects page by group; active group persists in preferences
- **Stats view** — Commits / Code Size / Lines Added bar charts with 1d/3d/1w/2w/1m/2m period selector; empty-period repos collapse below alphabetical divider
- **What's Next view** — aggregated next-step bullets across all repos from AI summaries
- **Refreshed top nav** — bracketed brand on left, menu center, pulsing green user pill + logout chip on right, glowing underline for active page
- 30-minute session auto-lock
- Activity log with color-coded messages
- Netlify deployment — Node.js Express app as serverless function (lagging behind Flask)
- AI project summaries via Claude Haiku (now also picks up CLAUDE.md content and subfolder specs)
- 60/60 tests passing

**What's Broken:** Nothing currently broken

**Tech Stack:**
- **Local dev:** Python + Flask
- **Deployed (Netlify):** Node.js + Express + serverless-http
- **AI:** Anthropic Claude API (Haiku for summaries)
- **GitHub:** REST API v3 with Personal Access Token

**Next Steps:**
1. Merge `claude/add-project-grouping-sq2Hy` to main
2. Pull main to PC (PowerShell) and Mac (Terminal) — see bottom of this file for commands
3. Re-scan repos to see PROJECT_STATUS column populate, Size column, recursive specs, and stats charts
4. Port groups + recursive search + stats + whats-next to the Netlify version
5. Parallelize initial scan (languages call added API traffic)

**Blockers:**
- Free Netlify tier has 10s function timeout (26s on paid). Large GitHub accounts may still time out.
- Netlify version is behind Flask version (April 24 features not ported yet).
- First `/stats` visit on a cold repo may show 0 for Lines Added until GitHub finishes computing `/stats/code_frequency` async; click REFRESH after ~10-20s.

---


## 2026-04-24 (evening) — Stats + What's Next + Nav Refresh + Size Metric

### What Was Accomplished
- **Stats page (`/stats`)** with three bar-chart views and a 1d/3d/1w/2w/1m/2m period selector:
  1. **Commits** — age-bucketed counts from `/commits?since=...`; `N+` suffix when truncated (200 commits max)
  2. **Code Size** — byte sum from `/languages`, formatted as B / KB / MB
  3. **Lines Added** — weekly buckets from `/stats/code_frequency` with explicit overlap pro-rating so sub-week periods estimate cleanly
- **What's Next page (`/whats-next`)** — aggregates AI-generated `next_steps` bullets from every repo's summary into a single card grid, sorted alphabetically, each linking to repo detail.
- **Code Size as a first-class metric** — scan now makes one extra call to `/languages` per repo and stores `code_size_bytes` + `languages` breakdown on each repo. Surfaces as a sortable dashboard column (handles unit suffixes correctly via `data-sort-value`) and powers the Stats "Code Size" view.
- **Refreshed top nav** — fresh CSS for `.top-nav` with subtle gradient, blur backdrop, pulsing green user pill on the right, glowing underline for the active link. Added "Stats" and "What's Next" menu items.

### Technical Details
**New routes in `app.py`:**
- `GET /stats` — fetches per-repo commits + code_frequency in parallel via `ThreadPoolExecutor(max_workers=8)`, caches keyed by scan identity, re-renders instantly on revisit. `?refresh=1` forces recompute.
- `GET /whats-next` — reads `project_summaries.json`, groups by repo, sorts alphabetically.

**New methods in `github_client.py`:**
- `get_language_bytes(owner, repo)` → `{lang: bytes}` (`/languages`)
- `get_commits_since(owner, repo, since_iso, ref, max_pages=3)` → list of commits (`/commits?since=...`)
- `get_code_frequency(owner, repo)` → list of `[week_ts, adds, dels]` rows (`/stats/code_frequency`); returns `None` on 202/204

**Overlap math for LOC pro-rating (in `_collect_repo_activity`):**
- Each week bucket spans `[age_days-7, age_days]` days old
- For each period `[0, pdays]`, overlap = `max(0, min(pdays, bucket_hi) - bucket_lo)`
- Fraction = overlap / 7; apply to `additions`

**Files Modified:**
- `app.py` — added `/stats`, `/whats-next`, `_collect_repo_activity`, stats cache, languages fallback in scan error path, cache invalidation on rescan
- `github_client.py` — three new client methods + added `get_language_bytes()` call to `scan_repo_lite` with `code_size_bytes` and `languages` on returned dict
- `templates/base.html` — rewrote nav layout; added Stats / What's Next menu items; brand now has bracketed wrapper
- `templates/dashboard.html` — new Size column (position 12), colspan bumped 12→13, sort script prefers `data-sort-value` when present
- `templates/stats.html` — new file, CSS bar chart driven by embedded JSON, client-side view+period switching
- `templates/whats_next.html` — new file, sorted card grid with per-repo next-steps
- `static/css/style.css` — rewrote `.top-nav` and children, new `.stats-*` + `.whatsnext-*` + `.size-value` styles

### Current Status
- ✅ All 6 user-requested items shipped
- ✅ 60/60 tests still passing
- ✅ End-to-end tested with mocked GitHub client (commits bucketing, LOC pro-rating, size formatting at all scales)
- ✅ Boundary math for LOC verified: 1w period with 1-week-old bucket correctly yields ~full week

### Branch Info
- Working branch: `claude/add-project-grouping-sq2Hy`
- Ready to merge to main: **Yes** — feature-complete, tested, pushed. Branch name is now misleading (scope expanded beyond grouping) but stable.

### Decisions Made
- "Lines of code" = weekly additions from `code_frequency`. Exact daily resolution is not achievable without per-commit `/stats` calls; sub-week periods are pro-rated with explicit overlap math.
- "Code size" = byte sum from `/languages`. Not literal LOC; labeled clearly as "Code Size" and in tooltips.
- Stats data cached **in memory only**, keyed by scan identity. Deliberate: user controls freshness via explicit scan or `?refresh=1`.
- What's Next reads from `project_summaries.json` (cheap, already cached) rather than re-parsing spec files across every repo (expensive).
- Nav kept entirely in base.html + CSS — no JS dependency, no CDN, retro aesthetic preserved.

### Next Steps
1. Merge `claude/add-project-grouping-sq2Hy` to main
2. Follow the **Pull Instructions** at the bottom of this file to sync both machines
3. Port this work to the Netlify Node.js app

---


## 2026-04-24 — Project Groups + Recursive Spec Search


## 2026-04-24 — Project Groups + Recursive Spec Search

### What Was Accomplished
- **Project Groups feature:** named groups of repos on the Projects page, tab bar filter at top (All / GroupName), plus a collapsible "Manage Groups" panel for create/rename/delete/assign-repos. Active group persists in preferences so filter survives navigation.
- **Recursive spec-file search:** switched from root-only to GitHub's git-trees recursive API. Spec files (PRODUCT_SPEC.md, PROJECT_STATUS.md, SESSION_NOTES.md, CLAUDE.md, LICENSE) are now found anywhere in the tree, with root-level matches preferred and vendor dirs (node_modules, dist, .venv, target, etc.) excluded.
- **Re-introduced PROJECT_STATUS.md as a required file** — now recognized alongside the other specs, with its own column on the dashboard and its own panel on the repo detail page.
- **Comprehensive testing + bug fixes** — ran end-to-end Flask tests of groups flow, mocked-tree tests of recursive search, fixed 6 bugs found.

### Technical Details
**New storage:**
- `config/groups.json` — per-machine `{group_name: [repo_names]}` mapping (gitignored)
- `active_group` key added to preferences

**Files Modified:**
- `app.py` — `/projects` filters by active group; new routes `/projects/groups/save` and `/projects/groups/delete`; `repo_detail` and `generate_project_summaries` now use recursive paths
- `github_client.py` — new `get_all_file_paths` using `/git/trees/{ref}?recursive=1`; `check_required_files` rewritten for recursive search with vendor-dir skip list; `get_file_content` now URL-encodes paths (spaces, `#`, etc.)
- `models.py` — new `get_groups`, `set_group`, `rename_group`, `delete_group`, `save_groups`; `active_group` added to DEFAULT_PREFS
- `templates/projects.html` — new group tab bar, collapsible Manage Groups panel
- `templates/dashboard.html` — added PROJECT_STATUS column + legend entry, fixed missing-files stat to use `files_total` dynamically, fixed colspans 11→12
- `templates/repo_detail.html` — added Project Status panel
- `static/css/style.css` — styles for `.group-bar`, `.group-tab`, `.manage-groups`, `.group-editor`, etc.
- `.gitignore` — ignore `config/groups.json`
- `tests/test_app.py` — rewrote TestRequiredFiles for recursive/5-file world; added TestGroups class (10 new tests)

### Bugs Found During Testing and Fixed
| Severity | Bug | Fix |
|---|---|---|
| Critical | `rename_group` silently clobbered an existing target group | Refuse rename if target name already exists, with user-facing error |
| High | `get_file_content` didn't URL-encode paths; `#` truncated the URL | `urllib.parse.quote(path, safe="/")` |
| Medium | DELETE button used editable `group_name` field, could target wrong group if user was mid-edit | Route prefers hidden `original_name` |
| Medium | Dashboard missing PROJECT_STATUS column + legend entry | Added both |
| Low | Missing-files stat hardcoded `< 4` | Namespace counter using `files_present < files_total` |
| Low | Score-good threshold hardcoded `>= 4` | Uses `files_total - 1` |

### Current Status
- ✅ Groups feature live (create / rename / delete / assign / filter)
- ✅ Recursive spec search live — finds specs in subfolders
- ✅ PROJECT_STATUS.md back as a required file
- ✅ 60/60 tests passing
- ❌ Netlify version NOT yet updated with these changes

### Branch Info
- Working branch: `claude/add-project-grouping-sq2Hy`
- Ready to merge to main: **Yes** — feature branch clean, pushed, tests green

### Next Steps
1. Merge `claude/add-project-grouping-sq2Hy` to main
2. Re-scan repos to verify recursive search finds subfolder specs
3. Port changes to Netlify version (github-client.js + api.js + views)

### Decisions Made
- Gitignore `config/groups.json` — it's per-machine user state, same as `scan_history.json`
- Groups are NOT scoped per-user — single-user app
- Vendor/build dirs hardcoded in `_SKIP_PATH_SEGMENTS` rather than configurable (KISS)
- Root-level file wins over deeper matches; ties broken by shortest path string

---


## 2026-03-25 — Dashboard File Requirements Update

### What Was Accomplished
- Reduced required files from 6 to 4: CLAUDE.md, LICENSE, PRODUCT_SPEC.md, SESSION_NOTES.md
- Removed BUSINESS_SPEC.md and PROJECT_STATUS.md from all checks (content consolidated into PRODUCT_SPEC.md and SESSION_NOTES.md)
- Renamed "PROD" column heading to "SPEC" on the dashboard
- Fixed 2 pre-existing test failures (stale hardcoded dates)
- Added 5 new tests for the required files configuration
- Updated both Flask and Netlify versions consistently
- Consolidated .md files: merged business spec into PRODUCT_SPEC.md, merged project status into SESSION_NOTES.md
- Deleted BUSINESS_SPEC.md and PROJECT_STATUS.md

### Technical Details
**Files Modified:**
- `github_client.py` — Removed business_spec and project_status from required files dict
- `app.py` — Removed BUSINESS_SPEC and PROJECT_STATUS from spec_files and summary generation
- `templates/dashboard.html` — Removed BIZ/STATUS columns, renamed PROD→SPEC, updated colspan 13→11
- `templates/repo_detail.html` — Removed Business Spec and Project Status panels
- `netlify/functions/api/lib/github-client.js` — Same required files update
- `netlify/functions/api/api.js` — Same spec_files and threshold update
- `netlify/functions/api/views/dashboard.html` — Same column changes
- `netlify/functions/api/views/repo_detail.html` — Same panel removal
- `tests/test_app.py` — Fixed stale test dates, added TestRequiredFiles class
- `PRODUCT_SPEC.md` — Incorporated business context, updated to version 7.0
- `SESSION_NOTES.md` — Incorporated project status section

**Files Deleted:**
- `BUSINESS_SPEC.md` — Content merged into PRODUCT_SPEC.md section 2.1
- `PROJECT_STATUS.md` — Content merged into SESSION_NOTES.md header

### Current Status
- ✅ Dashboard shows 4 required files (CLAUDE, LICENSE, SPEC, NOTES)
- ✅ All 47 tests passing
- ✅ Both Flask and Netlify versions updated consistently

### Branch Info
- Working branch: `claude/update-dashboard-requirements-3qOHK`
- Ready to merge to main: Yes

### Next Steps
1. Merge to main
2. Re-scan repos to verify scores show X/4
3. Update other repos to drop BUSINESS_SPEC.md and PROJECT_STATUS.md

---


## 2026-03-11 — Serverless Cold Start & Timeout Fixes

### What Was Accomplished
- Fixed "Not authenticated with GitHub" error after serverless cold starts
- Fixed "Inactivity Timeout" error when scanning repos or generating summaries
- Parallelized repo scanning (batches of 10) and summary generation (batches of 5)
- Set max function timeout (26s) in netlify.toml

### Technical Details
**Files Modified:**
- `netlify/functions/api/api.js` — Added `tryEnvCredentials()` call in `requireAuth` middleware to restore GitHub client from env vars after cold starts. Refactored `/scan` route to process repos in parallel batches of 10 using `Promise.all`. Refactored `/projects/generate` route to process repos in parallel batches of 5 using `Promise.all` (extracted `generateOneSummary` helper).
- `netlify.toml` — Added `[functions."api"]` section with `timeout = 26` (max allowed on Netlify paid plans).

**Key Decisions:**
- Batch size of 10 for scan (lightweight GitHub API calls) vs 5 for generate (heavier — GitHub + Anthropic API calls per repo)
- Restore credentials from env vars on every authenticated request, not just at login — essential for serverless where in-memory state is ephemeral

### Current Status
- ✅ Cold start auth loss fixed
- ✅ Scan route parallelized
- ✅ Summary generation parallelized
- ✅ Max timeout configured
- ✅ Module loads without errors
- 🚧 Needs live verification on Netlify

### Branch Info
- Working branch: `claude/deploy-netlify-F7VHx`
- Ready to merge to main: After live verification

### Decisions Made
- Parallel batching over streaming/background functions (simpler, stays within serverless model)
- 26s timeout is max allowed — if repos still time out, would need Netlify Background Functions (15min limit but no response to client)

### Next Steps
1. Deploy and verify scan + summary generation work on live Netlify site
2. If timeouts persist with many repos, consider Netlify Background Functions
3. Merge to main once verified

### Questions/Blockers
- Free tier has 10s timeout (26s only on paid). May need paid plan for large GitHub accounts.

---


## 2026-03-11 — Netlify Deployment (Node.js Refactor)

### What Was Accomplished
- Deployed RepoDoctor to Netlify as a serverless app
- Discovered Netlify Functions only support JS/TS/Go — NOT Python
- Rewrote the entire Flask backend to Express.js (Node.js) for Netlify Functions
- Ported all active routes: login, dashboard, scan, repo detail, settings, projects, mac setup
- Ported all backend modules: GitHub client, models (in-memory), spec cleaner
- Adapted all Jinja2 templates to Nunjucks (Jinja2-compatible JS engine)
- UI is 100% preserved — same retro terminal CSS, same vanilla JS, same layout
- Added site password gate via SITE_PASSWORD env var for deployed version
- All credentials handled via Netlify environment variables (GITHUB_PAT, ANTHROPIC_API_KEY, SITE_PASSWORD, FLASK_SECRET_KEY)

### Technical Details
**Files Created:**
- `package.json` — Node.js dependencies (express, serverless-http, nunjucks, cookie-session)
- `netlify.toml` — Build config, function directory, redirects
- `netlify/functions/api/api.js` — Express app with all routes, wrapped in serverless-http
- `netlify/functions/api/lib/github-client.js` — GitHub REST API client using native fetch
- `netlify/functions/api/lib/models.js` — In-memory data storage (ephemeral in serverless)
- `netlify/functions/api/lib/spec-cleaner.js` — Markdown cleaning + What's Next extraction
- `netlify/functions/api/views/*.html` — All 7 templates adapted from Jinja2 to Nunjucks

**Files Modified:**
- `.gitignore` — Added node_modules/, .netlify/
- `app.py` — Reverted serverless env var changes (Python app is for local dev only)
- `requirements.txt` — Removed awsgi dependency

**Files Removed:**
- `netlify_handler.py` — Old Python serverless wrapper (doesn't work on Netlify)
- `netlify_build.sh` — Old Python build script

**Key Decisions:**
- Used Nunjucks template engine (nearly 1:1 compatible with Jinja2) to minimize template changes
- Used native fetch (Node 18+) for GitHub and Anthropic API calls to keep bundle small
- In-memory data storage — scan results, preferences, specs reset on cold starts (acceptable for serverless)
- Used cookie-session for auth state (persists across requests via signed cookies)
- Used node_bundler = "nft" (Node File Trace) for better template file inclusion in function bundle
- Anthropic API called directly via fetch (no SDK) to minimize function bundle size

### Current Status
- ✅ All templates render correctly (tested locally)
- ✅ Express handler returns 200 for /login and 302 redirect for unauthenticated /
- ✅ All 7 templates adapted and tested
- ✅ GitHub client ported with all methods
- ✅ Spec cleaner ported with markdown cleaning + What's Next extraction
- ✅ Committed and pushed to `claude/deploy-netlify-F7VHx`
- ✅ Fixed static asset serving — CSS/JS now served from CDN via dist/static/ build step
- 🚧 Needs Netlify rebuild to verify live deployment with CSS fix

### Branch Info
- Working branch: `claude/deploy-netlify-F7VHx`
- Ready to merge to main: After verifying Netlify deployment works

### Decisions Made
- Netlify over Render/Railway/Fly.io (user preference)
- Node.js refactor over Python workarounds (Netlify doesn't support Python functions)
- Preserved 100% of the UI — no CSS/JS changes

### Next Steps
1. Verify the Netlify deployment works at repodoctor2.netlify.app
2. Set environment variables in Netlify dashboard (GITHUB_PAT, ANTHROPIC_API_KEY, SITE_PASSWORD, FLASK_SECRET_KEY)
3. Test scan + repo detail on live site
4. Merge to main once verified

### Questions/Blockers
- Netlify Functions have a 10-second timeout (26s on paid plans). Scanning many repos may time out.
- Data is ephemeral in serverless — scan results reset on cold starts. Consider Netlify Blobs for persistence if needed.

---


## 2026-03-08 — Sticky Headers + Staleness Threshold Fix

### What Was Accomplished
- Made dashboard table headers persistent/sticky so column labels stay visible when scrolling down through repos
- Fixed the "Current?" column staleness logic — was using a 4-hour threshold which was far too aggressive. A single commit hours after doc updates would mark docs as stale. Changed to 7-day threshold so docs are only flagged stale if they haven't been touched within a week of the latest repo activity
- This directly addresses the "longwayhome" repo incorrectly showing as not updated

### Technical Details
**Files Modified:**
- `static/css/style.css` — Added `position: sticky; top: 0; z-index: 10;` to `.repo-table thead`, set background opacity to 1 (was 0.8, which caused content to bleed through). Added `max-height: 75vh` and `overflow-y: auto` to `.repo-table-wrap` so sticky works within the scrollable container.
- `github_client.py` — Changed `staleness_threshold` from `timedelta(hours=4)` to `timedelta(days=7)`. Updated comments to match.

**Key Decisions:**
- 7-day threshold balances catching genuinely stale docs vs false positives from normal development cadence
- Used `max-height: 75vh` so the table scrolls within the viewport rather than the whole page
- Set thead background to fully opaque so table rows don't show through the sticky header

### Current Status
- ✅ Sticky headers working
- ✅ Staleness threshold relaxed to 7 days
- ✅ Committed and pushed to `claude/fix-updated-status-6y3UR`

### Branch Info
- Working branch: `claude/fix-updated-status-6y3UR`
- Ready to merge to main: Yes

### Next Steps
1. Merge to main and re-scan to verify longwayhome shows correct status
2. Consider making the staleness threshold configurable in settings
3. Test sticky headers on mobile/small screens

---


## 2026-03-07 — "Updated?" Column + Case-Sensitivity Fix

### What Was Accomplished
- Added a new "Updated?" column to the main dashboard table
- The column intelligently detects whether PRODUCT_SPEC.md and SESSION_NOTES.md were committed within 24 hours of the most recent repo commit
- Shows YES (green) if docs are fresh, NO (red) if stale, or — if the doc files don't exist
- Helps Chris catch when he forgets to update session docs at the end of a Claude Code chat
- Fixed case-sensitivity bug: `check_required_files` now returns actual filenames from disk so that commit lookups and file detection work regardless of casing (e.g. `product_spec.md` vs `PRODUCT_SPEC.md`)

### Technical Details
**Files Modified:**
- `github_client.py` — Added `get_last_commit_for_path()` and `get_last_commit_date()` methods. Refactored `check_required_files()` to return a tuple of `(results, actual_names)` — the `actual_names` dict maps display names to real filenames on disk, enabling case-insensitive commit timestamp lookups. Updated `scan_repo_lite()` to use actual filenames when querying the GitHub commits API.
- `templates/dashboard.html` — Added "Updated?" column header (sortable, with tooltip), added cell rendering with YES/NO/— display, updated colspan values from 12 to 13.

**Key Decisions:**
- 24-hour threshold chosen as the window for "close enough" — if docs were updated within 24h of the last code commit, they're considered fresh
- Uses `abs()` on the time difference so it works regardless of commit order (docs could be committed slightly before or after code)
- Reuses existing `file-ok` and `file-missing` CSS classes for consistent green/red styling
- Only makes the extra API calls if at least one of the two doc files exists in the repo (avoids wasting API calls)
- `check_required_files` builds a `stem_to_actual` map preserving the real filename for each stem match, so downstream code can reference files by their actual name on GitHub

### Current Status
- ✅ "Updated?" column working end-to-end
- ✅ Case-insensitive file matching for both detection and commit lookups
- ✅ Committed and pushed to `claude/mac-shortcut-projects-page-wA27C`
- 🚧 Needs merge to main

### Branch Info
- Working branch: `claude/mac-shortcut-projects-page-wA27C`
- Ready to merge to main: Yes

### Next Steps
1. Merge PR to main and test with a full repo scan
2. Consider adding a tooltip or hover detail showing the actual timestamps
3. Consider automating the session-end doc update process so the "Updated?" column is always YES

---


## 2026-03-02 — Flexible File Matching, Column Reorder, Repo Detail Pages

### What Was Accomplished
- Fixed file matching so required-file checks are case-insensitive and accept any extension (e.g. BUSINESS_SPEC.pdf now counts as a hit)
- Replaced 6 individual GitHub API calls per repo with a single root directory listing — faster and more reliable
- Reordered dashboard columns: CLAUDE, LICENSE, BIZ, PROD, STATUS, NOTES
- Made repo names clickable — links to a new detail page instead of GitHub
- Built repo detail page showing: file status grid, full contents of BUSINESS_SPEC, PRODUCT_SPEC, PROJECT_STATUS, and SESSION_NOTES fetched live from GitHub, plus branch list
- Added `get_root_files()` and `get_file_content()` methods to github_client.py

### Technical Details
**Files Modified:**
- `github_client.py` — Replaced `check_file_exists()` with `get_root_files()` for flexible stem-based matching; added `get_file_content()` for fetching file text via base64 decode
- `app.py` — Added `/repo/<owner>/<name>` route with file content fetching; added created_at/updated_at to error fallback data
- `templates/dashboard.html` — Reordered columns (CLAUDE, LICENSE, BIZ, PROD, STATUS, NOTES); repo names link to detail page
- `templates/repo_detail.html` — Rewritten as spec summary view with file status grid, collapsible spec panels, branch list
- `static/css/style.css` — Added styles for breadcrumb, repo info bar, file status grid, spec panels

**Key Decisions:**
- File matching uses stem comparison: strip extension, lowercase, then match. So `BUSINESS_SPEC.pdf`, `business_spec.md`, `Business_Spec.txt` all match `business_spec`
- Single directory listing per repo instead of 6 HEAD/GET requests — reduces API calls by ~83%
- Spec file content truncated at 10,000 chars to avoid overloading the detail page

### Current Status
- ✅ Flexible file matching (case-insensitive, any extension)
- ✅ Dashboard column reorder
- ✅ Clickable repo detail pages with spec content
- ✅ All changes committed and pushed to `claude/practical-allen-3anQ3`
- 🚧 Needs merge to main

### Branch Info
- Working branch: `claude/practical-allen-3anQ3`
- Ready to merge to main: Yes

### Next Steps
1. Merge PR to main and redeploy
2. Re-scan repos to verify BUSINESS_SPEC.pdf now shows as hit for missionIQ
3. Add LICENSE, PROJECT_STATUS.md to repos that are missing them

---


## 2025-02-14 — Pdf Implementation
**Source:** `repodoctor2-2025-02-14-pdf-implementation.txt`

### What Was Accomplished
- Push to main is restricted. Local merge done. You can merge on GitHub via PR or push from permitted account.

### Technical Details
**Files Modified/Created:**
- `ai_analyzer.py`
- `app.js`
- `app.py`
- `github_client.py`
- `models.py`
- `security.py`
- `style.css`
- `test_app.py`

**Key Commands:**
- `git clone`
- `pip install`
- `python app.py`

**URLs Referenced:**
- http://127.0.0.1:5001
- http://localhost:5001
- https://github.com/christreadaway/repodoctor2.git
- https://github.com/christreadaway/repodoctor2/pull/new/claude/build-pdf-implementation-3vrlm

### Issues/Notes
- [Attempted to push to main - authentication failed]
- [Attempted to push main - authentication error]

---


## Pull Instructions — Syncing PC and Mac After Merge

After merging `claude/add-project-grouping-sq2Hy` to `main` on GitHub:

### On Mac (Terminal)
```
cd ~/repodoctor2
git checkout main
git fetch origin
git pull origin main
git branch -d claude/add-project-grouping-sq2Hy   # optional cleanup of local feature branch
pip install -r requirements.txt                   # in case deps changed
python3 app.py
```

### On PC (PowerShell)
```
cd $HOME\repodoctor2
git checkout main
git fetch origin
git pull origin main
git branch -d claude/add-project-grouping-sq2Hy   # optional cleanup of local feature branch
pip install -r requirements.txt                   # in case deps changed
python app.py
```

### If you have uncommitted local changes
Stash before pulling so nothing is lost:
```
git stash
git pull origin main
git stash pop                                      # reapply your local work
```

### After pulling — first-time setup touches on each machine
- `config/groups.json` is gitignored — groups you create on Mac will NOT sync to PC (and vice versa). That's by design; they're per-machine state.
- `config/preferences.json` IS tracked, so `active_group` / model choice / excluded repos sync between machines.
- Run a fresh **SCAN** from the dashboard so the new `code_size_bytes` + recursive spec detection populate.
- Visit `/stats` once; the first view computes stats across all repos (takes a few seconds; cached after that).

---
