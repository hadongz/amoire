"""The `amoire setup` wizard: find the agent apps on this machine, add amoire's MCP server to them,
add the Memory instruction section if asked, optionally turn Claude Code's own auto memory off
(recording its previous value so `amoire uninstall` turns it back on), and say how an agent can bring
earlier sessions and memory files over (migrate.py). `amoire uninstall` reverts every setup change, then
asks before removing migrated records, the app folder and the memory folder.

Every file it edits is backed up beside itself with a `.bak-<time>` suffix first, and running setup
again changes nothing that is already right. Session transcripts are counted, never changed.
"""
import argparse, copy, datetime, hashlib, json, os, re, shlex, shutil, stat, subprocess, sys
from pathlib import Path

import migrate, settings, store

LABELS = {"claude": "Claude Code", "opencode": "OpenCode", "copilot": "GitHub Copilot CLI"}
MEMORY_MARK = "amoire is the only memory"
MEMORY_CHOICE = "- Before a step that is costly to redo, such as building the whole once a part was liked, call `recall` with choosing and instead. Then tell me what is different this time, before you go on.\n"
MEMORY_TEXT = """# Memory
- amoire is the only memory. Call its `recall` before starting a task, and again after a compaction.
""" + MEMORY_CHOICE + """- Save my verdicts, lasting preferences and proven lessons with its `remember`.
- If amoire isn't available, say so at once. Don't save memories anywhere else.
"""
MEMORY_BEFORE = [MEMORY_TEXT.replace(MEMORY_CHOICE, "")]  # what earlier versions wrote, word for word: setup brings it up to date, uninstall still removes it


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
    for old in (o.rstrip("\n") for o in MEMORY_BEFORE):
        if old in text: return write_text(path, text.replace(old, MEMORY_TEXT.rstrip("\n"), 1))
    if has_memory_section(text): return False  # the user's own wording stays
    sep = "\n\n" if text.strip() else ""
    return write_text(path, text.rstrip() + sep + MEMORY_TEXT)


def shares_claude(home, env=None):
    """OpenCode reads its own global AGENTS.md or, only if there is none, Claude Code's CLAUDE.md (seen in 2.6.7). So a file made for it would hide the user's other rules."""
    env = os.environ if env is None else env; off = any(str(env.get(k, "")).strip().lower() in ("1", "true") for k in ("OPENCODE_DISABLE_CLAUDE_CODE", "OPENCODE_DISABLE_CLAUDE_CODE_PROMPT"))
    return not off and (Path(home) / ".claude/CLAUDE.md").exists()


def setup_main_memory(home, targets, env=None, log=print):
    """Turn amoire into the main memory of each target app, with backups. Returns changed paths."""
    home = Path(home); changed = []; state = load_state(); mm = state.setdefault("main_memory", {}); dirty = False

    def add_instructions(key, path):
        nonlocal dirty
        existed = path.exists(); had = existed and has_memory_section(path.read_text(encoding="utf-8"))
        if add_memory_section(path) and had: changed.append(str(path)); log(f"  updated Memory section: {path}")  # not noted in setup.json: the backup made now holds the older section, so uninstall must cut it out instead of restoring that
        elif not had and has_memory_section(path.read_text(encoding="utf-8")):
            changed.append(str(path)); log(f"  added Memory section: {path}")
            mm.setdefault(key, {"path": str(path), "created": not existed, "written_sha": _sha_text(path.read_text(encoding="utf-8")),
                                "backup": _newest_backup(path) if existed else None})
            dirty = True

    if "claude" in targets: add_instructions("claude.instructions", home / ".claude/CLAUDE.md")
    if "opencode" in targets:
        own, theirs = home / ".config/opencode/AGENTS.md", home / ".claude/CLAUDE.md"; share = shares_claude(home, env); e = mm.get("opencode.instructions") or {}
        if share and own.exists() and e.get("created") and _sha_text(own.read_text(encoding="utf-8")) == e.get("written_sha"):  # made by setup up to 0.0.7, and nothing written in it since
            own.unlink(); del mm["opencode.instructions"]; dirty = True; changed.append(str(own)); log(f"  removed: {own}. An earlier setup made it, and it kept OpenCode from reading {theirs}")
        if share and not own.exists(): log(f"  OpenCode has no instructions file of its own, so it reads Claude Code's: {theirs}. The Memory section goes there, for both"); add_instructions("claude.instructions", theirs)
        else: add_instructions("opencode.instructions", own)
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
    block = "(?:" + "|".join(re.escape(t.rstrip("\n")) for t in (MEMORY_TEXT, *MEMORY_BEFORE)) + ")"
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
    """Delete the migrated facts and lessons that nothing else points at. A verdict holds the user's own words and stays. Returns counts."""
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
            if (p, r["id"]) in cand and r.get("kind") in ("fact", "lesson"): continue
            for rel, to in r.get("links", []):
                incoming.add(to if ":" in to else f"{p}:{to}")
            for c in r.get("corrects", []): incoming.add(f"{p}:{c}")
    removed = kept = 0; new_manifest = dict(manifest)
    for p in sorted({p for p, _ in cand}):
        by_id = {r["id"]: r for r in every.get(p, [])}
        ids = [rid for pp, rid in cand if pp == p and rid in by_id]
        safe = [rid for rid in ids if by_id[rid].get("kind") in ("fact", "lesson") and f"{p}:{rid}" not in incoming]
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
    new_manifest = {k: v for k, v in new_manifest.items() if not k.startswith("read:")}  # so that a later migration sees those sessions again
    shutil.rmtree(settings.DATA.parent / "migration", ignore_errors=True)  # our own lists of proposals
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
        if yes or ask_yes(f"Remove {len(imported)} migrated memories from amoire? ", True, read):
            s = remove_imported_records(log=log)
            log(f"  removed {s['removed']} migrated record(s)" + (f", kept {s['kept']}: your own verdicts, or still linked" if s["kept"] else ""))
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


def offer_migration(home, log=print):
    """Which sessions are worth keeping is a judgement, so an agent reads them and the user chooses. Setup only says that they are there. What goes wrong here must not stop a setup that is done."""
    old = settings.HOME; settings.HOME = Path(home)
    try: sources, _ = migrate.gather()
    except Exception as e: log(f"Couldn't look for earlier sessions: {e!r}"); return
    finally: settings.HOME = old
    if not sources: return
    files = sum(s["app"].endswith("memory") for s in sources)
    log(f"Found {len(sources) - files} earlier session(s) and {files} memory file(s) in {len({s['project'] for s in sources})} project(s). Nothing was imported.")
    log("To bring over what they taught, open the agent app that may read them (its model will see their text) and say:")
    log("  " + migrate.sentence())
    log("The agent proposes a list, and you choose what is saved. Claude Code deletes old sessions after a while, so don't wait long.")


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

    offer_migration(home, log)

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
