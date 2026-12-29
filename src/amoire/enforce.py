"""What happens when an agent wants to finish: nothing (off), it is sent back once to check the lessons on the finished
work (medium), or the scripts the user approved must pass (high). The level is "enforce" in settings.json, per project.

It acts only when files changed since the user's last prompt. Whatever goes wrong here lets the agent finish, and the
user is told that nothing was checked.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

import choicelog
import records
import settings
import store
from reply import flat, line, quoted

Json = dict[str, Any]

LEVELS = ("off", "medium", "high")
MOST_ROUNDS = 3  # the user's choice: then the agent may stop, and the user sees what did not pass
TIME = 60  # seconds for one finish, all scripts together; a guess. The app stops the hook a little later
SCRIPT_TIME = 20  # seconds for one script; a guess
KEEP = 7  # days the note about a turn is kept; a guess: no turn lasts that long
MAX_CHARS = 9900  # as hook.MAX_CHARS
MAX_FILES = 10  # changed files named to the agent
MAX_OUTPUT = 500  # letters of what a failed script printed, the last ones
SKIPPED_FOLDERS = {"node_modules", "__pycache__", "venv"}  # where there is no git to say what is not the user's
SENT_BACK = "amoire, before you finish."  # the plugin for OpenCode knows its own message by it
CHECK_BY_HAND = """The user wants the lessons below checked on the finished work, not from memory. Open what you made again. For each lesson that fits it, write one line: the lesson, and the exact place that meets its check (file and line, or what you measured). Where the check fails, fix the work first and look again. Name those that don't fit in one line."""
SCRIPTS_FAILED = "These checks, which the user approved, failed. Fix the work, never the script, then finish again:"


# ---- one turn: from the user's prompt to the finish ----


def turn_path(session: str) -> Path:
    return settings.DATA.parent / "finish" / f"{hashlib.sha256(session.encode()).hexdigest()[:16]}.json"


def save_turn(session: str, turn: Json) -> None:
    path = turn_path(session)
    path.parent.mkdir(parents=True, exist_ok=True)
    unfinished = path.with_suffix(".tmp")
    unfinished.write_text(json.dumps(turn), encoding="utf-8")
    unfinished.replace(path)


def begin(session: str) -> None:
    """Notes when the user's prompt came. At every level, so that a changed level counts from the next finish on."""
    save_turn(session, {"began": time.time(), "rounds": 0, "asked": False})
    for old in turn_path(session).parent.glob("*.json"):
        if old.stat().st_mtime < time.time() - KEEP * 86400:
            old.unlink(missing_ok=True)


def git(folder: Path, *question: str) -> str:
    try:
        run = subprocess.run(["git", "-C", str(folder), *question], capture_output=True)
    except OSError:  # no git on this machine
        return ""
    return run.stdout.decode("utf-8", "surrogateescape")


def root(folder: Path) -> Path:
    return Path(git(folder, "rev-parse", "--show-toplevel").rstrip("\n") or folder)


def changed(top: Path, since: float) -> list[str]:
    """The files written since then, whoever wrote them, without what git ignores and what amoire writes itself.
    A deleted file is not among them, nor one that was moved here with its old time.
    """
    listed = git(top, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if listed:
        paths = [top / name for name in dict.fromkeys(listed.split("\0")) if name]
    else:
        paths = []
        for folder, inner, names in os.walk(top):
            inner[:] = [name for name in inner if name not in SKIPPED_FOLDERS and not name.startswith(".")]
            paths += [Path(folder) / name for name in names if not name.startswith(".")]
    ours = {path.resolve() for path in settings.MIRROR.values()}
    memory = settings.DATA.parent.resolve()
    out = []
    for path in paths:
        try:
            if path.lstat().st_mtime < since:
                continue
        except OSError:
            continue  # deleted
        where = path.resolve()
        if where not in ours and memory not in where.parents:
            out.append(str(path.relative_to(top)))
    return sorted(out)


# ---- the scripts the user approved ----


def approved_path() -> Path:
    return settings.DATA.parent / "checks.json"


def approved(project: str) -> dict[str, Json]:
    """{lesson: {script, sha, said, at}}"""
    path = approved_path()
    every = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return every.get(project, {})


def fingerprint(script: Path) -> str:
    return hashlib.sha256(script.read_bytes()).hexdigest()


def approve(project: str, lesson: str, script: str, said: str) -> str:
    """Lets the script decide whether the work meets this lesson; "" takes that back. Raises ValueError. Only the
    script itself is fingerprinted, not what it imports.
    """
    path = approved_path()
    every = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    mine = every.setdefault(project, {})
    if script:
        file = Path(script).expanduser().resolve()
        if not file.is_file() or not os.access(file, os.X_OK):
            raise ValueError(f"{file} is not a file that can be run (chmod +x)")
        at = datetime.datetime.now().isoformat(timespec="seconds")
        mine[lesson] = {"script": str(file), "sha": fingerprint(file), "said": records.safe(said), "at": at}
    elif not mine.pop(lesson, None):
        raise ValueError(f"{lesson} has no script")
    path.parent.mkdir(parents=True, exist_ok=True)
    unfinished = path.with_suffix(".tmp")
    unfinished.write_text(json.dumps(every, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    unfinished.replace(path)
    return f"{lesson} is checked by {mine[lesson]['script']}" if script else f"{lesson} has no script any more"


def tried(entry: Json, top: Path, files: list[str]) -> tuple[str, str]:
    """(passed, failed or unsure; what it printed, or why it could not be asked). The script runs in the project's
    folder and gets the changed files on stdin, one a line. It ends with 0 if the work is right and 1 if it is not;
    everything else means that it could not tell, a crash in Python too, which also ends with 1.
    """
    script = Path(entry["script"])
    try:
        if fingerprint(script) != entry["sha"]:
            return "unsure", "the script changed since the user approved it"
        run = subprocess.run(
            [str(script)],
            cwd=top,
            input="".join(f"{name}\n" for name in files).encode("utf-8", "surrogateescape"),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=SCRIPT_TIME,
        )
    except subprocess.TimeoutExpired:
        return "unsure", f"the script took over {SCRIPT_TIME} seconds"
    except OSError as error:
        return "unsure", f"the script can't be run: {error}"
    whole = run.stdout.decode("utf-8", "replace").strip()
    printed = whole[-MAX_OUTPUT:]
    if run.returncode == 1 and "Traceback (most recent call last)" in whole and "\nAssertionError" not in whole:
        return "unsure", f"the script crashed: {whole.splitlines()[-1][-MAX_OUTPUT:]}"
    if run.returncode in (0, 1):
        return ("failed" if run.returncode else "passed"), printed
    return "unsure", f"the script ended with {run.returncode}: {printed}"


# ---- the finish ----


def level(project: str) -> str:
    chosen = settings.SETTINGS.get(project, {}).get("enforce", "off")
    if chosen not in LEVELS:
        raise ValueError(f"enforce in settings.json is {chosen!r}, not one of {', '.join(LEVELS)}")
    return chosen


def back(files: list[str], failed: list[str], by_hand: list[str]) -> str:
    """What the agent reads when it is sent back."""
    more = f" and {len(files) - MAX_FILES} more" if len(files) > MAX_FILES else ""
    lines = [f"{SENT_BACK} Changed since the user's prompt: {', '.join(files[:MAX_FILES])}{more}."]
    if failed:
        lines += [SCRIPTS_FAILED, *failed]
    if by_hand:
        lines.append(CHECK_BY_HAND)
    for n, text in enumerate(by_hand):
        if sum(map(len, lines)) + len(lines) + len(text) > MAX_CHARS - 100:
            lines.append(f"{len(by_hand) - n} more did not fit here: call recall for them.")
            break
        lines.append(text)
    return "\n".join(lines)


def finish(data: Json, cwd: str | None = None, hide: bool = False) -> Json:
    """What to answer the app when the agent wants to stop: {} lets it. data: what the app sent."""
    folder = Path(cwd or data.get("cwd") or os.getcwd())
    name = settings.project(folder)
    if not name or not store.has_graph() or (chosen := level(name)) == "off":
        return {}
    if any("subagent" in (task.get("type"), task.get("kind")) for task in data.get("background_tasks") or []):
        return {}  # it waits for them, and will stop again
    chat = str(data.get("session_id") or "")
    try:
        turn = json.loads(turn_path(chat).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError("amoire did not see this turn begin") from None
    top = root(folder)
    files = changed(top, turn["began"])
    if not files:
        return {}
    every = store.load_all() if hide else {name: store.load(name)}
    quotes = quoted({"hide": hide}, every)
    lessons = [r for r in records.shown(every.get(name, [])) if r["kind"] in settings.LESSONS]
    scripts = approved(name) if chosen == "high" else {}
    results = {r["id"]: tried(scripts[r["id"]], top, files) for r in lessons if r["id"] in scripts}
    by = {how: [i for i, (was, _) in results.items() if was == how] for how in ("passed", "failed", "unsure")}
    by_hand = [r for r in lessons if r["id"] not in by["passed"] + by["failed"] and not turn["asked"]]
    session = {"project": name, "client": "hook", "log": chat}
    noted = {"level": chosen, "files": len(files), **by}
    if (by["failed"] or by_hand) and turn["rounds"] < MOST_ROUNDS:
        turn = {**turn, "rounds": turn["rounds"] + 1, "asked": turn["asked"] or bool(by_hand)}
        save_turn(chat, turn)  # first: an agent sent back without a count would never get out
        choicelog.noted(session, "finish", result="sent back", round=turn["rounds"], by_hand=len(by_hand), **noted)
        failed = [
            line(r, quotes) + f" The script says: {flat(results[r['id']][1] or 'nothing', quotes)}"
            for r in lessons
            if r["id"] in by["failed"]
        ]
        return {"decision": "block", "reason": back(files, failed, [line(r, quotes) for r in by_hand])}
    result = "not passed" if by["failed"] else "not checked" if by["unsure"] else "passed" if by["passed"] else "asked"
    choicelog.noted(session, "finish", result=result, round=turn["rounds"], **noted)
    tags = {r["id"]: flat(r["tag"], quotes) for r in lessons}
    said = [f"NOT PASSED after {turn['rounds']} rounds: {tags[i]} ({i})" for i in by["failed"]]
    said += [f"NOT CHECKED: {tags[i]} ({i}), {flat(results[i][1], quotes)}" for i in by["unsure"]]
    return {"systemMessage": "amoire: " + ". ".join(said)} if said else {}
