"""amoire's table in Codex's config.toml, as text in and text out. `appconfig.py` reads and writes the file.

Python can't write TOML (and reads it only from 3.11), so only the lines of `[mcp_servers.amoire]` and its
subtables are touched: the user's comments and order stay. A form this can't edit that way is refused.
"""

from __future__ import annotations

import json
import re
from typing import Any

KEY = r"""(?:[A-Za-z0-9_-]+|"[^"]*"|'[^']*')"""
HEADER = re.compile(rf"^\s*\[\[?\s*({KEY}(?:\s*\.\s*{KEY})*)\s*\]\]?\s*(?:#.*)?$")
OTHER_FORM = re.compile(r"""^\s*(?:mcp_servers\s*[.=]|["']?amoire["']?\s*[.=])""", re.M)
OURS = ["mcp_servers", "amoire"]


def path_of(line: str) -> list[str] | None:
    """The keys of a table header, None for any other line."""
    found = HEADER.match(line)
    return [key.strip("\"'") for key in re.findall(KEY, found[1])] if found else None


def split(text: str) -> tuple[str, str]:
    """(amoire's tables, everything else). Comments and blank lines before the next table stay with the rest."""
    ours: list[str] = []
    rest: list[str] = []
    tail: list[str] = []  # blank and comment lines that may belong to the next table
    inside = False
    for line in text.splitlines(keepends=True):
        path = path_of(line)
        if path is not None:
            inside = path[:2] == OURS
            rest += tail
            tail = []
        if not inside:
            rest.append(line)
        elif not line.strip() or line.lstrip().startswith("#"):
            tail.append(line)
        else:
            ours += [*tail, line]
            tail = []
    return "".join(ours), "".join(rest + tail)


def parsed(text: str) -> dict[str, Any] | None:
    """The file as data, None before Python 3.11. ValueError if it isn't TOML."""
    try:
        import tomllib
    except ImportError:
        return None
    return tomllib.loads(text)


def refusal(text: str) -> str | None:
    """Why this file can't be edited, else None."""
    try:
        parsed(text)
    except ValueError as error:
        return f"is not valid TOML: {error}"
    if OTHER_FORM.search(text):
        return "sets MCP servers in a form this can't edit (dotted keys or an inline table)"
    return None


def without_keys(lines: list[str], keys: tuple[str, ...]) -> list[str]:
    """The lines less these keys, with the further lines of a value that spans several."""
    out, depth = [], 0
    for line in lines:
        if depth == 0 and not re.match(rf"\s*(?:{'|'.join(keys)})\s*=", line):
            out.append(line)
            continue
        bare = re.sub(r""""(?:\\.|[^"\\])*"|'[^']*'|#.*""", "", line)
        depth += bare.count("[") - bare.count("]")
    return out


def with_server(text: str, command: list[str]) -> str:
    """The file with amoire started by this command. Other settings of the table and its subtables stay."""
    values = [
        f"command = {json.dumps(command[0], ensure_ascii=False)}\n",
        f"args = {json.dumps(command[1:], ensure_ascii=False)}\n",
    ]
    lines = text.splitlines(keepends=True)
    at = next((n for n, line in enumerate(lines) if path_of(line) == OURS), None)
    if at is None:
        start = text.rstrip("\n") + "\n\n" if text.strip() else ""
        return start + "[mcp_servers.amoire]\n" + "".join(values)
    end = next((n for n in range(at + 1, len(lines)) if path_of(lines[n]) is not None), len(lines))
    body = without_keys(lines[at + 1 : end], ("command", "args"))
    header = lines[at].rstrip("\n") + "\n"
    return "".join([*lines[:at], header, *values, *body, *lines[end:]])


def without_server(text: str, previous: str | None = None) -> str:
    """The file less amoire's tables; previous: the tables to put back."""
    rest = split(text)[1].rstrip("\n")
    parts = [part for part in (rest, (previous or "").strip("\n")) if part]
    return "\n\n".join(parts) + "\n" if parts else ""
