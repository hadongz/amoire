"""What other agent apps kept: their sessions and memory files. The only file that knows how those apps keep them. It reads them and never changes them.

A source is one session or one memory file: {app, id, ref, folder, title, project, day, last, count, turns}. A turn is
{who, text, at}, and n for the messages of the user, counted from 1. who: user, agent, choice (an option the user picked:
the agent's words), or summary (the app's own).
"""

from __future__ import annotations

import contextlib
import datetime
import json
import os
import re
import sqlite3
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

import settings

Source = dict[str, Any]
Said = tuple[str, str]  # who, text

CLAUDE, OPENCODE, CODEX, NOTE = "Claude Code", "OpenCode", "Codex", "Claude Code's memory"
STEPS = "and follow the steps it prints"  # the end of migrate.sentence(): a session that begins with it was itself a migration
SHORT_ID = 8  # letters of a session's id that are shown, more if two begin alike
OPENCODE_PREFIX = "ses_"  # every id of OpenCode begins with it, so it tells nothing apart
NOBODY = (
    settings.SHARED
)  # sessions opened outside a project: only what is true of the user everywhere can come from them
MACHINE = r"command-name|command-message|command-args|local-command-\w+|bash-(?:input|stdout|stderr)|task-notification|system-reminder|agent-message|teammate-message|user-prompt-submit-hook"
DENIED = "The user doesn't want to proceed with this tool use"
DENIED_SAID = "the user said:"


def is_note(source: Source) -> bool:
    """A memory file, not a session: it holds the agent's words, and its count is letters."""
    return source["app"] == NOTE


def joined(content: Any) -> str:
    """The text of a message, which is a string or a list of blocks."""
    if isinstance(content, str):
        return content
    blocks = content if isinstance(content, list) else []
    return "\n".join(b["text"] for b in blocks if isinstance(b, dict) and b.get("type") == "text" and b.get("text"))


def human(text: str) -> str:
    """What a person typed, without what the app put around it."""
    text = re.sub(rf"<({MACHINE})\b[^>]*>[\s\S]*?</\1>", "", text)
    return "" if re.match(rf"\s*<(?:{MACHINE})\b", text) else text.strip()


def answered(
    questions: Iterable[dict[str, Any]], answers: Iterable[Any], notes: Iterable[str | None] = ()
) -> list[Said]:
    """The turns in a question dialog. What the user typed is theirs; an option they picked is the agent's wording.
    answers: one text or list of texts per question.
    """
    out = []
    for question, given in zip(questions, answers):
        ask = question.get("question") or ""
        labels = {option.get("label") for option in question.get("options") or [] if isinstance(option, dict)}
        for text in [given] if isinstance(given, str) else given or []:
            if text in labels or text and set(text.split(", ")) <= labels:
                out.append(("choice", f"{ask} -> {text}"))
            elif text:
                out += [("agent", ask), ("user", text)]
    return out + [("user", note) for note in notes if note]


# ---- Claude Code ----


def claude_root() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or settings.HOME / ".claude").expanduser() / "projects"


def claude_turns(line: dict[str, Any]) -> list[Said]:
    """The turns in one line of a session."""
    kind, content = line.get("type"), (line.get("message") or {}).get("content")
    if line.get("isSidechain") or line.get("isMeta"):
        return []
    if kind == "assistant":
        return [("agent", joined(content).strip())]
    if kind == "attachment":  # typed while the agent was working
        typed = line.get("attachment") or {}
        is_own = (typed.get("origin") or {}).get("kind", "human") == "human"
        if typed.get("type") == "queued_command" and typed.get("commandMode") == "prompt" and is_own:
            return [("user", human(joined(typed.get("prompt"))))]
        return []
    if kind != "user":
        return []
    if line.get("isCompactSummary"):
        return [("summary", joined(content))]
    out = []
    for block in content if isinstance(content, list) else []:  # a refused step, with what the user said about it
        if isinstance(block, dict) and block.get("type") == "tool_result":
            text = joined(block.get("content"))
            if text.startswith(DENIED) and DENIED_SAID in text:
                out.append(("user", text.split(DENIED_SAID, 1)[1].strip()))
    out += claude_dialog(line.get("toolUseResult"))
    if (line.get("origin") or {}).get("kind") in (None, "human"):
        out.append(("user", human(joined(content))))
    return out


def claude_dialog(result: object) -> list[Said]:
    """The turns in the answer to a question dialog."""
    if not isinstance(result, dict) or not isinstance(result.get("answers"), dict):
        return []
    asked = {q.get("question"): q for q in result.get("questions") or [] if isinstance(q, dict)}
    questions = [asked.get(text, {"question": text}) for text in result["answers"]]
    notes = [note.get("notes") for note in (result.get("annotations") or {}).values() if isinstance(note, dict)]
    return answered(questions, result["answers"].values(), notes)


def claude_sessions(odd: list[str]) -> Iterator[Source]:
    """home: the folder that also holds the memory files of the session's project."""
    seen = set()  # a resumed session repeats the lines of the one before it
    for path in sorted(claude_root().glob("*/*.jsonl"), key=lambda path: path.stat().st_mtime):
        source: Source = {"app": CLAUDE, "id": path.stem, "folder": None, "title": "", "turns": [], "home": path.parent}
        unread = 0
        with path.open(encoding="utf-8", errors="replace") as lines:
            for text in lines:
                try:
                    line = json.loads(text)
                except ValueError:
                    unread += 1
                    continue
                if not isinstance(line, dict):
                    continue
                source["folder"] = source["folder"] or line.get("cwd")
                source["title"] = line.get("aiTitle") or source["title"]
                if line.get("uuid"):
                    if line["uuid"] in seen:
                        continue
                    seen.add(line["uuid"])
                at = line.get("timestamp") or ""
                source["turns"] += [{"who": who, "text": said, "at": at} for who, said in claude_turns(line) if said]
        if unread:
            odd.append(f"{CLAUDE} session {path.stem[:SHORT_ID]}: {unread} lines could not be read")
        yield source


def memory_files(odd: list[str]) -> Iterator[tuple[Path, str, str]]:
    """(file, text, day) of Claude Code's own memory, one file a note. MEMORY.md is only their list."""
    for path in sorted(claude_root().glob("*/memory/*.md")):
        if path.name.lower() == "memory.md":
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as error:
            odd.append(f"memory file {path}: {error}")
            continue
        noted = re.search(r"^\s*modified:\s*[\"']?(\d{4}-\d\d-\d\d)", text, re.M)
        yield path, text, noted[1] if noted else datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()


# ---- OpenCode ----


def opencode_db() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or settings.HOME / ".local/share").expanduser() / "opencode/opencode.db"


def moment(milliseconds: int | None) -> str:
    return datetime.datetime.fromtimestamp((milliseconds or 0) / 1000, datetime.timezone.utc).isoformat()


def opencode_turns(kind: str, message: dict[str, Any], parts: list[dict[str, Any]]) -> list[Said]:
    """The turns in one message of the newer tables; parts: its pieces, for a message that keeps them in a table of
    their own.
    """
    if kind == "user":
        return [("user", human(message.get("text") or joined(message.get("content")) or joined(parts)))]
    out = []
    for block in message.get("content") or parts:
        if block.get("type") == "text":
            out.append(("agent", (block.get("text") or "").strip()))
        elif block.get("type") == "tool" and block.get("name") == "question":
            state = block.get("state") or {}
            questions = (state.get("input") or {}).get("questions") or []
            out += answered(questions, (state.get("metadata") or {}).get("answers") or [])
    return out


def opencode_sessions(odd: list[str]) -> list[Source]:
    """Its database, opened read-only. Newer versions keep sessions in session_v2, older ones in session; what is in
    both is taken from the newer.
    """
    path = opencode_db()
    if not path.exists():
        return []
    try:
        address = f"{path.resolve().as_uri()}?mode=ro"
        with contextlib.closing(sqlite3.connect(address, uri=True, timeout=10)) as db:
            tables = {name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            if not tables & {"session", "session_v2"}:
                odd.append(f"{OPENCODE}: {path} holds no sessions in a form this version knows")
                return []
            out = {}
            if {"session", "message", "part"} <= tables:
                out = {source["id"]: source for source in opencode_old(db)}
            if {"session_v2", "session_message"} <= tables:
                for source in opencode_new(db, "session_part" in tables):
                    if source["turns"] or source["id"] not in out:
                        out[source["id"]] = source
            return list(out.values())
    except (sqlite3.Error, ValueError, KeyError, AttributeError) as error:
        odd.append(f"{OPENCODE}: {path} could not be read, so its sessions are MISSING here: {error!r}")
        return []


def opencode_source(i: str, folder: str, title: str) -> Source:
    return {"app": OPENCODE, "id": i, "folder": folder, "title": title, "turns": []}


def opencode_old(db: sqlite3.Connection) -> Iterator[Source]:
    sessions = "SELECT id, directory, title FROM session WHERE parent_id IS NULL ORDER BY time_created"
    messages = "SELECT id, data, time_created FROM message WHERE session_id = ? ORDER BY time_created, id"
    pieces = "SELECT data FROM part WHERE message_id = ? ORDER BY time_created, id"
    for i, folder, title in db.execute(sessions).fetchall():
        source = opencode_source(i, folder, title)
        for message, data, at in db.execute(messages, (i,)).fetchall():
            parts = [json.loads(piece) for (piece,) in db.execute(pieces, (message,))]
            typed = [p.get("text") or "" for p in parts if p.get("type") == "text" and not p.get("synthetic")]
            who = "user" if json.loads(data).get("role") == "user" else "agent"
            source["turns"].append({"who": who, "text": "\n".join(typed).strip(), "at": moment(at)})
        yield source


def opencode_new(db: sqlite3.Connection, has_parts: bool) -> Iterator[Source]:
    sessions = "SELECT id, directory, title FROM session_v2 WHERE parent_id IS NULL ORDER BY time_created"
    messages = "SELECT id, type, data, time_created FROM session_message WHERE session_id = ? AND type IN ('user', 'assistant') ORDER BY seq"
    pieces = "SELECT message_id, data FROM session_part WHERE type IN ('text', 'tool') ORDER BY message_id, ordinal"
    parts: dict[str, list[dict[str, Any]]] = {}
    for message, data in db.execute(pieces) if has_parts else []:
        parts.setdefault(message, []).append(json.loads(data))
    for i, folder, title in db.execute(sessions).fetchall():
        source = opencode_source(i, folder, title)
        for message, kind, data, at in db.execute(messages, (i,)):
            turns = opencode_turns(kind, json.loads(data), parts.get(message, []))
            source["turns"] += [{"who": who, "text": text, "at": moment(at)} for who, text in turns]
        yield source


# ---- Codex ----


def codex_root() -> Path:
    return Path(os.environ.get("CODEX_HOME") or settings.HOME / ".codex").expanduser()


def codex_turns(kind: str, payload: dict[str, Any]) -> list[Said]:
    """The turns in one line of a session. The messages in its response_item lines also hold what Codex adds itself,
    such as AGENTS.md, so only its events are read.
    """
    if kind == "compacted":
        return [("summary", payload.get("message") or "")]
    if kind != "event_msg":
        return []
    event = payload.get("type")
    if event == "item_completed":
        item = payload.get("item") or {}
        who = {"UserMessage": "user", "AgentMessage": "agent"}.get(item.get("type"))
        blocks = [b for b in item.get("content") or [] if isinstance(b, dict)]
        text = "\n".join(b.get("text") or "" for b in blocks if str(b.get("type")).lower() == "text")
    else:  # older versions; written from memory, never seen in a real file
        who = {"user_message": "user", "agent_message": "agent"}.get(event)
        text = payload.get("message") or ""
    if not who:
        return []
    return [(who, human(text) if who == "user" else text.strip())]


def codex_sessions(odd: list[str]) -> Iterator[Source]:
    """One file a session, under sessions/<year>/<month>/<day>. A subagent's is left out."""
    root = codex_root()
    for path in sorted([*root.glob("sessions/**/rollout-*.jsonl"), *root.glob("archived_sessions/**/rollout-*.jsonl")]):
        source: Source = {"app": CODEX, "id": path.stem[-36:], "folder": None, "title": "", "turns": []}
        unread = 0
        with path.open(encoding="utf-8", errors="replace") as lines:
            for text in lines:
                try:
                    line = json.loads(text)
                    kind, payload = line["type"], line["payload"]
                    if kind == "session_meta":
                        if isinstance(payload.get("source"), dict) or payload.get("thread_source") == "subagent":
                            break
                        source["id"], source["folder"] = payload.get("id") or source["id"], payload.get("cwd")
                    at = line.get("timestamp") or ""
                    source["turns"] += [{"who": w, "text": t, "at": at} for w, t in codex_turns(kind, payload) if t]
                except (ValueError, KeyError, TypeError, AttributeError):
                    unread += 1
        if unread:
            odd.append(f"{CODEX} session {source['id'][:SHORT_ID]}: {unread} lines could not be read")
        yield source


# ---- all of them ----


def gather() -> tuple[list[Source], list[str]]:
    """(sources, remarks), oldest first."""
    odd: list[str] = []
    names: dict[str | None, str] = {}

    def project(folder: str | None) -> str:
        if folder not in names:
            names[folder] = (settings.project(folder) if folder else None) or NOBODY
        return names[folder]

    out = []
    folders: dict[Path, str] = {}  # where Claude Code keeps a project's files: the project's own folder
    own = empty = 0
    for source in [*claude_sessions(odd), *opencode_sessions(odd), *codex_sessions(odd)]:
        home = source.pop("home", None)
        if home and source["folder"]:
            folders.setdefault(home, source["folder"])
        turns = [turn for turn in source["turns"] if turn["text"]]
        said = [turn for turn in turns if turn["who"] == "user"]
        if not said:
            empty += 1
            continue
        if STEPS in said[0]["text"]:
            own += 1
            continue
        for n, turn in enumerate(said, 1):
            turn["n"] = n
        days = {"day": said[0]["at"][:10], "last": said[-1]["at"][:10]}
        out.append({**source, "turns": turns, "project": project(source["folder"]), **days, "count": len(said)})
    for path, text, day in memory_files(odd):
        home = path.parent.parent
        named = settings.clean(re.sub(r"^.*-Projects-", "", home.name)) or NOBODY
        out.append(
            {
                "app": NOTE,
                "id": path.name,
                "folder": str(path),
                "title": "",
                "project": project(folders[home]) if home in folders else named,
                "day": day,
                "last": day,
                "count": len(text),
                "turns": [{"who": "agent", "text": text.strip(), "at": day}],
            }
        )
    if any((settings.HOME / ".copilot/session-state").glob("*/*")):  # said, not skipped in silence
        odd.append("GitHub Copilot CLI has sessions here that this version can't read")
    ids = [source["id"] for source in out]
    for source in out:
        source["ref"] = source["id"] if is_note(source) else short(source["id"], ids)
    if empty:
        odd.append(f"{empty} sessions without a message from the user are left out")
    if own:
        odd.append(f"{own} sessions that were themselves a migration are left out")
    return sorted(out, key=lambda source: (source["day"], source["id"])), odd


def short(i: str, ids: list[str]) -> str:
    """The shortest beginning of an id that no other one has."""
    least = SHORT_ID + (len(OPENCODE_PREFIX) if i.startswith(OPENCODE_PREFIX) else 0)
    for length in range(least, len(i)):
        if sum(other.startswith(i[:length]) for other in ids) == 1:
            return i[:length]
    return i
