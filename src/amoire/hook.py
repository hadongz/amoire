"""Before-turn recall context for agent hooks: the lessons that fit, with their checks, and no user words."""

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
from reply import Quotes, quoted, safe

MAX_CHARS = 2400
MAX_LESSON = 320  # measured on 57 lessons: the longest check (169) and title (47) still leave about 90 for the lesson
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
    """One lesson. The check comes first and stays whole, for the agent has to answer it; the lesson is cut to fit."""
    check = r.get("check") or r.get("ask")
    text = f"- {safe(r['tag'], quotes)}." + (f" Check: {safe(check, quotes)}" if check else "")
    lesson = f" Lesson: {safe(r['what'], quotes)}"
    room = MAX_LESSON - len(text)
    if len(lesson) > room:
        lesson = lesson[: max(room - 4, 0)].rpartition(" ")[0]
        lesson = lesson + " ..." if len(lesson) > len(" Lesson:") else ""
    return text + lesson


def context(cwd: str | None, prompt: str = "", hide: bool = False) -> str:
    """What an app should inject before a turn. Empty when there is nothing useful to say. hide: as --hide-said."""
    name = settings.project(cwd or os.getcwd())
    if not name or not settings.STORE.exists():
        return ""
    every = store.load_all() if hide else {name: store.load(name)}  # words said in one project can stand in another
    recs = records.shown(every.get(name, []))
    lessons, _, _ = tools_read.pick(name, recs, prompt)
    if not lessons:  # word search often misses; recall sends the other lessons whole for the same reason
        lessons = [r for r in recs if r["kind"] in settings.LESSONS][: tools_read.MAX_LESSONS]
    if not lessons:
        return ""
    lines = [f"amoire ({name}): lessons from earlier verdicts, with how to check them."]
    quotes = quoted({"hide": hide}, every)
    lines += [line(r, quotes) for r in lessons[: tools_read.MAX_LESSONS]]
    lines.append("Before showing work, answer each check; call recall for past cases and feedback when I comment.")
    return "\n".join(lines)[:MAX_CHARS]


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
        text = context(cwd, str(prompt), options.hide_said)
        correcting = bool(prompt) and bool(CORRECTION.search(str(prompt)))
        if correcting:
            text = (text + "\n" if text else "") + CORRECTION_HINT
        if text:
            name = settings.project(cwd or os.getcwd())
            choicelog.noted({"project": name, "client": "hook"}, "hook")
            if correcting:
                choicelog.noted({"project": name, "client": "hook"}, "correction")
            if options.json:
                print(json.dumps({"additionalContext": text}, ensure_ascii=False))
            else:
                print(text)
    except (Exception, SystemExit) as error:  # the store exits when the graph is broken or busy
        print(f"amoire hook: {error}", file=sys.stderr)  # and ends well: a failing hook can block the user's prompt


if __name__ == "__main__":
    settings.own_python()
    main()
