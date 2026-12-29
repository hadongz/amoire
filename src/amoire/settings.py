"""Where things are, what may be written in a record, and the limits.

The paths and the per-project tables are read as settings.NAME at the moment of use, never imported by name: tests replace them.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

HOME = Path.home()
HERE = Path(__file__).resolve().parent
# requirements.txt sits at the repo root, two folders up from a checkout's src/amoire; it is not in the installed package
CHECKOUT_ROOT = next(
    (p for p in ([HERE] + ([HERE.parents[1]] if len(HERE.parents) > 1 else [])) if (p / "requirements.txt").exists()),
    None,
)
CHECKOUT = CHECKOUT_ROOT is not None
ROOT = CHECKOUT_ROOT or HERE
COMMAND = f"{'python3' if CHECKOUT else sys.executable} {HERE / 'memory.py'}"  # what we tell agents to type


# set by use_memory
STORE: Path
DATA: Path  # the plain copies
BACKUP: Path
SETTINGS: dict[str, dict[str, Any]]
MIRROR: dict[str, Path]  # one more copy after every save, so that project's git backs it up
AREAS: dict[str, list[str]]  # a project not named here may use any words
CALLED: dict[str, str]  # what a project calls a part, in its copies and as an option of the command


def use_memory(folder: Path) -> None:
    """Point every path and per-project table at the memory in this folder."""
    global STORE, DATA, BACKUP, SETTINGS, MIRROR, AREAS, CALLED
    STORE = folder / "graph"
    DATA = folder / "projects"
    BACKUP = folder / "backup"
    path = folder / "settings.json"
    try:
        SETTINGS = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        SETTINGS = {}
    except ValueError as error:
        sys.exit(f"{path} is not valid JSON: {error}")
    MIRROR = {name: Path(own["copy"]).expanduser() for name, own in SETTINGS.items() if own.get("copy")}
    AREAS = {name: own["areas"] for name, own in SETTINGS.items() if own.get("areas")}
    CALLED = {name: own["part"] for name, own in SETTINGS.items() if own.get("part")}


# AMOIRE_DATA: another data folder, such as a temporary one for the tests
use_memory(Path(os.environ.get("AMOIRE_DATA") or (ROOT / "data" if CHECKOUT else HOME / ".amoire")).expanduser())

SHARED = "shared"
SCHEMA = 1  # version of the memory format, kept in schema.json beside the graph and the copies
# a trait: how the user tends to react to work
KINDS = {"idea": "i", "event": "e", "fact": "f", "rule": "r", "lesson": "l", "trait": "t"}
TYPES = ["verdict", "fault", "review", "test", "score"]  # and "prediction", which only older records have
LESSONS = {"idea", "lesson", "rule"}  # what to do differently; every other kind is something that happened or is true
SOURCES = ["user", "limit", "paper", "measured", "ours", "guess"]
OUTCOMES = ["approved", "liked", "rejected", "open", "edited"]
STATUS = ["waiting", "approved", "rejected", "kept", "reverted"]
# each link, and how it reads from the other end
RELS = {
    "caused_by": "caused",
    "missed_by": "missed",
    "proven_by": "proves",
    "replaces": "replaced by",
    "about": "see also",
    "helped_by": "helped",
    "helps": "helped by",
    "against": "pulls against",
    "misled_by": "misled",
}
# what became of a lesson in the work a verdict judged
MARKS = ("helped", "misled", "not_followed", "did_not_fit", "cant_tell")
EVIDENCE = {"proven_by", "about"}  # what a fact or lesson rests on; it may be a verdict of another project
FAR = re.compile(r"[\w.-]+:[eifrl]\d+")  # a record of another project, as project:id
PROOF = (
    "applied",
    "not applied",
    "does not fit",
)  # in older records: what an agent said of each lesson before it showed the work

# What a refused save answers. The fields are named by the caller: the tools and the command call them differently.
NO_MARK = (
    "did the user give a number? Then {0}. If not, read their reply and give {1} from 0 to 10, with {2}: the words it "
    "rests on (delighted 9, moves on content 7 to 8, good enough 7, wants changes 6 to 7, calls it bad or says it "
    "should not have been done 1 to 5). A bare choice or instruction with no judgement in it: only {2}, no number; never invent one"
)
NAMED = (
    "a verdict needs {0}: what failed or worked, without naming the part or the object, so that the case is recognised "
    "in other work (if they gave no reason, say that); and {1}: the piece of work it is about"
)
LONG = 250  # letters of a lesson before it needs a short version: a placeholder. Every lesson of a project shares the 10,000 letters a hook may give
TOO_LONG = (
    "not saved: what is {0} letters, and every session gets every lesson. Send it again with short beside it: what to do and why, in at "
    "most {1} letters, without dates, scores and side details. what stays whole, and recall brings it when it fits"
)
CHECK = (
    "not saved: a lesson needs {0}, one yes/no question about the finished work that shows whether it was followed, "
    'such as "Does every chart name its source?"'
)
SETTLE = (
    "not saved: these older records are close to this one. Put each under {0} (outdated; carry over what still holds, "
    "for it is no longer shown), {1} (wrong only on this point; it stays, with a note) or {2} (both hold):"
)
# what remember answers instead of an error: of 154 saves 45 were refused, 34 of them only for this question, and each
# took the whole record again (measured on the logs of 2026-12-24 to 26)
KEPT = (
    "NOT SAVED YET, first answer what is asked below. The record is kept as draft {0}, in this session only. Answer with remember: "
    "kind, draft: {0} and the ids asked for; send another field again only if it must change.\n"
)
UNSAVED = "Still NOT SAVED: draft {0} ({1}). Answer with remember: kind, draft: {0} and the ids asked for."
# what is asked at a save, all in one reply. An answer is always possible, so that no verdict gets lost
NOT_IN_SAID = (
    "The score {0:g} is not in said. Send said again with the message in which the user gave it. If they gave no number: felt and "
    "felt_why, which take its place"
)
HELPED_BAD = (
    "The user found this work bad, and {0} stands under helped. Give why: their words that show the help. If none do, put it under "
    "not_followed, did_not_fit or cant_tell"
)
CONTRADICTS = (
    "The outcome {0} and a mark of {1:g} contradict each other. Send the wrong one again, or why: how both are true"
)
TITLE = 8  # words. Longer ones were cut there, in the middle of a sentence
NO_TITLE = "title is missing: at most 8 words that hold the point, what to do, what is true or what failed or worked, and not a status, score or version: a later agent may see only this"
LONG_TITLE = 'title has {0} words, and only 8 fit: "{1}". Send title again, shorter, with the point still in it'
NEW_PART = (
    'part "{0}" is new here. Known: {1}. Send part again: one of these, a phase of one as checkout/design, or the same if it is '
    "new work. Asked once a session"
)
CAME_BACK = (
    "{0} came back, {1} time since it was saved ({2}). Reading it did not prevent the fault: if it can be measured, propose to the user a "
    "check that can fail, not a better sentence"
)
SENT_TWICE = "{0} holds the same words of the user on the same part. Is this that verdict? Then it is saved already: send nothing. If it is another: still_true: {0}"
WHICH = "Which of these choices did the user judge here? Give their ids under choice, or choice: none if it was none of them:"
WHICH_ELSEWHERE = (
    "A choice asked in another session has no verdict yet. If this verdict judges it, give its id under choice and, under "
    "chose, what was done in the end. If not: choice: none"
)
# after a fact with the user's words, while a choice of the same session is open: "I like angle 1, but is it a fact?" was
# saved as a fact alone, and the choice never heard of it (one real case, 2026-12-29)
STILL_OPEN = (
    "Your choice still waits for the user's word:\n{0}\nWas their reply positive or negative, about that work or the choice? Then save it "
    "as a verdict too, without asking them. If they asked about the choice, answer first and save no verdict yet. If neither, you may "
    "tell them in a line what you chose, instead of what, and ask if it was a good choice"
)
WHICH_WAY = (
    'not saved: which way did {0} go? Send chose again, led by "planned: " (what you had asked recall about), "instead: " (the other '
    'way) or "mix: ". Did the user also judge the choice itself, and not only the work? Then add choice_was'
)
ENDED = (
    "Does this verdict end what these older facts say? If so, save how it is now, with {0} or {1}. "
    "If they still hold, leave them:"
)
REACH = (
    "does it hold outside this project? Test it: say it without this project's words. Would it still change a step in a "
    "different kind of work? If yes: {0}, the lesson said that way, and {1}, the sign in a job that it applies. "
    "If no, or you can't name such a job: {2}, the reason"
)

# ---- limits, each with where it comes from ----

# guess: a lesson from another project shows only when at least this many words of the job match it, not counting FILLER
MIN_WORDS = 2
# and this share of the job's words: the more words a job has, the more easily two of them match by accident.
# Measured on 27 real jobs: 4 right and 4 wrong ones shown, before it 5 and 13; from 0.17 on 3 and 0
MIN_SHARE = 0.15
# and never more than this: the longest of those jobs had 24 words, and what the user says in feedback can be far longer
MOST_WORDS = 4
# A word in more than this share of a project's records says nothing about a job there, like "memory" in a project about
# memory. Measured on 157 events shown in 32 real searches: those that share only such words were useful in 1 of 11;
# 0.2 to 0.4 do about the same
COMMON = 0.25
# PostgreSQL's English stop words (english.stop), less those the index drops by itself. With them "my" and "from" were a
# match: see lookup.elsewhere
FILLER = set(
    "i me my myself we our ours ourselves you your yours yourself yourselves he him his himself she her hers herself its "
    "itself them theirs themselves what which who whom those am were been being have has had having do does did doing "
    "because until while about against between through during before after above below from up down out off over under "
    "again further once here when where why how all any both each few more most other some nor only own same so than too "
    "very s t can just don should now".split()
)
# guess: share of the shorter record's longer words that the other one also has, for sleep to show a pair
ALIKE = 0.6
# Share of rare words from which an older record counts as close to a new one. Measured on 89 past saves, with LINKED:
# 14 stopped, 6 of 6 outdated ones found
CLOSE = 0.15
# the same for two facts that rest on the same record: they can be about one thing and hardly share a word
LINKED = 0.05
# guess: more is a reading list, not a question
MAX_CLOSE = 3
MAX_PARTS = 12  # guess: names of known pieces of work in one question, the newest
# guess: from this strength on, the agent is asked for the lesson behind a verdict. 16 of 73 past verdicts reached 0.15
STRONG = 0.2
# Letters up to which a correction is shown whole beside the record it corrects. Of 11 corrections 6 had 99 to 345
# letters and 5 had 964 to 1,608; with the long ones a reply grew by 15%, without them not at all (measured, 59
# searches)
SHORT = 600
# guess: what we expected is the average of this many earlier scores; at least 3
EXPECT = 5


def redirect_home(home: Path) -> None:
    """For `setup --home` and `uninstall --home`: a try-out must neither write the real setup.json nor delete the
    real memory.

    AMOIRE_DATA, when set, still pins the memory; only the app files and project names then follow home.
    """
    global HOME
    HOME = Path(home).expanduser().resolve()
    if not os.environ.get("AMOIRE_DATA"):
        use_memory(HOME / ".amoire")


def project(folder: str | Path) -> str | None:
    """The name of the git repository (a worktree counts as its main one), else the folder under ~/Projects, else
    the folder.
    """
    folder = Path(folder).resolve()

    def git(question: str) -> str:
        command = ["git", "-C", str(folder), "rev-parse", "--path-format=absolute", question]
        return subprocess.run(command, capture_output=True, text=True).stdout.strip()

    try:
        common, top = git("--git-common-dir"), git("--show-toplevel")
    except OSError:  # no git on this machine
        common = top = ""
    projects = HOME / "Projects"
    if common and Path(common).name == ".git":
        root = Path(common).parent
    elif top:  # a submodule
        root = Path(top)
    elif projects in folder.parents:
        root = projects / folder.relative_to(projects).parts[0]
    else:
        root = folder
    name = None if root in (HOME, Path("/")) else clean(root.name)
    return f"{name}-project" if name == SHARED else name  # a folder of that name is not what all projects share


def clean(name: str) -> str | None:
    return re.sub(r"[^\w.-]+", "-", name.strip().lower()).strip(".-") or None


def file(name: str) -> Path:
    return DATA / f"{name}.jsonl"


def choices() -> Path:
    """Which sessions asked before a costly step, for the dashboard: a log, not a memory; no lookup reads it."""
    return DATA.parent / "choices.jsonl"


def own_python() -> None:
    """Relate lives in .venv; whoever starts us with another Python lands there."""
    try:
        import relate  # noqa: F401 - only asks whether it is there
    except ImportError:
        venv = ROOT / ".venv"
        python = venv / "bin/python"
        if python.exists() and Path(sys.prefix) != venv:
            os.execv(python, [str(python), *sys.argv])
        sys.exit(
            f"The graph database is not installed. In {ROOT} run:\n"
            "  uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt"
        )
