#!/usr/bin/env python3
"""The dashboard on an invented memory, with a new record every few seconds, to see it move. Your own memory is not opened.

python3 ui/demo.py            opens http://127.0.0.1:4748; Ctrl-C stops it
python3 ui/demo.py --no-open  the same without opening the browser
"""

import datetime
import json
import os
import random
import shutil
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

HOME = Path(tempfile.gettempdir()) / f"amoire-demo-{os.getuid()}"
os.environ["AMOIRE_DATA"] = str(HOME)  # before the imports: they look for the memory there
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "amoire"))
import settings

settings.own_python()
import app
import complaints
import store
import worth

PORT, EVERY = 4748, 8  # seconds between two new records
PLACES = {
    "garden-planner": ["planting calendar", "onboarding", "plant search", "reminders", "photo log"],
    "podcast": ["intro", "show notes", "editing", "episode page"],
    "field-guide": ["bird index", "maps", "printing"],
    "recipe-box": ["import", "shopping list"],
}
SAID = [
    ("Much calmer, keep this one", 9, "liked"),
    ("yes, exactly this", 9, "approved"),
    ("good, let's move on", 7, "approved"),
    ("fine for now", 7, "approved"),
    ("why is this three steps? it should be one", 4, "edited"),
    ("too crowded, I can't find anything", 3, "rejected"),
    ("it looks like every other app", 3, "rejected"),
    ("this is lovely", 10, "liked"),
    ("closer, but the text is still too long", 5, "edited"),
    ("no, start over", 1, "rejected"),
    ("works, thanks", 8, "approved"),
]
JUDGED = {
    9: "clear at first sight",
    10: "delighted with the result",
    8: "works as hoped",
    7: "good enough to go on",
    5: "text too long",
    4: "too many steps",
    3: "too crowded",
    1: "missed the point",
}
LESSONS = [
    "Show one choice at a time",
    "Name the button after what it does",
    "Try the smallest version first",
    "Cut the text before the layout",
    "Ask before removing a step",
    "Test with a full list, not three rows",
    "Keep what the user typed",
    "Say what will not work yet",
    "Check it on a small screen",
    "Start from the user's own words",
]
FACTS = [
    "Used mostly on a phone",
    "Readers open it once a week",
    "Dates are written day first",
    "Must work without a connection",
    "Two people share one account",
    "Photos stay on the device",
]


def make(rnd, recs, part, day, kind):
    """One record that fits those already there."""

    def of(k):
        return [r["id"] for r in recs if r["id"][0] == k and r.get("part") == part]

    base = {
        "id": f"{kind}{sum(r['id'][0] == kind for r in recs) + 1:03d}",
        "date": day,
        "for": ["all"],
        "source": "user",
        "part": part,
    }
    if kind == "e":
        said, mark, outcome = rnd.choice(SAID)
        old = of("l")
        return {
            **base,
            "kind": "event",
            "type": "verdict",
            "tag": f"{part.capitalize()}: {JUDGED[mark]}",
            "what": f"The user looked at a new version of the {part}.",
            "said": said,
            "outcome": outcome,
            **({"score": mark} if rnd.random() < 0.4 else {"felt": mark, "felt_why": said}),
            "links": [["helped_by" if mark > 4 else "misled_by", rnd.choice(old)]]
            if old and rnd.random() < 0.6
            else [],
        }
    if kind == "l":
        tag = rnd.choice(LESSONS)
        wide = (
            {"general": tag, "when": "making something a person will judge", "short": f"{tag}."}
            if rnd.random() < 0.15
            else {"only_here": "about this part"}
        )
        return {
            **base,
            "kind": "lesson",
            "tag": tag,
            "what": f"{tag}. Learned on the {part}, where the first version did not.",
            **wide,
            "links": [["proven_by", i] for i in rnd.sample(of("e"), min(len(of("e")), rnd.choice([1, 1, 2, 3])))],
        }
    tag = rnd.choice(FACTS)
    return {
        **base,
        "kind": "fact",
        "tag": tag,
        "what": f"{tag}. This matters for the {part}.",
        "links": [["about", rnd.choice(of("e"))]] if of("e") and rnd.random() < 0.6 else [],
    }


def fill(rnd):
    shutil.rmtree(HOME, ignore_errors=True)
    settings.DATA.mkdir(parents=True)
    today = datetime.date.today()
    for (name, parts), size in zip(PLACES.items(), (74, 46, 26, 14)):
        recs = []
        for n in range(size):
            day = today - datetime.timedelta(days=int(38 * (1 - n / size) ** 1.3))
            recs.append(make(rnd, recs, rnd.choice(parts), day.isoformat(), "e" if n < 4 else rnd.choice("eeeellff")))
        settings.file(name).write_text("".join(json.dumps(r) + "\n" for r in recs))
    habits = (
        ("Moves on when content", "Often says nothing when it is good enough."),
        ("Lists faults when it disappoints", "The list is about the whole work, not only the named spots."),
    )
    settings.file("shared").write_text(
        "".join(
            json.dumps(
                {
                    "id": f"t{i:03d}",
                    "kind": "trait",
                    "date": today.isoformat(),
                    "for": ["all"],
                    "source": "user",
                    "tag": tag,
                    "what": what,
                    "said": "that's how I am",
                }
            )
            + "\n"
            for i, (tag, what) in enumerate(habits, 1)
        )
    )
    store.rebuild()
    asked(rnd)
    complained()


CHOICES = [
    (
        "Lay out every screen now, because the first one was liked",
        "one more screen first, then the rest",
        "Did one more screen first, because the last full set went wrong",
    ),
    (
        "Rewrite all the texts in one go",
        "rewrite one page and ask",
        "Rewrote everything after all: the pages share their wording this time",
    ),
    ("Replace the list by a map", "keep the list and add a small map", "Kept the list and added a small map"),
]


def asked(rnd):
    """Sessions of the last days: some asked before a costly step, some did not, and one still waits for the user."""
    now = datetime.datetime.now(datetime.timezone.utc)
    lines = []
    names = list(PLACES)[:2]
    for n in reversed(range(9)):
        name = names[n % 2]
        at = (now - datetime.timedelta(hours=5 + 11 * n)).isoformat(timespec="seconds")

        def line(what, **more):
            return lines.append(
                {"at": at, "session": f"demo{n}", "project": name, "client": "demo", "what": what, **more}
            )

        line("session")
        if n % 3 == 2:
            continue
        what, instead, end = CHOICES[n % len(CHOICES)]
        past = [r["id"] for r in store.load(name) if r.get("type") == "verdict" and worth.ended(r)]
        line("choice", choosing=what, instead=instead, shown=rnd.sample(past, min(3, len(past))))
        if n:

            def judge(rs):
                r = make(rnd, rs, rnd.choice(PLACES[name]), at[:10], "e")
                rs.append({**r, "chose": end})
                line("judged", verdict=r["id"], took=rnd.choice(("planned", "instead", "mix")))
                if n % 2:  # every other one the user judged itself, apart from the work
                    i = f"c{sum(x['project'] == name and x['what'] == 'choice' for x in lines):03d}"
                    line("rated", choices=[i], was=rnd.choice(("good", "bad")), why="the smaller step showed enough")

            store.change(name, judge)
    settings.choices().write_text("".join(json.dumps(x) + "\n" for x in lines))


COMPLAINTS = [
    "the dates are cut off on my phone",
    "why is this three steps? it should be one",
    "too crowded, I can't find anything",
    "the button does something else than it says",
    "the colours of the two lists look the same to me",
]


def complained():
    """Some open, one that came back after a claim, one checked, one the user has to look at and one closed."""
    for name in list(PLACES)[:2]:
        part = PLACES[name][0]
        verdicts = [r["id"] for r in store.load(name) if r.get("type") == "verdict"]
        session = {"client": "demo", "project": name, "hide": False}
        complaints.noted(session, [("", words) for words in COMPLAINTS], part, verdicts[0], None)
        told = {"what": "The column was too narrow; it is wider now", "measured": "The list on a 390 px screen: whole"}
        told["left"] = "Dates in the export were not looked at"
        complaints.claim(session, {"complaints": ["p001", "p002"], "look": ["p004"], **told}, None)
        again = [("p001", "the dates are cut off again, now in the export")]
        complaints.noted(session, again, part, verdicts[-1], None)
        complaints.close(session, {"complaints": ["p003"], "said": "much calmer now"})


def feed(rnd):
    while True:
        time.sleep(EVERY)
        name = rnd.choice(list(PLACES))
        try:
            store.change(
                name,
                lambda rs: rs.append(
                    make(rnd, rs, rnd.choice(PLACES[name]), datetime.date.today().isoformat(), rnd.choice("eelf"))
                ),
            )
        except SystemExit as e:
            print(e, file=sys.stderr)  # one missed record does not matter here


if __name__ == "__main__":
    rnd = random.Random(4)
    fill(rnd)
    app.PORT = PORT
    threading.Thread(target=feed, args=(rnd,), daemon=True).start()
    print(f"The dashboard with invented data: http://127.0.0.1:{PORT}", flush=True)
    if "--no-open" not in sys.argv:
        threading.Timer(1, webbrowser.open, [f"http://127.0.0.1:{PORT}"]).start()
        sys.argv.append("--no-open")
    app.main()
