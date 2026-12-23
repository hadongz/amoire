#!/usr/bin/env python3
"""One hard stop: no full-length render before the user has approved a moving test of that video.

Optional, and only for people who make videos with Remotion. Approved stills say nothing about motion, and an agent that is asked
"did you check?" answers yes. So this checks facts, it doesn't ask.

  gate.py hook                                           for Claude Code (PreToolUse, Bash and Monitor) and OpenCode (opencode-plugin.ts); reads the call from stdin
  gate.py approve --video V --file TEST.mp4 --said "…"   after the user liked a motion test. TEST.mp4 must move and be older than
                                                         the message; the words must stand in a message the user really sent
  gate.py skip --video V --said "why"                    only for the user, typed as `! gate.py skip …`; the hook refuses it to Claude
  gate.py list

Not caught: a render started from Python code, from `npm run`, or by a program that isn't Remotion.
"""
import sys

MAX_SECONDS = 20  # enough for a motion test; longer counts as the whole video
FPS = 30          # assumed for every composition
MIN_SECONDS = 3   # placeholder to tune: shorter shows no motion worth a verdict
READERS = {"grep", "rg", "echo", "printf", "cat", "sed", "awk", "ps", "pgrep", "pkill", "git", "ls", "head", "tail", "wc", "man", "which"}
SHELLS = {"bash", "sh", "zsh", "source", "."}
RUNNERS = {"node", "tsx", "bun", "deno"}


def data_file():
    from pathlib import Path
    return Path(__file__).resolve().parent / "data/approvals.jsonl"


def approvals(path=None):
    import json
    path = path or data_file()
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()] if path.exists() else []


# ---- what does this command render? ----

def split_heredocs(text):
    """Text between <<E and E is data, not commands, unless a shell reads it or it becomes a script."""
    import re
    keep, bodies, lines = [], [], text.split("\n")
    i = 0
    while i < len(lines):
        keep.append(lines[i])
        for _, word in re.findall(r"(?<!<)<<-?\s*(['\"]?)(\w+)\1", lines[i]):
            start = i + 1; i = start
            while i < len(lines) and lines[i].strip() != word: i += 1
            bodies.append((lines[start - 1], "\n".join(lines[start:i])))
        i += 1
    return "\n".join(keep), bodies


def simple_commands(text):
    """Split shell text into lists of words, one list per simple command."""
    import re, shlex
    text = "\n".join(l for l in text.replace("\\\n", " ").split("\n") if not l.lstrip().startswith("#"))
    def parse(t):
        lex = shlex.shlex(t.replace("\n", " ; "), posix=True, punctuation_chars=True); lex.whitespace_split = True; lex.commenters = ""
        out, now = [], []
        for w in lex:
            if w and set(w) <= set(";|&()"): out.append(now); now = []
            else: now.append(w)
        return [c for c in out + [now] if c]
    try: return parse(text)
    except ValueError: pass  # a quote that doesn't close: go line by line, and on a broken line look only for the render itself
    out = []
    for l in text.split("\n"):
        try: out += parse(l)
        except ValueError:
            m = re.search(r"(?:^|[;&|(]\s*)(?:time\s+)?(?:npx\s+)?remotion\s+render\b.*", l)
            if m: out.append(m.group(0).lstrip(";&|( ").split())
    return out


def branch(script, arg):
    """A script that starts with `case $1 in` does several jobs: keep only the one this call asks for."""
    import re
    from fnmatch import fnmatchcase
    def pick(m):
        for part in m.group(1).split(";;"):
            b = re.match(r"\s*\(?([^)\n]+)\)(.*)", part, re.S)
            if b and any(fnmatchcase(arg, l.strip().strip("\"'")) for l in b.group(1).split("|")): return b.group(2)
        return ""
    return script if "$" in arg else re.sub(r"\bcase\s+\"?\$\{?1\}?\"?\s+in\b(.*?)\besac\b", pick, script, flags=re.S)


def renders(text, cwd, depth=0):
    """Every video render in the text and in the scripts it runs: [(words, where)]. Stills are not video."""
    import os, re
    from pathlib import Path
    name = lambda w: os.path.basename(w)
    text, bodies = split_heredocs(text); var = {}; found = []
    fill = lambda w: re.sub(r"\$\{?(\w+)\}?", lambda m: var.get(m.group(1), m.group(0)), w)
    for line, body in bodies:
        if re.search(r"(?:^|[\s;&|(/])(?:bash|sh|zsh)\s[^|;&]*<<", line): found += renders(body, cwd, depth)
    for raw in simple_commands(text):
        words = [fill(w) for w in raw]
        while words and re.match(r"^\w+=", words[0]): k, v = words.pop(0).split("=", 1); var[k] = v
        while words and words[0] in ("time", "nohup", "exec", "then", "do", "else", "{", "!", "if", "env", "command"): words.pop(0)
        if not words or name(words[0]) in READERS: continue
        if words[0] == "cd" and len(words) > 1: cwd = os.path.join(cwd, os.path.expanduser(words[1])); continue
        at = next((i for i, (a, b) in enumerate(zip(words, words[1:])) if b == "render" and re.search(r"(^|/)(remotion(@\S+)?|cli(@\S+)?|remotion-cli\.js)$", a)), None)
        if at is not None:
            if "--sequence" not in words: found.append((words[at + 2:], cwd))
            continue
        if name(words[0]) in SHELLS and "-c" in words[1:-1]: found += renders(words[words.index("-c") + 1], cwd, depth); continue
        if words[0] == "eval": found += renders(" ".join(words[1:]), cwd, depth); continue
        run = words[1:] if name(words[0]) in SHELLS | RUNNERS | {"npx"} else words[:1]
        for w in run[:3]:
            if not re.search(r"\.(sh|m?js|cjs|ts)$", w) or depth > 2: continue
            path = os.path.join(cwd, os.path.expanduser(w)); src = [b for l, b in bodies if name(w) in l]  # written by this same command
            if not src:
                try: src = [Path(path).read_text(encoding="utf-8", errors="replace")]
                except OSError: src = []
            for s in src:
                if w.endswith(".sh"): found += [(ws + [path], c) for ws, c in renders(branch(s, (words[words.index(w) + 1:] or [""])[0]), cwd, depth + 1)]
                elif "renderMedia(" in s: found.append(([path], cwd))
            break
    return found


def seconds(words):
    """How long the render says it is. No --frames, or one that only a script knows, means the whole video."""
    import re
    m = re.search(r"--frames[= ](\d+)(?:-(\d+))?(?= |$)", " ".join(words))
    return None if not m else (int(m.group(2) or m.group(1)) - int(m.group(1)) + 1) / FPS


def videos(words, cwd, text):
    """Which video: from the render's own words, else the folder, else anything the command names. A project without
    src/videos/<name> counts as one video, called after its folder."""
    import re
    from pathlib import Path
    pat = r"src/videos/([\w-]+)"
    for t in (" ".join(words), cwd, text):
        got = set(re.findall(pat, t))
        if got: return got
    here = Path(cwd).resolve()
    root = next((d for d in (here, *here.parents) if (d / "package.json").exists() or (d / ".git").exists()), here)
    return set() if (root / "src/videos").is_dir() else {root.name}


def decide(command, cwd, approved):
    """None = let it run. Otherwise the reason it is refused."""
    import re
    if re.search(r"gate\.py['\"]?\s+skip\b", split_heredocs(command)[0]) and any("skip" in c and any(w.endswith("gate.py") for w in c) and c[0] not in READERS for c in simple_commands(split_heredocs(command)[0])):
        return "Only the user can skip the motion test. Ask them; they can type:  ! python3 " + __file__ + " skip --video <slug> --said \"why\""
    full, short = [], 0.0
    for words, where in renders(command, cwd):
        s = seconds(words)
        if s is None or s > MAX_SECONDS: full.append((words, where))
        else: short += s
    if short > MAX_SECONDS: full.append((["(several short renders)"], cwd))
    for words, where in full:
        vs = videos(words, where, command)
        if vs and vs <= approved: continue
        v = ", ".join(sorted(vs)) or "<slug>"
        return (f"Refused: this renders a whole video ({v}) and the user has not approved a motion test of it. Approved stills don't count: they "
                f"don't show motion.\nDo this instead: 1. Render only the part that must convince, {MAX_SECONDS} s at most, with the length written out: "
                f"--frames=0-{MAX_SECONDS * FPS - 1}. 2. Show it to the user and stop. 3. When they like it: python3 {__file__} approve --video {v} --file <test.mp4> --said \"their words\". "
                "If the test already exists and they liked it, do step 3 now. Don't cut the film into short renders to get around this.")
    return None


def hook():
    import json
    call = json.load(sys.stdin); command = (call.get("tool_input") or {}).get("command") or ""
    if not any(x in command for x in ("render", ".sh", "js", ".ts", "gate.py")): return 0  # most calls end here
    try: why = decide(command, call.get("cwd") or ".", {a["video"] for a in approvals()})
    except Exception as e:  # a bug here must not stop ordinary work, only what might be a render
        why = f"gate.py failed ({e!r}) on a command that mentions a render. Tell the user." if "remotion render" in command else None
    if why: print(why, file=sys.stderr); return 2
    return 0


# ---- recording an approval ----

def user_messages(folder):
    """What the user really sent: (time, text). Reports of agents are 'user' records too, but not from a human."""
    import json
    for p in folder.glob("*.jsonl"):
        with open(p, encoding="utf-8", errors="replace") as f:
            for l in f:
                if '"human"' not in l: continue
                try: r = json.loads(l)
                except ValueError: continue
                if r.get("type") != "user" or (r.get("origin") or {}).get("kind") != "human": continue
                c = (r.get("message") or {}).get("content")
                yield r["timestamp"], c if isinstance(c, str) else "\n".join(b.get("text", "") for b in c or [] if b.get("type") == "text")


def opencode_messages(file, db=None):
    """The same from OpenCode, for sessions opened in a folder above the file. A session with a parent is an agent's."""
    import datetime as dt, json, sqlite3
    from pathlib import Path
    db = db or Path.home() / ".local/share/opencode/opencode.db"
    if not db.exists(): return
    above = [str(d) for d in file.resolve().parents]; c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try: rows = c.execute("select m.time_created, m.data from session_message m join session_v2 s on s.id = m.session_id where m.type = 'user' and s.parent_id is null "
                          f"and s.directory in ({','.join('?' * len(above))})", above).fetchall()
    except sqlite3.Error as e: print(f"OpenCode's sessions could not be read: {e}", file=sys.stderr); rows = []
    finally: c.close()
    for t, data in rows: yield dt.datetime.fromtimestamp(t / 1000, dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"), json.loads(data).get("text") or ""


def all_messages(file):
    import re
    from pathlib import Path
    for d in file.resolve().parents:
        p = Path.home() / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(d))
        if p.is_dir(): yield from user_messages(p); break
    yield from opencode_messages(file)


def approve(video, file, said, folder=None, out=None):
    import datetime as dt, json, re, subprocess
    if not file.is_file(): sys.exit(f"not saved: no file {file}")
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=nb_frames:format=duration", "-of", "json", str(file)], capture_output=True, text=True)
    info = json.loads(p.stdout or "{}"); length = float(info.get("format", {}).get("duration", 0))
    if not info.get("streams") or length < MIN_SECONDS: sys.exit(f"not saved: {file.name} is not a video of at least {MIN_SECONDS} s. Stills don't show motion")
    made = dt.datetime.fromtimestamp(file.stat().st_mtime, dt.timezone.utc)
    flat = lambda s: re.sub(r"\s+", " ", s.replace(" / ", " ")).strip().lower()
    if len(flat(said)) < 2: sys.exit("not saved: give the user's words")
    hits = [(t, m) for t, m in (user_messages(folder) if folder else all_messages(file)) if flat(said) in flat(m)]
    after = [(t, m) for t, m in hits if dt.datetime.fromisoformat(t.replace("Z", "+00:00")) > made]
    if not after: sys.exit("not saved: " + ("the user said this before the test was made, so it isn't about the test" if hits else "the user never sent these words. Quote them exactly"))
    when, whole = max(after)
    save({"video": video, "file": str(file), "seconds": round(length, 1), "made": made.isoformat(timespec="seconds"), "said_at": when, "said": whole}, out)
    print(f"saved: {video} may be rendered in full. The user's whole message was:\n  {whole}\nIf that is not a yes to the motion, tell them now.")


def save(rec, out=None):
    import json
    out = out or data_file(); out.parent.mkdir(exist_ok=True)
    with open(out, "a", encoding="utf-8") as f: f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main():
    if sys.argv[1:2] == ["hook"]: sys.exit(hook())
    import argparse
    from pathlib import Path
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); s = p.add_subparsers(dest="cmd", required=True)
    a = s.add_parser("approve"); k = s.add_parser("skip"); s.add_parser("list")
    for q in (a, k): q.add_argument("--video", required=True); q.add_argument("--said", required=True)
    a.add_argument("--file", required=True, type=Path); o = p.parse_args()
    if o.cmd == "approve": approve(o.video, o.file, o.said)
    elif o.cmd == "skip": save({"video": o.video, "skipped": True, "said": o.said}); print(f"saved: {o.video} may be rendered without a motion test")
    else: [print(f"{r['video']}: {'skipped by the user' if r.get('skipped') else r['file']}: {r['said']}") for r in approvals()] or print("nothing approved yet")


if __name__ == "__main__": main()
