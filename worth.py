"""What a verdict felt like, and what a lesson was worth. Strength decides what gets attention, results decide what gets trusted."""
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
    """{lesson id: (times it helped, times it misled)}. Every verdict counts, also several on one piece of work: a lesson that is followed often is likely to be needed again.
    Counting a piece of work once put the right lesson lower in 8 of 114 searches and higher in 1 (measured), so cases() is only for the report."""
    out = collections.defaultdict(lambda: [0, 0])
    for _, to, rel in marks(recs): out[to][rel == "misled_by"] += 1
    return {i: tuple(n) for i, n in out.items()}


def cases(recs):
    """How many cases the helps are as proof: five verdicts on one film are one, not five (pseudoreplication: Hurlbert 1984, doi 10.2307/1942661)."""
    return len({(to, r.get("part") or r["id"]) for r, to, rel in marks(recs) if rel == "helped_by"})


def ignored(recs):
    """{lesson id: the verdicts that left it unused although the work went wrong on it}: it was shown, it was right, and nobody followed it."""
    bad, out = wrong(recs), {}
    for r in recs:
        for i in r.get("unused", []):
            if (r["id"], i) in bad: out.setdefault(i, []).append(r["id"])
    return out


def won(every):
    """results() over all projects ({name: records}), by project:id: a lesson can prove itself anywhere."""
    out = collections.defaultdict(lambda: [0, 0])
    for name, recs in every.items():
        for i, n in results(recs).items():
            for k in (0, 1): out[i if ":" in i else f"{name}:{i}"][k] += n[k]
    return {i: tuple(n) for i, n in out.items()}


def trust(n):
    """What a lesson's results do to its place: 1 without any, between 0.5 and 1.5. The + 2 keeps one verdict from deciding (1.17 or 0.83): a good result doesn't prove the lesson caused it."""
    good, bad = n; return 1 + .5 * (good - bad) / (good + bad + 2)


def outcome(p, recs):
    """Guess against verdict, by idea. Computed from the records each time, so nobody grades it by hand."""
    by = {r["id"]: r for r in recs}; ver = [by[to] for rel, to in p.get("links", []) if rel == "about"]; ids = {v["id"] for v in ver if v.get("case") == "wrong"}
    said = {r["id"] for r in recs if r["kind"] == "idea" and any(rel == "proven_by" and to in ids for rel, to in r.get("links", []))}
    told = {c["idea"]: c for c in p["guess"]["complaints"]}
    real = next((v["score"] for v in reversed(ver) if v.get("score") is not None), None)
    read = next((v["felt"] for v in reversed(ver) if v.get("felt") is not None), None) if real is None else None  # our reading of the reply, never passed on as the user's number
    return {"score": real, "read": read, "hit": sorted(said & set(told)), "surprise": sorted(said - set(told)), "false": sorted(set(told) - said)}


def surprises(recs, area=None):
    out = {}
    for p in recs:
        if p.get("status") == "revealed" and (not area or area in p["for"] or "all" in p["for"]):
            for i in outcome(p, recs)["surprise"]: out.setdefault(i, []).append(p)
    return out


def taught(recs):
    """{verdict id: the ideas, lessons and rules that rest on it}."""
    out = collections.defaultdict(list)
    for r in recs:
        for rel, to in r.get("links", []):
            if rel == "proven_by" and r["kind"] in settings.LESSONS and r["id"] not in out[to]: out[to].append(r["id"])
    return out


def cores(recs):
    """{id: what it taught} of the memories shown at every job. The user's own picks first; then, strongest first, the verdicts that were strong, unexpected and taught something.
    A strong moment without a lesson would take room at every job and change nothing. Worked out each time, so nothing is stored. recs: live records, with the guesses."""
    s, t = strengths(recs), taught(recs); own = [r["id"] for r in recs if r.get("core")]
    more = [r["id"] for r in recs if s.get(r["id"], 0) >= settings.CORE_FROM and r["id"] not in own and not r.get("not_core") and (r.get("lesson") or t[r["id"]])]
    return {i: t[i] for i in (own + sorted(more, key=lambda i: -s[i]))[:settings.MAX_CORE]}


def news(was, now):
    """What a save did to the core memories, for the agent to act on and pass on. was, now: the live records before and after it."""
    a, b, s, old, t = cores(was), cores(now), strengths(now), strengths(was), taught(now); out = []; gone = [i for i in a if i not in b]
    for r in now:
        i = r["id"]
        if i in b and i not in a and not r.get("core"):
            out.append(f"{i} is now a core memory, shown at every job" + (f" in place of {gone.pop()}" if gone else "") + f": strong, unexpected ({s[i]:.2f}) and it taught something. Tell the user in one line. If they don't want it: {settings.COMMAND} core {i} --off --said \"their words\"")
        if s.get(i, 0) >= settings.CORE_FROM > old.get(i, 0) and not r.get("not_core") and not r.get("lesson") and not t[i]:
            out.append(f"{i} was strong and unexpected ({s[i]:.2f}) but has taught nothing yet. Save the lesson behind it, linked to {i}, and it becomes a core memory by itself")
    return "\n".join(out)
