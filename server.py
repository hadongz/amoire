#!/usr/bin/env python3
"""amoire's memory as an MCP server on stdin/stdout, for every project and every app that can call MCP tools.

  server.py                 started by any agent app in the project's folder. The app says its own name when it connects; --client NAME overrules it
  server.py --hide-said     leaves out the user's literal words, for an app whose model is another company's

The project is found by its name, see settings.project. What the apps are told: tools.py. The general steps sent along: skills/. The rules are in records.py, the graph in store.py.
What only the user decides (rules, tidying up) is in the command: memory.py --help
"""
import contextlib, copy, datetime, io, json, os, re, sys, time
from argparse import Namespace
from pathlib import Path

import lookup, records, report, settings, store, tools, worth

VERSION = "0.0.0"  # a placeholder, no need to bump it: the release workflow puts the real number in the build, and pyproject.toml reads it from here
SHARED = settings.SHARED
MAX_LESSONS, MAX_EVENTS, MAX_SHARED, MAX_TRAITS, MAX_FAR = 3, 5, 4, 5, 2  # placeholders to tune
MAX_FULL, MAX_TITLES = 2, 10  # past events for a job: the best in full, the next as titles for the agent to open. Of the first 2 in 32 real searches 29 were right on the point and 22 useless, of the next 3 16 and 50.
# One fresh agent, given 10 titles more, opened 22 of the 29 right ones and 2 of the 119 known to be useless (measured, one run; whether a working agent opens them at all is still to be seen)
MAX_CASES = 2                           # past cases that went wrong, and right, per idea in feedback. With all of them the reply was up to 10,000 characters (measured)
STEPS_AGAIN = 3600  # guess, seconds: then the steps are sent in full again, because a long conversation may have been shortened
LOOK = 8                              # lessons are found through this many of the best matching events (tests/recall_check.py)
RUN = 5                         # this many of the user's words in a row count as a quote
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")

SKILLS = {p.stem: p.read_text(encoding="utf-8").strip() for p in (settings.HERE / "skills").glob("*.md")}  # general steps that come with a reply: reason before you act
STEPS = "Reason before you act: the steps from the first reply of this session still hold. If you don't have them, full: true brings them."
MARKS = ("helped", "misled", "not_followed", "did_not_fit")  # where a verdict puts the lessons recall showed
HIDDEN = "[holds the user's own words, not shown in this app]"
OUTSIDE = "this session was opened outside a project"
ID = re.compile(r"(?:[\w.-]+:)?[eifrlt]\d{3,}")


def visible(name): return records.shown(store.load(name))


def search(name, rs, about):
    """Best first; without words the newest first."""
    by = {r["id"]: r for r in rs}
    return [by[h["id"]] for h in lookup.search(name, about, by)] if re.search(r"\w", about) else rs[::-1]


def pick(name, rs, about, raw=None):
    """(lessons, events, why). An event tells what happened; the lesson it taught is one link away and rarely uses the
    same words. So the best events vote for the lessons they are linked to, and a lesson that matches by itself gets a smaller vote.
    Of two equal ones, the one from the stronger moment comes first. What a lesson did before doesn't move it: switched off by the user, for with it, without it and upside down the replies were as good (measured).
    An event that shares only common words is not shown, and none takes its place: the next one is no better."""
    ids = {r["id"]: r for r in rs}
    if not re.search(r"\w", about):
        new = rs[::-1]; return [r for r in new if r["kind"] in settings.LESSONS][:MAX_LESSONS], [r for r in new if r["kind"] not in settings.LESSONS][:MAX_EVENTS], {}
    hits = lookup.search(name, about, ids); events, direct = [h for h in hits if h["group"] != "lesson"], [h for h in hits if h["group"] == "lesson"]
    votes, why = {}, {}
    for place, e in enumerate(events[:LOOK]):
        for i in sorted(e["near"]): votes[i] = votes.get(i, 0) + 1 / (place + 2); why.setdefault(i, []).append(e["id"])
    for place, h in enumerate(direct[:MAX_LESSONS]): votes[h["id"]] = votes.get(h["id"], 0) + .15 / (place + 1)
    strong = worth.strengths(raw or rs); rank = lambda i: (votes[i], max((strong.get(to, 0) for _, to in ids[i].get("links") or []), default=0))
    return [ids[i] for i in sorted(votes, key=rank, reverse=True)[:MAX_LESSONS]], [ids[e["id"]] for e in events[:MAX_FULL + MAX_TITLES] if not e["weak"]], why


def grams(s):
    w = re.findall(r"\w+", str(s or "").lower())
    return {tuple(w[i:i + RUN]) for i in range(len(w) - RUN + 1)}


def quoted(o, every):
    """The user's words in runs of RUN, if this app may not see them; else None."""
    return set().union(*(grams(r.get("said")) for rs in every.values() for r in rs)) if o["hide"] else None


def muted(recs, quotes):
    """The records a report gets: for an app that may not see the user's words, without the fields that hold them."""
    if quotes is None: return recs
    return [{k: "yes" if k in ("core", "retired") else v for k, v in r.items() if k not in ("said", "felt_why", "decided")} for r in recs]


def printed(quotes, f, *a):
    """What a report prints, as text. A line that repeats the user's words elsewhere is left out too."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out): f(*a)
    return "\n".join(l if quotes is None or not grams(l) & quotes else l.split(" ")[0] + " " + HIDDEN for l in out.getvalue().splitlines())


def title(r, quotes, where=""):
    """The first line of a record; alone, it is what an agent chooses by."""
    return f"{where}{r.get('id')} {r.get('type') or r.get('kind')} {records.when(r)}" + (f" [{r['tag'] if quotes is None or not grams(r['tag']) & quotes else HIDDEN}]" if r.get("tag") else "")


def show(r, quotes, won=None, where="", taught=()):
    """quotes: None shows the user's words; a set of word runs hides them, also where another field repeats them. taught: for a core memory, the lessons it led to."""
    safe = lambda s: s if quotes is None or not grams(s) & quotes else HIDDEN
    lines = [title(r, quotes, where), "  " + safe(str(r.get("what", "")))]
    for k, label in (("lesson", "lesson"), ("ask", "ask yourself"), ("check", "check the finished work")):
        if r.get(k): lines.append(f"  {label}: {safe(str(r[k]))}")
    if taught: lines.append("  taught: " + safe("; ".join(f"{x['id']} {x['tag']}" for x in taught)))
    if r.get("status") == "waiting": lines.append("  status: only proposed, the user has not approved it")
    if won and r["id"] in won: lines.append("  results so far: helped {}, misled {}".format(*won[r["id"]]))
    if worth.mark(r) is not None: lines.append(f"  the user gave it {r['score']:g}/10" if r.get("score") is not None else f"  no score given; read from their reply as about {r['felt']:g}/10")
    if r.get("later"): lines.append("  corrected since by: " + safe(r["later"]) + " (if it isn't shown here, open it before you rely on this)")
    if r.get("said"): lines.append("  user said: " + (str(r["said"]) if quotes is None else "[not shown in this app]"))
    return "\n".join(lines)


def far(p, r, quotes, won):
    """A lesson of another project: only its general wording, never the project's own story."""
    text = f"{r['general']}\n  holds when: {r['when']}"; n = won.get(f"{p}:{r['id']}")
    return f"{p}:{r['id']} {r['kind']}\n  " + (text if quotes is None or not grams(text) & quotes else HIDDEN) + ("\n  results so far: helped {}, misled {}".format(*n) if n else "")


def newest_last(rs, recs):
    """Each corrected record, then the whole record that corrects it, unless that one is long: then its title has to do. With both in view agents still used the old value in 73% of the failures on changed facts; put in order of time, success rose from 0.59 to 0.88 (arXiv 2609.05441)."""
    late, by, out = records.corrections(recs), {r["id"]: r for r in records.shown(recs)}, []
    for r in rs:
        for x in [r, *(by[x["id"]] for x in late.get(r["id"], []) if x["id"] in by and len(x["what"]) <= settings.SHORT)]: out = [y for y in out if y["id"] != x["id"]] + [x]
    return out


def recall(o, args):
    name = settings.clean(args["project"]) if args.get("project") else o["project"]; about = str(args.get("about") or "")
    every = store.load_all(); raw = every.get(name, []) if name != SHARED else []; mine, shared = records.shown(raw), records.shown(every.get(SHARED, []))
    all_won = worth.won(every); of = lambda p: {i.split(":", 1)[1]: n for i, n in all_won.items() if i.startswith(f"{p}:")}; won, swon = of(name), of(SHARED)
    quotes = quoted(o, every); here = name == o["project"]; words = [w for w in re.split(r"[\s,]+", about) if w]
    if args.get("full"): return full(name, args, quotes, shared, every, all_won) + ("\n\n" + SKILLS["job"] if here else "")
    if words and all(ID.fullmatch(w) for w in words): return opened(name, words, every, quotes, o if here else {})
    lessons, events, why = pick(name, mine, about, raw); skipped = worth.ignored(raw); b = [r for r in search(SHARED, shared, about) if r["kind"] != "trait"]; core = []
    for p, rs, w, fit in ((name, mine, won, events[:MAX_EVENTS]), (SHARED, shared, swon, b[:MAX_SHARED])):
        # The user's own picks at every job, those amoire chose only when they fit it: shown always, one of them was useful in 1 of 10 real searches (measured)
        by = {r["id"]: r for r in rs}; core += [(by[i], w, "" if rs is mine else "shared:", [by[x] for x in t if x in by]) for i, t in worth.cores(records.live(every.get(p, []))).items() if i in by and (by[i].get("core") or not words or by[i] in fit)]
    events, rest = (events[:MAX_FULL], events[MAX_FULL:]) if words else (events, [])
    fixed = {(w, r["id"]) for r, _, w, _ in core}; fresh = lambda rs, w="": [r for r in rs if (w, r["id"]) not in fixed]
    told = newest_last([r for r, _, w, _ in core if not w], raw); lessons = fresh(lessons); events = newest_last(fresh(told) + [r for r in fresh(events) if r not in told], raw)  # what corrects a core memory comes with the events
    more = newest_last(lessons, raw); lessons = [r for r in more if r["kind"] in settings.LESSONS]; events += [r for r in more if r not in lessons and r not in events]; events, b = [r for r in fresh(events) if r not in lessons], newest_last(fresh(b[:MAX_SHARED], "shared:"), every.get(SHARED, [])); rest = [r for r in fresh(rest) if r not in events]
    out = [f"Project: {name or 'none (opened outside a project)'}, {len(mine)} records; shared by all projects: {len(shared)}."]
    if core: out += ["\nCore memories, from the moments that taught most:"] + [show(r, quotes, *x) for r, *x in core]
    if lessons: out += ["\nLessons for this job. They are advice:"] + [show(r, quotes, won) + (f"\n  not followed in {', '.join(skipped[r['id']])}, and the work went wrong on exactly this" if r["id"] in skipped else "") + (f"\n  learned from: {', '.join(why[r['id']])}" if r["id"] in why else "") for r in lessons]
    if events: out += ["\nWhat happened before, best match first:"] + [show(r, quotes) for r in events]
    if rest: out += ["\nMore of what happened, only the titles:"] + [title(r, quotes) for r in rest]
    if b: out += ["\nShared:"] + [show(r, quotes, swon, "shared:") for r in b]
    more = lookup.elsewhere(name, about, every)[:MAX_FAR]
    if more: out += ["\nFrom other projects. Compare \"holds when\" with your job: if it fits, use it; if not, ignore it:"] + [far(p, r, quotes, all_won) for p, r in more]
    if not lessons and not events and not rest and not b and not core and not more: out.append("Nothing matches. That means no lesson is saved about it, not that there is no risk." if mine or shared else "Nothing is saved yet.")
    if args.get("project") and not mine:
        out.append("Projects with records: " + (", ".join(n for n in store.names() if n != SHARED) or "none"))
    if here and words:
        now = [r["id"] for r in lessons] + [f"{p}:{r['id']}" for p, r in more]; o.setdefault("shown", {}).update(dict.fromkeys(now))
        long = time.monotonic() - o.get("steps", -STEPS_AGAIN) >= STEPS_AGAIN
        if long: o["steps"] = time.monotonic()
        if rest: o.setdefault("titles", set()).update(r["id"] for r in rest); out.append("\nChoose now: which of the titles above fit this job? Open them, several at once, by calling recall with their ids as about. If none fits, say so.")
        out.append("\n" + (SKILLS["job"] if long else STEPS) + (f"\nguess and, once the user has judged, remember ask what became of each lesson: {', '.join(now)}" if now else ""))
    return "\n".join(out)


def opened(name, ids, every, quotes, o):
    """Whole records by id: a reply often only names them. o counts how many of the titles recall listed were opened, so that nobody has to say so."""
    out = []; o.setdefault("opened", set()).update(i.removeprefix(f"{name}:") for i in ids if i.removeprefix(f"{name}:") in o.get("titles", ()))
    for i in ids:
        p, _, n = i.rpartition(":"); p = p or name; rs = muted(records.veil(every.get(p, [])), quotes) if p in (name, SHARED) else []
        hit = next((r for r in rs if r["id"] == n), None)
        out.append(printed(quotes, report.show, hit, rs) if hit else f"no record {i}" + ("" if p in (name, SHARED) else f" here. To look into another project: project: {p}, about: {n}"))
    return "\n".join(out)


def full(name, args, quotes, shared, every, won):
    area, known = args.get("area") or None, settings.AREAS.get(name)
    if known and area not in known: raise ValueError(f"full needs area in {name}: " + ", ".join(known))
    text = printed(quotes, report.brief, muted(records.veil(records.live(every.get(name, []))), quotes), Namespace(area=area, part=args.get("part")))
    text += "\n\nTo open a record, call recall with its id as about. Three lookups at most."
    more = [far(p, r, quotes, won) for p, rs in every.items() if p not in (name, SHARED) for r in records.shown(rs) if r.get("general")]
    return (text + ("\n\n## Shared by all projects\n" + "\n".join(show(r, quotes, None, "shared:") for r in shared) if shared else "")
            + ("\n\n## From other projects: use one only if \"holds when\" fits your job\n" + "\n".join(more) if more else ""))


def feedback(o, args):
    """From the user's words to the ideas behind them and the closest cases, then the steps: the cause first, then the fix."""
    name, said, area = o["project"], str(args.get("said") or "").strip(), args.get("area") or None; known = settings.AREAS.get(name)
    if not said: raise ValueError("said is empty: give the user's words")
    if not name: raise ValueError(OUTSIDE)
    if known and area and area not in known: raise ValueError(f"area must be one of {', '.join(known)}")
    every = store.load_all(); quotes = quoted(o, every); recs = muted(records.veil(records.live(every.get(name, []))), quotes)
    ideas = printed(quotes, report.ideas, recs, area, MAX_CASES, True); cases = [r for r in lookup.find(name, recs, said) if r["kind"] == "event"][:MAX_EVENTS]
    out = ["General ideas of this project, each with the question to ask of the whole work:", ideas or "There are no general ideas here yet. When two verdicts show the same kind of fault, save one with remember (kind idea).",
           "\nPast cases that share words with this. That alone proves nothing: compare what failed, not the part or the object:", *([printed(quotes, print, records.line(r)) for r in cases] or ["none"])]
    more = [x for x in lookup.elsewhere(name, said, every) if x[1]["kind"] == "idea"][:MAX_FAR]
    if more: out += ["\nIdeas from other projects. Use one only if \"holds when\" fits:"] + [far(p, r, quotes, worth.won(every)) for p, r in more]
    traits = [r for r in records.shown(every.get(SHARED, [])) if r["kind"] == "trait"][-MAX_TRAITS:]
    if traits: out += ["\nHow this user tends to react. Use it to read what they said; their words now come first:"] + [show(r, quotes) for r in traits]
    return "\n".join(out + ["", SKILLS["feedback"]])


def proven(o, name, given):
    """What became of each lesson recall showed, before the user sees the work. Agents repeat a rule and then break it (arXiv 2606.13174), so this wants the place that shows it.
    A quote is looked up in the file: that is no proof that the lesson was followed well, only that the place was not made up."""
    out = []
    for x in given if isinstance(given, list) else []:
        x = {k: str(x.get(k) or "").strip() for k in ("id", "now", "where", "file", "quote")} if isinstance(x, dict) else {}; i = x["id"] = x.get("id", "").removeprefix(f"{name}:")
        if x.get("now") not in settings.PROOF or not x.get("where"): raise ValueError(settings.PROVE.format(f"{i or 'a lesson'} has no now or no where"))
        if x["quote"] and not x["file"]: raise ValueError(f"not saved: {i} has a quote but no file to find it in")
        if x["file"]:
            p = Path(o.get("folder") or os.getcwd()) / Path(x["file"]).expanduser(); flat = lambda s: " ".join(s.split())
            if not p.is_file(): raise ValueError(f"not saved: {i} names {x['file']}, and there is no such file. Look at the work again")
            if x["quote"] and (len(flat(x["quote"])) < settings.QUOTE or flat(x["quote"]) not in flat(p.read_text(encoding="utf-8", errors="ignore"))): raise ValueError(f"not saved: the quote for {i} is not in {x['file']}, or shorter than {settings.QUOTE} letters. Copy it from the work as it is now")
        out.append({k: v for k, v in x.items() if v})
    real(name, [x["id"] for x in out]); left = [i for i in o.get("shown", {}) if i not in {x["id"] for x in out}]
    if left: raise ValueError(settings.PROVE.format(f"recall showed lessons this leaves out: {', '.join(left)}"))
    return out


def guess(o, args):
    name = o["project"]; areas = split(args.get("area"))
    if not name: raise ValueError(OUTSIDE)
    g = {"complaints": args.get("complaints") or []}; lessons = proven(o, name, args.get("lessons"))
    if lessons: g["lessons"] = lessons
    if args.get("why"): g["why"] = args["why"]
    i = saved(name, lambda rs: records.seal(rs, args.get("part"), args.get("of"), areas, g))
    stays = [c["what"] for c in g["complaints"] if c["now"] == "stays"] + [f"{x['id']} fits but was not applied: {x['where']}" for x in lessons if x["now"] == "not applied"]
    return f"{i} is sealed." + (f" With the work, tell the user these known weak spots and why they stay: {'; '.join(stays)}." if stays else "") + f" Of the guess, tell them only that it is saved. When they have judged this part, give remember guess: {i}"


def split(area): return [a.strip() for a in str(area or "all").split(",") if a.strip()]


def saved(name, f):
    """store.change for an app: a refusal is an answer, not the end of the server."""
    try: return store.change(name, f)
    except SystemExit as e: raise ValueError(str(e))


def real(name, ids):
    """Raises unless each id is a record, here or as project:id."""
    every = store.load_all() if ids else {}
    for i in ids:
        p, _, n = i.rpartition(":")
        if not (ID if not p else settings.FAR).fullmatch(i) or not any(x["id"] == n for x in every.get(p or name, [])): raise ValueError(f"no record {i}")


def accounted(o, name, told):
    """Refuses a verdict that leaves out a lesson recall showed. Without this nobody says which lessons work: the next agent sees their results, and stats counts them."""
    named = [i for x in told.values() for i in x]
    if len(named) != len(set(named)): raise ValueError(f"not saved: a lesson stands under more than one of {', '.join(MARKS)}")
    real(name, named)
    left = [i for i in o.get("shown", {}) if i not in named] if name == o["project"] else []
    if left: raise ValueError(f"not saved: recall showed lessons this verdict does not account for: {', '.join(left)}. Send it again with each one under helped (followed, and the result bears it out), misled (followed, and it made things worse), not_followed (it fitted, but the work was done without it) or did_not_fit")


def remember(o, args):
    kind, what, said = args.get("kind"), str(args.get("what") or "").strip(), str(args.get("said") or "").strip(); given = lambda *ks: any(args.get(k) not in (None, [], "") for k in ks)
    name = SHARED if args.get("shared") is True or kind == "trait" else o["project"]; score, felt = args.get("score"), args.get("felt")
    if kind not in tools.KINDS: raise ValueError("kind must be one of " + ", ".join(tools.KINDS))
    if not what: raise ValueError("what is empty")
    if kind == "verdict" and not said: raise ValueError("a verdict needs the user's exact words in said")
    if kind == "verdict":  # all that is missing in one reply, so that one more try is enough
        miss = [settings.NO_MARK.format("score", "felt", "felt_why")] * (score is None and felt is None and not args.get("felt_why")) + [settings.NAMED.format("gist", "part")] * (not all(str(args.get(k) or "").strip() for k in ("gist", "part")))
        if miss: raise ValueError("not saved: " + ". Also: ".join(miss))
    if kind != "verdict" and given("score", "felt", *MARKS, "case", "gist", "guess"): raise ValueError(f"score, felt, {', '.join(MARKS)}, case, gist and guess belong to a verdict")
    if kind != "idea" and given("ask"): raise ValueError("ask belongs to an idea")
    if given("unused"): raise ValueError("not saved: unused is now two: not_followed, for a lesson that fitted, and did_not_fit")
    if (kind == "lesson") != given("check") or kind == "lesson" and "?" not in str(args["check"]): raise ValueError(settings.CHECK.format("check") if kind == "lesson" else "check belongs to a lesson; an idea has ask")
    seen = list(dict.fromkeys(map(str, args.get("seen") or []))) if kind == "trait" else []
    for s in seen: lookup.verdict(s)
    if not name: raise ValueError(OUTSIDE + ". Use shared: true if it is about the user in general")
    title = " ".join((str(args.get("title") or "") or what).split()[:8]); sealed = args.get("guess") or None
    ids = lambda k: list(dict.fromkeys(str(i).removeprefix(f"{name}:") for i in ([args[k]] if isinstance(args.get(k), str) else args.get(k) or []))); links, told = ids("links"), {k: ids(k) for k in MARKS}; old = {k: ids(k) for k in ("replaces", "corrects", "still_true")}; reps = old["replaces"]
    r = {"id": None, "kind": "event" if kind == "verdict" else kind, "type": "verdict" if kind == "verdict" else None, "date": datetime.date.today().isoformat(), "part": args.get("part"),
         "for": split(args.get("area")), "tag": title, "what": what, "ask": args.get("ask"), "check": args.get("check"), "gist": args.get("gist"), "case": args.get("case"), "said": said or None, "outcome": (args.get("outcome") or "open") if kind == "verdict" else None,
         "score": score, "felt": felt if score is None else None, "felt_why": args.get("felt_why") if kind == "verdict" and score is None else None, "seen": seen, "not_followed": told["not_followed"], "did_not_fit": told["did_not_fit"], "corrects": old["corrects"],
         "source": "user" if said else "ours", "via": o["client"], "links": []}
    if kind in ("lesson", "idea") and name != SHARED: records.reach(r, name, store.load(name), args.get("general"), args.get("when"), args.get("only_here"))
    elif given("general", "when", "only_here"): raise ValueError("general, when and only_here belong to a lesson or idea of a project")
    for i in links:
        if ":" in i:
            if kind not in ("fact", "lesson"): raise ValueError(f"{i} is in another project: only a fact or lesson can rest on it; a verdict names what it followed there in helped or misled")
            lookup.verdict(i)
    if kind == "verdict":
        accounted(o, name, told)
        if name == o["project"] and o.get("titles"): r |= {"titles": len(o["titles"]), "opened": len(o.get("opened", ()))}
    if kind != "verdict" or any(old.values()): every = store.load_all(); quotes = quoted(o, every); lookup.settled(name, r, links, every, old, lambda x: show(x, quotes))
    taught, was = [], []
    def save(rs):
        was[:] = copy.deepcopy(records.live(rs)); by = {x["id"]: x for x in rs}
        for i in links:
            if i not in by and ":" not in i: raise ValueError(f"no record {i} in {name}")
        for i in (i for x in told.values() for i in x):
            if ":" not in i and i not in by: raise ValueError(f"no record {i} in {name}; one from elsewhere is written project:id")
        if kind == "verdict" and not r["case"] and any(by[i]["kind"] == "idea" for i in links): raise ValueError("not saved: give case, right or wrong: how did the work do on the idea this is linked to?")
        r["id"] = records.next_id(rs, r["kind"])
        for i in links:
            if kind == "verdict" and by[i]["kind"] in ("idea", "lesson"): by[i].setdefault("links", []).append(["proven_by", r["id"]]); taught.append(i)
            else: r["links"].append(["proven_by" if kind in ("lesson", "idea") else "about", i])
        r["links"] += [["replaces", i] for i in reps]
        r["links"] += [[k + "_by", i] for k in ("helped", "misled") for i in told[k]]
        rs.append({k: v for k, v in r.items() if v not in (None, [])})
        if sealed: records.unseal(rs, sealed, [r["id"]])
    saved(name, save)
    if kind == "verdict" and name == o["project"]: [o.pop(k, None) for k in ("shown", "titles", "opened")]
    now = records.live(store.load(name)); out = f"saved {r['id']} in {name}" + (f"; {', '.join(reps)} {'is' if len(reps) == 1 else 'are'} kept but no longer shown: say so to the user in a few words" if reps else "") + (f"; {', '.join(old['corrects'])} now show{'s' if len(old['corrects']) == 1 else ''} this as a correction" if old["corrects"] else "") + (f"; it now also supports {', '.join(taught)}" if taught else "")
    if kind == "verdict" and not taught and r["outcome"] not in ("approved", "liked") and any(x["kind"] == "idea" for x in now): out += ". It is under no general idea yet: feedback shows them"
    if sealed: quotes = quoted(o, store.load_all()); out += "\n" + printed(quotes, report.reveal, next(x for x in now if x["id"] == sealed), muted(now, quotes))
    if r["case"] == "wrong":  # what the verdict itself says about the lessons it accounts for
        against = lambda *ks: ", ".join(i for k in ks for i in told[k] if i in taught); left = against("not_followed", "did_not_fit")
        if left: out += f"\nShown for this job, not followed, and the work went wrong on exactly that: {left}. In the next version follow it, and check the whole work for it before you show it"
        if against("helped"): out += f"\nNot counted as a help, because this verdict says the work went wrong on it: {against('helped')}"
    old = lookup.ended(r, records.shown(now)) if kind == "verdict" else []
    if old: quotes = quoted(o, store.load_all()); out += "\n" + settings.ENDED.format("replaces", "corrects") + "\n" + "\n".join(printed(quotes, print, f"{x['id']} {x['tag']}: {x['what']}") for x in old)
    core = worth.news(was, now); return out + ("\n" + core if core else "")


def session(client, hide):
    """What one connection knows: the app, its project, and (in shown) the lessons recall gave it that no verdict has accounted for yet."""
    folder = (os.environ.get("CLAUDE_PROJECT_DIR") if client == "claude-code" else None) or os.getcwd()  # another app may inherit that variable from a Claude session
    return {"client": client or "unknown", "named": bool(client), "hide": hide, "project": settings.project(folder), "folder": folder}


def answer(o, m):
    """The reply to one message, or None for a notification."""
    if "id" not in m: return None
    ok = lambda r: {"jsonrpc": "2.0", "id": m["id"], "result": r}
    method, p = m.get("method"), m.get("params") or {}
    if method == "initialize":
        v = p.get("protocolVersion"); app = settings.clean(str((p.get("clientInfo") or {}).get("name") or ""))
        if app and not o.get("named", True): o.update(session(app, o["hide"]))
        return ok({"protocolVersion": v if v in VERSIONS else VERSIONS[0], "capabilities": {"tools": {}}, "serverInfo": {"name": "amoire", "version": VERSION}, "instructions": tools.INSTRUCTIONS})
    if method == "ping": return ok({})
    if method == "tools/list": return ok({"tools": tools.TOOLS})
    if method == "tools/call":
        f = {"recall": recall, "feedback": feedback, "guess": guess, "remember": remember}.get(p.get("name"))
        if not f: return {"jsonrpc": "2.0", "id": m["id"], "error": {"code": -32602, "message": f"no tool {p.get('name')}"}}
        try: return ok({"content": [{"type": "text", "text": f(o, p.get("arguments") or {})}]})
        except (Exception, SystemExit) as e: return ok({"content": [{"type": "text", "text": str(e) or repr(e)}], "isError": True})
    return {"jsonrpc": "2.0", "id": m["id"], "error": {"code": -32601, "message": f"unknown method {method}"}}


def main():
    a = sys.argv[1:]; o = session(a[a.index("--client") + 1] if "--client" in a else None, "--hide-said" in a)
    for line in sys.stdin:
        if not line.strip(): continue
        try: m = json.loads(line)
        except ValueError: r = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "not JSON"}}
        else: r = answer(o, m) if isinstance(m, dict) else {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "not a request"}}
        if r: print(json.dumps(r, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    settings.own_python()
    try: main()
    except (BrokenPipeError, KeyboardInterrupt): os._exit(0)  # the app has closed
