"""The `amoire` command of the installed package: `amoire server` (MCP), `amoire map`, `amoire hook` (before-turn recall), `amoire setup`, `amoire migrate`, `amoire repair`, and everything else is memory.py's."""

from __future__ import annotations

import os
import runpy
import sys


def main() -> None:
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, here)  # the files import each other by plain name, as in a checkout
    name = {
        "server": "server",
        "map": "app",
        "hook": "hook",
        "setup": "installer",
        "uninstall": "installer",
        "migrate": "migrate",
        "repair": "repair",
    }.get(sys.argv[1] if len(sys.argv) > 1 else "", "memory")
    if name not in ("memory", "installer"):
        del sys.argv[1]
    sys.argv[0] = os.path.join(here, name + ".py")
    runpy.run_path(sys.argv[0], run_name="__main__")
