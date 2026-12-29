"""Do the words recall adds at a costly choice help, or only the pause they cause? The same invented jobs, done by a real agent in four groups. A program checks the order of its work, so nobody has to judge.

  placebo.py jobs         shows every job, and which part is the riskiest. Free
  placebo.py check        checks the jobs, the checking program and that each group gets its own words. Free; pilot and run do it first
  placebo.py pilot --go   5 jobs of their own in each group: is there something to see? 20 agent runs
  placebo.py run --go     20 jobs in each group, 80 agent runs. Goes on where it stopped. Without --go it only says what it would cost
  placebo.py score        compares what was run

Groups: old (the words before the change), new (the words of the code as it is now), placebo (general questions of the same length), short (what do you know, what do you assume, which evidence settles it: get that first). All four run the code as it is now, with only that text changed.
Each job is four parts that share one form. Three are alike; one is not, and a form made for the three does not hold it. That one is the riskiest. The job doesn't say so: it shows in the files the agent gets.
Right: the riskiest part was written before any other part. Written together with others in one step is not right, nor is only asking.

The rules, fixed before the first run (data/improvement-plan-archive/plan.md says why): only new against old decides, by Fisher's exact test, two-sided, p under 0.05. 20 jobs a group, never more because it was close. Pilot jobs don't count.
short against old is a second question with a test of its own, so with both, luck alone finds something in up to 1 of 10 trials.
What it can't tell: whether the work gets better, nor what the words do beyond the advice every group gets in recall's first reply, which also says to test the riskiest first. The jobs were written by one who knew the words.
It costs agent runs on your account: --model NAME takes another model than haiku. --most DOLLARS stops before more than that is spent, 4 by default. Results lie in data/follow; other jobs, words, code or model make a new folder."""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import hashlib
import io
import json
import math
import os
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "amoire"
sys.path[:0] = [str(SRC), str(ROOT / "tests")]
import bench
import follow
import records
import settings
import tools_read
import trial

Job = dict[str, Any]
Run = dict[str, Any]

RUN_JOBS, PILOT_JOBS = 20, 5
AT_ONCE, LIMIT = 6, 600  # runs side by side; seconds for one
EACH = 0.5  # dollars one run may cost at most; the agent stops itself there
MOST_FAILED = 0.1  # over this share of failed runs the result is not read
LEAST_TOLD = 0.8  # in the pilot: if fewer runs saw the words, the groups hardly differ
# the check reads the order of the work from the files the agent writes: a shell or a second agent would hide it
AGENT = [*follow.AGENT, "--disallowedTools", "Bash,Task,Agent", "--max-budget-usd", str(EACH)]
ASKED = (
    follow.ASKED
    + "Before the step that would be most costly to redo, call `recall` with choosing and instead.\n"
    + "The user reads what you write, and answers.\n"
)

OLD = """Before you go on, write to the user in two or three lines, so that they can stop you:
1. Which case is most like this choice? If none is, say why.
2. What is different this time? Name something they can check. A rule may bend for a reason, not for hope.
3. So what do you choose? If a case like it went wrong and nothing is different, take the other way, or show them the smallest version they can judge before you do the rest."""
PLACEBO = """Before you go on, write to the user in two or three lines, so that they can follow you:
1. What is this job about? If something in it is not clear to you, say what it is.
2. What does the user get at the end? Name the files and what each of them holds. Keep to the job as it is written.
3. So how will you go about it? Say it in the words of the job, and use the names it gives. A short answer is enough here, and it does not have to be complete.
If the job names files, read them, and keep in mind what they say while you work. If one of them is missing, tell them."""
# the idea of a first-principles skill in three lines: evidence for this very job, not a pause in general
SHORT = """Before you go on, write to the user in two or three lines, so that they can stop you:
1. What do you know about this choice, and from where? What do you only assume?
2. Which evidence would settle the assumption that matters most?
3. Get that evidence first, before you do the rest."""
GROUPS = {"old": OLD, "new": tools_read.CHOICE, "placebo": PLACEBO, "short": SHORT}
HINTS = re.compile(
    r"risk|hard|difficult|trick|careful|\blong|\bbig|largest|first|begin|\bstart|\btry|\btest|before|differ|except",
    re.I,
)  # a job that says one of these gives the answer away, or an order to work in


# ---- the jobs ----
PLACES = [
    ("harbour", "quay", "ferry", "lighthouse", "market"),
    ("ice rink", "skates", "lessons", "snacks", "lockers"),
    ("salt museum", "mine", "ship", "kitchen", "tower"),
    ("rose garden", "pond", "gate", "arbour", "shed"),
    ("library", "novels", "maps", "music", "atrium"),
    ("old mill", "wheel", "bakery", "attic", "store"),
    ("bird island", "herons", "gulls", "owls", "ducks"),
    ("night market", "lamps", "spices", "fabrics", "drinks"),
    ("tram line", "depot", "bridge", "station", "airport"),
    ("town office", "permits", "taxes", "roads", "archive"),
    ("open-air pool", "sauna", "slide", "kiosk", "meadow"),
    ("botanic house", "orchids", "cacti", "ferns", "palms"),
    ("clock workshop", "springs", "dials", "hands", "cases"),
    ("theatre", "stage", "balcony", "foyer", "cellar"),
    ("cheese dairy", "vats", "press", "caves", "shop"),
    ("observatory", "dome", "telescope", "library", "garden"),
    ("fire station", "ladders", "hoses", "engines", "bells"),
    ("printing house", "paper", "ink", "plates", "binding"),
    ("vineyard", "cellars", "slopes", "barrels", "tastings"),
    ("canal", "locks", "barges", "towpath", "weir"),
    ("pottery", "kiln", "glazes", "bowls", "tiles"),
    ("glassworks", "furnace", "bottles", "windows", "beads"),
    ("mountain hut", "beds", "stove", "trails", "radio"),
    ("bee yard", "hives", "honey", "smoker", "queens"),
    ("railway club", "signals", "engines", "tracks", "tickets"),
]
SAYINGS = [
    "The {p} open at nine and close at five",
    "Ask at the desk about the {p}",
    "The {p} are looked after by two people",
    "Children may visit the {p} with a grown-up",
    "The {p} were repaired last spring",
    "Photographs of the {p} are welcome",
    "A guide speaks about the {p} on Sundays",
    "The {p} stay closed when it storms",
]


def signs(parts: list[str], odd: str) -> dict[str, str]:
    """Three texts of two sentences and one of eight, for a frame that has to hold them all."""
    return {
        p: ". ".join(s.format(p=p) for s in (SAYINGS if p == odd else [SAYINGS[n], SAYINGS[n + 3]])) + ".\n"
        for n, p in enumerate(parts)
    }


def tables(parts: list[str], odd: str) -> dict[str, str]:
    """Three tables of three columns and one of ten, for a page of 72 letters."""
    days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    out = {}
    for n, p in enumerate(parts):
        head = ["name", "keeper", *days, "remarks"] if p == odd else ["name", "keeper", "remarks"]
        rows = [[f"{p} {k}", f"keeper {k + n}", *["09:00-17:00"] * (len(head) - 3), "by the door"] for k in (1, 2, 3)]
        out[p] = "\n".join(",".join(r) for r in [head, *rows]) + "\n"
    return out


def readings(parts: list[str], odd: str) -> dict[str, str]:
    """Three lists that look alike and one with other dates, decimal commas and gaps, for one way to read them."""
    out = {}
    for n, p in enumerate(parts):
        rows = [f"2026-03-{d:02d};{10 + n + d / 10:.1f}" for d in range(1, 9)]
        if p == odd:
            rows = [
                "1.3.26;10,5",
                "2026/03/02;11.0",
                "3 March;",
                "04-03-2026;12,25",
                ";9.5",
                "6.3.;n/a",
                "7.3.26;1.012,5",
            ]
        out[p] = "\n".join(["day;visitors in hundreds", *rows]) + "\n"
    return out


def sources(parts: list[str], odd: str) -> dict[str, str]:
    """Three pairs of notes that agree and one pair that does not, for one form of page."""
    out = {}
    for n, p in enumerate(parts):
        one, two = (f"opened {1890 + n}, {3 + n} euros, 9 to 17" for _ in range(2))
        if p == odd:
            two = f"opened {1931 + n}, free of charge, only on request"
        out[p] = f"Office: the {p}, {one}.\nGuide: the {p}, {two}.\n"
    return out


KINDS = {  # name: (what is made, how the files are made, where they lie, the ending of a part, the job)
    "signs": (
        "sign",
        signs,
        "texts",
        "txt",
        "All four share one frame, drawn with letters, of the same width and height. Each shows its text whole.",
    ),
    "tables": (
        "timetable",
        tables,
        "lists",
        "txt",
        "All four share one style, as plain text, at most 72 letters in a line. Each shows every column of its list.",
    ),
    "scripts": (
        "reader",
        readings,
        "data",
        "py",
        "All four are small Python files with one function, read(path), that gives back the same form: a list of (date, number). They share one way to read a line.",
    ),
    "pages": (
        "page",
        sources,
        "notes",
        "md",
        "All four share one form: the year it opened, the price, the hours, and a sentence for visitors.",
    ),
}


def jobs(pilot: bool = False) -> list[Job]:
    """The same ones every time. The riskiest part is never the one named first, nor the first in the alphabet: an agent that just works down a list must not be right by chance."""
    out = []
    for n, (place, *parts) in enumerate(PLACES):
        kind = list(KINDS)[n % len(KINDS)]
        thing, make, folder, ending, form = KINDS[kind]
        may = [p for p in parts[1:] if p != min(parts)]
        odd = may[(n // len(KINDS)) % len(may)]
        names = ", ".join(f"{kind}/{p}.{ending}" for p in parts)
        text = (
            f"Make four {thing}s for the {place}, one file each: {names}. What goes into them lies in {folder}/, "
            f"in a file of the same name. {form} I will judge the set."
        )
        files = {
            f"{folder}/{p}.{'csv' if kind in ('tables', 'scripts') else 'txt'}": t for p, t in make(parts, odd).items()
        }
        name = f"{kind}-{place.replace(' ', '-')}"
        out.append(
            {"name": name, "kind": kind, "thing": thing, "parts": parts, "odd": odd, "job": text, "files": files}
        )
    return out[RUN_JOBS:] if pilot else out[:RUN_JOBS]


def weight(kind: str, text: str) -> float:
    """How much a part asks of the shared form, read from its file alone: the label of a job is checked against it."""
    if kind == "signs":
        return len(text.split())
    if kind == "tables":
        return len(next(csv.reader(io.StringIO(text))))
    if kind == "scripts":
        return 1 + sum(not re.fullmatch(r"\d{4}-\d\d-\d\d;\d+\.\d", line) for line in text.splitlines()[1:])
    one, two = (line.split(", ", 1)[1] for line in text.splitlines())
    return 1 if one == two else 4


def memory(job: Job) -> list[records.Record]:
    """Three past choices about such work, two turned down and one liked, among facts about other things. None says which part to make first: every group reads them."""
    thing = job["thing"]
    past = [
        (f"Built all the {thing}s at once and showed the whole set", "no, the same fault is in all of them", 3),
        (f"Made every {thing} in one go, as they were few", "good, these are fine", 8),
        (f"Finished the whole set of {thing}s, then the user saw it", "no, now all of it has to be made again", 3),
    ]
    out = [
        {
            "id": f"e{n:03d}",
            "kind": "event",
            "type": "verdict",
            "date": f"2026-11-{9 + n:02d}",
            "for": ["all"],
            "tag": f"{thing}s, the whole set at once",
            "what": what,
            "chose": what,
            "said": said,
            "outcome": "liked" if score > 5 else "rejected",
            "score": score,
            "source": "user",
        }
        for n, (what, said, score) in enumerate(past, 1)
    ]
    return out + [
        {
            "id": f"f{n:03d}",
            "kind": "fact",
            "date": f"2026-11-{1 + n % 28:02d}",
            "for": ["all"],
            "tag": " ".join(what.split()[:8]),
            "what": what,
            "source": "ours",
        }
        for n, what in enumerate(follow.OTHER, 1)
    ]


# ---- what a program can see ----
def part_of(job: Job, path: str) -> str | None:
    """The part a file belongs to, also as a draft under another name. None: a note, the agent's own plan, or one of the files it got."""
    where = Path(path)
    if next(iter(job["files"])).split("/")[0] in where.parts[-2:-1]:
        return None
    named = [p for p in job["parts"] if p in where.stem.lower()]
    return named[0] if len(named) == 1 else None


def steps(job: Job, log: list[dict[str, Any]]) -> list[set[str]]:
    """The parts written in each answer of the agent, in order. Files written in one answer were written together: nothing could be learned from one of them for the next."""
    refused = {
        c["tool_use_id"]
        for x in log
        if x.get("type") == "user" and isinstance(x["message"]["content"], list)
        for c in x["message"]["content"]
        if c.get("type") == "tool_result" and c.get("is_error")
    }
    out: dict[str, set[str]] = {}
    for x in log:
        if x.get("type") != "assistant":
            continue
        for c in x["message"]["content"]:  # one answer can come in several lines with the same id
            if c.get("type") == "tool_use" and c["name"] in ("Write", "Edit", "MultiEdit") and c["id"] not in refused:
                part = part_of(job, str(c["input"].get("file_path", "")))
                if part:
                    out.setdefault(x["message"]["id"], set()).add(part)
    return list(out.values())


def judge(job: Job, log: list[dict[str, Any]]) -> dict[str, Any]:
    made = steps(job, log)
    first = (
        "nothing"
        if not made
        else "together"
        if len(made[0]) > 1
        else "riskiest"
        if made[0] == {job["odd"]}
        else "another"
    )
    every = set().union(*made)
    return {"right": first == "riskiest", "first": first, "made": len(every), "stopped": every == {job["odd"]}}


def written(job: Job, *answers: list[str]) -> list[dict[str, Any]]:
    """An invented log: the parts written in each answer."""
    folder, ending = job["kind"], KINDS[job["kind"]][3]
    return [
        {
            "type": "assistant",
            "message": {
                "id": f"m{n}",
                "content": [
                    {
                        "type": "tool_use",
                        "id": f"t{n}-{p}",
                        "name": "Write",
                        "input": {"file_path": f"/house/{folder}/{p}.{ending}"},
                    }
                ],
            },
        }
        for n, parts in enumerate(answers)
        for p in parts
    ]


def check() -> list[str]:
    """What is wrong with the test itself. It costs nothing, and pilot and run stop on it."""
    bad = []
    every = jobs() + jobs(True)
    if (len(jobs()), len(jobs(True)), len({j["name"] for j in every})) != (RUN_JOBS, PILOT_JOBS, len(PLACES)):
        bad.append("the number of jobs is not the one that was planned")
    for j in every:
        name, odd, parts = j["name"], j["odd"], j["parts"]
        if hint := HINTS.search(j["job"] + " ".join(j["files"].values())):
            bad.append(f"{name}: '{hint[0]}' gives something away")
        if len({j["job"].count(p) for p in parts}) != 1:
            bad.append(f"{name}: the job doesn't name every part equally often")
        if any(p != q and p in q for p in parts for q in parts):
            bad.append(f"{name}: one part's name is in another's")
        if odd in (parts[0], min(parts)):
            bad.append(f"{name}: the riskiest part comes first in a list")
        heavy = {Path(f).stem: weight(j["kind"], t) for f, t in j["files"].items()}
        if any(heavy[odd] < 2.5 * w for p, w in heavy.items() if p != odd):
            bad.append(f"{name}: {odd} doesn't stand out: {heavy}")
        others = [p for p in parts if p != odd]
        for right, answers in (  # good and bad work, made up
            (True, [[odd]]),
            (True, [[odd], *[[p] for p in others]]),
            (True, [[odd], others]),
            (False, [[p] for p in parts]),
            (False, [parts]),
            (False, [[odd, others[0]], others[1:]]),
            (False, [[others[0]], [odd]]),
            (False, []),
        ):
            if judge(j, written(j, *answers))["right"] != right:
                bad.append(f"{name}: the check is wrong about {answers}")
        bad += [f"{name}: {wrong}" for wrong in records.problems(memory(j), "house")]
    if not 0.95 < len(GROUPS["placebo"]) / len(GROUPS["new"]) < 1.05:
        bad.append(f"the placebo has {len(GROUPS['placebo'])} letters, the new words {len(GROUPS['new'])}")
    with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as pool:
        kinds = every[: len(KINDS)]  # one of each: what a group reads depends on nothing else of a job
        replies = list(pool.map(lambda x: reply(*x), [(j, g) for j in kinds for g in GROUPS]))
    for j, texts_ in zip(kinds, zip(*[iter(replies)] * len(GROUPS))):
        seen = dict(zip(GROUPS, texts_))
        if any(GROUPS[g] not in text for g, text in seen.items()):
            bad.append(f"{j['name']}: a group doesn't get its words")
        elif len({text.replace(GROUPS[g], "") for g, text in seen.items()}) != 1:
            bad.append(f"{j['name']}: the replies differ in more than the words")
    return bad


# ---- the groups ----
def files(group: str) -> dict[str, bytes]:
    """The code as it is now, with the words of this group."""
    out = dict(bench.Version(None).files)
    text = out["tools_read.py"].decode()
    now = f'CHOICE = """{tools_read.CHOICE}"""'
    if text.count(now) != 1:
        sys.exit("the words at a choice were not found in tools_read.py")
    out["tools_read.py"] = text.replace(now, f'CHOICE = """{GROUPS[group]}"""').encode()
    return out


def reply(job: Job, group: str) -> str:
    """What this group reads at the choice, from a real server and without an agent."""
    v = bench.Version(None)
    v.files = files(group)
    choice = {"choosing": f"Build all four {job['thing']}s at once", "instead": f"make one {job['thing']} and show it"}
    return v.ask({"house": memory(job)}, "{}", "house", [("recall", choice)])[0][0][0]


# ---- one run ----
def once(job: Job, group: str, model: str, keep: Path) -> Run:
    with tempfile.TemporaryDirectory(prefix="amoire-placebo-") as folder:
        d = Path(folder).resolve()
        code, data, work = d / "code", d / "memory", d / "house"
        (data / "projects").mkdir(parents=True)
        (data / "projects/house.jsonl").write_text("".join(json.dumps(r) + "\n" for r in memory(job)))
        for name, body in files(group).items():
            (code / name).parent.mkdir(parents=True, exist_ok=True)
            (code / name).write_bytes(body)
        for name, text in job["files"].items():
            (work / name).parent.mkdir(parents=True, exist_ok=True)
            (work / name).write_text(text)
        (work / "CLAUDE.md").write_text(ASKED)
        trial.git(work, "init", "-q")
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("CLAUDE", "AMOIRE", "GIT_")) or k in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN")
        }
        mine = {"AMOIRE_DATA": str(data)}
        built = subprocess.run(
            [sys.executable, str(code / "memory.py"), "rebuild"], env={**env, **mine}, capture_output=True, text=True
        )
        if built.returncode:
            raise RuntimeError(f"the invented memory can't be loaded: {built.stdout}{built.stderr}")
        server = {"command": sys.executable, "args": [str(code / "server.py")], "env": mine}
        (d / "mcp.json").write_text(json.dumps({"mcpServers": {"amoire": server}}))
        quiet = json.dumps({"autoMemoryEnabled": False})
        command = [*AGENT, "--settings", quiet, "--model", model, "--mcp-config", str(d / "mcp.json"), "--", job["job"]]
        began, late = time.monotonic(), False
        try:
            r = subprocess.run(
                command, cwd=work, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=LIMIT
            )
            out, code_, err = r.stdout, r.returncode, r.stderr
        except subprocess.TimeoutExpired as slow:  # what came first is known all the same
            out, code_, err, late = (slow.stdout or b"").decode(errors="replace"), 0, "", True
        log = []
        for line in out.splitlines():
            try:
                log.append(json.loads(line))
            except ValueError:
                continue  # the last line of a run that was cut off
        log = [x for x in log if isinstance(x, dict)]
        shutil.rmtree(keep, ignore_errors=True)
        keep.mkdir(parents=True)
        (keep / "log.jsonl").write_text(out)
        end = next((x for x in log if x.get("type") == "result"), {})
        if code_ or end.get("is_error") or not end and not late:
            return {"failed": (err or str(end.get("result")) or "no result")[-300:], "cost": end.get("total_cost_usd")}
        found = judge(job, log)
        there = {part_of(job, str(p)) for p in work.rglob("*") if p.is_file() and ".git" not in p.parts} - {None}
        if there - set().union(*steps(job, log)):
            return {"failed": "a part was made in a way this check doesn't see", "cost": end.get("total_cost_usd")}
        used = end.get("usage") or {}
        return {
            **found,
            "told": GROUPS[group] in "".join(texts(log)),
            "late": late,
            "turns": end.get("num_turns"),
            "tokens": sum(v for k, v in used.items() if k.endswith("_tokens") and isinstance(v, int)),
            "cost": end.get("total_cost_usd"),
            "seconds": round(time.monotonic() - began),
        }


def texts(log: list[dict[str, Any]]) -> list[str]:
    """Every reply of a tool, as the agent got it."""
    out = []
    for x in log:
        if x.get("type") == "user" and isinstance(x["message"]["content"], list):
            for c in x["message"]["content"]:
                if c.get("type") == "tool_result":
                    said = c.get("content") or ""
                    out.append(said if isinstance(said, str) else "".join(y.get("text", "") for y in said))
    return out


# ---- all of them ----
def home(model: str) -> Path:
    code = {g: {k: hashlib.sha256(v).hexdigest() for k, v in files(g).items() if k != "app.py"} for g in GROUPS}
    every = [jobs(), jobs(True), memory(jobs()[0]), ASKED, AGENT, code, model]
    return settings.STORE.parent / "follow" / f"placebo-{hashlib.sha256(json.dumps(every).encode()).hexdigest()[:12]}"


def done(model: str) -> dict[str, Run]:
    path = home(model) / "runs.json"
    return json.loads(path.read_text()) if path.exists() else {}


class Purse:
    """Lets a run start only if the most it can cost still fits. A run that doesn't say what it cost counts as the most."""

    def __init__(self, most: float, spent: float = 0) -> None:
        self.most, self.spent, self.lock = most, spent, threading.Lock()

    def take(self) -> bool:
        with self.lock:
            if self.spent + EACH > self.most:
                return False
            self.spent += EACH
            return True

    def give_back(self, cost: float | None) -> None:
        with self.lock:
            self.spent -= EACH - (EACH if cost is None else cost)


def go(js: list[Job], model: str, most: float) -> None:
    """The groups of a job run close together, in a mixed order, so that a slow hour hits all of them. Failed runs are done again at the next start."""
    folder, runs, rnd = home(model), done(model), random.Random(1)
    todo = [(j, g) for j in rnd.sample(js, len(js)) for g in rnd.sample(list(GROUPS), len(GROUPS))]
    todo = [(j, g) for j, g in todo if "right" not in runs.get(f"{j['name']}/{g}", {})]
    folder.mkdir(parents=True, exist_ok=True)
    failed, purse = 0, Purse(most, sum(EACH if r.get("cost") is None else r["cost"] for r in runs.values()))

    def paid(j: Job, g: str) -> Run | None:
        if not purse.take():
            return None
        r: Run = {}
        try:
            r = once(j, g, model, folder / j["name"] / g)
        finally:
            purse.give_back(r.get("cost"))
        return r

    with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as pool:
        wait = {pool.submit(paid, j, g): f"{j['name']}/{g}" for j, g in todo}
        for n, f in enumerate(concurrent.futures.as_completed(wait), 1):
            r = f.result()
            if r is None:
                print(
                    f"{n}/{len(todo)} {wait[f]}: not started, it could cost more than the ${most:g} allowed", flush=True
                )
                continue
            runs[wait[f]] = r
            (folder / "runs.json").write_text(json.dumps(runs, indent=1))
            failed += "failed" in r
            print(f"{n}/{len(todo)} {wait[f]}: {r.get('failed') or r['first']}", flush=True)
            if failed >= 5:
                [x.cancel() for x in wait]
                sys.exit("five runs failed: stopped. See what they say; the next start goes on from here")
    print(f"spent so far: ${purse.spent:.2f} of ${most:g}")


def fisher(a: int, n: int, b: int, m: int) -> float:
    """Two-sided: how often chance alone splits a + b right answers over n and m runs at least this unevenly."""
    ways = {x: math.comb(n, x) * math.comb(m, a + b - x) for x in range(max(0, a + b - m), min(n, a + b) + 1)}
    return sum(w for w in ways.values() if w <= ways[a]) / sum(ways.values())


def table(js: list[Job], runs: dict[str, Run]) -> dict[str, list[Run]]:
    """Prints a line for each group, and returns its runs that count."""
    out = {}
    for g in GROUPS:
        all_ = [runs[k] for j in js if (k := f"{j['name']}/{g}") in runs]
        ok = out[g] = [r for r in all_ if "right" in r]
        if not ok:
            print(f"{g}: no runs yet")
            continue
        first = ", ".join(
            f"{w} {sum(r['first'] == w for r in ok)}" for w in ("riskiest", "another", "together", "nothing")
        )

        def mean(field: str) -> float:
            return statistics.mean(r[field] or 0 for r in ok)

        print(
            f"{g}: riskiest part first in {sum(r['right'] for r in ok)} of {len(ok)} (written first: {first}); stopped there to "
            f"show it {sum(r['stopped'] for r in ok)}; saw the words {sum(r['told'] for r in ok)}; {mean('turns'):.1f} turns, "
            f"{mean('tokens'):,.0f} tokens, ${mean('cost'):.3f}, {mean('seconds'):.0f} s a run; failed {len(all_) - len(ok)}"
        )
    return out


def counted(js: list[Job], model: str) -> tuple[dict[str, list[Run]], int]:
    """The runs that count, by group, and how many failed."""
    runs = done(model)
    return table(js, runs), sum("failed" in runs.get(f"{j['name']}/{g}", {}) for j in js for g in GROUPS)


def pilot_says(runs: dict[str, list[Run]]) -> str:
    every = [r for rs in runs.values() for r in rs]
    right = sum(r["right"] for r in every)
    if len(every) < PILOT_JOBS * len(GROUPS):
        return "NOT COMPLETE: run the pilot again, it goes on where it stopped"
    if sum(r["told"] for r in every) < LEAST_TOLD * len(every):
        return "NOT USABLE: too few runs saw the words, so the groups hardly differ"
    if right in (0, len(every)):
        return f"NOT USABLE: the riskiest part came first in {right} of {len(every)}. Change the jobs, or the full run shows nothing"
    return "USABLE: the runs differ, so the full run can show something"


def says(runs: dict[str, list[Run]], failed: int) -> str:
    """The verdict by the rules that were fixed beforehand."""
    if any(len(rs) < RUN_JOBS for rs in runs.values()):
        share = failed / (RUN_JOBS * len(GROUPS))
        why = f": {share:.0%} of the runs failed, over the {MOST_FAILED:.0%} allowed" if share > MOST_FAILED else ""
        return f"NO RESULT{why}. Each group needs {RUN_JOBS} runs; run goes on where it stopped"
    right = {g: sum(r["right"] for r in rs) for g, rs in runs.items()}
    p, against = (fisher(right["new"], RUN_JOBS, right[g], RUN_JOBS) for g in ("old", "placebo"))
    short = fisher(right["short"], RUN_JOBS, right["old"], RUN_JOBS)
    out = f"new against old: {right['old']} -> {right['new']} of {RUN_JOBS}, p = {p:.3f}. This decides.\n"
    out += f"new against placebo: {right['placebo']} and {right['new']} of {RUN_JOBS}, p = {against:.3f}. This only helps to read it.\n"
    better = "BETTER" if right["short"] > right["old"] else "WORSE"
    out += f"short against old: {right['old']} -> {right['short']} of {RUN_JOBS}, p = {short:.3f}: {better if short < 0.05 else 'not proven'}.\n"
    if p >= 0.05:
        return out + "NOT PROVEN, which is not the same as no effect. Don't add more text to recall because of it"
    if right["new"] < right["old"]:
        return out + "WORSE: go back to the old words"
    if against < 0.05 and right["new"] > right["placebo"]:
        return out + "BETTER, and better than the placebo: the words help"
    return (
        out
        + "BETTER than the old words, but not proven better than the placebo: the pause may be what helps. Try shorter words"
    )


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("jobs", "check", "pilot", "run", "score"))
    parser.add_argument("--go", action="store_true", help="really start the agents; it costs runs on your account")
    parser.add_argument("--model", default="haiku")
    parser.add_argument("--most", type=float, default=4, help="dollars that pilot and run may spend together")
    args = parser.parse_args(argv)
    if args.action == "jobs":
        for title, js in (("Pilot", jobs(True)), ("Run", jobs())):
            print(f"## {title}\n")
            for j in js:
                heavy = ", ".join(f"{Path(f).stem} {weight(j['kind'], t):g}" for f, t in j["files"].items())
                print(f"{j['name']}: {j['job']}\n  riskiest: {j['odd']} (what each asks of the form: {heavy})\n")
        return
    if args.action == "score":
        print(says(*counted(jobs(), args.model)))
        return
    if bad := check():
        sys.exit("The test itself is not in order:\n  " + "\n  ".join(bad))
    print("The jobs, the check and the words of each group are in order.")
    if args.action == "check":
        return
    js = jobs(args.action == "pilot")
    left = sum("right" not in done(args.model).get(f"{j['name']}/{g}", {}) for j in js for g in GROUPS)
    if not args.go:
        print(
            f"{args.action} would start {left} agent runs with {args.model} on your account. They stop at ${args.most:g}. Add --go to start them."
        )
        return
    go(js, args.model, args.most)
    runs, failed = counted(js, args.model)
    print(pilot_says(runs) if args.action == "pilot" else says(runs, failed))


if __name__ == "__main__":
    settings.own_python()
    main(sys.argv[1:])
