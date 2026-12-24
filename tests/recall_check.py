"""Does recall bring the right lesson? Usage: recall_check.py PROJECT. Hide one past event of it, search with its description, and see whether a
lesson it is linked to is among those shown. Read only. A past event is not a real job description, so this is a hint."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1])); import server
P = sys.argv[1]; rs = server.visible(P); lesson = lambda r: r["kind"] in server.settings.LESSONS
for field in ("tag", "what"):
    n = links = words = 0
    for e in rs:
        want = {l["id"] for l in rs if lesson(l) and not lesson(e) and (any(t == e["id"] for _, t in l.get("links") or []) or any(t == l["id"] for _, t in e.get("links") or []))}
        if not want: continue
        rest = [r for r in rs if r is not e]; q = str(e.get(field)); n += 1
        links += bool(want & {r["id"] for r in server.pick(P, rest, q)[0]}); words += bool(want & {r["id"] for r in server.search(P, rest, q)[:8]})
    print(f"searching with {field}: right lesson shown {links} of {n}; by words alone, in the 8 results of before, {words} of {n}")
