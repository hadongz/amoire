"""The tool that saves something: remember. A refusal is a ValueError whose text tells the agent what to send instead."""

from __future__ import annotations

import copy
import datetime
import re
import contextlib
from collections.abc import Callable, Iterable, Iterator
from typing import Any

import choicelog
import complaints
import lookup
import records
import settings
import store
import tools
import worth
from records import Record
from reply import OUTSIDE, Session, printed, quoted, show, with_title
from settings import SHARED
from tools_read import ID

OLDER = ("replaces", "corrects", "still_true")  # what a new record does to older ones
REACH = ("general", "when", "only_here")
ONLY_VERDICT = ("score", "felt", "case", "gist", "why", "choice_was")


# a number the user may have written out, for a score to be found in their words
WRITTEN = "zero one two three four five six seven eight nine ten".split()
SAME_WORDS = 5  # a guess: fewer words, such as "good, go on", can be said again of the next round


def text(args: dict[str, Any], field: str) -> str:
    return str(args.get(field) or "").strip()


def given(args: dict[str, Any], *fields: str) -> bool:
    return any(args.get(field) not in (None, [], "") for field in fields)


def split(area: str | None) -> list[str]:
    return [part.strip() for part in str(area or "all").split(",") if part.strip()]


def saved(name: str, fn: Callable[[list[Record]], Any]) -> list[str]:
    """store.change for an app: a refusal is an answer, not the end of the server. Returns what the user has to know
    although it was saved.
    """
    warnings: list[str] = []
    try:
        store.change(name, fn, warn=warnings.append)
    except SystemExit as refusal:
        raise ValueError(str(refusal)) from refusal
    return warnings


def check_ids(name: str, ids: list[str]) -> None:
    """Raises unless each id is a record, here or as project:id."""
    every = store.load_all() if ids else {}
    for i in ids:
        project, _, own = i.rpartition(":")
        form = settings.FAR if project else ID
        if not form.fullmatch(i) or not any(r["id"] == own for r in every.get(project or name, [])):
            raise ValueError(f"no record {i}")


# ---- remember ----


def remember(session: Session, args: dict[str, Any]) -> str:
    """Saves the record, or keeps it as a draft while a question about older records is open."""
    if args.get("kind") in tools.STEPS:
        if not session["project"]:
            raise ValueError(OUTSIDE)
        if args["kind"] == "close":
            return complaints.close(session, args)
        return complaints.claim(session, args, quoted(session, store.load_all()))
    drafts = session.setdefault("drafts", {})
    i = text(args, "draft")
    if i:
        args = completed(drafts, i, args)
    try:
        out = save_record(session, args)
    except lookup.Unsettled as question:
        if not i:
            session["kept"] = session.get("kept", 0) + 1
            i = f"d{session['kept']}"
        drafts[i] = args
        return settings.KEPT.format(i) + str(question).removeprefix("not saved: ")
    for old in [old for old, draft in drafts.items() if old == i or is_same(draft, args)]:
        del drafts[old]
    return out


def completed(drafts: dict[str, dict[str, Any]], i: str, args: dict[str, Any]) -> dict[str, Any]:
    """The draft with the answer in it. A field sent again takes the place of the one kept, and an older record or a
    lesson goes where the last answer puts it.
    """
    if i not in drafts:
        raise ValueError(f"not saved: no draft {i} in this session. Send the whole record, without draft")
    sent = {
        field: value for field, value in args.items() if field not in ("draft", "kind") and value not in (None, [], "")
    }
    draft, moved = dict(drafts[i]), {}
    if "felt" in sent and "score" not in sent:
        draft.pop("score", None)  # the answer to a score the user never gave
    for fields in (OLDER, settings.MARKS):
        named = {x for field in fields for x in id_list(sent, field)}
        moved |= {
            field: [x for x in id_list(draft, field) if x not in named] + id_list(sent, field) for field in fields
        }
    return {**draft, **sent, **moved}


def id_list(args: dict[str, Any], field: str) -> list[str]:
    value = args.get(field) or []
    return [value] if isinstance(value, str) else list(value)


def is_same(draft: dict[str, Any], args: dict[str, Any]) -> bool:
    """Whether an agent sent a draft again whole, instead of answering about it."""
    return draft.get("kind") == args.get("kind") and any(
        text(draft, field) and text(draft, field) == text(args, field) for field in ("title", "what")
    )


def unsaved(session: Session, before: set[str]) -> str:
    """A line about the drafts an agent went past, once for each: a record it believes saved would be lost. before:
    the drafts there were before this call.
    """
    told = session.setdefault("told", set())
    left = [(i, draft) for i, draft in session.get("drafts", {}).items() if i in before and i not in told]
    told.update(i for i, _ in left)
    return "".join(
        "\n\n" + settings.UNSAVED.format(i, " ".join(str(draft.get("title") or draft.get("what")).split()[:8]))
        for i, draft in left
    )


def save_record(session: Session, args: dict[str, Any]) -> str:
    kind = str(args.get("kind"))
    name = SHARED if args.get("shared") is True or kind == "trait" else session["project"]
    here = name == session["project"]
    is_verdict = kind == "verdict"
    check_fields(args, kind)
    asked = is_verdict and here and session.get("choices") and not only_choice(args)
    # a verdict on something else than the choice; agents add why: "none, this only checked the notes"
    other_work = bool(re.match(r"none\s*($|[^\w\s])", text(args, "chose"), re.IGNORECASE))
    if asked and not text(args, "chose"):
        raise ValueError(
            "not saved: you asked recall about a choice in this session. Give chose: planned, instead or mix, a colon, then what you did in the end, instead of what, and why, "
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
    marks = {field: ids(field) for field in settings.MARKS}
    older = {field: ids(field) for field in OLDER}
    r = new_record(args, kind, session["client"])
    r |= {"seen": seen, "corrects": older["corrects"]}
    if is_verdict:
        r |= {field: marks[field] for field in ("not_followed", "did_not_fit", "cant_tell")}
    else:
        r["remarks"] = corrected_marks(name, marks, older["corrects"])
    if other_work:
        r["chose"] = None
    if kind in ("lesson", "idea") and name != SHARED:
        records.reach(r, name, store.load(name), *(args.get(field) for field in REACH))
    elif given(args, *REACH):
        raise ValueError("general, when and only_here belong to a lesson or idea of a project")
    check_far_links(kind, links)
    if is_verdict:
        check_accounted(session if here else {}, name, marks, text(args, "why"))
        if here and session.get("titles"):
            r |= {"titles": len(session["titles"]), "opened": len(session.get("opened", ()))}
    found = complaints.split(name, args.get("complaints"), r["said"]) if is_verdict and here else []
    took, r["chose"] = led(r["chose"], choicelog.TOOK)
    judged_as, why = rating(args)
    alone = is_verdict and here and only_choice(args)
    asking = open_points(session, name, args, r, marks["helped"], older["still_true"])
    chosen: list[str] = []
    with asked_too(asking):
        chosen = judged_choices(session, args, ids("choice"), r) if is_verdict and here and not alone else []
        if chosen and not took:
            raise lookup.Unsettled(settings.WHICH_WAY.format(", ".join(chosen)))
    rated = ids("choice") if alone else chosen
    if judged_as and not asking:
        check_rated(session, args, rated)
    if not is_verdict or any(older.values()):
        every = store.load_all()
        quotes = quoted(session, every)
        with asked_too(asking):
            lookup.settled(name, r, links, every, older, lambda x: show(x, quotes))
    if asking:
        raise lookup.Unsettled("\n".join(asking))

    was: list[Record] = []
    taught: list[str] = []

    def save(recs: list[Record]) -> None:
        was.extend(copy.deepcopy(records.live(recs)))
        taught.extend(add(recs, name, r, links, marks, older["replaces"]))

    warnings = saved(name, save)
    if is_verdict:
        warnings += came_back(session, name, r["id"])
    unlogged: list[str] = []
    if here:
        close_session(session, r, chosen, took)
        if judged_as:
            choicelog.noted(session, "rated", choices=rated, was=judged_as, why=why, by=r["id"])
        unlogged = not_logged(name, r["id"], chosen, rated, judged_as)
    now = records.live(store.load(name))
    out = saved_line(session, r, name, older, taught, was, now)
    if is_verdict:
        out += judged(session, r, marks, taught, now)
        out += about_choice(chosen, rated, "" if unlogged else judged_as)
        if found:
            out += complaints.noted(session, found, r["part"], r["id"], quoted(session, store.load_all()))
        elif here and r["outcome"] in ("approved", "liked") and not alone:
            out += ask_to_close(session)
    elif here and kind == "fact" and r["said"]:
        out += own_open(session)
    if r["short"]:
        out += f"\nEvery session will read the short version, so show it to the user: {r['short']}"
    untaught = worth.untaught(was, now)
    return "\n".join([out, *warnings, *unlogged, *([untaught] if untaught else [])])


@contextlib.contextmanager
def asked_too(asking: list[str]) -> Iterator[None]:
    """Adds an open question to the others, so that they come in one reply and not one after another."""
    try:
        yield
    except lookup.Unsettled as question:
        asking.append(str(question).removeprefix("not saved: "))


def open_points(
    session: Session, name: str, args: dict[str, Any], r: Record, helped: list[str], still_true: list[str]
) -> list[str]:
    """What has to be asked about a record by itself. The marks are the agent's own report: credit needs something the user said."""
    out = []
    title = text(args, "title").split()
    if len(title) > settings.TITLE:
        out.append(settings.LONG_TITLE.format(len(title), " ".join(title)))
    elif not title and len(r["what"].split()) > settings.TITLE:
        out.append(settings.NO_TITLE)
    if r["type"] != "verdict":
        return out
    if is_number(r["score"]) and not says_number(r["said"], r["score"]):
        out.append(settings.NOT_IN_SAID.format(r["score"]))
    value = worth.mark(r)
    if not r["why"] and is_number(value):
        contradicts = r["outcome"] == "rejected" and value >= 7 or r["outcome"] in ("approved", "liked") and value <= 5
        if contradicts:
            out.append(settings.CONTRADICTS.format(r["outcome"], value))
        elif helped and worth.ended(r) == "wrong":
            out.append(settings.HELPED_BAD.format(", ".join(helped)))
    if r["outcome"] in ("rejected", "edited") and not given(args, "complaints") and name == session["project"]:
        near = complaints.beside_comment(name, quoted(session, store.load_all()))
        out.append("\n".join([complaints.SPLIT, *(text.strip() for text in near)]))
    elif r["outcome"] in ("rejected", "edited") and name == session["project"]:
        question = complaints.unconfirmed(session, args.get("complaints"), quoted(session, store.load_all()))
        if question:
            out.append(question)
    recs = store.load(name)
    known = list(dict.fromkeys(x["part"] for x in recs[::-1] if x.get("part") and x.get("type") == "verdict"))
    if (
        known
        and worth.work(r) not in {worth.work({"part": part, "id": ""}) for part in known}
        and "parts" not in session
    ):
        session["parts"] = True  # 27 names for the rounds of one piece of work hid its verdicts from each other
        out.append(settings.NEW_PART.format(r["part"], "; ".join(known[: settings.MAX_PARTS])))
    twin = next((x["id"] for x in recs[::-1] if is_twin(x, r) and x["id"] not in still_true), None)
    if twin:
        out.append(settings.SENT_TWICE.format(twin))
    return out


def ask_to_close(session: Session) -> str:
    """Work was approved with complaints open: the user decides about them. Once a session."""
    left = complaints.listed(session["project"], quoted(session, store.load_all()), None)
    if not left or "asked_to_close" in session:
        return ""
    session["asked_to_close"] = True
    return "\n" + "\n".join([complaints.ASK_USER, *left])


def is_number(value: object) -> bool:
    return type(value) in (int, float)


def says_number(said: str, score: float) -> bool:
    """Whether the user's words hold this number, as 7, 7.0, 7,5 or seven."""
    numbers = [float(found.replace(",", ".")) for found in re.findall(r"\d+(?:[.,]\d+)?", said)]
    written = [WRITTEN.index(word) for word in re.findall(r"[a-z]+", said.lower()) if word in WRITTEN]
    return score in numbers + written


def is_twin(old: Record, r: Record) -> bool:
    """Whether an older verdict holds the same message on the same work: an app that heard nothing sends it again."""
    if old.get("type") != "verdict" or old.get("retired") or old.get("part") != r["part"]:
        return False
    same = str(old.get("said")).split() == r["said"].split()
    return same and (old["what"] == r["what"] or len(r["said"].split()) >= SAME_WORDS)


def corrected_marks(name: str, marks: dict[str, list[str]], corrects: list[str]) -> list[list[str]]:
    """The remarks of a fact that corrects what a verdict said became of a lesson; none without marks."""
    if not any(marks.values()):
        return []
    verdict = next((r for r in store.load(name) if corrects == [r["id"]] and r.get("type") == "verdict"), None)
    if not verdict:
        raise ValueError(
            f"not saved: {', '.join(settings.MARKS)} belong to a verdict, or to a fact that corrects one: give that verdict alone under corrects"
        )
    named = [i for ids in marks.values() for i in ids]
    if len(named) != len(set(named)):
        raise ValueError(f"not saved: a lesson stands under more than one of {', '.join(settings.MARKS)}")
    check_ids(name, named)
    return [[verdict["id"], i, field] for field, ids in marks.items() for i in ids]


def led(value: str | None, words: Iterable[str]) -> tuple[str, str | None]:
    """("bad", "no test first") of "bad: no test first". The first is empty if none of the words leads."""
    found = re.match(rf"({'|'.join(words)})\s*:\s*(\S.*)", value or "", re.IGNORECASE | re.DOTALL)
    return (found[1].lower(), found[2]) if found else ("", value)


def rating(args: dict[str, Any]) -> tuple[str, str | None]:
    """(good or bad, what exactly), if the user judged a choice itself. The mark of the work says nothing about it."""
    was, why = led(text(args, "choice_was"), choicelog.WAS)
    if why and not was:
        raise ValueError(
            'not saved: choice_was is "good: " or "bad: ", then what exactly the user called good or bad about the choice, and what '
            "not. If they judged only the work, leave it out"
        )
    return was, why


def only_choice(args: dict[str, Any]) -> bool:
    """Whether the user spoke of a choice and not of the work: then this is no verdict on the work that came of it."""
    return given(args, "choice_was") and not given(args, "score", "felt")


def check_rated(session: Session, args: dict[str, Any], rated: list[str]) -> None:
    """Raises unless the user's judgement is about one choice there is."""
    if len(rated) != 1:
        raise ValueError(
            "not saved: choice_was is about one choice: give its id under choice. For a second one, send another record"
        )
    check_known(session, rated)
    if only_choice(args) and args.get("outcome") not in (None, "open"):
        raise ValueError(
            "not saved: outcome is about the work, and there is no mark for it. If the user judged only the choice, leave outcome out; "
            "if the work too, give score or felt"
        )


def check_known(session: Session, named: list[str]) -> None:
    known = [choice["id"] for choice in choicelog.read()[0] if choice["project"] == session["project"]]
    unknown = [i for i in named if i not in known]
    if unknown:
        raise ValueError(f"not saved: no choice {', '.join(unknown)} in this project")


def not_logged(name: str, i: str, chosen: list[str], rated: list[str], was: str) -> list[str]:
    """What a verdict says of a choice but the log doesn't hold: the log may be full or locked, and the reply must not
    say that it was kept.
    """
    lost = [] if choicelog.holds(name, chosen, verdict=i) else [f"that {i} judged the work of {', '.join(chosen)}"]
    if was and not choicelog.holds(name, rated, was=was, by=i):
        lost.append(f"that the user called {rated[0]} {was}")
    if not lost:
        return []
    return [f"NOT KEPT: {' and '.join(lost)}, for {settings.choices()} could not be written. Tell the user"]


def came_back(session: Session, name: str, i: str) -> list[str]:
    """The lessons whose fault this verdict shows again: the memory had answered each time with the same reminder."""
    out = []
    recs = store.load(name)
    for lesson, verdicts in worth.returns(recs).items():
        if i in verdicts:
            times = len(verdicts)
            nth = f"{times}{'th' if times % 100 in (11, 12, 13) else {1: 'st', 2: 'nd', 3: 'rd'}.get(times % 10, 'th')}"
            named = with_title(next(r for r in recs if r["id"] == lesson), quoted(session, store.load_all()))
            out.append(settings.CAME_BACK.format(named, nth, ", ".join(verdicts)))
    return out


def about_choice(chosen: list[str], rated: list[str], was: str) -> str:
    """What was kept of the choice itself, so that a judgement the agent left out is noticed now."""
    if was:
        return f"\n{rated[0]}: the user called it a {was} choice"
    if chosen:
        return (
            f"\n{', '.join(chosen)}: the choice itself is not judged, the mark is for the work. If the user called it good or bad, now or "
            "later, save that with choice and choice_was"
        )
    return ""


def judged_choices(session: Session, args: dict[str, Any], named: list[str], r: Record) -> list[str]:
    """The ids of the choices whose work this verdict judges. Only the agent can tell: a verdict saved right after the next choice was
    asked about went to both, and one saved after a restart to none.
    """
    if named == ["none"]:
        return []
    if not r["chose"]:
        if named:
            raise ValueError("not saved: choice needs chose: what was done in the end, instead of what, and why")
        if not text(args, "chose"):  # "chose: none" has answered already
            ask_elsewhere(session)
        return []
    check_known(session, named)
    own = session.get("choices") or []
    if named or len(own) == 1:
        return named or [i for i in own if i]
    left = choicelog.still_open(session["project"])
    if not left:
        return []
    quotes = quoted(session, store.load_all())
    raise lookup.Unsettled("\n".join([settings.WHICH, *(choicelog.line(x, quotes) for x in left)]))


def ask_elsewhere(session: Session) -> None:
    """Asks about a choice that another session left open: the one who asked is often gone when the verdict comes. Once
    for each choice and session.
    """
    asked = session.setdefault("asked_elsewhere", set())
    mine = session.get("choices") or []
    left = [
        choice
        for choice in choicelog.still_open(session["project"])
        if choice["id"] not in asked and choice["id"] not in mine
    ]
    if not left:
        return
    asked.update(choice["id"] for choice in left)
    quotes = quoted(session, store.load_all())
    lines = [choicelog.line(choice, quotes) for choice in left]
    raise lookup.Unsettled("\n".join([settings.WHICH_ELSEWHERE, *lines]))


def own_open(session: Session) -> str:
    """The choices this session asked about that are still open: a fact can hold the user's judgement of one, and only a
    verdict reaches it. It comes after the save, so an agent that sends feedback and remember in one go reads it too.
    """
    mine = session.get("choices") or []
    left = [choice for choice in choicelog.still_open(session["project"]) if choice["id"] in mine]
    if not left:
        return ""
    quotes = quoted(session, store.load_all())
    return "\n" + settings.STILL_OPEN.format("\n".join(choicelog.line(choice, quotes) for choice in left))


def close_session(session: Session, r: Record, chosen: list[str], took: str) -> None:
    """What this session knows changes with a save in its own project."""
    if chosen:
        choicelog.noted(session, "judged", verdict=r["id"], choices=chosen, took=took)
    if r["chose"]:
        session["choices"] = [i for i in session.get("choices") or [] if i and i not in chosen]
    if r["type"] == "verdict":  # accounted for: the next verdict starts anew
        for key in ("shown", "titles", "opened"):
            session.pop(key, None)
    if "sent" in session:
        session["sent"][r["id"]] = r["what"]  # this session knows it already


def judged(session: Session, r: Record, marks: dict[str, list[str]], taught: list[str], now: list[Record]) -> str:
    """What a verdict brings up: what went wrong, and records it may end."""
    quotes = quoted(session, store.load_all())
    out = ""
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
        if kind != "fact" and given(args, *settings.MARKS):
            raise ValueError(f"{', '.join(settings.MARKS)} belong to a verdict, or to a fact that corrects one")
        if given(args, "complaints", "look", "measured", "left"):
            raise ValueError("complaints belongs to a verdict, a claim or a close; look, measured and left to a claim")
        if given(args, *ONLY_VERDICT):
            raise ValueError(f"{', '.join(ONLY_VERDICT)} belong to a verdict")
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
    rests = id_list(args, "links")
    if kind == "lesson" and rests and all(re.fullmatch(r"[lir]\d+", i) for i in rests):
        raise ValueError(
            f"not saved: {', '.join(rests)} is no case. A lesson rests on what happened: link the verdict or fact it comes from, or leave links out"
        )
    if kind != "lesson" and given(args, "check"):
        raise ValueError("check belongs to a lesson; an idea has ask")
    if kind not in settings.LESSONS and given(args, "short"):
        raise ValueError("short belongs to a lesson or idea")
    if kind in settings.LESSONS and len(text(args, "what")) > settings.LONG and not text(args, "short"):
        raise ValueError(settings.TOO_LONG.format(len(text(args, "what")), settings.LONG))


def check_far_links(kind: str, links: list[str]) -> None:
    for i in links:
        if ":" not in i:
            continue
        if kind not in ("fact", "lesson"):
            raise ValueError(
                f"{i} is in another project: only a fact or lesson can rest on it; a verdict names what it followed there in helped or misled"
            )
        lookup.verdict(i)


def check_accounted(session: Session, name: str, marks: dict[str, list[str]], why: str) -> None:
    """Refuses a verdict that leaves out a lesson recall showed. Without this nobody says which lessons work: the
    next agent sees their results, and stats counts them.
    """
    named = [i for ids in marks.values() for i in ids]
    if len(named) != len(set(named)):
        raise ValueError(f"not saved: a lesson stands under more than one of {', '.join(settings.MARKS)}")
    check_ids(name, named)
    if marks["cant_tell"] and not why:
        raise ValueError("not saved: cant_tell needs why: what is missing to tell")
    left = [i for i in session.get("shown", {}) if i not in named]
    if left:
        raise ValueError(
            f"not saved: recall showed lessons this verdict does not account for: {', '.join(left)}. Send it again with each one under "
            "helped (followed, and the result bears it out), misled (followed, and it made things worse), not_followed (it fitted, but the "
            "work was done without it), did_not_fit, or cant_tell with why"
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
        "tag": " ".join((text(args, "title") or what).split()[: settings.TITLE]),
        "what": what,
        "ask": args.get("ask"),
        "check": args.get("check"),
        "short": text(args, "short") or None,
        "gist": args.get("gist"),
        "why": text(args, "why") or None,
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
        "cant_tell": [],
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
        *(["helped_by", i] for i in marks["helped"] if is_verdict),
        *(["misled_by", i] for i in marks["misled"] if is_verdict),
    ]
    recs.append({k: v for k, v in r.items() if v not in (None, [])})
    return taught


# ---- what remember answers ----


def saved_line(
    session: Session,
    r: Record,
    name: str,
    older: dict[str, list[str]],
    taught: list[str],
    was: list[Record],
    now: list[Record],
) -> str:
    out = f"saved {r['id']} in {name}"
    replaced, corrected = older["replaces"], older["corrects"]
    if replaced:
        are, by = "is" if len(replaced) == 1 else "are", {x["id"]: x for x in was}
        quotes = quoted(session, store.load_all())
        titles = [with_title(by[i], quotes) if i in by else i for i in replaced]
        out += f"; {', '.join(titles)} {are} kept but no longer shown: say so to the user in a few words"
    if corrected:
        out += f"; {', '.join(corrected)} now show{'s' if len(corrected) == 1 else ''} this as a correction"
    if taught:
        out += f"; it now also supports {', '.join(taught)}"
    disliked = r.get("type") == "verdict" and r["outcome"] not in ("approved", "liked")
    if disliked and not taught and any(x["kind"] == "idea" for x in now):
        out += ". It is under no general idea yet: feedback shows them"
    return out


def went_wrong(marks: dict[str, list[str]], taught: Iterable[str]) -> str:
    """What a verdict with a miss says about the lessons it accounts for and rests under."""
    left = ", ".join(i for i in [*marks["not_followed"], *marks["did_not_fit"]] if i in taught)
    helped = ", ".join(i for i in marks["helped"] if i in taught)
    out = ""
    if left:
        out += (
            f"\nShown for this job, not followed, and the work missed exactly that: {left}. In the next version follow it, and "
            "check the whole work for it before you show it"
        )
    if helped:
        out += f"\nNot counted as a help, because this verdict says the work missed it: {helped}"
    return out
