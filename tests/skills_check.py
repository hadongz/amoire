"""Are the texts in skills/ still general? Compares them with your own memory: names of projects and parts, record ids, and five of the user's words in a row.
Read only. Prints counts and the names that hit, never a quote. Usage: skills_check.py"""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1])); import server
from server import store
every = store.load_all(); names = set(every) | {r["part"] for rs in every.values() for r in rs if len(r.get("part") or "") > 3}
quotes = set().union(*(server.grams(r.get("said")) for rs in every.values() for r in rs)); bad = 0
for n, t in server.SKILLS.items():
    hits = [x for x in names if re.search(rf"(?<!\w){re.escape(x)}(?!\w)", t, re.I)], server.ID.findall(t), len(server.grams(t) & quotes); bad += any(hits)
    print(f"{n}: {len(t.split())} words; names {hits[0] or 'none'}, record ids {hits[1] or 'none'}, runs of the user's words {hits[2]}")
print(f"compared with {len(names)} names and {len(quotes)} runs of five words"); sys.exit(bool(bad))
