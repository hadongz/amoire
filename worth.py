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


def outcome(p, recs):
    """Guess against verdict, by idea. Computed from the records each time, so nobody grades it by hand."""
    by = {r["id"]: r for r in recs}; ver = [by[to] for rel, to in p.get("links", []) if rel == "about"]; ids = {v["id"] for v in ver if v.get("case") == "wrong"}
    said = {r["id"] for r in recs if r["kind"] == "idea" and any(rel == "proven_by" and to in ids for rel, to in r.get("links", []))}
    told = {c["idea"]: c for c in p["guess"]["complaints"] if c.get("idea")}; loose = any(not c.get("idea") for c in p["guess"]["complaints"])  # made when there were no ideas: whether it foresaw one can't be told by id
    real = next((v["score"] for v in reversed(ver) if v.get("score") is not None), None)
    read = next((v["felt"] for v in reversed(ver) if v.get("felt") is not None), None) if real is None else None  # our reading of the reply, never passed on as the user's number
    return {"score": real, "read": read, "hit": sorted(said & set(told)), "surprise": [] if loose else sorted(said - set(told)), "false": sorted(set(told) - said)}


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


def returned(recs):
    """{lesson or idea id: the verdicts, the last one of each piece of work, that went wrong on it after it was saved}: it was known, and the user had to say it again."""
    at = {r["id"]: n for n, r in enumerate(recs)}; part = {r["id"]: r.get("part") or r["id"] for r in recs}; out = collections.defaultdict(dict)
    for v, i in sorted((x for x in wrong(recs) if x[1] in at and at[x[1]] < at[x[0]]), key=lambda x: at[x[0]]): out[i].pop(part[v], None); out[i][part[v]] = v
    return {i: list(vs.values()) for i, vs in out.items()}


def cores(recs):
    """{id: what it taught} of the core memories. The user's own picks first, shown at every job; then, strongest first, the verdicts that were strong, unexpected and taught something;
    then the last verdict of each complaint that came back in RETURNS pieces of work. By strength alone those would never count, because what keeps happening is not unexpected.
    The others show only at a job they fit. A strong moment without a lesson would take room and change nothing. Worked out each time, so nothing is stored. recs: live records, with the guesses."""
    s, t = strengths(recs), taught(recs); own = [r["id"] for r in recs if r.get("core")]
    more = [r["id"] for r in recs if s.get(r["id"], 0) >= settings.CORE_FROM and r["id"] not in own and not r.get("not_core") and (r.get("lesson") or t[r["id"]])]
    more = own + sorted(more, key=lambda i: -s[i]); off = {r["id"] for r in recs if r.get("not_core")}
    more += [vs[-1] for vs in sorted(returned(recs).values(), key=len, reverse=True) if len(vs) >= settings.RETURNS and vs[-1] not in off]
    return {i: t[i] for i in list(dict.fromkeys(more))[:settings.MAX_CORE]}


def news(was, now):
    """What a save did to the core memories, for the agent to act on and pass on. was, now: the live records before and after it."""
    a, b, s, old, t = cores(was), cores(now), strengths(now), strengths(was), taught(now); out = []; again = {vs[-1]: (l, len(vs)) for l, vs in returned(now).items() if len(vs) >= settings.RETURNS}; gone = [i for i in a if i not in b]
    for r in now:
        i = r["id"]
        if i in b and i not in a and not r.get("core"):
            out.append(f"{i} is now a core memory, shown at the jobs it fits" + (f" in place of {gone.pop()}" if gone else "") + ": " + (f"strong, unexpected ({s[i]:.2f}) and it taught something" if s.get(i, 0) >= settings.CORE_FROM else "the user has now said this in {1} pieces of work after {0} was saved".format(*again[i])) + f". Tell the user in one line. If they don't want it: {settings.COMMAND} core {i} --off --said \"their words\"")
        if s.get(i, 0) >= settings.CORE_FROM > old.get(i, 0) and not r.get("not_core") and not r.get("lesson") and not t[i]:
            out.append(f"{i} was strong and unexpected ({s[i]:.2f}) but has taught nothing yet. Save the lesson behind it, linked to {i}, and it becomes a core memory by itself")
    return "\n".join(out)
