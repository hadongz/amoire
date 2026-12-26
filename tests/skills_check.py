"""Are the texts in skills/ still general? Compares them with your own memory: names of projects and parts, record ids, and five of the user's words in a row.
Read only. Prints counts and the names that hit, never a quote. Usage: skills_check.py"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "amoire"))
import reply
import store
import tools_read

every = store.load_all()
names = set(every) | {r["part"] for rs in every.values() for r in rs if len(r.get("part") or "") > 3}
quotes = set().union(*(reply.runs(r.get("said")) for rs in every.values() for r in rs))
bad = 0
for n, t in reply.SKILLS.items():
    hits = (
        [x for x in names if re.search(rf"(?<!\w){re.escape(x)}(?!\w)", t, re.I)],
        tools_read.ID.findall(t),
        len(reply.runs(t) & quotes),
    )
    bad += any(hits)
    print(
        f"{n}: {len(t.split())} words; names {hits[0] or 'none'}, record ids {hits[1] or 'none'}, runs of the user's words {hits[2]}"
    )
print(f"compared with {len(names)} names and {len(quotes)} runs of five words")
sys.exit(bool(bad))
