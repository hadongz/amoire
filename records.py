"""The rules about records: what is valid, what lookups may show, what may change. Works on plain lists; no disk, no printing."""
import collections, datetime, re, sys

import settings


def reach(r, name, recs, general=None, when=None, only_here=None):
    """Write down whether a lesson holds elsewhere. Raises when that was not thought through."""
    general, when, only_here = (str(x or "").strip() or None for x in (general, when, only_here))
    if bool(general) == bool(only_here) or bool(general) != bool(when): raise ValueError("not saved: " + settings.REACH.format("general", "when", "only_here"))
    own = {name, *(x["part"] for x in recs if x.get("part") and len(x["part"]) > 3)}
    named = [w for w in sorted(own) if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", f"{general} {when}", re.I)] if general else []
    if named or general and re.search(r"\b[eifrl]\d{3}\b", f"{general} {when}"): raise ValueError(f"not saved: general still speaks of this project ({', '.join(named) or 'a record id'}). Say it so that a stranger to it understands, or give only_here")
    for k in ("general", "when", "only_here"): r.pop(k, None)
    r.update({k: v for k, v in (("general", general), ("when", when), ("only_here", only_here)) if v})


def when(r):
    """Day and local time. Only the day for a record from before times were kept (2026-12-24), or one saved later than the day it is about."""
    t = datetime.datetime.fromisoformat(r["at"]).astimezone() if r.get("at") else None
    return f"{t:%Y-%m-%d %H:%M}" if t and t.date().isoformat() == r["date"] else r["date"]


def newest(recs):
    """Last first. Equal times, or none: the one saved later first."""
    return [r for _, r in sorted(enumerate(recs), key=lambda x: (x[1]["date"], x[1].get("at", ""), x[0]), reverse=True)]


def shown(recs):
    """What lookups may show. A sealed guess is never shown, nor a retired, rejected or replaced record."""
    recs = live(recs); gone = {to for r in recs for rel, to in r.get("links", []) if rel == "replaces"}
    return [r for r in recs if r.get("type") != "prediction" and r.get("status") != "rejected" and r["id"] not in gone]


def rewritten(old, recs):
    now = {r["id"]: r for r in recs}
    return [f"{r['id']}: a {r['type']} may not be altered or removed" for r in old if r.get("type") in ("verdict", "prediction")
            and any(now.get(r["id"], {}).get(f) != r.get(f) for f in ("said", "outcome", "what", "score", "guess"))]


def problems(recs, name=None):
    ids = [r.get("id") for r in recs]; have = set(ids); awake = {x.get("id"): x for x in live(recs)}; bad = [f"{i}: id used twice" for i, n in collections.Counter(ids).items() if n > 1]
    for r in recs:
        i, k = r.get("id"), r.get("kind")
        def need(ok, msg):
            if not ok: bad.append(f"{i}: {msg}")
        if r is recs[-1]: need(sum(bool(x.get("core")) for x in awake.values()) <= settings.MAX_CORE, f"over {settings.MAX_CORE} core memories: if everything is core, nothing is. Ask the user which one gives way (core ID --off)")
        need(k in settings.KINDS, f"kind must be one of {list(settings.KINDS)}")
        for f in ("tag", "what", "date"): need(r.get(f), f"no {f}")
        need(len(r.get("tag", "").split()) <= 8, "tag over 8 words")
        need(r.get("for") and (name not in settings.AREAS or set(r["for"]) <= set(settings.AREAS[name])), f"the area ('for') must be from {settings.AREAS.get(name)}")
        need(r.get("source") in settings.SOURCES, f"source must be one of {settings.SOURCES}")
        if k == "event":
            need(r.get("type") in settings.TYPES + ["prediction"], f"type must be one of {settings.TYPES}")
            if r.get("type") == "prediction":
                g = r.get("guess") or {}; cs = g.get("complaints"); num = lambda x, lo, hi: type(x) in (int, float) and lo <= x <= hi
                need(r.get("status") in ("sealed", "revealed") and r.get("part"), "a prediction needs a part and is sealed or revealed")
                need(isinstance(cs, list) and len(cs) <= 3 and all(isinstance(c, dict) and ("idea" not in c or str(c["idea"]).startswith("i") and c["idea"] in have) and c.get("what") and num(c.get("sure"), 1, 100) for c in cs),
                     "0 to 3 complaints, each with what and sure (1 to 100), and an idea only by its ID")
                ls = g.get("lessons") or []; need(isinstance(ls, list) and all(isinstance(x, dict) and x.get("id") and x.get("now") in settings.PROOF and x.get("where") for x in ls), "each lesson in a guess needs id, now and where")
            if r.get("type") == "verdict": need(r.get("said") and r.get("outcome") in settings.OUTCOMES, f"a verdict needs the user's words and an outcome {settings.OUTCOMES}")
            if r.get("type") == "fault": need(any(l[0] == "proven_by" for l in r.get("links", [])), "a fault needs a proven_by link")
        if k == "idea":
            need(r.get("ask"), "an idea needs a question to ask of the whole work")
            need(r.get("retired") or r.get("source") == "user" or len(cases(r, awake)) >= 2, "an idea needs two cases, or the user said it: one incident is not general")
        for f in ("score", "felt"): need(r.get(f) is None or type(r[f]) in (int, float) and 0 <= r[f] <= 10, f"{f} must be from 0 to 10")
        need(r.get("part") is None or isinstance(r["part"], str), "part must be text")
        need(r.get("case") in (None, "right", "wrong"), "case must be right or wrong")
        for x in r.get("corrects", []): need(x in have and x != i, f"corrects nothing: {x}")
        need(r.get("felt") is None or r.get("score") is None and r.get("felt_why"), "felt is our reading of a reply without a score, and needs felt_why: the words it rests on")
        need(not r.get("general") or r.get("when") and not r.get("only_here"), "general needs when, and excludes only_here")
        need(r.get("check") is None or k == "lesson" and isinstance(r["check"], str) and "?" in r["check"], "check is a yes/no question, and belongs to a lesson")
        if k == "trait": need(r.get("said") or len(set(r.get("seen", []))) >= 2, "a trait needs two verdicts it was seen in, or the user said it: one reaction is not a habit")
        if k == "rule": need(r.get("test") and r.get("status") in settings.STATUS, f"a rule needs a test and a status {settings.STATUS}")
        for rel, to in r.get("links", []):
            if rel in ("helps", "against"): need(k == "idea" and to.startswith("i"), f"'{rel}' joins two ideas")
            need(rel in settings.RELS, f"unknown link '{rel}'")
            if rel in ("misled_by", "helped_by"): need(k == "event" and to.split(":")[-1][0] in "ifrl", f"'{rel}' goes from an event to the idea, lesson, fact or rule that was followed")
            far = settings.FAR.fullmatch(to) and (rel in ("helped_by", "misled_by") or rel in settings.EVIDENCE and k in ("fact", "lesson") and to.split(":")[1][0] == "e")
            need(to in have or re.fullmatch(r"check:[a-z-]+", to) or far, f"link to nothing: {to}")
    return bad


def cases(r, by):
    """What taught this idea. A fault and the verdict that revealed it are one incident, so the fault is left out."""
    got = [to for rel, to in r.get("links", []) if rel == "proven_by" and to in by]
    return [c for c in got if not (by[c].get("type") == "fault" and any(rel == "proven_by" and to in got for rel, to in by[c].get("links", [])))]


def next_id(recs, kind):
    """The next free id of this kind. Ids are never used twice: retired records keep theirs."""
    letter = settings.KINDS[kind]; return f"{letter}{max([int(r['id'][1:]) for r in recs if r['id'][0] == letter], default=0) + 1:03d}"


def asked(rs, part, i):
    """Is i the user's verdict on a sample of this part, shown since the last guess on it? A verdict that answers a guess judged the whole."""
    mine = [r for r in live(rs) if r.get("part") == part]; told = [r for r in mine if r.get("type") == "prediction"]; last = max((int(r["id"][1:]) for r in told), default=0)
    return any(r["id"] == i and r.get("type") == "verdict" and r["outcome"] != "rejected" and int(i[1:]) > last and not any(["about", i] in p.get("links", []) for p in told) for r in mine)


def seal(rs, part, of, areas, guess):
    """Add a guess of the verdict, made before it. No lookup shows what it says until unseal()."""
    cs = guess.get("complaints") if isinstance(guess, dict) else None
    ideas = [r["id"] for r in live(rs) if r["kind"] == "idea"]
    if not ideas and isinstance(cs, list): cs = [{k: v for k, v in c.items() if k != "idea"} if isinstance(c, dict) else c for c in cs]; guess = {**guess, "complaints": cs}  # no idea to name yet: an id sent all the same is made up (27 refusals in 38 test jobs, and then the complaint was dropped)
    if not cs and ideas: raise ValueError(settings.CHECKED.format("name at least one complaint the user could have, under an idea"))
    for c in cs if isinstance(cs, list) else []:
        if ideas and isinstance(c, dict) and c.get("idea") not in ideas: raise ValueError(f"not saved: {c.get('idea') or 'a complaint without an idea'} is not an idea of this project. Use one of {', '.join(ideas)}")
        if isinstance(c, dict) and (c.get("now") not in settings.NOW or not str(c.get("checked") or "").strip()): raise ValueError(settings.CHECKED.format(f"'{c.get('what')}' was not checked"))
        if isinstance(c, dict) and c["now"] == "stays" and type(c.get("sure")) in (int, float) and c["sure"] >= settings.LIKELY and not asked(rs, part, c.get("asked")): raise ValueError(settings.ASK.format(c.get("what"), c["sure"]))
    if isinstance(guess, dict): guess = {k: v for k, v in guess.items() if k != "score"}  # older instructions still send one; it was no better than a fixed number (measured, 23 guesses)
    n = next_id(rs, "event")
    rs.append({"id": n, "kind": "event", "type": "prediction", "date": datetime.date.today().isoformat(), "part": part, "for": areas, "cues": ["prediction"],
               "tag": "guess made before the verdict", "what": of, "guess": guess, "status": "sealed", "source": "guess"}); return n


def unseal(rs, i, verdicts):
    """Open a guess with the verdicts that answer it."""
    by = {r["id"]: r for r in rs}; x = by.get(i)
    if not x: raise ValueError(f"no record {i}")
    if x.get("status") != "sealed": raise ValueError(f"{i} is not a sealed prediction")
    for v in verdicts:
        w = by.get(v)
        if not w: raise ValueError(f"no record {v}")
        if w.get("type") != "verdict" or w.get("part") != x["part"]: raise ValueError(f"{v} is not a verdict on {x['part']}")
        if int(v[1:]) < int(i[1:]): raise ValueError(f"{v} was saved before the guess: that is no prediction")
        x.setdefault("links", []).append(["about", v])
    x["status"] = "revealed"


def corrections(recs):
    """{old id: [the records that correct it]}. A correction that was itself replaced hands over to the newer record."""
    after = {to: r for r in recs if not r.get("retired") for rel, to in r.get("links", []) if rel == "replaces"}; out = {}
    for r in recs:
        for i in [] if r.get("retired") else r.get("corrects", []):
            x, been = r, set()
            while x["id"] in after and x["id"] not in been: been.add(x["id"]); x = after[x["id"]]
            if x["id"] != i and x not in out.setdefault(i, []): out[i].append(x)
    return {i: xs for i, xs in out.items() if xs}


def corrected(recs):
    """The same in words: {old id: "id title; id title"}."""
    return {i: "; ".join(f"{x['id']} {x['tag']}" for x in xs) for i, xs in corrections(recs).items()}


def live(recs):
    """What lookups see: retired records are hidden, with the links to them. They stay in the file, and `get` still opens them."""
    off = {r["id"] for r in recs if r.get("retired")}
    off |= {to for r in recs if r["id"] not in off for rel, to in r.get("links", []) if rel == "replaces" and to[0] in "flti"}  # an outdated fact, lesson, trait or idea. Not a rule: stats counts the rejected ones
    late = corrected(recs)
    if not off and not late: return recs
    return [{**r, **({"links": [l for l in r["links"] if l[1] not in off]} if r.get("links") else {}), **({"later": late[r["id"]]} if r.get("id") in late else {})} for r in recs if r.get("id") not in off]


def retire(rs, x, into, said):
    if x.get("retired"): sys.exit(f"{x['id']} is already retired")
    if x.get("type") == "prediction": sys.exit("a prediction stays: hiding our wrong guesses would flatter the score")
    if x.get("type") == "verdict" and not into: sys.exit("the user's words are only retired as a true duplicate: --into the one that stays")
    if into:
        if into is x or into.get("retired") or (into["kind"], into.get("type"), into.get("part")) != (x["kind"], x.get("type"), x.get("part")): sys.exit("--into needs a live record of the same kind, type and part")
        if x.get("score") is not None and into.get("score") is None: sys.exit(f"{x['id']} holds the score: keep that one")
        moved = [[r["id"], rel, into["id"]] for r in rs for rel, to in r.get("links", []) if to == x["id"] and r is not into] + [[into["id"], rel, to] for rel, to in x.get("links", []) if to != into["id"]]
        by = {r["id"]: r for r in rs}; x["moved"] = [m for m in moved if m[1:] not in by[m[0]].get("links", [])]; x["into"] = into["id"]
        for a, rel, to in x["moved"]: by[a].setdefault("links", []).append([rel, to])
    x["retired"] = f"{datetime.date.today()}: {said}"


def restore(rs, x, said):
    if not x.pop("retired", None): sys.exit(f"{x['id']} is not retired")
    by = {r["id"]: r for r in rs}
    for a, rel, to in x.pop("moved", []):
        if [rel, to] in by[a].get("links", []): by[a]["links"].remove([rel, to])
    x.pop("into", None); x.setdefault("decided", []).append(f"{datetime.date.today()} restored: {said}")


def veil(recs):
    """A sealed guess shows that it exists, not what it says: read early, it would sway the user or the work."""
    return [{k: v for k, v in r.items() if k != "guess"} if r.get("status") == "sealed" else r for r in recs]


def line(r):
    head = r.get("outcome") or r.get("status") or r.get("type") or r["source"]
    return f"{r['id']}  [{head}] {r['tag']}  ({', '.join([r['part']] if r.get('part') else []) or 'general'}; {', '.join(r.get('cues', []))})"
