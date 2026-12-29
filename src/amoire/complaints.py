"""What the user wants changed, each complaint by itself and in their words. It stays open until the user closes it: an agent
can only claim that it is fixed. Lines are only ever added to the log; what they add up to is read from all of them.
"""

from __future__ import annotations

import datetime
import fcntl
import json
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import choicelog
import records
import settings
from reply import HIDDEN, Quotes, Session, safe

Complaint = dict[str, Any]

ID = re.compile(r"p\d{3,}")
AGAIN = re.compile(r"(p\d{3,})\s*:\s*(\S.*)", re.DOTALL)  # one that came back: its id, then what the user says now
NONE = "none"  # the answer of an agent to the question which complaints a verdict holds
MOST = 10  # shown in one reply; the user agreed to it
MOST_CLOSED = 5  # closed ones shown beside a new comment, so that a return is recognised; a guess

HEAD = (
    "Complaints of the user that are still open: those that came back first, then the newest. Only the user closes one:"
)
BEFORE_SHOWING = (
    "Before you show work: look at each of these in the finished work. If you fixed one, say so with remember (kind claim); "
    "tell the user which ones stay."
)
CLOSED_HEAD = "Closed before. If the user names one of these again, it came back:"
SPLIT = (
    "The user wants changes. Send complaints: each thing they want changed by itself, in their exact words. If one of the open "
    'or closed ones is back, lead it with its id, as "p003: their words now". If they named nothing to change: complaints: none'
)
ASK_USER = (
    "The user approved this while these complaints are open. Ask them once, in one line, whether to close those that belong to "
    "this work. When they have answered, use remember (kind close) with their words. Don't decide it yourself:"
)


# ---- the log ----


def path() -> Path:
    return settings.DATA.parent / "complaints.jsonl"


def lines(text: str) -> list[dict[str, Any]]:
    out = []
    for line in text.split("\n"):
        try:
            entry = json.loads(line)
            if isinstance(entry, dict) and {"project", "what", "id"} <= entry.keys():
                out.append(entry)
        except ValueError:
            continue  # a line cut off by a kill
    return out


def back_up(text: bytes) -> None:
    """The log as it was before the first change of the day."""
    today = settings.BACKUP / "complaints" / f"{datetime.date.today()}.jsonl"
    if not text or today.exists():
        return
    today.parent.mkdir(parents=True, exist_ok=True)
    unfinished = today.with_suffix(".tmp")
    unfinished.write_bytes(text)
    unfinished.replace(today)
    for old in sorted(today.parent.glob("*.jsonl"))[: -choicelog.COPIES]:
        old.unlink()


def write(session: Session, make: Callable[[dict[str, Complaint]], list[dict[str, Any]]]) -> list[str]:
    """Adds the lines that make gives for the complaints of this project as they are now. Returns their ids. Nobody else
    writes in between, so that two sessions don't use the same id.
    """
    path().parent.mkdir(parents=True, exist_ok=True)
    with open(path(), "ab+") as log:
        fcntl.flock(log, fcntl.LOCK_EX)
        log.seek(0)
        before = log.read()
        back_up(before)
        new = make(gathered(lines(before.decode("utf-8", "replace")), session["project"]))
        now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        same = {"at": now, "project": session["project"], "client": session["client"]}
        text = "".join(json.dumps({**same, **entry}, ensure_ascii=False) + "\n" for entry in new)
        start = "" if not before or before.endswith(b"\n") else "\n"  # the last line was cut off by a kill
        log.write((start + text).encode("utf-8", "replace"))
        log.flush()
        os.fsync(log.fileno())
    return [entry["id"] for entry in new]


def gathered(entries: list[dict[str, Any]], project: str | None) -> dict[str, Complaint]:
    """{id: the complaint as it stands}, in the order they came."""
    out: dict[str, Complaint] = {}
    for entry in entries:
        if entry["project"] != project:
            continue
        i, what = entry["id"], entry["what"]
        if what == "opened":
            out[i] = {"id": i, "said": [], "back": 0, "claim": None, "closed": None, "claims": []}
        if i not in out:
            continue
        one = out[i]
        one["at"] = entry.get("at")
        if what in ("opened", "again"):
            one["said"].append({field: entry.get(field) for field in ("words", "part", "verdict", "at")})
            one["back"] += what == "again"
            one["claim"] = one["closed"] = None
        elif what == "claimed":
            one["claim"] = {field: entry.get(field) for field in ("changed", "measured", "left", "at")}
            one["claims"].append(one["claim"])  # those that did not hold stay too
        elif what == "closed":
            one["closed"] = {field: entry.get(field) for field in ("words", "at", "client")}
        elif what == "reopened":
            one["closed"] = None
    return out


def written() -> list[dict[str, Any]]:
    try:
        return lines(path().read_text(encoding="utf-8", errors="replace"))
    except FileNotFoundError:
        return []


def read(project: str | None) -> dict[str, Complaint]:
    return gathered(written(), project)


def of_all() -> list[Complaint]:
    """Those of every project for the page, the newest first."""
    entries = written()
    projects = dict.fromkeys(entry["project"] for entry in entries)
    found = [{**c, "project": project} for project in projects for c in gathered(entries, project).values()]
    return sorted(found, key=lambda c: (c["at"] or "", c["id"]), reverse=True)


def settle(project: str, i: str, is_closed: bool) -> None:
    """The user's click on the page: a complaint is closed, or open again. Raises ValueError if there is no such one."""
    if i not in read(project):
        raise ValueError(f"no complaint {i} in {project}")
    by_page = {"project": project, "client": choicelog.PAGE}
    write(by_page, lambda now: [{"what": "closed" if is_closed else "reopened", "id": i}])


def still_open(every: dict[str, Complaint]) -> list[Complaint]:
    """Those that came back most often first, then the newest: eleven new ones at once would push a returning fault out of a
    list of ten.
    """
    return sorted(
        (c for c in every.values() if not c["closed"]), key=lambda c: (c["back"], c["at"] or "", c["id"]), reverse=True
    )


# ---- saving ----


def spoken(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def is_said(words: str, said: str) -> bool:
    """Whether these words stand in the message of the user, one after the other. Case and marks don't count."""
    part, whole = spoken(words), spoken(said)
    return bool(part) and any(whole[n : n + len(part)] == part for n in range(len(whole) - len(part) + 1))


def as_list(value: object) -> list[str]:
    found = value if isinstance(value, list) else [value]
    return [text for x in found if (text := str(x or "").strip())]


def named(project: str | None, ids: list[str]) -> dict[str, Complaint]:
    """Raises unless there are ids and each is a complaint here."""
    every = read(project)
    unknown = [i for i in ids if i not in every]
    if not ids or unknown:
        raise ValueError(
            f"not saved: complaints needs the ids of complaints here, such as p003. Unknown: {unknown or 'none given'}"
        )
    return every


def split(project: str | None, value: object, said: str) -> list[tuple[str, str]]:
    """[(id of one that came back or nothing, the words)] of what an agent sent with a verdict. Raises if it is not what
    the user said, or if an id is unknown.
    """
    sent = as_list(value)
    if [text.lower() for text in sent] == [NONE]:
        return []
    out = []
    for text in sent:
        again = AGAIN.fullmatch(text)
        i, words = (again[1], again[2]) if again else ("", text)
        if ID.fullmatch(text):
            raise ValueError(f'not saved: {text} needs the words of the user after it, as "{text}: their words now"')
        if not is_said(words, said):
            raise ValueError(
                f'not saved: "{words}" does not stand in said. Give each complaint in the exact words of the user'
            )
        out.append((i, words))
    if ids := [i for i, _ in out if i]:
        named(project, ids)
    return out


def noted(session: Session, found: list[tuple[str, str]], part: str, verdict: str) -> str:
    """Writes the complaints of a verdict, and says how they are kept."""

    def make(every: dict[str, Complaint]) -> list[dict[str, Any]]:
        last = max((int(i[1:]) for i in every), default=0)
        out = []
        for i, words in found:
            last += not i
            entry = {"what": "again" if i else "opened", "id": i or f"p{last:03d}"}
            out.append({**entry, "words": records.safe(words), "part": part, "verdict": verdict})
        return out

    try:
        ids = write(session, make)
    except OSError as error:
        return f"\nNOT KEPT: the {len(found)} complaints of this verdict, {path()} could not be written: {error}. Tell the user"
    every = read(session["project"])
    back = [f"{i} came back, {every[i]['back'] + 1} times said now" for i, _ in found if i]
    out = f"\nopen complaints from this: {', '.join(ids)}. They stay open until the user closes them"
    return out + (f". {'; '.join(back)}: the last fix did not hold, so look for the cause first" if back else "")


def claim(session: Session, args: dict[str, Any]) -> str:
    """An agent says that it fixed something. That closes nothing."""
    ids = as_list(args.get("complaints"))
    every = named(session["project"], ids)
    told = {"changed": args.get("what"), "measured": args.get("measured"), "left": args.get("left")}
    told = {field: str(value or "").strip() for field, value in told.items()}
    if missing := [{"changed": "what"}.get(field, field) for field, value in told.items() if not value]:
        raise ValueError(
            f"not saved: a claim needs {', '.join(missing)}. what: the cause and what you changed; measured: what you looked at or "
            'measured in the finished work, and what came out, or "nothing"; left: where the same can still happen, or what you did '
            'not understand, or "nothing"'
        )
    if closed := [i for i in ids if every[i]["closed"]]:
        raise ValueError(f"not saved: the user closed {', '.join(closed)} already")
    records.check_no_secret(told)
    write(session, lambda now: [{"what": "claimed", "id": i, **told} for i in ids])
    left = [c["id"] for c in still_open(read(session["project"])) if not c["claim"]]
    others = f" Open without a claim: {', '.join(left)}." if left else ""
    return f"noted: {', '.join(ids)} claimed fixed. Still open: the user decides, so show them the place.{others}"


def close(session: Session, args: dict[str, Any]) -> str:
    """The user says that something is settled. Their words are kept, for only the agent heard them."""
    ids, said = as_list(args.get("complaints")), str(args.get("said") or "").strip()
    named(session["project"], ids)
    if not said:
        raise ValueError("not saved: only the user closes a complaint. Give said: the words with which they did")
    records.check_no_secret({"said": said})
    write(session, lambda now: [{"what": "closed", "id": i, "words": said} for i in ids])
    return f"closed {', '.join(ids)}, with the user's words"


# ---- showing ----


def line(c: Complaint, quotes: Quotes) -> str:
    last = c["said"][-1]
    words = " ".join(str(last["words"]).split()) if quotes is None else HIDDEN
    out = f"{c['id']} {str(last['at'])[:10]} {last['part']} ({last['verdict']}): {words}"
    if c["back"]:
        out += f" [came back: said {c['back'] + 1} times, first in {c['said'][0]['part']}]"
    if c["claim"]:
        out += f" [claimed fixed, not confirmed. Changed: {flat(c['claim']['changed'], quotes)} Measured: {flat(c['claim']['measured'], quotes)}]"
    return out


def flat(text: object, quotes: Quotes) -> str:
    return safe(" ".join(str(text).split()), quotes)


def listed(project: str | None, quotes: Quotes, most: int | None = MOST) -> list[str]:
    """The open ones, or nothing."""
    left = still_open(read(project))
    shown = left[:most]
    more = [f"and {len(left) - len(shown)} more: recall with full: true lists all"] if len(left) > len(shown) else []
    return [line(c, quotes) for c in shown] + more


def before_work(project: str | None, quotes: Quotes, most: int | None = MOST) -> list[str]:
    """What recall adds; nothing where nothing is open."""
    found = listed(project, quotes, most)
    return ["\n" + "\n".join([HEAD, *found, BEFORE_SHOWING])] if found else []


def beside_comment(project: str | None, quotes: Quotes) -> list[str]:
    """What an agent needs to see whether a new comment is an old one: open and lately closed complaints."""
    found = listed(project, quotes)
    closed = sorted((c for c in read(project).values() if c["closed"]), key=lambda c: c["at"] or "", reverse=True)
    out = ["\n" + "\n".join([HEAD, *found])] if found else []
    if closed:
        out.append("\n" + "\n".join([CLOSED_HEAD, *(line(c, quotes) for c in closed[:MOST_CLOSED])]))
    return out
