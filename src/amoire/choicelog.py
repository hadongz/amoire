"""The log of choices: what agents asked before a costly step, which verdict judged the work that followed, and what the user
said of the choice itself. It outlives a session, for the verdict often comes in a later one. Lines are only ever added; of two about the same choice the last one counts.
"""

from __future__ import annotations

import datetime
import fcntl
import hashlib
import json
import os
from typing import Any

import records
import settings
from records import Record
from reply import Quotes, Session, safe

Choice = dict[str, Any]

MAX_OPEN = 3  # of those, the newest
# hours a choice waits for a verdict, then it closes by itself; a guess with margin: of 22 linked verdicts the latest came
# 6.1 hours after its choice (measured). Nothing is linked by itself: the next verdict in time was the wrong one for 4 of 15
WAITS = 24
CLOSED = "none"  # in place of a verdict: the choice was closed without one, by the user or by time
PAGE = "app"  # the client name of the dashboard
# what an agent did after it asked, and how a reply and the page say it
TOOK = {"planned": "as planned", "instead": "the other way", "mix": "a mix of both"}
WAS = ("good", "bad")  # the user's own judgement of a choice; without one it is not judged, whatever the work's mark
SIGNALS = ("hook", "correction", "feedback", "remember")
COMPACTED = "compacted"  # the chat was shortened, so what a hook gave it is gone
COPIES = 30  # days of which a copy of the log is kept; a guess
CUT = 160  # letters of one in a reply: enough to tell it from the others


def lines() -> list[str]:
    """The log line by line. A letter that a kill cut in half costs its own line and not the rest. Only at \\n:
    splitlines() also splits at U+2028, which can stand in what an agent wrote.
    """
    return settings.choices().read_text(encoding="utf-8", errors="replace").split("\n")


def number(i: str) -> int:
    return int(i[1:]) if i[1:].isdigit() else 0


def next_id(mine: list[Choice]) -> str:
    """mine: the choices of one project. Not their count: after a lost line that would name an older choice again."""
    return f"c{max((number(choice['id']) for choice in mine), default=0) + 1:03d}"


def back_up(text: bytes) -> None:
    """The log as it was before the first change of the day."""
    folder = settings.BACKUP / "choices"  # a folder of its own: a project can be called choices too
    today = folder / f"{datetime.date.today()}.jsonl"
    if not text or today.exists():
        return
    folder.mkdir(parents=True, exist_ok=True)
    unfinished = today.with_suffix(".tmp")
    unfinished.write_bytes(text)
    unfinished.replace(today)
    for old in sorted(folder.glob("*.jsonl"))[:-COPIES]:
        old.unlink()


def noted(session: Session, what: str, **more: Any) -> Choice:
    """One line, so that the user can see whether agents ask at all. It must never stand in the way of a reply, so a
    line that could not be written is no error: what comes back is then empty.
    """
    if not session["project"]:
        return {}
    session.setdefault("log", os.urandom(6).hex())
    for field in ("choosing", "instead", "why"):  # an agent's own words, and the only free text kept here
        if field in more:
            more[field] = records.safe(more[field])
    entry = {
        "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "session": session["log"],
        "project": session["project"],
        "client": session["client"],
        "what": what,
        **more,
    }
    path = settings.choices()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "ab+") as log:
            fcntl.flock(log, fcntl.LOCK_EX)  # two sessions that ask at once must not get the same id
            log.seek(0)
            before = log.read()
            try:
                back_up(before)
            except OSError:
                pass  # the line itself matters more than the copy
            if what == "choice":
                entry["id"] = next_id([choice for choice in read()[0] if choice["project"] == session["project"]])
            start = "" if not before or before.endswith(b"\n") else "\n"  # the last line was cut off by a kill
            log.write((start + json.dumps(entry, ensure_ascii=False) + "\n").encode("utf-8", "replace"))
    except OSError:
        return {}  # the reply matters more than the log
    return entry


def read() -> tuple[list[Choice], dict[str, dict[str, Any]]]:
    """Every choice, oldest first, and {session: how often it asked}. A line from before ids were written gets
    its place among those of its project.
    """
    try:
        every = lines()
    except OSError:
        every = []
    asked: list[Choice] = []
    sessions: dict[str, dict[str, Any]] = {}
    for line in every:
        try:
            entry = json.loads(line)
            session, project, what = entry["session"], entry["project"], entry["what"]
        except (ValueError, KeyError, TypeError):
            continue  # a line cut off by a kill
        if what in ("hook", "tool", "correction", COMPACTED):
            continue  # telemetry lines are not MCP sessions and must not inflate the denominator
        if entry.get("client") != PAGE:  # a link made on the page is no session of an agent
            sessions.setdefault(session, {"project": project, "at": entry.get("at"), "asked": 0, "recall": False})
        mine = [choice for choice in asked if choice["project"] == project]
        if what in ("session", "recall"):
            sessions[session]["recall"] = True
        if what == "choice":
            sessions[session]["asked"] += 1
            asked.append(
                {
                    "id": entry.get("id") or next_id(mine),
                    "session": session,
                    "project": project,
                    "verdict": None,
                    "verdicts": [],  # all of them: work is judged in rounds, and the first says most about the choice
                    "guessed": False,  # whether the last one came from an older line that names no choice
                    **dict.fromkeys(("took", "was", "why", "by")),
                    **{field: entry.get(field) for field in ("at", "client", "choosing", "instead")},
                    "shown": entry.get("shown") or [],
                }
            )
        elif what == "judged":
            named = entry.get("choices")  # older lines don't name any: they closed all their session had open
            for choice in mine:
                if choice["id"] in named if named else choice["session"] == session and not choice["verdict"]:
                    choice["verdict"] = entry.get("verdict")
                    if named and choice["guessed"]:
                        choice["verdicts"].clear()
                    choice["guessed"] = not named
                    if choice["verdict"] not in (None, CLOSED, *choice["verdicts"]):
                        choice["verdicts"].append(choice["verdict"])
                    choice["took"] = entry.get("took") or choice["took"]
        elif what == "rated":
            for choice in mine:
                if choice["id"] in (entry.get("choices") or []):
                    choice.update({field: entry.get(field) for field in ("was", "why", "by")})
    since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=WAITS)).isoformat()
    for choice in asked:
        if not choice["verdict"] and str(choice["at"]) < since:
            choice["verdict"] = CLOSED  # not written down: a later verdict that names it still counts
    return asked, sessions


def unreadable() -> str:
    """Why the log can't be read, or nothing; no log yet is no fault. read() goes on without it, so that no save fails
    on it, but whoever shows what was judged has to say that it is missing.
    """
    try:
        lines()
    except FileNotFoundError:
        return ""
    except OSError as error:
        return (
            f"the log of choices can't be read, so what the user said of them is missing here: {error}. Tell the user"
        )
    return ""


def mark(r: Record) -> str:
    """Changes when what a lesson says or asks does, or when something corrects it."""
    said = "\n".join(str(r.get(field) or "") for field in ("tag", "short", "what", "check", "ask"))
    if r.get("later"):
        said += f"\n{r['later']}"
    return hashlib.sha256(said.encode()).hexdigest()[:8]


def given(session: str | None, project: str | None) -> dict[str, Any]:
    """What a hook last gave this chat of the app within the hour: lessons, {id: mark}, and left, those that did not
    fit. Later they may be far back or gone: since is when the first of them came.
    """
    if not session:
        return {}
    try:
        every = lines()
    except OSError:
        return {}
    oldest = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=1)).isoformat(timespec="seconds")
    for line in reversed(every):
        try:
            entry = json.loads(line)
            if entry["at"] < oldest:
                return {}
            if (entry["session"], entry["project"]) != (session, project):
                continue
            if entry["what"] == COMPACTED:
                return {}
            if entry["what"] == "hook":
                entry.setdefault("since", entry["at"])
                return entry if isinstance(entry.get("lessons"), dict) and entry["since"] >= oldest else {}
        except (ValueError, KeyError, TypeError):
            continue  # a line cut off by a kill
    return {}


def from_hook(project: str | None) -> dict[str, str]:
    """{lesson id: mark} that the hook gave the chat this server belongs to. Only Claude Code tells its servers which
    chat that is; elsewhere it is empty, and recall sends the lessons itself.
    """
    return given(os.environ.get("CLAUDE_CODE_SESSION_ID"), project).get("lessons", {})


def signals() -> dict[str, dict[str, int]]:
    """{project: how often a hook added lessons, a prompt looked like a correction, and each saving tool was called}."""
    out: dict[str, dict[str, int]] = {}
    try:
        every = lines()
    except OSError:
        return out
    for line in every:
        try:
            entry = json.loads(line)
            what, project = entry["what"], entry["project"]
        except (ValueError, KeyError, TypeError):
            continue  # a line cut off by a kill
        name = entry.get("name") if what == "tool" else what
        if name in SIGNALS:
            counts = out.setdefault(project, dict.fromkeys(SIGNALS, 0))
            counts[name] += 1
    return out


def still_open(project: str | None) -> list[Choice]:
    """The newest choices of a project that still wait for a verdict, newest first."""
    waiting = [choice for choice in read()[0] if choice["project"] == project and not choice["verdict"]]
    return waiting[::-1][:MAX_OPEN]


def holds(project: str | None, ids: list[str], **fields: Any) -> bool:
    """Whether the log says this of each of these choices: a line that could not be written is not noticed otherwise."""
    kept = {c["id"] for c in read()[0] if c["project"] == project and fields.items() <= c.items()}
    return kept.issuperset(ids)


def rate(project: str, i: str, was: str) -> None:
    """Notes the user's click on the page: a choice was good or bad, or "" to take that back. It is about the choice
    alone, so the verdict on the work stays as it is. Raises ValueError if there is no such choice.
    """
    if was not in (*WAS, ""):
        raise ValueError(f"a choice was {' or '.join(WAS)}")
    if not any((c["project"], c["id"]) == (project, i) for c in read()[0]):
        raise ValueError(f"no choice {i} in {project}")
    noted({"project": project, "client": PAGE, "log": PAGE}, "rated", choices=[i], was=was or None)
    if not holds(project, [i], was=was or None):
        raise ValueError(f"it could not be written to {settings.choices()}")


def by_verdict(project: str | None) -> dict[str, list[Choice]]:
    """{verdict id: the choices whose work it judged}. A choice nobody judged the work of yet stands under the record
    that holds the user's words about it.
    """
    out: dict[str, list[Choice]] = {}
    for choice in read()[0]:
        for verdict in choice["verdicts"] or [choice["by"]]:
            if choice["project"] == project and verdict:
                out.setdefault(verdict, []).append(choice)
    return out


def line(choice: Choice, quotes: Quotes) -> str:
    text = " ".join(str(choice["choosing"]).split())
    short = text if len(text) <= CUT else text[:CUT].rsplit(" ", 1)[0] + " ..."
    return f"{choice['id']} {str(choice['at'])[:10]}: {safe(short, quotes)}"
