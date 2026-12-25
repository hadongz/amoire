"""What a verdict felt like, and what a lesson was worth. Strength decides what gets attention. Results are shown with a lesson and counted, but they don't move it."""
import collections

import settings


def mark(r):
    """The user's own score, else our reading of their reply (felt). Kept apart in the record, so a reading never passes as their number."""
    return r["score"] if r.get("score") is not None else r.get("felt")


def strengths(recs):
    """{verdict id: 0 to 1}: how good or bad it was, times how unexpected. Expected is the average of the last marks, once there are 3."""
    past, out = [], {}
    for r in recs:
        if r.get("type") != "verdict" or mark(r) is None: continue
        want = sum(past[-settings.EXPECT:]) / len(past[-settings.EXPECT:]) if len(past) >= 3 else None
        if want is not None: out[r["id"]] = abs(mark(r) - 5) / 5 * abs(mark(r) - want) / 10
        past.append(mark(r))
    return out


def wrong(recs):
    """{(verdict id, lesson id)} where the work went wrong on that very lesson. It follows from the verdict (its case, and the lesson that rests on it), not from what an agent says it followed."""
    bad = {r["id"] for r in recs if r.get("case") == "wrong"}
    return {(to, r["id"]) for r in recs for rel, to in r.get("links", []) if rel == "proven_by" and to in bad}


def marks(recs):
    """[(verdict, lesson id, link)]: the helped and misled that count, one verdict once for a lesson. Named as a help while the work went wrong on it, a lesson gets nothing:
    the marks are the agent's own report, the verdict is the outcome, and evidence should come from the outcome (IBM, arXiv 2611.26361)."""
    bad = wrong(recs)
    return [(r, to, rel) for r in recs for rel, to in {tuple(l): 0 for l in r.get("links", [])} if rel == "misled_by" or rel == "helped_by" and (r["id"], to) not in bad]


def results(recs):
    """{lesson id: (times it helped, times it misled)}. Every verdict counts, also several on one piece of work; cases() counts those once."""
    out = collections.defaultdict(lambda: [0, 0])
    for _, to, rel in marks(recs): out[to][rel == "misled_by"] += 1
    return {i: tuple(n) for i, n in out.items()}


def cases(recs):
    """How many cases the helps are as proof: five verdicts on one film are one, not five (pseudoreplication: Hurlbert 1984, doi 10.2307/1942661)."""
    return len({(to, r.get("part") or r["id"]) for r, to, rel in marks(recs) if rel == "helped_by"})


def ignored(recs):
    """{lesson id: the verdicts that say it was not followed although the work went wrong on it}: it was shown, it was right, and nobody followed it.
    'Did not fit' counts too: the verdict shows that it did. unused: records from before the two were told apart."""
    bad, out = wrong(recs), {}
    for r in recs:
        for i in [i for k in ("unused", "not_followed", "did_not_fit") for i in r.get(k, [])]:
            if (r["id"], i) in bad: out.setdefault(i, []).append(r["id"])
    return out


def won(every):
    """results() over all projects ({name: records}), by project:id: a lesson can prove itself anywhere."""
    out = collections.defaultdict(lambda: [0, 0])
    for name, recs in every.items():
        for i, n in results(recs).items():
            for k in (0, 1): out[i if ":" in i else f"{name}:{i}"][k] += n[k]
    return {i: tuple(n) for i, n in out.items()}


def taught(recs):
    """{verdict id: the ideas, lessons and rules that rest on it}."""
    out = collections.defaultdict(list)
    for r in recs:
        for rel, to in r.get("links", []):
            if rel == "proven_by" and r["kind"] in settings.LESSONS and r["id"] not in out[to]: out[to].append(r["id"])
    return out


def untaught(was, now):
    """Asks for the lesson behind a verdict that was strong and unexpected and has taught nothing yet. was, now: the live records before and after a save."""
    s, old, t = strengths(now), strengths(was), taught(now)
    return "\n".join(f"{r['id']} was strong and unexpected ({s[r['id']]:.2f}) but has taught nothing yet. Save the lesson behind it, linked to {r['id']}" for r in now if s.get(r["id"], 0) >= settings.STRONG > old.get(r["id"], 0) and not r.get("lesson") and not t[r["id"]])
