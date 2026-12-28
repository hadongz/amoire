"""Finding records: by words, by filter, and in other projects."""

from __future__ import annotations

import argparse
import collections
import contextlib
import math
import re
from collections.abc import Callable, Iterable
from typing import Any

import records
import settings
import store
from records import Record, linked

FOUND = 12  # find: more is a list nobody reads


MOST_TERMS = 1000  # the full-text index takes 1,024 in one query (measured)


class Unsettled(ValueError):
    """Nothing is wrong with the new record: only what it does to close older ones is still open."""


def verdict(i: str) -> None:
    """Raises unless i, as project:id, is a verdict lookups may show. Call it before a save: only the other project
    knows, and a save holds the graph.
    """
    if settings.FAR.fullmatch(i):
        name, own = i.split(":")
        if any(r["id"] == own and r.get("type") == "verdict" for r in records.shown(store.load(name))):
            return
    raise ValueError(f"no verdict {i}. From another project only a verdict can be named, as project:id")


# ---- what a new record does to the older ones ----


def long_words(r: Record) -> set[str]:
    text = " ".join(str(r.get(field) or "") for field in ("tag", "what", "said"))
    return {word for word in re.findall(r"\w+", text.lower()) if len(word) > 3}


def close(name: str, r: Record, links: list[str], every: dict[str, list[Record]]) -> list[Record]:
    """The older records of the same kind that a new one may have made wrong, closest first.

    By the words they share, a rare word counting for more; and facts also by a record both rest on (links: ids).
    """
    known = [long_words(x) for recs in every.values() for x in recs]
    mine = long_words(r)
    seen = collections.Counter(word for words in [*known, mine] for word in words)

    def rare(words: set[str]) -> float:
        return sum(math.log((len(known) + 1) / seen[word]) ** 2 for word in words)

    found = []
    for x in records.shown(every.get(name, [])):
        if x["kind"] != r["kind"]:
            continue
        theirs = long_words(x)
        alike = rare(mine & theirs) / (math.sqrt(rare(mine) * rare(theirs)) or 1)
        rests_on = {to for _, to in x.get("links", [])}
        tied = r["kind"] == "fact" and (x["id"] in links or not rests_on.isdisjoint(links))
        if alike >= (settings.LINKED if tied else settings.CLOSE):
            found.append((alike, x))
    found.sort(key=lambda pair: -pair[0])
    return [x for _, x in found[: settings.MAX_CLOSE]]


def settled(
    name: str,
    r: Record,
    links: list[str],
    every: dict[str, list[Record]],
    told: dict[str, list[str]],
    tell: Callable[[Record], str] = records.line,
) -> None:
    """Raises until a new record says what it does to the close older ones. told: {field: ids}, for replaced,
    corrected and still true, in that order.

    A model that is only shown an outdated memory often fails to notice it (STALE, arXiv 2605.06527), so this asks,
    and at the moment the newer fact is known.
    """
    by = {x["id"]: x for x in every.get(name, [])}
    named = [i for ids in told.values() for i in ids]
    _, corrects, _ = told
    replaced, _, _ = told.values()
    for i in named:
        if i not in by:
            raise ValueError(f"no record {i} in {name}")
    if len(named) != len(set(named)):
        raise ValueError(f"not saved: a record stands under more than one of {', '.join(told)}")
    for i in replaced:
        if by[i].get("said") and not r.get("said"):
            raise ValueError(
                f"not saved: {i} holds the user's own words, and only something they said replaces those. "
                f"If it is wrong on this point, use {corrects}"
            )
    if r["kind"] == "event" or r.get("remarks"):  # what corrects a verdict's marks makes no fact outdated
        return
    left = [x for x in close(name, r, links, every) if x["id"] not in named]
    if left:
        raise Unsettled("\n".join([settings.SETTLE.format(*told), *map(tell, left)]))


def ended(v: Record, recs: list[Record]) -> list[Record]:
    """The facts a verdict may have made outdated: those it is about, and those saved for its part since the verdict
    before it. recs: what lookups may show.

    settled() stops a new fact until this is answered; the user's own words are saved first, and then this is asked.
    """
    past = recs[: next((n for n, r in enumerate(recs) if r["id"] == v["id"]), len(recs))]
    part, about = v.get("part"), linked(v, "about")
    last = max((n for n, r in enumerate(past) if r.get("type") == "verdict" and r.get("part") == part), default=-1)
    facts = [
        r
        for n, r in enumerate(past)
        if r["kind"] == "fact" and (r["id"] in about or part and r.get("part") == part and n > last)
    ]
    return facts[-settings.MAX_CLOSE :]


# ---- searching ----


def pick(recs: list[Record], options: argparse.Namespace) -> list[Record]:
    """The records that fit the options of a command. One it doesn't have doesn't filter."""
    area, kind, type_, part = (getattr(options, name, None) for name in ("area", "kind", "type", "part"))
    cues = [cue.lower() for cue in getattr(options, "cue", None) or []]

    def fits(r: Record) -> bool:
        places = [text.lower() for text in [*r.get("cues", []), r.get("part", ""), r["tag"]]]
        return (
            (not area or area in r["for"] or "all" in r["for"])
            and (not kind or r["kind"] == kind)
            and (not type_ or r.get("type") == type_)
            and (not part or records.is_in(r, part))
            and all(any(cue in text for text in places) for cue in cues)
        )

    return [r for r in recs if fits(r)]


def search(name: str | None, text: str, keep: Iterable[str]) -> list[dict[str, Any]]:
    """Best match first, by the graph's full-text index, each with the lessons one link away: {id, group, near, weak, words}.

    Only ids in keep are found or named. weak: it shares only words that are common in this project. words: how many
    different ones it shares, not counting FILLER.
    """
    words, keep = re.findall(r"\w+", text), list(keep)
    if len(words) > MOST_TERMS:  # a pasted log. Under that, a word said twice still counts twice
        words = list(dict.fromkeys(words))[:MOST_TERMS]
    if not words or not keep or not settings.STORE.exists():
        return []  # without a record there may be no index yet either: the first save makes both
    with contextlib.closing(store.connect()) as graph:
        hits = store.rows(
            graph,
            """CALL db.index.fulltext.queryNodes('words', $q) YIELD node AS n, score WHERE n.project = $p AND n.id IN $keep
            OPTIONAL MATCH (n)-[x]-(l:Lesson) WHERE l.project = $p AND NOT type(x) IN ['PART_OF', 'MISLED_BY'] AND l.id IN $keep
            WITH n, score, collect(DISTINCT l.id) AS near RETURN n.id AS id, n.group AS group, near ORDER BY score DESC, n.pos DESC""",
            q=" OR ".join(f'"{word}"' for word in words),
            p=name,
            keep=keep,
        )
        holders = store.rows(
            graph,
            """UNWIND $w AS w CALL (w) { CALL db.index.fulltext.queryNodes('words', '"' + w + '"') YIELD node RETURN node }
            WITH w, node WHERE node.project = $p AND node.id IN $keep RETURN collect(node.id) AS ids, w""",
            w=sorted({word.lower() for word in words}),
            p=name,
            keep=keep,
        )
    most = max(3, settings.COMMON * len(keep))  # 3: in a small memory every word is common
    telling = {i for holder in holders if len(holder["ids"]) <= most for i in holder["ids"]}
    shared = collections.Counter(i for holder in holders if holder["w"] not in settings.FILLER for i in holder["ids"])
    return [{**hit, "weak": hit["id"] not in telling, "words": shared[hit["id"]]} for hit in hits]


def elsewhere(name: str | None, text: str, every: dict[str, list[Record]]) -> list[tuple[str, Record]]:
    """[(project, record)], best first: general lessons of the other projects that at least MIN_WORDS words and
    MIN_SHARE of this job match.

    Words that say nothing about a job don't count: with them, 349 of 470 unrelated questions brought up a lesson,
    without them 89; on 27 real jobs 13 wrong ones were shown instead of 21, and 5 right ones instead of 6
    (measured).
    """
    words = sorted({word.lower() for word in re.findall(r"\w+", text)} - settings.FILLER)
    general = {
        f"{project}:{r['id']}": (project, r)
        for project, recs in every.items()
        if project not in (name, settings.SHARED)
        for r in records.shown(recs)
        if r.get("general")
    }
    if not words or not general:
        return []
    enough = min(settings.MOST_WORDS, max(settings.MIN_WORDS, math.ceil(settings.MIN_SHARE * len(words))))
    with contextlib.closing(store.connect()) as graph:
        hits = store.rows(
            graph,
            """UNWIND $w AS w CALL (w) { CALL db.index.fulltext.queryNodes('general', '"' + w + '"') YIELD node, score RETURN node.key AS key, score }
            WITH key, count(*) AS n, sum(score) AS s WHERE key IN $keep AND n >= $min RETURN key, s ORDER BY s DESC, key""",
            w=words,
            keep=list(general),
            min=enough,
        )
    return [general[hit["key"]] for hit in hits]


def find(name: str | None, recs: list[Record], text: str) -> list[Record]:
    by = {r["id"]: r for r in recs}
    return [by[hit["id"]] for hit in search(name, text, by)][:FOUND]
