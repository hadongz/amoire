"""The log of choices: what agents asked before a costly step, which verdict judged the work that followed, and what the user
said of the choice itself. It outlives a session, for the verdict often comes in a later one. Lines are only ever added; of two about the same choice the last one counts.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
from typing import Any

import records
import settings
from records import Record
from reply import Quotes, Session, safe

Choice = dict[str, Any]

RECENT = 14  # days a choice is still asked about; a guess: the longest wait for a verdict so far was two hours
MAX_OPEN = 3  # of those, the newest
# hours a choice of another session is asked about at a verdict; a guess with margin: of 22 linked verdicts the latest came
# 6.1 hours after its choice (measured)
ASK_WITHIN = 24
CLOSED = "none"  # in place of a verdict: the user closed the choice without one
PAGE = "app"  # the client name of the dashboard
# what an agent did after it asked, and how a reply and the page say it
TOOK = {"planned": "as planned", "instead": "the other way", "mix": "a mix of both"}
WAS = ("good", "bad")  # the user's own judgement of a choice; without one it is not judged, whatever the work's mark
SIGNALS = ("hook", "correction", "feedback", "remember")
CUT = 160  # letters of one in a reply: enough to tell it from the others


def noted(session: Session, what: str, **more: Any) -> None:
    """One line, so that the user can see whether agents ask at all. It must never stand in the way of a reply."""
    if not session["project"]:
        return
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
        with open(path, "a", encoding="utf-8") as log:
            log.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass  # the reply matters more than the log


def read() -> tuple[list[Choice], dict[str, dict[str, Any]]]:
    """Every choice, oldest first, and {session: how often it asked}. The id of a choice is its place among those of
    its project, so the lines from before there were ids have one too.
    """
    try:
        text = settings.choices().read_text(encoding="utf-8")
    except OSError:
        text = ""
    asked: list[Choice] = []
    sessions: dict[str, dict[str, Any]] = {}
    for line in text.splitlines():
        try:
            entry = json.loads(line)
            session, project, what = entry["session"], entry["project"], entry["what"]
        except (ValueError, KeyError, TypeError):
            continue  # a line cut off by a kill
        if what in ("hook", "tool", "correction"):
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
                    "id": f"c{len(mine) + 1:03d}",
                    "session": session,
                    "project": project,
                    "verdict": None,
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
                    choice["took"] = entry.get("took") or choice["took"]
        elif what == "rated":
            for choice in mine:
                if choice["id"] in (entry.get("choices") or []):
                    choice.update({field: entry.get(field) for field in ("was", "why", "by")})
    return asked, sessions


def unreadable() -> str:
    """Why the log can't be read, or nothing; no log yet is no fault. read() goes on without it, so that no save fails
    on it, but whoever shows what was judged has to say that it is missing.
    """
    try:
        settings.choices().read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""
    except OSError as error:
        return (
            f"the log of choices can't be read, so what the user said of them is missing here: {error}. Tell the user"
        )
    return ""


def mark(r: Record) -> str:
    """Changes when what a lesson says or asks does."""
    said = "\n".join(str(r.get(field) or "") for field in ("tag", "short", "what", "check", "ask"))
    return hashlib.sha256(said.encode()).hexdigest()[:8]


def given(session: str | None, project: str | None) -> dict[str, Any]:
    """What a hook last gave this chat of the app within the hour: lessons, {id: mark}, and left, those that did not
    fit. Later they may be far back or gone: since is when the first of them came.
    """
    if not session:
        return {}
    try:
        lines = settings.choices().read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    oldest = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=1)).isoformat(timespec="seconds")
    for line in reversed(lines):
        try:
            entry = json.loads(line)
            if entry["at"] < oldest:
                return {}
            if (entry["what"], entry["session"], entry["project"]) == ("hook", session, project):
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
        lines = settings.choices().read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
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


def still_open(project: str | None, hours: float = RECENT * 24) -> list[Choice]:
    """The newest choices of a project that no verdict has judged, newest first."""
    since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=hours)).isoformat()
    waiting = [
        choice
        for choice in read()[0]
        if choice["project"] == project and not choice["verdict"] and str(choice["at"]) >= since
    ]
    return waiting[::-1][:MAX_OPEN]


def rate(project: str, i: str, was: str) -> None:
    """Notes the user's click on the page: a choice was good or bad, or "" to take that back. It is about the choice
    alone, so the verdict on the work stays as it is. Raises ValueError if there is no such choice.
    """
    if was not in (*WAS, ""):
        raise ValueError(f"a choice was {' or '.join(WAS)}")
    if not any((c["project"], c["id"]) == (project, i) for c in read()[0]):
        raise ValueError(f"no choice {i} in {project}")
    noted({"project": project, "client": PAGE, "log": PAGE}, "rated", choices=[i], was=was or None)
    if not any((c["project"], c["id"], c["was"]) == (project, i, was or None) for c in read()[0]):
        raise ValueError(f"it could not be written to {settings.choices()}")


def by_verdict(project: str | None) -> dict[str, list[Choice]]:
    """{verdict id: the choices whose work it judged}. A choice nobody judged the work of yet stands under the record
    that holds the user's words about it.
    """
    out: dict[str, list[Choice]] = {}
    for choice in read()[0]:
        verdict = choice["by"] if choice["verdict"] in (None, CLOSED) else choice["verdict"]
        if choice["project"] == project and verdict:
            out.setdefault(verdict, []).append(choice)
    return out


def line(choice: Choice, quotes: Quotes) -> str:
    text = " ".join(str(choice["choosing"]).split())
    short = text if len(text) <= CUT else text[:CUT].rsplit(" ", 1)[0] + " ..."
    return f"{choice['id']} {str(choice['at'])[:10]}: {safe(short, quotes)}"
