"""What a verdict felt like, and what a lesson was worth. Strength decides what gets attention, results decide what gets trusted."""
import collections

import settings


def mark(r):
    """The user's own score, else our reading of their reply (felt). Kept apart in the record, so a reading never passes as their number."""
    return r["score"] if r.get("score") is not None else r.get("felt")


def strengths(recs):
    """{verdict id: 0 to 1}: how good or bad it was, times how unexpected. Expected is the sealed guess once revealed, else the average of the last scores."""
    guess = {to: p["guess"]["score"] for p in recs if p.get("type") == "prediction" and p.get("status") == "revealed" for rel, to in p.get("links", []) if rel == "about"}; past, out = [], {}
    for r in recs:
        if r.get("type") != "verdict" or mark(r) is None: continue
        want = guess.get(r["id"], sum(past[-settings.EXPECT:]) / len(past[-settings.EXPECT:]) if len(past) >= 3 else None)
        if want is not None: out[r["id"]] = abs(mark(r) - 5) / 5 * abs(mark(r) - want) / 10
        past.append(mark(r))
    return out


def results(recs):
    """{lesson id: (times it helped, times it misled)}, from the links the verdicts carry."""
    out = collections.defaultdict(lambda: [0, 0])
    for r in recs:
        for rel, to in {tuple(l) for l in r.get("links", [])}:  # one verdict counts once for a lesson, also if the link was given twice
            if rel in ("helped_by", "misled_by"): out[to][rel == "misled_by"] += 1
    return {i: tuple(n) for i, n in out.items()}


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
    old = [r["score"] for r in recs[:recs.index(p)] if r.get("type") in ("verdict", "score") and r.get("score") is not None and set(r["for"]) & {*p["for"], "all"}]
    return {"score": real, "read": read, "last": old[-1] if old else None, "hit": sorted(said & set(told)), "surprise": sorted(said - set(told)), "false": sorted(set(told) - said)}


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
