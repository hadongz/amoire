"""Where things are, what may be written in a record, and the limits. The paths and the per-project tables are read as settings.NAME at the moment of use, never imported by name: tests replace them."""
import json, os, re, subprocess, sys
from pathlib import Path

HOME = Path.home()
HERE = Path(__file__).resolve().parent
CHECKOUT = (HERE / "requirements.txt").exists()  # not in the installed package, whose folder an upgrade wipes
STORE = Path(os.environ.get("AMOIRE_DATA") or (HERE / "data" if CHECKOUT else HOME / ".amoire")).expanduser() / "graph"  # AMOIRE_DATA: another data folder, such as a temporary one for the tests
COMMAND = f"{'python3' if CHECKOUT else sys.executable} {HERE / 'memory.py'}"  # what we tell agents to type
DATA = STORE.parent / "projects"  # the plain copies
BACKUP = DATA.parent / "backup"
try: SETTINGS = json.loads((STORE.parent / "settings.json").read_text(encoding="utf-8"))
except FileNotFoundError: SETTINGS = {}
except ValueError as e: sys.exit(f"{STORE.parent / 'settings.json'} is not valid JSON: {e}")
MIRROR = {n: Path(s["copy"]).expanduser() for n, s in SETTINGS.items() if s.get("copy")}  # one more copy after every save, so that project's git backs it up
SHARED = "shared"
KINDS = {"idea": "i", "event": "e", "fact": "f", "rule": "r", "lesson": "l", "trait": "t"}  # a trait: how the user tends to react to work
TYPES = ["verdict", "fault", "review", "test", "score"]  # and "prediction", written only by predict
LESSONS = {"idea", "lesson", "rule"}  # what to do differently; every other kind is something that happened or is true
AREAS = {n: s["areas"] for n, s in SETTINGS.items() if s.get("areas")}  # a project not named here may use any words
CALLED = {n: s["part"] for n, s in SETTINGS.items() if s.get("part")}  # what a project calls a part, in its copies and as an option of this command
SOURCES = ["user", "limit", "paper", "measured", "ours", "guess"]
OUTCOMES = ["approved", "liked", "rejected", "open", "edited"]
STATUS = ["waiting", "approved", "rejected", "kept", "reverted"]
RELS = {"caused_by": "caused", "missed_by": "missed", "proven_by": "proves", "replaces": "replaced by", "about": "see also", "helped_by": "helped", "helps": "helped by", "against": "pulls against", "misled_by": "misled"}
NO_MARK = "did the user give a number? Then {0}. If not, read their reply and give {1} from 0 to 10, with {2}: the words it rests on (delighted 9, moves on content 7 to 8, good enough 7, argues or asks for better 3 to 5, angry or starts over 1 to 3). A bare choice or instruction with no judgement in it: only {2}, no number; never invent one"
NAMED = "a verdict needs {0}: what failed or worked, without naming the part or the object, so that the case is recognised in other work (if they gave no reason, say that); and {1}: the piece of work it is about"
NOW = ("fixed", "not there", "stays")  # what became of an expected complaint before the work was shown
CHECKED = ("not saved: {0}. A fault you expect and still show costs the user a round. Look for each complaint in the work first, and fix what you can. Then give for each: now, one of " + ", ".join(NOW) + ", and checked, what you looked at and saw (for stays: why it can't be fixed now)")
PROOF = ("applied", "not applied", "does not fit")  # what became of a lesson recall showed, before the work is shown
PROVE = ("not saved: {0}. Reading a lesson is not following it. Give under lessons, for each one recall showed: now, one of " + ", ".join(PROOF) + ", and where: for applied the place in the work that shows it, found by looking there now (with file and quote if the work is in files); for the others why")
CHECK = "not saved: a lesson needs {0}, one yes/no question about the finished work that shows whether it was followed, such as \"Does every chart name its source?\""
QUOTE = 8  # guess: letters a quote from the work needs at least, or it would be found in any file
LIKELY = 40  # guess, resting on 3 past cases: from this many percent on, an expected complaint may not just stay in the work
ASK = ("not saved: you are {1:g}% sure of '{0}', and it stays. From " + str(LIKELY) + "% on, the user is asked before they get the whole work. Fix it, or show them only that spot, as the smallest version they can judge (that needs no guess). "
       "Save what they say with remember, under the same part, then give the id of that verdict as asked. It must be newer than your last guess on this part, not the answer to a guess, and not a rejection")
SETTLE = ("not saved: these older records are close to this one. Put each under {0} (outdated; carry over what still holds, for it is no longer shown), {1} (wrong only on this point; it stays, with a note) "
          "or {2} (both hold):")
ENDED = "Does this verdict end what these older facts say? If so, save how it is now, with {0} or {1}. If they still hold, leave them:"
REACH = ("does it hold outside this project? Test it: say it without this project's words. Would it still change a step in a different kind of work? "
         "If yes: {0}, the lesson said that way, and {1}, the sign in a job that it applies. If no, or you can't name such a job: {2}, the reason")
FAR = re.compile(r"[\w.-]+:[eifrl]\d+")  # a record of another project, as project:id
EVIDENCE = {"proven_by", "about"}  # what a fact or lesson rests on; it may be a verdict of another project
MIN_WORDS = 2  # guess: a lesson from another project shows only when at least this many words of the job match it, not counting FILLER
MIN_SHARE = 0.15  # and this share of the job's words: the more words a job has, the more easily two of them match by accident. Measured on 27 real jobs: 4 right and 4 wrong ones shown, before it 5 and 13; from 0.17 on 3 and 0
MOST_WORDS = 4  # and never more than this: the longest of those jobs had 24 words, and what the user says in feedback can be far longer
COMMON = 0.25  # a word in more than this share of a project's records says nothing about a job there, like "memory" in a project about memory. Measured on 157 events shown in 32 real searches: those that share only such words were useful in 1 of 11; 0.2 to 0.4 do about the same
FILLER = set("i me my myself we our ours ourselves you your yours yourself yourselves he him his himself she her hers herself its itself them theirs themselves what which who whom those am were been being have has had having do does did doing because until while about against between through during before after above below from up down out off over under again further once here when where why how all any both each few more most other some nor only own same so than too very s t can just don should now".split())  # PostgreSQL's English stop words (english.stop), less those the index drops by itself. With them "my" and "from" were a match: see lookup.elsewhere
ALIKE = 0.6  # guess: share of the shorter record's longer words that the other one also has, for sleep to show a pair
MAX_CORE = 5  # guess: per project. The user's own picks are shown at every job, and a weak model does worse with much than with a little (IBM, arXiv 2611.26361)
CLOSE = 0.15  # share of rare words from which an older record counts as close to a new one. Measured on 89 past saves, with LINKED: 14 stopped, 6 of 6 outdated ones found
LINKED = 0.05  # the same for two facts that rest on the same record: they can be about one thing and hardly share a word
MAX_CLOSE = 3  # guess: more is a reading list, not a question
CORE_FROM = 0.2  # guess: from this strength on, a verdict that taught something becomes a core memory by itself. 0.15 would have let in 16 of 73 past verdicts, before asking what they taught
SHORT = 600  # letters up to which a correction is shown whole beside the record it corrects. Of 11 corrections 6 had 99 to 345 letters and 5 had 964 to 1,608; with the long ones a reply grew by 15%, without them not at all (measured, 59 searches)
RETURNS = 3  # guess: from this many pieces of work on in which the user raised it again after it was saved, a complaint becomes a core memory. Once would have let in 10 of the 11 ideas of the largest project, 2 pieces of work 8, 3 pieces 2
EXPECT = 5  # guess: what we expected is the average of this many earlier scores; at least 3


def project(folder):
    """The name of the git repository (a worktree counts as its main one), else the folder under ~/Projects, else the folder."""
    folder = Path(folder).resolve()
    git = lambda *a: subprocess.run(["git", "-C", str(folder), "rev-parse", "--path-format=absolute", *a], capture_output=True, text=True).stdout.strip()
    try: common, top = git("--git-common-dir"), git("--show-toplevel")
    except OSError: common = top = ""
    if common and Path(common).name == ".git": root = Path(common).parent
    elif top: root = Path(top)  # a submodule
    else:
        base = HOME / "Projects"
        root = base / folder.relative_to(base).parts[0] if base in folder.parents else folder
    return None if root in (HOME, Path("/")) else clean(root.name)


def clean(name): return re.sub(r"[^\w.-]+", "-", name.strip().lower()).strip(".-") or None
def file(name): return DATA / f"{name}.jsonl"


def own_python():
    """Relate lives in .venv; whoever starts us with another Python lands there."""
    try: import relate  # noqa: F401
    except ImportError:
        venv = Path(__file__).resolve().parent / ".venv"
        if (venv / "bin/python").exists() and Path(sys.prefix) != venv: os.execv(venv / "bin/python", [str(venv / "bin/python"), *sys.argv])
        sys.exit(f"The graph database is not installed. In {venv.parent} run:\n  uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt")
