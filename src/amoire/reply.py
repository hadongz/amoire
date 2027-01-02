"""How records read in a reply to an agent app, with the user's own words left out for an app that may not see them."""

from __future__ import annotations

import contextlib
import io
import re
from collections.abc import Callable, Iterable
from typing import Any, Optional

import records
import settings
import worth
from records import Record

# What one connection knows: the app, its project, and what recall gave it. See server.new_session
Session = dict[str, Any]
Results = dict[str, tuple[int, int]]  # {lesson id: (helped, misled)}
Quotes = Optional[set[tuple[str, ...]]]  # the user's words in runs of RUN; None: this app may see them

RUN = 5  # this many of the user's words in a row count as a quote
HIDDEN = "[holds the user's own words, not shown in this app]"
MAX_PAGE = 600  # letters of a long record when several are opened at once; a guess: half a screen. Alone it comes whole
MAX_PAGE_CASES = 3  # past cases on the page of a lesson; a guess. With all of them it had 22 lines of links
MAX_WORDS = 300  # letters of the reason, and of the user's words, for each of those
PAGE_FIELDS = (  # what a page adds to what every reply shows; the last ones only older records have
    ("gist", "why it ended so"),
    ("chose", "done"),
    ("why", "why"),
    ("retired", "retired"),
    ("test", "test"),
    ("fails", "fails"),
    ("guess", "guess"),
    ("decided", "decided"),
)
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


def with_title(r: Record, quotes: Quotes) -> str:
    """For a line the agent has to pass on: the user knows no ids, and an agent told by the hook has seen only titles."""
    return f"{r['id']} [{safe(r['tag'], quotes)}]"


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
    return "\n".join([title(r, quotes, where), *body(r, quotes, won)])


def body(r: Record, quotes: Quotes, won: Results | None = None) -> list[str]:
    lines = ["  " + safe(r["what"], quotes)]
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
    return lines


def cut(text: object, most: int) -> str:
    """On one line, and when it is longer than that, up to the last whole word."""
    line = " ".join(str(text or "").split())
    return line if len(line) <= most else line[:most].rpartition(" ")[0] + " ..."


def page(r: Record, raw: list[Record], quotes: Quotes, alone: bool = True) -> str:
    """A record opened by its id: what to do, what the user said, and what belongs with it. Without dates and without
    a list of every link: the user, shown that page, would not have followed it. `amoire get` still prints it all.
    """
    recs = records.shown(raw)  # these no longer say what they replaced
    by = {x["id"]: x for x in recs}
    now = {**r, "later": "; ".join(f"{x['id']} {x['tag']}" for x in records.corrections(recs).get(r["id"], []))}
    if not alone and len(r["what"]) > MAX_PAGE:
        now["what"] = f"{cut(r['what'], MAX_PAGE)} (cut: open {r['id']} alone for the rest)"
    lines = [
        f"{r['id']} {r.get('type') or r['kind']}: {safe(r['tag'], quotes)}",
        *body(now, quotes, worth.results(recs)),
    ]
    newer = [f"{x['id']} {safe(x['tag'], quotes)}" for x in raw if r["id"] in records.linked(x, "replaces")]
    if newer:
        lines.insert(1, f"  OUTDATED, replaced by {'; '.join(newer)}: open that one instead")
    for field, label in PAGE_FIELDS:
        if r.get(field):
            lines.append(f"  {label}: {safe(str(r[field]), quotes)}")
    fixes = [f"{i} {safe(by[i]['tag'], quotes)}" for i in r.get("corrects", []) if i in by]
    if fixes:
        lines.append(f"  corrects: {'; '.join(fixes)}")
    out = {to for rel, to in r.get("links", []) if rel in ("proven_by", "about") and to in by}
    back = {x["id"] for x in recs if r["id"] in (records.linked(x, "proven_by") + records.linked(x, "about"))}
    near = out | back
    if r["kind"] in settings.LESSONS:
        cases = [x for x in reversed(recs) if x["id"] in near and x.get("type") == "verdict"]
        wrong = [x for x in cases if worth.missed(x) or x.get("outcome") in ("rejected", "edited")][:MAX_PAGE_CASES]
        if wrong:
            lines.append("  where it went wrong, newest first:")
        for x in wrong:
            lines.append(f"  - {safe(x['tag'], quotes)}: {safe(cut(x.get('gist') or x['what'], MAX_WORDS), quotes)}")
            if x.get("said") and quotes is None:
                lines.append(f"    user said: {cut(x['said'], MAX_WORDS)}")
        rest = [x["id"] for x in cases if x not in wrong]
        if rest:
            lines.append(f"  {len(rest)} more past cases: {' '.join(rest)}")
        # a fact about the same case, such as a program that finds the fault, has no link to the lesson itself
        near |= {x["id"] for x in recs if x["kind"] == "fact" and {to for _, to in x.get("links", [])} & near}
    others = [x for x in reversed(recs) if x["id"] in near - {r["id"]} and x.get("type") != "verdict"]
    if others:
        lines.append("  belongs with it: " + "; ".join(f"{x['id']} {safe(x['tag'], quotes)}" for x in others[:5]))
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
