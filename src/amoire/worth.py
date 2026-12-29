"""What a verdict felt like, and what a lesson was worth. Strength decides what gets attention. Results are shown with a lesson and counted, but they don't move it."""

from __future__ import annotations

import collections
import re

import records
import settings
from records import Record, linked

ROUND = re.compile(
    r"\s+v\d+(\s*[/,-]\s*v?\d+)*$", re.I
)  # agents number the rounds of one job: "poster v2", "poster v4/v5"
LINKS = {"helped_by": "helped", "misled_by": "misled"}
FIELDS = (
    "unused",
    "not_followed",
    "did_not_fit",
    "cant_tell",
)  # unused: records from before the next two were told apart


def mark(r: Record) -> float | None:
    """The user's own score, else our reading of their reply (felt). Kept apart in the record, so a reading never
    passes as their number. A score that was found not to be theirs is none.
    """
    if r.get("unsaid"):
        return None
    return r["score"] if r.get("score") is not None else r.get("felt")


def ended(r: Record) -> str | None:
    """How a verdict came out, by the mark, or without one by the user's answer. None: in between, such as work that only needed
    improving, or turned down with a high mark, where the two contradict each other. Its case is the agent's word on one point, so it never turns liked work into work that went wrong.
    """
    value, outcome = mark(r), r.get("outcome")
    if value is None and outcome == "rejected" or value is not None and value <= 5:
        return "wrong"
    if outcome in ("approved", "liked") or value is not None and value >= 7 and outcome != "rejected":
        return "right"
    return None


def missed(r: Record) -> bool:
    """Whether the user had to point something out: the work went wrong as a whole, or on the point of its case."""
    return r.get("case") == "wrong" or ended(r) == "wrong"


def strengths(recs: list[Record]) -> dict[str, float]:
    """{verdict id: 0 to 1}: how good or bad it was, times how unexpected. Expected is the average of the last
    marks, once there are 3.
    """
    past: list[float] = []
    out = {}
    for r in records.scored(recs):
        now = mark(r)
        if r.get("type") != "verdict" or now is None:
            continue
        if len(past) >= 3:
            last = past[-settings.EXPECT :]
            out[r["id"]] = abs(now - 5) / 5 * abs(now - sum(last) / len(last)) / 10
        past.append(now)
    return out


def work(r: Record) -> str:
    """The piece of work a record is about: checkout for checkout/design and for checkout v2, itself without a part."""
    return ROUND.sub("", r.get("part") or "").split("/")[0].strip() or r["id"]


def merged(recs: list[Record]) -> dict[str, str]:
    """{id of a record merged into another, or replaced by it: that one}. Without the replaced ones, saying a lesson better
    would clear what became of it.
    """
    into = {r["id"]: r["into"] for r in recs if r.get("retired") and r.get("into")}
    into |= {to: r["id"] for r in recs if not r.get("retired") for to in linked(r, "replaces")}
    for i in into:
        seen = {i}
        while into[i] in into and into[i] not in seen:
            seen.add(into[i])
            into[i] = into[into[i]]
    return into


def wrong(recs: list[Record]) -> set[tuple[str, str]]:
    """{(verdict id, lesson id)} where the work missed that very lesson. It follows from the verdict (its
    case, and the lesson that rests on it), not from what an agent says it followed. Only a later remark that the lesson did
    not fit takes it back.
    """
    now = merged(recs)
    bad = {r["id"] for r in recs if r.get("case") == "wrong"}
    found = {(to, now.get(r["id"], r["id"])) for r in recs for to in linked(r, "proven_by") if to in bad}
    return found - {(v, now.get(i, i)) for (v, i), became in records.remarks(recs).items() if became == "did_not_fit"}


def placed(recs: list[Record]) -> list[tuple[Record, str, str]]:
    """[(verdict, lesson id, what became of it, one of settings.MARKS or unused)], in the order of the verdicts: the one
    place that knows. Every number about lessons starts here, so that a correction reaches them all. A lesson that was merged or
    replaced counts as the one it became, once for each verdict.
    """
    now = merged(recs)
    later: dict[str, dict[str, str]] = collections.defaultdict(dict)
    for (verdict, i), became in records.remarks(recs).items():
        later[verdict][now.get(i, i)] = became
    out = []
    for r in records.scored(recs):
        if r.get("retired"):
            continue
        said = [(to, LINKS[rel]) for rel, to in r.get("links", []) if rel in LINKS]
        said += [(i, field) for field in FIELDS for i in r.get(field, [])]
        after = later.get(r["id"], {})
        kept = [(now.get(i, i), became) for i, became in said if now.get(i, i) not in after]
        kept += [(i, became) for i, became in after.items() if i != "score"]
        out += [(r, i, became) for i, became in dict.fromkeys(kept)]
    return out


def marks(recs: list[Record]) -> list[tuple[Record, str, str]]:
    """The helped and misled of placed() that count. Named as a help while the work missed it, a lesson gets nothing:
    the marks are the agent's own report, the verdict is the outcome, and evidence should come from the outcome
    (IBM, arXiv 2611.26361).
    """
    bad = wrong(recs)
    return [
        (r, i, became)
        for r, i, became in placed(recs)
        if became == "misled" or became == "helped" and (r["id"], i) not in bad
    ]


def results(recs: list[Record]) -> dict[str, tuple[int, int]]:
    """{lesson id: (times it helped, times it misled)}. Every verdict counts, also several on one piece of work;
    cases() counts those once.
    """
    out: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0])
    for _, i, became in marks(recs):
        out[i][became == "misled"] += 1
    return {i: (helped, misled) for i, (helped, misled) in out.items()}


def cases(recs: list[Record]) -> int:
    """How many cases the helps are as proof: five verdicts on one page are one, not five, whatever its phase or round
    (pseudoreplication: Hurlbert 1984, doi 10.2307/1942661).
    """
    return len({(i, work(r)) for r, i, became in marks(recs) if became == "helped"})


def proven(recs: list[Record]) -> dict[str, int]:
    """{lesson id: on how many pieces of work it rests}: those it was learned from, and those it helped."""
    now, by = merged(recs), {r["id"]: r for r in recs if not r.get("retired")}
    works: dict[str, set[str]] = collections.defaultdict(set)
    for r in by.values():
        for to in linked(r, "proven_by"):
            works[now.get(r["id"], r["id"])].add(work(by[to]) if to in by else to)
    for r, i, became in marks(recs):
        if became == "helped":
            works[i].add(work(r))
    return {i: len(names) for i, names in works.items()}


def ignored(recs: list[Record]) -> dict[str, list[str]]:
    """{lesson id: the verdicts that say it was not followed although the work missed it}: it was shown, it
    was right, and nobody followed it. 'Did not fit' counts too: the verdict shows that it did. not_followed counts on any work with a miss: only the agent links a verdict to
    a lesson, and of 17 such admissions 13 had no link and were never shown again (measured).
    """
    bad = wrong(recs)
    out: dict[str, list[str]] = {}
    for r, i, became in placed(recs):
        skipped = became in ("unused", "not_followed", "did_not_fit") and (r["id"], i) in bad
        if skipped or became == "not_followed" and missed(r):
            out.setdefault(i, []).append(r["id"])
    return out


def skipped(recs: list[Record]) -> list[tuple[str, Record]]:
    """[(lesson id, verdict)] where a lesson was not followed the last time it fitted, and the work had a miss. The
    newest first, of one verdict the lesson skipped most often. Followed since, it is off the list, so old faults don't pile up.
    """
    last: dict[str, Record] = {}
    times: collections.Counter[str] = collections.Counter()
    for r, i, became in placed(recs):
        if r.get("type") != "verdict":
            continue
        if became in ("helped", "misled"):
            last.pop(i, None)
        elif became == "not_followed" and missed(r):
            last[i] = r
            times[i] += 1
    place = {r["id"]: n for n, r in enumerate(recs)}
    order = sorted(last, key=lambda i: (place[last[i]["id"]], times[i]), reverse=True)
    return [(i, last[i]) for i in order]


def returns(recs: list[Record]) -> dict[str, list[str]]:
    """{lesson id: the verdicts, first to last, where its fault came back}: they are newer than the lesson, and the work missed
    it. A lesson said better counts from when it was first said. How often says nothing about why.
    """
    now, place = merged(recs), {r["id"]: (r.get("date", ""), r.get("at", ""), n) for n, r in enumerate(recs)}
    since: dict[str, tuple[str, str, int]] = {}
    for r in recs:
        if r["kind"] in settings.LESSONS:
            i = now.get(r["id"], r["id"])
            since[i] = min(since.get(i, place[r["id"]]), place[r["id"]])
    again = wrong(recs) | {(r["id"], i) for r, i, became in placed(recs) if became == "not_followed" and missed(r)}
    awake = {r["id"] for r in recs if not r.get("retired")}
    out: dict[str, list[str]] = {}
    for verdict, i in sorted(again, key=lambda pair: (place.get(pair[0], ("", "", 0)), pair[1])):
        if verdict in awake and i in since and place[verdict] > since[i]:
            out.setdefault(i, []).append(verdict)
    return out


def won(every: dict[str, list[Record]]) -> dict[str, tuple[int, int]]:
    """results() over all projects ({name: records}), by project:id: a lesson can prove itself anywhere."""
    out: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0])
    for name, recs in every.items():
        for i, (helped, misled) in results(recs).items():
            total = out[i if ":" in i else f"{name}:{i}"]
            total[0] += helped
            total[1] += misled
    return {i: (helped, misled) for i, (helped, misled) in out.items()}


def untaught(was: list[Record], now: list[Record]) -> str:
    """Asks for the lesson behind a verdict that was strong and unexpected and has taught nothing yet. was, now: the
    live records before and after a save.
    """
    before, after = strengths(was), strengths(now)
    taught = {to for r in now if r["kind"] in settings.LESSONS for to in linked(r, "proven_by")}
    return "\n".join(
        f"{r['id']} was strong and unexpected ({after[r['id']]:.2f}) but has taught nothing yet. Save the lesson behind it, linked to {r['id']}"
        for r in now
        if after.get(r["id"], 0) >= settings.STRONG > before.get(r["id"], 0)
        and not r.get("lesson")
        and r["id"] not in taught
    )
