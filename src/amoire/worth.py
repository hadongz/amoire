"""What a verdict felt like, and what a lesson was worth. Strength decides what gets attention. Results are shown with a lesson and counted, but they don't move it."""

from __future__ import annotations

import collections

import settings
from records import Record, linked


def mark(r: Record) -> float | None:
    """The user's own score, else our reading of their reply (felt). Kept apart in the record, so a reading never
    passes as their number.
    """
    return r["score"] if r.get("score") is not None else r.get("felt")


def ended(r: Record) -> str | None:
    """How a verdict came out, by the mark, or without one by the user's answer. None: in between, such as work that only needed
    improving. Its case is the agent's word on one point, so it never turns liked work into work that went wrong.
    """
    value, outcome = mark(r), r.get("outcome")
    if value is None and outcome == "rejected" or value is not None and value <= 5:
        return "wrong"
    if outcome in ("approved", "liked") or value is not None and value >= 7:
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
    for r in recs:
        now = mark(r)
        if r.get("type") != "verdict" or now is None:
            continue
        if len(past) >= 3:
            last = past[-settings.EXPECT :]
            out[r["id"]] = abs(now - 5) / 5 * abs(now - sum(last) / len(last)) / 10
        past.append(now)
    return out


def wrong(recs: list[Record]) -> set[tuple[str, str]]:
    """{(verdict id, lesson id)} where the work missed that very lesson. It follows from the verdict (its
    case, and the lesson that rests on it), not from what an agent says it followed.
    """
    bad = {r["id"] for r in recs if r.get("case") == "wrong"}
    return {(to, r["id"]) for r in recs for to in linked(r, "proven_by") if to in bad}


def marks(recs: list[Record]) -> list[tuple[Record, str, str]]:
    """[(verdict, lesson id, link)]: the helped and misled that count, one verdict once for a lesson. Named as a
    help while the work missed it, a lesson gets nothing: the marks are the agent's own report, the
    verdict is the outcome, and evidence should come from the outcome (IBM, arXiv 2611.26361).
    """
    bad = wrong(recs)
    return [
        (r, to, rel)
        for r in recs
        for rel, to in dict.fromkeys(map(tuple, r.get("links", [])))
        if rel == "misled_by" or rel == "helped_by" and (r["id"], to) not in bad
    ]


def results(recs: list[Record]) -> dict[str, tuple[int, int]]:
    """{lesson id: (times it helped, times it misled)}. Every verdict counts, also several on one piece of work;
    cases() counts those once.
    """
    out: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0])
    for _, to, rel in marks(recs):
        out[to][rel == "misled_by"] += 1
    return {i: (helped, misled) for i, (helped, misled) in out.items()}


def cases(recs: list[Record]) -> int:
    """How many cases the helps are as proof: five verdicts on one film are one, not five (pseudoreplication:
    Hurlbert 1984, doi 10.2307/1942661).
    """
    return len({(to, r.get("part") or r["id"]) for r, to, rel in marks(recs) if rel == "helped_by"})


def proven(recs: list[Record]) -> dict[str, int]:
    """{lesson id: on how many pieces of work it rests}: those it was learned from, and those it helped."""
    by = {r["id"]: r for r in recs if not r.get("retired")}
    parts: dict[str, set[str]] = collections.defaultdict(set)
    for r in by.values():
        for to in linked(r, "proven_by"):
            parts[r["id"]].add(by.get(to, {}).get("part") or to)
    for r, to, rel in marks(list(by.values())):
        if rel == "helped_by":
            parts[to].add(r.get("part") or r["id"])
    return {i: len(names) for i, names in parts.items()}


def merged(recs: list[Record]) -> dict[str, str]:
    """{id of a record merged into another: that one}. Its links moved; what verdicts name under a field did not."""
    into = {r["id"]: r["into"] for r in recs if r.get("retired") and r.get("into")}
    for i in into:
        seen = {i}
        while into[i] in into and into[i] not in seen:
            seen.add(into[i])
            into[i] = into[into[i]]
    return into


def ignored(recs: list[Record]) -> dict[str, list[str]]:
    """{lesson id: the verdicts that say it was not followed although the work missed it}: it was shown, it
    was right, and nobody followed it. 'Did not fit' counts too: the verdict shows that it did. unused: records
    from before the two were told apart. not_followed counts on any work with a miss: only the agent links a verdict to
    a lesson, and of 17 such admissions 13 had no link and were never shown again (measured).
    """
    bad, now = wrong(recs), merged(recs)
    out: dict[str, list[str]] = {}
    for r in recs:
        for field in ("unused", "not_followed", "did_not_fit"):
            for i in (now.get(x, x) for x in r.get(field, [])):
                if (r["id"], i) in bad or field == "not_followed" and missed(r):
                    out.setdefault(i, []).append(r["id"])
    return out


def skipped(recs: list[Record]) -> list[tuple[str, Record]]:
    """[(lesson id, verdict)] where a lesson was not followed the last time it fitted, and the work had a miss. The
    newest first, of one verdict the lesson skipped most often. Followed since, it is off the list, so old faults don't pile up.
    """
    last: dict[str, tuple[int, Record]] = {}
    times: collections.Counter[str] = collections.Counter()
    now = merged(recs)
    for place, r in enumerate(recs):
        if r.get("type") != "verdict" or r.get("retired"):
            continue
        for rel in ("helped_by", "misled_by"):
            for i in linked(r, rel):
                last.pop(now.get(i, i), None)
        if missed(r):
            for i in (now.get(x, x) for x in r.get("not_followed", [])):
                last[i] = (place, r)
                times[i] += 1
    order = sorted(last, key=lambda i: (last[i][0], times[i]), reverse=True)
    return [(i, last[i][1]) for i in order]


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
