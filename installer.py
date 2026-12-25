"""The `amoire setup` wizard: find the agent apps on this machine, add amoire's MCP server to them,
add the Memory instruction section if asked, optionally turn Claude Code's own auto memory off
(recording its previous value so `amoire uninstall` turns it back on), and import Claude Code's
project memory files. `amoire uninstall` reverts every setup change, then asks before removing
imported records, the app folder and the memory folder.

Every file it edits is backed up beside itself with a `.bak-<time>` suffix first, and running setup
again changes nothing that is already right. Raw session transcripts are never touched.
"""
import argparse, copy, datetime, hashlib, json, os, re, shlex, shutil, stat, subprocess, sys
from pathlib import Path

import records, settings, store

LABELS = {"claude": "Claude Code", "opencode": "OpenCode", "copilot": "GitHub Copilot CLI"}
MEMORY_MARK = "amoire is the only memory"
MEMORY_TEXT = """# Memory
- amoire is the only memory. Call its `recall` before starting a task, and again after a compaction.
- Save my verdicts, lasting preferences and proven lessons with its `remember`.
- If amoire isn't available, say so at once. Don't save memories anywhere else.
"""


def state_path(): return settings.DATA.parent / "setup.json"


def load_state():
    path = state_path()
    if not path.exists(): return {}
    try:
        data = load_json(path)
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def save_state(state):
    write_text(state_path(), json.dumps(state, indent=2, ensure_ascii=False) + "\n", backup=False)


def _sha_text(text): return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _newest_backup(path):
    paths = list(path.parent.glob(path.name + ".bak-*"))
    return str(max(paths, key=lambda p: (p.stat().st_mtime, p.name))) if paths else None


def _mcp_container(data, target, create=False):
    """The dict that holds the named MCP servers inside an app's JSON config."""
    if target in ("claude", "copilot"):
        if create: return data.setdefault("mcpServers", {})
        c = data.get("mcpServers"); return c if isinstance(c, dict) else None
    if create:
        return data.setdefault("mcp", {}).setdefault("servers", {})
    m = data.get("mcp"); c = m.get("servers") if isinstance(m, dict) else None
    return c if isinstance(c, dict) else None


def _mcp_prune(data, target):
    if target in ("claude", "copilot"):
        if isinstance(data.get("mcpServers"), dict) and not data["mcpServers"]: del data["mcpServers"]
        return
    m = data.get("mcp")
    if isinstance(m, dict):
        if isinstance(m.get("servers"), dict) and not m["servers"]: del m["servers"]
        if not m: del data["mcp"]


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
    home = Path(home); out = {}; state = load_state(); dirty = False
    for t in targets:
        if t == "claude": path, change = home / ".claude.json", _claude_install
        elif t == "opencode": path, change = home / ".config/opencode/opencode.json", _opencode_install
        elif t == "copilot": path, change = copilot_dir(home, env) / "mcp-config.json", _copilot_install
        else: continue
        existed = path.exists(); before = load_json(path) if existed else {}
        container = _mcp_container(before, t)
        had = bool(container and "amoire" in container); previous = copy.deepcopy(container["amoire"]) if had else None
        changed = edit_json(path, lambda d, f=change: f(d, command), log=log)
        if changed:
            state.setdefault("mcp", {}).setdefault(t, {"path": str(path), "had": had, "previous": previous, "created_file": not existed})
            dirty = True
        out[t] = (str(path), changed)
        log(f"  {'updated' if changed else 'already set'}: {path}")
    if dirty: save_state(state)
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
    home = Path(home); changed = []; state = load_state(); mm = state.setdefault("main_memory", {}); dirty = False

    def add_instructions(key, path):
        nonlocal dirty
        existed = path.exists()
        if add_memory_section(path):
            changed.append(str(path)); log(f"  added Memory section: {path}")
            mm.setdefault(key, {"path": str(path), "created": not existed, "written_sha": _sha_text(path.read_text(encoding="utf-8")),
                                "backup": _newest_backup(path) if existed else None})
            dirty = True

    if "claude" in targets: add_instructions("claude.instructions", home / ".claude/CLAUDE.md")
    if "opencode" in targets: add_instructions("opencode.instructions", home / ".config/opencode/AGENTS.md")
    if "copilot" in targets: add_instructions("copilot.instructions", copilot_dir(home, env) / "copilot-instructions.md")
    if dirty: save_state(state)
    return changed


def set_auto_memory(home, off=True, log=print):
    """Optionally turn Claude Code's own auto memory off, recording its previous value so uninstall restores it."""
    path = Path(home) / ".claude/settings.json"; existed = path.exists()
    before = load_json(path) if existed else {}
    had = "autoMemoryEnabled" in before; previous = copy.deepcopy(before.get("autoMemoryEnabled"))
    value = False if off else True
    if not edit_json(path, lambda d: d.__setitem__("autoMemoryEnabled", value), log=log):
        log(f"  Claude Code's auto memory was already {'off' if off else 'on'}: {path}")
        return False
    state = load_state()
    state.setdefault("main_memory", {}).setdefault("claude.settings", {"path": str(path), "had": had, "previous": previous, "created_file": not existed})
    save_state(state)
    if off:
        log("  turned Claude Code's own auto memory off: uninstall turns it back on automatically; "
            "if you remove amoire by hand, turn it back on with /memory or \"autoMemoryEnabled\": true")
    else:
        log(f"  turned Claude Code's own auto memory on: {path}")
    return True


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


# ---- uninstalling: revert what setup changed ----

def revert_mcp(home, env=None, state=None, log=print):
    """Remove amoire's MCP server (or restore the entry setup replaced) in every app. Returns changed paths."""
    home = Path(home); state = load_state() if state is None else state; changed = []
    for t in ("claude", "opencode", "copilot"):
        if t == "claude": path = home / ".claude.json"
        elif t == "opencode": path = home / ".config/opencode/opencode.json"
        else: path = copilot_dir(home, env) / "mcp-config.json"
        if not path.exists(): continue
        try: data = load_json(path)
        except ValueError as e: log(f"  skipped {path}: {e}"); continue
        container = _mcp_container(data, t)
        if not container or "amoire" not in container: continue
        entry = state.get("mcp", {}).get(t, {})
        if entry.get("had"):
            container["amoire"] = entry.get("previous")
        else:
            del container["amoire"]; _mcp_prune(data, t)
        if not data and entry.get("created_file", True):
            path.unlink()
        else:
            write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        changed.append(str(path)); log(f"  reverted: {path}")
    return changed


def strip_memory_section(text):
    block = re.escape(MEMORY_TEXT.rstrip("\n"))
    new = re.sub(r"(?:\n\n)?" + block + r"\n?", "", text)
    if new != text and text.endswith("\n") and new and not new.endswith("\n"): new += "\n"
    return new, new != text


def revert_main_memory(home, env=None, state=None, log=print):
    """Restore Claude's auto-memory setting and remove the Memory section from the instruction files."""
    home = Path(home); state = load_state() if state is None else state; mm = state.get("main_memory", {}); changed = []
    sp = home / ".claude/settings.json"; entry = mm.get("claude.settings")
    if entry and sp.exists():
        try: data = load_json(sp)
        except ValueError as e: log(f"  skipped {sp}: {e}"); data = None
        if isinstance(data, dict) and data.get("autoMemoryEnabled") is False:
            if entry.get("had"): data["autoMemoryEnabled"] = entry.get("previous")
            else: data.pop("autoMemoryEnabled", None)
            if not data and entry.get("created_file"): sp.unlink(); log(f"  removed: {sp}")
            else: write_text(sp, json.dumps(data, indent=2, ensure_ascii=False) + "\n"); log(f"  restored Claude Code's own auto memory: {sp}")
            changed.append(str(sp))
    elif not entry and sp.exists():
        try: data = load_json(sp)
        except ValueError: data = None
        if isinstance(data, dict) and data.get("autoMemoryEnabled") is False:
            log(f"  note: {sp} has autoMemoryEnabled false, and setup has no record of its previous value; turn it back on with /memory or set it to true if you want it on")
    files = {"claude.instructions": home / ".claude/CLAUDE.md", "opencode.instructions": home / ".config/opencode/AGENTS.md",
             "copilot.instructions": copilot_dir(home, env) / "copilot-instructions.md"}
    for key, path in files.items():
        if not path.exists(): continue
        fe = mm.get(key); text = path.read_text(encoding="utf-8")
        if fe and _sha_text(text) == fe.get("written_sha"):
            if fe.get("created"):
                path.unlink(); changed.append(str(path)); log(f"  removed: {path}"); continue
            backup = fe.get("backup")
            if backup and Path(backup).exists():
                shutil.copy2(backup, path); changed.append(str(path)); log(f"  restored: {path}"); continue
        new, did = strip_memory_section(text)
        if not did: continue
        if not new:
            backup = fe.get("backup") if fe and not fe.get("created") else None
            if backup and Path(backup).exists(): shutil.copy2(backup, path); log(f"  restored: {path}")
            else: path.unlink(); log(f"  removed: {path}")
        else:
            write_text(path, new); log(f"  removed Memory section: {path}")
        changed.append(str(path))
    return changed


def remove_imported_records(log=print):
    """Delete records created by setup's memory import that nothing else points at. Returns counts."""
    manifest_path = settings.DATA.parent / "imports.json"
    if not manifest_path.exists(): return {"removed": 0, "kept": 0}
    try: manifest = load_json(manifest_path)
    except ValueError: return {"removed": 0, "kept": 0}
    entries = {k: v for k, v in manifest.items() if isinstance(v, dict) and v.get("project") and v.get("record")}
    if not entries: return {"removed": 0, "kept": 0}
    every = store.load_all() if settings.STORE.exists() else {}
    cand = {(v["project"], v["record"]) for v in entries.values()}; incoming = set()
    for p, rs in every.items():
        for r in rs:
            if (p, r["id"]) in cand: continue
            for rel, to in r.get("links", []):
                incoming.add(to if ":" in to else f"{p}:{to}")
            for c in r.get("corrects", []): incoming.add(f"{p}:{c}")
    removed = kept = 0; new_manifest = dict(manifest)
    for p in sorted({p for p, _ in cand}):
        by_id = {r["id"]: r for r in every.get(p, [])}
        ids = [rid for pp, rid in cand if pp == p and rid in by_id and by_id[rid].get("kind") in ("fact", "lesson")]
        safe = [rid for rid in ids if f"{p}:{rid}" not in incoming]
        kept += len(ids) - len(safe)
        if safe:
            def change(rs, ids=safe):
                n = len(rs); rs[:] = [r for r in rs if r["id"] not in ids]; return n - len(rs)
            try:
                removed += store.change(p, change)
                for k, v in entries.items():
                    if v.get("project") == p and v.get("record") in safe: new_manifest.pop(k, None)
            except SystemExit as e:
                log(f"  could not remove imported records in {p}: {e}"); kept += len(safe)
    if new_manifest != manifest: write_text(manifest_path, json.dumps(new_manifest, indent=2, ensure_ascii=False) + "\n", backup=False)
    return {"removed": removed, "kept": kept}


def managed_app_dir():
    """The venv install.sh created, marked so we never offer to delete a checkout's .venv."""
    prefix = Path(sys.prefix)
    return prefix if (prefix / ".amoire-install").exists() else None


def remove_app_later(path):
    q = shlex.quote(str(path)); script = f"while kill -0 {os.getpid()} 2>/dev/null; do sleep 0.1; done; rm -rf {q}"
    subprocess.Popen(["/bin/sh", "-c", script], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def uninstall(home, read=None, env=None, log=print, yes=False, purge_memory=False, keep_app=False):
    """Revert setup, then ask about imported memories, the app folder and the memory folder."""
    home = Path(home); read = read or tty_input; state = load_state()
    log("Reverting agent app configuration...")
    changed = revert_mcp(home, env, state, log=log) + revert_main_memory(home, env, state, log=log)
    if not changed: log("  nothing to revert")
    manifest_path = settings.DATA.parent / "imports.json"
    try: imported = {k: v for k, v in load_json(manifest_path).items() if isinstance(v, dict) and v.get("project") and v.get("record")} if manifest_path.exists() else {}
    except ValueError: imported = {}
    if imported:
        if yes or ask_yes(f"Remove {len(imported)} memories imported by setup from amoire? ", True, read):
            s = remove_imported_records(log=log)
            log(f"  removed {s['removed']} imported record(s)" + (f", kept {s['kept']} still linked" if s["kept"] else ""))
    if state_path().exists(): state_path().unlink()
    mem = settings.STORE.parent
    if not settings.CHECKOUT and mem.exists():
        if purge_memory or (not yes and ask_yes(f"Delete your amoire memory folder {mem} and all memories in it? ", False, read)):
            shutil.rmtree(mem); log(f"  deleted {mem}")
    app = managed_app_dir()
    if app and not keep_app:
        if yes or ask_yes(f"Remove the amoire app at {app}? ", True, read):
            remove_app_later(app); log(f"  {app} will be removed after this command exits")
    log("Uninstall complete. Restart any open agent apps so the changes take effect.")


# ---- the wizard ----

def tty_input(prompt):
    if sys.stdin.isatty(): return input(prompt).strip()
    try:
        with open("/dev/tty", "r+") as t:
            t.write(prompt); t.flush()
            line = t.readline()
            if line == "": raise EOFError
            return line.strip()
    except OSError:
        return input(prompt).strip()  # piped answers, or EOFError when stdin was the script pipe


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
        if ask_yes("Add the Memory section to the apps' instructions (backups are made)? ", True, read):
            changed = setup_main_memory(home, targets, env=env, log=log)
            if not changed: log("  already set up")
            if "claude" in targets:
                if ask_yes("Turn Claude Code's own auto memory off while amoire is the main memory? Uninstall turns it back on automatically; if you remove amoire by hand, turn it back on in /memory. ", True, read):
                    set_auto_memory(home, True, log=log)
                else:
                    log("  kept Claude Code's own auto memory on (both memories stay active)")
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
    argv = list(sys.argv[1:] if argv is None else argv); action = "setup"
    if argv and argv[0] in ("setup", "uninstall"): action = argv.pop(0)
    if action == "uninstall":
        p = argparse.ArgumentParser(prog="amoire uninstall", description="Revert everything `amoire setup` changed and optionally remove the app and memory.")
        p.add_argument("--home", help="home folder to clean (default: your home; useful for testing)")
        p.add_argument("--yes", action="store_true", help="use the default answers without asking (keeps the memory folder unless --purge-memory)")
        p.add_argument("--purge-memory", action="store_true", help="also delete the amoire memory folder: all memories are lost")
        p.add_argument("--keep-app", action="store_true", help="do not remove the ~/.amoire-app installation")
        a = p.parse_args(argv); home = Path(a.home).expanduser().resolve() if a.home else Path.home()
        try: uninstall(home, yes=a.yes, purge_memory=a.purge_memory, keep_app=a.keep_app)
        except KeyboardInterrupt:
            print("\nStopped; nothing else was changed."); raise SystemExit(2)
        except EOFError:
            print("\nStopped: no terminal was available to read your answers, so nothing else was changed.")
            print("Run it in an interactive terminal. If you use the curl one-liner, keep stdin on the terminal:")
            print('  sh -c "$(curl -fsSL https://raw.githubusercontent.com/hadongz/amoire/master/install.sh)" sh --uninstall')
            print("Or, if the app is installed: ~/.amoire-app/bin/amoire uninstall")
            raise SystemExit(2)
        return
    p = argparse.ArgumentParser(prog="amoire setup", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--home", help="home folder to configure (default: your home; useful for testing)")
    a = p.parse_args(argv)
    home = Path(a.home).expanduser().resolve() if a.home else Path.home()
    try:
        run(home)
    except KeyboardInterrupt:
        print("\nStopped; nothing else was changed.")
        raise SystemExit(2)
    except EOFError:
        print("\nStopped: no terminal was available to read your answers, so nothing else was changed.")
        print("Run it in an interactive terminal. If you use the curl one-liner, keep stdin on the terminal:")
        print('  sh -c "$(curl -fsSL https://raw.githubusercontent.com/hadongz/amoire/master/install.sh)"')
        print("Or, if the app is installed: ~/.amoire-app/bin/amoire setup")
        raise SystemExit(2)


if __name__ == "__main__":
    main()
