"""How `amoire setup` looks in a terminal: a banner, then one rail with a star at each step.

`Plain` changes nothing and is what a caller gets who passes no screen. `Screen` draws. It only wraps what is
printed and asked; which questions there are stays with the installer.
"""

from __future__ import annotations

import os
import shutil
import sys
import textwrap
from collections.abc import Mapping
from pathlib import Path
from typing import TextIO

from appconfig import Log

STEPS = ("Apps", "Memory", "Recall", "History")
BANNER = r"""
                        _
   __ _ _ __ ___   ___ (_)_ __ ___
  / _` | '_ ` _ \ / _ \| | '__/ _ \
 | (_| | | | | | | (_) | | | |  __/
  \__,_|_| |_| |_|\___/|_|_|  \___|
  memory for your agents
"""
STARS = {"star": "★", "ahead": "☆", "rail": "│", "up": "╱", "down": "╲", "line": "─"}
ASCII = {"star": "*", "ahead": ".", "rail": "|", "up": "/", "down": "\\", "line": "-"}
YELLOW, DIM, RESET = "\033[33m", "\033[2m", "\033[0m"


class Plain:
    def step(self, name: str) -> None:
        pass

    def copy(self, text: str, log: Log) -> None:
        """A line the user copies: it must reach them in one piece."""
        log("  " + text)

    def finish(self, installed: bool) -> None:
        pass


class Screen(Plain):
    def __init__(self, home: Path, stream: TextIO | None = None, env: Mapping[str, str] | None = None) -> None:
        self.home = str(home)
        self.stream = stream or sys.stdout
        env = os.environ if env is None else env
        self.colour = self.stream.isatty() and not env.get("NO_COLOR") and env.get("TERM") != "dumb"
        try:
            "".join(STARS.values()).encode(self.stream.encoding or "ascii")
            self.marks = STARS
        except (UnicodeError, LookupError):
            self.marks = ASCII
        self.width = max(40, min(shutil.get_terminal_size().columns, 88))
        self.begun: set[str] = set()
        self.on_rail = False

    def paint(self, text: str, colour: str) -> str:
        return f"{colour}{text}{RESET}" if self.colour else text

    def write(self, line: str = "") -> None:
        print(line.rstrip(), file=self.stream, flush=True)

    def rail(self) -> str:
        return "  " + self.paint(self.marks["rail"], DIM) + "  "

    def banner(self) -> None:
        self.write(BANNER)
        self.write()

    def wrap(self, text: str, spare: int = 0) -> list[str]:
        text = text.replace(self.home + os.sep, "~" + os.sep)  # shorter lines; a shell reads ~ too
        body = text.lstrip(" ")
        indent = " " * (len(text) - len(body))
        return textwrap.wrap(
            body,
            self.width - 5 - spare,  # the rail, and what is typed after a question
            initial_indent=indent,
            subsequent_indent=indent + "  ",
            break_long_words=False,  # a path stays whole, so that it can be copied
            break_on_hyphens=False,
        ) or [""]

    def log(self, text: str) -> None:
        start = self.rail() if self.on_rail else "  "
        for line in self.wrap(text):
            self.write(start + line)

    def prompt(self, text: str) -> str:
        """The question as it is shown: wrapped along the rail, the cursor after it."""
        return self.rail() + ("\n" + self.rail()).join(self.wrap(text.strip(), spare=4)) + " "

    def step(self, name: str) -> None:
        if self.on_rail:
            self.write(self.rail())
        self.on_rail = True
        self.begun.add(name)
        # one shape, spaced: other star characters are drawn at other sizes, and side by side they touch
        meter = " ".join(self.marks["star" if other in self.begun else "ahead"] for other in STEPS)
        self.write(f"  {self.paint(self.marks['star'], YELLOW)}  {name:<10}{self.paint(meter, YELLOW)}")

    def copy(self, text: str, log: Log) -> None:
        self.write(self.rail() + "  " + text)

    def finish(self, installed: bool) -> None:
        self.write(self.rail())
        self.on_rail = False
        if not installed:
            return
        star, line = self.marks["star"], self.marks["line"] * 3
        for row in (
            f"          {star}",
            f"         {self.marks['up']} {self.marks['down']}",
            f"        {star}   {star}{line}{star}",
        ):
            self.write(self.paint(row, YELLOW))
        self.write()
