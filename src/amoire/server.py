#!/usr/bin/env python3
"""amoire's memory as an MCP server on stdin/stdout, for every project and every app that can call MCP tools.

  server.py                 started by any agent app in the project's folder. The app says its own name when it connects; --client NAME overrules it
  server.py --hide-said     leaves out the user's literal words, for an app whose model is another company's

The project is found by its name, see settings.project. What the apps are told: tools.py. The general steps sent along: skills/. The rules are in records.py, the graph in store.py.
What only the user decides (rules, tidying up) is in the command: memory.py --help
"""

from __future__ import annotations

import json
import os
import re
import sys
from typing import Any

import choicelog
import settings
import tools
from reply import Session
from tools_read import feedback, recall
from tools_save import remember, unsaved

VERSION = "0.1.0"  # a placeholder, no need to bump it: the release workflow puts the real number in the build, and pyproject.toml reads it from here
PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
TOOLS = {"recall": recall, "feedback": feedback, "remember": remember}
FIELDS = {tool["name"]: tuple(tool["inputSchema"]["properties"]) for tool in tools.TOOLS}
ALSO = {
    "recall": {"query": "about", "q": "about"}
}  # what agents call a field instead; without it they got the newest records
HALF = re.compile("[\ud800-\udfff]")  # half of a letter that UTF-16 writes in two: JSON can hold it, no output can
NOT_JSON, NOT_A_REQUEST, NO_METHOD, NO_TOOL, BROKE = -32700, -32600, -32601, -32602, -32603  # JSON-RPC 2.0


def new_session(client: str | None, hide: bool) -> Session:
    """What one connection knows: the app, its project, and (in shown) the lessons recall gave it that no verdict
    has accounted for yet.
    """
    # another app may inherit that variable from a Claude session
    folder = (os.environ.get("CLAUDE_PROJECT_DIR") if client == "claude-code" else None) or os.getcwd()
    return {
        "client": client or "unknown",
        "named": bool(client),
        "hide": hide,
        "project": settings.project(folder),
    }


def failure(i: object, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": i, "error": {"code": code, "message": message}}


def answer(session: Session, message: dict[str, Any]) -> dict[str, Any] | None:
    """The reply to one message, or None for a notification."""
    if "id" not in message:
        return None
    method, params = message.get("method"), message.get("params") or {}
    if method == "initialize":
        result = initialize(session, params)
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": tools.TOOLS}
    elif method == "tools/call":
        if params.get("name") not in TOOLS:
            return failure(message["id"], NO_TOOL, f"no tool {params.get('name')}")
        if params["name"] in ("feedback", "remember"):
            choicelog.noted(session, "tool", name=params["name"])
        result = call(session, params)
    else:
        return failure(message["id"], NO_METHOD, f"unknown method {method}")
    return {"jsonrpc": "2.0", "id": message["id"], "result": result}


def handle(session: Session, message: object) -> dict[str, Any] | None:
    """answer, but no message may end the server: the ones after it would never be answered."""
    if not isinstance(message, dict):
        return failure(None, NOT_A_REQUEST, "not a request")
    try:
        return answer(session, message)
    except (Exception, SystemExit) as error:
        return failure(message.get("id"), BROKE, str(error) or repr(error))


def initialize(session: Session, params: dict[str, Any]) -> dict[str, Any]:
    app = settings.clean(str((params.get("clientInfo") or {}).get("name") or ""))
    if app and not session.get("named", True):
        session.update(new_session(app, session["hide"]))
    choicelog.noted(session, "start")
    asked = params.get("protocolVersion")
    return {
        "protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[0],
        "capabilities": {"tools": {}},
        "serverInfo": {"name": "amoire", "version": VERSION},
        "instructions": tools.INSTRUCTIONS,
    }


def whole(value: Any) -> Any:
    """What an app sent, with every half letter replaced. Printing one ended the server."""
    if isinstance(value, str):
        return HALF.sub("\ufffd", value)
    if isinstance(value, list):
        return [whole(x) for x in value]
    if isinstance(value, dict):
        return {whole(k): whole(x) for k, x in value.items()}
    return value


def known(tool: str, sent: object) -> dict[str, Any]:
    """The fields under the names the tool knows. Raises on any other: left out in silence, the agent believes that it
    counted. One that begins with _ is the app's own business.
    """
    if not isinstance(sent, dict):
        raise ValueError(f"arguments must be an object with these fields: {', '.join(FIELDS[tool])}")
    args = {field: value for field, value in sent.items() if not field.startswith("_")}
    for other, field in ALSO.get(tool, {}).items():
        if other in args and not args.get(field):
            args[field] = args.pop(other)
    unknown = [field for field in args if field not in FIELDS[tool] and (tool, field) != ("remember", "unused")]
    if unknown:  # unused: remember says itself what became of it
        done = "nothing was saved" if tool == "remember" else "nothing was looked up"
        raise ValueError(f"{done}: {tool} has no field {', '.join(unknown)}. Its fields: {', '.join(FIELDS[tool])}")
    return args


def call(session: Session, params: dict[str, Any]) -> dict[str, Any]:
    try:
        args = known(params["name"], params.get("arguments") or {})
        before = set(session.get("drafts", {})) - {str(args.get("draft"))}
        text = TOOLS[params["name"]](session, args) + unsaved(session, before)
    except (Exception, SystemExit) as error:  # the agent reads what went wrong and can try again; the server goes on
        return {"content": [{"type": "text", "text": str(error) or repr(error)}], "isError": True}
    return {"content": [{"type": "text", "text": text}]}


def main() -> None:
    args = sys.argv[1:]
    client = args[args.index("--client") + 1] if "--client" in args else None
    session = new_session(client, "--hide-said" in args)
    sys.stdin.reconfigure(errors="replace")  # one bad byte would end the loop
    for line in sys.stdin:
        if not line.strip():
            continue
        reply: dict[str, Any] | None
        try:
            message = whole(json.loads(line))
        except ValueError:
            reply = failure(None, NOT_JSON, "not JSON")
        else:
            reply = handle(session, message)
        if reply:
            print(json.dumps(reply, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    settings.own_python()
    try:
        main()
    except (BrokenPipeError, KeyboardInterrupt):
        os._exit(0)  # the app has closed
