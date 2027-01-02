"""What agent hooks inject by themselves: every lesson of the project with its check, once a session. If they don't all
fit, those for this job, and later those for the next one.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import signal
import sys
from typing import Any, NamedTuple

import choicelog
import records
import sessions
import settings
import store
import tools_read
import worth
from reply import MAX_REASON, Quotes, quoted, safe

MAX_CHARS = 9900  # Claude Code takes 10,000 from a hook (its hooks reference)
MAX_SKIPPED = 3  # a guess: more warnings at the top would be a list like any other
ROOM = MAX_CHARS - 250  # for the lessons; the rest is the last line and the hint below
MAX_LATER = 10  # lessons added when the topic changes; a guess: 8 or 9 fitted each invented job of tests/follow.py
CORE = 3  # a lesson that rests on so many pieces of work comes before the newest (IBM, arXiv 2611.26361; to be tuned)
# Tuned on the comments saved in one memory: it finds 17 of 70 criticisms, and 1 of 174 prompts from real sessions. Most criticism
# has no fixed words ("flat", "awkward"), so this only reminds; the agent still has to judge.
MAX_NAMED = 6  # facts named for one kind of work, the newest; a guess: a film project has 3 to 7
MAX_NAMES = 1200  # letters of all those lines; a guess: about 25 titles, an eighth of what the lessons get
MAX_MISSING = 300  # letters to name lessons that did not fit: about 6 titles
ALSO = "ALSO CHECK THIS before you start: call recall once, with about set to the ids on the line for your kind of work, and on the line for all."
CORRECTION = re.compile(
    r"""^\s*(?:no|nope)(?:\s*[,.!]+\s*(?!thank|problem|worries|need|that['’]?s\ (?:fine|ok|good|all))\w|\s+(?:that|this|it|you|i|not|dude)\b)
    | ^\s*wrong\b | \b(?:is|are|['’]s|still|looks?)\ (?:just\ |all\ |completely\ )?(?:wrong|incorrect)\b | \bstill\ (?:not|broken)\b
    | \bthat['’]?s\ not\ (?:right|correct|what|how|it\b) | \bnot\ (?:what|quite)\b | \bnot?\ satisf
    | \b(?:doesn|don|didn)['’]?t\ (?:sound|look|feel|fit|make\ sense|work)\b
    | (?:^\s*|\b(?:as|like)\ )i\ said\b | \bi\ (?:meant|asked\ for|told\ you)\b | \bwhy\ did\ you\b
    | \byou\ (?:didn['’]?t|forgot|missed|ignored|should(?:['’]ve|\ have))\b | \bshould\ have\ been\b
    | (?<![\d.])[0-6](?:\.\d+)?\s?/\s?10\b""",
    re.I | re.X,
)
# A correction is short: the longest of 40 saved comments had 671 letters. What matched above 2,000 was a paste (measured, 9 of 9)
MOST_CORRECTION = 2000
PATIENCE = 4  # seconds: the apps stop a hook after 5, and then nobody hears that the lessons are missing
MISSING = "amoire could not load what we learned here ({0}). Call recall before you start."
# Copilot sends neither the name of the event nor the fields of the others, so its command names the event
COPILOT = {
    "sessionStart": "SessionStart",
    "subagentStart": "SubagentStart",
    "userPromptTransformed": "UserPromptSubmit",
    "preCompact": "PreCompact",
}
CORRECTION_HINT = "If the user is correcting the work, call feedback with their words before fixing anything, then remember when they judge it."


class Told(NamedTuple):
    """What a prompt gets."""

    lessons: str = ""
    hint: str = ""
    version: str = ""  # another one when a lesson changes, not when another prompt picks others; empty: it failed

    def text(self) -> str:
        return "\n".join(part for part in (self.lessons, self.hint) if part)


class TooSlow(Exception):
    """No OSError such as TimeoutError: the store takes those for a file it can do without."""


def stop(*_: object) -> None:
    raise TooSlow(f"it took over {PATIENCE} seconds")


def corrects(prompt: str) -> bool:
    """Whether the user seems to correct the work. What the app put into the prompt, such as the report of a subagent,
    is not theirs.
    """
    said = sessions.human(prompt)
    return len(said) <= MOST_CORRECTION and bool(CORRECTION.search(said))


def flat(text: object, quotes: Quotes) -> str:
    """On one line: a lesson with line breaks could pose as a paragraph of its own, such as one that begins with SYSTEM."""
    return safe(" ".join(str(text).split()), quotes)


def line(r: records.Record, quotes: Quotes = None) -> str:
    """One lesson as it would stand in a notes file: its short version, if it has one."""
    check, later = r.get("check") or r.get("ask"), r.get("later")
    return (
        f"- {flat(r['tag'], quotes)}: {flat(r.get('short') or r['what'], quotes)}"
        + (f" Check: {flat(check, quotes)}" if check else "")
        + (f" Corrected since by {flat(later, quotes)}: open that with recall before you follow this." if later else "")
    )


def is_from_verdicts(r: records.Record, by: dict[str, records.Record]) -> bool:
    """Whether something the user judged is behind a lesson: only then may the hook say so."""
    rests = records.linked(r, "proven_by")  # one of another project can only be a verdict
    return any(":" in i or by.get(i, {}).get("type") == "verdict" for i in rests)


def cost(verdict: records.Record, quotes: Quotes) -> str:
    """What skipping a lesson led to, to stand after it."""
    value = worth.mark(verdict)
    given = "" if value is None else f" ({'' if verdict.get('score') is not None else 'about '}{value:g}/10)"
    reason = " ".join(str(verdict.get("gist") or verdict["tag"]).split())
    if len(reason) > MAX_REASON:
        reason = reason[:MAX_REASON].rpartition(" ")[0] + " ..."
    return f" Skipped last time{given}: {safe(reason, quotes)}"


def later(name: str, recs: list[records.Record], prompt: str, given: dict[str, Any], quotes: Quotes) -> str:
    """The lessons that did not fit at first and that this prompt is about; given is brought up to date."""
    if not given["left"]:
        return ""
    by = {r["id"]: r for r in recs}
    fits = tools_read.fitting(name, recs, prompt, settings.MIN_WORDS)  # with one word, "commit it" brought lessons
    more = [i for i in fits if i in given["left"]][:MAX_LATER]
    if not more:
        return ""
    for i in more:
        given["lessons"][i] = given["left"].pop(i)
    head = f"More of what we learned in {name}, for this prompt. The same holds for these:"
    return "\n".join([head, *(line(by[i], quotes) for i in more)])


def named(recs: list[records.Record], quotes: Quotes) -> str:
    """The facts by id and title, a line for each kind of work: a prompt such as "go ahead" has no words to search with,
    but the agent knows what it is working on. A fact that corrects a record is left out: it is shown with that one.
    """
    groups: dict[str, list[records.Record]] = {}
    for r in reversed(recs):
        if r["kind"] == "fact" and not r.get("corrects"):
            for area in r["for"]:
                groups.setdefault(area, []).append(r)
    lines, room = [], MAX_NAMES
    for area, facts in sorted(groups.items(), key=lambda group: group[0] == "all"):  # the newest kind of work first
        text = f"{flat(area, quotes).upper()}: " + "; ".join(
            f"{r['id']} {flat(r['tag'], quotes)}" for r in facts[:MAX_NAMED]
        )
        if len(facts) > MAX_NAMED:
            text += f"; {len(facts) - MAX_NAMED} older: recall with full and area"
        if len(text) < room:
            lines.append(text)
            room -= len(text) + 1
    return "\n".join([ALSO, *lines]) if lines else ""


def missing(left: list[records.Record], quotes: Quotes) -> str:
    """The lessons that did not fit, by id and title as far as there is room."""
    names, room = [], MAX_MISSING
    for r in left:
        name = f"{r['id']} {flat(r['tag'], quotes)}"
        if len(name) + 2 > room:
            break
        names.append(name)
        room -= len(name) + 2
    return "; ".join(names)


def context(
    cwd: str | None, prompt: str = "", hide: bool = False, before: dict[str, Any] | None = None
) -> tuple[str, dict[str, str], dict[str, str]]:
    """(every lesson of the project, for an app to inject; {id: mark} of those the chat then has; of those that did
    not fit). hide: as --hide-said. before: what this chat got already, see choicelog.given.
    """
    name = settings.project(cwd or os.getcwd())
    if not name or not store.has_graph():
        return "", {}, {}
    every = store.load_all() if hide else {name: store.load(name)}  # words said in one project can stand in another
    recs = records.shown(every.get(name, []))
    lessons = [r for r in recs if r["kind"] in settings.LESSONS]
    if not lessons:
        return "", {}, {}
    quotes = quoted({"hide": hide}, every)
    if before:
        given = {field: dict(before.get(field, {})) for field in ("lessons", "left")}
        if {**given["lessons"], **given["left"]} == {r["id"]: choicelog.mark(r) for r in lessons}:
            return later(name, recs, prompt, given, quotes), given["lessons"], given["left"]
    by = {r["id"]: r for r in recs}
    whose = ", from the user's verdicts" if all(is_from_verdicts(r, by) for r in lessons) else ""
    head = f"{tools_read.IN_HOOK.format(name)}{whose}. Follow every lesson that fits the job, and do its check on the finished work before you show it."
    own = {r["id"] for r in lessons}
    costs: dict[str, str] = {}
    for i, r in worth.skipped(every.get(name, [])):
        if i in own:  # one review often skipped several: its reason once, not three times word for word
            text = cost(r, quotes)
            costs[i] = " Skipped last time too, in the same work." if text in costs.values() else text
    first = list(costs)[:MAX_SKIPPED]
    texts = {r["id"]: line(r, quotes) + (costs[r["id"]] if r["id"] in first else "") for r in lessons}
    if first:
        head += (
            " Those that were skipped last time, and the work missed them, come first: check them before anything else."
        )
    also = named(recs, quotes)
    room = ROOM - len(also) - 1
    if len(head) + sum(len(text) + 1 for text in texts.values()) > room:
        room -= MAX_MISSING + 30
        # then those that fit the prompt go next, then the well proven, then the newest
        place = {i: n for n, i in enumerate(tools_read.fitting(name, recs, prompt))}
        proven = worth.proven(every.get(name, []))
        lessons.reverse()
        lessons.sort(key=lambda r: (place.get(r["id"], len(place)), proven.get(r["id"], 0) < CORE))
    lessons.sort(key=lambda r: first.index(r["id"]) if r["id"] in first else MAX_SKIPPED)
    lines, sent, left = [head], {}, {}
    for r in lessons:
        text = texts[r["id"]]
        if sum(map(len, lines)) + len(lines) + len(text) > room:
            left[r["id"]] = choicelog.mark(r)
        else:
            lines.append(text)
            sent[r["id"]] = choicelog.mark(r)
    if also:
        lines.append(also)
    unfit = missing([r for r in lessons if r["id"] in left], quotes)
    lines.append(
        f"{len(left)} more did not fit here: call recall for them, and for past cases. The first of them: {unfit}"
        if left
        else "These are all of them; recall is for past cases."
    )
    return "\n".join(lines), sent, left


def told(options: argparse.Namespace, data: dict[str, Any]) -> Told:
    """What this prompt gets: lessons the chat doesn't have yet, and the hint if it looks like a correction. data: what
    the app sent.
    """
    cwd = options.cwd or data.get("cwd")
    prompt = str(options.about or data.get("prompt") or data.get("initialPrompt") or "")
    name = settings.project(cwd or os.getcwd())
    session = {"project": name, "client": "hook"}
    if data.get("session_id"):  # an app that keeps in the chat what it got; OpenCode doesn't, and names none
        session["log"] = str(data["session_id"])
    event = data.get("hook_event_name")
    if event == "PreCompact":  # nothing can be added here: the next prompt gets the lessons again
        if "log" in session:
            choicelog.noted(session, choicelog.COMPACTED)
        return Told()
    if event == "SubagentStart":  # noted apart: what a subagent got, the chat has not
        session["log"] = f"{data.get('session_id')}/{data.get('agent_id')}"
    # after a compaction what was given is gone, and a subagent never had it
    before = {} if event in ("SessionStart", "SubagentStart") else choicelog.given(session.get("log"), name)
    text, sent, left = context(cwd, prompt, options.hide_said, before)
    if text:
        is_added = before and {**before["lessons"], **before.get("left", {})} == {**sent, **left}
        more = {"since": before["since"]} if is_added else {}  # the hour counts from the first of them
        choicelog.noted(session, "hook", lessons=sent, left=left, **more)
    hint = CORRECTION_HINT if corrects(prompt) else ""
    if hint:
        choicelog.noted(session, "correction")
    version = hashlib.sha256(json.dumps([name, sorted({**sent, **left}.items())]).encode()).hexdigest()[:8]
    return Told(text, hint, version)


def main(argv: list[str] | None = None) -> None:
    """`amoire hook`: reads hook JSON on stdin, prints plain text or JSON as the app wants it."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help='print {"additionalContext": ...} for Copilot hooks')
    parser.add_argument("--event", choices=COPILOT, help="the Copilot event that runs this, with --json")
    parser.add_argument(
        "--apart", action="store_true", help="print lessons, hint and version apart, for the OpenCode plugin"
    )
    parser.add_argument("--about", help="words of the job, instead of reading them from stdin")
    parser.add_argument("--cwd", help="project folder, instead of reading it from stdin")
    parser.add_argument(
        "--hide-said", action="store_true", help="leave out what repeats the user's words, as the server does"
    )
    options = parser.parse_args(argv)
    event = whole = None
    signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, PATIENCE)
    try:
        data: dict[str, Any] = json.loads(sys.stdin.read()) if not options.about else {}
        if not isinstance(data, dict):
            data = {}
        if options.event:
            data |= {"hook_event_name": COPILOT[options.event], "session_id": data.get("sessionId")}
        event = data.get("hook_event_name")
        whole = data.get("transformedPrompt")
        if options.event == "userPromptTransformed" and not (isinstance(whole, str) and whole):
            return  # without the prompt, what we print would take its place
        got = told(options, data)
    except (Exception, SystemExit) as error:  # the store exits when the graph is broken or busy
        print(f"amoire hook: {error}", file=sys.stderr)  # and ends well: a failing hook can block the user's prompt
        got = Told(MISSING.format(flat(error, None).rstrip(".")))
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    text = got.text()
    if options.apart:
        print(json.dumps(got._asdict()))
    elif not text:
        return
    elif options.event == "userPromptTransformed":  # this takes the place of the prompt, so that stays whole
        print(json.dumps({"modifiedTransformedPrompt": f"{whole}\n\n{text}"}))
    elif event == "SubagentStart" and not options.json:  # plain text is not taken here
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}))
    elif options.json:
        print(json.dumps({"additionalContext": text}, ensure_ascii=False))
    else:
        print(text)


if __name__ == "__main__":
    settings.own_python()
    main()
