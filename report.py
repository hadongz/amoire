"""Everything that prints: ideas, the starter set, one record, the tidy-up report, the numbers."""
import argparse, collections, re, sys

import lookup, records, settings, worth

OLD = {"tag": "(retired or replaced since)"}  # an idea that an old guess still names


def ideas(recs, area=None, examples=4, once=False):
    """once: a case that shows several ideas is told under the first and only named under the others."""
    by = {r["id"]: r for r in recs}; told = set()
    def case(c):
        if once and c["id"] in told: return c["id"]
        told.add(c["id"]); return f"{c['id']} {c.get('gist') or c['tag']}"
    for r in recs:
        if r["kind"] != "idea" or (area and area not in r["for"] and "all" not in r["for"]): continue
        got = sorted((by[c] for c in records.cases(r, by)), key=lambda c: c["date"], reverse=True)
        near = [c for c in got if not area or area in c["for"]] or got
        ok = [c for c in near if c.get("case") == "right"]; no = [c for c in near if c not in ok]
        word = lambda cs: "; ".join(map(case, cs[:examples]))
        print(f"- {r['id']} **{r['tag']}** {r['what']}\n  Ask: {r['ask']}\n  Seen {len(got)}x. Went wrong: {word(no) or '-'}" + (f"\n  Went right: {word(ok)}" if ok else ""))


def near(recs, i):
    """Ideas one step from i: linked by hand, or seen together in one incident (those grow by themselves as feedback is saved)."""
    by = {r["id"]: r for r in recs}; me = by[i]; mine = set(records.cases(me, by)); out = {}
    for r in (r for r in recs if r["kind"] == "idea" and r["id"] != i):
        why = [w for a, b, w in ((me, r, "this helps it"), (r, me, "it helps this")) if ["helps", b["id"]] in a.get("links", [])]
        if ["against", r["id"]] in me.get("links", []) or ["against", i] in r.get("links", []): why.append("PULLS AGAINST: don't overdo the fix")
        both = [f"{c} {by[c]['tag']}" for c in records.cases(r, by) if c in mine]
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


def sleep(recs):
    """Reports, never changes. Each line is a question for the user or a link to add."""
    word = lambda r: {w for w in re.findall(r"\w+", " ".join(str(r.get(k, "")) for k in ("tag", "what", "said", "gist")).lower()) if len(w) > 3}
    pool = [(r, word(r)) for r in recs if r.get("type") not in ("review", "prediction")]; pairs = []
    for n, (a, x) in enumerate(pool):
        for b, y in pool[n + 1:]:
            if (a["kind"], a.get("type"), a.get("part")) == (b["kind"], b.get("type"), b.get("part")) and min(len(x), len(y)) >= 4 \
                    and ["replaces", b["id"]] not in a.get("links", []) and ["replaces", a["id"]] not in b.get("links", []):
                same = len(x & y) / min(len(x), len(y))
                if same >= settings.ALIKE: pairs.append((same, a, b))
    print("## Look-alikes: read both with get. Merge only if they are the same incident; two cases of one idea stay two")
    for same, a, b in sorted(pairs, key=lambda x: -x[0]): print(f"- {same:.0%}  {a['id']} {a['tag']}  |  {b['id']} {b['tag']}")
    if not pairs: print("none")
    tied = {to for r in recs for _, to in r.get("links", [])} | {r["id"] for r in recs if r.get("links")}
    lost = [r for r in recs if r.get("type") in ("verdict", "fault", "test") and r["id"] not in tied and r.get("outcome") not in ("approved", "liked")]
    print("\n## Lessons under no idea (plain approvals and review counts left out: they need none)"); [print(records.line(r)) for r in lost] or print("none")
    print("\n## Led us wrong: ask the user whether to retire, reword or keep"); by = {r["id"]: r for r in recs}; n = 0
    wrong = collections.defaultdict(list)
    for r in recs:
        for rel, to in r.get("links", []):
            if rel == "misled_by" and to in by: wrong[to].append(r["id"])
        if r.get("status") == "reverted": wrong[r["id"]].append("reverted by the user")
    for i, why in wrong.items(): print(f"- {i} {by[i]['tag']}: {', '.join(why)}")
    if not wrong: print("none recorded")


def reveal(p, recs):
    """Where the check made before showing the work did not hold."""
    by = {r["id"]: r for r in recs}
    bad = {i for v, i in worth.wrong(recs) if ["about", v] in p.get("links", [])}
    for x in p["guess"].get("lessons") or []:
        if x["id"] in bad: print(f"  The work went wrong on {x['id']} {by.get(x['id'], OLD)['tag']}; you had it as {x['now']}: {x['where']}." + (" So its check, or the place you looked, did not show it: save a lesson with a sharper check" if x["now"] == "applied" else ""))


def show(r, recs):
    print(records.line(r))
    for f in ("date", "at", "what", "chose", "gist", "ask", "said", "lesson", "source", "test", "where", "score", "felt", "felt_why", "seen", "check", "not_followed", "did_not_fit", "unused", "titles", "opened", "corrects", "core", "general", "when", "only_here", "fails", "changes", "used", "sample", "decided", "guess", "retired", "into"):
        if r.get(f) not in (None, "", []): print(f"    {f}: {r[f]}")
    for x in records.corrections(recs).get(r["id"], []): print(f"    corrected since by: {x['id']} {x['tag']}: {x['what']}")
    n = worth.results(recs).get(r["id"])
    if n: print(f"    results: helped {n[0]}, misled {n[1]}")
    if r["id"] in (skipped := worth.ignored(recs)): print(f"    not followed in {', '.join(skipped[r['id']])}, and the work went wrong on exactly this")
    by = {x["id"]: x for x in recs}
    for rel, to in r.get("links", []): print(f"    {rel} -> {to}" + (f"  {by[to]['tag']}" if to in by else ""))
    for x in recs:
        for rel, to in x.get("links", []):
            if to == r["id"]: print(f"    {settings.RELS[rel]} <- {x['id']}  {x['tag']}")


def brief(recs, a):
    mine = lookup.pick(recs, argparse.Namespace(area=a.area))
    live = [r for r in mine if r["kind"] == "rule" and r["status"] in ("approved", "kept")]
    print(f"# Memory for {a.area or 'every area'}" + (f", {a.part}" if a.part else ""))
    print("\n## General ideas: ask each question of the whole work, start to end"); ideas(recs, a.area)
    single = [r for r in mine if r["kind"] == "lesson"]
    if single: print("\n## Lessons from single cases"); [print(f"- {r['id']} {r['what']}" + (f"\n  check the finished work: {r['check']}" if r.get("check") else "")) for r in single]
    print("\n## Rules"); [print(f"- {r['id']} {r['what']}") for r in live] or print("- none approved yet")
    print("\n## Facts"); [print(f"- {r['id']} {r['what']} ({r['source']})" + (f" Corrected since by: {r['later']}" if r.get("later") else "")) for r in mine if r["kind"] == "fact" and not any(rel == "about" and to.startswith("i") for rel, to in r.get("links", []))]
    ev = [r for r in mine if r["kind"] == "event" and r.get("type") in ("verdict", "fault", "test")]
    def section(title, rs):
        if rs: print(f"\n## {title}"); [print(records.line(r)) for r in rs]
    if a.part: section("Said about this part", [r for r in ev if r.get("part") == a.part and r["type"] != "fault"])


def parts(recs):
    return list(dict.fromkeys(r["part"] for r in sorted(recs, key=lambda r: r["date"]) if r.get("part")))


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
    vs = [(r, collections.Counter(rel for rel, _ in {tuple(l) for l in r.get("links", [])}), [len(r.get(x, [])) for x in ("not_followed", "did_not_fit", "unused")]) for r in recs if r.get("type") == "verdict"]; good, bad = (sum(k[x] for _, k, _ in vs) for x in ("helped_by", "misled_by")); left, unfit, old = (sum(u[n] for *_, u in vs) for n in range(3))
    print(f"\nlessons accounted for: helped {good}, misled {bad}, fitted but not followed {left}, did not fit {unfit}" + (f", unused {old} (from before those two were told apart)" if old else "") + f", in {sum(bool(any(u) or k['helped_by'] or k['misled_by']) for _, k, u in vs)} of {len(vs)} verdicts")
    got = worth.results(recs).values(); print(f"  as results: helped {sum(a for a, _ in got)}, misled {sum(b for _, b in got)}; a help counts for nothing where the verdict says the work went wrong on it. As proof that lessons work, the helps are {worth.cases(recs)} cases: several verdicts on one piece of work are one")
    ls = [(x, p) for p in recs if p.get("status") == "revealed" for x in p["guess"].get("lessons") or []]; missed = lambda x, p: any(["about", v] in p.get("links", []) and i == x["id"] for v, i in worth.wrong(recs))
    if ls: print("  before showing the work: " + "; ".join(f"{k} {sum(x['now'] == k for x, _ in ls)}" + (f" ({sum(bool(x.get('quote')) for x, _ in ls)} with a quote found in the work)" if k == "applied" else "") + f", {sum(x['now'] == k and missed(x, p) for x, p in ls)} of them went wrong all the same" for k in settings.PROOF))
    seen = [r for r in recs if r.get("titles")]
    if seen: print(f"  past events shown only as titles: {sum(r['titles'] for r in seen)}, opened {sum(r['opened'] for r in seen)}; none opened before {sum(not r['opened'] for r in seen)} of {len(seen)} verdicts")
    by = {r["id"]: r for r in recs}; left = worth.ignored(recs)
    print("  shown, not followed, and the work went wrong on exactly that: " + ("; ".join(f"{i} {by[i]['tag']} ({', '.join(v)})" for i, v in left.items() if i in by) or "none"))
