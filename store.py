"""The graph in Relate, its plain copies and the lock: the only file that knows how the memory is kept.
Every program opens the graph for a moment. Many may read at once; writers wait for each other in change()."""
import collections, copy, datetime, fcntl, hashlib, json, os, shutil, subprocess, sys, time

import records, settings

RENAME = {"for": "areas", "tag": "title"}  # easier names in Cypher
WORDS = ["title", "what", "lesson", "gist", "ask", "said", "cues"]


def parse(text): return [json.loads(l) for l in text.splitlines() if l.strip()]
def swap(recs, a, b): return [{b if k == a else k: v for k, v in r.items()} for r in recs] if a != b else recs
def plain(recs, name): return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in swap(recs, "part", settings.CALLED.get(name, "part")))
def take(text, name): return swap(parse(text), settings.CALLED.get(name, "part"), "part")
def sha(text): return hashlib.sha256(text.encode()).hexdigest()


def write(path, text):
    """All or nothing: a crash half way leaves the old file."""
    path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_suffix(".tmp"); tmp.write_text(text, encoding="utf-8"); tmp.replace(path)


def mend(held):
    """A program that is killed while it saves can leave a graph that doesn't open, though nothing in it is lost (measured: 34 of 320 kills). Both causes have a cure that touches no record:
    a half-written list of the indexes, which Relate itself says to delete because the next save writes it anew, and a log that was only just begun, which opening for writing clears.
    held: the caller has the lock already. If this doesn't help, connect() says what does."""
    import relate
    try:
        with open(settings.STORE.parent / ".write.lock", "w") as lock:
            if not held: fcntl.flock(lock, fcntl.LOCK_EX)
            try: relate.connect(str(settings.STORE), read_only=True).close(); return  # another program was first
            except relate.Error as e:
                if "schema mirror" in str(e): shutil.rmtree(settings.STORE / ".relate/schema", ignore_errors=True)
            relate.connect(str(settings.STORE)).close()
    except (relate.Error, OSError): pass


def connect(read=True, store=None):
    import relate
    failed = 0
    for n in range(50):
        try: c = relate.connect(str(store or settings.STORE), read_only=read); break
        except relate.Error as e:
            if "locked" not in str(e):
                failed += 1
                if store or failed > 2: sys.exit(f"Relate can't open {settings.STORE}: {e}\nNothing is lost: the copies in {settings.DATA} hold every record. Tell the user; `memory.py rebuild` builds the graph again from them")
                mend(held=not read); continue  # only change() opens for writing, and it holds the lock
            if n == 49: sys.exit("the memory is busy: another program holds the graph open")
            time.sleep(.1)
    if not read:
        for q in ("CREATE CONSTRAINT record_key IF NOT EXISTS FOR (n:Record) REQUIRE n.key IS UNIQUE",
                  "CREATE FULLTEXT INDEX words IF NOT EXISTS FOR (n:Record) ON EACH [" + ", ".join("n." + w for w in WORDS) + "] OPTIONS {indexConfig: {`fulltext.analyzer`: 'english'}}",
                  "CREATE FULLTEXT INDEX general IF NOT EXISTS FOR (n:Record) ON EACH [n.general, n.when] OPTIONS {indexConfig: {`fulltext.analyzer`: 'english'}}"): c.execute(q)
    return c


def rows(c, text, **params): return [dict(r) for r in c.execute(text, params)]


def names():
    if not settings.STORE.exists(): return []
    c = connect()
    try: return [r["n"] for r in rows(c, "MATCH (p:Project) WHERE EXISTS { (:Record {project: p.name}) } RETURN p.name AS n ORDER BY n")]
    finally: c.close()


def node(name, pos, r):
    """A record as a node. Links become relationships; what Cypher can't hold (a guess, moved links) becomes text; `fields` keeps the order."""
    nested = lambda v: isinstance(v, dict) or isinstance(v, list) and any(isinstance(x, (list, dict)) for x in v)
    p = {RENAME.get(k, k): json.dumps(v, ensure_ascii=False) if nested(v) else v for k, v in r.items() if k != "links"}
    if r.get("chose") and "cues" not in r: p["cues"] = [r["chose"]]  # so that the words of a choice are found, without a new index in every graph there is; `fields` keeps it out of the record
    return {**p, "key": f"{name}:{r['id']}", "project": name, "pos": pos, "fields": list(r), "nested": [k for k, v in r.items() if k != "links" and nested(v)],
            "group": "lesson" if r["kind"] in settings.LESSONS else "verdict" if r.get("type") == "verdict" else "fact"}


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
    if not settings.STORE.exists(): return []
    c = connect()
    try: return get(c, name)
    finally: c.close()


def load_all():
    """{name: records} of every project, in one opening."""
    if not settings.STORE.exists(): return {}
    c = connect()
    try: return {r["n"]: get(c, r["n"]) for r in rows(c, "MATCH (p:Project) WHERE EXISTS { (:Record {project: p.name}) } RETURN p.name AS n ORDER BY n")}
    finally: c.close()


def copies(name): return [p for p in (settings.file(name), settings.MIRROR.get(name)) if p]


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
    what the user said is never rewritten. Then the plain copies are written; if that fails, the record is saved all the same, and the reply says so."""
    settings.STORE.parent.mkdir(parents=True, exist_ok=True); os.chmod(settings.STORE.parent, 0o700)
    with open(settings.STORE.parent / ".write.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX); c = connect(read=False)
        try:
            old = get(c, name); recs = copy.deepcopy(old); out = fn(recs)
            if not adopt:  # a copy that is taken over keeps the times it has
                was = {r["id"] for r in old}; now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
                for r in recs:
                    if r.get("id") not in was: r["at"] = now
            bad = records.problems(recs, name) + records.rewritten(old, recs)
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
        try:
            day = settings.BACKUP / f"{name}-{datetime.date.today()}.jsonl"  # as it was before the first change of the day
            if settings.file(name).exists() and not day.exists(): write(day, settings.file(name).read_text(encoding="utf-8"))
            for p in copies(name):
                if p == settings.file(name) or p.parent.is_dir(): write(p, text)
        except OSError as e: sys.exit(f"SAVED in the graph, so don't send it again. Only a plain copy could not be written: {e}. Tell the user; the next save writes the copies again")
    return out


def differs(name, recs):
    if not settings.STORE.exists(): return []
    c = connect()
    try: return [f"{p} differs in {', '.join(odd[:8])}" for p, odd in foreign(c, name, recs)]
    finally: c.close()


def adopt(name):
    c = connect(read=False) if not settings.STORE.exists() else connect()
    try: old = get(c, name); found = [p for p, _ in foreign(c, name, old)]
    finally: c.close()
    if not found: sys.exit(f"nothing to take over: every copy of {name} is ours")
    if len({p.read_text(encoding="utf-8") for p in found}) > 1: sys.exit("the copies differ from each other: " + ", ".join(map(str, found)) + ". Ask the user which one is right")
    new = take(found[0].read_text(encoding="utf-8"), name); lost = {r["id"] for r in old} - {r["id"] for r in new}
    if lost: sys.exit(f"not taken over: {found[0]} lacks {', '.join(sorted(lost))}")
    def f(rs): rs[:] = new; return len(new)
    return change(name, f, adopt=True)


def rebuild():
    """Every copy is checked before the graph is touched: stopping half way would leave the projects after the bad one out of the new graph."""
    bad, todo = [], []
    for name in sorted(p.stem for p in settings.DATA.glob("*.jsonl")):
        texts = {p: p.read_text(encoding="utf-8") for p in copies(name) if p.exists()}
        if len(set(texts.values())) > 1: bad.append(f"{name}: these copies differ, ask the user which one is right and put it in place of the other: {', '.join(map(str, texts))}"); continue
        try: recs = take(texts[settings.file(name)], name); bad += [f"{name}: {x}" for x in records.problems(recs, name)]
        except Exception as e: bad.append(f"{name}: {settings.file(name)} can't be read: {e!r}"); continue
        if recs: todo.append(name)
    if bad or not todo: sys.exit("nothing was changed. " + ("\n  ".join(["Put this right first:", *bad]) if bad else f"There are no copies in {settings.DATA} to build from"))
    aside = None
    if settings.STORE.exists(): aside = settings.STORE.with_name(f"graph-broken-{datetime.datetime.now():%Y%m%d-%H%M%S}"); settings.STORE.rename(aside)
    for name in todo: print(f"{name}: {adopt(name)} records")
    if aside: print(f"the old graph is in {aside}")


def ask(question):
    """Any question in Cypher. It runs on a copy in memory that holds only what may be shown, so it can neither change the memory nor open a sealed guess."""
    import relate
    c = connect(read=False, store=":memory:")
    try:
        every = {n: records.shown(rs) for n, rs in load_all().items()}; far = {f"{n}:{r['id']}" for n, rs in every.items() for r in rs}
        for name, recs in every.items():
            have = far | {r["id"] for r in recs}
            put(c, name, [], [{**r, "links": [l for l in r.get("links", []) if l[1] in have]} for r in recs])
        c.execute("MATCH (n:Record) REMOVE n.pos, n.fields, n.nested")
        return rows(c, question)
    except relate.Error as e: raise ValueError(str(e))
    finally: c.close()


def altered(name, recs):
    """The judge is protected: a verdict that is in the project's git keeps its words, and a guess stays as it was made."""
    copy = settings.MIRROR.get(name)
    if not copy or not copy.exists(): return []
    old = subprocess.run(["git", "-C", str(copy.parent), "show", f"HEAD:./{copy.name}"], capture_output=True, text=True)
    return [f"committed: {x}" for x in records.rewritten(take(old.stdout, name), recs)] if not old.returncode else []
