"""Does recall bring the right lesson? Usage: recall_check.py PROJECT [FILE]. Hides one past event at a time, searches with its title or its description, and looks where the lessons it is linked to stand
among those recall would show. Reads your own memory and changes nothing. A past event is not a real job description, so this is a hint; what it is good for is comparing.
With FILE: writes each event's result there (ids and places, no words of yours). If FILE is there already, it compares with it event by event: run it before a change and after it, with nothing saved in between.
All projects share one index, so a new record anywhere shifts the weight of words a little (measured: five new records in one project moved 3 of 228 lookups in another). One or two events are noise.
"always the same three" shows the lessons with the most links whatever the job, the oldest of equals first: a ranking that doesn't beat it isn't looking at the job."""

import collections
import json
import math
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "amoire"))
import records
import settings
import store
import tools_read

P = sys.argv[1]
F = Path(sys.argv[2]) if len(sys.argv) > 2 else None
rs = records.shown(store.load(P))
lessons = {r["id"] for r in rs if r["kind"] in settings.LESSONS}
near = collections.defaultdict(set)
now = {}
for r in rs:
    for _, to in r.get("links") or []:
        if (r["id"] in lessons) != (to in lessons):
            near[r["id"]].add(to)
            near[to].add(r["id"])
events = [r for r in rs if r["id"] not in lessons and near[r["id"]] & lessons]
if not events:
    sys.exit(f"no event in {P} is linked to a lesson yet: nothing to check")
for field in ("tag", "what"):
    got, words, same, took = {}, 0, 0, []
    for e in events:
        want = near[e["id"]] & lessons
        rest = [r for r in rs if r is not e]
        q = str(e.get(field))
        t = time.perf_counter()
        shown = [r["id"] for r in tools_read.pick(P, rest, q)[0]]
        took.append(time.perf_counter() - t)
        got[e["id"]] = {
            "first": next((n for n, i in enumerate(shown, 1) if i in want), 0),
            "found": len(want & set(shown)),
            "want": len(want),
            "shown": len(shown),
        }
        words += bool(want & {r["id"] for r in tools_read.search(P, rest, q)[:8]})
        same += bool(
            want
            & set(
                sorted((r["id"] for r in rs if r["id"] in lessons), key=lambda i: -len(near[i] - {e["id"]}))[
                    : tools_read.MAX_LESSONS
                ]
            )
        )
    n = len(got)
    g = got.values()

    def share(x):
        return f"{x / n:.1%}"

    now[field] = got
    print(
        f"searching with {field}, {n} events: a right lesson is among the {tools_read.MAX_LESSONS} shown {share(sum(x['first'] > 0 for x in g))}, comes first {share(sum(x['first'] == 1 for x in g))}, mean 1/place {sum(1 / x['first'] for x in g if x['first']) / n:.3f}; "
        f"of all lessons shown {sum(x['found'] for x in g) / max(1, sum(x['shown'] for x in g)):.1%} are right; {statistics.median(took) * 1000:.0f} ms\n  for comparison: by words alone, in the first 8 records, {share(words)}; always the same three {share(same)}"
    )
if F and F.exists():
    for field, old in json.loads(F.read_text()).items():
        both = [i for i in old if i in now.get(field, {})]
        won, lost = (
            [i for i in both if bool(a[field][i]["first"]) > bool(b[field][i]["first"])]
            for a, b in ((now, {field: old}), ({field: old}, now))
        )
        k = len(won) + len(lost)
        p = min(
            1, 2 * sum(math.comb(k, j) for j in range(min(len(won), len(lost)) + 1)) / 2**k
        )  # sign test, both sides
        print(
            f"against {F.name}, {field}: {len(both)} events in both, won {', '.join(won) or 'none'}, lost {', '.join(lost) or 'none'}; p = {p:.2f}"
            + ("" if p < 0.05 else ", so this may be chance")
        )
elif F:
    F.write_text(json.dumps(now))
    print(f"written to {F}")
