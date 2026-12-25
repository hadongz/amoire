#!/usr/bin/env python3
"""The memory map: a local web page that shows what amoire remembers and how it hangs together.

  python3 app.py            opens http://127.0.0.1:4747; Ctrl-C stops it
  python3 app.py --no-open  the same without opening the browser

It reads the graph in data/graph, the memory itself, and never writes. The page listens on this Mac only.
Your own questions in Cypher: python3 memory.py ask "MATCH ..."
"""
import hashlib, http.server, json, re, signal, sys, webbrowser
from pathlib import Path

import records, server, settings, store, worth

ROOT = Path(__file__).resolve().parent
PORT = 4747
GROUPS = {**dict.fromkeys(settings.LESSONS, "lesson"), "verdict": "verdict"}  # everything else is "fact"


# ---- what the map shows ----

def graph():
    """(nodes, links) of every project, as plain dicts. Same records as recall shows: no sealed guess, nothing retired."""
    nodes, links, ids = {}, [], {}; every = store.load_all(); won = worth.won(every)
    for name, raw in every.items():
        rs = records.shown(raw)
        if not rs: continue
        hub = f"project:{name}"; nodes[hub] = {"key": hub, "label": "Project", "group": "hub", "kind": "project", "title": name, "project": name}
        for r in rs:
            kind = r.get("type") or r.get("kind") or "fact"; key = f"{name}:{r['id']}"; ids[key] = r
            what = str(r.get("what") or "")
            n = {"key": key, "label": "Record", "group": GROUPS.get(kind, "fact"), "kind": kind, "id": r["id"], "project": name, "title": str(r.get("tag") or (what if len(what) < 60 else what[:57] + "…")), "what": what}
            for k in ("lesson", "ask", "check", "said", "date", "at", "part", "status", "score", "felt", "felt_why", "general", "when", "only_here", "via", "chose"):
                if r.get(k) not in (None, ""): n[k] = r[k] if isinstance(r[k], (str, int, float)) else json.dumps(r[k], ensure_ascii=False)
            if kind == "verdict" and server.ended(r): n["went"] = server.ended(r)
            if key in won: n["helped"], n["misled"] = won[key]  # counted here and not in the page, so that the map, recall and stats say the same
            nodes[key] = n; over = hub
            if r.get("part"):
                over = f"part:{name}/{r['part']}"
                if over not in nodes:
                    nodes[over] = {"key": over, "label": "Part", "group": "hub", "kind": "part", "title": str(r["part"]), "project": name}; links.append((over, "PART_OF", hub))
            links.append((key, "PART_OF", over))
    for key, r in ids.items():
        for rel, target in r.get("links") or []:
            to = target if ":" in target else f"{key.split(':')[0]}:{target}"; rel = re.sub(r"\W", "_", rel).upper()
            if to in ids and to != key and (key, rel, to) not in links: links.append((key, rel, to))
    links += [(f"{name}:{x['id']}", "CORRECTS", f"{name}:{i}") for name, raw in every.items() for i, xs in records.corrections(raw).items() for x in xs if {f"{name}:{x['id']}", f"{name}:{i}"} <= ids.keys()]
    links += [(key, "SEEN_IN", to) for key, r in ids.items() for to in r.get("seen", []) if to in ids]  # a trait is shared, the verdicts that show it are in their projects
    shared = [(key, "GENERAL", "general") for key, r in ids.items() if r.get("general")]  # drawn, not stored: recall finds these by the job's words
    if shared: nodes["general"] = {"key": "general", "label": "General", "group": "hub", "kind": "general", "title": "General lessons", "what": "They hold outside their own project. A job in any project can recall them, in their general wording only."}; links += shared
    return sorted(nodes.values(), key=lambda n: n["key"]), sorted(links)


def choices():
    """What agents asked before a costly step, newest first, and how many sessions asked at all. From the log server.noted writes; a verdict closes the choices its session asked about before it."""
    try: text = settings.choices().read_text(encoding="utf-8")
    except FileNotFoundError: text = ""
    out, sessions, waiting = [], {}, {}
    for l in text.splitlines():
        try: x = json.loads(l); s, p, what = x["session"], x["project"], x["what"]
        except (ValueError, KeyError, TypeError): continue  # a line cut off by a kill
        sessions.setdefault(s, {"project": p, "at": x.get("at"), "asked": 0})
        if what == "choice":
            c = {"key": f"{s}:{len(out)}", "project": p, "at": x.get("at"), "client": x.get("client"), "choosing": x.get("choosing"), "instead": x.get("instead"), "shown": [f"{p}:{i}" for i in x.get("shown") or []]}
            sessions[s]["asked"] += 1; out.append(c); waiting.setdefault(s, []).append(c)
        elif what == "judged":
            for c in waiting.pop(s, []): c["verdict"] = f"{p}:{x.get('verdict')}"
    return out[::-1], list(sessions.values())


def version():
    """Changes with every save, whichever program made it. It only looks at the files, so the page can ask every second without the graph being read."""
    seen = sorted((str(p), s.st_mtime_ns, s.st_size) for p in [*settings.STORE.rglob("*"), settings.choices()] if p.is_file() for s in [p.stat()])
    return '"' + hashlib.sha256(repr(seen).encode()).hexdigest()[:16] + '"'


# ---- the page ----

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, code, body, kind="application/json", **more):
        body = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        for k, v in (("Content-Type", kind + "; charset=utf-8"), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                     ("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'"), *more.items()): self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"): return self.send(403, {"error": "local use only"})  # a website that points its name at this Mac
        if self.path == "/": return self.send(200, (ROOT / "web/index.html").read_bytes(), "text/html")  # built from ui/, see README
        if self.path != "/api/graph": return self.send(404, {"error": "not found"})
        try:
            tag = version()  # before the graph is read: a save in between is then fetched next time, not missed
            if self.headers.get("If-None-Match") == tag: self.send_response(304); self.send_header("ETag", tag); self.end_headers(); return
            (nodes, links), (asked, sessions) = graph(), choices()
        except (Exception, SystemExit) as e: return self.send(503, {"state": "failed", "error": str(e)})
        self.send(200, {"nodes": nodes, "links": links, "choices": asked, "sessions": sessions}, ETag=tag)


def main():
    settings.own_python()
    try: web = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H)
    except OSError: sys.exit(f"Port {PORT} is taken. The map may already be open: http://127.0.0.1:{PORT}")
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))
    print(f"Memory map: http://127.0.0.1:{PORT}   (Ctrl-C stops it)", flush=True)
    if "--no-open" not in sys.argv: webbrowser.open(f"http://127.0.0.1:{PORT}")
    try: web.serve_forever()
    except KeyboardInterrupt: pass
    finally: print("stopped")


if __name__ == "__main__": main()
