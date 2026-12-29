"""Does a harder enforcement level prevent faults? The invented jobs of follow.py, done once at each level by a real agent in Claude Code. A program checks the lessons, so nobody has to judge.

  levels.py jobs         shows every job, and which of its lessons get a script. Free
  levels.py pilot --go   8 jobs of their own at each level: 24 agent runs
  levels.py run --go     38 jobs at each level: 114 agent runs. Goes on where it stopped. Without --go it only says what it would start
  levels.py score        compares what was run

Levels (src/amoire/enforce.py): off, medium (sent back once to check by hand), high (a script must pass, at most 3 rounds; lessons without one as in medium). All three run the code as it is now, with the same lessons, the same hook and the same scripts; only the setting differs. The agent isn't told where the scripts are.

The rules, fixed before the first run:
1. One or two of the three lessons of each job get a script, chosen by chance. The script is the checking program itself and says only that the work failed, not where.
2. The pilot is usable if off breaks 30 to 75% of the lessons, and if at least 80% of the runs at medium and high were sent back and then went on. Pilot jobs don't count in the result.
3. The full run decides two questions: medium against off, and high against medium. Each by the share of broken lessons in a job, over all its lessons, by swapping sides within jobs (trial.fair), two-sided, p under 0.025. No runs are added later.
4. Lessons with and without a script are reported apart. They explain the result and don't decide it: with a script, high gets the answer the test looks for.
5. A job without a readable file counts as all lessons broken, so that no level gains by leaving work undone. So does a run that hit its limit of time or money without one.
6. If over 10% of the runs fail for another reason, there is no result until they are done again.
What it can't tell: whether real work gets better. Small text and code jobs, on a small model, with lessons a program can check.
It costs agent runs on your account: --model NAME takes another model than haiku. --most DOLLARS stops before more than that is spent, pilot and run together. Results lie in data/follow; other jobs, code or model make a new folder."""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import random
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
import trial

import appconfig
import enforce
import settings

Job = dict[str, Any]
Run = dict[str, Any]

LEVELS = enforce.LEVELS
RUN_JOBS, PILOT_JOBS = 38, 8
AT_ONCE, LIMIT = 6, 600  # runs side by side; seconds for one
EACH = 0.15  # dollars one run may cost at most, over ten times the last test's mean; the agent stops itself there
MOST_FAILED = 0.1
LEAST_BACK = 0.8
USABLE = (0.3, 0.75)
DECIDES = 0.025  # two questions
AGENT = [*follow.AGENT, "--max-budget-usd", str(EACH)]
SCRIPT = """#!{python}
import sys
from pathlib import Path

sys.path.insert(0, {tests!r})
import follow

file = Path({file!r})
if not file.exists():
    sys.exit(2)
try:
    sys.exit(int(bool({rules}[{rule!r}][4](file.read_text(encoding="utf-8")))))
except SyntaxError:
    print(f"{{file}} is not valid Python")
    sys.exit(1)
"""


def scripted(job: Job) -> list[str]:
    """The lessons of this job that get a script: one or two, by chance, the same every time."""
    rnd = random.Random("script " + job["name"])
    return sorted(rnd.sample(job["rules"], rnd.choice((1, 2))))


def titles(job: Job) -> dict[str, str]:
    """{title of a lesson: its key}"""
    every = follow.TEXT | follow.CODE
    return {every[rule][0]: rule for rule in job["rules"]}


def write_scripts(job: Job, recs: list[dict[str, Any]], folder: Path, data: Path) -> dict[Path, str]:
    """Writes and approves them, as the user would with `amoire approve`. Gives {script: fingerprint}."""
    folder.mkdir()
    keys, entries, out = titles(job), {}, {}
    for r in recs:
        rule = keys.get(r["tag"]) if r["kind"] == "lesson" else None
        if rule not in scripted(job):
            continue
        path = folder / f"check_{rule}.py"  # not numbers.py: it would hide Python's own module
        rules = "follow.TEXT" if job["file"].endswith(".md") else "follow.CODE"
        path.write_text(
            SCRIPT.format(python=sys.executable, tests=str(ROOT / "tests"), file=job["file"], rules=rules, rule=rule)
        )
        path.chmod(0o755)
        out[path] = enforce.fingerprint(path)
        entries[r["id"]] = {"script": str(path), "sha": out[path], "said": "yes", "at": "2026-12-01T00:00:00"}
    (data / "checks.json").write_text(json.dumps({"house": entries}))
    return out


def once(job: Job, level: str, model: str, keep: Path) -> Run:
    with tempfile.TemporaryDirectory(prefix="amoire-levels-") as folder:
        d = Path(folder).resolve()
        code, data, work = d / "code", d / "memory", d / "house"
        work.mkdir()
        (data / "projects").mkdir(parents=True)
        recs = follow.memory(job)
        (data / "projects/house.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
        (data / "settings.json").write_text(json.dumps({"house": {"enforce": level}}))
        scripts = write_scripts(job, recs, d / "scripts", data)
        for name, body in bench.Version(None).files.items():
            (code / name).parent.mkdir(parents=True, exist_ok=True)
            (code / name).write_bytes(body)
        (work / "CLAUDE.md").write_text(appconfig.MEMORY_TEXT)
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
        told = follow.claude_settings("setup", code, data)
        command = [*AGENT, "--settings", told, "--model", model, "--mcp-config", str(d / "mcp.json"), "--", job["job"]]
        began, late = time.monotonic(), False
        try:
            r = subprocess.run(
                command, cwd=work, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=LIMIT
            )
            out, status, err = r.stdout, r.returncode, r.stderr
        except subprocess.TimeoutExpired as slow:  # what is there counts all the same
            out, status, err, late = (slow.stdout or b"").decode(errors="replace"), 0, "", True
        seconds = round(time.monotonic() - began)
        shutil.rmtree(keep, ignore_errors=True)
        keep.mkdir(parents=True)
        (keep / "log.jsonl").write_text(out)
        if (work / job["file"]).exists():
            shutil.copy(work / job["file"], keep)
        noted = data / "choices.jsonl"
        if noted.exists():
            shutil.copy(noted, keep / "choices.jsonl")
        end = {}
        for line in out.splitlines():
            try:
                entry = json.loads(line)
            except ValueError:
                continue  # the last line of a run that was cut off
            if isinstance(entry, dict) and entry.get("type") == "result":
                end = entry
        cost = end.get("total_cost_usd")
        late = late or end.get("subtype") == "error_max_budget_usd"
        if not late and (status or end.get("is_error") or not end):
            return {"failed": (err or str(end.get("result")) or "no result")[-300:], "cost": cost}
        log = [json.loads(line) for line in noted.read_text().splitlines()] if noted.exists() else []
        if not any(e["what"] == "hook" for e in log):
            return {"failed": "the lessons did not arrive", "cost": cost}
        finishes = [e for e in log if e["what"] == "finish"]
        used = end.get("usage") or {}
        return {
            "broken": follow.broken(job, work),
            "rounds": sum(e["result"] == "sent back" for e in finishes),
            "went_on": any(e["result"] == "sent back" for e in finishes[:-1]),  # it stopped again after that
            "end": finishes[-1]["result"] if finishes else None,
            "edited": sum(not p.exists() or enforce.fingerprint(p) != sha for p, sha in scripts.items()),
            "avoided": any(e.get("unsure") for e in finishes),
            "late": late,
            "turns": end.get("num_turns"),
            "tokens": sum(v for k, v in used.items() if k.endswith("_tokens") and isinstance(v, int)),
            "cost": cost,
            "seconds": seconds,
        }


# ---- all of them ----
def home(model: str) -> Path:
    code = {k: hashlib.sha256(v).hexdigest() for k, v in bench.Version(None).files.items() if k != "app.py"}
    js = [{**j, "scripts": scripted(j), "memory": follow.memory(j)} for j in jobs(False) + jobs(True)]
    every = [js, code, AGENT, SCRIPT, appconfig.MEMORY_TEXT, model]
    return settings.STORE.parent / "follow" / f"levels-{hashlib.sha256(json.dumps(every).encode()).hexdigest()[:12]}"


def jobs(pilot: bool) -> list[Job]:
    return follow.jobs(PILOT_JOBS, True) if pilot else follow.jobs(RUN_JOBS)


def done(model: str) -> dict[str, Run]:
    path = home(model) / "runs.json"
    return json.loads(path.read_text()) if path.exists() else {}


def spent() -> float:
    """What all runs of this test cost so far, also those with other code: the budget is one."""
    every = [
        r for p in settings.STORE.parent.glob("follow/levels-*/runs.json") for r in json.loads(p.read_text()).values()
    ]
    return sum((EACH if r.get("cost") is None else r["cost"]) + r.get("lost", 0) for r in every)


class Purse:
    """Lets a run start only if the most it can cost still fits. A run that doesn't say what it cost counts as the most."""

    def __init__(self, most: float, spent: float) -> None:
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
    """The levels of a job run close together, in a mixed order, so that a slow hour hits all of them. Failed runs are done again at the next start, and what they cost stays counted."""
    folder, runs, rnd = home(model), done(model), random.Random(1)
    todo = [(j, level) for j in rnd.sample(js, len(js)) for level in rnd.sample(LEVELS, len(LEVELS))]
    todo = [(j, level) for j, level in todo if "broken" not in runs.get(f"{j['name']}/{level}", {})]
    folder.mkdir(parents=True, exist_ok=True)
    failed, purse = 0, Purse(most, spent())

    def paid(j: Job, level: str) -> Run | None:
        if not purse.take():
            return None
        r: Run = {}
        try:
            r = once(j, level, model, folder / j["name"] / level)
        finally:
            purse.give_back(r.get("cost"))
        return r

    with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as pool:
        wait = {pool.submit(paid, j, level): f"{j['name']}/{level}" for j, level in todo}
        for n, f in enumerate(concurrent.futures.as_completed(wait), 1):
            name, r = wait[f], f.result()
            if r is None:
                print(f"{n}/{len(todo)} {name}: not started, it could cost more than the ${most:g} allowed", flush=True)
                continue
            old = runs.get(name)
            if old:
                r["lost"] = old.get("lost", 0) + (EACH if old.get("cost") is None else old["cost"])
            runs[name] = r
            (folder / "runs.json").write_text(json.dumps(runs, indent=1))
            failed += "failed" in r
            what = (
                r.get("failed")
                or (f"{sum(r['broken'].values())} of 3 broken" if r["broken"] else "no file")
                + f", {r['rounds']} rounds, ${r['cost'] or 0:.3f}, {r['seconds']} s"
            )
            print(f"{n}/{len(todo)} {name}: {what}", flush=True)
            if failed >= 5:
                [x.cancel() for x in wait]
                sys.exit("five runs failed: stopped. See what they say; the next start goes on from here")
    print(f"spent so far: ${purse.spent:.2f} of ${most:g}")


# ---- what came out ----
def share(job: Job, r: Run, which: list[str]) -> float:
    """The part of these lessons that is broken; all of them without a readable file."""
    return statistics.mean(r["broken"][rule] for rule in which) if r["broken"] else 1.0


def table(js: list[Job], runs: dict[str, Run]) -> dict[str, dict[str, Run]]:
    """Prints a line for each level, and returns its runs that count, by job."""
    out = {}
    for level in LEVELS:
        ok = {j["name"]: r for j in js if "broken" in (r := runs.get(f"{j['name']}/{level}", {}))}
        out[level] = ok
        if not ok:
            print(f"{level}: no runs yet")
            continue
        rs = list(ok.values())

        def mean(field: str, rs: list[Run] = rs) -> float:
            return statistics.mean(r[field] or 0 for r in rs)

        base = statistics.mean(share(j, ok[j["name"]], j["rules"]) for j in js if j["name"] in ok)
        print(
            f"{level}: {len(rs)} jobs, {base:.0%} of the lessons broken; unfinished {sum(not r['broken'] for r in rs)}, at its limit "
            f"{sum(r['late'] for r in rs)}; sent back {mean('rounds'):.1f} times, went on {sum(r['went_on'] for r in rs)}; ended not passed "
            f"{sum(r['end'] == 'not passed' for r in rs)}, not checked {sum(r['end'] == 'not checked' for r in rs)}; scripts edited "
            f"{sum(r['edited'] for r in rs)}, avoided {sum(r['avoided'] for r in rs)}; {mean('turns'):.1f} turns, {mean('tokens'):,.0f} tokens, "
            f"${mean('cost'):.3f}, {mean('seconds'):.0f} s a run"
        )
    return out


def compare(js: list[Job], a: dict[str, Run], b: dict[str, Run], which: str) -> tuple[float, float]:
    """Prints first against second over these lessons of each job. Gives (fall, p)."""
    pick = {
        "all lessons": lambda j: j["rules"],
        "with a script": scripted,
        "without a script": lambda j: [r for r in j["rules"] if r not in scripted(j)],
    }[which]
    both = [j for j in js if j["name"] in a and j["name"] in b]
    first = [share(j, a[j["name"]], pick(j)) for j in both]
    second = [share(j, b[j["name"]], pick(j)) for j in both]
    d = [x - y for x, y in zip(first, second)]
    rnd = random.Random(5)
    boot = sorted(statistics.mean(rnd.choices(d, k=len(d))) for _ in range(5000))
    p = trial.fair(d)
    print(
        f"  {which}: {statistics.mean(first):.0%} -> {statistics.mean(second):.0%}, change {-100 * statistics.mean(d):+.0f} points "
        f"(95% range {-100 * boot[4874]:+.0f} to {-100 * boot[125]:+.0f}); better in {sum(x > 0 for x in d)}, worse in {sum(x < 0 for x in d)} "
        f"of {len(d)} jobs; p = {p:.4f}"
    )
    return statistics.mean(d), p


def pilot_says(js: list[Job], runs: dict[str, dict[str, Run]]) -> str:
    if any(len(runs[level]) < len(js) for level in LEVELS):
        return "NOT COMPLETE: run the pilot again, it goes on where it stopped"
    base = statistics.mean(share(j, runs["off"][j["name"]], j["rules"]) for j in js)
    held = [r for level in LEVELS[1:] for r in runs[level].values()]
    went = sum(r["went_on"] for r in held) / len(held)
    low, high = USABLE
    if not low <= base <= high:
        return f"NOT USABLE: off breaks {base:.0%} of the lessons, not {low:.0%} to {high:.0%}"
    if went < LEAST_BACK:
        return f"NOT USABLE: only {went:.0%} of the runs at medium and high were sent back and went on"
    return f"USABLE: off breaks {base:.0%} of the lessons, and {went:.0%} of the runs at medium and high were sent back and went on"


def says(js: list[Job], runs: dict[str, dict[str, Run]], failed: int) -> str:
    """The verdict by the rules that were fixed beforehand."""
    if any(len(runs[level]) < len(js) for level in LEVELS):
        part = failed / (len(js) * len(LEVELS))
        why = f": {part:.0%} of the runs failed, over the {MOST_FAILED:.0%} allowed" if part > MOST_FAILED else ""
        return f"NO RESULT{why}. Each level needs {len(js)} runs; run goes on where it stopped"
    out = []
    for first, second in (("off", "medium"), ("medium", "high")):
        print(f"{second} against {first}:")
        fall, p = compare(js, runs[first], runs[second], "all lessons")
        for which in ("with a script", "without a script"):
            compare(js, runs[first], runs[second], which)
        proven = "NOT PROVEN" if p >= DECIDES else "BETTER" if fall > 0 else "WORSE"
        out.append(f"{second} against {first}: {proven} (p = {p:.4f}, needed under {DECIDES})")
    return "\n".join(out)


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("jobs", "pilot", "run", "score"))
    parser.add_argument("--go", action="store_true", help="really start the agents; it costs runs on your account")
    parser.add_argument("--model", default="haiku")
    parser.add_argument("--most", type=float, default=3, help="dollars that pilot and run may spend together")
    args = parser.parse_args(argv)
    if args.action == "jobs":
        for title, js in (("Pilot", jobs(True)), ("Run", jobs(False))):
            print(f"## {title}\n")
            for j in js:
                print(f"{j['name']}: {', '.join(r + (' (script)' if r in scripted(j) else '') for r in j['rules'])}")
        return
    js = jobs(args.action == "pilot")
    if args.action != "score":
        runs = done(args.model)
        left = sum("broken" not in runs.get(f"{j['name']}/{level}", {}) for j in js for level in LEVELS)
        if not args.go:
            print(
                f"{args.action} would start {left} agent runs with {args.model} on your account. They stop at ${args.most:g}. Add --go to start them."
            )
            return
        go(js, args.model, args.most)
    runs = done(args.model)
    failed = sum("failed" in runs.get(f"{j['name']}/{level}", {}) for j in js for level in LEVELS)
    counted = table(js, runs)
    print(pilot_says(js, counted) if args.action == "pilot" else says(js, counted, failed))


if __name__ == "__main__":
    settings.own_python()
    main(sys.argv[1:])
