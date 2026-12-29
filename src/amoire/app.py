#!/usr/bin/env python3
"""The memory map: a local web page that shows what amoire remembers and how it hangs together.

  python3 app.py            opens http://127.0.0.1:4747; Ctrl-C stops it
  python3 app.py --no-open  the same without opening the browser
  python3 app.py --detach   keeps running in the background after the terminal returns
  python3 app.py --restart  stops a map already running on the port, then starts this one

It reads the graph in data/graph, the memory itself, and never writes to it. All it writes is, in the log of choices, how a
choice ended, by a verdict or closed without one, and whether you call it good or bad, and which findings of the scan you keep as they are, each when you click for it. The page listens on this Mac only.
Your own questions in Cypher: python3 memory.py ask "MATCH ..."
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import http.server
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from typing import Any

import choicelog
import complaints
import records
import scan
import settings
import store
import worth
from records import Record

PORT = 4747
MOST_POSTED = 10_000  # what the page sends is a few short names
GROUPS = {**dict.fromkeys(settings.LESSONS, "lesson"), "verdict": "verdict"}  # everything else is "fact"
DETAILS = (
    "short lesson ask check said gist date at part status score felt felt_why general when only_here via chose".split()
)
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
    for name, recs in every.items():
        for i, verdicts in worth.ignored(recs).items():  # it fitted, the work missed it, and nobody had followed it
            key = i if ":" in i else f"{name}:{i}"
            if key in nodes:
                nodes[key].setdefault("ignored", []).extend(f"{name}:{x}" for x in verdicts if f"{name}:{x}" in shown)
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
    if r.get("unsaid"):  # under another name, so that no number on the page counts it
        node["unsaid"] = node.pop("score")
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


def ending(project: str, verdict: str | None) -> dict[str, Any]:
    """How a choice ended: by a verdict, closed without one, or not yet."""
    if not verdict:
        return {}
    return {"closed": True} if verdict == choicelog.CLOSED else {"verdict": f"{project}:{verdict}"}


def choices() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """What agents asked before a costly step, newest first, and how many sessions asked at all."""
    if wrong := choicelog.unreadable():
        raise ValueError(wrong)
    asked, sessions = choicelog.read()

    def key(choice: dict[str, Any], i: str) -> str:
        return f"{choice['project']}:{i}"

    out = [
        {
            **{
                field: choice[field] for field in ("project", "id", "at", "client", "choosing", "instead", "was", "why")
            },
            "took": choicelog.TOOK.get(choice["took"]),
            "key": key(choice, choice["id"]),
            "shown": [key(choice, i) for i in choice["shown"]],
            **ending(choice["project"], choice["verdict"]),
        }
        for choice in asked
    ]
    return out[::-1], list(sessions.values())


def complained() -> list[dict[str, Any]]:
    """What the user wanted changed, newest first, each time with the verdict it was said in."""
    return [
        {
            **c,
            "key": f"{c['project']}:{c['id']}",
            "said": [{**x, "record": f"{c['project']}:{x['verdict']}"} for x in c["said"]],
        }
        for c in complaints.of_all()
    ]


def settle(sent: dict[str, Any]) -> None:
    if type(sent["closed"]) is not bool:
        raise ValueError("closed is true or false")
    complaints.settle(str(sent["project"]), str(sent["complaint"]), sent["closed"])


def version() -> str:
    """Changes with every save, whichever program made it. It only looks at the files, so the page can ask every
    second without the graph being read.
    """
    files = [path for path in [*settings.STORE.rglob("*"), settings.choices(), complaints.path()] if path.is_file()]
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

    def is_local(self) -> bool:
        """False, and answered, for a website that points its name at this Mac."""
        if self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
            return True
        self.send_data(403, {"error": "local use only"})
        return False

    def do_GET(self) -> None:
        if not self.is_local():
            return
        if self.path == "/":  # built from ui/, see README
            self.send(200, (settings.HERE / "web/index.html").read_bytes(), "text/html")
        elif self.path == "/api/graph":
            self.send_graph()
        elif self.path == "/api/scan":
            self.send_scan()
        else:
            self.send_data(404, {"error": "not found"})

    def do_POST(self) -> None:
        if not self.is_local():
            return
        # another website can post a form here, but not JSON, and its Origin is not ours
        own = self.headers.get("Origin") in (f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}")
        if not own or self.headers.get("Content-Type") != "application/json":
            self.send_data(403, {"error": "only this page may do that"})
            return
        if self.path not in ("/api/link", "/api/keep", "/api/rate", "/api/complaint"):
            self.send_data(404, {"error": "not found"})
            return
        try:
            body = self.rfile.read(min(int(self.headers.get("Content-Length") or 0), MOST_POSTED))
            sent = json.loads(body)
            if self.path == "/api/keep":
                scan.keep(str(sent["finding"]))
            elif self.path == "/api/complaint":
                settle(sent)
            elif self.path == "/api/rate":
                choicelog.rate(*(str(sent[field]) for field in ("project", "choice", "was")))
            else:
                scan.link(*(str(sent[field]) for field in ("project", "choice", "verdict")))
        except (KeyError, TypeError, ValueError) as error:
            self.send_data(400, {"error": str(error)})
            return
        except (Exception, SystemExit) as error:
            self.send_data(503, {"error": str(error)})
            return
        self.send_data(200, {"done": True})

    def send_scan(self) -> None:
        try:
            found = scan.scan()
        except (Exception, SystemExit) as error:
            self.send_data(503, {"error": str(error)})
            return
        self.send_data(200, found)

    def send_graph(self) -> None:
        try:
            tag = version()  # before the graph is read: a save in between is then fetched next time, not missed
            if self.headers.get("If-None-Match") == tag:
                self.send_response(304)
                self.send_header("ETag", tag)
                self.end_headers()
                return
            (nodes, links), (asked, sessions), wanted = graph(), choices(), complained()
        except (Exception, SystemExit) as error:  # the page shows what went wrong and asks again
            self.send_data(503, {"state": "failed", "error": str(error)})
            return
        self.send_data(
            200,
            {
                "nodes": nodes,
                "links": links,
                "choices": asked,
                "sessions": sessions,
                "complaints": wanted,
            },
            ETag=tag,
        )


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


def is_map(port: int) -> bool:
    """True when an amoire map answers on the local port."""
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
        conn.request("GET", "/", headers={"Host": f"127.0.0.1:{port}"})
        response = conn.getresponse()
        body = response.read()
        conn.close()
        return response.status == 200 and b"<title>amoire</title>" in body
    except (OSError, http.client.HTTPException):
        return False


def listener_pids(port: int) -> list[int]:
    """Pids listening on the local port: /proc on Linux, lsof on macOS and other Unix."""
    if Path("/proc/net/tcp").exists():
        target = f"{port:04X}"
        inodes: set[str] = set()
        for name in ("/proc/net/tcp", "/proc/net/tcp6"):
            try:
                lines = Path(name).read_text().splitlines()[1:]
            except OSError:
                continue
            for line in lines:
                parts = line.split()
                if len(parts) > 9 and parts[3] == "0A" and parts[1].rsplit(":", 1)[-1].upper() == target:
                    inodes.add(parts[9])
        found: set[int] = set()
        for proc in Path("/proc").iterdir():
            if not proc.name.isdigit():
                continue
            try:
                for fd in (proc / "fd").iterdir():
                    link = os.readlink(fd)
                    if link.startswith("socket:[") and link[8:-1] in inodes:
                        found.add(int(proc.name))
                        break
            except OSError:
                continue
        return sorted(found)
    try:
        out = subprocess.run(
            ["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"], capture_output=True, text=True, timeout=2
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return sorted(int(x) for x in out.split() if x.isdigit())


def port_free(port: int) -> bool:
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def stop_running(port: int) -> bool:
    """Stop the map already running on the port, if there is one."""
    if not is_map(port):
        return False
    pids = listener_pids(port)
    if not pids:
        sys.exit(f"The map is running at http://127.0.0.1:{port}, but its process could not be found.")
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        except PermissionError:
            sys.exit(f"The map is running as pid {pid}, which this user cannot stop.")
    deadline = time.time() + 5
    while not port_free(port):
        if time.time() > deadline:
            sys.exit(f"The map (pid {', '.join(map(str, pids))}) did not stop within 5 seconds.")
        time.sleep(0.05)
    print(f"Stopped the map (pid {', '.join(map(str, pids))})", flush=True)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--no-open", action="store_true", help="do not open the browser")
    parser.add_argument(
        "--detach", action="store_true", help="keep running in the background after the terminal returns"
    )
    parser.add_argument("--restart", action="store_true", help="stop a map already running on the port, then start")
    options = parser.parse_args()
    settings.own_python()
    address = f"http://127.0.0.1:{PORT}"
    if options.restart:
        stop_running(PORT)
    try:
        web = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Page)
    except OSError:
        sys.exit(f"Port {PORT} is taken. The map may already be open: {address} (use --restart to replace it)")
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
