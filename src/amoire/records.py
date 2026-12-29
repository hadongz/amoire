"""The rules about records: what is valid, what lookups may show, what may change. Works on plain lists; no disk, no printing."""

from __future__ import annotations

import collections
import datetime
import json
import re
import sys
from collections.abc import Iterator
from typing import Any

import settings

# One line of a project's memory, as JSON holds it. Which fields it has depends on its kind; problems() is the full
# list.
Record = dict[str, Any]
Rule = tuple[Any, str]  # whether it holds (by truth), and what is wrong if it doesn't
SECRET = re.compile(
    r"""-----BEGIN[ A-Z]*PRIVATE\ KEY-----[\s\S]*?(?:-----END[ A-Z]*-----|$) | \b(?:sk|pk|rk)[-_][\w-]{16,} | \bgh[pousr]_\w{20,} | \bgithub_pat_\w{20,} | \bglpat-[\w-]{16,} | \bxox[abprs]-[\w-]{10,}
    | \bAKIA[0-9A-Z]{16}\b | \bAIza[\w-]{30,} | \beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]+ | (?<=://)[^\s/:@]+:[^\s/@]+(?=@)
    | (?i:\b[\w-]*(?:password|passwd|passphrase|secret|token|api[-_ ]?key)\b["']?\s*(?:=|:|\bis\b)\s*["']?)(?=[^\s"',;]*[\d!@$%^&*+/=])[^\s"',;]{6,}""",
    re.X,
)


def safe(text: str) -> str:
    return SECRET.sub("[a secret, left out]", text)


def check_no_secret(proposed: dict[str, Any]) -> None:
    if SECRET.search(json.dumps(proposed, ensure_ascii=False)):
        raise ValueError("this looks like a password or key. Say it without")


def secrets(recs: list[Record], old: list[Record]) -> list[str]:
    """Changed records that look like they hold a password or key."""
    was = {r["id"]: r for r in old}
    return [
        f"{r['id']}: this looks like a password or key. Say it without"
        for r in recs
        if r != was.get(r["id"]) and SECRET.search(json.dumps(r, ensure_ascii=False))
    ]


def linked(r: Record, rel: str) -> list[str]:
    """The ids this record points to with this kind of link."""
    return [to for kind, to in r.get("links", []) if kind == rel]


def reach(
    r: Record,
    name: str,
    recs: list[Record],
    general: str | None = None,
    when: str | None = None,
    only_here: str | None = None,
) -> None:
    """Write down whether a lesson holds elsewhere. Raises when that was not thought through."""
    general, when, only_here = (str(text or "").strip() or None for text in (general, when, only_here))
    if bool(general) == bool(only_here) or bool(general) != bool(when):
        raise ValueError("not saved: " + settings.REACH.format("general", "when", "only_here"))
    if general:
        text = f"{general} {when}"
        own = {name, *(x["part"] for x in recs if x.get("part") and len(x["part"]) > 3)}
        named = [word for word in sorted(own) if re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text, re.I)]
        if named or re.search(r"\b[eifrl]\d{3}\b", text):
            raise ValueError(
                f"not saved: general still speaks of this project ({', '.join(named) or 'a record id'}). "
                "Say it so that a stranger to it understands, or give only_here"
            )
    for field, value in (("general", general), ("when", when), ("only_here", only_here)):
        r.pop(field, None)
        if value:
            r[field] = value


def when(r: Record) -> str:
    """Day and local time. Only the day for a record from before times were kept (2026-12-24), or one saved later
    than the day it is about.
    """
    saved = datetime.datetime.fromisoformat(r["at"]).astimezone() if r.get("at") else None
    return f"{saved:%Y-%m-%d %H:%M}" if saved and saved.date().isoformat() == r["date"] else r["date"]


def is_in(r: Record, part: str) -> bool:
    """Whether a record is about this piece of work, or about a phase of it: checkout finds checkout/design too."""
    own = r.get("part") or ""
    return own == part or own.startswith(f"{part}/")


def newest(recs: list[Record]) -> list[Record]:
    """Last first. Equal times, or none: the one saved later first."""
    order = sorted(enumerate(recs), key=lambda x: (x[1]["date"], x[1].get("at", ""), x[0]), reverse=True)
    return [r for _, r in order]


def shown(recs: list[Record]) -> list[Record]:
    """What lookups may show. A sealed guess is never shown, nor a retired, rejected or replaced record."""
    recs = live(recs)
    replaced = {to for r in recs for to in linked(r, "replaces")}
    return [
        r for r in recs if r.get("type") != "prediction" and r.get("status") != "rejected" and r["id"] not in replaced
    ]


def rewritten(old: list[Record], recs: list[Record]) -> list[str]:
    """The verdicts and guesses that a change would alter: what the user said stays as it was."""
    now = {r["id"]: r for r in recs}
    kept = ("said", "outcome", "what", "score", "guess")
    return [
        f"{r['id']}: a {r['type']} may not be altered or removed"
        for r in old
        if r.get("type") in ("verdict", "prediction")
        and any(now.get(r["id"], {}).get(field) != r.get(field) for field in kept)
    ]


# ---- what makes a record valid ----


def problems(recs: list[Record], name: str | None = None) -> list[str]:
    ids: list[Any] = [r.get("id") for r in recs]  # not yet known to be valid
    have = set(ids)
    awake: dict[Any, Record] = {r.get("id"): r for r in live(recs)}
    bad = [f"{i}: id used twice" for i, count in collections.Counter(ids).items() if count > 1]
    for r in recs:
        bad += [f"{r.get('id')}: {wrong}" for holds, wrong in rules(r, name, have, awake) if not holds]
    return bad


def rules(r: Record, name: str | None, have: set[str], awake: dict[str, Record]) -> Iterator[Rule]:
    """Every rule for this record. have: all ids; awake: the records that are not retired, by id."""
    kind = r.get("kind")
    yield kind in settings.KINDS, f"kind must be one of {list(settings.KINDS)}"
    for field in ("tag", "what", "date"):
        yield r.get(field), f"no {field}"
    yield len(r.get("tag", "").split()) <= settings.TITLE, f"tag over {settings.TITLE} words"
    areas = settings.AREAS.get(name or "")
    yield r.get("for") and (areas is None or set(r["for"]) <= set(areas)), f"the area ('for') must be from {areas}"
    yield r.get("source") in settings.SOURCES, f"source must be one of {settings.SOURCES}"
    if kind == "event":
        yield from event_rules(r, have)
    if kind == "idea":
        yield r.get("ask"), "an idea needs a question to ask of the whole work"
        yield (
            r.get("retired") or r.get("source") == "user" or len(cases(r, awake)) >= 2,
            "an idea needs two cases, or the user said it: one incident is not general",
        )
    yield from field_rules(r, have)
    if kind == "trait":
        yield (
            r.get("said") or len(set(r.get("seen", []))) >= 2,
            "a trait needs two verdicts it was seen in, or the user said it: one reaction is not a habit",
        )
    if kind == "rule":
        yield (
            r.get("test") and r.get("status") in settings.STATUS,
            f"a rule needs a test and a status {settings.STATUS}",
        )
    yield from link_rules(r, have)


def event_rules(r: Record, have: set[str]) -> Iterator[Rule]:
    yield r.get("type") in [*settings.TYPES, "prediction"], f"type must be one of {settings.TYPES}"
    if r.get("type") == "prediction":
        guess = r.get("guess") or {}
        yield (
            r.get("status") in ("sealed", "revealed") and r.get("part"),
            "a prediction needs a part and is sealed or revealed",
        )
        complaints = guess.get("complaints")
        yield (
            isinstance(complaints, list) and len(complaints) <= 3 and all(is_complaint(c, have) for c in complaints),
            "0 to 3 complaints, each with what and sure (1 to 100), and an idea only by its ID",
        )
        lessons = guess.get("lessons") or []
        yield (
            isinstance(lessons, list) and all(is_lesson_check(x) for x in lessons),
            "each lesson in a guess needs id, now and where",
        )
    if r.get("type") == "verdict":
        yield (
            r.get("said") and r.get("outcome") in settings.OUTCOMES,
            f"a verdict needs the user's words and an outcome {settings.OUTCOMES}",
        )
    if r.get("type") == "fault":
        yield linked(r, "proven_by"), "a fault needs a proven_by link"


def is_number(value: Any, low: float, high: float) -> bool:
    return type(value) in (int, float) and low <= value <= high  # type(): True is an int too


def is_complaint(x: object, have: set[str]) -> bool:
    """A guess of what the user would criticise. Older records have them; they were dropped on 2026-12-25."""
    if not isinstance(x, dict) or not x.get("what") or not is_number(x.get("sure"), 1, 100):
        return False
    return "idea" not in x or str(x["idea"]).startswith("i") and x["idea"] in have


def is_lesson_check(x: object) -> bool:
    return isinstance(x, dict) and bool(x.get("id") and x.get("now") in settings.PROOF and x.get("where"))


def is_remark(x: object, r: Record, have: set[str]) -> bool:
    if not (isinstance(x, list) and len(x) == 3 and x[0] in r.get("corrects", [])):
        return False
    _, about, became = x
    if about == "score":
        return became == "not_said"
    return (about in have or bool(settings.FAR.fullmatch(str(about)))) and became in settings.MARKS


def field_rules(r: Record, have: set[str]) -> Iterator[Rule]:
    """What holds for a field whatever the kind of record, and which kind it belongs to."""
    for field in ("score", "felt"):
        yield r.get(field) is None or is_number(r[field], 0, 10), f"{field} must be from 0 to 10"
    yield r.get("part") is None or isinstance(r["part"], str), "part must be text"
    yield r.get("case") in (None, "right", "wrong"), "case must be right or wrong"
    for i in r.get("corrects", []):
        yield i in have and i != r.get("id"), f"corrects nothing: {i}"
    for x in r.get("remarks", []):
        yield is_remark(x, r, have), "a remark is [a verdict this corrects, a lesson, what became of it]"
    yield (
        r.get("chose") is None or r.get("type") == "verdict" and isinstance(r["chose"], str),
        "chose is text, and belongs to a verdict",
    )
    yield (
        r.get("felt") is None or r.get("score") is None and r.get("felt_why"),
        "felt is our reading of a reply without a score, and needs felt_why: the words it rests on",
    )
    yield (
        not r.get("general") or r.get("when") and not r.get("only_here"),
        "general needs when, and excludes only_here",
    )
    yield (
        r.get("check") is None or r.get("kind") == "lesson" and isinstance(r["check"], str) and "?" in r["check"],
        "check is a yes/no question, and belongs to a lesson",
    )
    yield (
        r.get("short") is None
        or r.get("kind") in settings.LESSONS
        and isinstance(r["short"], str)
        and 0 < len(r["short"].strip()) < len(r.get("what") or ""),
        "short is the text of a lesson, idea or rule in fewer letters than what",
    )


def link_rules(r: Record, have: set[str]) -> Iterator[Rule]:
    kind = r.get("kind")
    for rel, to in r.get("links", []):
        if rel in ("helps", "against"):
            yield kind == "idea" and to.startswith("i"), f"'{rel}' joins two ideas"
        yield rel in settings.RELS, f"unknown link '{rel}'"
        yield to != r.get("id"), f"'{rel}' links it to itself"  # a record that replaces itself is never shown again
        letter = to.split(":")[-1][:1]  # empty for a link without a target
        followed = rel in ("helped_by", "misled_by")
        if followed:
            yield (
                kind == "event" and letter in ("i", "f", "r", "l"),
                f"'{rel}' goes from an event to the idea, lesson, fact or rule that was followed",
            )
        rests = rel in settings.EVIDENCE and kind in ("fact", "lesson") and letter == "e"
        elsewhere = settings.FAR.fullmatch(to) and (followed or rests)
        yield to in have or re.fullmatch(r"check:[a-z-]+", to) or elsewhere, f"link to nothing: {to}"


def cases(r: Record, by: dict[str, Record]) -> list[str]:
    """What taught this idea. A fault and the verdict that revealed it are one incident, so the fault is left out."""
    taught = [to for to in linked(r, "proven_by") if to in by]
    return [
        i for i in taught if by[i].get("type") != "fault" or not any(to in taught for to in linked(by[i], "proven_by"))
    ]


def next_id(recs: list[Record], kind: str) -> str:
    """The next free id of this kind. Ids are never used twice: retired records keep theirs."""
    letter = settings.KINDS[kind]
    last = max((int(r["id"][1:]) for r in recs if r["id"][0] == letter), default=0)
    return f"{letter}{last + 1:03d}"


# ---- a guess: what the agent checked before the user judged ----


def veil(recs: list[Record]) -> list[Record]:
    """A sealed guess shows that it exists, not what it says. Only older records are guesses: the tool that wrote them was
    removed on 2026-12-26, for work done without it was as good (measured, tests/follow.py house).
    """
    return [{k: v for k, v in r.items() if k != "guess"} if r.get("status") == "sealed" else r for r in recs]


# ---- outdated, corrected and retired records ----


def corrections(recs: list[Record]) -> dict[str, list[Record]]:
    """{old id: [the records that correct it]}. A correction that was itself replaced hands over to the newer record."""
    awake = [r for r in recs if not r.get("retired")]
    successor = {to: r for r in awake for to in linked(r, "replaces")}
    out: dict[str, list[Record]] = {}
    for r in awake:
        for i in r.get("corrects", []):
            latest, been = r, set()
            while latest["id"] in successor and latest["id"] not in been:
                been.add(latest["id"])
                latest = successor[latest["id"]]
            if latest["id"] != i and latest not in out.setdefault(i, []):
                out[i].append(latest)
    return {i: later for i, later in out.items() if later}


def remarks(recs: list[Record]) -> dict[tuple[str, str], str]:
    """{(verdict, lesson): what became of it after all}, and (verdict, "score"): "not_said" for a score the user never
    gave. A verdict is never rewritten, so a later record says it. The newest one counts, unless it was itself retired or replaced.
    """
    awake = [r for r in recs if not r.get("retired")]
    replaced = {to for r in awake for to in linked(r, "replaces")}
    return {
        (verdict, about): became
        for r in awake
        if r["id"] not in replaced
        for verdict, about, became in r.get("remarks", [])
    }


def remarking(i: str, verdict: Record, said_of: list[list[str]], why: str | None, said: str | None) -> Record:
    """The record that corrects what a verdict says of lessons, or that its score is the user's. said_of: its remarks."""
    says = "; ".join(f"{about}: {became.replace('_', ' ')}" for _, about, became in said_of)
    r = {
        "id": i,
        "kind": "fact",
        "date": datetime.date.today().isoformat(),
        "for": verdict["for"],
        "tag": f"Correction of {verdict['id']}: {said_of[0][1]}",
        "what": f"Correction of {verdict['id']}. {says}." + (f" {why}" if why else ""),
        "said": said,
        "corrects": [verdict["id"]],
        "remarks": said_of,
        "source": "user" if said else "ours",
    }
    return {k: v for k, v in r.items() if v}


def scored(recs: list[Record]) -> list[Record]:
    """The records, with unsaid on each whose score is not the user's: it is shown as such and counts for nothing."""
    unsaid = {verdict for (verdict, about) in remarks(recs) if about == "score"}
    return [{**r, "unsaid": True} if r["id"] in unsaid else r for r in recs] if unsaid else recs


def live(recs: list[Record]) -> list[Record]:
    """What lookups see: retired records are hidden, with the links to them. They stay in the file, and `get` still
    opens them.

    A corrected record names under later what corrects it.
    """
    off = {r["id"] for r in recs if r.get("retired")}
    # an outdated fact, lesson, trait or idea. Not a rule: stats counts the rejected ones
    off |= {to for r in recs if r["id"] not in off for to in linked(r, "replaces") if to[0] in "flti"}
    later = {i: "; ".join(f"{x['id']} {x['tag']}" for x in newer) for i, newer in corrections(recs).items()}
    if not off and not later:
        return recs
    recs = scored(recs)
    out = []
    for r in recs:
        if r.get("id") in off:
            continue
        r = dict(r)
        if r.get("links"):
            r["links"] = [link for link in r["links"] if link[1] not in off]
        if r.get("id") in later:
            r["later"] = later[r["id"]]
        out.append(r)
    return out


def retire(recs: list[Record], r: Record, into: Record | None, said: str) -> None:
    """Hide a record. into: a true duplicate that stays and takes over its links."""
    if r.get("retired"):
        sys.exit(f"{r['id']} is already retired")
    if r.get("type") == "prediction":
        sys.exit("a check made before a verdict stays: hiding the wrong ones would flatter us")
    if r.get("type") == "verdict" and not into:
        sys.exit("the user's words are only retired as a true duplicate: --into the one that stays")
    if into:
        same = all(into.get(field) == r.get(field) for field in ("kind", "type", "part"))
        if into is r or into.get("retired") or not same:
            sys.exit("--into needs a live record of the same kind, type and part")
        if r.get("score") is not None and into.get("score") is None:
            sys.exit(f"{r['id']} holds the score: keep that one")
        move_links(recs, r, into)
    r["retired"] = f"{datetime.date.today()}: {said}"


def move_links(recs: list[Record], r: Record, into: Record) -> None:
    """Every link from or to r now also holds for into. r notes them under moved, for restore."""
    to_r = [
        [x["id"], rel, into["id"]] for x in recs for rel, to in x.get("links", []) if to == r["id"] and x is not into
    ]
    from_r = [[into["id"], rel, to] for rel, to in r.get("links", []) if to != into["id"]]
    by = {x["id"]: x for x in recs}
    r["moved"] = [[i, rel, to] for i, rel, to in to_r + from_r if [rel, to] not in by[i].get("links", [])]
    r["into"] = into["id"]
    for i, rel, to in r["moved"]:
        by[i].setdefault("links", []).append([rel, to])


def restore(recs: list[Record], r: Record, said: str) -> None:
    if not r.pop("retired", None):
        sys.exit(f"{r['id']} is not retired")
    by = {x["id"]: x for x in recs}
    for i, rel, to in r.pop("moved", []):
        if [rel, to] in by[i].get("links", []):
            by[i]["links"].remove([rel, to])
    r.pop("into", None)
    r.setdefault("decided", []).append(f"{datetime.date.today()} restored: {said}")


def line(r: Record) -> str:
    head = r.get("outcome") or r.get("status") or r.get("type") or r["source"]
    return f"{r['id']}  [{head}] {r['tag']}  ({r.get('part') or 'general'}; {', '.join(r.get('cues', []))})"
