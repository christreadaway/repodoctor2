"""
Resume — a context-switch packet for ONE project.

The owner works across many campaigns and wants to switch between them
without having to remember where each one was. This module composes, on
demand and with zero AI cost, everything RepoDoctor already knows about one
repo into a single page + a paste-ready Markdown document for a new Claude
Code or Claude chat session:

  1. Project facts (category, groups, stage, last push, languages, docs).
  2. What it is — the cached AI summary / brief / blurb if one exists.
  3. Work in flight — this repo's unmerged branches and open PRs (live).
  4. Recent sessions — the last RECENT_DAYS of Claude Code activity (live).
  5. Where the docs say we are — the head of PROJECT_STATUS.md and the most
     recent SESSION_NOTES.md entry, pulled straight from the default branch.
  6. Open tracker actions (P0 first) and planned next steps.
  7. A suggested first prompt to paste into Claude Code, next to an
     OPEN SESSION link back into the most relevant existing Claude Code
     session (primary_session) when a commit or PR names one.

Every packet build is logged to data/logs/resume.log.
"""

from __future__ import annotations

import datetime
import logging
import re

import github_client as gh
import inflight
import sessions
from briefing import open_tracker_actions, last_push_ts, format_bytes

logger = logging.getLogger(__name__)

RECENT_DAYS = 14
STATUS_HEAD_CHARS = 3500
NOTES_ENTRY_CHARS = 3500
DOC_FETCH_CHARS = 60_000

_H2_RE = re.compile(r"^## ", re.MULTILINE)


def recent_window() -> sessions.Window:
    now = sessions._local_now()
    start = sessions._start_of_local_day(now) - datetime.timedelta(days=RECENT_DAYS - 1)
    return sessions.Window(start, now, f"the last {RECENT_DAYS} days",
                           f"last{RECENT_DAYS}", f"last{RECENT_DAYS}")


def status_head(text: str, max_chars: int = STATUS_HEAD_CHARS) -> str:
    """The top of PROJECT_STATUS.md — the snapshot — cut at a section boundary
    when possible so the excerpt doesn't end mid-sentence."""
    text = (text or "").strip()
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars]
    boundary = cut.rfind("\n## ")
    if boundary > max_chars // 3:
        cut = cut[:boundary]
    return cut.rstrip() + "\n\n… (truncated — read the full file in the repo)"


def latest_notes_entry(text: str, max_chars: int = NOTES_ENTRY_CHARS) -> str:
    """The most recent entry of SESSION_NOTES.md. Entries are '## ' sections,
    newest first by project convention; take the first one after any preamble."""
    text = (text or "").strip()
    if not text:
        return ""
    starts = [m.start() for m in _H2_RE.finditer(text)]
    if not starts:
        return status_head(text, max_chars)
    first = starts[0]
    end = starts[1] if len(starts) > 1 else len(text)
    entry = text[first:end].strip()
    if len(entry) > max_chars:
        entry = entry[:max_chars].rstrip() + "\n\n… (truncated — read the full entry in the repo)"
    return entry


def _repo_groups(repo_name: str, groups: dict, categories: dict) -> list[str]:
    cat = categories.get(repo_name)
    return [g for g, members in (groups or {}).items()
            if repo_name in members and g != cat]


def build_packet(client, repo: dict, *, summary: dict | None, brief: dict | None,
                 blurb: dict | None, tracker: dict | None, groups: dict,
                 categories: dict, history: dict | None = None,
                 inflight_items: list[dict] | None = None,
                 recent_sessions: list[dict] | None = None,
                 recent_label: str = "",
                 inflight_failed: bool = False, sessions_failed: bool = False) -> dict:
    """Gather everything for one repo. GitHub failures in any one section are
    logged and leave that section empty rather than failing the packet.

    inflight_items / recent_sessions: this repo's rows when the caller has
    already read them (the hosted site reads every repo's branches and
    sessions once, then builds many packets); None means read them here.
    recent_sessions must come from recent_window() so the label is true."""
    owner, name = repo["owner"], repo["name"]
    ref = repo.get("default_branch", "main")
    full_name = f"{owner}/{name}"

    packet = {
        "repo": repo,
        "full_name": full_name,
        "category": categories.get(name),
        "groups": _repo_groups(name, groups, categories),
        "last_push": last_push_ts(repo),
        "size": format_bytes(repo.get("code_size_bytes") or 0),
        "languages": [k for k, _ in sorted((repo.get("languages") or {}).items(),
                                           key=lambda kv: kv[1], reverse=True)[:4]],
        "docs_present": [k for k, v in (repo.get("required_files") or {}).items() if v],
        "docs_missing": [k for k, v in (repo.get("required_files") or {}).items() if not v],
        "summary": summary or None,
        "brief": brief or None,
        "blurb": (blurb or {}).get("summary") or "",
        "tracker_actions": open_tracker_actions(tracker)[:8],
        "planned_steps": ((summary or {}).get("next_steps") or [])[:6],
        "inflight": [],
        "recent_sessions": [],
        "status_excerpt": "",
        "notes_excerpt": "",
        "errors": [],
        "inflight_failed": False,
        "sessions_failed": False,
        "docs_failed": False,
        "history": (history or {}).get(full_name) or {},
        "built_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }

    if inflight_items is not None:
        packet["inflight"] = list(inflight_items)
        if inflight_failed:
            packet["inflight_failed"] = True
            packet["errors"].append("Open branches unavailable: GitHub couldn't be read for this repo.")
    else:
        try:
            packet["inflight"] = inflight.gather_repo_inflight(client, repo)
        except gh.GitHubAuthError:
            raise
        except Exception as e:  # noqa: BLE001
            logger.warning("resume: inflight failed for %s: %s", full_name, e)
            packet["errors"].append(f"Open branches unavailable: {e}")
            packet["inflight_failed"] = True

    if recent_sessions is not None:
        packet["recent_sessions"] = list(recent_sessions)[:8]
        packet["recent_label"] = recent_label or recent_window().label
        if sessions_failed:
            packet["sessions_failed"] = True
            packet["errors"].append("Recent sessions unavailable: GitHub couldn't be read for this repo.")
    else:
        try:
            window = recent_window()
            failed: list[str] = []
            packet["recent_sessions"] = sessions.gather_sessions(client, [repo], window,
                                                                 failures=failed)[:8]
            packet["recent_label"] = window.label
            if failed:
                packet["sessions_failed"] = True
                packet["errors"].append("Recent sessions unavailable: GitHub couldn't be read for this repo.")
        except gh.GitHubAuthError:
            raise
        except Exception as e:  # noqa: BLE001
            logger.warning("resume: sessions failed for %s: %s", full_name, e)
            packet["errors"].append(f"Recent sessions unavailable: {e}")
            packet["sessions_failed"] = True

    try:
        # README whenever there's no status AND no notes to show — a repo
        # with only CLAUDE.md + README (common) still gets an excerpt.
        fetched = gh.fetch_repo_docs(client, owner, name, ref=ref,
                                     max_chars=DOC_FETCH_CHARS, include_readme="always")
        docs = fetched["docs"]
        packet["status_excerpt"] = status_head(docs.get("project_status", ""))
        packet["notes_excerpt"] = latest_notes_entry(docs.get("session_notes", ""))
        if not packet["status_excerpt"] and not packet["notes_excerpt"] and fetched.get("readme"):
            packet["status_excerpt"] = status_head(fetched["readme"])
            packet["status_source"] = "README"
        else:
            packet["status_source"] = "PROJECT_STATUS.md"
    except gh.GitHubAuthError:
        raise
    except Exception as e:  # noqa: BLE001
        logger.warning("resume: docs failed for %s: %s", full_name, e)
        packet["errors"].append(f"Docs unavailable: {e}")
        packet["docs_failed"] = True

    packet.update(primary_session(packet))
    packet["first_prompt"] = suggest_first_prompt(packet)
    return packet


def primary_session(packet: dict) -> dict:
    """The one Claude Code session to offer at the top of the packet.

    Same priority as suggest_first_prompt, so the OPEN SESSION button and the
    first prompt point at the same work whenever that work has a link:
    unfinished branches (finish / needs PR) first, then PRs ready to merge,
    then the newest recent session, then any other open branch (stale,
    unknown, merged). Returns session_url / session_branch / session_topic,
    all "" when nothing in the packet carries a link."""
    inflight_items = packet.get("inflight") or []
    candidates = (
        [i for i in inflight_items if i.get("kind") in ("finish", "continue")]
        + [i for i in inflight_items if i.get("kind") == "merge"]
        + list(packet.get("recent_sessions") or [])
        + [i for i in inflight_items if i.get("kind") not in ("finish", "continue", "merge")]
    )
    for c in candidates:
        url = sessions.safe_session_url(c.get("session_url"))
        if url:
            return {"session_url": url, "session_branch": c.get("branch", ""),
                    "session_topic": c.get("topic", "")}
    return {"session_url": "", "session_branch": "", "session_topic": ""}


def suggest_first_prompt(packet: dict) -> str:
    """A concrete opening line for Claude Code, picked from the most pressing
    fact in the packet. Deterministic so it is predictable."""
    name = packet["repo"]["name"]
    for i in packet.get("inflight", []):
        if i["kind"] in ("finish", "continue"):
            # A draft PR already exists: finishing means marking it ready.
            close = (f"then mark PR #{i['pr']['number']} ready for review"
                     if i.get("pr") else "and open a PR")
            url = sessions.safe_session_url(i.get("session_url"))
            # Names the session that started the branch, so the owner can
            # reopen it instead of starting fresh (and Claude knows its origin).
            origin = f" The branch came from Claude Code session {url}." if url else ""
            return (f"Pick up the `{i['branch']}` branch in {name} ({i['topic']}). "
                    f"Read PROJECT_STATUS.md and the latest SESSION_NOTES.md entry, "
                    f"check the diff against {i['base']}, finish the work, {close}.{origin}")
    merges = [i for i in packet.get("inflight", []) if i["kind"] == "merge"]
    if merges:
        prs = ", ".join(f"PR #{i['pr']['number']}" for i in merges if i.get("pr"))
        return (f"In {name}, {prs} {'is' if len(merges) == 1 else 'are'} ready to merge. "
                f"I'll merge on GitHub myself. Then start the next item from "
                f"PROJECT_STATUS.md's next steps and tell me what you chose.")
    for a in packet.get("tracker_actions", []):
        if a.get("priority") in ("P0", "P1"):
            return (f"In {name}, start tracker action {a['id']} ({a['priority']}): {a['title']}. "
                    f"Read PROJECT_STATUS.md and the latest SESSION_NOTES.md entry first.")
    if packet.get("planned_steps"):
        return (f"In {name}, read PROJECT_STATUS.md and the latest SESSION_NOTES.md entry, "
                f"then start this next step: {packet['planned_steps'][0]}")
    return (f"In {name}, read PROJECT_STATUS.md and the latest SESSION_NOTES.md entry, "
            f"summarize where we are in five sentences, and propose the next three steps.")


def compose_markdown(packet: dict, owner_login: str = "") -> str:
    repo = packet["repo"]
    name = repo["name"]
    lines = [
        f"# Resume: {name}",
        "",
        f"> Context-switch packet built by RepoDoctor on {sessions._local_time_label(packet['built_at'])}. "
        f"Hand this to Claude Code (or a Claude chat) to pick this project back up.",
        "",
    ]
    facts = [f"Repo: {repo.get('html_url') or packet['full_name']}"]
    primary_url = sessions.safe_session_url(packet.get("session_url"))
    if primary_url:
        on = f" (branch `{packet['session_branch']}`)" if packet.get("session_branch") else ""
        facts.append(f"Claude Code session to reopen: {primary_url}{on}")
    if packet.get("category"):
        facts.append(f"Category: {packet['category']}")
    if packet.get("groups"):
        facts.append("Groups: " + ", ".join(packet["groups"]))
    if packet.get("last_push"):
        facts.append(f"Last push: {packet['last_push'][:10]}")
    if packet.get("languages"):
        facts.append("Languages: " + ", ".join(packet["languages"]))
    brief = packet.get("brief") or {}
    if brief.get("stage"):
        facts.append(f"Stage: {brief['stage']}")
    if packet.get("docs_missing"):
        facts.append("Missing docs: " + ", ".join(packet["docs_missing"]))
    lines += [f"- {f}" for f in facts] + [""]

    what = brief.get("what_it_is") or (packet.get("summary") or {}).get("what_it_does") or packet.get("blurb")
    if what:
        lines += ["## What it is", "", what.strip(), ""]
    if brief.get("where_we_are"):
        lines += ["## Where we are (AI brief)", "", brief["where_we_are"].strip(), ""]

    lines += ["## Work in flight", ""]
    if packet["inflight"]:
        for i in packet["inflight"]:
            pr = i.get("pr")
            pr_bit = f" · PR #{pr['number']}{' (draft)' if pr.get('draft') else ''}" if pr else ""
            age = f" · {i['age_days']}d old" if i.get("age_days") is not None else ""
            url = sessions.safe_session_url(i.get("session_url"))
            sess = f" Session: {url}" if url else ""
            lines.append(f"- **{i['label']}** `{i['branch']}` — {i['topic']}{pr_bit}{age}. {i['text']}{sess}")
    else:
        lines.append("- Couldn't read this repo's branches from GitHub (see Gaps)."
                     if packet.get("inflight_failed") else
                     "- Nothing unmerged — every branch is in the default branch.")
    lines.append("")

    lines += [f"## Recent sessions ({packet.get('recent_label', f'last {RECENT_DAYS} days')})", ""]
    if packet["recent_sessions"]:
        for s in packet["recent_sessions"]:
            pr = s.get("pr")
            pr_bit = f" · PR #{pr['number']} ({'merged' if pr.get('merged') else pr.get('state')})" if pr else ""
            url = sessions.safe_session_url(s.get("session_url"))
            sess = f" · session: {url}" if url else ""
            lines.append(f"- `{s['branch']}` — {s['topic']}{pr_bit} · {s['commit_count']} commit(s) · {s['next_label']}{sess}")
            for c in s.get("commits", [])[:3]:
                lines.append(f"    - {c['summary']}")
    else:
        lines.append("- Couldn't read recent sessions from GitHub (see Gaps)."
                     if packet.get("sessions_failed") else
                     "- No Claude Code activity in this window.")
    lines.append("")

    if packet["tracker_actions"]:
        lines += ["## Open tracker actions", ""]
        for a in packet["tracker_actions"]:
            note = f" — {a['status_note']}" if a.get("status_note") else ""
            lines.append(f"- [{a['priority']}] {a['id']} {a['title']} ({a['status']}){note}")
        lines.append("")
    if packet["planned_steps"]:
        lines += ["## Planned next steps (from the project summary)", ""]
        lines += [f"- {s}" for s in packet["planned_steps"]] + [""]

    if packet["status_excerpt"]:
        lines += [f"## {packet.get('status_source', 'PROJECT_STATUS.md')} (top)", "", packet["status_excerpt"], ""]
    if packet["notes_excerpt"]:
        lines += ["## SESSION_NOTES.md (latest entry)", "", packet["notes_excerpt"], ""]
    if packet["errors"]:
        lines += ["## Gaps in this packet", ""] + [f"- {e}" for e in packet["errors"]] + [""]

    lines += ["## Suggested first prompt for Claude Code", "", "```", packet["first_prompt"], "```", ""]
    return "\n".join(lines)
