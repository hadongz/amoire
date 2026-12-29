"""amoire's memory: general ideas, each with the incidents that taught it, not pages of text. A graph in Relate (data/graph),
the same for every agent app (server.py, over MCP) and this command.

The project is the git repository you are in, or --project NAME before the command. --project shared: true of the user everywhere.
A part is one piece of the work: a feature, a page, a chapter. An area is a side of it: design, code, tests.

Agents with MCP have recall, feedback and remember, and need no shell. This command does the same and more.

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
  memory.py add lesson  --tag T --what W --check "yes/no question about the finished work that shows it was followed?" [--link proven_by=ID]     what to do differently, learned from one case; an idea needs two
  memory.py question ID "yes/no question?"            gives an older lesson its check, or a better one
  memory.py short ID "the lesson in fewer letters"    what the hook shows in every session instead of the whole; "" takes it out again
  memory.py add idea    --tag T --what "the general truth" --ask "question for the whole work" --source ours --link proven_by=ID (two cases, or the user said it)
        idea, lesson and rule also need: --general "said without this project's words" --when "the sign in a job that it applies", or --only-here "why not elsewhere"
  memory.py approve ID SCRIPT --said "the user's words"     at the level high (settings.json, "enforce") this script decides whether the work meets the
                                                      lesson. It ends with 0 if so, 1 if not. Changed, it needs approval again. "" as SCRIPT takes it back
  memory.py reach ID --general T --when W | --only-here WHY       change that later. Other projects see only the general ones, and only the text of --general
  gist: what failed or worked, without naming the part or the object, so a case is recognised in new surroundings.
        Same examples, three questions of different strictness: Hayes, Heit & Rotello 2014, doi 10.3389/fpsyg.2014.00529 (people, not agents)
  memory.py link ID REL TARGET                        REL: caused_by missed_by proven_by replaces about; between ideas: helps against
                                                      TARGET: an ID, or check:NAME for a step that checks the work. A fact or lesson may
                                                      also rest (proven_by, about) on a verdict of another project, as project:ID
  memory.py rule ID approved|rejected|kept|reverted --said "the user's words"     (kept/reverted: what happened)
Tidy up after each part. Nothing is deleted, and nothing changes without the user's yes:
  memory.py sleep                                     report only: look-alikes, lessons with no idea, memories that led us wrong
  memory.py link eNNN misled_by ID                    we followed ID and this went wrong: the only good reason to retire it
  memory.py link eNNN helped_by ID                    we followed ID and the user liked the result. Both are shown with the lesson. A help is also one more way to find it; being misled by it is not
  memory.py link ID corrects OLDER                    the newer record settles a point of the older one, which stays: every lookup then names what corrects it
  memory.py mark eNNN LESSON helped|misled|not_followed|did_not_fit|cant_tell --said "the user's words" | --why W     a verdict says something else of a lesson than
                                                      was true: this counts instead, the verdict stays as it is. The newest one counts
  memory.py mark eNNN score not_said --said "..." | --why W     the user never gave that number: it stays, marked so, and counts for nothing
  memory.py retire ID --said "the user's words" [--into ID]     hide it from every lookup; --into: a true duplicate, its links move to the one kept
  memory.py restore ID --said "the user's words"      undo
        Age or lack of use is no reason: that did worse than deleting nothing, retiring what led to bad results did better (Xiong et al., arXiv 2505.16067, agents, strict judge).
        Don't merge different lessons into a neat few: 12 rules gave +2.9 points, all 191 gave +9.5, on a strong model; a weak one did best with about 29 picked ones (IBM, arXiv 2611.26361).
        So keep every lesson, show the few that fit.
Look after it:
  memory.py check     every record complete, no broken link, no committed verdict altered (exit 1 on a problem)
  repair.py           (installed: amoire repair) older records with empty fields: an agent proposes what to fill in, the user chooses
  memory.py stats     per part: scores, reviews, faults our checks found and missed; per check: misses; lessons that were shown, not followed, and right; whether checks before showing held; how many titles were opened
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

from __future__ import annotations

import argparse
import contextlib
import datetime
import json
import os
import sys
from argparse import Namespace
from collections.abc import Iterable, Iterator

import enforce
import lookup
import records
import report
import settings
import store
import worth
from records import Record

LIST_LIMIT = 20
ALL_CASES = 99  # feedback here shows every case of an idea
MAX_ALIKE = 6
FEEDBACK_QUESTIONS = """# Three questions, strict to loose. The same few words prove nothing: compare what failed, not the part or the object.
1. Is it the SAME fault as a case below? Then it came back: find out why it got through.
2. Is it the same KIND of fault? Then the fix that worked there may work here.
3. Which IDEA is it closest to, compared with the others?
"""
FEEDBACK_STEPS = """
Now: 1. save it (add event --type verdict --said ... --gist "what failed, no part or object named" --case wrong|right --idea ID, every idea it shows). 2. Ask its question, and those of the chain it prints, of the WHOLE work; list every place that fails.
3. Fix the named issue and those places in one pass. 4. Tell the user the idea and what else you found. No new rule for one incident."""


# ---- the options ----


def day(text: str) -> str:
    return datetime.date.fromisoformat(text).isoformat()


def add_filters(parser: argparse.ArgumentParser, part: list[str]) -> argparse.ArgumentParser:
    parser.add_argument("--for", dest="area")
    parser.add_argument(*part)
    return parser


def add_kinds(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--kind", choices=settings.KINDS)
    parser.add_argument("--type", choices=settings.TYPES)


def add_reach(parser: argparse.ArgumentParser) -> None:
    for option in ("--general", "--when", "--only-here"):
        parser.add_argument(option)


def add_record_options(parser: argparse.ArgumentParser, part: list[str]) -> None:
    """Everything a new record can hold."""
    parser.add_argument("kind", choices=settings.KINDS)
    parser.add_argument("--for", dest="area")
    for option in ("--tag", "--what"):
        parser.add_argument(option, required=True)
    for option in ("--ask", "--check", "--gist"):
        parser.add_argument(option)
    parser.add_argument("--case", choices=["right", "wrong"])
    parser.add_argument("--idea", action="append", default=[])
    parser.add_argument(*part)
    for option in ("--said", "--lesson", "--test", "--where", "--sample"):
        parser.add_argument(option)
    parser.add_argument("--date", type=day)
    parser.add_argument("--type", choices=settings.TYPES)
    parser.add_argument("--outcome", choices=settings.OUTCOMES)
    parser.add_argument("--source", choices=settings.SOURCES)
    for option in ("--cue", "--link", "--corrects", "--still-true"):
        parser.add_argument(option, action="append", default=[])
    parser.add_argument("--score", type=float)
    parser.add_argument("--felt", type=float)
    parser.add_argument("--felt-why")
    parser.add_argument("--fails", type=int)
    parser.add_argument("--changes", type=int)
    add_reach(parser)


def arguments() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--project")
    commands = parser.add_subparsers(dest="cmd", required=True)
    part = ["--part", *sorted({f"--{word}" for word in settings.CALLED.values()} - {"--part"})]

    add_filters(commands.add_parser("brief"), part)
    add_filters(commands.add_parser("feedback"), part).add_argument("words")
    tags = add_filters(commands.add_parser("tags"), part)
    tags.add_argument("--cue", action="append")
    add_kinds(tags)
    list_parser = add_filters(commands.add_parser("list"), part)
    add_kinds(list_parser)
    list_parser.add_argument("--oldest", action="store_true")
    list_parser.add_argument("--all", action="store_true")
    list_parser.add_argument("--limit", type=int, default=LIST_LIMIT)
    add_filters(commands.add_parser("said"), part)
    commands.add_parser("find").add_argument("q")
    commands.add_parser("get").add_argument("ids", nargs="+")
    add_record_options(commands.add_parser("add"), part)
    link_parser = commands.add_parser("link")
    link_parser.add_argument("id")
    link_parser.add_argument("rel", choices=[*settings.RELS, "corrects"])
    link_parser.add_argument("to")
    rule_parser = commands.add_parser("rule")
    rule_parser.add_argument("id")
    rule_parser.add_argument("status", choices=settings.STATUS[1:])
    rule_parser.add_argument("--said", required=True)
    reach_parser = commands.add_parser("reach")
    reach_parser.add_argument("id")
    add_reach(reach_parser)
    question_parser = commands.add_parser("question")
    question_parser.add_argument("id")
    question_parser.add_argument("check")
    short_parser = commands.add_parser("short")
    short_parser.add_argument("id")
    short_parser.add_argument("text")
    approve_parser = commands.add_parser("approve")
    approve_parser.add_argument("id")
    approve_parser.add_argument("script")
    approve_parser.add_argument("--said", required=True)
    for name in ("check", "stats", "adopt", "mirror", "sleep"):
        commands.add_parser(name)
    retire = commands.add_parser("retire")
    retire.add_argument("id")
    retire.add_argument("--said", required=True)
    retire.add_argument("--into")
    restore = commands.add_parser("restore")
    restore.add_argument("id")
    restore.add_argument("--said", required=True)
    mark_parser = commands.add_parser("mark")
    mark_parser.add_argument("id")
    mark_parser.add_argument("about")
    mark_parser.add_argument("became", choices=[*settings.MARKS, "not_said"])
    mark_parser.add_argument("--said")
    mark_parser.add_argument("--why")
    commands.add_parser("rebuild")
    commands.add_parser("ask").add_argument("question")
    return parser


# ---- small helpers of the commands ----


@contextlib.contextmanager
def refusals(before: str = "") -> Iterator[None]:
    """A refusal by the rules ends this command with its message."""
    try:
        yield
    except ValueError as error:
        sys.exit(f"{before}{error}")


def one(recs: list[Record], i: str) -> Record:
    for r in recs:
        if r["id"] == i:
            return r
    sys.exit(f"no record {i}")


def print_lines(recs: Iterable[Record], empty: str = "nothing") -> None:
    report.print_or(map(records.line, recs), empty)


def check_far(rel: str, to: str) -> None:
    """A record of another project that something rests on must be a verdict there."""
    if rel in settings.EVIDENCE and ":" in to and not to.startswith("check:"):
        with refusals("not saved: "):
            lookup.verdict(to)


# ---- commands for all projects ----


def list_records(options: Namespace, name: str | None) -> None:
    found = records.newest(
        [
            {**r, "from": project}
            for project, recs in store.load_all().items()
            if options.all or project == name
            for r in lookup.pick(records.shown(recs), options)
        ]
    )
    if options.oldest:
        found.reverse()
    cut = found[: options.limit or None]
    report.print_or(
        (f"{records.when(r):<16}  {r['from'] + ':' if options.all else ''}{records.line(r)}" for r in cut), "nothing"
    )
    if len(cut) < len(found):
        print(f"{len(cut)} of {len(found)}; --limit 0 shows all")


def ask(question: str) -> None:
    with refusals():
        for row in store.ask(question):
            print(json.dumps(row, ensure_ascii=False, default=str))


# ---- commands that read one project: recs is what lookups may see, raw is everything ----


def brief(options: Namespace, name: str, recs: list[Record], raw: list[Record]) -> None:
    report.brief(recs, options)
    print('\nOpen what fits: memory.py get ID... More: memory.py tags --cue C, or find "words". Three lookups at most.')


def feedback(options: Namespace, name: str, recs: list[Record], raw: list[Record]) -> None:
    print(FEEDBACK_QUESTIONS)
    report.ideas(recs, options.area, ALL_CASES)
    print("\n# Shares words with")
    print_lines([r for r in lookup.find(name, recs, options.words) if r["kind"] == "event"][:MAX_ALIKE], "none")
    print(FEEDBACK_STEPS)


def said(options: Namespace, name: str, recs: list[Record], raw: list[Record]) -> None:
    for r in lookup.pick(recs, options):
        if r.get("type") == "verdict":
            lesson = f" | {r['lesson']}" if r.get("lesson") else ""
            print(f"- {r['date']} | {r.get('part') or 'all parts'} | {r['what']} | {r['outcome']}: {r['said']}{lesson}")


def get(options: Namespace, name: str, recs: list[Record], raw: list[Record]) -> None:
    every = records.veil(raw)  # also what is retired
    for i in options.ids:
        report.show(one(every, i), every)


def check(options: Namespace, name: str, recs: list[Record], raw: list[Record]) -> None:
    store.check_schema()
    bad = records.problems(raw, name) + store.altered(name, raw) + store.differs(name, raw)
    report.print_or(bad, f"ok: {len(recs)} records")
    sys.exit(bool(bad))


def stats(options: Namespace, name: str, recs: list[Record], raw: list[Record]) -> None:
    report.stats(recs, name, raw)


def sleep(options: Namespace, name: str, recs: list[Record], raw: list[Record]) -> None:
    report.sleep(recs)


def tags(options: Namespace, name: str, recs: list[Record], raw: list[Record]) -> None:
    print_lines(lookup.pick(recs, options))


def find(options: Namespace, name: str, recs: list[Record], raw: list[Record]) -> None:
    print_lines(lookup.find(name, recs, options.q))


def approve(options: Namespace, name: str, recs: list[Record], raw: list[Record]) -> None:
    """The records stay as they are: which script may run is a setting of this machine."""
    if options.script and one(recs, options.id)["kind"] not in settings.LESSONS:
        sys.exit(f"{options.id} is not an idea, lesson or rule")
    with refusals():
        print(enforce.approve(name, options.id, options.script, options.said))


# ---- add ----


def default_source(options: Namespace) -> str | None:
    if options.type in ("verdict", "score"):
        return "user"
    return {"event": "measured", "lesson": "ours"}.get(options.kind)


def new_record(options: Namespace) -> Record:
    """The record as it was given, still without its id. Empty fields are left out when it is saved."""
    links = [link.split("=", 1) if "=" in link else sys.exit("--link REL=TARGET") for link in options.link]
    return {
        "id": None,
        "kind": options.kind,
        "type": options.type,
        "date": options.date or datetime.date.today().isoformat(),
        "part": options.part,
        "for": options.area.split(","),
        "cues": options.cue,
        "tag": options.tag,
        "what": options.what,
        "ask": options.ask,
        "check": options.check,
        "gist": options.gist,
        "case": options.case,
        "said": options.said,
        "outcome": options.outcome,
        "lesson": options.lesson,
        "score": options.score,
        "felt": options.felt,
        "felt_why": options.felt_why,
        "fails": options.fails,
        "changes": options.changes,
        "test": options.test,
        "where": options.where,
        "sample": options.sample,
        "corrects": options.corrects,
        "source": options.source or default_source(options),
        "status": "waiting" if options.kind == "rule" else None,
        "links": links,
    }


def check_kind(options: Namespace) -> None:
    """Ends the command unless what this kind needs is there."""
    if options.kind == "lesson" and "?" not in (options.check or ""):
        sys.exit(settings.CHECK.format("--check"))
    if options.kind == "trait":
        sys.exit("a trait is saved with the remember tool (kind trait), always for all projects")
    if options.type != "verdict":
        return
    if options.score is None and options.felt is None and not options.felt_why:
        sys.exit("not saved: " + settings.NO_MARK.format("--score", "--felt", "--felt-why"))
    if not (options.gist or "").strip() or not (options.part or "").strip():
        sys.exit("not saved: " + settings.NAMED.format("--gist", "--part"))


def check_idea(options: Namespace) -> list[str]:
    """The ideas a verdict or fault shows, none for a plain approval. Ends the command if they were left out."""
    plain = options.idea == ["none"]
    if options.type in ("verdict", "fault"):
        approved = options.type == "verdict" and options.outcome in ("approved", "liked")
        if not options.idea or plain and not approved:
            sys.exit(
                'not saved: which general idea is this? Run: memory.py feedback "their words", then add --idea ID ("none" only for plain approval)'
            )
        if not plain and not (options.gist and options.case):
            sys.exit(
                "not saved: add --gist, what failed or worked without naming the part or the object, and --case wrong or right (this case, not the whole piece)"
            )
    return [] if plain else options.idea


def add(options: Namespace, name: str, recs: list[Record], raw: list[Record]) -> None:
    r = new_record(options)
    for rel, to in r["links"]:
        check_far(rel, to)
    check_kind(options)
    with refusals():
        if options.kind in settings.LESSONS and name != settings.SHARED:
            records.reach(r, name, raw, options.general, options.when, options.only_here)
        if options.kind != "event" or options.corrects or options.still_true:
            older = {
                "--link replaces=": [to for rel, to in r["links"] if rel == "replaces"],
                "--corrects": options.corrects,
                "--still-true": options.still_true,
            }
            rests_on = [to for rel, to in r["links"] if rel != "replaces"]
            lookup.settled(name, r, rests_on, store.load_all(), older)
    ideas = check_idea(options)

    def save(recs: list[Record]) -> str:
        r["id"] = records.next_id(recs, options.kind)
        recs.append({k: v for k, v in r.items() if v not in (None, [])})
        for i in ideas:
            idea = one(recs, i)
            if idea["kind"] != "idea":
                sys.exit(f"{i} is not an idea")
            idea.setdefault("links", []).append(["proven_by", r["id"]])
        return r["id"]

    print(store.change(name, save))
    now = store.load(name)
    for i in ideas:
        print()
        report.chain(records.live(now), i)
    outdated = lookup.ended(r, records.shown(now)) if options.type == "verdict" else []
    if outdated:
        print("\n" + settings.ENDED.format("--link replaces=ID", "--corrects ID"))
        print_lines(outdated)


# ---- commands that change one record: r. They run inside the save, so sys.exit here means that nothing is saved ----


def link(options: Namespace, r: Record, recs: list[Record], name: str) -> None:
    corrects = options.rel == "corrects"
    links = r.setdefault("corrects" if corrects else "links", [])
    new = options.to if corrects else [options.rel, options.to]
    if new in links:
        sys.exit(f"{options.id} already has this link")
    if corrects and r["date"] < one(recs, options.to)["date"]:
        sys.exit(f"not saved: {options.id} is older than {options.to}, and the newer one corrects the older one")
    links.append(new)


def reach(options: Namespace, r: Record, recs: list[Record], name: str) -> None:
    if r["kind"] not in settings.LESSONS:
        sys.exit(f"{options.id} is not an idea, lesson or rule")
    with refusals():
        records.reach(r, name, recs, options.general, options.when, options.only_here)


def question(options: Namespace, r: Record, recs: list[Record], name: str) -> None:
    if r["kind"] != "lesson":
        sys.exit(f"{options.id} is not a lesson; an idea has its own question")
    if "?" not in options.check:
        sys.exit(settings.CHECK.format("a check"))
    r["check"] = options.check


def short(options: Namespace, r: Record, recs: list[Record], name: str) -> None:
    if r["kind"] not in settings.LESSONS:
        sys.exit(f"{options.id} is not an idea, lesson or rule")
    r.pop("short", None)
    if options.text.strip():
        r["short"] = options.text.strip()


def rule(options: Namespace, r: Record, recs: list[Record], name: str) -> None:
    if r["kind"] != "rule":
        sys.exit(f"{options.id} is not a rule")
    if options.status in ("kept", "reverted") and r["status"] not in ("approved", "kept"):
        sys.exit(f"{options.id} was never approved")
    r["status"] = options.status
    r.setdefault("decided", []).append(f"{datetime.date.today()} {options.status}: {options.said}")


def restore(options: Namespace, r: Record, recs: list[Record], name: str) -> None:
    records.restore(recs, r, options.said)


def retire(options: Namespace, r: Record, recs: list[Record], name: str) -> None:
    records.retire(recs, r, one(recs, options.into) if options.into else None, options.said)


def mark(options: Namespace, r: Record, recs: list[Record], name: str) -> None:
    """A new record that says what became of a lesson after all, for the verdict itself is never altered."""
    if not options.said and not options.why:
        sys.exit("not saved: give --said, the user's words, or --why")
    if r.get("type") != "verdict":
        sys.exit(f"{r['id']} is not a verdict")
    if (options.about == "score") != (options.became == "not_said") or options.about == "score" and "score" not in r:
        sys.exit("not saved: not_said is for a score, and the verdict must have one. A lesson takes one of the others")
    if options.about != "score" and not settings.FAR.fullmatch(options.about):
        one(recs, options.about)
    i = records.next_id(recs, "fact")
    recs.append(records.remarking(i, r, [[r["id"], options.about, options.became]], options.why, options.said))
    print(i)


READ = {
    "brief": brief,
    "feedback": feedback,
    "said": said,
    "get": get,
    "check": check,
    "stats": stats,
    "sleep": sleep,
    "tags": tags,
    "find": find,
    "approve": approve,
}
CHANGE = {
    "link": link,
    "reach": reach,
    "question": question,
    "short": short,
    "rule": rule,
    "restore": restore,
    "retire": retire,
    "mark": mark,
}


def check_area(parser: argparse.ArgumentParser, options: Namespace, name: str) -> None:
    """Ends the command if the area is missing or not one of this project's. Fills in "all" for a new record."""
    known, area = settings.AREAS.get(name), getattr(options, "area", None)
    is_new = options.cmd == "add"
    if known and area and not set(area.split(",") if is_new else [area]) <= set(known):
        parser.error(f"--for must be from {', '.join(known)}")
    if known and not area and is_new:
        parser.error("--for is required here")
    if known and not area and options.cmd == "brief":
        parser.error("brief needs --for")
    if is_new and not area:
        options.area = "all"


def main() -> None:
    parser = arguments()
    options = parser.parse_args()
    command = options.cmd
    if command == "rebuild":
        store.rebuild()
        return
    if command == "ask":
        ask(options.question)
        return
    name = settings.clean(options.project) if options.project else settings.project(os.getcwd())
    if command == "list" and (options.all or name):
        if options.limit < 0:
            parser.error("--limit is 0 or more")
        list_records(options, name)
        return
    if not name:
        parser.error("which project? Go to its folder, or give --project NAME")
    if command == "adopt":
        print(f"{store.adopt(name)} records in {name}")
        return
    if command == "mirror":
        for path in store.mirror(name):
            print(f"what was there before: {path}")
        print("\n".join(map(str, store.copies(name))))
        return
    check_area(parser, options, name)
    if command == "link":
        check_far(options.rel, options.to)
    raw = store.load(name)
    recs = records.live(raw)
    if command in READ:
        READ[command](options, name, records.veil(recs), raw)
        return
    if command == "add":
        add(options, name, records.veil(recs), raw)
    else:
        store.change(name, lambda recs: CHANGE[command](options, one(recs, options.id), recs, name))
    untaught = worth.untaught(recs, records.live(store.load(name)))
    if untaught:
        print(untaught)


if __name__ == "__main__":
    settings.own_python()
    main()
