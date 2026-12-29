"""The config and instruction files of the agent apps: add amoire to them, and take it out again.

Every file it edits is backed up beside itself with a `.bak-<time>` suffix first. What was there before is noted in
setup.json, so that uninstall restores exactly that.
"""

from __future__ import annotations

import copy
import datetime
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
from collections.abc import Callable, Mapping
from functools import partial
from pathlib import Path
from typing import Any

import codex_toml
import enforce
import settings

Json = dict[str, Any]
Log = Callable[[str], object]
Env = Mapping[str, str]

LABELS = {"claude": "Claude Code", "opencode": "OpenCode", "copilot": "GitHub Copilot CLI", "codex": "Codex"}
SERVERS = {"claude": ("mcpServers",), "opencode": ("mcp", "servers"), "copilot": ("mcpServers",)}  # where in its config
HIDE = "--hide-said"
OUR_TRACES = ("amoire", "autoMemoryEnabled")  # what setup puts into a config file
MERGED = ("claude", "codex")  # their hooks share a file with the user's own; the others get a file of ours
MEMORY_MARK = "amoire is the only memory"
MEMORY_CHOICE = "- Before you act on a job, ask `recall` with choosing and instead about the step that would be most costly to redo, such as building the whole once a part was liked. Then tell me what is different this time, before you go on.\n"
MEMORY_OLD = f"""# Memory
- amoire is the only memory. Call its `recall` before starting a task, and again after a compaction.
{MEMORY_CHOICE}- Save my verdicts, lasting preferences and proven lessons with its `remember`.
- If amoire isn't available, say so at once. Don't save memories anywhere else.
"""
MEMORY_CALL = "Call its `recall` before starting a task, and again after a compaction."
# true in every app, and for a user who said no to the hooks: Copilot runs them only when a session starts
MEMORY_TEXT = MEMORY_OLD.replace(
    MEMORY_CALL,
    "Lessons may arrive by themselves, before a turn or when a session starts. If none came with a task, call its `recall` before starting it; call it for past cases too, and again after a compaction.",
)
MEMORY_BEFORE = [  # what earlier versions wrote, word for word: setup brings it up to date, uninstall still removes it
    MEMORY_OLD.replace(MEMORY_CHOICE, ""),  # before the choice line existed
    MEMORY_OLD.replace(
        MEMORY_CHOICE,
        "- Before a step that is costly to redo, such as building the whole once a part was liked, call `recall` with choosing and instead. Then tell me what is different this time, before you go on.\n",
    ),
    MEMORY_OLD,  # before hooks
    MEMORY_OLD.replace(  # promised lessons before each turn, which Copilot can't do
        MEMORY_CALL,
        "Lessons arrive automatically before each turn; call its `recall` for past cases and again after a compaction.",
    ),
]


# ---- where the apps keep their files ----


def copilot_dir(home: Path, env: Env | None = None) -> Path:
    override = (os.environ if env is None else env).get("COPILOT_HOME")
    return Path(override).expanduser() if override else home / ".copilot"


def codex_dir(home: Path, env: Env | None = None) -> Path:
    override = (os.environ if env is None else env).get("CODEX_HOME")
    return Path(override).expanduser() if override else home / ".codex"


def config_path(app: str, home: Path, env: Env | None = None) -> Path:
    if app == "codex":
        return codex_dir(home, env) / "config.toml"
    if app == "claude":
        return home / ".claude.json"
    if app == "opencode":
        return home / ".config/opencode/opencode.json"
    return copilot_dir(home, env) / "mcp-config.json"


def instructions_path(app: str, home: Path, env: Env | None = None) -> Path:
    if app == "codex":  # Codex reads only the override file when that one holds anything
        override = codex_dir(home, env) / "AGENTS.override.md"
        holds = override.exists() and override.read_text(encoding="utf-8", errors="replace").strip()
        return override if holds else codex_dir(home, env) / "AGENTS.md"
    if app == "claude":
        return home / ".claude/CLAUDE.md"
    if app == "opencode":
        return home / ".config/opencode/AGENTS.md"
    return copilot_dir(home, env) / "copilot-instructions.md"


def claude_settings(home: Path) -> Path:
    return home / ".claude/settings.json"


def detect(home: Path, which: Callable[[str], str | None] = shutil.which, env: Env | None = None) -> list[str]:
    """Which supported agent apps are on this machine: their config folder or their command exists."""
    traces = {
        "claude": [home / ".claude", home / ".claude.json"],
        "opencode": [home / ".config/opencode"],
        "copilot": [copilot_dir(home, env)],
        "codex": [codex_dir(home, env)],
    }
    return [app for app, paths in traces.items() if any(path.exists() for path in paths) or which(app)]


# ---- files ----


def as_json(data: Json) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def back_up(path: Path) -> None:
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    copy_path = path.with_name(f"{path.name}.bak-{stamp}")
    n = 1
    while copy_path.exists():
        n += 1
        copy_path = path.with_name(f"{path.name}.bak-{stamp}-{n}")
    shutil.copy2(path, copy_path)


def newest_backup(path: Path) -> str | None:
    paths = list(path.parent.glob(path.name + ".bak-*"))
    return str(max(paths, key=lambda p: (p.stat().st_mtime, p.name))) if paths else None


def write_text(path: Path, text: str, backup: bool = True) -> bool:
    """Write atomically; return False when nothing changed. The old file is backed up beside itself."""
    if path.exists():
        if path.read_text(encoding="utf-8") == text:
            return False
        if backup:
            back_up(path)
    path = path.resolve()  # a link, such as into a dotfiles repository, stays one: its target is written
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(path.name + ".tmp-amoire")
    new.write_text(text, encoding="utf-8")
    if path.exists():
        os.chmod(new, stat.S_IMODE(path.stat().st_mode))
    new.replace(path)
    return True


def load_json(path: Path) -> Json:
    """{} for a file that is missing or empty."""
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if not text.strip():
        return {}
    try:
        data = json.loads(text)
    except ValueError as error:
        raise ValueError(f"{path} is not valid JSON: {error}") from error
    if not isinstance(data, dict):
        raise ValueError(f"{path} is not a JSON object")
    return data


def unreadable(home: Path, app: str, env: Env | None = None, only_ours: bool = False) -> str | None:
    """Why setup or uninstall can't edit this app's JSON files, else None. Comments make them unreadable too.
    only_ours: pass over a file that holds nothing setup writes, so there is nothing to take out of it.
    """
    paths = [config_path(app, home, env), *([hook_paths(home, app, env)] if app in MERGED else [])]
    for path in paths:
        try:
            if path.suffix == ".toml":
                why = codex_toml.refusal(read(path))
                if why and not (only_ours and "amoire" not in read(path)):
                    return f"{path} {why}"
                continue
            load_json(path)
        except (ValueError, OSError) as error:
            if only_ours and isinstance(error, ValueError):
                text = path.read_text(encoding="utf-8", errors="replace")
                if not any(trace in text for trace in OUR_TRACES):
                    continue
            return str(error)
    return None


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def edit_json(path: Path, change: Callable[[Json], object]) -> bool:
    """Apply change(data) and write only if the data differs from what is already on disk."""
    data = load_json(path)
    before = copy.deepcopy(data)
    change(data)
    if data == before and path.exists():
        return False
    return write_text(path, as_json(data))


# ---- what setup changed ----


def state_path() -> Path:
    return settings.DATA.parent / "setup.json"


def load_state() -> Json:
    try:
        return load_json(state_path())
    except ValueError:
        return {}  # uninstall then takes out what it recognises, but can't put earlier values back


def save_state(state: Json) -> None:
    write_text(state_path(), as_json(state), backup=False)


# ---- the MCP server ----


def servers(config: Json, app: str) -> Json | None:
    """The dict that holds the named MCP servers inside an app's JSON config."""
    found: object = config
    for key in SERVERS[app]:
        found = found.get(key) if isinstance(found, dict) else None
    return found if isinstance(found, dict) else None


def hides_said(config: Json, app: str) -> bool:
    """Whether the user told amoire to keep their literal words from this app."""
    entry = (servers(config, app) or {}).get("amoire")
    if not isinstance(entry, dict):
        return False
    command, args = entry.get("command"), entry.get("args")
    return HIDE in [*(command if isinstance(command, list) else []), *(args if isinstance(args, list) else [])]


def hides_said_in(app: str, home: Path, env: Env | None = None) -> bool:
    path = config_path(app, home, env)
    if app == "codex":
        return f'"{HIDE}"' in codex_toml.split(read(path))[0]
    return hides_said(load_json(path), app)


def add_codex_server(path: Path, command: list[str]) -> tuple[bool, str]:
    """(whether the file changed, amoire's tables as they were)."""
    text = read(path)
    why = codex_toml.refusal(text)
    if why:
        raise ValueError(f"{path} {why}")
    previous = codex_toml.split(text)[0]
    if f'"{HIDE}"' in previous and HIDE not in command:
        command = [*command, HIDE]  # setup must not undo a choice about privacy
    new = codex_toml.with_server(text, command)
    codex_toml.parsed(new)  # never write what can't be read back
    return write_text(path, new), previous


def add_server(config: Json, app: str, command: list[str]) -> None:
    if hides_said(config, app) and HIDE not in command:
        command = [*command, HIDE]  # setup must not undo a choice about privacy
    if app == "opencode":
        entry: Json = {"type": "local", "command": list(command)}
    else:
        entry = {"type": "stdio", "command": command[0], "args": list(command[1:])}
        if app == "claude":
            entry["env"] = {}
        else:
            entry["tools"] = ["*"]
    for key in SERVERS[app]:
        config = config.setdefault(key, {})
    config["amoire"] = entry


def prune(config: Json, keys: tuple[str, ...]) -> None:
    """Takes out the dicts along these keys that are empty, from the inside out."""
    inner = config.get(keys[0])
    if not isinstance(inner, dict):
        return
    if keys[1:]:
        prune(inner, keys[1:])
    if not inner:
        del config[keys[0]]


def install_mcp(
    home: Path, command: list[str], targets: list[str], env: Env | None = None, log: Log = print
) -> dict[str, tuple[str, bool]]:
    """Add (or update) the `amoire` MCP server in each target app. Returns {app: (path, changed)}."""
    out = {}
    state = load_state()
    for app in targets:
        path = config_path(app, home, env)
        existed = path.exists()
        if app == "codex":
            changed, tables = add_codex_server(path, command)
            before = {"amoire": tables} if tables else {}
        else:
            before = servers(load_json(path), app) or {}
            changed = edit_json(path, partial(add_server, app=app, command=command))
        if changed:
            state.setdefault("mcp", {}).setdefault(
                app,
                {
                    "path": str(path),
                    "had": "amoire" in before,
                    "previous": before.get("amoire"),
                    "created_file": not existed,
                },
            )
            save_state(state)  # at once: whatever stops setup later, this can be undone
        out[app] = (str(path), changed)
        log(f"  {'updated' if changed else 'already set'}: {path}")
    return out


def revert_mcp(home: Path, env: Env | None = None, state: Json | None = None, log: Log = print) -> list[str]:
    """Remove amoire's MCP server (or restore the entry setup replaced) in every app. Returns changed paths."""
    state = load_state() if state is None else state
    changed = []
    for app in LABELS:
        path = config_path(app, home, env)
        if app == "codex":
            if revert_codex_server(path, state.get("mcp", {}).get(app, {}), log):
                changed.append(str(path))
            continue
        try:
            config = load_json(path)
        except ValueError as error:
            log(f"  skipped {path}: {error}")
            continue
        named = servers(config, app)
        if not named or "amoire" not in named:
            continue
        entry = state.get("mcp", {}).get(app, {})
        if entry.get("had"):
            named["amoire"] = entry.get("previous")
        else:
            del named["amoire"]
            prune(config, SERVERS[app])
        if not config and entry.get("created_file", True):
            path.unlink()
        else:
            write_text(path, as_json(config))
        changed.append(str(path))
        log(f"  reverted: {path}")
    return changed


def revert_codex_server(path: Path, entry: Json, log: Log) -> bool:
    text = read(path)
    if not codex_toml.split(text)[0]:
        return False
    why = codex_toml.refusal(text)
    if why:
        log(f"  skipped {path}: it {why}")
        return False
    new = codex_toml.without_server(text, entry.get("previous") if entry.get("had") else None)
    if not new and entry.get("created_file", True):
        path.unlink()
    else:
        write_text(path, new)
    log(f"  reverted: {path}")
    return True


# ---- the Memory section in the instruction files ----


def fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest()


def has_memory_section(path: Path) -> bool:
    if not path.exists():
        return False
    text = path.read_text(encoding="utf-8").lower()
    return MEMORY_MARK in text or ("amoire" in text and "recall" in text)


def add_memory_section(path: Path) -> bool:
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    for section in MEMORY_BEFORE:
        old = section.rstrip("\n")
        if old in text:
            return write_text(path, text.replace(old, MEMORY_TEXT.rstrip("\n"), 1))
    if has_memory_section(path):
        return False  # the user's own wording stays
    return write_text(path, text.rstrip() + ("\n\n" if text.strip() else "") + MEMORY_TEXT)


def strip_memory_section(text: str) -> str:
    sections = "|".join(re.escape(section.rstrip("\n")) for section in (MEMORY_TEXT, *MEMORY_BEFORE))
    rest = re.sub(rf"(?:\n\n)?(?:{sections})\n?", "", text)
    if rest != text and text.endswith("\n") and rest and not rest.endswith("\n"):
        rest += "\n"
    return rest


def shares_claude(home: Path, env: Env | None = None) -> bool:
    """OpenCode reads its own global AGENTS.md or, only if there is none, Claude Code's CLAUDE.md (seen in 2.6.7).
    So a file made for it would hide the user's other rules.
    """
    env = os.environ if env is None else env
    switches = ("OPENCODE_DISABLE_CLAUDE_CODE", "OPENCODE_DISABLE_CLAUDE_CODE_PROMPT")
    off = any(str(env.get(switch, "")).strip().lower() in ("1", "true") for switch in switches)
    return not off and instructions_path("claude", home).exists()


def add_instructions(app: str, path: Path, noted: Json, log: Log) -> bool:
    """Adds the Memory section, or brings it up to date. noted: the part of setup.json for uninstall."""
    existed, had = path.exists(), has_memory_section(path)
    written = add_memory_section(path)
    if had:
        if written:
            # not noted in setup.json: the backup made now holds the older section, so uninstall must cut it out
            # instead of restoring that
            log(f"  updated Memory section: {path}")
        return written
    log(f"  added Memory section: {path}")
    noted.setdefault(
        f"{app}.instructions",
        {
            "path": str(path),
            "created": not existed,
            "written_sha": fingerprint(path),
            "backup": newest_backup(path) if existed else None,
        },
    )
    return True


def setup_main_memory(home: Path, targets: list[str], env: Env | None = None, log: Log = print) -> list[str]:
    """Turn amoire into the main memory of each target app, with backups. Returns changed paths."""
    changed = []
    state = load_state()
    noted = state.setdefault("main_memory", {})
    before = copy.deepcopy(noted)
    for app in targets:
        path = instructions_path(app, home, env)
        if app == "opencode" and shares_claude(home, env):
            theirs = instructions_path("claude", home)
            made = noted.get("opencode.instructions") or {}
            # made by setup up to 0.0.7, and nothing written in it since
            if path.exists() and made.get("created") and fingerprint(path) == made.get("written_sha"):
                path.unlink()
                del noted["opencode.instructions"]
                changed.append(str(path))
                log(f"  removed: {path}. An earlier setup made it, and it kept OpenCode from reading {theirs}")
            if not path.exists():
                log(
                    f"  OpenCode has no instructions file of its own, so it reads Claude Code's: {theirs}. The Memory section goes there, for both"
                )
                app, path = "claude", theirs
        if add_instructions(app, path, noted, log):
            changed.append(str(path))
    if noted != before:
        save_state(state)
    return changed


def revert_instructions(path: Path, entry: Json, log: Log) -> bool:
    """Puts one instruction file back as it was. Returns whether it was changed."""
    backup = Path(entry["backup"]) if entry.get("backup") and Path(entry["backup"]).exists() else None
    untouched = fingerprint(path) == entry.get("written_sha")
    text = path.read_text(encoding="utf-8")
    rest = strip_memory_section(text)
    if not untouched and rest == text:
        return False
    if entry.get("created") and (untouched or not rest):
        path.unlink()
        log(f"  removed: {path}")
    elif backup and (untouched or not rest):
        shutil.copy2(backup, path)
        log(f"  restored: {path}")
    elif rest == text:
        return False
    elif rest:
        write_text(path, rest)
        log(f"  removed Memory section: {path}")
    else:
        path.unlink()
        log(f"  removed: {path}")
    return True


# ---- Claude Code's own memory ----


def set_auto_memory(home: Path, off: bool = True, log: Log = print) -> bool:
    """Turn Claude Code's own auto memory off or on, recording its previous value so uninstall restores it."""
    path = claude_settings(home)
    existed, before = path.exists(), load_json(path)
    if not edit_json(path, lambda config: config.update(autoMemoryEnabled=not off)):
        log(f"  Claude Code's auto memory was already {'off' if off else 'on'}: {path}")
        return False
    state = load_state()
    state.setdefault("main_memory", {}).setdefault(
        "claude.settings",
        {
            "path": str(path),
            "had": "autoMemoryEnabled" in before,
            "previous": before.get("autoMemoryEnabled"),
            "created_file": not existed,
        },
    )
    save_state(state)
    if off:
        log(
            "  turned Claude Code's own auto memory off: uninstall turns it back on automatically; "
            'if you remove amoire by hand, turn it back on with /memory or "autoMemoryEnabled": true'
        )
    else:
        log(f"  turned Claude Code's own auto memory on: {path}")
    return True


def revert_auto_memory(home: Path, entry: Json | None, log: Log) -> bool:
    """entry: what setup noted about it, None if nothing."""
    path = claude_settings(home)
    try:
        config = load_json(path)
    except ValueError as error:
        if entry:
            log(f"  skipped {path}: {error}")
        return False
    if config.get("autoMemoryEnabled") is not False:
        return False
    if not entry:
        log(
            f"  note: {path} has autoMemoryEnabled false, and setup has no record of its previous value; turn it back on with /memory or set it to true if you want it on"
        )
        return False
    if entry.get("had"):
        config["autoMemoryEnabled"] = entry.get("previous")
    else:
        del config["autoMemoryEnabled"]
    if not config and entry.get("created_file"):
        path.unlink()
        log(f"  removed: {path}")
    else:
        write_text(path, as_json(config))
        log(f"  restored Claude Code's own auto memory: {path}")
    return True


# ---- before-turn recall hooks ----


def hook_paths(home: Path, app: str, env: Env | None = None) -> Path:
    if app == "claude":
        return claude_settings(home)
    if app == "codex":
        return codex_dir(home, env) / "hooks.json"
    if app == "copilot":
        return copilot_dir(home, env) / "hooks" / "amoire.json"
    return home / ".config/opencode/plugins/amoire.ts"


# at a prompt; after a compaction, which drops the lessons; and for a subagent, which gets nothing of the chat
CLAUDE_EVENTS = ("UserPromptSubmit", "SessionStart", "SubagentStart")
# and when it wants to finish. OpenCode asks through its plugin; the others follow if tests/levels.py shows that it helps
FINISH = "Stop"
FINISH_TIME = 75  # seconds: a little over enforce.TIME, so that amoire itself says when it took too long


def events(app: str) -> tuple[str, ...]:
    return (*CLAUDE_EVENTS, FINISH) if app == "claude" else CLAUDE_EVENTS


def hook_text(app: str, command: list[str]) -> str:
    """The hook registration for one app. command is how to start `amoire hook`."""
    if app in MERGED:
        handler = {"type": "command", "command": shlex.join(command), "timeout": 5}
        if app == "codex":  # it cuts off what is over 2,500 tokens by itself, too close to what the hook may send
            handler["additionalContextLimit"] = 5000
        after = {"matcher": "compact", "hooks": [dict(handler)]}
        plain = {"hooks": [handler]}
        hooks = {"UserPromptSubmit": [plain], "SessionStart": [after], "SubagentStart": [plain]}
        if FINISH in events(app):
            hooks[FINISH] = [{"hooks": [{**handler, "timeout": FINISH_TIME}]}]
        return as_json({"hooks": hooks})
    if (
        app == "copilot"
    ):  # at session start only: it drops what a hook on a prompt returns (its hooks reference, 2026-12)
        handler = {"type": "command", "bash": shlex.join([*command, "--json"]), "timeoutSec": 5}
        return as_json({"version": 1, "hooks": {"sessionStart": [handler]}})
    plugin = (
        'import { spawn, spawnSync } from "node:child_process"\n\n'
        f"const COMMAND = {json.dumps(command)}\n"
        "const CACHE = new Map()\n\n"
        "function recall(session, turn, cwd, prompt) {\n"
        "  const key = [session, turn, cwd, prompt].join('\\0')\n"
        "  if (CACHE.has(key)) return CACHE.get(key)\n"
        "  const run = spawnSync(COMMAND[0], [...COMMAND.slice(1), '--json'], {\n"
        "    input: JSON.stringify({ cwd, prompt }), encoding: 'utf8', timeout: 5000,\n"
        "  })\n"
        '  let text = ""\n'
        "  try { text = JSON.parse(run.stdout || '{}').additionalContext || '' } catch {}\n"
        "  if (!text || run.error || run.status || run.stderr) return text // empty or failed: ask again next time\n"
        "  if (CACHE.size >= 20) CACHE.clear()\n"
        "  CACHE.set(key, text)\n"
        "  return text\n"
        "}\n\n"
        "function words(message) {\n"
        "  const said = message?.parts ?? message?.content ?? []\n"
        "  if (typeof said === 'string') return said.trim()\n"
        "  return said.filter((p) => p?.type === 'text').map((p) => p.text).join(' ').trim()\n"
        "}\n\n"
        f"const SENT_BACK = {json.dumps(enforce.SENT_BACK)}\n\n"
        "// what amoire answers to an event of this session; {} if it could not be asked: the agent then goes on as without it\n"
        "function ask(event, sessionID, more = {}) {\n"
        "  return new Promise((resolve) => {\n"
        "    let out = ''\n"
        "    const run = spawn(COMMAND[0], COMMAND.slice(1), { stdio: ['pipe', 'pipe', 'ignore'] })\n"
        f"    const late = setTimeout(() => run.kill(), {FINISH_TIME * 1000})\n"
        "    const done = () => { clearTimeout(late); try { resolve(JSON.parse(out || '{}')) } catch { resolve({}) } }\n"
        "    run.on('error', done)\n"
        "    run.on('close', done)\n"
        "    run.stdin.on('error', () => {})\n"
        "    run.stdout.on('data', (part) => { out += part })\n"
        "    run.stdin.end(JSON.stringify({ hook_event_name: event, session_id: sessionID, ...more }))\n"
        "  })\n"
        "}\n\n"
        "export default {\n"
        '  id: "amoire",\n'
        "  async setup(ctx) {\n"
        '    await ctx.session.hook("context", (event) => {\n'
        "      const asked = (event.messages || []).filter((m) => m?.role === 'user' && !words(m).startsWith(SENT_BACK))\n"
        "      const text = recall(event.sessionID, asked.length, ctx.location.directory, words(asked.at(-1)))\n"
        '      if (text) event.system.push({ type: "text", text })\n'
        "    })\n"
        '    await ctx.session.hook("prompt", (event) => ask("TurnStart", event.sessionID))\n'
        "    // OpenCode waits for this before a turn ends, and goes on if a message came (read and tried in 2.6.7)\n"
        '    await ctx.session.hook("experimental.idle", async ({ sessionID, background }) => {\n'
        "     try {\n"
        "      const session = await ctx.session.get({ sessionID })\n"
        "      if (session?.parentID) return // a subagent: its work is checked when the chat finishes\n"
        '      const answer = await ask("Stop", sessionID, { cwd: ctx.location.directory, background_tasks: background })\n'
        '      if (answer.decision === "block") await ctx.session.synthetic({ sessionID, text: answer.reason })\n'
        "     } catch (error) { console.error('amoire: nothing was checked', error) } // never in the way of the agent\n"
        "    })\n"
        "  },\n"
        "}\n"
    )
    return plugin


def is_our_hook(handler: object) -> bool:
    """Whether a Claude Code hook starts amoire: `.../amoire hook`, or `python .../amoire/hook.py` in a checkout."""
    if not isinstance(handler, dict):
        return False
    try:
        words = [word for word in shlex.split(str(handler.get("command") or "")) if not word.startswith("--")]
    except ValueError:
        return False  # not a command we wrote
    if len(words) < 2:
        return False
    return (Path(words[-2]).name, words[-1]) == ("amoire", "hook") or Path(words[-1]).parts[-2:] == (
        "amoire",
        "hook.py",
    )


def our_hooks(groups: list[Any]) -> list[Json]:
    """Amoire's own handlers among the hook groups."""
    lists = [group.get("hooks") for group in groups if isinstance(group, dict)]
    return [handler for handlers in lists if isinstance(handlers, list) for handler in handlers if is_our_hook(handler)]


def without_our_hook(groups: list[Any]) -> list[Any]:
    """The hook groups less amoire's own; everything else stays as the user has it now."""
    kept = []
    for group in groups:
        handlers = group.get("hooks") if isinstance(group, dict) else None
        if isinstance(handlers, list) and any(map(is_our_hook, handlers)):
            others = [handler for handler in handlers if not is_our_hook(handler)]
            if others:
                kept.append({**group, "hooks": others})
        else:
            kept.append(group)
    return kept


def install_hooks(
    home: Path, targets: list[str], command: list[str], env: Env | None = None, log: Log = print
) -> list[str]:
    """Add automatic before-turn recall to each app, or bring its command up to date. Returns the paths that changed."""
    state = load_state()
    changed = []
    for app in targets:
        path = hook_paths(home, app, env)
        start = [*command, HIDE] if hides_said_in(app, home, env) else command
        existed, before = path.exists(), path.read_text(encoding="utf-8") if path.exists() else None
        if app in MERGED:
            config = load_json(path) if existed else {}
            hooks = config.get("hooks") or {}
            previous = copy.deepcopy(hooks.get("UserPromptSubmit"))
            had_events = {event: event in hooks for event in events(app)}
            ours = our_hooks(hooks.get("UserPromptSubmit") or [])
            for event in events(app):
                old = our_hooks(hooks.get(event) or [])
                for handler in old:
                    handler["command"] = shlex.join(start)  # amoire may have moved
                if not old:
                    entry = json.loads(hook_text(app, start))["hooks"][event][0]
                    config.setdefault("hooks", {}).setdefault(event, []).append(entry)
            if not edit_json(path, lambda data, text=config: data.update(text)):
                log(f"  already set: {path}")
                continue
            state.setdefault("hooks", {}).setdefault(
                app,
                {
                    "path": str(path),
                    "had": previous is not None and not ours,
                    "previous": previous,
                    "created_file": not existed,
                },
            ).setdefault("had_events", had_events)
        else:
            text = hook_text(app, start)
            if existed and before == text:
                log(f"  already set: {path}")
                continue
            if not write_text(path, text):
                continue
            state.setdefault("hooks", {}).setdefault(
                app, {"path": str(path), "had": existed, "previous": before, "created_file": not existed}
            )
        changed.append(str(path))
        log(f"  added before-turn recall: {path}")
    if changed:
        save_state(state)
    return changed


def revert_hooks(home: Path, env: Env | None = None, state: Json | None = None, log: Log = print) -> list[str]:
    """Take out what setup added to the app hooks, putting back earlier values."""
    noted = (load_state() if state is None else state).get("hooks", {})
    changed = []
    for app in LABELS:
        entry = noted.get(app) or {}
        path = hook_paths(home, app, env)
        if not entry and app not in MERGED:
            if path.exists() and "amoire" in path.read_text(encoding="utf-8"):
                path.unlink()
                changed.append(str(path))
                log(f"  removed: {path}")
            continue
        if app in MERGED:
            try:
                config = load_json(path)
            except ValueError as error:
                log(f"  skipped {path}: {error}")
                continue
            hooks = config.get("hooks")
            found = False
            for event in events(app):
                had = entry.get("had") if event == "UserPromptSubmit" else entry.get("had_events", {}).get(event)
                groups = hooks.get(event) if isinstance(hooks, dict) else None
                if not isinstance(groups, list) or (kept := without_our_hook(groups)) == groups:
                    continue
                found = True
                if kept or had:
                    hooks[event] = kept
                else:
                    del hooks[event]
            if not found:
                continue
            if not hooks:
                del config["hooks"]
            if not config and entry.get("created_file"):
                path.unlink()
            else:
                write_text(path, as_json(config))
            changed.append(str(path))
            log(f"  reverted before-turn recall: {path}")
        else:
            previous = entry.get("previous")
            if previous is None:
                path.unlink(missing_ok=True)
            else:
                write_text(path, previous)
            changed.append(str(path))
            log(f"  reverted before-turn recall: {path}")
    return changed


def revert_main_memory(home: Path, env: Env | None = None, state: Json | None = None, log: Log = print) -> list[str]:
    """Restore Claude's auto-memory setting and remove the Memory section from the instruction files."""
    noted = (load_state() if state is None else state).get("main_memory", {})
    changed = []
    if revert_auto_memory(home, noted.get("claude.settings"), log):
        changed.append(str(claude_settings(home)))
    for app in LABELS:
        paths = [instructions_path(app, home, env)]
        if app == "codex":  # which file Codex reads may have changed since setup
            paths = [codex_dir(home, env) / name for name in ("AGENTS.override.md", "AGENTS.md")]
        for path in paths:
            entry = noted.get(f"{app}.instructions") or {}
            if entry.get("path") not in (None, str(path)):
                entry = {}
            if path.exists() and revert_instructions(path, entry, log):
                changed.append(str(path))
    return changed
