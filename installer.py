"""The `amoire setup` wizard: find the agent apps on this machine, add amoire's MCP server to them,
make amoire their main memory if asked, and import Claude Code's project memory files.

Every file it edits is backed up beside itself with a `.bak-<time>` suffix first, and running it
again changes nothing that is already right. Raw session transcripts are never touched.
"""
import argparse, copy, datetime, hashlib, json, os, re, shlex, shutil, stat, sys
from pathlib import Path

import records, settings, store

LABELS = {"claude": "Claude Code", "opencode": "OpenCode", "copilot": "GitHub Copilot CLI"}
MEMORY_MARK = "amoire is the only memory"
MEMORY_TEXT = """# Memory
- amoire is the only memory. Call its `recall` before starting a task, and again after a compaction.
- Save my verdicts, lasting preferences and proven lessons with its `remember`.
- If amoire isn't available, say so at once. Don't save memories anywhere else.
"""


def copilot_dir(home, env=None):
    env = os.environ if env is None else env
    override = env.get("COPILOT_HOME")
    return Path(override).expanduser() if override else Path(home) / ".copilot"


def detect(home, which=None, env=None):
    """Which supported agent apps are on this machine: their config folder or their command exists."""
    which = which or shutil.which
    home = Path(home)
    found = []
    if (home / ".claude").exists() or (home / ".claude.json").exists() or which("claude"): found.append("claude")
    if (home / ".config/opencode").exists() or which("opencode"): found.append("opencode")
    if copilot_dir(home, env).exists() or which("copilot"): found.append("copilot")
    return found


def server_command():
    """How the apps should start this copy of amoire. AMOIRE_MCP_COMMAND overrides it."""
    override = os.environ.get("AMOIRE_MCP_COMMAND")
    if override: return shlex.split(override)
    launcher = Path(sys.executable).parent / "amoire"
    if launcher.exists(): return [str(launcher), "server"]
    return [sys.executable, str(Path(__file__).resolve().parent / "server.py")]


def _backup(path):
    if not path.exists(): return None
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    dst = path.with_name(f"{path.name}.bak-{stamp}"); n = 1
    while dst.exists():
        n += 1; dst = path.with_name(f"{path.name}.bak-{stamp}-{n}")
    shutil.copy2(path, dst)
    return dst


def write_text(path, text, backup=True):
    """Write atomically; return False when nothing changed. The old file is backed up beside itself."""
    path = Path(path)
    if path.exists():
        old = path.read_text(encoding="utf-8")
        if old == text: return False
        if backup: _backup(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp-amoire")
    tmp.write_text(text, encoding="utf-8")
    if path.exists(): os.chmod(tmp, stat.S_IMODE(path.stat().st_mode))
    tmp.replace(path)
    return True


def load_json(path):
    path = Path(path)
    if not path.exists(): return {}
    text = path.read_text(encoding="utf-8")
    if not text.strip(): return {}
    try: data = json.loads(text)
    except ValueError as e: raise ValueError(f"{path} is not valid JSON: {e}")
    if not isinstance(data, dict): raise ValueError(f"{path} is not a JSON object")
    return data


def edit_json(path, change, log=print):
    """Apply change(data) and write only if the data differs from what is already on disk."""
    path = Path(path)
    data = load_json(path); before = copy.deepcopy(data)
    change(data)
    if data == before and path.exists(): return False
    return write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def _claude_install(data, command):
    data.setdefault("mcpServers", {})["amoire"] = {"type": "stdio", "command": command[0], "args": list(command[1:]), "env": {}}


def _opencode_install(data, command):
    data.setdefault("mcp", {}).setdefault("servers", {})["amoire"] = {"type": "local", "command": list(command)}


def _copilot_install(data, command):
    data.setdefault("mcpServers", {})["amoire"] = {"type": "stdio", "command": command[0], "args": list(command[1:]), "tools": ["*"]}


def install_mcp(home, command, targets, env=None, log=print):
    """Add (or update) the `amoire` MCP server in each target app. Returns {app: (path, changed)}."""
    home = Path(home); out = {}
    for t in targets:
        if t == "claude": path, change = home / ".claude.json", _claude_install
        elif t == "opencode": path, change = home / ".config/opencode/opencode.json", _opencode_install
        elif t == "copilot": path, change = copilot_dir(home, env) / "mcp-config.json", _copilot_install
        else: continue
        changed = edit_json(path, lambda d, f=change: f(d, command), log=log)
        out[t] = (str(path), changed)
        log(f"  {'updated' if changed else 'already set'}: {path}")
    return out


def has_memory_section(text):
    low = text.lower()
    return MEMORY_MARK in low or ("amoire" in low and "recall" in low)


def add_memory_section(path):
    path = Path(path)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if has_memory_section(text): return False
    sep = "\n\n" if text.strip() else ""
    return write_text(path, text.rstrip() + sep + MEMORY_TEXT)


def setup_main_memory(home, targets, env=None, log=print):
    """Turn amoire into the main memory of each target app, with backups. Returns changed paths."""
    home = Path(home); changed = []
    if "claude" in targets:
        settings_path = home / ".claude/settings.json"
        if edit_json(settings_path, lambda d: d.__setitem__("autoMemoryEnabled", False), log=log):
            changed.append(str(settings_path)); log(f"  disabled Claude Code's own auto memory: {settings_path}")
        instructions = home / ".claude/CLAUDE.md"
        if add_memory_section(instructions):
            changed.append(str(instructions)); log(f"  added Memory section: {instructions}")
    if "opencode" in targets:
        instructions = home / ".config/opencode/AGENTS.md"
        if add_memory_section(instructions):
            changed.append(str(instructions)); log(f"  added Memory section: {instructions}")
    if "copilot" in targets:
        instructions = copilot_dir(home, env) / "copilot-instructions.md"
        if add_memory_section(instructions):
            changed.append(str(instructions)); log(f"  added Memory section: {instructions}")
    return changed


# ---- migrating Claude Code's project memory files ----

def claude_memory_files(home):
    projects = Path(home) / ".claude/projects"
    if not projects.is_dir(): return []
    return [f for d in sorted(projects.iterdir()) if (m := d / "memory").is_dir() for f in sorted(m.glob("*.md")) if f.name.lower() != "memory.md"]


def claude_cwd(project_dir):
    """The project folder Claude Code stored transcripts for; its sessions all carry the same cwd."""
    for f in sorted(Path(project_dir).glob("*.jsonl")):
        try:
            with f.open(encoding="utf-8", errors="replace") as fh:
                for n, line in enumerate(fh):
                    if n >= 50: break
                    if '"cwd"' not in line: continue
                    try: d = json.loads(line)
                    except ValueError: continue
                    if isinstance(d, dict) and d.get("cwd"): return d["cwd"]
        except OSError: continue
    return None


def project_for_memory(project_dir, home):
    project_dir = Path(project_dir); cwd = claude_cwd(project_dir)
    if cwd:
        old = settings.HOME; settings.HOME = Path(home)
        try:
            name = settings.project(Path(cwd))
            if name: return name
        finally:
            settings.HOME = old
    raw = project_dir.name.lstrip("-")
    m = re.search(r"Projects-(.+)$", raw)
    return settings.clean(m.group(1) if m else raw.split("-")[-1]) or "claude-memory"


def _scalar(value):
    s = value.strip()
    if len(s) >= 2 and s[0] == s[-1] == '"':
        try: return json.loads(s)
        except ValueError: pass
    if len(s) >= 2 and s[0] == s[-1] == "'": return s[1:-1]
    return s


def parse_memory(text):
    """Claude memory markdown: simple YAML frontmatter plus a body."""
    meta = {}
    if text.startswith("---"):
        lines = text.splitlines(keepends=True)
        if lines and lines[0].strip() == "---":
            end = next((i for i, l in enumerate(lines[1:], 1) if l.strip() == "---"), None)
            if end is not None:
                for l in lines[1:end]:
                    if ":" not in l: continue
                    k, v = l.split(":", 1)
                    if k[:1].isspace(): meta["metadata." + k.strip()] = _scalar(v)
                    else: meta[k.strip()] = _scalar(v)
                return meta, "".join(lines[end + 1:]).strip()
    return meta, text.strip()


def build_import_record(path, home):
    """A memory file becomes one fact, or a lesson when Claude marked it as feedback."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    meta, body = parse_memory(text)
    description = meta.get("description") or ""
    title = meta.get("name") or ""
    if title: title = re.sub(r"[-_]+", " ", title)
    else: title = " ".join((description or body).split()[:8])
    title = " ".join(title.split()[:8]).strip()
    what = body or description or title
    if not title or not what: return None

    kind = "lesson" if meta.get("metadata.type") == "feedback" else "fact"
    modified = meta.get("metadata.modified") or ""
    date = modified[:10] if re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", modified) else datetime.date.today().isoformat()
    rec = {"kind": kind, "date": date, "for": ["all"], "tag": title, "what": what,
           "source": "user" if meta.get("metadata.type") in ("feedback", "user") else "ours", "cues": ["claude-memory"]}
    if kind == "lesson":
        question = description or title
        rec["check"] = question if question.rstrip().endswith("?") else f"Did the work follow this: {question.rstrip('. ')}?"
        rec["only_here"] = "Imported from Claude Code's project memory; not checked for use elsewhere"
    return project_for_memory(path.parent.parent, home), rec


def add_imported(name, rec):
    """Save unless an identical record (same tag and what) is already there. Returns (id, added)."""
    def change(rs):
        for r in rs:
            if r.get("tag") == rec.get("tag") and r.get("what") == rec.get("what"): return r["id"], False
        new = {**rec, "id": records.next_id(rs, rec["kind"])}
        rs.append(new)
        return new["id"], True
    return store.change(name, change)


def migrate_claude_memory(home, log=print):
    """Import Claude Code's project memory/*.md files once each; a manifest in amoire's data folder makes reruns no-ops."""
    home = Path(home); files = claude_memory_files(home)
    if not files: return {"files": 0, "added": 0, "skipped": 0, "failed": 0, "projects": []}
    manifest_path = settings.DATA.parent / "imports.json"
    try: manifest = load_json(manifest_path)
    except ValueError: manifest = {}
    added = skipped = failed = 0; projects = []
    for f in files:
        try:
            raw = f.read_bytes(); digest = hashlib.sha256(raw).hexdigest(); key = str(f.resolve())
            if manifest.get(key, {}).get("sha") == digest:
                skipped += 1; continue
            built = build_import_record(f, home)
            if not built:
                skipped += 1; continue
            name, rec = built
            try: rid, was_new = add_imported(name, rec)
            except SystemExit as e:
                failed += 1; log(f"  skipped {f}: {e}"); continue
            manifest[key] = {"sha": digest, "project": name, "record": rid}
            if was_new:
                added += 1; projects.append(name); log(f"  imported {name}/{rid}: {rec['tag']}")
            else: skipped += 1
        except Exception as e:
            failed += 1; log(f"  skipped {f}: {e}")
    write_text(manifest_path, json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", backup=False)
    return {"files": len(files), "added": added, "skipped": skipped, "failed": failed, "projects": sorted(set(projects))}


# ---- the wizard ----

def tty_input(prompt):
    try:
        with open("/dev/tty", "r+") as t:
            t.write(prompt); t.flush()
            line = t.readline()
            if line == "": raise EOFError
            return line.strip()
    except OSError:
        return input(prompt).strip()


def ask_yes(prompt, default, read=None):
    read = read or tty_input
    suffix = " [Y/n] " if default else " [y/N] "
    while True:
        ans = read(prompt + suffix).strip().lower()
        if not ans: return default
        if ans in ("y", "yes"): return True
        if ans in ("n", "no"): return False
        print("Please answer y or n.")


def choose_subset(found, read, log=print):
    for i, t in enumerate(found, 1): log(f"  {i}. {LABELS[t]}")
    ans = read("Numbers to configure (comma-separated, empty for none): ").strip()
    picked = set()
    for token in re.split(r"[,\s]+", ans):
        if token.isdigit() and 1 <= int(token) <= len(found): picked.add(found[int(token) - 1])
    return [t for t in found if t in picked]


def run(home, read=None, env=None, log=print, command=None):
    home = Path(home); read = read or tty_input
    found = detect(home, env=env)
    if not found:
        log("No supported agent app found (Claude Code, OpenCode, GitHub Copilot CLI).")
        log("You can still add amoire by hand: any app that starts a local MCP server can run: " + " ".join(command or server_command()))
    else:
        log("Found: " + ", ".join(LABELS[t] for t in found))

    targets = []
    if found:
        if ask_yes(f"Add amoire's MCP server to all of them ({', '.join(LABELS[t] for t in found)})? ", True, read):
            targets = list(found)
        else:
            targets = choose_subset(found, read, log)

    if targets:
        log("Installing the MCP server: " + " ".join(command or server_command()))
        install_mcp(home, command or server_command(), targets, env=env, log=log)
        if ask_yes("Use amoire as the main memory source (backups are made; old memories are kept)? ", True, read):
            changed = setup_main_memory(home, targets, env=env, log=log)
            if not changed: log("  already set up")
        else:
            log("  kept each app's own memory settings")

    files = claude_memory_files(home)
    if files:
        log(f"Found {len(files)} Claude Code memory file(s).")
        if ask_yes("Import them into amoire (leaves raw session transcripts untouched)? ", False, read):
            s = migrate_claude_memory(home, log=log)
            log(f"  imported {s['added']}, skipped {s['skipped']}" + (f", failed {s['failed']}" if s["failed"] else ""))
            if s["projects"]: log("  updated projects: " + ", ".join(s["projects"]))

    log("Done. Close and reopen your agent apps; open a new session so amoire is loaded.")
    launcher = Path(sys.executable).parent / "amoire"
    hint = f"{launcher} list --all" if launcher.exists() else "amoire list --all"
    log(f"Backups of edited files sit beside them as *.bak-<time>. Check the memory with: {hint}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="amoire setup", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--home", help="home folder to configure (default: your home; useful for testing)")
    a = p.parse_args(argv)
    home = Path(a.home).expanduser().resolve() if a.home else Path.home()
    try:
        run(home)
    except (EOFError, KeyboardInterrupt):
        print("\nStopped; nothing else was changed.")
        raise SystemExit(2)


if __name__ == "__main__":
    main()
