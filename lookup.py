"""Finding records: by words, by filter, and in other projects."""
import collections, math, re

import records, settings, store


def verdict(i):
    """Raises unless i, as project:id, is a verdict lookups may show. Call it before a save: only the other project knows, and a save holds the graph."""
    if not settings.FAR.fullmatch(i) or not any(r["id"] == i.split(":")[1] and r.get("type") == "verdict" for r in records.shown(store.load(i.split(":")[0]))):
        raise ValueError(f"no verdict {i}. From another project only a verdict can be named, as project:id")


def close(name, r, links, every):
    """The older records of the same kind that a new one may have made wrong, closest first. By the words they share, a rare word counting for more; and facts also by a record both rest on (links: ids)."""
    word = lambda x: {w for w in re.findall(r"\w+", " ".join(str(x.get(k) or "") for k in ("tag", "what", "said")).lower()) if len(w) > 3}
    known = [word(x) for rs in every.values() for x in rs]; mine = word(r); seen = collections.Counter(w for x in [*known, mine] for w in x); rare = lambda ws: sum(math.log((len(known) + 1) / seen[w]) ** 2 for w in ws); out = []
    for x in records.shown(every.get(name, [])):
        if x["kind"] != r["kind"]: continue
        theirs = word(x); s = rare(mine & theirs) / (math.sqrt(rare(mine) * rare(theirs)) or 1); tied = r["kind"] == "fact" and (x["id"] in links or set(links) & {to for _, to in x.get("links", [])})
        if s >= (settings.LINKED if tied else settings.CLOSE): out.append((s, x))
    return [x for _, x in sorted(out, key=lambda y: -y[0])[:settings.MAX_CLOSE]]


def settled(name, r, links, every, told, tell=records.line):
    """Raises until a new record says what it does to the close older ones. told: {field: ids}, for replaced, corrected and still true, in that order.
    A model that is only shown an outdated memory often fails to notice it (STALE, arXiv 2605.06527), so this asks, and at the moment the newer fact is known."""
    by = {x["id"]: x for x in every.get(name, [])}; named = [i for x in told.values() for i in x]; replaced = next(iter(told.values()))
    for i in named:
        if i not in by: raise ValueError(f"no record {i} in {name}")
    if len(named) != len(set(named)): raise ValueError(f"not saved: a record stands under more than one of {', '.join(told)}")
    for i in replaced:
        if by[i].get("said") and not r.get("said"): raise ValueError(f"not saved: {i} holds the user's own words, and only something they said replaces those. If it is wrong on this point, use {list(told)[1]}")
    left = [x for x in close(name, r, links, every) if x["id"] not in named] if r["kind"] != "event" else []
    if left: raise ValueError("\n".join([settings.SETTLE.format(*told), *map(tell, left)]))


def ended(v, recs):
    """The facts a verdict may have made outdated: those it is about, and those saved for its part since the verdict before it. recs: what lookups may show.
    settled() stops a new fact until this is answered; the user's own words are saved first, and then this is asked."""
    past = recs[:next((n for n, r in enumerate(recs) if r["id"] == v["id"]), len(recs))]; about = {to for rel, to in v.get("links", []) if rel == "about"}
    last = max((n for n, r in enumerate(past) if r.get("type") == "verdict" and r.get("part") == v.get("part")), default=-1)
    return [r for n, r in enumerate(past) if r["kind"] == "fact" and (r["id"] in about or v.get("part") and r.get("part") == v["part"] and n > last)][-settings.MAX_CLOSE:]


def pick(recs, a):
    area = getattr(a, "area", None)
    return [r for r in recs if (not area or area in r["for"] or "all" in r["for"]) and (not getattr(a, "kind", None) or r["kind"] == a.kind)
            and (not getattr(a, "type", None) or r.get("type") == a.type) and (not getattr(a, "part", None) or r.get("part") == a.part)
            and all(any(c.lower() in x.lower() for x in r.get("cues", []) + [r.get("part", ""), r["tag"]]) for c in (getattr(a, "cue", None) or []))]


def search(name, words, keep):
    """Best match first, by the graph's full-text index, each with the lessons one link away. Only ids in keep are found or named. weak: it shares only words that are common in this project."""
    each = sorted({w.lower() for w in re.findall(r"\w+", words)}); words = " OR ".join('"' + w + '"' for w in re.findall(r"\w+", words))
    if not words or not keep or not settings.STORE.exists(): return []  # without a record there may be no index yet either: the first save makes both
    c = store.connect()
    try:
        hits = store.rows(c, """CALL db.index.fulltext.queryNodes('words', $q) YIELD node AS n, score WHERE n.project = $p AND n.id IN $keep
        OPTIONAL MATCH (n)-[x]-(l:Lesson) WHERE l.project = $p AND NOT type(x) IN ['PART_OF', 'MISLED_BY'] AND l.id IN $keep
        WITH n, score, collect(DISTINCT l.id) AS near RETURN n.id AS id, n.group AS group, near ORDER BY score DESC, n.pos DESC""", q=words, p=name, keep=list(keep))
        have = store.rows(c, """UNWIND $w AS w CALL (w) { CALL db.index.fulltext.queryNodes('words', '"' + w + '"') YIELD node RETURN node } WITH w, node WHERE node.project = $p AND node.id IN $keep
        RETURN collect(node.id) AS ids, w""", w=each, p=name, keep=list(keep))
        telling = {i for h in have if len(h["ids"]) <= max(3, settings.COMMON * len(keep)) for i in h["ids"]}; return [{**h, "weak": h["id"] not in telling} for h in hits]  # 3: in a small memory every word is common
    finally: c.close()


def elsewhere(name, words, every):
    """[(project, record)], best first: general lessons of the other projects that at least MIN_WORDS words and MIN_SHARE of this job match.
    Words that say nothing about a job don't count: with them, 349 of 470 unrelated questions brought up a lesson, without them 89; on 27 real jobs 13 wrong ones were shown instead of 21, and 5 right ones instead of 6 (measured)."""
    words = sorted({w.lower() for w in re.findall(r"\w+", words)} - settings.FILLER); keep = {f"{n}:{r['id']}": (n, r) for n, rs in every.items() if n not in (name, settings.SHARED) for r in records.shown(rs) if r.get("general")}
    if not words or not keep: return []
    c = store.connect()
    try: hits = store.rows(c, """UNWIND $w AS w CALL (w) { CALL db.index.fulltext.queryNodes('general', '"' + w + '"') YIELD node, score RETURN node.key AS key, score }
        WITH key, count(*) AS n, sum(score) AS s WHERE key IN $keep AND n >= $min RETURN key, s ORDER BY s DESC, key""", w=words, keep=list(keep), min=min(settings.MOST_WORDS, max(settings.MIN_WORDS, math.ceil(settings.MIN_SHARE * len(words)))))
    finally: c.close()
    return [keep[h["key"]] for h in hits]


def find(name, recs, q):
    by = {r["id"]: r for r in recs}; return [by[h["id"]] for h in search(name, q, by)][:12]
