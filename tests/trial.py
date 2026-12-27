"""Does an agent do better work with amoire? The same past jobs, done with and without it, judged without knowing which is which.

  trial.py jobs                 past pieces of work the user complained about, and whether the project's git still has their start. Writes nothing
  trial.py run [--pilot] [NAME ...]    does the jobs in data/trial/jobs.json that are not done yet: twice each; --pilot: only without amoire
  trial.py marks                writes data/trial/marks.json: per result every complaint, to be answered with true (it is there again) or false
  trial.py score                compares, once the marks are filled in

data/trial/jobs.json, by hand: [{"name": "intro", "project": "my-project", "repo": "~/code/my-project", "commit": "abc1234", "before": "2026-12-01T10:00:00+00:00",
  "job": "the words the agent gets", "complaints": ["Is a pause longer than 2 seconds?", ...]}]. Each complaint is one the user really had, as a question that yes answers when it is back.
before: only records from before this moment are in the agent's memory, or it would be told the answer. "agent": another command than AGENT; {config} is replaced by the MCP file, the job comes last.

Each run starts from that commit, in a folder of its own under data/trial/runs. It costs what an agent's work costs: two runs a job. The user's own instructions are left out on both sides, and lines about amoire are taken
out of the project's, for they would tell the agent without it that something is missing. Before you add a job, look whether its old files already hold the lesson: then both sides know it, and the job shows nothing.
How many jobs (simulated, 3 complaints each): 20 show a fall from 50 to 20% in 90 of 100 tries, one from 50 to 35% in 30. So a miss means not proven. It says nothing about which lesson helped, nor whether agents call recall by themselves in daily work."""

import datetime
import io
import itertools
import json
import os
import random
import re
import shlex
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "amoire"
sys.path.insert(0, str(SRC))
import records
import settings
import store
import worth

AGENT = "claude -p --strict-mcp-config --mcp-config {config} --setting-sources project --settings '{\"autoMemoryEnabled\": false}' --permission-mode acceptEdits --allowedTools mcp__amoire__recall --no-session-persistence"
TELLS = re.compile(
    r"amoire|\brecall\b|\bmemory\b|\blessons?\b|\bpredict\w*|\bseal\w*|\bguess\w*|\bverdicts?\b|\b(?:[\w.-]+:)?[eifrlt]\d{3}\b"
    r"|\bpelajaran\w*|\bingatan\w*|\bmemori\b|\btebakan\w*",
    re.I,
)  # what would tell the judge which side had the memory; the last four are the Indonesian words a reply in that language used
LEAK = re.compile(r"amoire|memory\.py", re.I)  # a line about the memory, in any file the agent reads
SIDES = ("with", "without")
PASS, PILOT = (
    20,
    30,
)  # points the share of complaints must fall; percent that must come back without amoire for the test to have something to find (a guess)


def home():
    return settings.STORE.parent / "trial"


def loads(name):
    p = home() / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def dump(name, x):
    home().mkdir(parents=True, exist_ok=True)
    (home() / name).write_text(json.dumps(x, indent=1, ensure_ascii=False), encoding="utf-8")


def git(repo, *a):
    return subprocess.run(["git", "-C", str(Path(repo).expanduser()), *a], capture_output=True)


def jobs():
    """What could be done again: each piece of work with a complaint, and the last commit before the first verdict on it."""
    for name, rs in store.load_all().items():
        repo = settings.HOME / "Projects" / name
        parts = {}
        for r in rs:
            if r.get("type") == "verdict" and r.get("part"):
                parts.setdefault(r["part"], []).append(r)
        for part, vs in parts.items():
            bad = [
                v
                for v in vs
                if v.get("case") == "wrong" or v["outcome"] in ("rejected", "edited") or (worth.mark(v) or 9) <= 5
            ]
            first = vs[0].get("at") or vs[0]["date"] + "T00:00:00"
            if bad:
                got = (
                    git(repo, "log", "-1", f"--before={first}", "--format=%h %cI").stdout.decode().split()
                    if repo.exists()
                    else []
                )
                print(
                    f"{name} / {part}: {len(bad)} complaints, first verdict {records.when(vs[0])}, "
                    + (
                        f"last commit before it {got[0]} of {got[1][:16]}"
                        if got
                        else "no commit from before it: can't be done again"
                    )
                )


def start(job, side, folder):
    """The project as it was, and the memory as it was: (the folder to work in, the MCP file)."""
    work = folder / settings.clean(job["project"])
    work.mkdir(parents=True)
    tar = git(job["repo"], "archive", job["commit"])
    if tar.returncode:
        sys.exit(f"{job['name']}: {tar.stderr.decode().strip()}")
    with tarfile.open(fileobj=io.BytesIO(tar.stdout)) as t:
        t.extractall(work, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
    for f in work.rglob("*.md"):  # skills, agents and READMEs too: they name amoire and memory.py
        if ".git" in f.parts:
            continue
        lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        kept = [l for l in lines if not LEAK.search(l)]
        if len(kept) != len(lines):
            f.write_text("\n".join(kept), encoding="utf-8")
    for f in work.rglob("learning/memory.jsonl"):  # a copy of the memory: the side without amoire must not have it
        f.unlink()
    for a in (
        ["init", "-q"],
        ["add", "-A"],
        ["-c", "user.name=trial", "-c", "user.email=trial@localhost", "commit", "-qm", "start"],
    ):
        git(work, *a)  # so that what the agent changed can be read off
    config = folder / "mcp.json"
    servers = {}
    if side == "with":
        data = folder / "memory"
        (data / "projects").mkdir(parents=True)
        old = datetime.datetime.fromisoformat(job["before"])
        env = {**os.environ, "AMOIRE_DATA": str(data)}

        def then(r):
            return (
                datetime.datetime.fromisoformat(r["at"]) < old if r.get("at") else r["date"] < old.date().isoformat()
            )  # one without a time counts from the next day on

        kept = {p: [r for r in rs if then(r)] for p, rs in store.load_all().items()}
        have = {f"{p}:{r['id']}" for p, rs in kept.items() for r in rs}

        def there(p, i):
            return i.startswith("check:") or (i if ":" in i else f"{p}:{i}") in have

        for p, rs in kept.items():
            rs = [
                {
                    **r,
                    **{
                        k: [x for x in r[k] if there(p, x[1] if k == "links" else x)]
                        for k in ("links", "corrects", "seen")
                        if k in r
                    },
                }
                for r in rs
            ]
            rs = [
                r
                for r in rs
                if not (
                    r["kind"] == "idea"
                    and r.get("source") != "user"
                    and len(records.cases(r, {x["id"]: x for x in rs})) < 2
                )
            ]
            if rs:
                (data / "projects" / f"{p}.jsonl").write_text(
                    "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rs), encoding="utf-8"
                )
        r = subprocess.run(
            [sys.executable, str(SRC / "memory.py"), "rebuild"], env=env, capture_output=True, text=True
        )
        if r.returncode:
            sys.exit(f"{job['name']}: the memory of that time can't be built: {r.stderr[:400]}")
        servers = {
            "amoire": {"command": sys.executable, "args": [str(SRC / "server.py")], "env": {"AMOIRE_DATA": str(data)}}
        }
    config.write_text(json.dumps({"mcpServers": servers}))
    return work, config


def run(names, pilot):
    todo = loads("jobs.json") or sys.exit(
        f"Write {home() / 'jobs.json'} first; `trial.py --help` says how. `trial.py jobs` lists what could go in"
    )
    done = loads("done.json")
    for job in todo:
        if names and job["name"] not in names:
            continue
        for side in SIDES[1:] if pilot else random.sample(SIDES, 2):
            if side in done.get(job["name"], {}):
                continue
            letter = random.choice([x for x in "XY" if x not in done.get(job["name"], {}).values()])
            folder = home() / "runs" / job["name"] / letter
            if folder.exists():
                sys.exit(f"{folder} is there from a run that did not finish. Look at it, move it away, and start again")
            work, config = start(job, side, folder)
            command = [x.replace("{config}", str(config)) for x in shlex.split(job.get("agent") or AGENT)]
            print(f"{job['name']} {letter} ...", flush=True)
            r = subprocess.run(
                [*command, job["job"]],
                cwd=work,
                capture_output=True,
                text=True,
                env={
                    k: v
                    for k, v in os.environ.items()
                    if not k.startswith(("CLAUDE", "AMOIRE")) or k in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN")
                },
            )
            if r.returncode:
                sys.exit(
                    f"{job['name']}: the agent stopped with {r.returncode}: {(r.stderr or r.stdout)[-400:]}. {folder} holds what it did"
                )
            git(work, "add", "-A")
            diff = git(work, "diff", "--cached").stdout.decode(errors="replace")

            def clean(s):
                return "\n".join(l for l in s.splitlines() if not TELLS.search(l))

            (folder / "result.txt").write_text(f"{clean(r.stdout)}\n\n{clean(diff)}\n", encoding="utf-8")
            (folder / "whole.txt").write_text(r.stdout + "\n\n" + diff, encoding="utf-8")
            done.setdefault(job["name"], {})[side] = letter
            dump("done.json", done)
    print(
        f"done. Next: trial.py marks. Don't open {home() / 'done.json'} before the marks are in: it says which side is which"
    )


def marks():
    done, old = loads("done.json"), loads("marks.json")
    new = {}
    for job in loads("jobs.json") or []:
        for letter in sorted(done.get(job["name"], {}).values()):
            k = f"{job['name']} {letter}"
            new[k] = {q: old.get(k, {}).get(q) for q in job["complaints"]}
    dump("marks.json", new)
    left = sum(v is None for m in new.values() for v in m.values())
    print(
        f"{home() / 'marks.json'}: {left} answers missing. true: the complaint is there again. The work is in runs/NAME/LETTER, what changed in its result.txt; lines that tell the sides apart were taken out of that one"
    )


def fair(d):
    """How often chance alone gives a difference this big, by job: complaints about one piece of work are not independent. Swaps the sides of each job in every way, or in 20,000 random ones."""
    d = [x for x in d if x]
    goal = abs(sum(d)) - 1e-9
    if not d:
        return 1
    rnd = random.Random(1)
    ways = (
        list(itertools.product((1, -1), repeat=len(d)))
        if len(d) <= 14
        else [[rnd.choice((1, -1)) for _ in d] for _ in range(20000)]
    )
    return sum(abs(sum(s * x for s, x in zip(w, d))) >= goal for w in ways) / len(ways)


def score():
    done, m = loads("done.json"), loads("marks.json")

    def side(n, s):
        return m.get(f"{n} {done[n].get(s)}", {})

    def full(x):
        return x and all(type(v) is bool for v in x.values())

    def share(x):
        return sum(x.values()) / len(x)

    alone = [side(n, "without") for n in done if full(side(n, "without"))]
    both = [
        (n, side(n, "with"), side(n, "without")) for n in done if full(side(n, "with")) and full(side(n, "without"))
    ]
    if not alone:
        sys.exit("no job has all its marks yet: trial.py marks")
    base = 100 * sum(sum(x.values()) for x in alone) / sum(map(len, alone))
    print(
        f"without amoire: {base:.0f}% of the complaints came back, {len(alone)} jobs"
        + (
            ""
            if base >= PILOT
            else f". Under {PILOT}%: there is too little to prevent, so this test can't show anything"
        )
    )
    if not both:
        return
    a, b = (100 * sum(share(x[k]) for x in both) / len(both) for k in (1, 2))
    saved = sum(w[q] < o[q] for _, w, o in both for q in w)
    broke = sum(w[q] > o[q] for _, w, o in both for q in w)
    p = fair([share(o) - share(w) for _, w, o in both])
    print(
        f"with amoire {a:.0f}%, without {b:.0f}% (each job counts the same, {len(both)} jobs); prevented {saved}, new {broke}; chance alone does this in {p:.0%} of cases\n"
        + (
            "PASSED"
            if b - a >= PASS and saved > broke and p < 0.05
            else f"NOT PROVEN: it needs {PASS} points less, more prevented than new, and under 5% by chance. That is not the same as no effect"
        )
    )


def main(a):
    if not a or a[0] not in ("jobs", "run", "marks", "score") or "--help" in a:
        sys.exit(__doc__)
    {
        "jobs": jobs,
        "run": lambda: run([x for x in a[1:] if x != "--pilot"], "--pilot" in a),
        "marks": marks,
        "score": score,
    }[a[0]]()


if __name__ == "__main__":
    settings.own_python()
    main(sys.argv[1:])
