#!/usr/bin/env python3
"""The memory map: a local web page that shows what amoire remembers and how it hangs together.

  python3 app.py            opens http://127.0.0.1:4747; Ctrl-C stops it
  python3 app.py --no-open  the same without opening the browser
  python3 app.py --detach   keeps running in the background after the terminal returns

It reads the graph in data/graph, the memory itself, and never writes. The page listens on this Mac only.
Your own questions in Cypher: python3 memory.py ask "MATCH ..."
"""

from __future__ import annotations

import argparse
import hashlib
import http.server
import json
import os
import re
import signal
import sys
import webbrowser
from typing import Any

import records
import settings
import store
import worth
from records import Record

PORT = 4747
GROUPS = {**dict.fromkeys(settings.LESSONS, "lesson"), "verdict": "verdict"}  # everything else is "fact"
DETAILS = "lesson ask check said date at part status score felt felt_why general when only_here via chose".split()
HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; img-src data:; connect-src 'self'; frame-ancestors 'none'",
}
Node = dict[str, Any]
Link = tuple[str, str, str]  # from, kind, to


# ---- what the map shows ----


def graph() -> tuple[list[Node], list[Link]]:
    """(nodes, links) of every project, as plain dicts. Same records as recall shows: no sealed guess, nothing
    retired.
    """
    every = store.load_all()
    won = worth.won(every)
    nodes: dict[str, Node] = {}
    links: list[Link] = []
    shown: dict[str, Record] = {}
    for name, recs in every.items():
        for r in records.shown(recs):
            key = f"{name}:{r['id']}"
            shown[key] = r
            nodes[key] = record_node(key, name, r)
            if key in won:  # counted here and not in the page, so that the map, recall and stats say the same
                nodes[key]["helped"], nodes[key]["misled"] = won[key]
            links.append((key, "PART_OF", hub(nodes, links, name, r.get("part"))))
    links += record_links(every, shown)
    general = [(key, "GENERAL", "general") for key, r in shown.items() if r.get("general")]
    if general:  # drawn, not stored: recall finds these by the job's words
        nodes["general"] = {
            "key": "general",
            "label": "General",
            "group": "hub",
            "kind": "general",
            "title": "General lessons",
            "what": "They hold outside their own project. A job in any project can recall them, in their general wording only.",
        }
        links += general
    return sorted(nodes.values(), key=lambda node: node["key"]), sorted(links)


def record_node(key: str, name: str, r: Record) -> Node:
    kind = r.get("type") or r["kind"]
    node = {
        "key": key,
        "label": "Record",
        "group": GROUPS.get(kind, "fact"),
        "kind": kind,
        "id": r["id"],
        "project": name,
        "title": r["tag"],
        "what": r["what"],
    }
    for field in DETAILS:
        value = r.get(field)
        if value not in (None, ""):  # an app can send anything as text, also a list
            node[field] = value if isinstance(value, (str, int, float)) else json.dumps(value, ensure_ascii=False)
    if kind == "verdict" and worth.ended(r):
        node["went"] = worth.ended(r)
    return node


def hub(nodes: dict[str, Node], links: list[Link], name: str, part: str | None) -> str:
    """The key of the mark a record hangs on, its part or else its project. Makes those that are not there yet."""
    project = f"project:{name}"
    if project not in nodes:
        nodes[project] = {
            "key": project,
            "label": "Project",
            "group": "hub",
            "kind": "project",
            "title": name,
            "project": name,
        }
    if not part:
        return project
    key = f"part:{name}/{part}"
    if key not in nodes:
        nodes[key] = {"key": key, "label": "Part", "group": "hub", "kind": "part", "title": part, "project": name}
        links.append((key, "PART_OF", project))
    return key


def record_links(every: dict[str, list[Record]], shown: dict[str, Record]) -> list[Link]:
    """The links between records that are on the map, each once."""
    found: dict[Link, None] = {}
    for key, r in shown.items():
        name = key.split(":")[0]
        for rel, target in r.get("links", []):
            to = target if ":" in target else f"{name}:{target}"
            if to in shown and to != key:
                found[key, re.sub(r"\W", "_", rel).upper(), to] = None
    out = list(found)
    for name, recs in every.items():
        for i, newer in records.corrections(recs).items():
            pairs = [(f"{name}:{x['id']}", f"{name}:{i}") for x in newer]
            out += [(new, "CORRECTS", old) for new, old in pairs if new in shown and old in shown]
    # a trait is shared, the verdicts that show it are in their projects
    out += [(key, "SEEN_IN", to) for key, r in shown.items() for to in r.get("seen", []) if to in shown]
    return out


def choices() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """What agents asked before a costly step, newest first, and how many sessions asked at all.

    From the log tools_read.noted writes; a verdict closes the choices its session asked about before it.
    """
    try:
        text = settings.choices().read_text(encoding="utf-8")
    except FileNotFoundError:
        text = ""
    asked: list[dict[str, Any]] = []
    sessions: dict[str, dict[str, Any]] = {}
    waiting: dict[str, list[dict[str, Any]]] = {}
    for line in text.splitlines():
        try:
            entry = json.loads(line)
            session, project, what = entry["session"], entry["project"], entry["what"]
        except (ValueError, KeyError, TypeError):
            continue  # a line cut off by a kill
        sessions.setdefault(session, {"project": project, "at": entry.get("at"), "asked": 0})
        if what == "choice":
            choice = {
                "key": f"{session}:{len(asked)}",
                "project": project,
                **{field: entry.get(field) for field in ("at", "client", "choosing", "instead")},
                "shown": [f"{project}:{i}" for i in entry.get("shown") or []],
            }
            sessions[session]["asked"] += 1
            asked.append(choice)
            waiting.setdefault(session, []).append(choice)
        elif what == "judged":
            for choice in waiting.pop(session, []):
                choice["verdict"] = f"{project}:{entry.get('verdict')}"
    return asked[::-1], list(sessions.values())


def version() -> str:
    """Changes with every save, whichever program made it. It only looks at the files, so the page can ask every
    second without the graph being read.
    """
    files = [path for path in [*settings.STORE.rglob("*"), settings.choices()] if path.is_file()]
    seen = sorted((str(path), stat.st_mtime_ns, stat.st_size) for path in files for stat in [path.stat()])
    return '"' + hashlib.sha256(repr(seen).encode()).hexdigest()[:16] + '"'


# ---- the page ----


class Page(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args: Any) -> None:
        """Keeps the terminal quiet: the page asks every second."""

    def send(self, code: int, body: bytes, kind: str, **more: str) -> None:
        self.send_response(code)
        own = {"Content-Type": f"{kind}; charset=utf-8", "Content-Length": str(len(body))}
        for name, value in {**own, **HEADERS, **more}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def send_data(self, code: int, data: dict[str, Any], **more: str) -> None:
        self.send(code, json.dumps(data, ensure_ascii=False).encode(), "application/json", **more)

    def do_GET(self) -> None:
        if self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
            self.send_data(403, {"error": "local use only"})  # a website that points its name at this Mac
        elif self.path == "/":  # built from ui/, see README
            self.send(200, (settings.HERE / "web/index.html").read_bytes(), "text/html")
        elif self.path == "/api/graph":
            self.send_graph()
        else:
            self.send_data(404, {"error": "not found"})

    def send_graph(self) -> None:
        try:
            tag = version()  # before the graph is read: a save in between is then fetched next time, not missed
            if self.headers.get("If-None-Match") == tag:
                self.send_response(304)
                self.send_header("ETag", tag)
                self.end_headers()
                return
            (nodes, links), (asked, sessions) = graph(), choices()
        except (Exception, SystemExit) as error:  # the page shows what went wrong and asks again
            self.send_data(503, {"state": "failed", "error": str(error)})
            return
        self.send_data(200, {"nodes": nodes, "links": links, "choices": asked, "sessions": sessions}, ETag=tag)


def silence() -> None:
    """Detach stdin, stdout and stderr from the terminal."""
    devnull = os.open(os.devnull, os.O_RDWR)
    for fd in (0, 1, 2):
        os.dup2(devnull, fd)
    if devnull > 2:
        os.close(devnull)


def detach() -> int | None:
    """Fork a child in its own session. Returns the child's PID in the parent and None in the child."""
    ready_read, ready_write = os.pipe()
    sys.stdout.flush()
    sys.stderr.flush()
    pid = os.fork()
    if pid:
        os.close(ready_write)
        os.read(ready_read, 1)  # wait until the child has left the terminal's session
        os.close(ready_read)
        return pid
    os.close(ready_read)
    os.setsid()
    silence()
    os.write(ready_write, b"1")
    os.close(ready_write)
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--no-open", action="store_true", help="do not open the browser")
    parser.add_argument("--detach", action="store_true", help="keep running in the background after the terminal returns")
    options = parser.parse_args()
    settings.own_python()
    address = f"http://127.0.0.1:{PORT}"
    try:
        web = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Page)
    except OSError:
        sys.exit(f"Port {PORT} is taken. The map may already be open: {address}")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    if options.detach:
        child = detach()
        if child is not None:
            print(f"Memory map: {address}   (detached, pid {child}; stop with kill {child})", flush=True)
            if not options.no_open:
                webbrowser.open(address)
            return
    else:
        print(f"Memory map: {address}   (Ctrl-C stops it)", flush=True)
        if not options.no_open:
            webbrowser.open(address)
    try:
        web.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        print("stopped")


if __name__ == "__main__":
    main()
