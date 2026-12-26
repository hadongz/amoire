"""What migrate.py and repair.py share: an agent proposes a numbered list, the user chooses from it, and the notes on both are kept beside the memory."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections.abc import Collection
from pathlib import Path
from typing import Any

import settings
import store

PAGE = 24000  # letters per reply. Claude Code cuts a command's output at 30,000 letters, OpenCode at 50,000
MIN_SENTENCE = 3  # guess: words a record needs at least; an agent once sent in "placeholder"
SECRET = re.compile(
    r"""-----BEGIN[ A-Z]*PRIVATE\ KEY-----[\s\S]*?(?:-----END[ A-Z]*-----|$) | \b(?:sk|pk|rk)[-_][\w-]{16,} | \bgh[pousr]_\w{20,} | \bgithub_pat_\w{20,} | \bglpat-[\w-]{16,} | \bxox[abprs]-[\w-]{10,}
    | \bAKIA[0-9A-Z]{16}\b | \bAIza[\w-]{30,} | \beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]+ | (?<=://)[^\s/:@]+:[^\s/@]+(?=@)
    | (?i:\b[\w-]*(?:password|passwd|passphrase|secret|token|api[-_ ]?key)\b["']?\s*(?:=|:|\bis\b)\s*["']?)(?=[^\s"',;]*[\d!@$%^&*+/=])[^\s"',;]{6,}""",
    re.X,
)


# ---- the notes beside the memory ----


def load(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError as error:
        raise ValueError(f"{path} is not valid JSON: {error}") from error


def keep(path: Path, notes: dict[str, Any]) -> None:
    store.write(path, json.dumps(notes, indent=2, ensure_ascii=False) + "\n")
    os.chmod(path, 0o600)


# ---- text ----


def flat(text: object) -> str:
    return " ".join(str(text or "").split())


def safe(text: str) -> str:
    return SECRET.sub("[a secret, left out]", text)


def check_no_secret(proposed: dict[str, Any]) -> None:
    if SECRET.search(json.dumps(proposed, ensure_ascii=False)):
        raise ValueError("this looks like a password or key. Say it without")


def paged(text: str, page: int, again: str) -> str:
    """One page, cut between lines where possible. again: the command that shows it, for the next page."""
    pages = []
    while len(text) > PAGE:
        cut = max(text.rfind("\n", PAGE // 2, PAGE), 0) or PAGE
        pages.append(text[:cut])
        text = text[cut:].lstrip("\n")
    if text:
        pages.append(text)
    if not 1 <= page <= max(len(pages), 1):
        raise ValueError(f"there are {len(pages)} pages")
    if len(pages) < 2:
        return "".join(pages)
    more = f"Next: {again} --page {page + 1}" if page < len(pages) else "That was the last one."
    return f"{pages[page - 1]}\n\nPage {page} of {len(pages)}. {more}"


def program(name: str) -> str:
    """What to type to start migrate or repair."""
    if settings.CHECKOUT:
        return f"python3 {settings.HERE / name}.py"
    return f"{Path(sys.executable).parent / 'amoire'} {name}"


def steps(name: str) -> str:
    """The steps for the agent."""
    text = (settings.HERE / f"skills/{name}.md").read_text(encoding="utf-8")
    return text.strip().replace("{command}", program(name))


# ---- the list ----


def parse(text: str) -> object:
    try:
        return json.loads(text)
    except ValueError as error:
        raise ValueError(f"the list is not valid JSON: {error}") from error


def refuse(bad: list[str]) -> None:
    """Raises with everything that is wrong with a list, so that all of it can be put right in one go."""
    if bad:
        raise ValueError("nothing was kept. Put this right and send the whole list again:\n  " + "\n  ".join(bad))


def ask_user(name: str, project: str) -> str:
    return (
        "\nFor the agent: show the user this whole list, in their language if they prefer, and ask which numbers to save. "
        f'Then: {program(name)} save {project} --only 1,3 --said "their words" (or --only all, --only none)'
    )


def numbers(only: str, said: str, count: int, before: Collection[int]) -> list[int]:
    """What the user chose of a numbered list, without what was saved before."""
    if not flat(said):
        raise ValueError("--said needs what the user answered to the list. If they have not seen it, show it first")
    choice = only.strip().lower()
    if choice == "none":
        return []
    if choice == "all":
        return [n for n in range(1, count + 1) if n not in before]
    words = [word for word in re.split(r"[,\s]+", only) if word]
    if not words or not all(word.isdigit() and 1 <= int(word) <= count for word in words):
        raise ValueError(f"--only takes numbers from 1 to {count}, all or none, not '{only}'")
    chosen = sorted({int(word) for word in words})
    again = [str(n) for n in chosen if n in before]
    if again:
        raise ValueError(f"saved before: {', '.join(again)}")
    return chosen


# ---- the command line both have ----


def arguments(name: str, description: str | None, argv: list[str] | None, opens: bool = False) -> argparse.Namespace:
    """opens: there is something to open by its reference."""
    parser = argparse.ArgumentParser(
        prog=f"amoire {name}", description=description, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="do")
    read = commands.add_parser("read")
    read.add_argument("project")
    read.add_argument("--page", type=int, default=1)
    if opens:
        open_ = commands.add_parser("open")
        open_.add_argument("ref", nargs="+")
        open_.add_argument("--page", type=int, default=1)
    propose = commands.add_parser("propose")
    propose.add_argument("project")
    propose.add_argument("file", nargs="?")
    save = commands.add_parser("save")
    save.add_argument("project")
    save.add_argument("--only", required=True)
    save.add_argument("--said", required=True)
    options = parser.parse_args(argv)
    if getattr(options, "project", None):
        options.project = settings.clean(options.project)
    return options


def given_text(file: str | None) -> str:
    return Path(file).expanduser().read_text(encoding="utf-8") if file else sys.stdin.read()
