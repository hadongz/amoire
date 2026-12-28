"""The `amoire setup` wizard: find the agent apps on this machine, add amoire's MCP server to them,
add the Memory instruction section if asked, optionally turn Claude Code's own auto memory off
(recording its previous value so `amoire uninstall` turns it back on), and say how an agent can bring
earlier sessions and memory files over (migrate.py). `amoire uninstall` reverts every setup change, then
asks before removing migrated records, the app folder and the memory folder.

Every file it edits is backed up beside itself with a `.bak-<time>` suffix first, and running setup
again changes nothing that is already right. Session transcripts are counted, never changed.
"""

from __future__ import annotations

import argparse
import os
import re
import shlex
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import appconfig
import migrate
import settings
import store
from appconfig import LABELS, Env, Json, Log
from records import Record
from screen import Plain, Screen
from sessions import is_note

Read = Callable[[str], str]  # asks the user one thing and returns the answer
MIGRATED = ("fact", "lesson")  # what uninstall may remove of it; a verdict holds the user's own words
INSTALL = 'sh -c "$(curl -fsSL https://raw.githubusercontent.com/hadongz/amoire/master/install.sh)"'


# ---- questions ----


def tty_input(prompt: str) -> str:
    if sys.stdin.isatty():
        return input(prompt).strip()
    try:
        with open("/dev/tty", "r+") as terminal:
            terminal.write(prompt)
            terminal.flush()
            line = terminal.readline()
            if line == "":
                raise EOFError
            return line.strip()
    except OSError:
        return input(prompt).strip()  # piped answers, or EOFError when stdin was the script pipe


def ask_yes(prompt: str, default: bool, read: Read) -> bool:
    suffix = " [Y/n] " if default else " [y/N] "
    while True:
        answer = read(prompt + suffix).strip().lower()
        if not answer:
            return default
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please answer y or n.")


def choose_subset(found: list[str], read: Read, log: Log) -> list[str]:
    for n, app in enumerate(found, 1):
        log(f"  {n}. {LABELS[app]}")
    answer = read("Numbers to configure (comma-separated, empty for none): ").strip()
    picked = {int(word) for word in re.split(r"[,\s]+", answer) if word.isdigit()}
    return [app for n, app in enumerate(found, 1) if n in picked]


# ---- setup ----


def launcher() -> Path | None:
    """The `amoire` command of an installed copy."""
    path = Path(sys.executable).parent / "amoire"
    return path if path.exists() else None


def server_command() -> list[str]:
    """How the apps should start this copy of amoire. AMOIRE_MCP_COMMAND overrides it."""
    override = os.environ.get("AMOIRE_MCP_COMMAND")
    if override:
        return shlex.split(override)
    installed = launcher()
    return [str(installed), "server"] if installed else [sys.executable, str(settings.HERE / "server.py")]


def hook_command() -> list[str]:
    """How the apps should ask this copy of amoire for before-turn recall."""
    installed = launcher()
    return [str(installed), "hook"] if installed else [sys.executable, str(settings.HERE / "hook.py")]


def editable(home: Path, targets: list[str], command: list[str], env: Env | None, log: Log) -> list[str]:
    """The apps whose files can be read. The others are named and left as they are."""
    out = []
    for app in targets:
        why = appconfig.unreadable(home, app, env)
        if why:
            log(f"  left out {LABELS[app]}, nothing of it was changed: {why}")
            log(f"  put the file right and run setup again, or add by hand: {' '.join(command)}")
        else:
            out.append(app)
    return out


def offer_hooks(home: Path, targets: list[str], read: Read, env: Env | None, log: Log) -> None:
    if ask_yes("Add automatic before-turn recall hooks (backups are made)? ", True, read):
        appconfig.install_hooks(home, targets, hook_command(), env=env, log=log)
        if "codex" in targets:
            log(
                "One step is yours: Codex skips a new hook until you trust it. Open codex, type /hooks and trust amoire's."
            )
    else:
        log("  agents will keep calling recall by themselves")


def offer_migration(home: Path, log: Log = print, screen: Plain | None = None) -> None:
    """Which sessions are worth keeping is a judgement, so an agent reads them and the user chooses. Setup only says
    that they are there. What goes wrong here must not stop a setup that is done.
    """
    old = settings.HOME
    settings.HOME = home
    try:
        sources, _ = migrate.gather()
    except Exception as error:
        log(f"Couldn't look for earlier sessions: {error!r}")
        return
    finally:
        settings.HOME = old
    if not sources:
        log("No earlier sessions or memory files found.")
        return
    files = sum(map(is_note, sources))
    projects = len({source["project"] for source in sources})
    log(
        f"Found {len(sources) - files} earlier session(s) and {files} memory file(s) in {projects} project(s). Nothing was imported."
    )
    log(
        "To bring over what they taught, open the agent app that may read them (its model will see their text) and say:"
    )
    (screen or Plain()).copy(migrate.sentence(), log)
    log(
        "The agent proposes a list, and you choose what is saved. Claude Code deletes old sessions after a while, so don't wait long."
    )


def run(
    home: Path,
    read: Read = tty_input,
    env: Env | None = None,
    log: Log = print,
    command: list[str] | None = None,
    screen: Plain | None = None,
) -> None:
    screen = screen or Plain()
    command = command or server_command()
    found = appconfig.detect(home, env=env)
    targets = []
    screen.step("Apps")
    if found:
        names = ", ".join(LABELS[app] for app in found)
        log(f"Found: {names}")
        everywhere = ask_yes(f"Add amoire's MCP server to all of them ({names})? ", True, read)
        targets = found if everywhere else choose_subset(found, read, log)
    else:
        log("No supported agent app found (Claude Code, OpenCode, GitHub Copilot CLI, Codex).")
        log("You can still add amoire by hand: any app that starts a local MCP server can run: " + " ".join(command))
    targets = editable(home, targets, command, env, log)
    if targets:
        log("Installing the MCP server: " + " ".join(command))
        appconfig.install_mcp(home, command, targets, env=env, log=log)
        screen.step("Memory")
        offer_main_memory(home, targets, read, env, log)
        screen.step("Recall")
        offer_hooks(home, targets, read, env, log)
    screen.step("History")
    offer_migration(home, log, screen)
    screen.finish(bool(targets))
    log("Done. Close and reopen your agent apps; open a new session so amoire is loaded.")
    hint = f"{launcher() or 'amoire'} list --all"
    log(f"Backups of edited files sit beside them as *.bak-<time>. Check the memory with: {hint}")


def offer_main_memory(home: Path, targets: list[str], read: Read, env: Env | None, log: Log) -> None:
    if not ask_yes("Add the Memory section to the apps' instructions (backups are made)? ", True, read):
        log("  kept each app's own memory settings")
        return
    if not appconfig.setup_main_memory(home, targets, env=env, log=log):
        log("  already set up")
    if "claude" not in targets:
        return
    if ask_yes(
        "Turn Claude Code's own auto memory off while amoire is the main memory? Uninstall turns it back on automatically; if you remove amoire by hand, turn it back on in /memory. ",
        True,
        read,
    ):
        appconfig.set_auto_memory(home, True, log=log)
    else:
        log("  kept Claude Code's own auto memory on (both memories stay active)")


# ---- uninstall ----


def imported() -> tuple[Json, Json]:
    """(what migrate noted, only its entries about saved records)."""
    try:
        manifest = appconfig.load_json(migrate.manifest_path())
    except ValueError:
        return {}, {}
    return manifest, {
        key: entry
        for key, entry in manifest.items()
        if isinstance(entry, dict) and entry.get("project") and entry.get("record")
    }


def pointed_at(every: dict[str, list[Record]], candidates: set[tuple[str, str]]) -> set[str]:
    """What the records that stay are linked to, as project:id."""
    out = set()
    for project, recs in every.items():
        for r in recs:
            if (project, r["id"]) in candidates and r.get("kind") in MIGRATED:
                continue
            out |= {to if ":" in to else f"{project}:{to}" for _, to in r.get("links", [])}
            out |= {f"{project}:{to}" for to in r.get("corrects", [])}
    return out


def remove_imported_records(log: Log = print) -> dict[str, int]:
    """Delete the migrated facts and lessons that nothing else points at. A verdict holds the user's own words and
    stays. Returns counts.
    """
    manifest, entries = imported()
    if not entries:
        return {"removed": 0, "kept": 0}
    every = store.load_all() if settings.STORE.exists() else {}
    candidates = {(entry["project"], entry["record"]) for entry in entries.values()}
    needed = pointed_at(every, candidates)
    removed = kept = 0
    gone = set()
    for project in sorted({project for project, _ in candidates}):
        there = [r for r in every.get(project, []) if (project, r["id"]) in candidates]
        free = {r["id"] for r in there if r.get("kind") in MIGRATED and f"{project}:{r['id']}" not in needed}
        kept += len(there) - len(free)
        if not free:
            continue

        def remove(recs: list[Record], free: set[str] = free) -> int:
            count = len(recs)
            recs[:] = [r for r in recs if r["id"] not in free]
            return count - len(recs)

        try:
            removed += store.change(project, remove)
            gone |= {(project, i) for i in free}
        except SystemExit as refusal:
            log(f"  could not remove imported records in {project}: {refusal}")
            kept += len(free)
    left = {
        key: entry
        for key, entry in manifest.items()
        if not key.startswith("read:")  # so that a later migration sees those sessions again
        and not (key in entries and (entry["project"], entry["record"]) in gone)
    }
    shutil.rmtree(settings.DATA.parent / "migration", ignore_errors=True)  # our own lists of proposals
    if left != manifest:
        appconfig.write_text(migrate.manifest_path(), appconfig.as_json(left), backup=False)
    return {"removed": removed, "kept": kept}


def managed_app_dir() -> Path | None:
    """The venv install.sh created, marked so we never offer to delete a checkout's .venv."""
    prefix = Path(sys.prefix)
    return prefix if (prefix / ".amoire-install").exists() else None


def remove_app_later(path: Path) -> None:
    script = f"while kill -0 {os.getpid()} 2>/dev/null; do sleep 0.1; done; rm -rf {shlex.quote(str(path))}"
    subprocess.Popen(
        ["/bin/sh", "-c", script], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True
    )


def uninstall(
    home: Path,
    read: Read = tty_input,
    env: Env | None = None,
    log: Log = print,
    yes: bool = False,
    purge_memory: bool = False,
    keep_app: bool = False,
) -> None:
    """Revert setup, then ask about imported memories, the app folder and the memory folder. While a config file
    can't be read, the record of what setup changed stays, and so does what is needed to run this again.
    """
    skipped = [why for app in LABELS if (why := appconfig.unreadable(home, app, env, only_ours=True))]
    state = appconfig.load_state()
    log("Reverting agent app configuration...")
    changed = (
        appconfig.revert_mcp(home, env, state, log=log)
        + appconfig.revert_main_memory(home, env, state, log=log)
        + appconfig.revert_hooks(home, env, state, log=log)
    )
    if not changed:
        log("  nothing to revert")
    _, entries = imported()
    if entries and not yes and ask_yes(f"Remove {len(entries)} migrated memories from amoire? ", False, read):
        counts = remove_imported_records(log=log)
        kept = f", kept {counts['kept']}: your own verdicts, or still linked" if counts["kept"] else ""
        log(f"  removed {counts['removed']} migrated record(s){kept}")
    if skipped:
        log("Not finished. These could not be read, so amoire may still be in them:")
        for why in skipped:
            log(f"  {why}")
        log("Put them right and run uninstall again. The app, the memory and the record of earlier values are kept.")
        return
    appconfig.state_path().unlink(missing_ok=True)
    memory = settings.STORE.parent
    if not settings.CHECKOUT and memory.exists():
        question = f"Delete your amoire memory folder {memory} and all memories in it? "
        if purge_memory or (not yes and ask_yes(question, False, read)):
            shutil.rmtree(memory)
            log(f"  deleted {memory}")
    app = managed_app_dir()
    if app and not keep_app and (yes or ask_yes(f"Remove the amoire app at {app}? ", True, read)):
        remove_app_later(app)
        log(f"  {app} will be removed after this command exits")
    log("Uninstall complete. Restart any open agent apps so the changes take effect.")


# ---- the command ----


def arguments(action: str, argv: list[str]) -> argparse.Namespace:
    if action == "setup":
        parser = argparse.ArgumentParser(
            prog="amoire setup", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
        )
        parser.add_argument("--home", help="home folder to configure (default: your home; useful for testing)")
        return parser.parse_args(argv)
    parser = argparse.ArgumentParser(
        prog="amoire uninstall",
        description="Revert everything `amoire setup` changed and optionally remove the app and memory.",
    )
    parser.add_argument("--home", help="home folder to clean (default: your home; useful for testing: the app is kept)")
    parser.add_argument(
        "--yes",
        action="store_true",
        help="use the default answers without asking (keeps memories, and the memory folder unless --purge-memory)",
    )
    parser.add_argument(
        "--purge-memory", action="store_true", help="also delete the amoire memory folder: all memories are lost"
    )
    parser.add_argument("--keep-app", action="store_true", help="do not remove the ~/.amoire-app installation")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    action = argv.pop(0) if argv and argv[0] in ("setup", "uninstall") else "setup"
    options = arguments(action, argv)
    home = Path(options.home).expanduser().resolve() if options.home else Path.home()
    if options.home:
        settings.redirect_home(home)
    try:
        if action == "setup":
            screen = Screen(home)
            screen.banner()
            run(home, read=lambda prompt: tty_input(screen.prompt(prompt)), log=screen.log, screen=screen)
        else:
            keep_app = options.keep_app or home.resolve() != Path.home().resolve()  # the app belongs to the real home
            uninstall(home, yes=options.yes, purge_memory=options.purge_memory, keep_app=keep_app)
    except KeyboardInterrupt:
        print("\nStopped; nothing else was changed.")
        sys.exit(2)
    except EOFError:
        print("\nStopped: no terminal was available to read your answers, so nothing else was changed.")
        print("Run it in an interactive terminal. If you use the curl one-liner, keep stdin on the terminal:")
        print(f"  {INSTALL}{' sh --uninstall' if action == 'uninstall' else ''}")
        print(f"Or, if the app is installed: ~/.amoire-app/bin/amoire {action}")
        sys.exit(2)
    except (ValueError, OSError) as error:
        print(f"\nStopped: {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()
