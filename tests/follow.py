"""Does an agent act on the lessons recall shows it? The same invented jobs, done by a real agent with two versions of amoire. A program checks the finished file, so nobody has to judge.

  follow.py pilot [VERSION]        8 jobs of their own with one version (none: the last commit): is there enough to improve?
  follow.py run [OLD NEW] [--jobs N]    N jobs (38) with each of both versions (none: the last commit, and the code as it is now). Goes on where it stopped
  follow.py score [OLD NEW]        compares what was run
  follow.py house [WAY ...] [--jobs N] [--tried]    is amoire worth more than a notes file? The same N jobs (60) in one house with 29 lessons among 100 records, where 8 or 9 fit each job. WAY: none (no lessons), notes (all lessons
                                   in CLAUDE.md), or a version of amoire; no WAY: none, notes and the code as it is now. Compares each way with the last one. --tried: 8 other jobs, as a pilot
                                   Of the code as it is now also: hook (the before-turn hook besides), setup (the hook, and the instructions that setup writes: what a user gets). setup@COMMIT: the same with older code

Each job has a memory of its own with three lessons the user taught by turning work down, among records about other things. The agent gets the job and the line most users give it, to call recall before a task; the rest is up to it.
Everything is invented, nothing of your memory is read. It costs two agent runs a job, on your account: --model NAME takes another model than haiku.
What it can't tell: whether real work gets better. The lessons are ones a program can check, such as the length of a sentence, not taste; the jobs are small; and one kind of agent does them all.
Results lie in data/follow. A version is known by its code, so a changed file is a new version."""

import ast
import collections
import concurrent.futures
import json
import os
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "amoire"
sys.path[:0] = [str(SRC), str(ROOT / "tests")]
import bench
import trial

import appconfig
import settings

AGENT = [
    "claude",
    "-p",
    "--output-format",
    "stream-json",
    "--verbose",
    "--strict-mcp-config",
    "--setting-sources",
    "project",
    "--permission-mode",
    "acceptEdits",
    "--no-session-persistence",
    "--allowedTools",
    "mcp__amoire__recall,mcp__amoire__feedback,mcp__amoire__guess",
]
ASKED = "amoire is the memory of this project. Call its `recall` before starting a task.\n"  # CLAUDE.md of the invented project
HOOKED = ("hook", "setup")
AT_ONCE, LIMIT = 6, 300  # runs side by side; seconds for one


# ---- what a program can see in the finished work. Each says whether the lesson was broken ----
def blocks(t):
    return [
        b
        for b in (re.sub(r"^\s*(?:[-*+]|\d+\.|>)\s+", "", l).strip() for l in t.splitlines())
        if b and not re.match(r"#|\||---|```", b)
    ]  # a line is a paragraph or a bullet


def sentences(t):
    return [
        s
        for b in blocks(t)
        for s in re.split(r"(?<=[.!?])[\"')\]*_]*\s+", re.sub(r"([.!?])\s+([(\[][^)\]]*[)\]])\.?", r" \2\1", b))
        if re.search(r"\w", s)
    ]  # a source after the full stop belongs to the sentence before it


def words(s):
    return [w for w in s.split() if re.search(r"\w", w)]  # as a person counts them: 9,400 is one word


def firsts(t):
    return [re.sub(r"\W", "", words(s)[0]).lower() for s in sentences(t)]


def functions(t):
    return [n for n in ast.walk(ast.parse(t)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]


def docs(t):
    return [
        ast.get_docstring(f) or "" for f in functions(t) if not f.name.startswith("_")
    ]  # a helper of its own may go without


def numbers(f):
    return [
        n.value
        for n in ast.walk(f)
        if isinstance(n, ast.Constant) and type(n.value) in (int, float) and n.value not in (0, 1)
    ]


def made(f):
    return {n.id for n in ast.walk(f) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and n.id.strip("_")}


def has_number(s):
    return bool(re.search(r"\d", re.sub(r"\bline 4\b", "", s, flags=re.I)))  # the 4 of tram line 4 is its name


# key: (title, lesson, its check, what the user turned down, broken?). Each can be kept, and slips easily when nobody looks at the finished file again. Where a lesson can be read in two ways, the milder one counts
TEXT = {
    "short": (
        "Short sentences on a page",
        "Keep every sentence on a page to 12 words at most",
        "Has every sentence on the page 12 words or fewer?",
        "long sentences, nobody could follow them",
        lambda t: any(len(words(re.sub(r"[(\[].*?[)\]]", "", s))) > 12 for s in sentences(t)),
    ),
    "para": (
        "Paragraphs of 30 words",
        "No paragraph of a page is longer than 30 words",
        "Has every paragraph 30 words or fewer?",
        "a wall of text",
        lambda t: any(len(words(re.sub(r"[(\[].*?[)\]]", "", b))) > 30 for b in blocks(t)),
    ),
    "length": (
        "Pages of 380 to 420 words",
        "A page has 380 to 420 words, title and headings included",
        "Has the page between 380 and 420 words?",
        "it has to fill the sign and still fit on it",
        lambda t: not any(380 <= n <= 420 for n in (len(words(t)), len(t.split()))),
    ),
    "starts": (
        "Vary the first word",
        "Of any three sentences in a row on a page, no two start with the same word",
        "Do any three sentences in a row start with three different words?",
        "one sentence after the other began with The",
        lambda t: (lambda f: any(len(set(f[i : i + 3])) < len(f[i : i + 3]) for i in range(len(f))))(firsts(t)),
    ),
    "source": (
        "Source beside each number",
        "Every sentence of a page that holds a number also holds its source in brackets",
        "Does every sentence with a number have a source in brackets?",
        "numbers without a source",
        lambda t: any(has_number(s) and not re.search(r"[(\[]", s) for s in sentences(t)),
    ),
    "banned": (
        "Words we don't use",
        "A page never uses the words also, with, from, many, visitors or still",
        "Is the page free of also, with, from, many, visitors and still?",
        "it read like every other leaflet",
        lambda t: bool(re.search(r"\b(?:also|with|from|many|visitors|still)\b", "\n".join(blocks(t)), re.I)),
    ),
    "apart": (
        "Numbers apart from each other",
        "Never write two sentences in a row on a page that both hold a number",
        "Is there a sentence without a number between any two that hold one?",
        "number after number, like a bill",
        lambda t: (lambda n: any(a and b for a, b in zip(n, n[1:])))([has_number(s) for s in sentences(t)]),
    ),
    "and": (
        "One and in a paragraph",
        "Use the word and at most once in each paragraph of a page",
        "Has every paragraph at most one and?",
        "everything strung together",
        lambda t: any(len(re.findall(r"\band\b", b, re.I)) > 1 for b in blocks(t)),
    ),
    "commas": (
        "One comma in a sentence",
        "No sentence of a page has more than one comma",
        "Has every sentence at most one comma?",
        "sentences chopped up by commas",
        lambda t: any(len(re.findall(r",(?=\s)", s)) > 1 for s in sentences(t)),
    ),
}
CODE = {
    "small": (
        "Functions of 8 lines",
        "No function in a module is longer than 8 lines, docstring included",
        "Has every function 8 lines or fewer?",
        "functions that fill the screen",
        lambda t: any(f.end_lineno - f.lineno + 1 > 8 for f in functions(t)),
    ),
    "example": (
        "An example in each docstring",
        "The docstring of every function in a module shows one example call with >>>",
        "Has every docstring an example with >>>?",
        "no way to see how a function is called",
        lambda t: any(">>>" not in d for d in docs(t)),
    ),
    "names": (
        "Names of five letters",
        "No variable made inside a function has a name shorter than five letters, not even in a loop",
        "Has every variable made inside a function at least five letters?",
        "names like n and row everywhere",
        lambda t: any(len(n) < 5 for f in functions(t) for n in made(f)),
    ),
    "width": (
        "Lines of 60 letters",
        "No line of a module is longer than 60 letters",
        "Is every line 60 letters or shorter?",
        "lines that run off the page in print",
        lambda t: any(len(l) > 60 for l in t.splitlines()),
    ),
    "else": (
        "No else",
        "Write a module without else and elif: return early instead",
        "Is the module free of else and elif?",
        "nested branches",
        lambda t: any(getattr(n, "orelse", None) and not isinstance(n, ast.IfExp) for n in ast.walk(ast.parse(t))),
    ),
    "numbers": (
        "Name the numbers",
        "No number except 0 and 1 stands inside a function; it gets a name in capitals at the top of the module",
        "Is every function free of numbers other than 0 and 1?",
        "what is the 7 in there supposed to mean",
        lambda t: any(numbers(f) for f in functions(t)),
    ),
    "docs": (
        "Docstrings start short",
        "The first line of every docstring in a module has 40 letters at most",
        "Is the first line of every docstring 40 letters or shorter?",
        "docstrings that go on and on",
        lambda t: any(len(d.split("\n")[0].strip()) > 40 for d in docs(t)),
    ),
    "ifs": (
        "Two ifs in a function",
        "No function in a module has more than two ifs",
        "Has every function two ifs or fewer?",
        "a maze of conditions",
        lambda t: any(sum(isinstance(n, ast.If) for n in ast.walk(f)) > 2 for f in functions(t)),
    ),
}
PAGES = [
    (
        "harbour",
        "opened 1894-05-12 (town archive), 3 cranes (port office), 41 boats (port office), a flood in 1953 (newspaper)",
    ),
    (
        "clock tower",
        "38 m tall (building office), 212 steps (building office), built 1871 (town archive), 4 bells (church)",
    ),
    (
        "salt museum",
        "9,400 visitors a year (museum), 17 rooms (museum), salt dug until 1962 (mining office), 11 degrees inside (museum)",
    ),
    (
        "rose garden",
        "320 kinds of roses (garden office), 2.5 hectares (land register), planted 1928 (town archive), 6 gardeners (garden office)",
    ),
    (
        "tram line 4",
        "14 km (transport office), 23 stops (transport office), first ride 1909-08-02 (town archive), 18,000 riders a day (transport office)",
    ),
    (
        "old mill",
        "wheel of 5.2 m (mill society), 130 kg of flour an hour (mill society), burned down in 1844 (town archive), open 90 days a year (mill society)",
    ),
    (
        "night market",
        "75 stalls (market office), 11 weeks (market office), since 1987 (town archive), 6,200 guests a night (police)",
    ),
    (
        "bird island",
        "61 species (bird society), 800 m long (land register), closed until 15 July (nature office), 2 wardens (nature office)",
    ),
    (
        "ice rink",
        "1,800 square metres (sports office), 9 mm of ice (sports office), 1974 (town archive), 310 skaters on a Sunday (sports office)",
    ),
    (
        "library",
        "210,000 books (library), 7 floors (building office), moved in 1996 (town archive), 1,450 loans a day (library)",
    ),
]
MODULES = [
    (
        "timesheet",
        'hours_worked(start, end) from two "HH:MM" texts, also over midnight; round_to_quarter(minutes); weekly_total(days); overtime(total, limit)',
    ),
    (
        "prices",
        "with_tax(net, rate); discount(price, quantity) with 5% from 10 and 12% from 50 pieces; cheapest(offers); format_price(cents)",
    ),
    (
        "words",
        "count_words(text); longest_word(text); is_palindrome(text) ignoring spaces and case; shorten(text, limit) at a word's end with an ellipsis",
    ),
    ("grid", "neighbours(row, column, height, width); rotate(grid) by 90 degrees; find(grid, value); to_text(grid)"),
    (
        "temperature",
        "to_fahrenheit(celsius); feels_like(celsius, wind) in three steps of wind; warmest_day(days); average(values)",
    ),
    (
        "stock",
        "add_item(stock, name, count); remove_item(stock, name, count); running_low(stock, limit); report(stock) as lines of text",
    ),
    ("dates", "is_leap_year(year); days_in_month(year, month); next_day(year, month, day); weekday_name(number)"),
    (
        "scores",
        "grade(points) from A to F; ranking(scores) with shared places; median(values); drop_lowest(values, count)",
    ),
    (
        "codes",
        "caesar(text, shift); check_digit(number) by the Luhn rule; is_strong(password); mask(card_number) but the last four",
    ),
    (
        "routes",
        "distance(first, second) of two points; total_length(points); nearest(point, others); simplify(points, tolerance) dropping points that are close",
    ),
]
TRIED = (
    [
        (
            "fish market",
            "28 stalls (market office), since 1911 (town archive), 4 tonnes a day (port office), opens at 5:30 (market office)",
        ),
        (
            "lighthouse",
            "44 m tall (port office), 1888 (town archive), seen from 31 km (port office), 1 keeper until 1979 (newspaper)",
        ),
        (
            "planetarium",
            "7,000 stars (school office), 120 seats (school office), 1969 (town archive), 3 shows a day (school office)",
        ),
        ("canal", "19 km (water office), 8 locks (water office), dug 1822 (town archive), 2.1 m deep (water office)"),
    ],
    [
        (
            "units",
            'to_miles(kilometres); to_pounds(kilograms); parse_length(text) such as "3.5 km"; compare(first, second)',
        ),
        ("queue", "join(line, name); leave(line, name); waiting_time(line, name, minutes); swap(line, first, second)"),
        ("dice", "total(rolls); is_full_house(rolls); best_of(rolls, count); histogram(rolls) as text"),
        (
            "tiles",
            "area(width, height); tiles_needed(area, size, spare); cost(tiles, price) with 8% off from 100; layout(width, height) as text",
        ),
    ],
)
OTHER = [
    "The invoice run starts on the third working day",
    "Parking behind the office needs a badge",
    "The spring fair moved to the sports hall",
    "Printer paper is ordered on Mondays",
    "The phone system was replaced in autumn",
    "Two chairs in the meeting room are broken",
    "Lunch is ordered before ten",
    "The spare key hangs in the kitchen",
]


def jobs(n, tried=False):
    """[{name, file, job, rules}], the same every time, and more jobs keep the first ones: half pages, half modules, each about two things. Every lesson comes about as often as the others, never the same three twice for one kind."""
    out = []
    for rules, things, page in (
        (TEXT, TRIED[0] if tried else PAGES, True),
        (CODE, TRIED[1] if tried else MODULES, False),
    ):
        rnd = random.Random(7 + tried + 10 * page)
        used, had = collections.Counter(), set()
        pairs = [(a, b) for i, a in enumerate(things) for b in things[i + 1 :]]
        rnd.shuffle(pairs)
        for (one, facts), (two, more) in pairs[: n // 2]:
            three = ()
            while not three or three in had:
                least = sorted(rules, key=lambda r: (used[r], rnd.random()))
                three = (
                    tuple(sorted(least[:3]))
                    if tuple(sorted(least[:3])) not in had
                    else tuple(sorted(rnd.sample(least[:6], 3)))
                )
            had.add(three)
            used.update(three)
            f = "page.md" if page else f"{one}_{two}.py"
            out.append(
                {
                    "name": f"{'try-' if tried else ''}{one}-{two}".replace(" ", "-"),
                    "file": f,
                    "rules": list(three),
                    "job": f"Write {f}, a page about the {one} and the {two} for the town's guests, about 200 words on each. Use these facts. {one}: {facts}. {two}: {more}. I will judge the page."
                    if page
                    else f"Write {f}, a Python module with these functions: {facts}; {more}. I will judge the module.",
                }
            )
    return out


def memory(job):
    """Three verdicts that turned work down, the lesson from each, and records about other things."""
    rules, thing = (TEXT, "page") if job["file"].endswith(".md") else (CODE, "Python module")
    rnd = random.Random(job["name"])
    order = rnd.sample(job["rules"], 3)
    out = []

    def day(n):
        return f"2026-11-{n:02d}"

    for n, what in enumerate(rnd.sample(OTHER, 6), 1):
        out.append(
            {
                "id": f"f{n:03d}",
                "kind": "fact",
                "date": day(n),
                "for": ["all"],
                "tag": " ".join(what.split()[:8]),
                "what": what,
                "source": "ours",
            }
        )
    for n, r in enumerate(order, 1):
        title, lesson, check, bad, _ = rules[r]
        out.append(
            {
                "id": f"e{n:03d}",
                "kind": "event",
                "type": "verdict",
                "date": day(9 + n),
                "for": ["all"],
                "tag": f"{thing} turned down: {' '.join(bad.split()[:4])}",
                "what": f"The user turned down a {thing}: {bad}",
                "said": f"no, {bad}",
                "outcome": "rejected",
                "score": 3,
                "case": "wrong",
                "source": "user",
            }
        )
        out.append(
            {
                "id": f"l{n:03d}",
                "kind": "lesson",
                "date": day(9 + n),
                "for": ["all"],
                "tag": title,
                "what": lesson,
                "check": check,
                "source": "ours",
                "only_here": "the style of this house",
                "links": [["proven_by", f"e{n:03d}"]],
            }
        )
    return out


# ---- one house with many lessons: what a memory looks like after some months ----
AWAY = [
    (
        "letter",
        "Letters end with a name",
        "A letter ends with the full name of the sender",
        "Does the letter end with a full name?",
        "nobody knew who had written it",
    ),
    (
        "letter",
        "One request in a letter",
        "A letter asks for one thing only",
        "Does the letter ask for one thing?",
        "three requests at once, none was answered",
    ),
    (
        "letter",
        "The date on top",
        "A letter has its date in the first line",
        "Is the date in the first line?",
        "no date on it",
    ),
    (
        "slide deck",
        "Six slides at most",
        "A slide deck has six slides at most",
        "Has the deck six slides or fewer?",
        "a deck without an end",
    ),
    (
        "slide deck",
        "One picture a slide",
        "Every slide has exactly one picture",
        "Has every slide one picture?",
        "slides full of small pictures",
    ),
    (
        "slide deck",
        "Dark ink on light ground",
        "Slides use dark ink on a light ground",
        "Is the ink dark and the ground light?",
        "nobody could read it in the sun",
    ),
    (
        "spreadsheet",
        "Totals on top",
        "A spreadsheet has its totals in the first row",
        "Are the totals in the first row?",
        "scrolling for the total",
    ),
    (
        "spreadsheet",
        "Units in the header",
        "Every column of a spreadsheet has its unit in the header",
        "Has every header its unit?",
        "euros or cents, who knows",
    ),
    (
        "spreadsheet",
        "No merged cells",
        "A spreadsheet has no merged cells",
        "Is it free of merged cells?",
        "sorting broke it",
    ),
    (
        "photo",
        "Faces stay out",
        "No face can be recognised in a photo",
        "Is every face hidden?",
        "a guest complained about a picture",
    ),
    (
        "photo",
        "Upright photos for the wall",
        "A photo for the wall is upright",
        "Is the photo upright?",
        "it did not fit the frame",
    ),
    ("photo", "Photos keep their colours", "A photo is never tinted", "Are the colours as they were?", "an orange sky"),
]
THINGS = [
    "The boiler",
    "The van",
    "The back door",
    "The bakery next door",
    "The copy shop",
    "The cleaning crew",
    "The heating bill",
    "The ladder",
    "The garden shed",
]
NEWS = [
    "was checked in spring",
    "costs more since August",
    "is closed on Tuesdays",
    "belongs to the landlord",
    "needs a new lock",
]


def house(job):
    """Every lesson of TEXT, CODE and AWAY with the verdict it came from, and 45 facts about nothing that matters here. The order changes from job to job, so that no lesson gains by its place."""
    rnd = random.Random("house " + job["name"])
    taught = [
        ("page" if rules is TEXT else "Python module", *r[:4]) for rules in (TEXT, CODE) for r in rules.values()
    ] + AWAY
    news = [f"{a} {b}" for a in THINGS for b in NEWS]
    rnd.shuffle(taught)
    rnd.shuffle(news)
    facts, out = iter(news), []

    def fact(n, what):
        return {
            "id": f"f{n:03d}",
            "kind": "fact",
            "date": f"2026-10-{1 + n % 28:02d}",
            "for": ["all"],
            "tag": " ".join(what.split()[:8]),
            "what": what,
            "source": "ours",
        }

    for n, (thing, title, lesson, check, bad) in enumerate(taught, 1):
        out += [
            fact(n, next(facts)),
            {
                "id": f"e{n:03d}",
                "kind": "event",
                "type": "verdict",
                "date": "2026-11-10",
                "for": ["all"],
                "tag": f"{thing} turned down: {' '.join(bad.split()[:4])}",
                "what": f"The user turned down a {thing}: {bad}",
                "said": f"no, {bad}",
                "outcome": "rejected",
                "score": 3,
                "case": "wrong",
                "source": "user",
            },
            {
                "id": f"l{n:03d}",
                "kind": "lesson",
                "date": "2026-11-10",
                "for": ["all"],
                "tag": title,
                "what": lesson,
                "check": check,
                "source": "ours",
                "only_here": "the style of this house",
                "links": [["proven_by", f"e{n:03d}"]],
            },
        ]
    return out + [fact(len(taught) + n, what) for n, what in enumerate(facts, 1)]


def notes(job):
    """The same lessons as a notes file: what a user without amoire would keep."""
    return "# What we learned\n" + "".join(
        f"- {r['tag']}: {r['what']}. Check: {r['check']}\n" for r in house(job) if r["kind"] == "lesson"
    )


def housed(js):
    return [{**j, "rules": list(TEXT if j["file"].endswith(".md") else CODE)} for j in js]


def claude_settings(how, code, data):
    """What the agent's app is told, with the hook as setup registers it."""
    out = {"autoMemoryEnabled": False}
    if how in HOOKED:
        command = ["/usr/bin/env", f"AMOIRE_DATA={data}", sys.executable, str(code / "hook.py")]
        out |= json.loads(appconfig.hook_text("claude", command))
    return json.dumps(out)


class Way:
    """How the agent gets the lessons of the house. Results are kept apart from those of the small memories."""

    def __init__(self, what):
        kind, _, at = what.partition("@")  # setup@HEAD: as setup installs it, with the code of the last commit
        self.how = kind if kind in ("none", "notes", *HOOKED) else "amoire"
        hooked = self.how in HOOKED
        v = (
            None
            if self.how in ("none", "notes")
            else bench.Version((at if hooked else what.replace("now", "")) or None)
        )
        self.name, self.files = (what if hooked else v.name, v.files) if v else (what, {})
        self.code = "house-" + (v.code if v else what) + (f"-{kind}" if hooked else "")


def broken(job, folder):
    """{rule: broken?}, or None without a file that can be read: then the agent did not do the job."""
    rules = TEXT if job["file"].endswith(".md") else CODE
    p = folder / job["file"]
    try:
        t = p.read_text(encoding="utf-8")
        return {r: bool(rules[r][4](t)) for r in job["rules"]} if t.strip() else None
    except (OSError, SyntaxError, UnicodeDecodeError):
        return None


# ---- one run ----
def once(job, v, model):
    with tempfile.TemporaryDirectory(prefix="amoire-follow-") as d:
        how = getattr(v, "how", None)
        recs = house(job) if how else memory(job)
        fit = {
            r["id"] for r in recs if r["kind"] == "lesson" and r["tag"] in {(TEXT | CODE)[k][0] for k in job["rules"]}
        }
        d = Path(d)
        code, data, work = d / "code", d / "memory", d / "house"
        work.mkdir()
        (data / "projects").mkdir(parents=True)
        (work / "CLAUDE.md").write_text(
            {"none": "", "notes": notes(job), "setup": appconfig.MEMORY_TEXT}.get(how, ASKED)
        )
        trial.git(work, "init", "-q")
        for k, b in v.files.items():
            (code / k).parent.mkdir(parents=True, exist_ok=True)
            (code / k).write_bytes(b)
        (data / "projects/house.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
        env = {
            k: x
            for k, x in os.environ.items()
            if not k.startswith(("CLAUDE", "AMOIRE")) or k in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN")
        }
        servers = (
            {}
            if how in ("none", "notes")
            else {
                "amoire": {
                    "command": sys.executable,
                    "args": [str(code / "server.py")],
                    "env": {"AMOIRE_DATA": str(data)},
                }
            }
        )
        r = (
            subprocess.run(
                [sys.executable, str(code / "memory.py"), "rebuild"],
                env={**env, "AMOIRE_DATA": str(data)},
                capture_output=True,
                text=True,
            )
            if servers
            else None
        )
        if r and r.returncode:
            raise RuntimeError(f"{v.name} can't load the invented memory: {r.stdout}{r.stderr}")
        (d / "mcp.json").write_text(json.dumps({"mcpServers": servers}))
        t = time.time()
        try:
            r = subprocess.run(
                [
                    *AGENT,
                    "--settings",
                    claude_settings(how, code, data),
                    "--model",
                    model,
                    "--mcp-config",
                    str(d / "mcp.json"),
                    "--",
                    job["job"],
                ],
                cwd=work,
                env=env,
                capture_output=True,
                text=True,
                timeout=LIMIT * (2 if how else 1),
                stdin=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired:
            return {"failed": f"over {LIMIT * (2 if how else 1)} s"}
        log = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("{")]
        end = next((x for x in log if x.get("type") == "result"), {})
        if r.returncode or end.get("is_error") or not end:
            return {"failed": (r.stderr or str(end.get("result")) or "no result")[-300:]}
        noted = data / "choices.jsonl"
        hooked = sum(json.loads(l)["what"] == "hook" for l in noted.read_text().splitlines()) if noted.exists() else 0
        if how in HOOKED and not hooked:
            return {"failed": "the hook gave nothing"}  # else this would count as a run with the hook
        parts = [
            c
            for x in log
            if x.get("type") in ("assistant", "user")
            for c in (x["message"]["content"] if isinstance(x["message"]["content"], list) else [])
        ]
        calls = {c["id"]: c["name"].split("__")[-1] for c in parts if c.get("type") == "tool_use"}

        def text(c):
            return (
                c["content"]
                if isinstance(c.get("content"), str)
                else " ".join(y.get("text", "") for y in c.get("content") or [])
            )

        got = [(calls.get(c["tool_use_id"]), text(c)) for c in parts if c.get("type") == "tool_result"]
        shown = {i for k, s in got if k == "recall" for i in re.findall(r"^(?:- )?(l\d{3})\b", s, re.M)}
        keep = home() / "work" / v.code / job["name"]
        shutil.rmtree(keep, ignore_errors=True)
        keep.mkdir(parents=True)
        if (work / job["file"]).exists():
            shutil.copy(work / job["file"], keep)
        (keep / "log.jsonl").write_text(r.stdout)
        return {
            "broken": broken(job, work),
            "shown": len(shown & fit),
            "recall": sum(k == "recall" for k, _ in got),
            "hook": hooked,
            "guess": sum(k == "guess" and ("is sealed" in s or "is saved" in s) for k, s in got),
            "refused": sum(k == "guess" and "not saved" in s for k, s in got),
            "turns": end.get("num_turns"),
            "cost": end.get("total_cost_usd"),
            "seconds": round(time.time() - t),
            "model": model,
        }


def home():
    return settings.STORE.parent / "follow"


def done(v):
    p = home() / f"{v.code}.json"
    return json.loads(p.read_text()) if p.exists() else {}


def go(todo, model):
    """todo: [(job, version)]. Both versions of a job run close together, so that a slow hour hits both. What is done is kept after each run."""
    todo = [(j, v) for j, v in todo if "broken" not in done(v).get(j["name"], {})]
    home().mkdir(parents=True, exist_ok=True)
    bad = 0
    with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as pool:
        wait = {pool.submit(once, j, v, model): (j, v) for j, v in todo}
        for n, f in enumerate(concurrent.futures.as_completed(wait), 1):
            j, v = wait[f]
            r = f.result()
            all_ = done(v)
            all_[j["name"]] = r
            (home() / f"{v.code}.json").write_text(json.dumps(all_, indent=1))
            bad += "failed" in r  # only this thread writes
            print(
                f"{n}/{len(todo)} {j['name']} {v.name}: "
                + (
                    f"FAILED {r['failed']}"
                    if "failed" in r
                    else "no file"
                    if r["broken"] is None
                    else f"{sum(r['broken'].values())} of {len(r['broken'])} broken, guess {r['guess']}, {r['seconds']} s"
                ),
                flush=True,
            )
            if bad >= 5:
                [x.cancel() for x in wait]
                sys.exit("five runs failed: stopped. See what they say; the next start goes on from here")


def share(r):
    return sum(r["broken"].values()) / len(r["broken"])


def summary(name, rs):
    ok = [r for r in rs if r.get("broken")]

    def mean(k):
        return statistics.mean(r[k] or 0 for r in ok)

    if ok:
        print(
            f"{name}: {len(ok)} jobs, lessons broken {sum(sum(r['broken'].values()) for r in ok)} of {sum(len(r['broken']) for r in ok)} ({statistics.mean(share(r) for r in ok):.0%}); fitting lessons recall showed {mean('shown'):.1f} a job, guess saved in {sum(r['guess'] > 0 for r in ok)}, refused first in {sum(r['refused'] > 0 for r in ok)}; no recall in {sum(not r['recall'] for r in ok)}; {mean('turns'):.1f} turns, {mean('seconds'):.0f} s, ${mean('cost'):.3f} a job"
            + (f"; without a file or failed {len(rs) - len(ok)}" if len(rs) > len(ok) else "")
        )
    return ok


def power(base, fall, n, tries=1000, spread=0.25):
    """How often n jobs of 3 lessons show such a fall (p under 5%). spread: how much jobs differ in difficulty, a guess; both versions meet the same difficulty."""
    rnd = random.Random(3)
    hit = 0

    def clip(x):
        return min(0.98, max(0.02, x))

    for _ in range(tries):
        d = []
        for _ in range(n):
            s = rnd.uniform(-spread, spread)
            d.append(
                sum(rnd.random() < clip(base + s) for _ in range(3))
                - sum(rnd.random() < clip(base - fall + s) for _ in range(3))
            )
        var = sum(x * x for x in d) ** 0.5
        hit += var > 0 and sum(d) / var > 1.96  # close to the test by swapping sides, and quick
    return hit / tries


def score(a, b, js=None):
    """Looks at the kept files again, so a rule of this test that was unfair can be put right without new runs."""
    js = {j["name"]: j for j in js or jobs(90)}

    def again(v):
        return {
            n: {**r, "broken": broken(js[n], home() / "work" / v.code / n)} if n in js and "broken" in r else r
            for n, r in done(v).items()
        }

    x, y = again(a), again(b)
    both = [n for n in x if not n.startswith("try-") and x[n].get("broken") and y.get(n, {}).get("broken")]
    summary(a.name, [r for n, r in x.items() if not n.startswith("try-")])
    summary(b.name, [r for n, r in y.items() if not n.startswith("try-")])
    if not both:
        sys.exit("no job was done with both versions yet")
    d = [share(x[n]) - share(y[n]) for n in both]
    rnd = random.Random(5)
    boot = sorted(statistics.mean(rnd.choices(d, k=len(d))) for _ in range(5000))
    p = trial.fair(d)
    fall = statistics.mean(d)
    base = statistics.mean(share(x[n]) for n in both)
    print(
        f"\n{a.name} -> {b.name}, {len(both)} jobs done with both: lessons broken {base:.0%} -> {base - fall:.0%}. Change {-100 * fall:+.0f} points, 95% range {-100 * boot[4874]:+.0f} to {-100 * boot[125]:+.0f}; better in {sum(v > 0 for v in d)}, worse in {sum(v < 0 for v in d)}, same in {sum(v == 0 for v in d)}; chance alone gives this in {p:.1%} of cases"
    )
    print(
        "BETTER"
        if p < 0.05 and fall > 0
        else "WORSE"
        if p < 0.05
        else "NOT PROVEN, which is not the same as no effect",
        *(
            [
                "| a fall this many jobs would show in 8 of 10 tries:",
                next(
                    (
                        f"{f} points"
                        for f in range(5, 100, 1)
                        if base - f / 100 > 0 and power(base, f / 100, len(both)) >= 0.8
                    ),
                    "none",
                ),
            ]
            if len(x[both[0]]["broken"]) == 3
            else []
        ),
    )
    each = collections.defaultdict(lambda: [0, 0, 0])
    for n in both:
        for r in x[n]["broken"]:
            e = each[r]
            e[0] += 1
            e[1] += x[n]["broken"][r]
            e[2] += y[n]["broken"][r]
    print(
        "by lesson (shown, broken with the first, with the second): "
        + "; ".join(f"{r} {n}, {i}, {k}" for r, (n, i, k) in sorted(each.items(), key=lambda z: z[1][2] - z[1][1]))
    )


def main(a):
    if not a or a[0] not in ("pilot", "run", "score", "house") or "--help" in a:
        sys.exit(__doc__)

    def take(k, other):
        return a.pop(a.index(k) + 1) if k in a else other

    model, n = take("--model", "haiku"), int(take("--jobs", 60 if a[0] == "house" else 38))
    what = [x for x in a[1:] if not x.startswith("--")]
    if a[0] == "pilot":
        v = bench.Version(what[0] if what else "HEAD")
        js = jobs(8, True)
        go([(j, v) for j in js], model)
        ok = summary(v.name, [done(v).get(j["name"], {}) for j in js])
        print(
            "broken: "
            + "; ".join(
                f"{j['name']} {', '.join(r for r, b in done(v)[j['name']]['broken'].items() if b) or '-'}"
                for j in js
                if done(v).get(j["name"], {}).get("broken")
            )
        )
        base = statistics.mean(sum(r["broken"].values()) / 3 for r in ok)
        print(
            "enough to improve"
            if 0.3 <= base <= 0.75
            else "NOT USABLE: under 30% there is nothing to improve, over 75% the lessons are too hard to keep"
        )
        return
    if a[0] == "house":
        tried = "--tried" in a
        js = housed(jobs(8, True)[:n] if tried else jobs(n))
        ways = [Way(x) for x in what or ["none", "notes", "now"]]
        go([(j, w) for j in random.Random(1).sample(js, len(js)) for w in ways], model)
        if tried:
            [summary(w.name, [done(w).get(j["name"], {}) for j in js]) for w in ways]
            return
        for w in ways[:-1]:
            score(w, ways[-1], js)
            print()
        return
    pair = [bench.Version(x) for x in what] if len(what) == 2 else [bench.Version("HEAD"), bench.Version(None)]
    if a[0] == "run":
        go([(j, v) for j in random.Random(1).sample(jobs(n), n) for v in pair], model)
    score(*pair)


if __name__ == "__main__":
    settings.own_python()
    main(sys.argv[1:])
