"""What the dashboard's scan finds: choices that no verdict judged, and records with something wrong. It only reads, but
for link and keep, which the user asks for with a click.
"""

from __future__ import annotations

import datetime
import json
from pathlib import Path
from typing import Any

import choicelog
import records
import repair
import report
import settings
import store
import worth
from records import Record

CLOSED = choicelog.CLOSED
# verdicts offered for a choice, the next in time. Of 22 linked choices the right one was the next 16 times and among
# the next three 21 times (measured), so the user picks
CANDIDATES = 3


def kept_path() -> Path:
    """The findings the user looked at and wants no more: a list, not a memory."""
    return settings.DATA.parent / "scan.json"


def kept() -> set[str]:
    try:
        found = json.loads(kept_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {str(x) for x in found} if isinstance(found, list) else set()


def later(choice: choicelog.Choice, recs: list[Record]) -> list[Record]:
    """The verdicts saved after a choice, the earliest first."""
    asked = datetime.datetime.fromisoformat(str(choice["at"]))
    found = [
        (datetime.datetime.fromisoformat(r["at"]), r)
        for r in records.shown(recs)
        if r.get("type") == "verdict" and r.get("at")
    ]
    return [r for at, r in sorted(found, key=lambda x: x[0]) if at > asked]


def unlinked(every: dict[str, list[Record]]) -> list[dict[str, Any]]:
    """Open choices, newest first, each with the verdicts that may have judged it; there may be none."""
    out = []
    for choice in choicelog.read()[0]:
        if choice["verdict"]:
            continue
        name = choice["project"]
        keys = [f"{name}:{r['id']}" for r in later(choice, every.get(name, []))[:CANDIDATES]]
        out.append(
            {"project": name, "id": choice["id"], "at": choice["at"], "choosing": choice["choosing"], "verdicts": keys}
        )
    return out[::-1]


def faults(every: dict[str, list[Record]]) -> list[dict[str, Any]]:
    """[{id, kind, project, keys, note}], found by what check, sleep, stats and repair find already. keys: the records
    it is about, as the map names them. Those the user keeps as they are stay away; something broken can't be kept.
    """
    out: list[dict[str, Any]] = []
    settled = kept()

    def found(kind: str, name: str, ids: list[str], note: str = "") -> None:
        keys = [f"{name}:{i}" for i in ids]
        finding = " ".join([kind, *keys])  # another record in it, and it is shown again
        if kind == "broken" or finding not in settled:
            out.append({"id": finding, "kind": kind, "project": name, "keys": keys, "note": note})

    for name, raw in every.items():
        recs = records.shown(raw)
        have = {r["id"] for r in recs}
        for wrong in records.problems(raw, name) + store.altered(name, raw) + store.differs(name, raw):
            found("broken", name, [], wrong)
        for r in recs:
            misled = [to for to in records.linked(r, "misled_by") if to in have]
            if misled or r.get("status") == "reverted":
                found("misled", name, [r["id"], *misled])
        for i, verdict in worth.skipped(raw):
            if i in have and verdict["id"] in have:
                found("skipped", name, [i, verdict["id"]])
        for same, a, b in report.look_alikes(recs):
            found("alike", name, [a["id"], b["id"]], f"{same:.0%} of the longer words are shared")
        for i, gaps in repair.todo(name, raw).items():
            if i in have:
                found("empty", name, [i], ", ".join(gaps))
        for r in repair.untaught(recs):
            if (
                worth.ended(r) == "wrong"
            ):  # not every verdict short of approval failed: "great thanks" left open did not
                found("untaught", name, [r["id"]])
    return out


def scan() -> dict[str, Any]:
    every = store.load_all()
    return {"choices": unlinked(every), "faults": faults(every)}


def link(project: str, choice: str, verdict: str) -> None:
    """Notes that a verdict judged a choice, as remember does; verdict CLOSED: that none will. Raises ValueError unless
    the choice is still open and the verdict is there. No record is changed.
    """
    open_one = next(
        (c for c in choicelog.read()[0] if (c["project"], c["id"]) == (project, choice) and not c["verdict"]), None
    )
    if not open_one:
        raise ValueError(f"no open choice {choice} in {project}")
    if verdict != CLOSED and verdict not in [r["id"] for r in later(open_one, store.load(project))]:
        raise ValueError(f"{verdict} is no verdict of {project} saved after that choice")
    session = {"project": project, "client": choicelog.PAGE, "log": choicelog.PAGE}
    choicelog.noted(session, "judged", verdict=verdict, choices=[choice])
    if not any(c["verdict"] == verdict for c in choicelog.read()[0] if (c["project"], c["id"]) == (project, choice)):
        raise ValueError(f"the link could not be written to {settings.choices()}")


def keep(finding: str) -> None:
    """Notes that the user wants this finding left as it is. Raises ValueError unless the scan finds it now."""
    if finding not in [x["id"] for x in faults(store.load_all()) if x["kind"] != "broken"]:
        raise ValueError("the scan finds no such thing to keep")
    kept_path().write_text(json.dumps(sorted(kept() | {finding}), indent=1), encoding="utf-8")
