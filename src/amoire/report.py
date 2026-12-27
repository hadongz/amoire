"""Everything that prints: ideas, the starter set, one record, the tidy-up report, the numbers."""

from __future__ import annotations

import argparse
import collections
import re
import sys
from collections.abc import Iterable

import choicelog
import lookup
import records
import settings
import worth
from records import Record, linked

DETAILS = (  # the fields show() prints, in this order
    "date at what chose gist ask said lesson source test where score felt felt_why seen check not_followed did_not_fit unused titles "
    "opened corrects core general when only_here fails changes used sample decided guess retired into short"
).split()


def print_or(lines: Iterable[str], empty: str) -> None:
    print("\n".join(lines) or empty)


def ideas(recs: list[Record], area: str | None = None, examples: int = 4, once: bool = False) -> None:
    """once: a case that shows several ideas is told under the first and only named under the others."""
    by = {r["id"]: r for r in recs}
    told = set()

    def tell(cases: list[Record]) -> str:
        out = []
        for case in cases[:examples]:
            known = once and case["id"] in told
            out.append(case["id"] if known else f"{case['id']} {case.get('gist') or case['tag']}")
            told.add(case["id"])
        return "; ".join(out)

    for r in recs:
        if r["kind"] != "idea" or (area and area not in r["for"] and "all" not in r["for"]):
            continue
        cases = sorted((by[i] for i in records.cases(r, by)), key=lambda case: case["date"], reverse=True)
        near = [case for case in cases if not area or area in case["for"]] or cases
        right = [case for case in near if case.get("case") == "right"]
        wrong = [case for case in near if case not in right]
        print(f"- {r['id']} **{r['tag']}** {r['what']}\n  Ask: {r['ask']}")
        print(f"  Seen {len(cases)}x. Went wrong: {tell(wrong) or '-'}")
        if right:
            print(f"  Went right: {tell(right)}")


def near(recs: list[Record], i: str) -> dict[str, list[str]]:
    """{idea one step from i: why}: linked by hand, or seen together in one incident (those grow by themselves as
    feedback is saved).
    """
    by = {r["id"]: r for r in recs}
    idea = by[i]
    taught = set(records.cases(idea, by))
    out = {}
    for r in recs:
        if r["kind"] != "idea" or r["id"] == i:
            continue
        why = []
        if r["id"] in linked(idea, "helps"):
            why.append("this helps it")
        if i in linked(r, "helps"):
            why.append("it helps this")
        if r["id"] in linked(idea, "against") or i in linked(r, "against"):
            why.append("PULLS AGAINST: don't overdo the fix")
        both = [f"{case} {by[case]['tag']}" for case in records.cases(r, by) if case in taught]
        if both:
            why.append(f"seen together {len(both)}x: " + "; ".join(both[:3]))
        if why:
            out[r["id"]] = why
    return out


def chain(recs: list[Record], i: str) -> None:
    """An idea, those next to it, and those next to them, each with its question."""
    by = {r["id"]: r for r in recs}
    if by.get(i, {}).get("kind") != "idea":
        sys.exit(f"{i} is not an idea")
    print(f"{i} {by[i]['tag']}\n  Ask: {by[i]['ask']}")
    first = near(recs, i)
    seen = {i, *first}
    for one, why in sorted(first.items(), key=lambda pair: -len(pair[1])):
        print(f"  -> {one} {by[one]['tag']}  ({' | '.join(why)})\n       Ask: {by[one]['ask']}")
        for two, reasons in near(recs, one).items():
            if two not in seen:
                seen.add(two)
                print(f"       -> {two} {by[two]['tag']}  ({' | '.join(reasons)})")


# ---- the tidy-up report ----


def sleep(recs: list[Record]) -> None:
    """Reports, never changes. Each line is a question for the user or a link to add."""
    print(
        "## Look-alikes: read both with get. Merge only if they are the same incident; two cases of one idea stay two"
    )
    print_or(
        (f"- {same:.0%}  {a['id']} {a['tag']}  |  {b['id']} {b['tag']}" for same, a, b in look_alikes(recs)), "none"
    )
    tied = {to for r in recs for _, to in r.get("links", [])} | {r["id"] for r in recs if r.get("links")}
    loose = [
        r
        for r in recs
        if r.get("type") in ("verdict", "fault", "test")
        and r["id"] not in tied
        and r.get("outcome") not in ("approved", "liked")
    ]
    print("\n## Lessons under no idea (plain approvals and review counts left out: they need none)")
    print_or(map(records.line, loose), "none")
    print("\n## Led us wrong: ask the user whether to retire, reword or keep")
    by = {r["id"]: r for r in recs}
    wrong = collections.defaultdict(list)
    for r in recs:
        for to in linked(r, "misled_by"):
            if to in by:
                wrong[to].append(r["id"])
        if r.get("status") == "reverted":
            wrong[r["id"]].append("reverted by the user")
    print_or((f"- {i} {by[i]['tag']}: {', '.join(why)}" for i, why in wrong.items()), "none recorded")


def look_alikes(recs: list[Record]) -> list[tuple[float, Record, Record]]:
    """Pairs of the same kind, type and part that share most of their longer words, closest first."""

    def words(r: Record) -> set[str]:
        text = " ".join(str(r.get(field, "")) for field in ("tag", "what", "said", "gist"))
        return {word for word in re.findall(r"\w+", text.lower()) if len(word) > 3}

    def group(r: Record) -> tuple[str | None, ...]:
        return r["kind"], r.get("type"), r.get("part")

    pool = [(r, words(r)) for r in recs if r.get("type") not in ("review", "prediction")]
    pairs = []
    for n, (a, mine) in enumerate(pool):
        for b, theirs in pool[n + 1 :]:
            shorter = min(len(mine), len(theirs))
            settled = b["id"] in linked(a, "replaces") or a["id"] in linked(b, "replaces")
            if group(a) != group(b) or shorter < 4 or settled:
                continue
            same = len(mine & theirs) / shorter
            if same >= settings.ALIKE:
                pairs.append((same, a, b))
    return sorted(pairs, key=lambda pair: -pair[0])


# ---- one record, and the starter set ----


def show(r: Record, recs: list[Record]) -> None:
    """The whole record, with everything linked to or from it."""
    i = r["id"]
    print(records.line(r))
    for field in DETAILS:
        if r.get(field) not in (None, "", []):
            print(f"    {field}: {r[field]}")
    for newer in records.corrections(recs).get(i, []):
        print(f"    corrected since by: {newer['id']} {newer['tag']}: {newer['what']}")
    result = worth.results(recs).get(i)
    if result:
        print("    results: helped {}, misled {}".format(*result))
    skipped = worth.ignored(recs).get(i)
    if skipped:
        print(f"    not followed in {', '.join(skipped)}, and the work went wrong on exactly this")
    by = {x["id"]: x for x in recs}
    for rel, to in r.get("links", []):
        print(f"    {rel} -> {to}" + (f"  {by[to]['tag']}" if to in by else ""))
    for x in recs:
        for rel, to in x.get("links", []):
            if to == i:
                print(f"    {settings.RELS[rel]} <- {x['id']}  {x['tag']}")


def brief(recs: list[Record], options: argparse.Namespace) -> None:
    """The starter set for a job: options gives its area, and the part if there is one."""
    area, part = options.area, options.part
    mine = lookup.pick(recs, argparse.Namespace(area=area))
    print(f"# Memory for {area or 'every area'}" + (f", {part}" if part else ""))
    print("\n## General ideas: ask each question of the whole work, start to end")
    ideas(recs, area)
    lessons = [r for r in mine if r["kind"] == "lesson"]
    if lessons:
        print("\n## Lessons from single cases")
    for r in lessons:
        print(f"- {r['id']} {r['what']}" + (f"\n  check the finished work: {r['check']}" if r.get("check") else ""))
    print("\n## Rules")
    rules = [r for r in mine if r["kind"] == "rule" and r["status"] in ("approved", "kept")]
    print_or((f"- {r['id']} {r['what']}" for r in rules), "- none approved yet")
    print("\n## Facts")
    for r in mine:
        if r["kind"] == "fact" and not any(to.startswith("i") for to in linked(r, "about")):
            later = f" Corrected since by: {r['later']}" if r.get("later") else ""
            print(f"- {r['id']} {r['what']} ({r['source']}){later}")
    said = [r for r in mine if part and r.get("type") in ("verdict", "test") and r.get("part") == part]
    if said:
        print("\n## Said about this part")
    for r in said:
        print(records.line(r))


# ---- the numbers ----


def stats(recs: list[Record], project: str | None = None) -> None:
    part_stats(recs)
    rule_stats(recs)
    lesson_stats(recs)
    compliance(project)


def compliance(project: str | None = None) -> None:
    """How many MCP sessions called recall. Sessions before start lines were logged appear only if they called it."""
    _, sessions = choicelog.read()
    mine = [s for s in sessions.values() if not project or s["project"] == project]
    if mine:
        print(f"\ncompliance: {sum(s['recall'] for s in mine)} of {len(mine)} sessions called recall")
    every = [counts for name, counts in choicelog.signals().items() if not project or name == project]
    counts = {name: sum(one[name] for one in every) for name in choicelog.SIGNALS}
    if counts["hook"]:
        print(f"  a before-turn hook supplied recall context {counts['hook']} time(s)")
    if counts["feedback"] or counts["remember"] or counts["correction"]:
        print(
            f"  feedback {counts['feedback']}, remember {counts['remember']}, "
            f"possible corrections seen by the hook {counts['correction']}"
        )


def part_stats(recs: list[Record]) -> None:
    row = "{:14s} {:>12s} {:>8} {:>8} {:>7} {:>8} {:>9} {:>10s}"
    print(row.format("part", "score", "verdicts", "rejected", "reviews", "found", "missed", "catch rate"))
    for part in dict.fromkeys(r["part"] for r in sorted(recs, key=lambda r: r["date"]) if r.get("part")):
        mine = [r for r in recs if r.get("part") == part]
        verdicts = [r for r in mine if r.get("type") == "verdict"]
        reviews = [r for r in mine if r.get("type") == "review"]
        found = [r["fails"] for r in reviews if r.get("fails") is not None]
        missed = sum(r.get("type") == "fault" for r in mine)
        faults = sum(found) + missed
        print(
            row.format(
                part,
                " > ".join(f"{r['score']:g}" for r in mine if r.get("score") is not None) or "-",
                len(verdicts),
                sum(r["outcome"] == "rejected" for r in verdicts),
                len(reviews) or "-",
                sum(found) if found else "-",
                missed,
                f"{sum(found) / faults:.0%}" if found and faults else "-",
            )
        )
    print(
        "found = faults our own checks found; missed = faults only the user found; catch rate = found / both. "
        "'-' = rounds not logged with counts."
    )


def counted(counts: Iterable[tuple[str, int]]) -> str:
    return ", ".join(f"{name} {n}" for name, n in counts) or "none"


def rule_stats(recs: list[Record]) -> None:
    missed = collections.Counter(to.removeprefix("check:") for r in recs for to in linked(r, "missed_by"))
    print("\nfaults each check let through: " + counted(missed.most_common()))
    status = collections.Counter(r["status"] for r in recs if r["kind"] == "rule")
    print("rules: " + counted(status.items()))
    judged = status["kept"] + status["reverted"] + status["rejected"]
    survived = f"{status['kept']} of {judged} decided on a later part" if judged else "none judged yet"
    print("proposals that survived: " + survived)


def lesson_stats(recs: list[Record]) -> None:
    """Whether lessons are followed, and what following them led to."""
    verdicts = [r for r in recs if r.get("type") == "verdict"]
    total: collections.Counter[str] = collections.Counter()
    accounted = 0
    for r in verdicts:
        links = set(map(tuple, r.get("links", [])))
        own = collections.Counter(rel for rel, _ in links if rel in ("helped_by", "misled_by"))
        own.update({field: len(r.get(field, [])) for field in ("not_followed", "did_not_fit", "unused")})
        accounted += any(own.values())
        total += own
    unused = f", unused {total['unused']} (from before those two were told apart)" if total["unused"] else ""
    print(
        f"\nlessons accounted for: helped {total['helped_by']}, misled {total['misled_by']}, fitted but not followed "
        f"{total['not_followed']}, did not fit {total['did_not_fit']}{unused}, in {accounted} of {len(verdicts)} verdicts"
    )
    results = worth.results(recs).values()
    print(
        f"  as results: helped {sum(helped for helped, _ in results)}, misled {sum(misled for _, misled in results)}; "
        "a help counts for nothing where the verdict says the work went wrong on it. "
        f"As proof that lessons work, the helps are {worth.cases(recs)} cases: several verdicts on one piece of work are one"
    )
    check_stats(recs)
    listed = [r for r in recs if r.get("titles")]
    if listed:
        print(
            f"  past events shown only as titles: {sum(r['titles'] for r in listed)}, opened {sum(r['opened'] for r in listed)}; "
            f"none opened before {sum(not r['opened'] for r in listed)} of {len(listed)} verdicts"
        )
    by = {r["id"]: r for r in recs}
    ignored = "; ".join(f"{i} {by[i]['tag']} ({', '.join(why)})" for i, why in worth.ignored(recs).items() if i in by)
    print("  shown, not followed, and the work went wrong on exactly that: " + (ignored or "none"))


def check_stats(recs: list[Record]) -> None:
    """How the checks made before showing the work turned out, once the verdict was there."""
    wrong = worth.wrong(recs)
    checks = [
        (lesson, any((verdict, lesson["id"]) in wrong for verdict in linked(guess, "about")))
        for guess in recs
        if guess.get("status") == "revealed"
        for lesson in guess["guess"].get("lessons") or []
    ]
    if not checks:
        return
    quoted = sum(bool(lesson.get("quote")) for lesson, _ in checks)
    out = []
    for now in settings.PROOF:
        mine = [(lesson, failed) for lesson, failed in checks if lesson["now"] == now]
        found = f" ({quoted} with a quote found in the work)" if now == "applied" else ""
        out.append(f"{now} {len(mine)}{found}, {sum(failed for _, failed in mine)} of them went wrong all the same")
    print("  before showing the work: " + "; ".join(out))
