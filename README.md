# RepoDoctor2

A Flask web app that gives you a single-screen view of every GitHub repo you can reach — personal, private, public, and the ones inside your organizations — with branch counts, required-file status, AI-generated project summaries, and a Claude conversation-to-repo mapping. Built for people running multiple projects through Claude Code.

Its **Stats** screen answers "what did we update across ALL my repos?" for the last week, month, quarter, year to date, or any custom date range: totals, a commits timeline, and per-repo merged PRs and commits, with a one-click copy for Claude.

Its **Portfolio** screen groups every project by theme tag (tags you can add, rename, and have AI suggest) with a one-line summary each, and maps the shared infrastructure areas (messaging, security, data viz, courseware, video, and more) to the repos that hold them.

**Portfolio export.** Portfolio → Export gives you one list of every project (every GitHub account and organization your token can see) with a 2-3 sentence summary each. **CHECK FOR UPDATES** rescans GitHub, then rewrites the summary of any project that is new or has changed, from that repo's own spec, status doc, session notes, README and newest commits. A summary is only called current when it was written against the project as last scanned; anything else is marked in the export. COPY FOR CLAUDE or DOWNLOAD .MD takes it with you, and **DOWNLOAD PROTECTED PAGE** makes a single password-protected HTML file of the list (encrypted on your Mac, opens in any browser) that you can send to other people.

Its **Next Up** tab opens on **Do next**: one ranked list of what to work on across every repo (PRs to merge, work to finish, tracker P0/P1 actions, branches that need a PR or a decision, planned steps), each with a copy-ready Claude Code prompt and an **OPEN SESSION** button that jumps back into the Claude Code session that made the branch. **Weekly review** is the Monday view: what shipped, what's waiting on you, what went quiet, what's next. My Repos and Portfolio show a **health grade** (A-F) per repo with a plain-English breakdown, and Stats can write a plain-English **"What we shipped"** paragraph per repo and for the whole range.

**Focus (top of Next Up).** "What deserves your time?" shows up to three things that fit the time you have (5, 20 or 60 minutes), one per project, plus the task you're on with a return card: why now, what you decided, what changed since you last acted, what's still unverified, and the next action. Your workload is counted in projects that need you (default limit 3, change it under Challenge settings); work with Claude and work waiting on someone else don't count. WORK ON THIS on any Do next row makes it a task with a short reference like `RD-7K4Q`. COPY HANDOFF copies an assignment for Claude Code on the web that asks Claude to put a report block in its draft PR; REFRESH REPORTS reads it back (status, tests, what's left, any decision needed). Only when you start a NEW project that takes you past your limit does Next Up offer alternatives, and START ANYWAY is always one click. Tasks, decisions and checkpoints live in `~/.repodoctor/continuity.json`; `/next/debug` shows what the selector saw, and `/next/pilot` (and a Friday panel on Weekly review) shows the pilot week's numbers.

**Phone snapshot.** Settings → Phone snapshot publishes a read-only copy of Do next, Weekly review, What changed (Week / Month / Quarter / YTD) and Portfolio to a free Netlify site, so you can read it on your phone. Your Mac encrypts it with a passphrase only you know before it leaves the computer; Netlify only ever stores scrambled text, and the phone's browser unlocks it. Setup takes two minutes: in Netlify, User settings → Applications → Personal access tokens → New access token (pick the longest expiration it offers); paste it into Settings → Phone snapshot with a passphrase (12+ characters, or click SUGGEST) and your app password; click SET UP & PUBLISH; scan the QR code in the card with your phone (or COPY LINK), type the passphrase and tick Remember on this device. PUBLISH TO PHONE on Weekly review refreshes it. Later changes keep your phone link unless you change the passphrase; leave the token blank to keep the saved one. If the site is ever deleted on Netlify, CREATE NEW SITE & PUBLISH rebuilds it with the saved settings.

**Hosted site (optional, on top of the Mac app).** Settings → Hosted site lets GitHub rebuild that same phone copy about every two hours, so it stays current with your Mac switched off. GitHub Actions runs this app headless from your `repodoctor2` repo (`.github/workflows/hosted-site.yml` → `hosted_build.py`), reads every repo, and publishes to the same Netlify link with the same passphrase. The phone copy (from GitHub or from PUBLISH NOW on the Mac) now also has **Left off** (your Claude Code sessions from the last 14 days, newest first, with AI recaps), **In flight**, **Projects** with a **Resume packet** for each project pushed in the last 60 days (up to 20: start-here prompt, open branches, recent sessions, tracker actions, planned steps, doc excerpts, COPY PACKET), and **Status** (when and how it was built, plus the build log with COPY FOR CLAUDE CODE). Your notes (tags and groups, trackers, AI summaries and recaps, excluded repos) sync from the Mac, encrypted, after each scan and publish. It's read-only; editing stays on the Mac. One-time setup: (1) set up the phone snapshot; (2) merge this feature into `main` on GitHub; (3) Settings → Hosted site, enter your app password, TURN ON; (4) on the page it opens, COPY KEY, open your `hosted-site` environment on GitHub from the link (RepoDoctor makes it so only `main` can read the key), Add environment secret, name it `REPODOCTOR_HOSTED`, paste, Add secret; (5) RUN NOW (it first checks GitHub has the key), then CHECK about five minutes later. The repo is public, so GitHub's run log shows only step names and counts; the detailed log is encrypted with your passphrase (VIEW BUILD LOG in the card, or Status on the phone). The GitHub job installs only exact, hash-checked packages from `requirements-hosted.txt`. If you change the phone snapshot's passphrase or site, RepoDoctor pauses GitHub's rebuilds until GitHub has the new key: SHOW SETUP KEY, replace the secret, RUN NOW. GitHub also pauses scheduled runs after 60 days without commits to the repo; CHECK tells you, and RUN NOW turns them back on.

It also includes a **Repo Selector** (tick repos, get three-sentence summaries, copy a clean sheet), and three screens for switching between projects: **In Flight** (every unmerged branch and open PR across all repos, with a ready-to-merge / finish / stale call on each, and one-click deletion of branches that are already merged), **Resume** (a one-page, one-paste context packet for any project, read live from GitHub with no AI cost), and **Components** (which repo holds which reusable infrastructure, so it can be extracted into shared components — see `COMPONENTIZATION_PLAN.md`).

Everything the app does is logged to `data/logs/app.log` (plus one JSON-lines event log per feature; the hosted site's Mac-side steps go to `data/logs/hosted.log`; Focus changes and refreshes go to `data/logs/continuity.log` and pilot timings to `data/logs/pilot.log`, never decision or checkpoint text). Settings → Debug log shows the tail with a COPY FOR CLAUDE CODE button; Settings → Hosted site → VIEW BUILD LOG shows GitHub's last build log, decrypted, with the same button.

## Run It Locally

Same command whether this is a brand-new computer or you've run it here a hundred times before.

### Windows

Press the **Windows key**, type `powershell`, press Enter, paste this, press Enter:

```powershell
Set-ExecutionPolicy RemoteSigned -Scope CurrentUser -Force
winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
winget install -e --id Git.Git --accept-source-agreements --accept-package-agreements
$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
cd ~
if (-not (Test-Path .\repodoctor2)) { git clone https://github.com/christreadaway/repodoctor2.git repodoctor2 }
cd .\repodoctor2
.\start.ps1
```

### Mac

Open **Terminal** (Cmd+Space → type `terminal` → Enter), paste this, press Enter:

```bash
xcode-select --install 2>/dev/null
cd ~
if [ ! -d "RepoDoctor2" ]; then git clone https://github.com/christreadaway/repodoctor2.git RepoDoctor2; fi
cd ~/RepoDoctor2
./start.command
```

Both open your browser to **http://127.0.0.1:5001** when ready. First run takes 2-5 minutes (installing Python/Git and dependencies); every run after that takes a few seconds. Press **Ctrl+C** in the terminal to stop the server.

**Something went wrong?** See [RUN_LOCAL.md](RUN_LOCAL.md) for troubleshooting, or the deeper setup guides: [SETUP_PC.md](SETUP_PC.md), [SETUP_MAC.md](SETUP_MAC.md), [GET_LATEST_PC.md](GET_LATEST_PC.md).

## Docs

- [PRODUCT_SPEC.md](PRODUCT_SPEC.md) — what this is and why
- [PROJECT_STATUS.md](PROJECT_STATUS.md) — current state, what's built
- [PROJECT_RULES.md](PROJECT_RULES.md) — engineering conventions
- [COMPONENTIZATION_PLAN.md](COMPONENTIZATION_PLAN.md) — how shared infrastructure gets extracted into reusable components
