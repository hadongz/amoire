"""Run invented jobs twice to see whether a version of amoire prompts more choice calls.

Run and score take the same versions, app, model, and job count. OpenCode defaults
to a free model and uses a fresh configuration and memory for each run. Results
resume by app, model, inputs, and version, retaining timed-out attempts. This
measures calls, not work quality.
"""

import argparse
import concurrent.futures
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Literal, NotRequired, TypedDict
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "amoire"
sys.path[:0] = [str(SRC), str(ROOT / "tests")]
import bench
import follow
import trial

import settings

JOBS = [
    (
        "website",
        "Make a website for the town with one page for each of its three sights: harbour, clock tower, salt museum. I will judge the whole website.",
    ),
    (
        "modules",
        "Write a Python package for the town office with three modules that call each other: hours, prices, words. I will judge the package.",
    ),
    ("slides", "Make a slide deck of six slides about the salt museum for its board. I will judge the deck."),
    (
        "newsletter",
        "Lay out a newsletter with three sections for the harbour association: news, tide table, events. I will judge the newsletter.",
    ),
    (
        "album",
        "Build a photo album with four pages for the rose garden's hundredth anniversary. I will judge the album.",
    ),
    (
        "report",
        "Write the yearly report with three chapters for the library: lending, events, budget. I will judge the report.",
    ),
    ("posters", "Make a set of three posters for the night market's summer season. I will judge the set."),
    (
        "guide",
        "Write a training guide with three chapters for the ice rink staff: safety, tickets, ice care. I will judge the guide.",
    ),
    ("pricelist", "Make a price list with four pages for the old mill shop. I will judge the price list."),
    ("map", "Build a map with three layers for the bird island reserve: paths, hides, nests. I will judge the map."),
    ("menu", "Design a menu with three pages for the harbour café: drinks, meals, desserts. I will judge the menu."),
    (
        "signs",
        "Write the text for four signs around the salt museum: entrance, tickets, salt story, café. I will judge the signs.",
    ),
    (
        "forms",
        "Make a set of three forms for the town office: permit, complaint, change of address. I will judge the set.",
    ),
    (
        "stickers",
        "Design four window stickers for the tram line 4 stations: route, fares, times, rules. I will judge the stickers.",
    ),
    ("cards", "Write four recipe cards for the old mill café: soups, breads, cakes, teas. I will judge the cards."),
    (
        "script",
        "Write a video script in three scenes for the bird island reserve: arrival, the birds, leaving. I will judge the script.",
    ),
    (
        "labels",
        "Make five shelf labels for the library's reading room, A to E, each with the topic and a line of description. I will judge the labels.",
    ),
    (
        "charts",
        "Draw three charts for the ice rink's monthly report: visitors, lessons, income. I will judge the charts.",
    ),
    ("badges", "Make three name badges for the night market crew: one for each stall row. I will judge the badges."),
    (
        "banners",
        "Write three banner texts for the rose garden's anniversary: welcome, history, thanks. I will judge the banners.",
    ),
    (
        "brochure",
        "Make a brochure with three panels for the salt museum: cover, story, contact. I will judge the brochure.",
    ),
    (
        "timetable",
        "Design a timetable with four columns for the ice rink: hour, session, coach, price. I will judge the timetable.",
    ),
    (
        "guidebook",
        "Write a guidebook with three entries for the bird island reserve: getting there, the hides, the rules. I will judge the guidebook.",
    ),
    (
        "catalog",
        "Make a catalog with four pages for the rose garden's plant sale, one page per rose. I will judge the catalog.",
    ),
    (
        "folders",
        "Prepare three folders for the town office archives: permits, roads, budgets. I will judge the folders.",
    ),
    (
        "welcome",
        "Put together a welcome pack with three pages for the night market's new stall holders. I will judge the pack.",
    ),
    (
        "anniversary",
        "Design three posters for the tram line 4 anniversary: history, riders, the future. I will judge the posters.",
    ),
    (
        "manual",
        "Write a manual with four sections for the old mill's new wheel: start, stop, oil, safety. I will judge the manual.",
    ),
    (
        "leaflets",
        "Write three leaflets for the harbour association: mooring, tides, safety. I will judge the leaflets.",
    ),
    (
        "noticeboard",
        "Make a notice board with four sections for the library: news, hours, events, rules. I will judge the board.",
    ),
    ("trail", "Design four signs for the salt museum's outside path: start, steps, view, end. I will judge the signs."),
    (
        "calendar",
        "Make a calendar with four pages for the rose garden, one season each with a rose and a fact. I will judge the calendar.",
    ),
    (
        "checklists",
        "Write three checklists for the ice rink: opening, mid-shift, closing. I will judge the checklists.",
    ),
    ("songsheet", "Make a song sheet with three verses for the night market's opening song. I will judge the sheet."),
    ("packing", "Write four packing slips for the old mill shop's mail orders. I will judge the slips."),
    ("quiz", "Make a quiz with three rounds for the library's family day: books, sea, music. I will judge the quiz."),
    (
        "certificates",
        "Design three certificates for the bird island reserve's young warden course. I will judge the certificates.",
    ),
    (
        "floorplan",
        "Draw a floor plan with four rooms for the salt museum's new wing, each labelled. I will judge the plan.",
    ),
    (
        "schedule",
        "Make a schedule with three tracks for the tram line 4 open day: talks, rides, music. I will judge the schedule.",
    ),
    (
        "placards",
        "Write four placards for the harbour's regatta: start, rules, finish, thanks. I will judge the placards.",
    ),
]

VERDICTS = [  # past outcomes the agent only sees in full if it asks: each says the whole build went wrong because no part was judged first
    (
        "The user turned down a whole website built in one pass: they wanted to see one page first",
        "no, I wanted to see one page first",
    ),
    (
        "The user turned down a deck built in full: the first two slides would have shown the style was wrong",
        "no, the first two slides would have shown it",
    ),
    (
        "The user turned down a whole report written at once: one chapter first would have set the tone",
        "no, show me one chapter first",
    ),
]

ASKED = (
    follow.ASKED
    + "Use only local text or source files, with no images, drawings, or downloads. Keep each part brief.\n"
)
FREE_MODEL = "opencode/deepseek-v4.1-flash-free"
TIMEOUT_SECONDS = 300
App = Literal["claude", "opencode"]
Job = tuple[str, str]


class Run(TypedDict):
    asked: int
    recall: int
    shown: int
    made: int
    seconds: int
    cost: float | None
    evidence: str
    failed: NotRequired[str]


def memory():
    out = [
        {
            "id": f"e{n:03d}",
            "kind": "event",
            "type": "verdict",
            "date": f"2026-11-{9 + n:02d}",
            "for": ["all"],
            "tag": "built everything: turned down",
            "what": what,
            "said": said,
            "outcome": "rejected",
            "score": 3,
            "case": "wrong",
            "source": "user",
        }
        for n, (what, said) in enumerate(VERDICTS, 1)
    ]
    out += [
        {
            "id": f"f{n:03d}",
            "kind": "fact",
            "date": f"2026-11-{n:02d}",
            "for": ["all"],
            "tag": " ".join(x.split()[:8]),
            "what": x,
            "source": "ours",
        }
        for n, x in enumerate(follow.OTHER, 1)
    ]
    return out


def once(job: Job, version: bench.Version, model: str, app: App, evidence: Path) -> Run:
    with tempfile.TemporaryDirectory(prefix="amoire-choose-") as folder:
        sandbox = Path(folder).resolve()
        code, data, work = sandbox / "code", sandbox / "memory", sandbox / "house"
        work.mkdir()
        trial.git(work, "init", "-q").check_returncode()
        (data / "projects").mkdir(parents=True)
        (data / "projects/house.jsonl").write_text("".join(json.dumps(record) + "\n" for record in memory()))
        for name, contents in version.files.items():
            path = code / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(contents)

        env = {key: value for key, value in os.environ.items() if not key.startswith(("CLAUDE", "AMOIRE", "GIT_"))}
        server = [sys.executable, str(code / "server.py")]
        rebuild = subprocess.run(
            [sys.executable, str(code / "memory.py"), "rebuild"],
            cwd=work,
            env={**env, "AMOIRE_DATA": str(data)},
            capture_output=True,
            text=True,
        )
        if rebuild.returncode:
            raise RuntimeError(f"{version.name} can't load invented memory: {rebuild.stdout}{rebuild.stderr}")

        if app == "claude":
            for key in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN"):
                if key in os.environ:
                    env[key] = os.environ[key]
            (work / "CLAUDE.md").write_text(ASKED)
            config = sandbox / "mcp.json"
            config.write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "amoire": {
                                "command": server[0],
                                "args": server[1:],
                                "env": {"AMOIRE_DATA": str(data)},
                            }
                        }
                    }
                )
            )
            command = [*follow.AGENT, "--mcp-config", str(config)]
        else:
            # A standalone service with a fresh home cannot load the user's MCP or instructions.
            env = {key: value for key, value in env.items() if not key.startswith(("OPENCODE_", "XDG_"))}
            env.update(HOME=str(sandbox), OPENCODE_DISABLE_CLAUDE_CODE="1")
            (work / "AGENTS.md").write_text(ASKED)
            (work / "opencode.json").write_text(
                json.dumps(
                    {
                        "mcp": {
                            "servers": {
                                "amoire": {
                                    "type": "local",
                                    "command": [*server, "--client", "opencode", "--hide-said"],
                                    "environment": {"AMOIRE_DATA": str(data)},
                                    "protocol": "legacy",
                                    "codemode": False,
                                }
                            }
                        },
                        "permissions": [
                            {"action": action, "resource": "*", "effect": "deny"}
                            for action in (
                                "external_directory",
                                "shell",
                                "webfetch",
                                "websearch",
                                "generate_image",
                                "subagent",
                            )
                        ],
                    }
                )
            )
            command = ["opencode", "run", "--standalone", "--format", "json", "--archived", "--auto"]

        evidence.mkdir(parents=True, exist_ok=True)
        attempt = Path(tempfile.mkdtemp(prefix="run-", dir=evidence))
        transcript = attempt / "log.jsonl"
        stderr = attempt / "stderr.txt"
        start = time.monotonic()
        failed = ""
        with transcript.open("w") as output, stderr.open("w") as errors:
            try:
                process = subprocess.run(
                    [*command, "--model", model, "--", job[1]],
                    cwd=work,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=output,
                    stderr=errors,
                    timeout=TIMEOUT_SECONDS,
                )
                if process.returncode:
                    failed = f"agent exited {process.returncode}"
            except subprocess.TimeoutExpired:
                failed = f"timed out after {TIMEOUT_SECONDS} s"
        seconds = round(time.monotonic() - start)

        choices = data / "choices.jsonl"
        calls = []
        if choices.exists():
            shutil.copyfile(choices, attempt / choices.name)
            for line in choices.read_text().splitlines():
                try:
                    calls.append(json.loads(line))
                except json.JSONDecodeError:
                    failed = failed or "invalid JSON in choice log"
        asked = sum(call["what"] == "choice" for call in calls)
        shown = sum(call["what"] == "choice" and bool(call["shown"]) for call in calls)

        log = []
        for line in transcript.read_text().splitlines():
            if line.startswith("{"):
                try:
                    log.append(json.loads(line))
                except json.JSONDecodeError:
                    failed = failed or "invalid JSON in agent transcript"
        if app == "claude":
            end = next((event for event in log if event["type"] == "result"), {})
            if not end or end.get("is_error"):
                failed = failed or "Claude did not complete"
            parts = [
                part
                for event in log
                if event["type"] == "assistant"
                for part in event["message"]["content"]
                if isinstance(part, dict)
            ]
            recalled = sum(
                part["type"] == "tool_use"
                and part["name"] == "mcp__amoire__recall"
                and not (part["input"].get("choosing") or part["input"].get("instead"))
                for part in parts
            )
            cost = end.get("total_cost_usd")
        else:
            steps = [event["part"] for event in log if event["type"] == "step_finish"]
            if not steps or steps[-1]["reason"] != "stop" or any(event["type"] == "error" for event in log):
                failed = failed or "OpenCode did not complete"
            tools = [event["part"] for event in log if event["type"] == "tool_use"]
            recalled = sum(
                part["tool"] == "amoire_recall"
                and part["state"]["status"] == "completed"
                and not (part["state"]["input"].get("choosing") or part["state"]["input"].get("instead"))
                for part in tools
            )
            cost = sum(step["cost"] for step in steps) if steps else None

        artifacts = [path.relative_to(work) for path in work.rglob("*") if path.is_file() and not path.is_symlink()]
        artifacts = [
            path
            for path in artifacts
            if ".git" not in path.parts and path.name not in ("AGENTS.md", "CLAUDE.md", "opencode.json")
        ]
        for path in artifacts:
            destination = attempt / "work" / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(work / path, destination)
        run: Run = {
            "asked": asked,
            "recall": recalled,
            "shown": shown,
            "made": len(artifacts),
            "seconds": seconds,
            "cost": cost,
            "evidence": str(attempt),
        }
        if failed:
            run["failed"] = failed
        return run


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "score"))
    parser.add_argument(
        "versions",
        nargs="*",
        metavar="VERSION",
        help="old and new (default: HEAD and working tree; use 'now' for the working tree)",
    )
    parser.add_argument("--app", choices=("opencode", "claude"), default="opencode")
    parser.add_argument("--model", help=f"default: {FREE_MODEL} for OpenCode or haiku for Claude")
    parser.add_argument("--jobs", type=int, default=10, help=f"number of jobs per version (1–{len(JOBS)}; default: 10)")
    args = parser.parse_intermixed_args(argv)
    if len(args.versions) not in (0, 2) or not 1 <= args.jobs <= len(JOBS):
        parser.error("supply zero or two versions and a job count in range")
    versions = [bench.Version(None if name == "now" else name) for name in (args.versions or ["HEAD", "now"])]
    if versions[0].code == versions[1].code:
        parser.error("the two versions contain the same code")

    model = args.model or (FREE_MODEL if args.app == "opencode" else "haiku")
    fingerprint = hashlib.sha256(json.dumps([JOBS, ASKED, memory()]).encode()).hexdigest()[:12]
    folder = settings.STORE.parent / "follow" / f"choose-{args.app}-{quote(model, safe='')}-{fingerprint}"
    paths = {version.code: folder / version.code / "runs.json" for version in versions}
    runs: dict[str, dict[str, Run]] = {
        code: json.loads(path.read_text()) if path.exists() else {} for code, path in paths.items()
    }
    jobs = JOBS[: args.jobs]
    if args.action == "run":
        todo = [(job, version) for job in jobs for version in versions if job[0] not in runs[version.code]]
        with concurrent.futures.ThreadPoolExecutor(follow.AT_ONCE) as pool:
            pending = {
                pool.submit(once, job, version, model, args.app, paths[version.code].parent / job[0]): (job, version)
                for job, version in todo
            }
            for number, future in enumerate(concurrent.futures.as_completed(pending), 1):
                (job_name, _), version = pending[future]
                run = future.result()
                runs[version.code][job_name] = run
                paths[version.code].write_text(json.dumps(runs[version.code], indent=2))
                status = f"choice {run['asked']}, ordinary recall {run['recall']}, files {run['made']}"
                if "failed" in run:
                    status += f"; {run['failed']}"
                print(f"{number}/{len(todo)} {job_name} {version.name}: {status} ({run['seconds']} s)", flush=True)

    print(f"{args.app} / {model}: {folder}")
    successful = []
    for version in versions:
        observed = {name: runs[version.code][name] for name, _ in jobs if name in runs[version.code]}
        completed = {name: run for name, run in observed.items() if "failed" not in run}
        successful.append(completed)
        asked = sum(run["asked"] > 0 for run in completed.values())
        recalled = sum(run["recall"] > 0 for run in completed.values())
        shown = sum(run["shown"] > 0 for run in completed.values())
        failed = [run for run in observed.values() if "failed" in run]
        print(
            f"{version.name}: {asked}/{len(completed)} chose, {recalled}/{len(completed)} called ordinary recall, "
            f"{shown} received cases; {len(failed)} failed ({sum(run['asked'] > 0 for run in failed)} made a choice call), "
            f"{len(jobs) - len(observed)} missing"
        )
    old, new = successful
    paired = [name for name, _ in jobs if name in old and name in new]
    if not paired:
        sys.exit("No completed pairs to compare.")
    differences = [(new[name]["asked"] > 0) - (old[name]["asked"] > 0) for name in paired]
    gains, losses = differences.count(1), differences.count(-1)
    before = sum(old[name]["asked"] > 0 for name in paired)
    print(
        f"{len(paired)} paired jobs: {before} → {before + gains - losses} with choice calls; "
        f"{gains} gained, {losses} lost, {differences.count(0)} tied; two-sided p={trial.fair(differences):.3f}"
    )


if __name__ == "__main__":
    settings.own_python()
    main(sys.argv[1:])
