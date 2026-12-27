"""What agent hooks inject by themselves: every lesson of the project with its check, once a session. If they don't all
fit, those for this job, and later those for the next one.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any

import choicelog
import records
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
CORRECTION_HINT = "If the user is correcting the work, call feedback with their words before fixing anything, then remember when they judge it."


def line(r: records.Record, quotes: Quotes = None) -> str:
    """One lesson as it would stand in a notes file: its short version, if it has one."""
    check = r.get("check") or r.get("ask")
    return f"- {safe(r['tag'], quotes)}: {safe(r.get('short') or r['what'], quotes)}" + (
        f" Check: {safe(check, quotes)}" if check else ""
    )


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


def context(
    cwd: str | None, prompt: str = "", hide: bool = False, before: dict[str, Any] | None = None
) -> tuple[str, dict[str, str], dict[str, str]]:
    """(every lesson of the project, for an app to inject; {id: mark} of those the chat then has; of those that did
    not fit). hide: as --hide-said. before: what this chat got already, see choicelog.given.
    """
    name = settings.project(cwd or os.getcwd())
    if not name or not settings.STORE.exists():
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
    head = f"{tools_read.IN_HOOK.format(name)}, from the user's verdicts. Follow every lesson that fits the job, and do its check on the finished work before you show it."
    own = {r["id"] for r in lessons}
    costs = {i: cost(r, quotes) for i, r in worth.skipped(every.get(name, [])) if i in own}
    first = list(costs)[:MAX_SKIPPED]
    texts = {r["id"]: line(r, quotes) + (costs[r["id"]] if r["id"] in first else "") for r in lessons}
    if first:
        head += (
            " Those that were skipped last time, and the work missed them, come first: check them before anything else."
        )
    if len(head) + sum(len(text) + 1 for text in texts.values()) > ROOM:
        # then those that fit the prompt go next, then the well proven, then the newest
        place = {i: n for n, i in enumerate(tools_read.fitting(name, recs, prompt))}
        proven = worth.proven(every.get(name, []))
        lessons.reverse()
        lessons.sort(key=lambda r: (place.get(r["id"], len(place)), proven.get(r["id"], 0) < CORE))
    lessons.sort(key=lambda r: first.index(r["id"]) if r["id"] in first else MAX_SKIPPED)
    lines, sent, left = [head], {}, {}
    for r in lessons:
        text = texts[r["id"]]
        if sum(map(len, lines)) + len(lines) + len(text) > ROOM:
            left[r["id"]] = choicelog.mark(r)
        else:
            lines.append(text)
            sent[r["id"]] = choicelog.mark(r)
    lines.append(
        f"{len(left)} more did not fit here: call recall for them, and for past cases."
        if left
        else "These are all of them; recall is for past cases."
    )
    return "\n".join(lines), sent, left


def main(argv: list[str] | None = None) -> None:
    """`amoire hook`: reads hook JSON on stdin, prints plain text or Copilot's additionalContext JSON."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help='print {"additionalContext": ...} for Copilot hooks')
    parser.add_argument("--about", help="words of the job, instead of reading them from stdin")
    parser.add_argument("--cwd", help="project folder, instead of reading it from stdin")
    parser.add_argument(
        "--hide-said", action="store_true", help="leave out what repeats the user's words, as the server does"
    )
    options = parser.parse_args(argv)
    try:
        data: dict[str, Any] = json.loads(sys.stdin.read()) if not options.about else {}
        if not isinstance(data, dict):
            data = {}
        cwd = options.cwd or data.get("cwd")
        prompt = options.about or data.get("prompt") or data.get("initialPrompt") or ""
        name = settings.project(cwd or os.getcwd())
        session = {"project": name, "client": "hook"}
        if data.get("session_id"):  # only Claude Code asks at every prompt and keeps what it got
            session["log"] = str(data["session_id"])
        event = data.get("hook_event_name")
        if event == "SubagentStart":  # noted apart: what a subagent got, the chat has not
            session["log"] = f"{data.get('session_id')}/{data.get('agent_id')}"
        # after a compaction what was given is gone, and a subagent never had it
        before = {} if event in ("SessionStart", "SubagentStart") else choicelog.given(session.get("log"), name)
        text, sent, left = context(cwd, str(prompt), options.hide_said, before)
        if text:
            is_added = before and {**before["lessons"], **before.get("left", {})} == {**sent, **left}
            more = {"since": before["since"]} if is_added else {}  # the hour counts from the first of them
            choicelog.noted(session, "hook", lessons=sent, left=left, **more)
        correcting = bool(prompt) and bool(CORRECTION.search(str(prompt)))
        if correcting:
            text = (text + "\n" if text else "") + CORRECTION_HINT
        if text:
            if correcting:
                choicelog.noted(session, "correction")
            if event == "SubagentStart":  # plain text is not taken here
                print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}))
            elif options.json:
                print(json.dumps({"additionalContext": text}, ensure_ascii=False))
            else:
                print(text)
    except (Exception, SystemExit) as error:  # the store exits when the graph is broken or busy
        print(f"amoire hook: {error}", file=sys.stderr)  # and ends well: a failing hook can block the user's prompt


if __name__ == "__main__":
    settings.own_python()
    main()
