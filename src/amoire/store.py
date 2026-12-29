"""The graph in Relate, its plain copies and the lock: the only file that knows how the memory is kept.
Every program opens the graph for a moment. Many may read at once; writers wait for each other in change().

relate is imported where it is used: settings.own_python may first have to start us again with the Python that has it."""

from __future__ import annotations

import collections
import copy
import datetime
import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import TYPE_CHECKING, Any

import records
import settings
from records import Record

if TYPE_CHECKING:
    import relate

RENAME = {"for": "areas", "tag": "title"}  # easier names in Cypher
WORDS = ["title", "what", "lesson", "gist", "ask", "said", "cues"]
ENGLISH = "OPTIONS {indexConfig: {`fulltext.analyzer`: 'english'}}"
SCHEMA = [
    "CREATE CONSTRAINT record_key IF NOT EXISTS FOR (n:Record) REQUIRE n.key IS UNIQUE",
    f"CREATE FULLTEXT INDEX words IF NOT EXISTS FOR (n:Record) ON EACH [{', '.join('n.' + word for word in WORDS)}] {ENGLISH}",
    f"CREATE FULLTEXT INDEX general IF NOT EXISTS FOR (n:Record) ON EACH [n.general, n.when] {ENGLISH}",
]
PROJECTS = "MATCH (p:Project) WHERE EXISTS { (:Record {project: p.name}) } RETURN p.name AS n ORDER BY n"
TRIES, PAUSE_SECONDS = 50, 0.1  # how long a program waits for another one that holds the graph open
OURS = 50  # fingerprints of our own copies that are kept; a guess: with two, a copy put back by git or a sync blocked every save
MOST_ODD = 8  # ids named in a message about a copy that differs


# ---- the plain copies ----


def parse(text: str) -> list[Record]:
    """Only at \\n: splitlines() also splits at U+2028, which JSON leaves as it is inside a text."""
    return [json.loads(line) for line in text.split("\n") if line.strip()]


def renamed(recs: list[Record], old: str, new: str) -> list[Record]:
    return [{new if k == old else k: v for k, v in r.items()} for r in recs] if old != new else recs


def plain(recs: list[Record], name: str) -> str:
    """The text of a project's copy. It calls a part what the project calls it."""
    own = renamed(recs, "part", settings.CALLED.get(name, "part"))
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in own)


def take(text: str, name: str) -> list[Record]:
    return renamed(parse(text), settings.CALLED.get(name, "part"), "part")


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def write(path: Path, text: str) -> None:
    """All or nothing: a crash half way leaves the old file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    unfinished = path.with_suffix(".tmp")
    unfinished.write_text(text, encoding="utf-8")
    unfinished.replace(path)


def copies(name: str) -> list[Path]:
    return [path for path in (settings.file(name), settings.MIRROR.get(name)) if path]


def write_copies(name: str, text: str) -> None:
    own = settings.file(name)
    before = settings.BACKUP / f"{name}-{datetime.date.today()}.jsonl"  # as it was before the first change of the day
    if own.exists() and not before.exists():
        write(before, own.read_text(encoding="utf-8"))
    for path in copies(name):
        if path == own or path.parent.is_dir():
            write(path, text)


# ---- opening the graph ----


def lock_path() -> Path:
    return settings.STORE.parent / ".write.lock"


def schema_path() -> Path:
    return settings.STORE.parent / "schema.json"


def schema() -> int:
    """The format version of this memory; 0 for one written before versioning."""
    try:
        return int(json.loads(schema_path().read_text(encoding="utf-8"))["schema"])
    except (OSError, ValueError, KeyError, TypeError):
        return 0


def check_schema() -> None:
    found = schema()
    if found > settings.SCHEMA:
        sys.exit(
            f"not saved: this memory uses schema {found}, newer than this amoire ({settings.SCHEMA}). "
            "Upgrade amoire before writing to it"
        )


def write_schema() -> None:
    if schema() < settings.SCHEMA:
        write(schema_path(), json.dumps({"schema": settings.SCHEMA}, indent=2, ensure_ascii=False) + "\n")


def mend(held: bool) -> None:
    """A program that is killed while it saves can leave a graph that doesn't open, though nothing in it is lost
    (measured: 34 of 320 kills). Both causes have a cure that touches no record: a half-written list of the
    indexes, which Relate itself says to delete because the next save writes it anew, and a log that was only
    just begun, which opening for writing clears. held: the caller has the lock already.
    """
    import relate

    try:
        with open(lock_path(), "w") as lock:
            if not held:
                fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                relate.connect(str(settings.STORE), read_only=True).close()
                return  # another program was first
            except relate.Error as error:
                if "schema mirror" in str(error):
                    shutil.rmtree(settings.STORE / ".relate/schema", ignore_errors=True)
            relate.connect(str(settings.STORE)).close()
    except (relate.Error, OSError):
        pass  # connect() tries once more, and then says what does help


def not_lost() -> str:
    return (
        f"Nothing is lost: the copies in {settings.DATA} hold every record. Tell the user; `memory.py rebuild` builds "
        "the graph again from them"
    )


def has_graph() -> bool:
    """False for a new memory. Copies that hold records without a graph mean that it is gone, and that must not read
    as an empty memory: the agent would believe that nothing was ever learned.
    """
    if settings.STORE.exists():
        return True
    if any(path.stat().st_size for path in settings.DATA.glob("*.jsonl")):
        sys.exit(f"the graph {settings.STORE} is missing. {not_lost()}")
    return False


def connect(read: bool = True, store: str | None = None) -> relate.Connection:
    """Opens the graph, or store instead of it. Only change() opens for writing, and it holds the lock."""
    import relate

    failed = 0
    for attempt in range(TRIES):
        try:
            graph = relate.connect(str(store or settings.STORE), read_only=read)
            break
        except relate.Error as error:
            if "locked" not in str(error):
                failed += 1
                if store or failed > 2:
                    sys.exit(f"Relate can't open {settings.STORE}: {error}\n{not_lost()}")
                mend(held=not read)
                continue
            if attempt == TRIES - 1:
                sys.exit("the memory is busy: another program holds the graph open")
            time.sleep(PAUSE_SECONDS)
    if not read:
        for statement in SCHEMA:
            graph.execute(statement)
    return graph


def rows(graph: relate.Connection, text: str, **params: Any) -> list[dict[str, Any]]:
    return [dict(row) for row in graph.execute(text, params)]


# ---- records as nodes ----


def is_nested(value: object) -> bool:
    return isinstance(value, dict) or isinstance(value, list) and any(isinstance(x, (list, dict)) for x in value)


def node(name: str, pos: int, r: Record) -> dict[str, Any]:
    """A record as a node. Links become relationships; what Cypher can't hold (a guess, moved links) becomes text;
    `fields` keeps the order.
    """
    own = {k: v for k, v in r.items() if k != "links"}
    nested = [k for k, v in own.items() if is_nested(v)]
    out = {RENAME.get(k, k): json.dumps(v, ensure_ascii=False) if k in nested else v for k, v in own.items()}
    if r.get("chose") and "cues" not in r:
        # so that the words of a choice are found, without a new index in every graph there is; `fields` keeps it out
        # of the record
        out["cues"] = [r["chose"]]
    if r["kind"] in settings.LESSONS:
        group = "lesson"
    else:
        group = "verdict" if r.get("type") == "verdict" else "fact"
    return {
        **out,
        "key": f"{name}:{r['id']}",
        "project": name,
        "pos": pos,
        "fields": list(r),
        "nested": nested,
        "group": group,
    }


def get(graph: relate.Connection, name: str) -> list[Record]:
    links = collections.defaultdict(list)
    for link in rows(
        graph,
        "MATCH (a:Record {project: $p})-[l]->(b) WHERE type(l) <> 'PART_OF' RETURN a.id AS a, toLower(type(l)) AS rel, "
        "CASE WHEN b.project = $p THEN b.id ELSE b.key END AS b ORDER BY l.pos",
        p=name,
    ):
        links[link["a"]].append([link["rel"], link["b"]])

    def field(n: dict[str, Any], k: str) -> Any:
        if k == "links":
            return links[n["id"]]
        value = n[RENAME.get(k, k)]
        return json.loads(value) if k in n["nested"] else value

    nodes = rows(graph, "MATCH (n:Record {project: $p}) RETURN properties(n) AS n ORDER BY n.pos", p=name)
    return [{k: field(row["n"], k) for k in row["n"]["fields"]} for row in nodes]


def put(graph: relate.Connection, name: str, old: list[Record], recs: list[Record]) -> None:
    """Write what differs. The caller holds the transaction."""
    was = {r["id"]: (pos, r) for pos, r in enumerate(old)}
    now = {r["id"] for r in recs}
    new = [
        (pos, r)
        for pos, r in enumerate(recs)
        if was.get(r["id"]) != (pos, r) or list(was[r["id"]][1]) != list(r)  # the order of the fields counts too
    ]
    keys = [f"{name}:{r['id']}" for _, r in new]
    links = [
        {"a": f"{name}:{r['id']}", "rel": rel.upper(), "b": to if ":" in to else f"{name}:{to}", "pos": pos}
        for _, r in new
        for pos, (rel, to) in enumerate(r.get("links", []))
    ]
    steps = [
        ("MERGE (p:Project {key: $k}) SET p.name = $n", {"k": f"project:{name}", "n": name}),
        (
            "UNWIND $gone AS k MATCH (n:Record {key: k}) DETACH DELETE n",
            {"gone": [f"{name}:{i}" for i in was if i not in now]},
        ),
        (
            "UNWIND $rows AS r MERGE (n:Record {key: r.key}) SET n = r REMOVE n:Lesson:Verdict:Fact "
            "SET n:$(toUpper(left(r.group, 1)) + substring(r.group, 1))",
            {"rows": [node(name, pos, r) for pos, r in new]},
        ),
        ("UNWIND $keys AS k MATCH (n:Record {key: k})-[l]->() DELETE l", {"keys": keys}),
        (
            "UNWIND $keys AS k MATCH (n:Record {key: k}) WHERE n.part IS NOT NULL "
            "MERGE (v:Part {key: 'part:' + n.project + '/' + n.part}) SET v.name = n.part, v.project = n.project",
            {"keys": keys},
        ),
        ("MATCH (v:Part {project: $n}), (p:Project {name: $n}) MERGE (v)-[:PART_OF]->(p)", {"n": name}),
        (
            "UNWIND $keys AS k MATCH (n:Record {key: k}), (o) WHERE (o:Part AND o.key = 'part:' + n.project + '/' + n.part) "
            "OR (n.part IS NULL AND o:Project AND o.name = n.project) CREATE (n)-[:PART_OF]->(o)",
            {"keys": keys},
        ),
        ("UNWIND $l AS l WITH l WHERE l.b STARTS WITH 'check:' MERGE (k:Check {key: l.b})", {"l": links}),
        (  # a record in another project, maybe not loaded yet (rebuild)
            "UNWIND $l AS l WITH l WHERE NOT l.b STARTS WITH 'check:' AND NOT l.b STARTS WITH $own MERGE (:Record {key: l.b})",
            {"l": links, "own": f"{name}:"},
        ),
        (
            "UNWIND $l AS l MATCH (a:Record {key: l.a}), (b:Record|Check {key: l.b}) CREATE (a)-[x:$(l.rel)]->(b) SET x.pos = l.pos",
            {"l": links},
        ),
        ("MATCH (v:Part {project: $n}) WHERE NOT EXISTS { (:Record)-[:PART_OF]->(v) } DETACH DELETE v", {"n": name}),
    ]
    for statement, params in steps:
        graph.execute(statement, params)


# ---- reading ----


def names() -> list[str]:
    if not has_graph():
        return []
    with closing(connect()) as graph:
        return [row["n"] for row in rows(graph, PROJECTS)]


def load(name: str) -> list[Record]:
    if not has_graph():
        return []
    with closing(connect()) as graph:
        return get(graph, name)


def load_all() -> dict[str, list[Record]]:
    """{name: records} of every project, in one opening."""
    if not has_graph():
        return {}
    with closing(connect()) as graph:
        return {row["n"]: get(graph, row["n"]) for row in rows(graph, PROJECTS)}


def ask(question: str) -> list[dict[str, Any]]:
    """Any question in Cypher. It runs on a copy in memory that holds only what may be shown, so it can neither
    change the memory nor open a sealed guess.
    """
    import relate

    with closing(connect(read=False, store=":memory:")) as graph:
        try:
            every = {name: records.shown(recs) for name, recs in load_all().items()}
            far = {f"{name}:{r['id']}" for name, recs in every.items() for r in recs}
            for name, recs in every.items():
                have = far | {r["id"] for r in recs}
                kept = [{**r, "links": [link for link in r.get("links", []) if link[1] in have]} for r in recs]
                put(graph, name, [], kept)
            graph.execute("MATCH (n:Record) REMOVE n.pos, n.fields, n.nested")
            return rows(graph, question)
        except relate.Error as error:
            raise ValueError(str(error)) from error


# ---- copies that something else changed ----


def written(graph: relate.Connection, name: str) -> list[str]:
    """The fingerprints of the copies we wrote, the last one first."""
    found = rows(graph, "MATCH (p:Project {name: $n}) RETURN p.copy AS now, p.before AS before, p.ours AS ours", n=name)
    every = [sha for row in found for sha in (row["now"], row["before"], *(row["ours"] or [])) if sha]
    return list(dict.fromkeys(every))


def foreign(graph: relate.Connection, name: str, old: list[Record]) -> list[tuple[Path, list[str]]]:
    """Copies that hold something we neither wrote nor have: another program saved there."""
    ours = set(written(graph, name))
    have = {r["id"]: r for r in old}
    out = []
    for path in copies(name):
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        if sha(text) in ours:
            continue
        odd = [r["id"] for r in take(text, name) if have.get(r["id"]) != r]
        if odd:
            out.append((path, odd))
    return out


def differs(name: str, recs: list[Record]) -> list[str]:
    if not has_graph():
        return []
    with closing(connect()) as graph:
        return [f"{path} differs in {', '.join(odd[:MOST_ODD])}" for path, odd in foreign(graph, name, recs)]


def altered(name: str, recs: list[Record]) -> list[str]:
    """The judge is protected: a verdict that is in the project's git keeps its words, and a guess stays as it was
    made.
    """
    mirror = settings.MIRROR.get(name)
    if not mirror or not mirror.exists():
        return []
    command = ["git", "-C", str(mirror.parent), "show", f"HEAD:./{mirror.name}"]
    committed = subprocess.run(command, capture_output=True, text=True)
    if committed.returncode:  # not in git yet
        return []
    return [f"committed: {wrong}" for wrong in records.rewritten(take(committed.stdout, name), recs)]


# ---- writing ----


def warned(message: str) -> None:
    print(message, file=sys.stderr)


def change(
    name: str, fn: Callable[[list[Record]], Any], adopt: bool = False, warn: Callable[[str], object] = warned
) -> Any:
    """Read, change and write while no one else can. The graph takes the whole change or nothing, and only after
    reading it back; what the user said is never rewritten. Then the plain copies are written; if that fails, the
    record is saved all the same, and the reply says so.

    fn changes the list it gets; what it returns is returned here. adopt: a copy is taken over, so it keeps the
    times it has. warn: gets what the user has to know about a save that went well.
    """
    check_schema()
    if not adopt:
        has_graph()  # opening for writing would make an empty one in place of the lost one
    settings.STORE.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(settings.STORE.parent, 0o700)
    with open(lock_path(), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with closing(connect(read=False)) as graph:
            old = get(graph, name)
            recs = copy.deepcopy(old)
            out = fn(recs)
            if not adopt:
                stamp(old, recs)
            bad = records.problems(recs, name) + records.rewritten(old, recs) + records.secrets(recs, old)
            if not adopt:
                bad += [
                    f"{path} differs from amoire in {', '.join(odd[:MOST_ODD])}: something else wrote there. Ask the user "
                    "which one is right: `memory.py adopt` takes that copy over, `memory.py mirror` writes ours over it"
                    for path, odd in foreign(graph, name, old)
                ]
            if bad:
                sys.exit("not saved:\n  " + "\n  ".join(bad))
            text = commit(graph, name, old, recs)
        try:
            write_copies(name, text)
        except OSError as error:
            warn(
                f"SAVED in the graph, so don't send it again. Only a plain copy could not be written: {error}. "
                "Tell the user; the next save writes the copies again"
            )
        write_schema()
    return out


def stamp(old: list[Record], recs: list[Record]) -> None:
    """Every new record gets the time it was saved."""
    was = {r["id"] for r in old}
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    for r in recs:
        if r.get("id") not in was:
            r["at"] = now


def commit(graph: relate.Connection, name: str, old: list[Record], recs: list[Record]) -> str:
    """Writes the records in one transaction and reads them back. Returns the text for the copies."""
    text = plain(recs, name)
    graph.begin()
    try:
        put(graph, name, old, recs)
        if plain(get(graph, name), name) != text:
            raise RuntimeError("the graph gave back something else than was written")
        ours = list(dict.fromkeys([sha(text), *written(graph, name)]))[:OURS]
        graph.execute(
            "MATCH (p:Project {name: $n}) SET p.before = p.copy, p.copy = $h, p.ours = $ours",
            {"n": name, "h": sha(text), "ours": ours},
        )
        graph.commit()
    except BaseException as error:  # also Ctrl-C: whatever stops it, nothing half done may stay
        graph.rollback()
        sys.exit(f"not saved, the memory is as it was: {error}")
    return text


def adopt(name: str) -> int:
    """Takes over a copy that something else changed. Returns how many records it holds."""
    with closing(
        connect(read=settings.STORE.exists())
    ) as graph:  # opening for writing makes a graph where there is none
        old = get(graph, name)
        found = [path for path, _ in foreign(graph, name, old)]
    if not found:
        sys.exit(f"nothing to take over: every copy of {name} is ours")
    if len({path.read_text(encoding="utf-8") for path in found}) > 1:
        sys.exit(f"the copies differ from each other: {', '.join(map(str, found))}. Ask the user which one is right")
    new = take(found[0].read_text(encoding="utf-8"), name)
    lost = {r["id"] for r in old} - {r["id"] for r in new}
    if lost:
        sys.exit(f"not taken over: {found[0]} lacks {', '.join(sorted(lost))}")

    def replace(recs: list[Record]) -> int:
        recs[:] = new
        return len(new)

    return change(name, replace, adopt=True)


def mirror(name: str) -> list[Path]:
    """Writes our records over every copy. A copy that says something else is put into the backup folder first.
    Returns those saved ones.
    """
    ours = plain(load(name), name)
    now = f"{datetime.datetime.now():%Y%m%d-%H%M%S}"
    saved = []
    for n, path in enumerate(copies(name), 1):
        if path.exists() and (text := path.read_text(encoding="utf-8")) != ours:
            saved.append(settings.BACKUP / f"{name}-replaced-{now}-{n}.jsonl")
            write(saved[-1], text)
    change(name, lambda recs: None, adopt=True, warn=sys.exit)  # writing the copies is all this is for
    return saved


def rebuild() -> None:
    """Every copy is checked before the graph is touched: stopping half way would leave the projects after the bad
    one out of the new graph.
    """
    bad, todo = [], []
    for name in sorted(path.stem for path in settings.DATA.glob("*.jsonl")):
        texts = {path: path.read_text(encoding="utf-8") for path in copies(name) if path.exists()}
        if len(set(texts.values())) > 1:
            bad.append(
                f"{name}: these copies differ, ask the user which one is right and put it in place of the other: "
                + ", ".join(map(str, texts))
            )
            continue
        try:
            recs = take(texts[settings.file(name)], name)
            bad += [f"{name}: {wrong}" for wrong in records.problems(recs, name) + records.secrets(recs, [])]
        except Exception as error:  # the file can hold anything: whatever is wrong with it goes on the list
            bad.append(f"{name}: {settings.file(name)} can't be read: {error!r}")
            continue
        if recs:
            todo.append(name)
    if bad:
        sys.exit("nothing was changed. " + "\n  ".join(["Put this right first:", *bad]))
    if not todo:
        sys.exit(f"nothing was changed. There are no copies in {settings.DATA} to build from")
    aside = None
    if settings.STORE.exists():
        aside = settings.STORE.with_name(f"graph-broken-{datetime.datetime.now():%Y%m%d-%H%M%S}")
        settings.STORE.rename(aside)
    for name in todo:
        print(f"{name}: {adopt(name)} records")
    if aside:
        print(f"the old graph is in {aside}")
