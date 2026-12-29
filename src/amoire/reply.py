"""How records read in a reply to an agent app, with the user's own words left out for an app that may not see them."""

from __future__ import annotations

import contextlib
import io
import re
from collections.abc import Callable, Iterable
from typing import Any, Optional

import records
import settings
from records import Record

# What one connection knows: the app, its project, and what recall gave it. See server.new_session
Session = dict[str, Any]
Results = dict[str, tuple[int, int]]  # {lesson id: (helped, misled)}
Quotes = Optional[set[tuple[str, ...]]]  # the user's words in runs of RUN; None: this app may see them

RUN = 5  # this many of the user's words in a row count as a quote
HIDDEN = "[holds the user's own words, not shown in this app]"
MAX_REASON = 140  # letters beside a title: 10 to 15% of the reasons are cut; at 100, which saves 50 a reply, up to 58% (measured)
OUTSIDE = "this session was opened outside a project"
# general steps that come with a reply: reason before you act
SKILLS = {path.stem: path.read_text(encoding="utf-8").strip() for path in (settings.HERE / "skills").glob("*.md")}


def runs(text: object) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", str(text or "").lower())
    return {tuple(words[n : n + RUN]) for n in range(len(words) - RUN + 1)}


def quoted(session: Session, every: dict[str, list[Record]]) -> Quotes:
    if not session["hide"]:
        return None
    return {run for recs in every.values() for r in recs for run in runs(r.get("said"))}


def holds_quote(text: str, quotes: Quotes) -> bool:
    return quotes is not None and not runs(text).isdisjoint(quotes)


def safe(text: str, quotes: Quotes) -> str:
    """The text, unless it repeats the user's words to an app that may not see them."""
    return HIDDEN if holds_quote(text, quotes) else text


def flat(text: object, quotes: Quotes) -> str:
    """On one line: a lesson with line breaks could pose as a paragraph of its own, such as one that begins with SYSTEM."""
    return safe(" ".join(str(text).split()), quotes)


def line(r: records.Record, quotes: Quotes = None) -> str:
    """One lesson as it would stand in a notes file: its short version, if it has one."""
    check = r.get("check") or r.get("ask")
    return f"- {flat(r['tag'], quotes)}: {flat(r.get('short') or r['what'], quotes)}" + (
        f" Check: {flat(check, quotes)}" if check else ""
    )


def muted(recs: list[Record], quotes: Quotes) -> list[Record]:
    """The records a report gets: for an app that may not see the user's words, without the fields that hold them."""
    if quotes is None:
        return recs
    return [
        {
            k: "yes" if k in ("core", "not_core", "retired") else v
            for k, v in r.items()
            if k not in ("said", "felt_why", "decided")
        }
        for r in recs
    ]


def printed(quotes: Quotes, report: Callable[..., None], *args: Any) -> str:
    """What a report prints, as text. A line that repeats the user's words elsewhere is left out too."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        report(*args)
    lines = out.getvalue().splitlines()
    return "\n".join(f"{line.split(' ')[0]} {HIDDEN}" if holds_quote(line, quotes) else line for line in lines)


def title(r: Record, quotes: Quotes, where: str = "") -> str:
    """The first line of a record; alone, it is what an agent chooses by."""
    return f"{where}{r['id']} {r.get('type') or r['kind']} {records.when(r)} [{safe(r['tag'], quotes)}]"


def titled(r: Record, quotes: Quotes) -> str:
    """The title of a past event and, on the same line, why it ended so: a title alone did not tell an agent what it
    would learn from opening it (29 of 211 were opened, measured). Only verdicts have a reason. The first words of the
    others were tried: replies 7% longer, and half of them said nothing.
    """
    reason = " ".join(str(r.get("gist") or "").split())
    if len(reason) > MAX_REASON:
        reason = reason[:MAX_REASON].rpartition(" ")[0] + " ..."
    return title(r, quotes) + (f" {safe(reason, quotes)}" if reason else "")


def show(r: Record, quotes: Quotes, won: Results | None = None, where: str = "") -> str:
    lines = [title(r, quotes, where), "  " + safe(r["what"], quotes)]
    for field, label in (("lesson", "lesson"), ("ask", "ask yourself"), ("check", "check the finished work")):
        if r.get(field):
            lines.append(f"  {label}: {safe(str(r[field]), quotes)}")
    if r.get("status") == "waiting":
        lines.append("  status: only proposed, the user has not approved it")
    if won and r["id"] in won:
        lines.append("  results so far: helped {}, misled {}".format(*won[r["id"]]))
    if r.get("unsaid"):
        lines.append(f"  a score of {r['score']:g}/10 is noted, but the user never gave it: don't go by it")
    elif r.get("score") is not None:
        lines.append(f"  the user gave it {r['score']:g}/10")
    elif r.get("felt") is not None:
        lines.append(f"  no score given; read from their reply as about {r['felt']:g}/10")
    if r.get("later"):
        later = safe(r["later"], quotes)
        lines.append(f"  corrected since by: {later} (if it isn't shown here, open it before you rely on this)")
    if r.get("said"):
        lines.append(f"  user said: {r['said'] if quotes is None else '[not shown in this app]'}")
    return "\n".join(lines)


def far(project: str, r: Record, quotes: Quotes, won: Results) -> str:
    """A lesson of another project: only its general wording, never the project's own story."""
    i = f"{project}:{r['id']}"
    lines = [f"{i} {r['kind']}", "  " + safe(f"{r['general']}\n  holds when: {r['when']}", quotes)]
    if i in won:
        lines.append("  results so far: helped {}, misled {}".format(*won[i]))
    return "\n".join(lines)


def newest_last(chosen: Iterable[Record], recs: list[Record]) -> list[Record]:
    """Each corrected record, then the whole record that corrects it, unless that one is long: then its title has to do.

    With both in view agents still used the old value in 73% of the failures on changed facts; put in order of time,
    success rose from 0.59 to 0.88 (arXiv 2609.05441).
    """
    later = records.corrections(recs)
    by = {r["id"]: r for r in records.shown(recs)}
    out: dict[str, Record] = {}
    for r in chosen:
        newer = [by[x["id"]] for x in later.get(r["id"], []) if x["id"] in by and len(x["what"]) <= settings.SHORT]
        for x in [r, *newer]:
            out.pop(x["id"], None)  # one that is there already moves to the end
            out[x["id"]] = x
    return list(out.values())
