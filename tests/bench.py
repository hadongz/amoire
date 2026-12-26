"""Did a change make amoire better? Asks any two versions the same questions on the same frozen memory and compares the answers.

  bench.py [VERSION ...]     asks these versions, then shows every version asked so far, and compares the last two named. VERSION: a commit, a tag, or a folder with the code; "all": every commit of the main line.
                             None: the code as it is now, against the last commit. One: that one against the code as it is now
  bench.py --freeze NAME     makes a new set of questions from the memory as it is now. Older sets stay; --set NAME uses one of them, else the newest counts

Each version is taken out of git into a temporary folder, loads the frozen records with its own code and is asked over MCP, as an app would. Only the ids in its replies are kept, so marks can be added later without asking again.
Your memory is read by --freeze and by nothing else, and never written. The sets lie in data/bench: they hold your words. No model is called.

What is asked
  hidden    one past event at a time is made blank, then recall gets its title, and its description. Right: a lesson that was linked to it is shown. The links were made by agents that saw recall's replies, which favours the ranking of that time
  real      real.json, by hand: past searches, each on the records that existed then, with marks for what is shown: 2 speaks to this very job, 1 useful background, 0 no use. What a reply only names by its title is counted apart: it helps only if the agent opens it, and that this can't tell. The list of all other lessons is counted apart too (others): it is there whatever the question
  far       far.json, by hand: past searches and the lessons of other projects that fit them
  saves     each past save again, on the records before it, without saying which older record it ends. Right: the reply names that record. Needless: it asks although nothing ended
What it can't tell: whether an agent then does better work. That takes the same jobs done with and without amoire."""

import collections
import concurrent.futures
import datetime
import hashlib
import io
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "amoire"
sys.path.insert(0, str(SRC))
import records
import settings

ASKS = 2  # raise it when a version would be asked differently: older answers then no longer count
HEAD = re.compile(
    r"((?:[\w.-]+:)?[eifrlt]\d{3,}) (?:verdict|fault|review|test|score|event|idea|fact|rule|lesson|trait)\b"
)  # how every version starts a record in a reply
OTHERS = re.compile(
    r"\n\nThe other lessons of this project, newest first\..*?(?=\n\n[A-Z]|\Z)", re.S
)  # the list of all other lessons: no search picked them, so they are counted apart, or every lesson would be found for free
BLANK = "blankedrecord"  # no question holds this word


def home():
    return settings.STORE.parent / "bench"


def read(path):
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def loads(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


# ---- the frozen set ----
def freeze(name):
    new = home() / name
    last = newest()
    if new.exists():
        sys.exit(f"{new} is there already, and a set never changes: take another name")
    (new / "projects").mkdir(parents=True)
    os.chmod(home(), 0o700)
    for f in settings.DATA.glob("*.jsonl"):
        shutil.copy(f, new / "projects")
    (new / "settings.json").write_text(
        json.dumps({n: {k: v for k, v in s.items() if k != "copy"} for n, s in settings.SETTINGS.items()})
    )  # without the copy, or a save in here would land in a real project
    for f in ("real.json", "far.json"):
        if last and (last / f).exists():
            shutil.copy(last / f, new)  # ids are never used twice, so marks stay true
    hidden, saves = [], []
    for f in sorted((new / "projects").glob("*.jsonl")):
        p, rs = f.stem, read(f)
        seen = records.shown(rs)
        lessons = {r["id"] for r in seen if r["kind"] in settings.LESSONS}
        near = collections.defaultdict(set)
        if p == settings.SHARED:
            continue
        for r in seen:
            for rel, to in r.get("links", []):
                if (r["id"] in lessons) != (to in lessons) and rel != "misled_by":
                    near[r["id"]].add(to)
                    near[to].add(r["id"])
        hidden += [
            {"project": p, "id": r["id"], "want": sorted(near[r["id"]] & lessons)}
            for r in seen
            if r["id"] not in lessons and near[r["id"]] & lessons
        ]

        def ends(r):
            return sorted({to for rel, to in r.get("links", []) if rel == "replaces"} | set(r.get("corrects", [])))

        saves += [
            {"project": p, "id": r["id"], "want": ends(r)}
            for r in rs
            if r.get("via") and r["kind"] in ("fact", "lesson", "idea")
        ]  # via: saved by an agent, not moved in from elsewhere
    (new / "questions.json").write_text(json.dumps({"hidden": hidden, "saves": saves}))
    return new


def newest():
    return max(
        (d for d in home().glob("*") if (d / "questions.json").exists()),
        key=lambda d: (d / "questions.json").stat().st_mtime,
        default=None,
    )


def blank(r):
    """The record stays, or an idea resting on it would no longer be valid, but nothing is left that a search or a ranking could use."""
    return {
        **{
            k: v
            for k, v in r.items()
            if k in ("id", "kind", "type", "date", "at", "for", "outcome", "source", "status")
        },
        "tag": BLANK,
        "what": BLANK,
        **({"said": BLANK} if r.get("said") else {}),
        "links": [l for l in r.get("links", []) if l[0] == "proven_by"],
    }


def state(every, keep=lambda p, n, r: True, hide=None):
    """The records a version gets: without sealed guesses, which recall never shows and older versions can't read, and without links to what isn't there."""
    out = {
        p: [
            blank(r) if (p, r["id"]) == hide else r
            for n, r in enumerate(rs)
            if r.get("type") != "prediction" and keep(p, n, r)
        ]
        for p, rs in every.items()
    }
    have = {f"{p}:{r['id']}" for p, rs in out.items() for r in rs}

    def there(p, i):
        return i.startswith("check:") or (i if ":" in i else f"{p}:{i}") in have

    return {
        p: [
            {
                **r,
                **{
                    k: [x for x in r[k] if there(p, x[1] if k == "links" else x)]
                    for k in ("links", "corrects", "seen")
                    if k in r
                },
            }
            for r in rs
        ]
        for p, rs in out.items()
        if rs
    }


# ---- one version, as a black box ----
class Version:
    def __init__(self, what):
        folder = Path(what).expanduser() if what else ROOT
        self.name = "now" if not what else Path(what).name
        self.day = ""
        self.links = set()  # links: kinds of link it doesn't know
        code = folder / "src/amoire" if (folder / "src/amoire/server.py").exists() else folder
        if not what or (code / "server.py").exists():
            self.files = {
                str(f.relative_to(code)): f.read_bytes()
                for g in ("*.py", "skills/*.md")
                for f in sorted(code.glob(g))
            }
            req = folder / "requirements.txt"
            self.files["requirements.txt"] = req.read_bytes() if req.exists() else (ROOT / "requirements.txt").read_bytes()
        else:

            def git(*a):
                return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True)

            tar = git("archive", what)
            if tar.returncode:
                sys.exit(f"{what} is neither a commit nor a folder with server.py")
            with tarfile.open(fileobj=io.BytesIO(tar.stdout)) as t:
                self.files = {}
                for m in t:
                    name = m.name[len("src/amoire/") :] if m.name.startswith("src/amoire/") else m.name
                    if m.isfile() and re.fullmatch(r"[^/]+\.py|skills/[^/]+\.md|requirements\.txt", name):
                        self.files[name] = t.extractfile(m).read()
            self.name, self.day = git("log", "-1", "--format=%h %cI", what).stdout.decode().split()
        self.code = hashlib.sha256(
            b"".join(k.encode() + b"\0" + v + b"\0" for k, v in sorted(self.files.items()) if k != "app.py")
        ).hexdigest()[:12]

    def ask(self, records_, config, project, calls):
        """[(reply, milliseconds)] of one session. Raises if the version can't load the records."""
        with tempfile.TemporaryDirectory(prefix="amoire-bench-") as d:
            d = Path(d)
            env = {k: v for k, v in os.environ.items() if not k.startswith(("AMOIRE", "CLAUDE", "GIT_"))}
            cwd = d / "in" / project
            cwd.mkdir(parents=True)
            for k, v in {**self.files, "data/settings.json": config.encode()}.items():
                (d / k).parent.mkdir(parents=True, exist_ok=True)
                (d / k).write_bytes(v)
            gone = self.load(d, env, records_)
            p = subprocess.Popen(
                [sys.executable, str(d / "server.py"), "--client", "bench"],
                cwd=cwd,
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
            )

            def say(method, params):
                t = time.perf_counter()
                p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
                p.stdin.flush()
                line = p.stdout.readline()
                if not line:
                    raise RuntimeError(f"{self.name}: the server stopped at {method}")
                return json.loads(line)["result"], (time.perf_counter() - t) * 1000

            try:
                hello = say("initialize", {"protocolVersion": "2025-06-18", "clientInfo": {"name": "bench"}})[0]
                tools = say("tools/list", {})[0]["tools"]
                knows = {t["name"]: set(t["inputSchema"]["properties"]) for t in tools}
                out = []
                for tool, args in calls:
                    r, ms = say(
                        "tools/call",
                        {
                            "name": tool,
                            "arguments": {
                                k: v for k, v in args.items() if k in knows[tool] and v not in (None, [], "")
                            },
                        },
                    )
                    out.append((r["content"][0]["text"], ms))
                return out, {
                    "fixed": len(hello.get("instructions", "")) + len(json.dumps(tools, ensure_ascii=False)),
                    "gone": gone,
                }
            finally:
                p.stdin.close()
                p.wait()
                p.stdout.close()

    def load(self, d, env, every):
        """Its own rebuild reads the plain copies. What an older version refuses is left out, and counted: a kind of link it doesn't know, or else the record."""
        gone = set()
        for _ in range(8):
            shutil.rmtree(d / "data/graph", ignore_errors=True)
            shutil.rmtree(d / "data/projects", ignore_errors=True)
            (d / "data/projects").mkdir()
            now = state(
                {
                    p: [{**r, "links": [l for l in r.get("links", []) if l[0] not in self.links]} for r in rs]
                    for p, rs in every.items()
                },
                lambda p, n, r: f"{p}:{r['id']}" not in gone,
            )
            for p, rs in now.items():
                (d / f"data/projects/{p}.jsonl").write_text(
                    "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rs), encoding="utf-8"
                )
            r = subprocess.run(
                [sys.executable, str(d / "memory.py"), "rebuild"], cwd=d, env=env, capture_output=True, text=True
            )
            said = r.stdout + r.stderr
            if not r.returncode:
                return sorted(gone)
            todo = next((p for p in sorted(now) if not re.search(rf"^{re.escape(p)}: \d+ records", said, re.M)), "")
            was = len(gone), len(self.links)
            for p, i, why in re.findall(r"^\s*(?:([\w.-]+): )?([eifrlt]\d{3,}): (.*)$", said, re.M):
                link = re.search(r"unknown link '(\w+)'", why)
                self.links.add(link[1]) if link else gone.add(f"{p or todo}:{i}")
            if was == (len(gone), len(self.links)):
                break
        raise RuntimeError(f"{self.name} can't load the records: {said[:500]}")


def picked(text):
    return OTHERS.sub("", text)


def listed(text):
    return ids("".join(OTHERS.findall(text)))


def ids(text, full=True):
    """The records a reply shows in full, in order, or those it only names by their title: nothing indented follows. The first version named shared ones without saying so."""
    out, shared, lines = [], False, text.splitlines()
    for l, below in zip(lines, lines[1:] + [""]):
        m = HEAD.match(l)
        shared = shared or l.startswith("Shared:")
        if m and below.startswith("  ") == full:
            out.append(m[1] if ":" in m[1] or not shared and m[1][0] != "t" else "shared:" + m[1])
    return out


def run(v, S):
    """Asks one version everything, or finds what it answered before."""
    file = S / "answers" / f"{v.code}.json"
    old = loads(file)
    if old and old["asks"] == ASKS:
        return old
    every = {f.stem: read(f) for f in sorted((S / "projects").glob("*.jsonl"))}
    config = (S / "settings.json").read_text()
    called = {p: s.get("part", "part") for p, s in json.loads(config).items()}
    Q = loads(S / "questions.json")
    real, far = loads(S / "real.json"), loads(S / "far.json")
    by = {(p, r["id"]): (n, r) for p, rs in every.items() for n, r in enumerate(rs)}
    out = {
        "asks": ASKS,
        "code": v.code,
        "name": v.name,
        "day": v.day,
        "asked": datetime.datetime.now().isoformat(timespec="minutes"),
    }

    def recall(q):
        return ("recall", {"about": q["about"]})

    # The whole memory first, alone on the machine: it finds what this version can't read, and gives the times and sizes.
    base = state(every)
    far_by, sizes, times = {}, [], []
    for p in dict.fromkeys(q["project"] for q in far + real) or list(every)[:1]:
        qs = [(k, n, q) for k, l in (("far", far), ("real", real)) for n, q in enumerate(l) if q["project"] == p] or [
            ("none", 0, {"about": "what to watch out for"})
        ]
        got, info = v.ask(base, config, p, [recall(q) for *_, q in qs])
        for (k, n, _), (text, ms) in zip(qs, got):
            sizes.append(len(text))
            times.append(ms)
            if k == "far":
                far_by[n] = [i for i in ids(text) if ":" in i and not i.startswith("shared:")]
    out |= {
        "fixed": info["fixed"],
        "reply": round(statistics.mean(sizes)),
        "ms": round(statistics.median(times), 1),
        "left_out": info["gone"] + sorted(f"every {l}" for l in v.links),
        "far": [far_by[n] for n in range(len(far))],
    }
    firsts = []  # letters of the first reply in a session: later ones can be shorter

    def hidden(q):
        r = by[q["project"], q["id"]][1]
        got = [
            t
            for t, _ in v.ask(
                state(every, hide=(q["project"], q["id"])),
                config,
                q["project"],
                [recall({"about": r["tag"]}), recall({"about": r["what"]})],
            )[0]
        ]
        firsts.append(len(got[0]))
        return [ids(picked(t)) for t in got]

    def past(q):
        """On the records of that moment. One without a time of day counts from its day on."""

        def there(p, n, r):
            return r["at"] < q["at"] if r.get("at") else r["date"] <= q["at"][:10]

        text = v.ask(state(every, there), config, q["project"], [recall(q)])[0][0][0]
        return [[i for i in x if ":" not in i] for x in (ids(picked(text)), ids(picked(text), False), listed(text))]

    def save(q):
        n, r = by[q["project"], q["id"]]
        links = [to for rel, to in r.get("links", []) if rel in ("proven_by", "about")]
        args = {
            "kind": r["kind"],
            "what": r["what"],
            "title": r["tag"],
            "said": r.get("said"),
            "part": r.get(called.get(q["project"], "part")),
            "area": ",".join(r["for"]),
            "links": links,
            "ask": r.get("ask"),
            **{k: r.get(k) for k in ("general", "when")},
            "only_here": None if r.get("general") else r.get("only_here") or "the reason was not kept",
        }
        if r["kind"] == "fact":
            args["only_here"] = None
        if r["kind"] == "lesson":
            args["check"] = r.get("check") or "The question was not kept?"  # versions that don't know it don't get it
        text = v.ask(
            state(every, lambda p, m, x: p != q["project"] or m < n), config, q["project"], [("remember", args)]
        )[0][0][0]
        return {"named": ids(text), "saved": text.startswith("saved")}

    with concurrent.futures.ThreadPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool:
        got = [list(pool.map(f, qs)) for f, qs in ((hidden, Q["hidden"]), (past, real), (save, Q["saves"]))]
    out |= {
        "hidden": got[0],
        "real": [x for x, _, _ in got[1]],
        "titles": [x for _, x, _ in got[1]],
        "others": [x for *_, x in got[1]],
        "saves": got[2],
    } | {"first": round(statistics.mean(firsts or [0]))}
    file.parent.mkdir(exist_ok=True)
    file.write_text(json.dumps(out))
    return out


# ---- what the answers are worth ----
def scores(a, S):
    """{measure: one number per question}. Higher is better, but for those named in FEWER."""
    Q, real, far = loads(S / "questions.json"), loads(S / "real.json"), loads(S / "far.json")

    def hit(k):
        return [int(bool(set(q["want"]) & set(x[k]))) for q, x in zip(Q["hidden"], a["hidden"])]

    titles, others = (a.get(k) or [[] for _ in real] for k in ("titles", "others"))

    def mark(shown, *m):
        return [
            sum(q["marks"].get(i) in m for i in x) for q, x in zip(real, shown)
        ]  # versions asked before there were titles have none

    ended = [(q, x) for q, x in zip(Q["saves"], a["saves"]) if q["want"]]
    rest = [x for q, x in zip(Q["saves"], a["saves"]) if not q["want"]]
    return {
        "hidden, by title": hit(0),
        "hidden, by description": hit(1),
        "real, useful shown": mark(a["real"], 1, 2),
        "real, to the point": mark(a["real"], 2),
        "real, no use": mark(a["real"], 0),
        "titles, useful": mark(titles, 1, 2),
        "titles, to the point": mark(titles, 2),
        "titles, no use": mark(titles, 0),
        "others, useful": mark(others, 1, 2),
        "others, to the point": mark(others, 2),
        "others, no use": mark(others, 0),
        "far, right": [len(set(q["want"]) & set(x)) for q, x in zip(far, a["far"])],
        "far, wrong": [len(set(x) - set(q["want"])) for q, x in zip(far, a["far"])],
        "saves, outdated named": [len(set(q["want"]) & set(x["named"])) for q, x in ended],
        "saves, asked needlessly": [int(bool(x["named"])) for x in rest],
    }


FEWER = {"real, no use", "titles, no use", "others, no use", "far, wrong", "saves, asked needlessly"}


def chance(won, lost):
    """Sign test, both sides: how often a coin would give a split at least this uneven."""
    k = won + lost
    return min(1, 2 * sum(math.comb(k, j) for j in range(min(won, lost) + 1)) / 2**k) if k else 1


def table(runs, S):
    ended = loads(S / "questions.json")["saves"]
    Q, real = loads(S / "questions.json")["hidden"], loads(S / "real.json")
    links = collections.Counter((q["project"], i) for q in Q for i in q["want"])
    names = list(scores(runs[0], S))
    all_ = [(a, scores(a, S)) for a in runs]

    def top(q):
        return sorted(
            {i for p, i in links if p == q["project"]}, key=lambda i: (-(links[q["project"], i] - (i in q["want"])), i)
        )[:3]

    same = sum(bool(set(top(q)) & set(q["want"])) for q in Q)
    wide = max(len(a["name"]) for a in runs) + 1

    def row(head, cells):
        return print(f"  {head:27s}" + "".join(f"{c:>{max(wide, 9)}s}" for c in cells))

    print(f"set {S.name}\n")
    row("", [a["name"] for a in runs])
    for m in names:
        if all_[0][1][m]:
            n = len(all_[0][1][m])
            row(
                f"{m}" + ("  (fewer)" if m in FEWER else ""),
                [
                    (
                        f"{sum(s[m]) / n:.1%}"
                        if m.startswith("hidden")
                        else f"{sum(s[m])}/{sum(len(q['want']) for q in ended)}"
                        if m == "saves, outdated named"
                        else f"{sum(s[m])}/{n}"
                        if m.startswith("saves")
                        else f"{sum(s[m])}"
                    )
                    for _, s in all_
                ],
            )
    row("letters in a first reply", [str(a["first"]) for a in runs])
    row("letters in a later one", [str(a["reply"]) for a in runs])
    row("letters in every session", [str(a["fixed"]) for a in runs])
    row("milliseconds per recall", [f"{a['ms']:.0f}" for a in runs])
    for k, label in (
        ("real", "real, shown without a mark"),
        ("titles", "titles, without a mark"),
        ("others", "others, without a mark"),
    ):
        if real:
            row(label, [str(sum(i not in q["marks"] for q, x in zip(real, a.get(k) or []) for i in x)) for a in runs])
    print(
        f"\n  hidden: {len(Q)} events. Showing the three lessons with the most links whatever the question: {same / max(1, len(Q)):.1%}. real: {len(real)} searches, sums over all of them."
    )
    for a in runs:
        if a["left_out"]:
            print(f"  {a['name']} can't read, so it was left out: {', '.join(a['left_out'])}")


def compare(a, b, S):
    x, y = scores(a, S), scores(b, S)
    print(f"\n{a['name']} -> {b['name']}")
    if a["code"] == b["code"]:
        print("  the same code")
        return
    for m in x:
        if not x[m]:
            continue
        d = [(q - p) * (-1 if m in FEWER else 1) for p, q in zip(x[m], y[m])]
        won, lost = sum(v > 0 for v in d), sum(v < 0 for v in d)
        p = chance(won, lost)
        print(
            f"  {m:27s}"
            + (
                f"better in {won}, worse in {lost} of {len(d)}; "
                + ("BETTER" if won > lost else "WORSE") * (p < 0.05)
                + ("may be chance" if p >= 0.05 else "")
                + f" (p = {p:.2g})"
                if won + lost
                else f"no change in {len(d)}"
            )
        )
    for k, label in (
        ("first", "letters in a first reply"),
        ("reply", "letters in a later one"),
        ("fixed", "letters in every session"),
        ("ms", "milliseconds per recall"),
    ):
        print(f"  {label:27s}{a[k]:g} -> {b[k]:g}" + (f" ({(b[k] - a[k]) / a[k]:+.0%})" if a[k] else ""))
    print(
        f"  Fewer than 6 changed questions, all one way, can't be told from chance. And with {len(x)} measures, luck alone brings one of them under p = 0.05 in up to {1 - 0.95 ** len(x):.0%} of comparisons: look for what the change was meant to do."
    )


def main(args):
    if "--freeze" in args:
        print(f"frozen: {freeze(args[args.index('--freeze') + 1])}")
        return
    S = (
        home() / args.pop(args.index("--set") + 1)
        if "--set" in args
        else newest() or freeze(f"{datetime.date.today()}")
    )
    what = [a for a in args if a != "--set"]
    log = subprocess.run(
        ["git", "-C", str(ROOT), "log", "--first-parent", "--reverse", "--format=%h"], capture_output=True, text=True
    ).stdout.split()
    if what == ["all"]:
        what = log + [None]
    elif len(what) < 2:
        what = [*(what or log[-1:]), None]
    asked = []
    for w in what:
        t = time.time()
        v = Version(w)
        asked.append({**run(v, S), "name": v.name, "day": v.day})
        print(f"{v.name}: {time.time() - t:.0f} s", file=sys.stderr)
    old = [a for a in map(loads, (S / "answers").glob("*.json")) if a["asks"] == ASKS and a["day"]]
    known = {
        a["code"]: a for a in asked + old
    }  # one line per code: commits that changed neither code nor skills are the same version
    table(sorted(known.values(), key=lambda a: a["day"] or "9"), S)
    compare(*asked[-2:], S)


if __name__ == "__main__":
    settings.own_python()
    main(sys.argv[1:])
