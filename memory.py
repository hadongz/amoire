"""amoire's memory: general ideas, each with the incidents that taught it, not pages of text. A graph in Relate (data/graph),
the same for Claude Code (server.py), OpenCode (server.py) and this command.

The project is the git repository you are in, or --project NAME before the command. --project shared: true of the user everywhere.
A part is one piece of the work: a feature, a page, a chapter. An area is a side of it: design, code, tests.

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
  memory.py add lesson  --tag T --what W [--link proven_by=ID]     what to do differently, learned from one case; an idea needs two
  memory.py add idea    --tag T --what "the general truth" --ask "question for the whole work" --source ours --link proven_by=ID (two cases, or the user said it)
        idea, lesson and rule also need: --general "said without this project's words" --when "the sign in a job that it applies", or --only-here "why not elsewhere"
  memory.py reach ID --general T --when W | --only-here WHY       change that later. Other projects see only the general ones, and only the text of --general
  gist: what failed or worked, without naming the part or the object, so a case is recognised in new surroundings.
        Same examples, three questions of different strictness: Hayes, Heit & Rotello 2014, doi 10.3389/fpsyg.2014.00529 (people, not agents)
  memory.py link ID REL TARGET                        REL: caused_by missed_by proven_by replaces about; between ideas: helps against
                                                      TARGET: an ID, or check:NAME for a step that checks the work. A fact or lesson may
                                                      also rest (proven_by, about) on a verdict of another project, as project:ID
  memory.py rule ID approved|rejected|kept|reverted --said "the user's words"     (kept/reverted: what happened)
  memory.py used ID PART                              a rule was really applied on this part
Guess before the user judges, so a surprise shows what the memory lacks (committing first beats guessing afterwards: Brod et al. 2022, doi 10.3758/s13423-022-02124-x, people, not agents):
  memory.py predict --for design --part V --of "first draft"       reads JSON from stdin, so the guess stays off the command line:
                    {"score": 7, "complaints": [{"idea": "i005", "what": "...", "sure": 60}], "why": "..."}   sure in %, 0 to 3 complaints
  memory.py reveal ID --verdict eNNN [--verdict eNNN]               after the verdict is saved: guess against verdict. Sealed until then
Tidy up after each part. Nothing is deleted, and nothing changes without the user's yes:
  memory.py sleep                                     report only: look-alikes, lessons with no idea, memories that led us wrong
  memory.py link eNNN misled_by ID                    we followed ID and this went wrong: the only good reason to retire it
  memory.py link eNNN helped_by ID                    we followed ID and the user liked the result. Both move the lesson's place in recall, a little each time
  memory.py core ID --said "the user's words" [--off]     always shown, whatever the job. Only the user decides, at most 5 per project
  memory.py retire ID --said "the user's words" [--into ID]     hide it from every lookup; --into: a true duplicate, its links move to the one kept
  memory.py restore ID --said "the user's words"      undo
        Age or lack of use is no reason: that did worse than deleting nothing, retiring what led to bad results did better (Xiong et al., arXiv 2505.16067, agents, strict judge).
        Don't merge different lessons into a neat few: 12 rules gave +2.9 points, all 191 gave +9.5, on a strong model; a weak one did best with about 29 picked ones (IBM, arXiv 2611.26361).
        So keep every lesson, show the few that fit.
Look after it:
  memory.py check     every record complete, no broken link, no committed verdict altered (exit 1 on a problem)
  memory.py stats     per part: scores, reviews, faults our checks found and missed; per check: misses; idle rules
  memory.py adopt     take over a copy (data/projects, or the project's own) that something else changed, if it holds everything we have
  memory.py mirror    write our records over those copies
  memory.py rebuild   Relate's files are broken: set them aside and build the graph again from the copies, all projects
Ask the graph:
  memory.py ask "MATCH (l:Lesson)-[:PROVEN_BY]->(v:Verdict) RETURN l.title, count(v) AS n ORDER BY n DESC"     Cypher, read only, all projects
                      (:Record:Lesson|Verdict|Fact {id, project, kind, title, what, said, date, at, part, areas, ...}), (:Project {name}), (:Part {name, project})
                      PART_OF PROVEN_BY ABOUT HELPS AGAINST REPLACES CAUSED_BY MISSED_BY HELPED_BY MISLED_BY
  The map: python3 app.py

Common options for add: --for AREA,AREA (any words, "all" if left out; a project can fix its list)  --part V  --cue C (repeat)  --date YYYY-MM-DD  --lesson L
  --link REL=TARGET (repeat)  --sample PATH  --score N (the user's own number)  --felt N --felt-why W (no number: our reading of the reply)  --fails N  --changes N
Truth: the graph in data/graph (~/.amoire/graph if installed with pip; the same for the other data/ paths). After every save data/projects/NAME.jsonl is written as a plain copy, with one a day in data/backup.
Settings, if you want them: data/settings.json, see README.md.
Design: cues, tags and content, looked up in steps: "Memory is Reconstructed, Not Retrieved", ICLR 2026, openreview YPoHy6lgKP.
"""
import argparse, collections, copy, datetime, fcntl, hashlib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

HOME = Path.home()
HERE = Path(__file__).resolve().parent
CHECKOUT = (HERE / "requirements.txt").exists()  # not in the installed package, whose folder an upgrade wipes
STORE = (HERE / "data" if CHECKOUT else HOME / ".amoire") / "graph"
COMMAND = f"{'python3' if CHECKOUT else sys.executable} {HERE / 'memory.py'}"  # what we tell agents to type
DATA = STORE.parent / "projects"  # the plain copies
BACKUP = DATA.parent / "backup"
try: SETTINGS = json.loads((STORE.parent / "settings.json").read_text(encoding="utf-8"))
except FileNotFoundError: SETTINGS = {}
except ValueError as e: sys.exit(f"{STORE.parent / 'settings.json'} is not valid JSON: {e}")
MIRROR = {n: Path(s["copy"]).expanduser() for n, s in SETTINGS.items() if s.get("copy")}  # one more copy after every save, so that project's git backs it up
SHARED = "shared"
KINDS = {"idea": "i", "event": "e", "fact": "f", "rule": "r", "lesson": "l", "trait": "t"}  # a trait: how the user tends to react to work
TYPES = ["verdict", "fault", "review", "test", "score"]  # and "prediction", written only by predict
LESSONS = {"idea", "lesson", "rule"}  # what to do differently; every other kind is something that happened or is true
AREAS = {n: s["areas"] for n, s in SETTINGS.items() if s.get("areas")}  # a project not named here may use any words
CALLED = {n: s["part"] for n, s in SETTINGS.items() if s.get("part")}  # what a project calls a part, in its copies and as an option of this command
SOURCES = ["user", "limit", "paper", "measured", "ours", "guess"]
OUTCOMES = ["approved", "liked", "rejected", "open", "edited"]
STATUS = ["waiting", "approved", "rejected", "kept", "reverted"]
RELS = {"caused_by": "caused", "missed_by": "missed", "proven_by": "proves", "replaces": "replaced by", "about": "see also", "helped_by": "helped", "helps": "helped by", "against": "pulls against", "misled_by": "misled"}
NO_MARK = "did the user give a number? Then {0}. If not, read their reply and give {1} from 0 to 10, with {2}: the words it rests on (delighted 9, moves on content 7 to 8, good enough 7, argues or asks for better 3 to 5, angry or starts over 1 to 3). A bare choice or instruction with no judgement in it: only {2}, no number; never invent one"
REACH = ("does it hold outside this project? Test it: say it without this project's words. Would it still change a step in a different kind of work? "
         "If yes: {0}, the lesson said that way, and {1}, the sign in a job that it applies. If no, or you can't name such a job: {2}, the reason")
FAR = re.compile(r"[\w.-]+:[eifrl]\d+")  # a record of another project, as project:id
EVIDENCE = {"proven_by", "about"}  # what a fact or lesson rests on; it may be a verdict of another project
MIN_WORDS = 2  # guess: a lesson from another project shows only when at least this many words of the job match it
ALIKE = 0.6  # guess: share of the shorter record's longer words that the other one also has, for sleep to show a pair
MAX_CORE = 5  # guess: per project. Core memories are always shown, and a weak model does worse with much than with a little (IBM, arXiv 2611.26361)
CORE_HINT = 0.2  # guess: from this strength on, ask the user whether it is a core memory. 0.15 would have asked for 16 of 73 past verdicts
EXPECT = 5  # guess: without a sealed guess, we expected the average of this many earlier scores; at least 3
IDLE_PARTS = 2  # guess: a rule unused on this many later parts is shown to the user, never deleted


def project(folder):
    """The name of the git repository (a worktree counts as its main one), else the folder under ~/Projects, else the folder."""
    folder = Path(folder).resolve()
    git = lambda *a: subprocess.run(["git", "-C", str(folder), "rev-parse", "--path-format=absolute", *a], capture_output=True, text=True).stdout.strip()
    try: common, top = git("--git-common-dir"), git("--show-toplevel")
    except OSError: common = top = ""
    if common and Path(common).name == ".git": root = Path(common).parent
    elif top: root = Path(top)  # a submodule
    else:
        base = HOME / "Projects"
        root = base / folder.relative_to(base).parts[0] if base in folder.parents else folder
    return None if root in (HOME, Path("/")) else clean(root.name)


def clean(name): return re.sub(r"[^\w.-]+", "-", name.strip().lower()).strip(".-") or None
def file(name): return DATA / f"{name}.jsonl"
def parse(text): return [json.loads(l) for l in text.splitlines() if l.strip()]
def swap(recs, a, b): return [{b if k == a else k: v for k, v in r.items()} for r in recs] if a != b else recs
def plain(recs, name): return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in swap(recs, "part", CALLED.get(name, "part")))
def take(text, name): return swap(parse(text), CALLED.get(name, "part"), "part")
def sha(text): return hashlib.sha256(text.encode()).hexdigest()


def write(path, text):
    """All or nothing: a crash half way leaves the old file."""
    path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_suffix(".tmp"); tmp.write_text(text, encoding="utf-8"); tmp.replace(path)


# ---- what a verdict felt like, and what a lesson was worth. Strength decides what gets attention, results decide what gets trusted ----

def mark(r):
    """The user's own score, else our reading of their reply (felt). Kept apart in the record, so a reading never passes as their number."""
    return r["score"] if r.get("score") is not None else r.get("felt")


def strengths(recs):
    """{verdict id: 0 to 1}: how good or bad it was, times how unexpected. Expected is the sealed guess once revealed, else the average of the last scores."""
    guess = {to: p["guess"]["score"] for p in recs if p.get("type") == "prediction" and p.get("status") == "revealed" for rel, to in p.get("links", []) if rel == "about"}; past, out = [], {}
    for r in recs:
        if r.get("type") != "verdict" or mark(r) is None: continue
        want = guess.get(r["id"], sum(past[-EXPECT:]) / len(past[-EXPECT:]) if len(past) >= 3 else None)
        if want is not None: out[r["id"]] = abs(mark(r) - 5) / 5 * abs(mark(r) - want) / 10
        past.append(mark(r))
    return out


def results(recs):
    """{lesson id: (times it helped, times it misled)}, from the links the verdicts carry."""
    out = collections.defaultdict(lambda: [0, 0])
    for r in recs:
        for rel, to in r.get("links", []):
            if rel in ("helped_by", "misled_by"): out[to][rel == "misled_by"] += 1
    return {i: tuple(n) for i, n in out.items()}


def won(every):
    """results() over all projects ({name: records}), by project:id: a lesson can prove itself anywhere."""
    out = collections.defaultdict(lambda: [0, 0])
    for name, recs in every.items():
        for i, n in results(recs).items():
            for k in (0, 1): out[i if ":" in i else f"{name}:{i}"][k] += n[k]
    return {i: tuple(n) for i, n in out.items()}


def reach(r, name, recs, general=None, when=None, only_here=None):
    """Write down whether a lesson holds elsewhere. Raises when that was not thought through."""
    general, when, only_here = (str(x or "").strip() or None for x in (general, when, only_here))
    if bool(general) == bool(only_here) or bool(general) != bool(when): raise ValueError("not saved: " + REACH.format("general", "when", "only_here"))
    own = {name, *(x["part"] for x in recs if x.get("part") and len(x["part"]) > 3)}
    named = [w for w in sorted(own) if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", f"{general} {when}", re.I)] if general else []
    if named or general and re.search(r"\b[eifrl]\d{3}\b", f"{general} {when}"): raise ValueError(f"not saved: general still speaks of this project ({', '.join(named) or 'a record id'}). Say it so that a stranger to it understands, or give only_here")
    for k in ("general", "when", "only_here"): r.pop(k, None)
    r.update({k: v for k, v in (("general", general), ("when", when), ("only_here", only_here)) if v})


def trust(n):
    """What a lesson's results do to its place: 1 without any, between 0.5 and 1.5. The + 2 keeps one verdict from deciding (1.17 or 0.83): a good result doesn't prove the lesson caused it."""
    good, bad = n; return 1 + .5 * (good - bad) / (good + bad + 2)


# ---- the graph: every program opens it for a moment. Many may read at once; writers wait for each other in change() ----

RENAME = {"for": "areas", "tag": "title"}  # easier names in Cypher
BACK = {v: k for k, v in RENAME.items()}
WORDS = ["title", "what", "lesson", "gist", "ask", "said", "cues"]


def own_python():
    """Relate lives in .venv; whoever starts us with another Python lands there."""
    try: import relate  # noqa: F401
    except ImportError:
        venv = Path(__file__).resolve().parent / ".venv"
        if (venv / "bin/python").exists() and Path(sys.prefix) != venv: os.execv(venv / "bin/python", [str(venv / "bin/python"), *sys.argv])
        sys.exit(f"The graph database is not installed. In {venv.parent} run:\n  uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt")


def connect(read=True, store=None):
    import relate
    for n in range(50):
        try: c = relate.connect(str(store or STORE), read_only=read); break
        except relate.Error as e:
            if "locked" not in str(e): sys.exit(f"Relate can't open {STORE}: {e}\nNothing is lost: the copies in {DATA} hold every record. Tell the user; `memory.py rebuild` builds the graph again from them")
            if n == 49: sys.exit("the memory is busy: another program holds the graph open")
            time.sleep(.1)
    if not read:
        for q in ("CREATE CONSTRAINT record_key IF NOT EXISTS FOR (n:Record) REQUIRE n.key IS UNIQUE",
                  "CREATE FULLTEXT INDEX words IF NOT EXISTS FOR (n:Record) ON EACH [" + ", ".join("n." + w for w in WORDS) + "] OPTIONS {indexConfig: {`fulltext.analyzer`: 'english'}}",
                  "CREATE FULLTEXT INDEX general IF NOT EXISTS FOR (n:Record) ON EACH [n.general, n.when] OPTIONS {indexConfig: {`fulltext.analyzer`: 'english'}}"): c.execute(q)
    return c


def rows(c, text, **params): return [dict(r) for r in c.execute(text, params)]


def names():
    if not STORE.exists(): return []
    c = connect()
    try: return [r["n"] for r in rows(c, "MATCH (p:Project) WHERE EXISTS { (:Record {project: p.name}) } RETURN p.name AS n ORDER BY n")]
    finally: c.close()


def node(name, pos, r):
    """A record as a node. Links become relationships; what Cypher can't hold (a guess, moved links) becomes text; `fields` keeps the order."""
    nested = lambda v: isinstance(v, dict) or isinstance(v, list) and any(isinstance(x, (list, dict)) for x in v)
    p = {RENAME.get(k, k): json.dumps(v, ensure_ascii=False) if nested(v) else v for k, v in r.items() if k != "links"}
    return {**p, "key": f"{name}:{r['id']}", "project": name, "pos": pos, "fields": list(r), "nested": [k for k, v in r.items() if k != "links" and nested(v)],
            "group": "lesson" if r["kind"] in LESSONS else "verdict" if r.get("type") == "verdict" else "fact"}


def get(c, name):
    links = collections.defaultdict(list)
    for x in rows(c, "MATCH (a:Record {project: $p})-[l]->(b) WHERE type(l) <> 'PART_OF' RETURN a.id AS a, toLower(type(l)) AS rel, CASE WHEN b.project = $p THEN b.id ELSE b.key END AS b ORDER BY l.pos", p=name): links[x["a"]].append([x["rel"], x["b"]])
    out = []
    for n in (x["n"] for x in rows(c, "MATCH (n:Record {project: $p}) RETURN properties(n) AS n ORDER BY n.pos", p=name)):
        out.append({k: links[n["id"]] if k == "links" else json.loads(n[RENAME.get(k, k)]) if k in n["nested"] else n[RENAME.get(k, k)] for k in n["fields"]})
    return out


def put(c, name, old, recs):
    """Write what differs. The caller holds the transaction."""
    was = {r["id"]: (i, r) for i, r in enumerate(old)}; now = {r["id"] for r in recs}
    new = [(i, r) for i, r in enumerate(recs) if r["id"] not in was or was[r["id"]] != (i, r) or list(was[r["id"]][1]) != list(r)]
    c.execute("MERGE (p:Project {key: $k}) SET p.name = $n", {"k": f"project:{name}", "n": name})
    c.execute("UNWIND $gone AS k MATCH (n:Record {key: k}) DETACH DELETE n", {"gone": [f"{name}:{i}" for i in was if i not in now]})
    c.execute("UNWIND $rows AS r MERGE (n:Record {key: r.key}) SET n = r REMOVE n:Lesson:Verdict:Fact SET n:$(toUpper(left(r.group, 1)) + substring(r.group, 1))", {"rows": [node(name, i, r) for i, r in new]})
    keys = [f"{name}:{r['id']}" for _, r in new]
    c.execute("UNWIND $keys AS k MATCH (n:Record {key: k})-[l]->() DELETE l", {"keys": keys})
    c.execute("UNWIND $keys AS k MATCH (n:Record {key: k}) WHERE n.part IS NOT NULL MERGE (v:Part {key: 'part:' + n.project + '/' + n.part}) SET v.name = n.part, v.project = n.project", {"keys": keys})
    c.execute("MATCH (v:Part {project: $n}), (p:Project {name: $n}) MERGE (v)-[:PART_OF]->(p)", {"n": name})
    c.execute("UNWIND $keys AS k MATCH (n:Record {key: k}), (o) WHERE (o:Part AND o.key = 'part:' + n.project + '/' + n.part) OR (n.part IS NULL AND o:Project AND o.name = n.project) CREATE (n)-[:PART_OF]->(o)", {"keys": keys})
    links = [{"a": f"{name}:{r['id']}", "rel": rel.upper(), "b": to if ":" in to else f"{name}:{to}", "pos": p} for _, r in new for p, (rel, to) in enumerate(r.get("links", []))]
    c.execute("UNWIND $l AS l WITH l WHERE l.b STARTS WITH 'check:' MERGE (k:Check {key: l.b})", {"l": links})
    c.execute("UNWIND $l AS l WITH l WHERE NOT l.b STARTS WITH 'check:' AND NOT l.b STARTS WITH $own MERGE (:Record {key: l.b})", {"l": links, "own": f"{name}:"})  # in another project, maybe not loaded yet (rebuild)
    c.execute("UNWIND $l AS l MATCH (a:Record {key: l.a}), (b:Record|Check {key: l.b}) CREATE (a)-[x:$(l.rel)]->(b) SET x.pos = l.pos", {"l": links})
    c.execute("MATCH (v:Part {project: $n}) WHERE NOT EXISTS { (:Record)-[:PART_OF]->(v) } DETACH DELETE v", {"n": name})


def load(name):
    if not STORE.exists(): return []
    c = connect()
    try: return get(c, name)
    finally: c.close()


def load_all():
    """{name: records} of every project, in one opening."""
    if not STORE.exists(): return {}
    c = connect()
    try: return {r["n"]: get(c, r["n"]) for r in rows(c, "MATCH (p:Project) WHERE EXISTS { (:Record {project: p.name}) } RETURN p.name AS n ORDER BY n")}
    finally: c.close()


def copies(name): return [p for p in (file(name), MIRROR.get(name)) if p]


def foreign(c, name, old):
    """Copies that hold something we neither wrote nor have: another program saved there."""
    mine = {h for r in rows(c, "MATCH (p:Project {name: $n}) RETURN p.copy AS a, p.before AS b", n=name) for h in (r["a"], r["b"])}; have = {r["id"]: r for r in old}; out = []
    for p in copies(name):
        if not p.exists() or sha(text := p.read_text(encoding="utf-8")) in mine: continue
        odd = [r["id"] for r in take(text, name) if have.get(r["id"]) != r]
        if odd: out.append((p, odd))
    return out


def change(name, fn, adopt=False):
    """Read, change and write while no one else can. The graph takes the whole change or nothing, and only after reading it back;
    what the user said is never rewritten. Then the plain copies are written."""
    STORE.parent.mkdir(parents=True, exist_ok=True); os.chmod(STORE.parent, 0o700)
    with open(STORE.parent / ".write.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX); c = connect(read=False)
        try:
            old = get(c, name); recs = copy.deepcopy(old); out = fn(recs)
            if not adopt:  # a copy that is taken over keeps the times it has
                was = {r["id"] for r in old}; now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
                for r in recs:
                    if r.get("id") not in was: r["at"] = now
            bad = problems(recs, name) + rewritten(old, recs)
            if not adopt:
                bad += [f"{p} differs from amoire in {', '.join(odd[:8])}: something else wrote there. Ask the user which one is right: `memory.py adopt` takes that copy over, `memory.py mirror` writes ours over it" for p, odd in foreign(c, name, old)]
            if bad: sys.exit("not saved:\n  " + "\n  ".join(bad))
            text = plain(recs, name); c.begin()
            try:
                put(c, name, old, recs)
                if plain(get(c, name), name) != text: raise RuntimeError("the graph gave back something else than was written")
                c.execute("MATCH (p:Project {name: $n}) SET p.before = p.copy, p.copy = $h", {"n": name, "h": sha(text)}); c.commit()
            except BaseException as e: c.rollback(); sys.exit(f"not saved, the memory is as it was: {e}")
        finally: c.close()
        if file(name).exists():
            day = BACKUP / f"{name}-{datetime.date.today()}.jsonl"  # as it was before the first change of the day
            if not day.exists(): BACKUP.mkdir(exist_ok=True); shutil.copy2(file(name), day)
        for p in copies(name):
            if p == file(name) or p.parent.is_dir(): write(p, text)
    return out


def differs(name, recs):
    if not STORE.exists(): return []
    c = connect()
    try: return [f"{p} differs in {', '.join(odd[:8])}" for p, odd in foreign(c, name, recs)]
    finally: c.close()


def adopt(name):
    c = connect(read=False) if not STORE.exists() else connect()
    try: old = get(c, name); found = [p for p, _ in foreign(c, name, old)]
    finally: c.close()
    if not found: sys.exit(f"nothing to take over: every copy of {name} is ours")
    if len({p.read_text(encoding="utf-8") for p in found}) > 1: sys.exit("the copies differ from each other: " + ", ".join(map(str, found)) + ". Ask the user which one is right")
    new = take(found[0].read_text(encoding="utf-8"), name); lost = {r["id"] for r in old} - {r["id"] for r in new}
    if lost: sys.exit(f"not taken over: {found[0]} lacks {', '.join(sorted(lost))}")
    def f(rs): rs[:] = new; return len(new)
    return change(name, f, adopt=True)


def rebuild():
    aside = None
    if STORE.exists(): aside = STORE.with_name(f"graph-broken-{datetime.datetime.now():%Y%m%d-%H%M%S}"); STORE.rename(aside)
    for p in sorted(DATA.glob("*.jsonl")): print(f"{p.stem}: {adopt(p.stem)} records")
    if aside: print(f"the old graph is in {aside}")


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


def ask(question):
    """Any question in Cypher. It runs on a copy in memory that holds only what may be shown, so it can neither change the memory nor open a sealed guess."""
    import relate
    c = connect(read=False, store=":memory:")
    try:
        every = {n: shown(rs) for n, rs in load_all().items()}; far = {f"{n}:{r['id']}" for n, rs in every.items() for r in rs}
        for name, recs in every.items():
            have = far | {r["id"] for r in recs}
            put(c, name, [], [{**r, "links": [l for l in r.get("links", []) if l[1] in have]} for r in recs])
        c.execute("MATCH (n:Record) REMOVE n.pos, n.fields, n.nested")
        return rows(c, question)
    except relate.Error as e: raise ValueError(str(e))
    finally: c.close()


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
        if r is recs[-1]: need(sum(bool(x.get("core")) for x in awake.values()) <= MAX_CORE, f"over {MAX_CORE} core memories: if everything is core, nothing is. Ask the user which one gives way (core ID --off)")
        need(k in KINDS, f"kind must be one of {list(KINDS)}")
        for f in ("tag", "what", "date"): need(r.get(f), f"no {f}")
        need(len(r.get("tag", "").split()) <= 8, "tag over 8 words")
        need(r.get("for") and (name not in AREAS or set(r["for"]) <= set(AREAS[name])), f"the area ('for') must be from {AREAS.get(name)}")
        need(r.get("source") in SOURCES, f"source must be one of {SOURCES}")
        if k == "event":
            need(r.get("type") in TYPES + ["prediction"], f"type must be one of {TYPES}")
            if r.get("type") == "prediction":
                g = r.get("guess") or {}; cs = g.get("complaints"); num = lambda x, lo, hi: type(x) in (int, float) and lo <= x <= hi
                need(r.get("status") in ("sealed", "revealed") and r.get("part"), "a prediction needs a part and is sealed or revealed")
                need(num(g.get("score"), 0, 10), "guess a score from 0 to 10")
                need(isinstance(cs, list) and len(cs) <= 3 and all(isinstance(c, dict) and str(c.get("idea")).startswith("i") and c["idea"] in have and c.get("what") and num(c.get("sure"), 1, 100) for c in cs),
                     "0 to 3 complaints, each with an idea ID, what, and sure (1 to 100)")
            if r.get("type") == "verdict": need(r.get("said") and r.get("outcome") in OUTCOMES, f"a verdict needs the user's words and an outcome {OUTCOMES}")
            if r.get("type") == "fault": need(any(l[0] == "proven_by" for l in r.get("links", [])), "a fault needs a proven_by link")
        if k == "idea":
            need(r.get("ask"), "an idea needs a question to ask of the whole work")
            need(r.get("retired") or r.get("source") == "user" or len(cases(r, awake)) >= 2, "an idea needs two cases, or the user said it: one incident is not general")
        for f in ("score", "felt"): need(r.get(f) is None or type(r[f]) in (int, float) and 0 <= r[f] <= 10, f"{f} must be from 0 to 10")
        need(r.get("felt") is None or r.get("score") is None and r.get("felt_why"), "felt is our reading of a reply without a score, and needs felt_why: the words it rests on")
        need(not r.get("general") or r.get("when") and not r.get("only_here"), "general needs when, and excludes only_here")
        if k == "trait": need(r.get("said") or len(set(r.get("seen", []))) >= 2, "a trait needs two verdicts it was seen in, or the user said it: one reaction is not a habit")
        if k == "rule": need(r.get("test") and r.get("status") in STATUS, f"a rule needs a test and a status {STATUS}")
        for rel, to in r.get("links", []):
            if rel in ("helps", "against"): need(k == "idea" and to.startswith("i"), f"'{rel}' joins two ideas")
            need(rel in RELS, f"unknown link '{rel}'")
            if rel in ("misled_by", "helped_by"): need(k == "event" and to.split(":")[-1][0] in "ifrl", f"'{rel}' goes from an event to the idea, lesson, fact or rule that was followed")
            far = FAR.fullmatch(to) and (rel in ("helped_by", "misled_by") or rel in EVIDENCE and k in ("fact", "lesson") and to.split(":")[1][0] == "e")
            need(to in have or re.fullmatch(r"check:[a-z-]+", to) or far, f"link to nothing: {to}")
    return bad


def verdict(i):
    """Raises unless i, as project:id, is a verdict lookups may show. Call it before a save: only the other project knows, and a save holds the graph."""
    if not FAR.fullmatch(i) or not any(r["id"] == i.split(":")[1] and r.get("type") == "verdict" for r in shown(load(i.split(":")[0]))):
        raise ValueError(f"no verdict {i}. From another project only a verdict can be named, as project:id")


def cases(r, by):
    """What taught this idea. A fault and the verdict that revealed it are one incident, so the fault is left out."""
    got = [to for rel, to in r.get("links", []) if rel == "proven_by" and to in by]
    return [c for c in got if not (by[c].get("type") == "fault" and any(rel == "proven_by" and to in got for rel, to in by[c].get("links", [])))]


def ideas(recs, area=None, examples=4):
    by = {r["id"]: r for r in recs}
    for r in recs:
        if r["kind"] != "idea" or (area and area not in r["for"] and "all" not in r["for"]): continue
        got = sorted((by[c] for c in cases(r, by)), key=lambda c: c["date"], reverse=True)
        near = [c for c in got if not area or area in c["for"]] or got
        ok = [c for c in near if c.get("case") == "right"]; no = [c for c in near if c not in ok]
        word = lambda cs: "; ".join(f"{c['id']} {c.get('gist') or c['tag']}" for c in cs[:examples])
        print(f"- {r['id']} **{r['tag']}** {r['what']}\n  Ask: {r['ask']}\n  Seen {len(got)}x. Went wrong: {word(no) or '-'}" + (f"\n  Went right: {word(ok)}" if ok else ""))


def near(recs, i):
    """Ideas one step from i: linked by hand, or seen together in one incident (those grow by themselves as feedback is saved)."""
    by = {r["id"]: r for r in recs}; me = by[i]; mine = set(cases(me, by)); out = {}
    for r in (r for r in recs if r["kind"] == "idea" and r["id"] != i):
        why = [w for a, b, w in ((me, r, "this helps it"), (r, me, "it helps this")) if ["helps", b["id"]] in a.get("links", [])]
        if ["against", r["id"]] in me.get("links", []) or ["against", i] in r.get("links", []): why.append("PULLS AGAINST: don't overdo the fix")
        both = [f"{c} {by[c]['tag']}" for c in cases(r, by) if c in mine]
        if both: why.append(f"seen together {len(both)}x: " + "; ".join(both[:3]))
        if why: out[r["id"]] = why
    return out


def chain(recs, i):
    by = {r["id"]: r for r in recs}
    if by.get(i, {}).get("kind") != "idea": sys.exit(f"{i} is not an idea")
    print(f"{i} {by[i]['tag']}\n  Ask: {by[i]['ask']}"); first = near(recs, i); seen = {i, *first}
    for a, why in sorted(first.items(), key=lambda x: -len(x[1])):
        print(f"  -> {a} {by[a]['tag']}  ({' | '.join(why)})\n       Ask: {by[a]['ask']}")
        for b, w in near(recs, a).items():
            if b not in seen: seen.add(b); print(f"       -> {b} {by[b]['tag']}  ({' | '.join(w)})")


def live(recs):
    """What lookups see: retired records are hidden, with the links to them. They stay in the file, and `get` still opens them."""
    off = {r["id"] for r in recs if r.get("retired")}
    off |= {to for r in recs if r["id"] not in off for rel, to in r.get("links", []) if rel == "replaces" and to[0] in "flt"}  # an outdated fact, lesson or trait
    return [{**r, "links": [l for l in r["links"] if l[1] not in off]} if r.get("links") else r for r in recs if r.get("id") not in off] if off else recs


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


def sleep(recs):
    """Reports, never changes. Each line is a question for the user or a link to add."""
    word = lambda r: {w for w in re.findall(r"\w+", " ".join(str(r.get(k, "")) for k in ("tag", "what", "said", "gist")).lower()) if len(w) > 3}
    pool = [(r, word(r)) for r in recs if r.get("type") not in ("review", "prediction")]; pairs = []
    for n, (a, x) in enumerate(pool):
        for b, y in pool[n + 1:]:
            if (a["kind"], a.get("type"), a.get("part")) == (b["kind"], b.get("type"), b.get("part")) and min(len(x), len(y)) >= 4 \
                    and ["replaces", b["id"]] not in a.get("links", []) and ["replaces", a["id"]] not in b.get("links", []):
                same = len(x & y) / min(len(x), len(y))
                if same >= ALIKE: pairs.append((same, a, b))
    print("## Look-alikes: read both with get. Merge only if they are the same incident; two cases of one idea stay two")
    for same, a, b in sorted(pairs, key=lambda x: -x[0]): print(f"- {same:.0%}  {a['id']} {a['tag']}  |  {b['id']} {b['tag']}")
    if not pairs: print("none")
    tied = {to for r in recs for _, to in r.get("links", [])} | {r["id"] for r in recs if r.get("links")}
    lost = [r for r in recs if r.get("type") in ("verdict", "fault", "test") and r["id"] not in tied and r.get("outcome") not in ("approved", "liked")]
    print("\n## Lessons under no idea (plain approvals and review counts left out: they need none)"); [print(line(r)) for r in lost] or print("none")
    print("\n## Led us wrong: ask the user whether to retire, reword or keep"); by = {r["id"]: r for r in recs}; n = 0
    wrong = collections.defaultdict(list)
    for r in recs:
        for rel, to in r.get("links", []):
            if rel == "misled_by" and to in by: wrong[to].append(r["id"])
        if r.get("status") == "reverted": wrong[r["id"]].append("reverted by the user")
    for i, why in wrong.items(): print(f"- {i} {by[i]['tag']}: {', '.join(why)}")
    if not wrong: print("none recorded")
    cry = collections.Counter(i for p in recs if p.get("status") == "revealed" for i in outcome(p, recs)["false"])
    for i, k in cry.items():
        if k > 1: print(f"- {i} {by[i]['tag']}: we expected this complaint {k}x and the user did not raise it. We may lean on it too much; that doesn't make the idea wrong")


def veil(recs):
    """A sealed guess shows that it exists, not what it says: read early, it would sway the user or the work."""
    return [{k: v for k, v in r.items() if k != "guess"} if r.get("status") == "sealed" else r for r in recs]


def outcome(p, recs):
    """Guess against verdict, by idea. Computed from the records each time, so nobody grades it by hand."""
    by = {r["id"]: r for r in recs}; ver = [by[to] for rel, to in p.get("links", []) if rel == "about"]; ids = {v["id"] for v in ver if v.get("case") == "wrong"}
    said = {r["id"] for r in recs if r["kind"] == "idea" and any(rel == "proven_by" and to in ids for rel, to in r.get("links", []))}
    told = {c["idea"]: c for c in p["guess"]["complaints"]}
    real = next((v["score"] for v in reversed(ver) if v.get("score") is not None), None)
    old = [r["score"] for r in recs[:recs.index(p)] if r.get("type") in ("verdict", "score") and r.get("score") is not None and set(r["for"]) & {*p["for"], "all"}]
    return {"score": real, "last": old[-1] if old else None, "hit": sorted(said & set(told)), "surprise": sorted(said - set(told)), "false": sorted(set(told) - said)}


def surprises(recs, area=None):
    out = {}
    for p in recs:
        if p.get("status") == "revealed" and (not area or area in p["for"] or "all" in p["for"]):
            for i in outcome(p, recs)["surprise"]: out.setdefault(i, []).append(p)
    return out


def hint(i, s): return f"{i} was strong and unexpected ({s:.2f}). Ask the user whether it is a core memory; if yes: {COMMAND} core {i} --said \"their words\""


def reveal(p, recs):
    by = {r["id"]: r for r in recs}; o = outcome(p, recs); g = p["guess"]; sure = {c["idea"]: c for c in g["complaints"]}
    print(f"{p['id']} {p['what']}\n  score: guessed {g['score']:g}, user {'gave none' if o['score'] is None else format(o['score'], 'g')}" + (f" ('same as last time' would say {o['last']:g})" if o["last"] is not None else ""))
    for k, name in (("hit", "expected"), ("false", "guessed, not raised")):
        for i in o[k]: print(f"  {name}: {i} {by[i]['tag']}: {sure[i]['what']} ({sure[i]['sure']:g} % sure)")
    for i in o["surprise"]: print(f"  SURPRISE: {i} {by[i]['tag']}. " + ("Seen once: a maybe, not a rule." if len(surprises(recs)[i]) < 2 else f"Surprised us {len(surprises(recs)[i])}x: a blind spot, tell the user."))
    if g.get("why"): print(f"  why: {g['why']}")
    s = strengths(recs); print("\n".join(hint(to, s.get(to, 0)) for rel, to in p.get("links", []) if rel == "about" and s.get(to, 0) >= CORE_HINT and not by[to].get("core")))


def altered(name, recs):
    """The judge is protected: a verdict that is in the project's git keeps its words, and a guess stays as it was made."""
    copy = MIRROR.get(name)
    if not copy or not copy.exists(): return []
    old = subprocess.run(["git", "-C", str(copy.parent), "show", f"HEAD:./{copy.name}"], capture_output=True, text=True)
    return [f"committed: {x}" for x in rewritten(take(old.stdout, name), recs)] if not old.returncode else []


def line(r):
    head = r.get("outcome") or r.get("status") or r.get("type") or r["source"]
    return f"{r['id']}  [{head}] {r['tag']}  ({', '.join([r['part']] if r.get('part') else []) or 'general'}; {', '.join(r.get('cues', []))})"


def show(r, recs):
    print(line(r))
    for f in ("date", "at", "what", "gist", "ask", "said", "lesson", "source", "test", "where", "score", "felt", "felt_why", "seen", "core", "general", "when", "only_here", "fails", "changes", "used", "sample", "decided", "guess", "retired", "into"):
        if r.get(f) not in (None, "", []): print(f"    {f}: {r[f]}")
    n = results(recs).get(r["id"])
    if n: print(f"    results: helped {n[0]}, misled {n[1]}")
    by = {x["id"]: x for x in recs}
    for rel, to in r.get("links", []): print(f"    {rel} -> {to}" + (f"  {by[to]['tag']}" if to in by else ""))
    for x in recs:
        for rel, to in x.get("links", []):
            if to == r["id"]: print(f"    {RELS[rel]} <- {x['id']}  {x['tag']}")


def pick(recs, a):
    area = getattr(a, "area", None)
    return [r for r in recs if (not area or area in r["for"] or "all" in r["for"]) and (not getattr(a, "kind", None) or r["kind"] == a.kind)
            and (not getattr(a, "type", None) or r.get("type") == a.type) and (not getattr(a, "part", None) or r.get("part") == a.part)
            and all(any(c.lower() in x.lower() for x in r.get("cues", []) + [r.get("part", ""), r["tag"]]) for c in (getattr(a, "cue", None) or []))]


def brief(recs, a):
    mine = pick(recs, argparse.Namespace(area=a.area))
    live = [r for r in mine if r["kind"] == "rule" and r["status"] in ("approved", "kept")]
    print(f"# Memory for {a.area or 'every area'}" + (f", {a.part}" if a.part else ""))
    core = [r for r in recs if r.get("core")]
    if core: print("\n## Core memories: they hold for every job"); [print(f"- {r['id']} {r['what']}" + (f" User: {r['said']}" if r.get("said") else "") + (f" Lesson: {r['lesson']}" if r.get("lesson") else "")) for r in core]
    print("\n## General ideas: ask each question of the whole work, start to end"); ideas(recs, a.area)
    single = [r for r in mine if r["kind"] == "lesson"]
    if single: print("\n## Lessons from single cases"); [print(f"- {r['id']} {r['what']}") for r in single]
    print("\n## Rules"); [print(f"- {r['id']} {r['what']}") for r in live] or print("- none approved yet")
    print("\n## Facts"); [print(f"- {r['id']} {r['what']} ({r['source']})") for r in mine if r["kind"] == "fact" and not any(rel == "about" and to.startswith("i") for rel, to in r.get("links", []))]
    ev = [r for r in mine if r["kind"] == "event" and r.get("type") in ("verdict", "fault", "test")]
    def section(title, rs):
        if rs: print(f"\n## {title}"); [print(line(r)) for r in rs]
    by = {r["id"]: r for r in recs}; odd = surprises(recs, a.area)
    if odd: print("\n## Blind spots: the user raised these and we had not predicted them. Check them first"); [print(f"- {i} {by[i]['tag']} ({len(ps)}x: {', '.join(p['id'] for p in ps)}). Ask: {by[i]['ask']}") for i, ps in odd.items()]
    if a.part: section("Said about this part", [r for r in ev if r.get("part") == a.part and r["type"] != "fault"])
    print("\nOpen what fits: memory.py get ID... More: memory.py tags --cue C, or find \"words\". Three lookups at most.")


def parts(recs):
    return list(dict.fromkeys(r["part"] for r in sorted(recs, key=lambda r: r["date"]) if r.get("part")))


def idle(recs):
    vs = parts(recs); out = []
    for r in recs:
        if r["kind"] == "rule" and r["status"] in ("approved", "kept"):
            last = max([vs.index(v) for v in r.get("used", []) + [r.get("part")] if v in vs], default=-1)
            if len(vs) - 1 - last >= IDLE_PARTS: out.append(r)
    return out


def stats(recs):
    print(f"{'part':14s} {'score':>12s} {'verdicts':>8s} {'rejected':>8s} {'reviews':>7s} {'found':>8s} {'missed':>9s} {'catch rate':>10s}")
    for v in parts(recs):
        m = [r for r in recs if r.get("part") == v]; ver = [r for r in m if r.get("type") == "verdict"]; rev = [r for r in m if r.get("type") == "review"]
        known = [r["fails"] for r in rev if r.get("fails") is not None]; missed = sum(r.get("type") == "fault" for r in m)
        rate = f"{sum(known) / (sum(known) + missed):.0%}" if known and sum(known) + missed else "-"
        sc = [f"{r['score']:g}" for r in m if r.get("score") is not None]
        print(f"{v:14s} {' > '.join(sc) or '-':>12s} {len(ver):8d} {sum(r['outcome'] == 'rejected' for r in ver):8d} {len(rev) or '-':>7} {sum(known) if known else '-':>8} {missed:9d} {rate:>10s}")
    print("found = faults our own checks found; missed = faults only the user found; catch rate = found / both. '-' = rounds not logged with counts.")
    c = collections.Counter(to for r in recs for rel, to in r.get("links", []) if rel == "missed_by")
    print("\nfaults each check let through: " + (", ".join(f"{k[6:]} {n}" for k, n in c.most_common()) or "none"))
    rules = [r for r in recs if r["kind"] == "rule"]; s = collections.Counter(r["status"] for r in rules)
    print("rules: " + (", ".join(f"{k} {n}" for k, n in s.items()) or "none"))
    done = s["kept"] + s["reverted"] + s["rejected"]
    print(f"proposals that survived: {s['kept']} of {done} decided on a later part" if done else "proposals that survived: none judged yet")
    ps = [(p, outcome(p, recs)) for p in recs if p.get("status") == "revealed"]; n = {k: sum(len(o[k]) for _, o in ps) for k in ("hit", "surprise", "false")}
    print(f"\npredictions: {len(ps)} revealed, {sum(p.get('status') == 'sealed' for p in recs)} sealed" + (f"; complaints expected {n['hit']}, surprises {n['surprise']}, guessed but not raised {n['false']}" if ps else ""))
    for p, o in ps: print(f"  {p['id']} {p['part']} {p['what']}: guessed {p['guess']['score']:g}, user {o['score'] if o['score'] is not None else '-'}, last time {o['last'] if o['last'] is not None else '-'}; expected {len(o['hit'])}, surprises {len(o['surprise'])}, not raised {len(o['false'])}")
    both = [(abs(p["guess"]["score"] - o["score"]), abs(o["last"] - o["score"])) for p, o in ps if None not in (o["score"], o["last"])]
    if both: print(f"  average score error: ours {sum(a for a, _ in both) / len(both):.1f}, 'same as last time' {sum(b for _, b in both) / len(both):.1f} ({len(both)} scored). Ours must be the smaller one, or the memory isn't helping us predict.")
    for r in idle(recs): print(f"idle rule, ask the user: {line(r)}")


def search(name, words, keep):
    """Best match first, by the graph's full-text index, each with the lessons one link away. Only ids in keep are found or named."""
    words = " OR ".join('"' + w + '"' for w in re.findall(r"\w+", words))
    if not words or not STORE.exists(): return []
    c = connect()
    try: return rows(c, """CALL db.index.fulltext.queryNodes('words', $q) YIELD node AS n, score WHERE n.project = $p AND n.id IN $keep
        OPTIONAL MATCH (n)-[x]-(l:Lesson) WHERE l.project = $p AND NOT type(x) IN ['PART_OF', 'MISLED_BY'] AND l.id IN $keep
        WITH n, score, collect(DISTINCT l.id) AS near RETURN n.id AS id, n.group AS group, near ORDER BY score DESC, n.pos DESC""", q=words, p=name, keep=list(keep))
    finally: c.close()


def elsewhere(name, words, every):
    """[(project, record)], best first: general lessons of the other projects that at least MIN_WORDS words of this job match, moved by their results."""
    words = sorted({w.lower() for w in re.findall(r"\w+", words)}); keep = {f"{n}:{r['id']}": (n, r) for n, rs in every.items() if n not in (name, SHARED) for r in shown(rs) if r.get("general")}
    if not words or not keep: return []
    c = connect()
    try: hits = rows(c, """UNWIND $w AS w CALL (w) { CALL db.index.fulltext.queryNodes('general', '"' + w + '"') YIELD node, score RETURN node.key AS key, score }
        WITH key, count(*) AS n, sum(score) AS s WHERE key IN $keep AND n >= $min RETURN key, s ORDER BY s DESC, key""", w=words, keep=list(keep), min=MIN_WORDS)
    finally: c.close()
    n = won(every); return [keep[h["key"]] for h in sorted(hits, key=lambda h: -h["s"] * trust(n.get(h["key"], (0, 0))))]


def find(name, recs, q):
    by = {r["id"]: r for r in recs}; return [by[h["id"]] for h in search(name, q, by)][:12]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("--project"); s = p.add_subparsers(dest="cmd", required=True)
    PART = ["--part", *sorted({f"--{w}" for w in CALLED.values()} - {"--part"})]
    def filt(q):
        q.add_argument("--for", dest="area"); q.add_argument(*PART); return q
    b = filt(s.add_parser("brief")); fb = filt(s.add_parser("feedback")); fb.add_argument("words")
    t = filt(s.add_parser("tags")); t.add_argument("--cue", action="append"); t.add_argument("--kind", choices=KINDS); t.add_argument("--type", choices=TYPES)
    n = filt(s.add_parser("list")); n.add_argument("--kind", choices=KINDS); n.add_argument("--type", choices=TYPES); n.add_argument("--oldest", action="store_true"); n.add_argument("--all", action="store_true"); n.add_argument("--limit", type=int, default=20)
    filt(s.add_parser("said")); s.add_parser("find").add_argument("q"); s.add_parser("get").add_argument("ids", nargs="+")
    a = s.add_parser("add"); a.add_argument("kind", choices=KINDS); a.add_argument("--for", dest="area")
    for f in ("tag", "what"): a.add_argument("--" + f, required=True)
    a.add_argument("--ask"); a.add_argument("--gist"); a.add_argument("--case", choices=["right", "wrong"]); a.add_argument("--idea", action="append", default=[])
    a.add_argument(*PART)
    for f in ("said", "lesson", "test", "where", "sample", "date"): a.add_argument("--" + f)
    a.add_argument("--type", choices=TYPES); a.add_argument("--outcome", choices=OUTCOMES); a.add_argument("--source", choices=SOURCES)
    a.add_argument("--cue", action="append", default=[]); a.add_argument("--link", action="append", default=[])
    a.add_argument("--score", type=float); a.add_argument("--felt", type=float); a.add_argument("--felt-why"); a.add_argument("--fails", type=int); a.add_argument("--changes", type=int)
    l = s.add_parser("link"); l.add_argument("id"); l.add_argument("rel", choices=RELS); l.add_argument("to")
    r = s.add_parser("rule"); r.add_argument("id"); r.add_argument("status", choices=STATUS[1:]); r.add_argument("--said", required=True)
    for x in (a, s.add_parser("reach")):
        if x is not a: x.add_argument("id")
        x.add_argument("--general"); x.add_argument("--when"); x.add_argument("--only-here")
    x = s.add_parser("core"); x.add_argument("id"); x.add_argument("--said", required=True); x.add_argument("--off", action="store_true")
    u = s.add_parser("used"); u.add_argument("id"); u.add_argument("part")
    s.add_parser("chain").add_argument("id")
    for c in ("check", "stats", "adopt", "mirror"): s.add_parser(c)
    g = s.add_parser("predict"); g.add_argument("--for", dest="area"); g.add_argument(*PART, required=True); g.add_argument("--of", required=True)
    v = s.add_parser("reveal"); v.add_argument("id"); v.add_argument("--verdict", action="append", required=True)
    s.add_parser("sleep"); x = s.add_parser("retire"); x.add_argument("id"); x.add_argument("--said", required=True); x.add_argument("--into")
    x = s.add_parser("restore"); x.add_argument("id"); x.add_argument("--said", required=True)
    s.add_parser("rebuild"); s.add_parser("ask").add_argument("question")
    o = p.parse_args()
    if o.cmd == "rebuild": rebuild(); return
    if o.cmd == "ask":
        try: [print(json.dumps(r, ensure_ascii=False, default=str)) for r in ask(o.question)]
        except ValueError as e: sys.exit(str(e))
        return
    name = clean(o.project) if o.project else project(os.getcwd())
    if o.cmd == "list" and (o.all or name):
        if o.limit < 0: p.error("--limit is 0 or more")
        got = newest([{**r, "from": n} for n, rs in load_all().items() if o.all or n == name for r in pick(shown(rs), o)])
        if o.oldest: got.reverse()
        cut = got[:o.limit or None]; [print(f"{when(r):<16}  {r['from'] + ':' if o.all else ''}{line(r)}") for r in cut] or print("nothing")
        if len(cut) < len(got): print(f"{len(cut)} of {len(got)}; --limit 0 shows all")
        return
    if not name: p.error("which project? Go to its folder, or give --project NAME")
    if o.cmd == "adopt": print(f"{adopt(name)} records in {name}"); return
    if o.cmd == "mirror": change(name, lambda rs: None, adopt=True); print("\n".join(map(str, copies(name)))); return
    known = AREAS.get(name)
    if known and getattr(o, "area", None) and not set(o.area.split(",") if o.cmd == "add" else [o.area]) <= set(known): p.error(f"--for must be from {', '.join(known)}")
    if o.cmd in ("add", "predict") and not o.area:
        if known: p.error("--for is required here")
        o.area = "all"
    def save(fn): return change(name, fn)
    def far(rel, to):
        if rel in EVIDENCE and ":" in to and not to.startswith("check:"):
            try: verdict(to)
            except ValueError as e: sys.exit(f"not saved: {e}")
    raw = load(name); recs = veil(raw if o.cmd == "get" else live(raw))

    def one(rs, i):
        hit = [r for r in rs if r["id"] == i]
        return hit[0] if hit else sys.exit(f"no record {i}")
    if o.cmd == "brief":
        if known and not o.area: p.error("brief needs --for")
        brief(recs, o)
    elif o.cmd == "feedback":
        print("# Three questions, strict to loose. The same few words prove nothing: compare what failed, not the part or the object.\n1. Is it the SAME fault as a case below? Then it came back: find out why it got through."
              "\n2. Is it the same KIND of fault? Then the fix that worked there may work here.\n3. Which IDEA is it closest to, compared with the others?\n"); ideas(recs, o.area, 99)
        print("\n# Shares words with"); [print(line(r)) for r in [x for x in find(name, recs, o.words) if x["kind"] == "event"][:6]] or print("none")
        print("\nNow: 1. save it (add event --type verdict --said ... --gist \"what failed, no part or object named\" --case wrong|right --idea ID, every idea it shows). 2. Ask its question, and those of the chain it prints, of the WHOLE work; list every place that fails."
              "\n3. Fix the named issue and those places in one pass. 4. Tell the user the idea and what else you found. No new rule for one incident.")
    elif o.cmd == "said":
        for r in pick(recs, o):
            if r.get("type") == "verdict": print(f"- {r['date']} | {r.get('part') or 'all parts'} | {r['what']} | {r['outcome']}: {r['said']}" + (f" | {r['lesson']}" if r.get("lesson") else ""))
    elif o.cmd == "chain": chain(recs, o.id)
    elif o.cmd == "tags": [print(line(r)) for r in pick(recs, o)] or print("nothing")
    elif o.cmd == "find": [print(line(r)) for r in find(name, recs, o.q)] or print("nothing")
    elif o.cmd == "get": [show(one(recs, i), recs) for i in o.ids]
    elif o.cmd == "stats": stats(recs)
    elif o.cmd == "check":
        bad = problems(raw, name) + altered(name, raw) + differs(name, raw); print("\n".join(bad) or f"ok: {len(recs)} records"); sys.exit(bool(bad))
    elif o.cmd == "add":
        d = {"id": None, "kind": o.kind, "type": o.type, "date": o.date or datetime.date.today().isoformat(), "part": o.part, "for": o.area.split(","), "cues": o.cue,
             "tag": o.tag, "what": o.what, "ask": o.ask, "gist": o.gist, "case": o.case, "said": o.said, "outcome": o.outcome, "lesson": o.lesson, "score": o.score, "felt": o.felt, "felt_why": o.felt_why, "fails": o.fails, "changes": o.changes, "test": o.test, "where": o.where,
             "sample": o.sample, "source": o.source or ("user" if o.type in ("verdict", "score") else "measured" if o.kind == "event" else "ours" if o.kind == "lesson" else None),
             "status": "waiting" if o.kind == "rule" else None, "links": [x.split("=", 1) if "=" in x else sys.exit("--link REL=TARGET") for x in o.link]}
        for l in d["links"]: far(*l)
        if o.kind == "trait": sys.exit("a trait is saved with the remember tool (kind trait), always for all projects")
        if o.type == "verdict" and o.score is None and o.felt is None and not o.felt_why: sys.exit("not saved: " + NO_MARK.format("--score", "--felt", "--felt-why"))
        try: o.kind not in LESSONS or name == SHARED or reach(d, name, raw, o.general, o.when, o.only_here)
        except ValueError as e: sys.exit(str(e))
        plain = o.idea == ["none"]
        if o.type in ("verdict", "fault") and (not o.idea or plain and (o.type == "fault" or o.outcome not in ("approved", "liked"))):
            sys.exit("not saved: which general idea is this? Run: memory.py feedback \"their words\", then add --idea ID (\"none\" only for plain approval)")
        if o.type in ("verdict", "fault") and not plain and not (o.gist and o.case): sys.exit("not saved: add --gist, what failed or worked without naming the part or the object, and --case wrong or right (this case, not the whole piece)")
        def new(rs):
            d["id"] = f"{KINDS[o.kind]}{max([int(x['id'][1:]) for x in rs if x['kind'] == o.kind], default=0) + 1:03d}"
            rs.append({k: v for k, v in d.items() if v not in (None, [])})
            for i in [] if plain else o.idea:
                if one(rs, i)["kind"] != "idea": sys.exit(f"{i} is not an idea")
                one(rs, i).setdefault("links", []).append(["proven_by", d["id"]])
            return d["id"]
        print(n := save(new)); s = strengths(load(name)).get(n, 0)
        if s >= CORE_HINT: print(hint(n, s))
        for i in [] if plain else o.idea: print(); chain(live(load(name)), i)
    elif o.cmd == "sleep": sleep(recs)
    elif o.cmd == "retire": save(lambda rs: retire(rs, one(rs, o.id), one(rs, o.into) if o.into else None, o.said))
    elif o.cmd == "restore": save(lambda rs: restore(rs, one(rs, o.id), o.said))
    elif o.cmd == "predict":
        try: guess = json.load(sys.stdin)
        except ValueError as e: sys.exit(f"not saved: stdin is not JSON ({e})")
        def f(rs):
            n = f"e{max([int(x['id'][1:]) for x in rs if x['kind'] == 'event'], default=0) + 1:03d}"
            rs.append({"id": n, "kind": "event", "type": "prediction", "date": datetime.date.today().isoformat(), "part": o.part, "for": [o.area], "cues": ["prediction"],
                       "tag": "guess made before the verdict", "what": o.of, "guess": guess, "status": "sealed", "source": "guess"}); return n
        print(f"{save(f)} sealed. Tell the user a guess is saved, not what it says. After their verdict: reveal")
    elif o.cmd == "reveal":
        def f(rs):
            x = one(rs, o.id)
            if x.get("status") != "sealed": sys.exit(f"{o.id} is not a sealed prediction")
            for i in o.verdict:
                w = one(rs, i)
                if w.get("type") != "verdict" or w.get("part") != x["part"]: sys.exit(f"{i} is not a verdict on {x['part']}")
                if int(i[1:]) < int(x["id"][1:]): sys.exit(f"{i} was saved before the guess: that is no prediction")
                x.setdefault("links", []).append(["about", i])
            x["status"] = "revealed"
        save(f); now = live(load(name)); reveal(one(now, o.id), now)
    elif o.cmd == "link": far(o.rel, o.to); save(lambda rs: one(rs, o.id).setdefault("links", []).append([o.rel, o.to]))
    elif o.cmd == "reach":
        def f(rs):
            x = one(rs, o.id)
            if x["kind"] not in LESSONS: sys.exit(f"{o.id} is not an idea, lesson or rule")
            try: reach(x, name, rs, o.general, o.when, o.only_here)
            except ValueError as e: sys.exit(str(e))
        save(f)
    elif o.cmd == "core":
        def f(rs):
            x = one(rs, o.id)
            if x.get("retired") or x.get("type") == "prediction": sys.exit(f"{o.id} can't be a core memory")
            if o.off: x.pop("core", None) or sys.exit(f"{o.id} is not a core memory")
            else: x["core"] = f"{datetime.date.today()}: {o.said}"
            x.setdefault("decided", []).append(f"{datetime.date.today()} {'no longer core' if o.off else 'core'}: {o.said}")
        save(f)
    elif o.cmd == "used":
        def f(rs):
            x = one(rs, o.id); x["used"] = sorted(set(x.get("used", []) + [o.part]))
            if x["kind"] != "rule": sys.exit(f"{o.id} is not a rule")
        save(f)
    elif o.cmd == "rule":
        def f(rs):
            x = one(rs, o.id)
            if x["kind"] != "rule": sys.exit(f"{o.id} is not a rule")
            if o.status in ("kept", "reverted") and x["status"] not in ("approved", "kept"): sys.exit(f"{o.id} was never approved")
            x["status"] = o.status; x.setdefault("decided", []).append(f"{datetime.date.today()} {o.status}: {o.said}")
        save(f)


if __name__ == "__main__":
    own_python(); main()
