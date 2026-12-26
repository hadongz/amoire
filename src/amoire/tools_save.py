"""The tools that save something: guess and remember. A refusal is a ValueError whose text tells the agent what to send instead."""

from __future__ import annotations

import copy
import datetime
import os
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import lookup
import records
import report
import settings
import store
import tools
import worth
from records import Record
from reply import OUTSIDE, Session, muted, printed, quoted, show
from settings import SHARED
from tools_read import ID, noted

MARKS = ("helped", "misled", "not_followed", "did_not_fit")  # where a verdict puts the lessons recall showed
OLDER = ("replaces", "corrects", "still_true")  # what a new record does to older ones
REACH = ("general", "when", "only_here")
ONLY_VERDICT = ("score", "felt", *MARKS, "case", "gist", "guess")


def text(args: dict[str, Any], field: str) -> str:
    return str(args.get(field) or "").strip()


def given(args: dict[str, Any], *fields: str) -> bool:
    return any(args.get(field) not in (None, [], "") for field in fields)


def split(area: str | None) -> list[str]:
    return [part.strip() for part in str(area or "all").split(",") if part.strip()]


def saved(name: str, fn: Callable[[list[Record]], Any]) -> Any:
    """store.change for an app: a refusal is an answer, not the end of the server."""
    try:
        return store.change(name, fn)
    except SystemExit as refusal:
        raise ValueError(str(refusal)) from refusal


def check_ids(name: str, ids: list[str]) -> None:
    """Raises unless each id is a record, here or as project:id."""
    every = store.load_all() if ids else {}
    for i in ids:
        project, _, own = i.rpartition(":")
        form = settings.FAR if project else ID
        if not form.fullmatch(i) or not any(r["id"] == own for r in every.get(project or name, [])):
            raise ValueError(f"no record {i}")


# ---- guess ----


def guess(session: Session, args: dict[str, Any]) -> str:
    name = session["project"]
    if not name:
        raise ValueError(OUTSIDE)
    lessons = lesson_checks(session, name, args.get("lessons"))
    if not lessons:
        return "Nothing to save: recall showed no lesson in this session. If you haven't asked it about this job, do that first."
    areas = split(args.get("area"))
    i = saved(name, lambda recs: records.seal(recs, args.get("part"), args.get("of"), areas, lessons))
    out = f"{i} is saved."
    left = "; ".join(f"{lesson['id']}: {lesson['where']}" for lesson in lessons if lesson["now"] == "not applied")
    if left:
        out += f" With the work, tell the user which lessons fit but were not applied, and why: {left}."
    return out + f" When they have judged this part, give remember guess: {i}"


def lesson_checks(session: Session, name: str, lessons: object) -> list[dict[str, str]]:
    """What became of each lesson recall showed, before the user sees the work. Agents repeat a rule and then break
    it (arXiv 2606.13174), so this wants the place that shows it.
    """
    out = []
    for lesson in lessons if isinstance(lessons, list) else []:
        lesson = lesson if isinstance(lesson, dict) else {}
        check = {field: text(lesson, field) for field in ("id", "now", "where", "file", "quote")}
        i = check["id"] = check["id"].removeprefix(f"{name}:")
        if check["now"] not in settings.PROOF or not check["where"]:
            raise ValueError(settings.PROVE.format(f"{i or 'a lesson'} has no now or no where"))
        if check["quote"] and not check["file"]:
            raise ValueError(f"not saved: {i} has a quote but no file to find it in")
        if check["file"]:
            check_quote(Path(session.get("folder") or os.getcwd()), i, check["file"], check["quote"])
        out.append({field: value for field, value in check.items() if value})
    ids = [check["id"] for check in out]
    check_ids(name, ids)
    left = [i for i in session.get("shown", {}) if i not in ids]
    if left:
        raise ValueError(settings.PROVE.format(f"recall showed lessons this leaves out: {', '.join(left)}"))
    return out


def check_quote(folder: Path, i: str, file: str, quote: str) -> None:
    """Raises unless the file is in the work's folder and holds the quote. That is no proof that the lesson was
    followed well, only that the place was not made up.
    """
    base = folder.expanduser().resolve()
    path = (base / Path(file).expanduser()).resolve()
    if base not in path.parents:
        raise ValueError(f"not saved: {i} names {file}, which is outside the work's folder. The file must be in {base}")
    if not path.is_file():
        raise ValueError(f"not saved: {i} names {file}, and there is no such file. Look at the work again")
    if not quote:
        return
    quote = " ".join(quote.split())
    work = " ".join(path.read_text(encoding="utf-8", errors="ignore").split())
    if len(quote) < settings.QUOTE or quote not in work:
        raise ValueError(
            f"not saved: the quote for {i} is not in {file}, or shorter than {settings.QUOTE} letters. "
            "Copy it from the work as it is now"
        )


# ---- remember ----


def remember(session: Session, args: dict[str, Any]) -> str:
    kind = str(args.get("kind"))
    name = SHARED if args.get("shared") is True or kind == "trait" else session["project"]
    here = name == session["project"]
    is_verdict = kind == "verdict"
    check_fields(args, kind)
    asked = is_verdict and here and session.get("choices")
    other_work = text(args, "chose").lower().strip(".") == "none"  # a verdict on something else than the choice
    if asked and not text(args, "chose"):
        raise ValueError(
            "not saved: you asked recall about a choice in this session. Give chose: what you did in the end, instead of what, and why, "
            "so that the next one sees how it ended. If this verdict is about other work: chose: none"
        )
    check_belongs(args, kind)
    seen = list(dict.fromkeys(map(str, args.get("seen") or []))) if kind == "trait" else []
    for i in seen:
        lookup.verdict(i)
    if not name:
        raise ValueError(OUTSIDE + ". Use shared: true if it is about the user in general")

    def ids(field: str) -> list[str]:
        value = args.get(field) or []
        return list(
            dict.fromkeys(str(i).removeprefix(f"{name}:") for i in ([value] if isinstance(value, str) else value))
        )

    links = ids("links")
    marks = {field: ids(field) for field in MARKS}
    older = {field: ids(field) for field in OLDER}
    r = new_record(args, kind, session["client"])
    r |= {"seen": seen, "corrects": older["corrects"]}
    r |= {field: marks[field] for field in ("not_followed", "did_not_fit")}
    if other_work:
        r["chose"] = None
    if kind in ("lesson", "idea") and name != SHARED:
        records.reach(r, name, store.load(name), *(args.get(field) for field in REACH))
    elif given(args, *REACH):
        raise ValueError("general, when and only_here belong to a lesson or idea of a project")
    check_far_links(kind, links)
    if is_verdict:
        check_accounted(session if here else {}, name, marks)
        if here and session.get("titles"):
            r |= {"titles": len(session["titles"]), "opened": len(session.get("opened", ()))}
    if not is_verdict or any(older.values()):
        every = store.load_all()
        quotes = quoted(session, every)
        lookup.settled(name, r, links, every, older, lambda x: show(x, quotes))

    was: list[Record] = []
    taught: list[str] = []
    sealed = args.get("guess") or None

    def save(recs: list[Record]) -> None:
        was.extend(copy.deepcopy(records.live(recs)))
        taught.extend(add(recs, name, r, links, marks, older["replaces"]))
        if sealed:
            records.unseal(recs, sealed, [r["id"]])

    saved(name, save)
    if here:
        close_session(session, r, choice_judged=bool(asked) and not other_work, keep_choices=other_work)
    now = records.live(store.load(name))
    out = saved_line(r, name, older, taught, now)
    if is_verdict:
        out += judged(session, r, sealed, marks, taught, now)
    untaught = worth.untaught(was, now)
    return out + ("\n" + untaught if untaught else "")


def close_session(session: Session, r: Record, choice_judged: bool, keep_choices: bool) -> None:
    """What this session knows changes with a save in its own project."""
    if choice_judged:
        noted(session, "judged", verdict=r["id"])
    if r["type"] == "verdict":  # accounted for: the next verdict starts anew
        for key in ("shown", "titles", "opened", *(() if keep_choices else ("choices",))):
            session.pop(key, None)
    if "sent" in session:
        session["sent"][r["id"]] = r["what"]  # this session knows it already


def judged(
    session: Session, r: Record, sealed: str | None, marks: dict[str, list[str]], taught: list[str], now: list[Record]
) -> str:
    """What a verdict brings up: where the check before showing did not hold, what went wrong, and records it may
    end.
    """
    quotes = quoted(session, store.load_all())
    out = ""
    if sealed:
        opened = next(x for x in now if x["id"] == sealed)
        out += ("\n" + printed(quotes, report.reveal, opened, muted(now, quotes))).rstrip()
    if r["case"] == "wrong":
        out += went_wrong(marks, taught)
    outdated = lookup.ended(r, records.shown(now))
    if outdated:
        lines = [printed(quotes, print, f"{x['id']} {x['tag']}: {x['what']}") for x in outdated]
        out += "\n" + "\n".join([settings.ENDED.format("replaces", "corrects"), *lines])
    return out


def check_fields(args: dict[str, Any], kind: str) -> None:
    """Raises unless what this kind needs is there."""
    if kind not in tools.KINDS:
        raise ValueError("kind must be one of " + ", ".join(tools.KINDS))
    if not text(args, "what"):
        raise ValueError("what is empty")
    if kind != "verdict":
        if given(args, *ONLY_VERDICT):
            raise ValueError(f"score, felt, {', '.join(MARKS)}, case, gist and guess belong to a verdict")
        if given(args, "chose"):
            raise ValueError("chose belongs to a verdict")
        return
    if not text(args, "said"):
        raise ValueError("a verdict needs the user's exact words in said")
    missing = []  # all in one reply, so that one more try is enough
    if args.get("score") is None and args.get("felt") is None and not args.get("felt_why"):
        missing.append(settings.NO_MARK.format("score", "felt", "felt_why"))
    if not text(args, "gist") or not text(args, "part"):
        missing.append(settings.NAMED.format("gist", "part"))
    if missing:
        raise ValueError("not saved: " + ". Also: ".join(missing))


def check_belongs(args: dict[str, Any], kind: str) -> None:
    """Raises when a field is there that belongs to another kind, or a lesson has no check."""
    if kind != "idea" and given(args, "ask"):
        raise ValueError("ask belongs to an idea")
    if given(args, "unused"):
        raise ValueError("not saved: unused is now two: not_followed, for a lesson that fitted, and did_not_fit")
    if kind == "lesson" and "?" not in text(args, "check"):
        raise ValueError(settings.CHECK.format("check"))
    if kind != "lesson" and given(args, "check"):
        raise ValueError("check belongs to a lesson; an idea has ask")


def check_far_links(kind: str, links: list[str]) -> None:
    for i in links:
        if ":" not in i:
            continue
        if kind not in ("fact", "lesson"):
            raise ValueError(
                f"{i} is in another project: only a fact or lesson can rest on it; a verdict names what it followed there in helped or misled"
            )
        lookup.verdict(i)


def check_accounted(session: Session, name: str, marks: dict[str, list[str]]) -> None:
    """Refuses a verdict that leaves out a lesson recall showed. Without this nobody says which lessons work: the
    next agent sees their results, and stats counts them.
    """
    named = [i for ids in marks.values() for i in ids]
    if len(named) != len(set(named)):
        raise ValueError(f"not saved: a lesson stands under more than one of {', '.join(MARKS)}")
    check_ids(name, named)
    left = [i for i in session.get("shown", {}) if i not in named]
    if left:
        raise ValueError(
            f"not saved: recall showed lessons this verdict does not account for: {', '.join(left)}. Send it again with each one under "
            "helped (followed, and the result bears it out), misled (followed, and it made things worse), not_followed (it fitted, but the "
            "work was done without it) or did_not_fit"
        )


def new_record(args: dict[str, Any], kind: str, client: str) -> Record:
    """The record as the app gave it, still without its id and links. Empty fields are left out when it is saved."""
    is_verdict = kind == "verdict"
    what, said = text(args, "what"), text(args, "said")
    unscored = is_verdict and args.get("score") is None
    return {
        "id": None,
        "kind": "event" if is_verdict else kind,
        "type": "verdict" if is_verdict else None,
        "date": datetime.date.today().isoformat(),
        "part": args.get("part"),
        "for": split(args.get("area")),
        "tag": " ".join(str(args.get("title") or what).split()[:8]),
        "what": what,
        "ask": args.get("ask"),
        "check": args.get("check"),
        "gist": args.get("gist"),
        "chose": text(args, "chose") or None,
        "case": args.get("case"),
        "said": said or None,
        "outcome": (args.get("outcome") or "open") if is_verdict else None,
        "score": args.get("score"),
        "felt": args.get("felt") if unscored else None,
        "felt_why": args.get("felt_why") if unscored else None,
        "seen": [],
        "not_followed": [],
        "did_not_fit": [],
        "corrects": [],
        "source": "user" if said else "ours",
        "via": client,
        "links": [],
    }


def add(
    recs: list[Record], name: str, r: Record, links: list[str], marks: dict[str, list[str]], replaces: list[str]
) -> list[str]:
    """Puts r among the records, with its id and links. Returns the ideas and lessons that now also rest on it."""
    is_verdict = r.get("type") == "verdict"
    by = {x["id"]: x for x in recs}
    for i in links:
        if i not in by and ":" not in i:
            raise ValueError(f"no record {i} in {name}")
    for i in (i for ids in marks.values() for i in ids):
        if ":" not in i and i not in by:
            raise ValueError(f"no record {i} in {name}; one from elsewhere is written project:id")
    if is_verdict and not r["case"] and any(by[i]["kind"] == "idea" for i in links):
        raise ValueError("not saved: give case, right or wrong: how did the work do on the idea this is linked to?")
    r["id"] = records.next_id(recs, r["kind"])
    taught = [i for i in links if is_verdict and by[i]["kind"] in ("idea", "lesson")]
    for i in taught:
        by[i].setdefault("links", []).append(["proven_by", r["id"]])
    rests = "proven_by" if r["kind"] in ("lesson", "idea") else "about"
    r["links"] = [
        *([rests, i] for i in links if i not in taught),
        *(["replaces", i] for i in replaces),
        *(["helped_by", i] for i in marks["helped"]),
        *(["misled_by", i] for i in marks["misled"]),
    ]
    recs.append({k: v for k, v in r.items() if v not in (None, [])})
    return taught


# ---- what remember answers ----


def saved_line(r: Record, name: str, older: dict[str, list[str]], taught: list[str], now: list[Record]) -> str:
    out = f"saved {r['id']} in {name}"
    replaced, corrected = older["replaces"], older["corrects"]
    if replaced:
        are = "is" if len(replaced) == 1 else "are"
        out += f"; {', '.join(replaced)} {are} kept but no longer shown: say so to the user in a few words"
    if corrected:
        out += f"; {', '.join(corrected)} now show{'s' if len(corrected) == 1 else ''} this as a correction"
    if taught:
        out += f"; it now also supports {', '.join(taught)}"
    disliked = r.get("type") == "verdict" and r["outcome"] not in ("approved", "liked")
    if disliked and not taught and any(x["kind"] == "idea" for x in now):
        out += ". It is under no general idea yet: feedback shows them"
    return out


def went_wrong(marks: dict[str, list[str]], taught: Iterable[str]) -> str:
    """What a verdict that went wrong says about the lessons it accounts for and rests under."""
    left = ", ".join(i for i in [*marks["not_followed"], *marks["did_not_fit"]] if i in taught)
    helped = ", ".join(i for i in marks["helped"] if i in taught)
    out = ""
    if left:
        out += (
            f"\nShown for this job, not followed, and the work went wrong on exactly that: {left}. In the next version follow it, and "
            "check the whole work for it before you show it"
        )
    if helped:
        out += f"\nNot counted as a help, because this verdict says the work went wrong on it: {helped}"
    return out
