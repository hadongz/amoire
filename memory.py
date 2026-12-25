"""amoire's memory: general ideas, each with the incidents that taught it, not pages of text. A graph in Relate (data/graph),
the same for every agent app (server.py, over MCP) and this command.

The project is the git repository you are in, or --project NAME before the command. --project shared: true of the user everywhere.
A part is one piece of the work: a feature, a page, a chapter. An area is a side of it: design, code, tests.

Agents with MCP have recall, feedback, guess and remember, and need no shell. This command does the same and more.

The user gave feedback? Start here, before touching the work:
  memory.py feedback "their words" [--for design]     the general ideas with their question, and the closest past cases
  memory.py add event --type verdict ... --idea i003  saves it under that idea (repeat --idea; "none" only for plain approval)

Look something up (tags first, then open only what fits; three lookups per job at most):
  memory.py brief --for design [--part checkout]     starter set for a job: rules and facts in full, events as tags
  memory.py tags  [--cue C]... [--for A] [--kind K] [--type T] [--part V]     one line per record
  memory.py list  [--oldest] [--all] [--limit N] [--for A] [--kind K] [--type T] [--part V]     with day and time, newest first; 20 unless --limit (0: no limit); --all: every project
  memory.py said  --for design                        every verdict for that area in the user's exact words, nothing summarised
  memory.py find  "words"                             full-text search, one line per record
  memory.py get   ID...                               whole records, plus everything linked to or from them
Write:
  memory.py add event   --type verdict|fault|review|test|score --tag T --what W [--said "exact words"] [--outcome O] ...
  memory.py add fact    --tag T --what W --source user|limit|paper|measured|ours|guess ...
  memory.py add rule    --tag T --what W --source S --test "proven wrong if ..." [--where file]
  memory.py chain ID                                  from one idea to the ideas it touches, two steps, with their questions
  memory.py add lesson  --tag T --what W --check "yes/no question about the finished work that shows it was followed?" [--link proven_by=ID]     what to do differently, learned from one case; an idea needs two
  memory.py question ID "yes/no question?"            gives an older lesson its check, or a better one
  memory.py add idea    --tag T --what "the general truth" --ask "question for the whole work" --source ours --link proven_by=ID (two cases, or the user said it)
        idea, lesson and rule also need: --general "said without this project's words" --when "the sign in a job that it applies", or --only-here "why not elsewhere"
  memory.py reach ID --general T --when W | --only-here WHY       change that later. Other projects see only the general ones, and only the text of --general
  gist: what failed or worked, without naming the part or the object, so a case is recognised in new surroundings.
        Same examples, three questions of different strictness: Hayes, Heit & Rotello 2014, doi 10.3389/fpsyg.2014.00529 (people, not agents)
  memory.py link ID REL TARGET                        REL: caused_by missed_by proven_by replaces about; between ideas: helps against
                                                      TARGET: an ID, or check:NAME for a step that checks the work. A fact or lesson may
                                                      also rest (proven_by, about) on a verdict of another project, as project:ID
  memory.py rule ID approved|rejected|kept|reverted --said "the user's words"     (kept/reverted: what happened)
Guess before the user judges, so a surprise shows what the memory lacks (committing first beats guessing afterwards: Brod et al. 2022, doi 10.3758/s13423-022-02124-x, people, not agents):
  memory.py predict --for design --part V --of "first draft"       reads JSON from stdin, so the guess stays off the command line:
                    {"complaints": [{"idea": "i005", "what": "...", "sure": 60, "now": "fixed", "checked": "..."}], "why": "..."}   sure in %, 0 to 3 complaints
                    idea: needed if the project has general ideas, otherwise left out and the complaint is not rated
                    "lessons": [{"id": "l003", "now": "applied", "where": "..."}]   if you have them; now: applied, not applied or does not fit
                    now: fixed, not there or stays. One that stays at 40% or more also needs "asked": the verdict on a small sample of that spot
  memory.py reveal ID --verdict eNNN [--verdict eNNN]               after the verdict is saved: guess against verdict. Sealed until then
Tidy up after each part. Nothing is deleted, and nothing changes without the user's yes:
  memory.py sleep                                     report only: look-alikes, lessons with no idea, memories that led us wrong
  memory.py link eNNN misled_by ID                    we followed ID and this went wrong: the only good reason to retire it
  memory.py link eNNN helped_by ID                    we followed ID and the user liked the result. Both are shown with the lesson. A help is also one more way to find it; being misled by it is not
  memory.py link ID corrects OLDER                    the newer record settles a point of the older one, which stays: every lookup then names what corrects it
  memory.py core ID --said "the user's words" [--off]     core memories are shown whatever the job, at most 5 per project. A verdict that was strong, unexpected and taught something becomes one by itself, and so does the last one of a complaint that came back in 3 pieces of work after its lesson was saved; this adds one, or takes one off for good
  memory.py retire ID --said "the user's words" [--into ID]     hide it from every lookup; --into: a true duplicate, its links move to the one kept
  memory.py restore ID --said "the user's words"      undo
        Age or lack of use is no reason: that did worse than deleting nothing, retiring what led to bad results did better (Xiong et al., arXiv 2505.16067, agents, strict judge).
        Don't merge different lessons into a neat few: 12 rules gave +2.9 points, all 191 gave +9.5, on a strong model; a weak one did best with about 29 picked ones (IBM, arXiv 2611.26361).
        So keep every lesson, show the few that fit.
Look after it:
  memory.py check     every record complete, no broken link, no committed verdict altered (exit 1 on a problem)
  repair.py           (installed: amoire repair) older records with empty fields: an agent proposes what to fill in, the user chooses
  memory.py stats     per part: scores, reviews, faults our checks found and missed; per check: misses; how good the sealed guesses were; lessons that were shown, not followed, and right; whether checks before showing held; how many titles were opened
  memory.py adopt     take over a copy (data/projects, or the project's own) that something else changed, if it holds everything we have
  memory.py mirror    write our records over those copies
  memory.py rebuild   Relate's files are broken: set them aside and build the graph again from the copies, all projects
Ask the graph:
  memory.py ask "MATCH (l:Lesson)-[:PROVEN_BY]->(v:Verdict) RETURN l.title, count(v) AS n ORDER BY n DESC"     Cypher, read only, all projects
                      (:Record:Lesson|Verdict|Fact {id, project, kind, title, what, said, date, at, part, areas, ...}), (:Project {name}), (:Part {name, project})
                      PART_OF PROVEN_BY ABOUT HELPS AGAINST REPLACES CAUSED_BY MISSED_BY HELPED_BY MISLED_BY
  The map: python3 app.py

Common options for add: --for AREA,AREA (any words, "all" if left out; a project can fix its list)  --part V  --cue C (repeat)  --date YYYY-MM-DD  --lesson L
  --link REL=TARGET (repeat)  --corrects ID, --still-true ID (repeat; what a new fact does to close older ones, asked when needed)  --sample PATH  --score N (the user's own number)  --felt N --felt-why W (no number: our reading of the reply)  --fails N  --changes N
Truth: the graph in data/graph (~/.amoire/graph if installed with pip; the same for the other data/ paths). After every save data/projects/NAME.jsonl is written as a plain copy, with one a day in data/backup.
Settings, if you want them: data/settings.json, see README.md.
Design: cues, tags and content, looked up in steps: "Memory is Reconstructed, Not Retrieved", ICLR 2026, openreview YPoHy6lgKP.
"""
import argparse, datetime, json, os, sys

import lookup, records, report, settings, store, worth


def day(text): return datetime.date.fromisoformat(text).isoformat()
def today(): return datetime.date.today().isoformat()


def arguments():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("--project"); s = p.add_subparsers(dest="cmd", required=True)
    PART = ["--part", *sorted({f"--{w}" for w in settings.CALLED.values()} - {"--part"})]
    def filt(q):
        q.add_argument("--for", dest="area"); q.add_argument(*PART); return q
    filt(s.add_parser("brief")); filt(s.add_parser("feedback")).add_argument("words")
    t = filt(s.add_parser("tags")); t.add_argument("--cue", action="append"); t.add_argument("--kind", choices=settings.KINDS); t.add_argument("--type", choices=settings.TYPES)
    n = filt(s.add_parser("list")); n.add_argument("--kind", choices=settings.KINDS); n.add_argument("--type", choices=settings.TYPES); n.add_argument("--oldest", action="store_true"); n.add_argument("--all", action="store_true"); n.add_argument("--limit", type=int, default=20)
    filt(s.add_parser("said")); s.add_parser("find").add_argument("q"); s.add_parser("get").add_argument("ids", nargs="+")
    a = s.add_parser("add"); a.add_argument("kind", choices=settings.KINDS); a.add_argument("--for", dest="area")
    for f in ("tag", "what"): a.add_argument("--" + f, required=True)
    a.add_argument("--ask"); a.add_argument("--check"); a.add_argument("--gist"); a.add_argument("--case", choices=["right", "wrong"]); a.add_argument("--idea", action="append", default=[])
    a.add_argument(*PART)
    for f in ("said", "lesson", "test", "where", "sample"): a.add_argument("--" + f)
    a.add_argument("--date", type=day)
    a.add_argument("--type", choices=settings.TYPES); a.add_argument("--outcome", choices=settings.OUTCOMES); a.add_argument("--source", choices=settings.SOURCES)
    a.add_argument("--cue", action="append", default=[]); a.add_argument("--link", action="append", default=[]); a.add_argument("--corrects", action="append", default=[]); a.add_argument("--still-true", action="append", default=[])
    a.add_argument("--score", type=float); a.add_argument("--felt", type=float); a.add_argument("--felt-why"); a.add_argument("--fails", type=int); a.add_argument("--changes", type=int)
    l = s.add_parser("link"); l.add_argument("id"); l.add_argument("rel", choices=[*settings.RELS, "corrects"]); l.add_argument("to")
    r = s.add_parser("rule"); r.add_argument("id"); r.add_argument("status", choices=settings.STATUS[1:]); r.add_argument("--said", required=True)
    for x in (a, s.add_parser("reach")):
        if x is not a: x.add_argument("id")
        x.add_argument("--general"); x.add_argument("--when"); x.add_argument("--only-here")
    x = s.add_parser("core"); x.add_argument("id"); x.add_argument("--said", required=True); x.add_argument("--off", action="store_true")
    s.add_parser("chain").add_argument("id"); x = s.add_parser("question"); x.add_argument("id"); x.add_argument("check")
    for c in ("check", "stats", "adopt", "mirror"): s.add_parser(c)
    g = s.add_parser("predict"); g.add_argument("--for", dest="area"); g.add_argument(*PART, required=True); g.add_argument("--of", required=True)
    v = s.add_parser("reveal"); v.add_argument("id"); v.add_argument("--verdict", action="append", required=True)
    s.add_parser("sleep"); x = s.add_parser("retire"); x.add_argument("id"); x.add_argument("--said", required=True); x.add_argument("--into")
    x = s.add_parser("restore"); x.add_argument("id"); x.add_argument("--said", required=True)
    s.add_parser("rebuild"); s.add_parser("ask").add_argument("question")
    return p


# ---- small helpers of the commands ----

def one(rs, i):
    hit = [r for r in rs if r["id"] == i]
    return hit[0] if hit else sys.exit(f"no record {i}")


def lines(rs, empty="nothing"): [print(records.line(r)) for r in rs] or print(empty)


def far(rel, to):
    """A record of another project that something rests on must be a verdict there."""
    if rel in settings.EVIDENCE and ":" in to and not to.startswith("check:"):
        try: lookup.verdict(to)
        except ValueError as e: sys.exit(f"not saved: {e}")


def decide(x, text): x.setdefault("decided", []).append(f"{datetime.date.today()} {text}")


# ---- commands for all projects: they get the options and the project's name, if there is one ----

def list_(o, name):
    got = records.newest([{**r, "from": n} for n, rs in store.load_all().items() if o.all or n == name for r in lookup.pick(records.shown(rs), o)])
    if o.oldest: got.reverse()
    cut = got[:o.limit or None]; [print(f"{records.when(r):<16}  {r['from'] + ':' if o.all else ''}{records.line(r)}") for r in cut] or print("nothing")
    if len(cut) < len(got): print(f"{len(cut)} of {len(got)}; --limit 0 shows all")


def ask(o):
    try: [print(json.dumps(r, ensure_ascii=False, default=str)) for r in store.ask(o.question)]
    except ValueError as e: sys.exit(str(e))


# ---- commands that read one project: recs is what lookups may see, raw is everything ----

def brief(o, name, recs, raw):
    report.brief(recs, o); print("\nOpen what fits: memory.py get ID... More: memory.py tags --cue C, or find \"words\". Three lookups at most.")


def feedback(o, name, recs, raw):
    print("# Three questions, strict to loose. The same few words prove nothing: compare what failed, not the part or the object.\n1. Is it the SAME fault as a case below? Then it came back: find out why it got through."
          "\n2. Is it the same KIND of fault? Then the fix that worked there may work here.\n3. Which IDEA is it closest to, compared with the others?\n"); report.ideas(recs, o.area, 99)
    print("\n# Shares words with"); lines([x for x in lookup.find(name, recs, o.words) if x["kind"] == "event"][:6], "none")
    print("\nNow: 1. save it (add event --type verdict --said ... --gist \"what failed, no part or object named\" --case wrong|right --idea ID, every idea it shows). 2. Ask its question, and those of the chain it prints, of the WHOLE work; list every place that fails."
          "\n3. Fix the named issue and those places in one pass. 4. Tell the user the idea and what else you found. No new rule for one incident.")


def said(o, name, recs, raw):
    for r in lookup.pick(recs, o):
        if r.get("type") == "verdict": print(f"- {r['date']} | {r.get('part') or 'all parts'} | {r['what']} | {r['outcome']}: {r['said']}" + (f" | {r['lesson']}" if r.get("lesson") else ""))


def get(o, name, recs, raw):
    recs = records.veil(raw)  # also what is retired
    for i in o.ids: report.show(one(recs, i), recs)


def check(o, name, recs, raw):
    bad = records.problems(raw, name) + store.altered(name, raw) + store.differs(name, raw); print("\n".join(bad) or f"ok: {len(recs)} records"); sys.exit(bool(bad))


# ---- commands that save ----

def add(o, name, recs, raw):
    d = {"id": None, "kind": o.kind, "type": o.type, "date": o.date or today(), "part": o.part, "for": o.area.split(","), "cues": o.cue,
         "tag": o.tag, "what": o.what, "ask": o.ask, "check": o.check, "gist": o.gist, "case": o.case, "said": o.said, "outcome": o.outcome, "lesson": o.lesson, "score": o.score, "felt": o.felt, "felt_why": o.felt_why, "fails": o.fails, "changes": o.changes, "test": o.test, "where": o.where,
         "sample": o.sample, "corrects": o.corrects, "source": o.source or ("user" if o.type in ("verdict", "score") else "measured" if o.kind == "event" else "ours" if o.kind == "lesson" else None),
         "status": "waiting" if o.kind == "rule" else None, "links": [x.split("=", 1) if "=" in x else sys.exit("--link REL=TARGET") for x in o.link]}
    for l in d["links"]: far(*l)
    if o.kind == "lesson" and "?" not in (o.check or ""): sys.exit(settings.CHECK.format("--check"))
    if o.kind == "trait": sys.exit("a trait is saved with the remember tool (kind trait), always for all projects")
    if o.type == "verdict" and o.score is None and o.felt is None and not o.felt_why: sys.exit("not saved: " + settings.NO_MARK.format("--score", "--felt", "--felt-why"))
    if o.type == "verdict" and not (str(o.gist or "").strip() and str(o.part or "").strip()): sys.exit("not saved: " + settings.NAMED.format("--gist", "--part"))
    try: o.kind not in settings.LESSONS or name == settings.SHARED or records.reach(d, name, raw, o.general, o.when, o.only_here)
    except ValueError as e: sys.exit(str(e))
    old = {"--link replaces=": [to for rel, to in d["links"] if rel == "replaces"], "--corrects": o.corrects, "--still-true": o.still_true}
    if o.kind != "event" or o.corrects or o.still_true:
        try: lookup.settled(name, d, [to for rel, to in d["links"] if rel != "replaces"], store.load_all(), old)
        except ValueError as e: sys.exit(str(e))
    plain = o.idea == ["none"]
    if o.type in ("verdict", "fault") and (not o.idea or plain and (o.type == "fault" or o.outcome not in ("approved", "liked"))):
        sys.exit("not saved: which general idea is this? Run: memory.py feedback \"their words\", then add --idea ID (\"none\" only for plain approval)")
    if o.type in ("verdict", "fault") and not plain and not (o.gist and o.case): sys.exit("not saved: add --gist, what failed or worked without naming the part or the object, and --case wrong or right (this case, not the whole piece)")
    def new(rs):
        d["id"] = records.next_id(rs, o.kind); rs.append({k: v for k, v in d.items() if v not in (None, [])})
        for i in [] if plain else o.idea:
            if one(rs, i)["kind"] != "idea": sys.exit(f"{i} is not an idea")
            one(rs, i).setdefault("links", []).append(["proven_by", d["id"]])
        return d["id"]
    print(store.change(name, new))
    for i in [] if plain else o.idea: print(); report.chain(records.live(store.load(name)), i)
    old = lookup.ended(d, records.shown(store.load(name))) if o.type == "verdict" else []
    if old: print("\n" + settings.ENDED.format("--link replaces=ID", "--corrects ID")); lines(old)


def predict(o, name, recs, raw):
    try: guess = json.load(sys.stdin)
    except ValueError as e: sys.exit(f"not saved: stdin is not JSON ({e})")
    try: n = store.change(name, lambda rs: records.seal(rs, o.part, o.of, o.area.split(","), guess))
    except ValueError as e: sys.exit(str(e))
    print(f"{n} sealed. Tell the user a guess is saved, not what it says. After their verdict: reveal")


def reveal(o, name, recs, raw):
    try: store.change(name, lambda rs: records.unseal(rs, o.id, o.verdict))
    except ValueError as e: sys.exit(str(e))
    now = records.live(store.load(name)); report.reveal(one(now, o.id), now)


# These change one record. Each gets its options, that record and all records, inside the save: sys.exit here means that nothing is saved.

def link(o, x, rs):
    fix = o.rel == "corrects"; links, new = x.setdefault("corrects" if fix else "links", []), o.to if fix else [o.rel, o.to]
    if new in links: sys.exit(f"{o.id} already has this link")
    if fix and x["date"] < one(rs, o.to)["date"]: sys.exit(f"not saved: {o.id} is older than {o.to}, and the newer one corrects the older one")
    links.append(new)


def reach(o, x, rs, name):
    if x["kind"] not in settings.LESSONS: sys.exit(f"{o.id} is not an idea, lesson or rule")
    try: records.reach(x, name, rs, o.general, o.when, o.only_here)
    except ValueError as e: sys.exit(str(e))


def core(o, x, rs):
    if x.get("retired") or x.get("type") == "prediction": sys.exit(f"{o.id} can't be a core memory")
    if o.off:
        if o.id not in worth.cores(records.live(rs)): sys.exit(f"{o.id} is not a core memory")
        x.pop("core", None); x["not_core"] = f"{datetime.date.today()}: {o.said}"  # or it would choose itself again
    else: x.pop("not_core", None); x["core"] = f"{datetime.date.today()}: {o.said}"
    decide(x, f"{'no longer core' if o.off else 'core'}: {o.said}")


def question(o, x, rs):
    if x["kind"] != "lesson" or "?" not in o.check: sys.exit(settings.CHECK.format("a check") if x["kind"] == "lesson" else f"{o.id} is not a lesson; an idea has its own question")
    x["check"] = o.check


def rule(o, x, rs):
    if x["kind"] != "rule": sys.exit(f"{o.id} is not a rule")
    if o.status in ("kept", "reverted") and x["status"] not in ("approved", "kept"): sys.exit(f"{o.id} was never approved")
    x["status"] = o.status; decide(x, f"{o.status}: {o.said}")


READ = {"brief": brief, "feedback": feedback, "said": said, "get": get, "check": check,
        "chain": lambda o, name, recs, raw: report.chain(recs, o.id), "stats": lambda o, name, recs, raw: report.stats(recs), "sleep": lambda o, name, recs, raw: report.sleep(recs),
        "tags": lambda o, name, recs, raw: lines(lookup.pick(recs, o)), "find": lambda o, name, recs, raw: lines(lookup.find(name, recs, o.q))}
SAVE = {"add": add, "predict": predict, "reveal": reveal}
ONE = {"link": link, "core": core, "question": question, "rule": rule, "restore": lambda o, x, rs: records.restore(rs, x, o.said),
       "retire": lambda o, x, rs: records.retire(rs, x, one(rs, o.into) if o.into else None, o.said)}


def main():
    p = arguments(); o = p.parse_args()
    if o.cmd == "rebuild": return store.rebuild()
    if o.cmd == "ask": return ask(o)
    name = settings.clean(o.project) if o.project else settings.project(os.getcwd())
    if o.cmd == "list" and (o.all or name): return p.error("--limit is 0 or more") if o.limit < 0 else list_(o, name)
    if not name: p.error("which project? Go to its folder, or give --project NAME")
    if o.cmd == "adopt": return print(f"{store.adopt(name)} records in {name}")
    if o.cmd == "mirror": store.change(name, lambda rs: None, adopt=True); return print("\n".join(map(str, store.copies(name))))
    known = settings.AREAS.get(name); several = o.cmd in ("add", "predict")
    if known and getattr(o, "area", None) and not set(o.area.split(",") if several else [o.area]) <= set(known): p.error(f"--for must be from {', '.join(known)}")
    if several and not o.area:
        if known: p.error("--for is required here")
        o.area = "all"
    if o.cmd == "brief" and known and not o.area: p.error("brief needs --for")
    if o.cmd == "link": far(o.rel, o.to)
    raw = store.load(name)
    if o.cmd == "reach": store.change(name, lambda rs: reach(o, one(rs, o.id), rs, name))
    elif o.cmd in ONE: store.change(name, lambda rs: ONE[o.cmd](o, one(rs, o.id), rs))
    else: {**READ, **SAVE}[o.cmd](o, name, records.veil(records.live(raw)), raw)
    if o.cmd in (*SAVE, *ONE): core = worth.news(records.live(raw), records.live(store.load(name))); print(core, end="\n" if core else "")


if __name__ == "__main__":
    settings.own_python(); main()
