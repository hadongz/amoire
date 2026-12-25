import contextlib, datetime, http.client, io, json, os, re, sqlite3, subprocess, sys, tempfile, threading, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
SAFE = tempfile.TemporaryDirectory(); os.environ["AMOIRE_DATA"] = SAFE.name; [os.environ.pop(k, None) for k in ("CLAUDE_CONFIG_DIR", "XDG_DATA_HOME")]  # before the imports, so that nothing here can reach the real memory, not even in a process a test starts
import app, installer, lookup, memory, migrate, repair, records, server, settings, store, worth

SECRET = "please never make the robot walk like that again"


class Memory(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(); self.addCleanup(self.d.cleanup); d = Path(self.d.name)
        old = settings.STORE, settings.DATA, settings.BACKUP, settings.MIRROR, settings.AREAS, settings.CALLED; self.addCleanup(lambda: [setattr(settings, k, v) for k, v in zip(("STORE", "DATA", "BACKUP", "MIRROR", "AREAS", "CALLED"), old)])
        (d / "film").mkdir(); self.copy = d / "film/memory.jsonl"; settings.STORE, settings.DATA, settings.BACKUP, settings.MIRROR, settings.AREAS = d / "store/graph", d / "store/projects", d / "store/backup", {"film": self.copy}, {"film": ["story", "all"]}; settings.CALLED = {}
        os.environ["AMOIRE_DATA"] = str(d / "store"); self.addCleanup(os.environ.__setitem__, "AMOIRE_DATA", SAFE.name)
        self.cc = lambda p: {"client": "claude-code", "hide": False, "project": p}
        self.oc = lambda p: {"client": "opencode", "hide": True, "project": p}

    def film(self, *rs):
        more = {"prediction": {"part": "v", "status": "sealed", "guess": {"score": 7, "complaints": []}}, "verdict": {"said": "ok", "outcome": "liked"}, "idea": {"ask": "q"}, "rule": {"test": "t"}}
        store.write(settings.file("film"), "".join(json.dumps({"date": "2026-01-01", "for": ["all"], "tag": "t", "source": "user", **more.get(r.get("type") or r["kind"], {}), **r}) + "\n" for r in rs)); self.copy.write_text(settings.file("film").read_text()); store.adopt("film")

    def cmd(self, project, *a, stdin=""):
        """What the command prints."""
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["memory.py", "--project", project, *a]), mock.patch.object(sys, "stdin", io.StringIO(stdin)), contextlib.redirect_stdout(out): memory.main()
        return out.getvalue()

    def test_nothing_here_reaches_the_real_memory(self):
        real = [ROOT / "data", Path.home() / ".amoire"]; code = f"import sys;sys.path.insert(0,{str(ROOT)!r});import settings;print(settings.STORE, settings.DATA, settings.BACKUP, sep='\\n')"
        here = [settings.STORE, settings.DATA, settings.BACKUP, *settings.MIRROR.values()]; there = [Path(p) for p in subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.split()]
        self.assertEqual(there, here[:3])  # a process a test starts uses the same temporary folder
        for p in here + there: self.assertFalse([r for r in real if r in p.parents], p)

    def test_the_command_starts_as_a_program(self):
        """With the system's Python, as people type it: it has no Relate, so own_python must take over."""
        run = lambda *a: subprocess.run(["/usr/bin/python3", str(ROOT / "memory.py"), "--project", "a", *a], capture_output=True, text=True)
        r = run("add", "fact", "--tag", "t", "--what", "x", "--source", "ours"); self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "f001\n", "")); self.assertEqual(store.load("a")[0]["what"], "x")
        r = run("check"); self.assertEqual((r.returncode, r.stdout), (0, "ok: 1 records\n"))

    def test_every_file_is_packed(self):
        """The pip package holds only the files named in pyproject.toml. A forgotten one breaks nothing here, only there."""
        packed = (ROOT / "pyproject.toml").read_text()
        for f in [*ROOT.glob("*.py"), *ROOT.glob("skills/*"), *ROOT.glob("web/*")]: n = f.relative_to(ROOT); self.assertIn(f'"{n}" = "amoire/{n}"', packed)

    def test_both_apps_share_and_projects_do_not(self):
        server.remember(self.cc("board"), {"kind": "lesson", "check": "Seen?", "only_here": "w", "what": "Check the regulator's polarity before power-up"})
        server.remember(self.oc("web"), {"kind": "fact", "what": "Deploys go through staging"})
        server.remember(self.oc("web"), {"kind": "fact", "what": "The user prefers short answers", "shared": True})
        self.assertIn("polarity", server.recall(self.oc("board"), {"about": "power regulators"}))
        self.assertNotIn("polarity", server.recall(self.cc("web"), {"about": "power regulators polarity"}))
        for p in ("web", "board", None): self.assertIn("short answers", server.recall(self.cc(p), {"about": "answer"}))
        self.assertIn("polarity", server.recall(self.cc("web"), {"about": "polarity", "project": "Board"}))

    def test_time_and_order(self):
        self.film({"id": "f001", "kind": "fact", "what": "an old one"}, {"id": "f002", "kind": "fact", "what": "same day, saved later"})
        for w in ("first", "second"): server.remember(self.cc("film"), {"kind": "fact", "what": w})
        rs = store.load("film"); self.assertNotIn("at", rs[0]); self.assertRegex(rs[2]["at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00$")
        self.assertEqual([r["id"] for r in records.newest(rs)], ["f004", "f003", "f002", "f001"])
        self.assertEqual(records.when(rs[0]), "2026-01-01"); self.assertRegex(records.when(rs[2]), r" \d\d:\d\d$"); self.assertEqual(records.when({**rs[2], "date": "2025-05-05"}), "2025-05-05")
        self.assertEqual([r["id"] for r in records.newest([{"id": "b", "date": "2026-01-02", "at": "2026-01-02T09:00:00+00:00"}, {"id": "a", "date": "2026-01-02", "at": "2026-01-02T08:00:00+00:00"}])], ["b", "a"])
        store.change("film", lambda rs: rs[0].update(gist="x")); self.assertNotIn("at", store.load("film")[0])  # a later change is not a new memory
        kept = store.load("film"); store.rebuild(); self.assertEqual(store.load("film"), kept)

    def test_quotes_hidden(self):
        server.remember(self.cc("a"), {"kind": "verdict", "gist": "g", "part": "v", "felt": 5, "felt_why": "w", "what": "Robot walk disliked", "said": SECRET})
        server.remember(self.cc("a"), {"kind": "lesson", "check": "Seen?", "only_here": "w", "what": f"They said: {SECRET.upper()}!"})
        self.assertIn(SECRET, server.recall(self.cc("a"), {"about": "robot"}))
        t = server.recall(self.oc("a"), {"about": "robot"}); self.assertIn("Robot walk disliked", t); self.assertNotIn("never make", t.lower())

    def test_replace(self):
        server.remember(self.cc("a"), {"kind": "fact", "what": "Uses node 20"}); server.remember(self.cc("a"), {"kind": "fact", "what": "Uses node 24", "replaces": "f001"})
        for t in (server.recall(self.cc("a"), {"about": "node"}), server.recall(self.cc("a"), {"full": True})): self.assertIn("24", t); self.assertNotIn("node 20", t)
        self.assertEqual(len(store.load("a")), 2)
        with self.assertRaises(ValueError): server.remember(self.cc("b"), {"kind": "fact", "what": "x", "replaces": "f001"})

    def test_links_draw_the_map(self):
        server.remember(self.cc("a"), {"kind": "verdict", "gist": "g", "part": "v", "felt": 5, "felt_why": "w", "what": "Lid too slow", "said": "too slow"}); server.remember(self.oc("a"), {"kind": "lesson", "check": "Seen?", "only_here": "w", "what": "Open lids fast", "links": ["e001"]})
        self.assertIn("supports l001", server.remember(self.cc("a"), {"kind": "verdict", "gist": "g", "part": "v", "felt": 5, "felt_why": "w", "what": "Door too slow", "said": "slow", "links": ["l001"]}))
        self.film({"id": "e001", "kind": "event", "type": "prediction", "what": "sealed"}, {"id": "i001", "kind": "idea", "tag": "Alive", "what": "x", "links": [["proven_by", "e002"], ["proven_by", "e001"]]}, {"id": "e002", "kind": "event", "type": "verdict", "what": "stiff", "part": "v"})
        nodes, links = app.graph(); k = {n["key"]: n for n in nodes}
        self.assertEqual(set(k), {"project:a", "part:a/v", "a:e001", "a:e002", "a:l001", "project:film", "part:film/v", "film:i001", "film:e002"}); self.assertEqual(k["film:i001"]["group"], "lesson")
        self.assertEqual({l for l in links if l[1] != "PART_OF"}, {("a:l001", "PROVEN_BY", "a:e001"), ("a:l001", "PROVEN_BY", "a:e002"), ("film:i001", "PROVEN_BY", "film:e002")}); self.assertIn(("film:e002", "PART_OF", "part:film/v"), links)

    def test_lesson_comes_with_its_event(self):
        for a in ({"kind": "verdict", "gist": "g", "part": "v", "felt": 5, "felt_why": "w", "what": "The bridge scene felt dead", "said": "boring", "title": "dead scene"}, {"kind": "lesson", "check": "Seen?", "only_here": "w", "what": "Let the ground react", "links": ["e001"]}, {"kind": "lesson", "check": "Seen?", "only_here": "w", "what": "Weigh voices evenly"},
                  *({"kind": "fact", "what": f"bridge number {i}", "title": "n", "still_true": [f"f{j:03d}" for j in range(1, i + 1)]} for i in range(9))): server.remember(self.cc("a"), a)
        t = server.recall(self.cc("a"), {"about": "animate the bridge scene"}); self.assertLess(t.index("ground react"), t.index("bridge scene")); self.assertIn("learned from: e001", t); self.assertNotIn("voices", t)
        self.assertNotIn("bridge number", t)  # nearly every record here says bridge, so that word alone is no match
        t = server.recall(self.cc("a"), {"about": "1 2 3 4 5 6 7"}); self.assertEqual((t.count("bridge number"), t.count("[n]")), (server.MAX_FULL, 7)); self.assertIn("f009", self.cmd("a", "find", "bridge")); self.assertIn("voices", server.recall(self.cc("a"), {"about": "voice"}))
        self.film({"id": "r001", "kind": "rule", "what": "short lines", "status": "waiting"}); self.assertIn("not approved", server.recall(self.cc("film"), {"about": "lines"}))

    def test_the_best_events_in_full_and_the_next_as_titles(self):
        """The agent knows its job better than a search does, so it chooses among the titles, and recall with the ids opens them."""
        from tests import bench
        c = self.cc("a"); n = server.MAX_FULL + server.MAX_TITLES + 2; mine = "far too slow for me"; words = "amber birch cedar dahlia ebony fern ginger hazel iris juniper kelp lotus maple nettle".split(); self.assertEqual(len(words), n)
        store.change("a", lambda rs: rs.extend({"id": f"e{i + 1:03d}", "kind": "event", "type": "verdict", "date": "2026-01-01", "for": ["all"], "tag": mine if i == 8 else f"title {i + 1}", "what": f"story {i + 1}: " + w, "said": mine, "outcome": "liked", "source": "user", "felt": 5, "felt_why": "w", "links": []} for i, w in enumerate(words)))
        t = server.recall(c, {"about": " ".join(words)}); lines = t.splitlines(); there = [l.split()[0] for l in lines if re.match(r"e\d{3} verdict", l)]
        self.assertEqual((len(there), t.count("story ")), (server.MAX_FULL + server.MAX_TITLES, server.MAX_FULL)); self.assertLess(t.index("What happened before"), t.index("only the titles"))
        self.assertEqual((bench.ids(t), bench.ids(t, False)), (there[:server.MAX_FULL], there[server.MAX_FULL:]))  # the benchmark tells the two apart
        self.assertEqual(server.recall(c, {"about": " ".join(there[-3:])}).count("what: story "), 3)  # several at once, as the reply says
        self.assertEqual(server.recall(c, {"about": ""}).count("story "), server.MAX_EVENTS); self.assertNotIn("only the titles", server.recall(c, {"about": "amber"}))
        muted = server.recall({**c, "hide": True}, {"about": " ".join(words)}); self.assertIn(f"[{mine}]", t); self.assertNotIn(mine, muted); self.assertIn(f"[{server.HIDDEN}]", muted)  # a title can repeat the user's words too

    def test_no_score_means_read_the_reply(self):
        v = {"kind": "verdict", "gist": "g", "part": "v", "what": "intro", "said": "fine, next"}
        with self.assertRaisesRegex(ValueError, "read their reply"): server.remember(self.cc("a"), v)
        for bad in ({"felt": 7}, {"felt": 11, "felt_why": "w"}):
            with self.assertRaises(ValueError): server.remember(self.cc("a"), {**v, **bad})
        self.assertEqual(store.load("a"), [])
        server.remember(self.cc("a"), {**v, "felt": 7, "felt_why": "moves on"}); server.remember(self.cc("a"), {**v, "score": 8, "felt": 2, "felt_why": "w"})
        server.remember(self.cc("a"), {**v, "felt_why": "a bare choice"}); self.assertIsNone(worth.mark(store.load("a")[2]))
        a, b = store.load("a")[:2]; self.assertEqual((a["felt"], a.get("score"), b["score"], b.get("felt")), (7, None, 8, None))  # a reading never sits next to, or poses as, the user's number
        t = server.recall(self.cc("a"), {}); self.assertIn("no score given; read from their reply as about 7/10", t); self.assertIn("the user gave it 8/10", t)

    def test_a_verdict_names_what_failed_and_where(self):
        """Both ways of saving refuse a verdict that later searches could not place, and name all that is missing at once."""
        c = self.cc("a"); V = {"kind": "verdict", "what": "w", "said": "s", "score": 5, "gist": "too much at once", "part": "page"}
        for miss in ("gist", "part"):
            for v in (None, "", "  "):
                with self.assertRaisesRegex(ValueError, "not saved: a verdict needs gist.*part"): server.remember(c, {**V, miss: v})
        with self.assertRaisesRegex(ValueError, "did the user give a number.*Also: a verdict needs gist"): server.remember(c, {"kind": "verdict", "what": "w", "said": "s"})
        with self.assertRaisesRegex(SystemExit, "--gist.*--part"): self.cmd("a", "add", "event", "--type", "verdict", "--tag", "t", "--what", "w", "--said", "s", "--score", "8", "--outcome", "liked", "--idea", "none")
        self.assertEqual(store.load("a"), []); server.remember(c, V); self.assertEqual([(r["gist"], r["part"]) for r in store.load("a")], [("too much at once", "page")]); server.remember(c, {"kind": "fact", "what": "needs neither"})

    def test_results_are_shown_and_move_nothing(self):
        c, V = self.cc("a"), {"kind": "verdict", "gist": "g", "part": "v", "said": "s", "score": 5}
        server.remember(c, {**V, "what": "bridge dull"}); server.remember(c, {"kind": "lesson", "check": "Seen?", "only_here": "w", "what": "Alpha", "links": ["e001"]}); server.remember(c, {"kind": "lesson", "check": "Seen?", "only_here": "w", "what": "Beta", "links": ["e001"]})
        order = lambda: [r["id"] for r in server.pick("a", server.visible("a"), "bridge")[0]]
        self.assertEqual(order(), ["l001", "l002"]); server.remember(c, {**V, "what": "roof", "misled": ["l001"], "helped": ["l002"]}); self.assertEqual(order(), ["l001", "l002"])
        t = server.recall(c, {"about": "bridge"}); self.assertIn("helped 1, misled 0", t); self.assertIn("helped 0, misled 1", t)
        self.assertNotIn("l001", [i for h in lookup.search("a", "roof", ["e002", "l001", "l002"]) for i in h["near"]])  # being misled is no recommendation
        for bad in ({**V, "what": "x", "helped": ["l009"]}, {"kind": "fact", "what": "x", "helped": ["l001"]}):
            with self.assertRaises(ValueError): server.remember(c, bad)

    def test_every_help_counts_and_stats_counts_the_cases(self):
        """Three rounds on one film are three helps, but as proof that it works they are one case."""
        c = self.cc("a"); V = {"kind": "verdict", "gist": "g", "part": "v", "said": "s", "score": 6}; server.remember(c, {"kind": "lesson", "check": "Seen?", "what": "Alpha", "only_here": "w"})
        for w, part in (("one", "film"), ("two", "film"), ("three", "film"), ("four", "reel"), ("five", "old")): server.remember(c, {**V, "what": w, "part": part, "helped": ["l001"]})
        store.change("a", lambda rs: rs[-1].pop("part"))  # an older verdict without a part stands for itself
        server.remember(c, {**V, "what": "six", "part": "film", "misled": ["l001"]}); self.assertEqual(worth.results(store.load("a")), {"l001": (5, 1)}); self.assertIn("helped 5, misled 1", server.recall(c, {"about": "alpha"}))
        self.assertEqual({n["key"]: (n.get("helped"), n.get("misled")) for n in app.graph()[0]}["a:l001"], (5, 1)); self.assertRegex(self.cmd("a", "stats"), "as results: helped 5, misled 1;.* the helps are 3 cases")

    def test_the_verdict_outranks_what_an_agent_says_it_followed(self):
        """An idea the work went wrong on was no help. One that was shown and not followed was right all along, and the next agent is told so."""
        c = self.cc("a"); V = {"kind": "verdict", "gist": "g", "part": "v", "said": "s", "score": 3, "outcome": "rejected"}
        for w in ("one", "two"): server.remember(c, {**V, "what": w, "part": w})
        for w in ("Alive", "Clear"): server.remember(c, {"kind": "idea", "title": w, "what": w, "ask": "Where?", "only_here": "w", "links": ["e001", "e002"]})
        t = server.remember(c, {**V, "what": "roof", "part": "roof", "links": ["i001", "i002"], "case": "wrong", "helped": ["i001"], "not_followed": ["i002"]})
        self.assertRegex(t, "not followed, and the work went wrong on exactly that: i002"); self.assertRegex(t, "Not counted as a help.*: i001"); self.assertEqual(worth.results(store.load("a")), {})
        t = server.recall(c, {"about": "clear"}); self.assertIn("not followed in e003, and the work went wrong on exactly this", t); self.assertIn("not followed in e003", self.cmd("a", "get", "i002")); self.assertIn("went wrong on exactly that: i002 Clear (e003)", self.cmd("a", "stats"))
        t = server.remember(c, {**V, "what": "door", "part": "door", "score": 8, "outcome": "liked", "links": ["i001"], "case": "right", "helped": ["i001"], "did_not_fit": ["i002"]}); self.assertNotIn("not followed", t); self.assertNotIn("Not counted", t)
        self.assertEqual((worth.results(store.load("a")), worth.ignored(store.load("a"))), ({"i001": (1, 0)}, {"i002": ["e003"]}))

    def test_strength(self):
        v = lambda i, s: {"id": f"e{i:03d}", "type": "verdict", "score": s}
        self.assertEqual(worth.strengths([v(1, 8), v(2, 8)]), {})  # nothing to compare with yet
        s = worth.strengths([v(1, 8), v(2, 8), v(3, 8), v(4, 8), v(5, 1), v(6, 5)]); self.assertEqual((s["e004"], s["e006"]), (0, 0)); self.assertAlmostEqual(s["e005"], .8 * .7)
        g = {"id": "e000", "type": "prediction", "status": "revealed", "guess": {"score": 2}, "links": [["about", "e001"]]}
        self.assertEqual(worth.strengths([g, v(1, 8)]), {})  # the score in an old guess counts for nothing: it was no better than a fixed number

    def test_core_memories_choose_themselves(self):
        """Strong, unexpected and it taught something: then it is shown at the jobs it fits, without the user doing anything. The user's own pick is shown at every job."""
        c = self.cc("a"); cmd = lambda *a: self.cmd("a", *a); V = lambda what, score, **k: server.remember(c, {"kind": "verdict", "gist": "g", "part": "v", "what": what, "said": SECRET, "score": score, **k})
        for i in range(3): V(f"draft {i}", 8)
        t = V("The first film", 1); self.assertIn("taught nothing yet", t); self.assertNotIn("Core memories", server.recall(c, {"about": "zzz"}))  # strong, but it would change nothing at the next job
        t = server.remember(c, {"kind": "lesson", "check": "Seen?", "title": "Test the walk first", "what": "Test the walk before the scene", "only_here": "w", "links": ["e004"]}); self.assertIn("e004 is now a core memory", t); self.assertIn("Tell the user", t)
        fit = {"about": "a film"}; self.assertNotIn("Core memories", server.recall(c, {"about": "zzz"})); self.assertIn("Core memories", server.recall(c, {}))
        t = server.recall(c, fit); self.assertIn("Core memories", t); self.assertIn(SECRET, t); self.assertIn("taught: l001 Test the walk first", t); self.assertNotIn("never make", server.recall(self.oc("a"), fit))
        self.assertEqual(server.recall(c, {"about": "first film"}).count("e004 verdict"), 1); full = server.recall(c, {"full": True}); self.assertIn("Core memories", full); self.assertIn("Taught: l001 Test the walk first", full); self.assertIn("core: chosen by itself", cmd("get", "e004"))
        self.assertFalse(any("core" in r for r in store.load("a")))  # worked out from the records, nothing extra is stored
        self.assertNotIn("core memory", V("A usual one", 6, links=["l001"], did_not_fit=["l001"])); self.assertNotIn("e005", server.recall(c, fit).split("Core memories")[1].split("Lessons for")[0].split("What happened")[0])
        cmd("core", "e004", "--said", "not this one", "--off"); self.assertNotIn("Core memories", server.recall(c, fit)); V("Another usual one", 6, did_not_fit=["l001"]); self.assertNotIn("Core memories", server.recall(c, fit))  # a no from the user holds
        cmd("core", "e004", "--said", "yes, back"); self.assertIn("Core memories", server.recall(c, {"about": "zzz"}))
        with self.assertRaisesRegex(SystemExit, "is not a core memory"): cmd("core", "e001", "--said", "x", "--off")

    def test_the_command_tells_of_a_new_core_memory(self):
        add = lambda n, *a: self.cmd("a", "add", "event", "--type", "verdict", "--gist", "g", "--part", "v", "--tag", "t", "--what", "w", "--said", "s", "--score", str(n), "--outcome", "liked", "--idea", "none", *a)
        for n in (8, 8, 8): add(n)
        self.assertIn("taught nothing yet", add(1)); self.assertIn("e004 is now a core memory", self.cmd("a", "add", "lesson", "--check", "Seen?", "--tag", "t", "--what", "w", "--only-here", "w", "--link", "proven_by=e004"))

    def test_core_memories_have_room_for_five(self):
        rec = lambda i, score, **k: {"id": f"e{i:03d}", "kind": "event", "type": "verdict", "score": score, "lesson": "x", **k}; some = lambda *scores: [rec(i, s) for i, s in enumerate((5, 5, 5) + scores, 1)]
        five = some(1, 9, 1, 9, 1); self.assertEqual(set(worth.cores(five)), {"e004", "e005", "e006", "e007", "e008"}); weakest = list(worth.cores(five))[-1]
        six = some(1, 9, 1, 9, 1, 10); got = list(worth.cores(six)); self.assertEqual((got[0], len(got), weakest in got), ("e009", 5, False)); self.assertIn(f"e009 is now a core memory, shown at the jobs it fits in place of {weakest}", worth.news(five, six))
        self.assertEqual(worth.news(six, six), ""); six[0]["core"] = "2026: keep"; got = list(worth.cores(six)); self.assertEqual((got[:2], len(got)), (["e001", "e009"], 5))  # the user's own pick comes first and always fits
        self.assertEqual(worth.cores([*some(), rec(4, 0, lesson=None)]), {}); self.assertEqual(worth.cores([*some(), rec(4, 0, not_core="2026: no")]), {})

    def test_only_so_many_can_be_pinned(self):
        c = self.cc("a"); cmd = lambda *a: self.cmd("a", *a)
        for i in range(6): server.remember(c, {"kind": "fact", "what": f"fact {i}"})
        for i in range(1, 6): cmd("core", f"f00{i}", "--said", "yes")
        with self.assertRaisesRegex(SystemExit, "nothing is"): cmd("core", "f006", "--said", "yes")
        cmd("core", "f001", "--said", "no longer", "--off"); cmd("core", "f006", "--said", "yes"); self.assertEqual(sum("core" in r for r in store.load("a")), 5)

    def test_traits(self):
        c = self.cc("a")
        for w in ("one", "two"): server.remember(c, {"kind": "verdict", "gist": "g", "part": "v", "what": w, "said": "next", "felt": 7, "felt_why": "moves on"})
        T = {"kind": "trait", "what": "Moving on without a word means yes"}
        for bad in ({}, {"seen": ["a:e001"]}, {"seen": ["a:e001", "a:e001"]}, {"seen": ["a:e001", "a:e009"]}, {"seen": ["a:e001", "e002"]}):
            with self.assertRaises(ValueError): server.remember(c, {**T, **bad})
        server.remember(c, {**T, "seen": ["a:e001", "a:e002"]}); self.assertEqual(store.load("shared")[0]["id"], "t001")
        self.assertIn(("shared:t001", "SEEN_IN", "a:e002"), app.graph()[1])
        ask = lambda: server.feedback(self.cc("other"), {"said": "too slow"}); t = ask(); self.assertIn("tends to react", t); self.assertIn("Moving on", t); self.assertIn("Moving on", server.recall(c, {"full": True}))
        self.assertNotIn("Moving on", server.recall(self.cc("other"), {"about": "moving on"}))  # they help to read a reply, not to start a job
        server.remember(c, {"kind": "trait", "what": "Says so when unhappy", "said": "I will tell you", "replaces": "t001"}); self.assertNotIn("Moving on", ask())

    def test_the_steps_come_once_and_again_after_an_hour(self):
        c = self.cc("a"); ask = lambda c: "3. Risk" in server.recall(c, {"about": "x"}); now = [50.0]
        with mock.patch.object(server.time, "monotonic", lambda: now[0]):
            self.assertEqual((ask(c), ask(c), ask(self.cc("a"))), (True, False, True)); now[0] += server.STEPS_AGAIN; self.assertEqual((ask(c), ask(c)), (True, False))
            self.assertIn("full: true", server.recall(c, {"about": "x"})); self.assertIn("3. Risk", server.recall(c, {"full": True}))  # the way back for an agent that never saw them

    def test_a_long_job_needs_more_words_in_common(self):
        """Two words of a long text match by accident. What the user says in feedback can be longer still, so the number stops growing."""
        server.remember(self.cc("one-app"), {"kind": "lesson", "check": "Seen?", "what": "w", "general": "Look at the first draft", "when": "showing a sketch early"}); long = " ".join(f"w{i}" for i in range(16)); found = lambda q: [r["id"] for _, r in lookup.elsewhere("b", q, store.load_all())]
        self.assertEqual((found("first look"), found(f"first look {long}"), found(f"first look draft {long}")), (["l001"], [], ["l001"])); self.assertEqual(found(f"first look draft sketch {long} {long.replace('w', 'v')} {long.replace('w', 'u')}"), ["l001"])

    def test_what_every_session_loads_does_not_grow_unnoticed(self):
        """It tripled in two days, a sentence at a time. Raise the number only with a measured reason (tests/bench.py), or shorten something."""
        o = {"client": "x", "hide": False, "project": "a"}; ask = lambda m: server.answer(o, {"id": 1, "method": m})["result"]
        self.assertLess(len(ask("initialize")["instructions"].replace(settings.COMMAND, "")) + len(json.dumps(ask("tools/list")["tools"], ensure_ascii=False)), 10050)

    def test_only_general_lessons_travel(self):
        c, G = self.cc("film"), {"kind": "lesson", "check": "Seen?", "what": "Scene 4 bug: e001 again", "area": "all"}; server.remember(c, {"kind": "verdict", "gist": "g", "what": "bridge", "said": SECRET, "score": 3, "part": "bridge"})
        ok = {"general": "A reported fault is a sample of a wider cause", "when": "a bug or fault is reported and you are about to fix it"}
        for bad in ({}, {"general": "x"}, {"when": "x"}, {**ok, "only_here": "x"}, {**ok, "general": "Look at the bridge first"}, {**ok, "general": "What the Film taught"}, {**ok, "when": "like e001"}):
            with self.assertRaisesRegex(ValueError, "not saved"): server.remember(c, {**G, **bad})
        server.remember(c, {**G, **ok}); server.remember(c, {**G, "what": "Fault in the bug scene: reported lamps", "only_here": "about lamps"})
        t = server.recall(self.cc("web"), {"about": "fix the reported login bug"}); self.assertIn("film:l001", t); self.assertIn("holds when", t); self.assertNotIn("Scene 4", t); self.assertNotIn("lamps", t); self.assertNotIn(SECRET, t)
        self.assertNotIn("film:", server.recall(self.cc("web"), {"about": "a bug"}))  # one word in common is no match
        self.assertNotIn("film:", server.recall(self.cc("web"), {"about": "what do you know about it, before you are done"}))  # nor are words that say nothing about a job
        self.assertNotIn("film:l001", server.recall(c, {"about": "fix the reported login bug"})); self.assertIn("film:l001", server.recall(self.cc("web"), {"full": True}))
        store.change("film", lambda rs: next(r for r in rs if r["id"] == "l001").update(retired="x")); self.assertNotIn("film:", server.recall(self.cc("web"), {"about": "fix the reported login bug"}))

    def test_a_lesson_proves_itself_elsewhere(self):
        server.remember(self.cc("film"), {"kind": "lesson", "check": "Seen?", "what": "w", "general": "Look for the wider cause", "when": "a bug is reported"}); server.remember(self.cc("web"), {"kind": "fact", "what": "Asks for proof", "shared": True})
        V = {"kind": "verdict", "gist": "g", "part": "v", "what": "login", "said": "good", "score": 8}
        for bad in ("film:l009", "nope:l001", "l001"):
            with self.assertRaises(ValueError): server.remember(self.cc("web"), {**V, "helped": [bad]})
        server.remember(self.cc("web"), {**V, "helped": ["film:l001", "shared:f001"]}); kept = store.load_all(); self.assertEqual(kept["web"][0]["links"], [["helped_by", "film:l001"], ["helped_by", "shared:f001"]])
        self.assertIn("helped 1, misled 0", server.recall(self.cc("shop"), {"about": "a bug was reported"})); self.assertEqual(worth.won(kept)["film:l001"], (1, 0)); self.assertIn("helped 1", server.recall(self.cc("film"), {"about": "w"}))
        self.assertIn(("web:e001", "HELPED_BY", "film:l001"), app.graph()[1]); self.assertEqual(store.ask("MATCH (v:Verdict)-[:HELPED_BY]->(l:Lesson) RETURN v.project AS v, l.project AS l"), [{"v": "web", "l": "film"}])
        store.change("film", lambda rs: rs[0].update(cues=["x"])); self.assertEqual(store.load("web"), kept["web"])  # rewriting the lesson keeps the link to it
        store.rebuild(); self.assertEqual(store.load_all()["web"], kept["web"]); self.assertEqual(set(store.load_all()), {"film", "web", "shared"})

    def test_evidence_from_another_project(self):
        film, web = self.cc("film"), self.cc("web"); L = {"kind": "lesson", "check": "Seen?", "what": "Ask for a small sample first", "only_here": "w"}
        server.remember(film, {"kind": "verdict", "gist": "g", "part": "v", "what": "The bridge felt dead", "said": SECRET, "score": 3}); server.remember(film, {"kind": "lesson", "check": "Seen?", "what": "Weigh voices evenly", "only_here": "w"})
        self.film(*store.load("film"), {"id": "e002", "kind": "event", "type": "prediction", "what": "sealed"})
        for bad in ("film:e009", "nope:e001", "film:l001", "film:e002", "e001"):  # not there, no such project, no verdict, a sealed guess, not in this project
            with self.assertRaises(ValueError): server.remember(web, {**L, "links": [bad]})
        with self.assertRaises(ValueError): server.remember(web, {"kind": "verdict", "gist": "g", "part": "v", "what": "x", "said": "x", "score": 5, "links": ["film:e001"]})
        self.assertEqual(store.load("web"), [])
        server.remember(web, {**L, "links": ["film:e001"]}); server.remember(web, {"kind": "fact", "what": "Study of one film", "links": ["film:e001", "web:l001", "l001"]}); kept = store.load_all()
        self.assertEqual([r["links"] for r in kept["web"]], [[["proven_by", "film:e001"]], [["about", "film:e001"], ["about", "l001"]]])
        self.assertLessEqual({("web:l001", "PROVEN_BY", "film:e001"), ("web:f001", "ABOUT", "film:e001")}, set(app.graph()[1]))
        self.assertNotIn("voices", server.recall(film, {"about": "bridge"}))  # web's l001 rests on it, film's own l001 does not
        t = server.recall(web, {"about": "small sample"}); self.assertIn("web", t); self.assertNotIn(SECRET, t); self.assertNotIn("bridge", t)
        store.rebuild(); self.assertEqual(store.load_all(), kept)
        cmd = lambda *a: self.cmd("web", *a)
        for bad in ("film:e009", "film:l001"):
            with self.assertRaises(SystemExit): cmd("link", "f001", "proven_by", bad)
            with self.assertRaises(SystemExit): cmd("add", "fact", "--tag", "t", "--what", "x", "--source", "ours", "--link", f"proven_by={bad}")
        self.assertEqual(store.load("web"), kept["web"]); cmd("link", "f001", "proven_by", "film:e001"); self.assertIn(["proven_by", "film:e001"], store.load("web")[1]["links"])

    def test_the_map_shows_what_is_general(self):
        server.remember(self.cc("film"), {"kind": "lesson", "check": "Seen?", "what": "w", "only_here": "x"}); self.assertNotIn("general", {n["key"] for n in app.graph()[0]})
        for p in ("film", "web"): server.remember(self.cc(p), {"kind": "lesson", "check": "Seen?", "what": "w", "general": "Look for the wider cause", "when": "a bug is reported"})
        nodes, links = app.graph(); self.assertEqual([n["group"] for n in nodes if n["key"] == "general"], ["hub"])
        self.assertEqual([l for l in links if "general" in l], [("film:l002", "GENERAL", "general"), ("web:l001", "GENERAL", "general")])

    def test_the_map_sees_a_save(self):
        app.version(); server.remember(self.cc("film"), {"kind": "fact", "what": "one"}); a = app.version(); app.graph(); self.assertEqual(app.version(), a)  # reading is no change
        web = app.http.server.ThreadingHTTPServer(("127.0.0.1", 0), app.H); self.addCleanup(web.server_close); self.addCleanup(web.shutdown); threading.Thread(target=web.serve_forever, daemon=True).start()
        def ask(tag=""):
            c = http.client.HTTPConnection("127.0.0.1", web.server_port); c.request("GET", "/api/graph", headers={"Host": f"127.0.0.1:{app.PORT}", "If-None-Match": tag}); r = c.getresponse(); body = r.read(); c.close()
            return r.status, r.getheader("ETag"), body
        c = http.client.HTTPConnection("127.0.0.1", web.server_port); c.request("GET", "/", headers={"Host": f"127.0.0.1:{app.PORT}"}); page = c.getresponse().read().decode(); c.close()
        self.assertIn('<script type="module">', page); self.assertNotIn(" src=", page.split("<script")[0])  # built, and all in one file
        self.assertEqual(ask()[:2], (200, a)); self.assertEqual(ask(a), (304, a, b""))
        server.remember(self.cc("web"), {"kind": "fact", "what": "two"}); code, tag, body = ask(a)
        self.assertEqual(code, 200); self.assertNotEqual(tag, a); self.assertIn("web:f001", body.decode())

    def test_refused(self):
        for o, a in ((self.cc("a"), {"kind": "verdict", "gist": "g", "part": "v", "felt": 5, "felt_why": "w", "what": "x"}), (self.cc("a"), {"kind": "fact", "what": " "}), (self.cc(None), {"kind": "fact", "what": "x"}), (self.cc("film"), {"kind": "fact", "what": "x", "area": "kitchen"}), (self.cc("a"), {"kind": "lesson", "check": "Seen?", "only_here": "w", "what": "x", "links": ["e9"]})):
            with self.assertRaises(ValueError): server.remember(o, a)
        self.assertEqual(store.names(), [])

    def test_guesses_and_retired_stay_hidden(self):
        self.film({"id": "e001", "kind": "event", "type": "prediction", "what": "sealed bridge", "status": "sealed"}, {"id": "e002", "kind": "event", "type": "review", "what": "old bridge", "retired": "x"}, {"id": "e003", "kind": "event", "type": "verdict", "what": "good bridge", "outcome": "liked", "said": "ok"})
        t = server.recall(self.cc("film"), {"about": "bridge"}); self.assertIn("good", t); self.assertNotIn("sealed", t); self.assertNotIn("old bridge", t)

    def test_copy_in_the_project(self):
        server.remember(self.cc("film"), {"kind": "fact", "what": "one"}); self.assertEqual(self.copy.read_text(), settings.file("film").read_text())
        self.copy.write_text(self.copy.read_text() + json.dumps({"id": "f002", "kind": "fact"}) + "\n")  # someone used the old tool
        with self.assertRaisesRegex(ValueError, "f002"): server.remember(self.cc("film"), {"kind": "fact", "what": "two"})
        self.assertEqual(len(store.load("film")), 1); self.assertIn("f002", self.copy.read_text())

    def test_the_users_words_cannot_change(self):
        server.remember(self.cc("a"), {"kind": "verdict", "gist": "g", "part": "v", "felt": 5, "felt_why": "w", "what": "w", "said": "no"})
        for f in (lambda rs: rs[0].update(said="yes"), lambda rs: rs.clear()):
            with self.assertRaises(SystemExit): store.change("a", f)
        self.assertEqual(store.load("a")[0]["said"], "no")

    def test_the_graph_is_the_memory(self):
        server.remember(self.cc("film"), {"kind": "verdict", "gist": "g", "felt": 5, "felt_why": "w", "what": "stiff", "said": "no", "part": "v"}); server.remember(self.cc("film"), {"kind": "lesson", "check": "Seen?", "only_here": "w", "what": "loosen", "links": ["e001"]}); kept = store.load("film")
        self.assertEqual(store.ask("MATCH (l:Lesson)-[:PROVEN_BY]->(v:Verdict)-[:PART_OF]->(m:Part)-[:PART_OF]->(p:Project) RETURN l.id AS l, v.said AS s, m.name AS m, p.name AS p"), [{"l": "l001", "s": "no", "m": "v", "p": "film"}])
        store.ask("MATCH (n) DETACH DELETE n"); self.assertEqual(store.load("film"), kept)  # a question can't change the memory
        with self.assertRaises(ValueError): store.ask("MATCH (")
        self.copy.unlink(); settings.file("film").unlink(); self.assertEqual(store.load("film"), kept); store.change("film", lambda rs: None); self.assertEqual(store.parse(self.copy.read_text()), kept)
        for p in settings.STORE.rglob("*"):
            if p.is_file(): p.write_bytes(b"broken")
        r = server.answer(self.cc("film"), {"id": 1, "method": "tools/call", "params": {"name": "recall", "arguments": {"about": "x"}}})["result"]; self.assertTrue(r["isError"]); self.assertIn("rebuild", r["content"][0]["text"])
        store.rebuild(); self.assertEqual(store.load("film"), kept)

    def test_a_project_may_call_a_part_something_else(self):
        settings.CALLED = {"film": "scene"}; self.film({"id": "f001", "kind": "fact", "what": "x", "scene": "s1"}); before = self.copy.read_text()
        self.assertEqual(store.load("film")[0]["part"], "s1"); store.change("film", lambda rs: None); self.assertEqual(self.copy.read_text(), before)
        server.remember(self.cc("film"), {"kind": "fact", "what": "y", "part": "s2"}); self.assertIn('"scene": "s2"', self.copy.read_text()); self.assertEqual(store.foreign(c := store.connect(), "film", store.get(c, "film")), []); c.close()

    def test_a_failed_save_changes_nothing(self):
        server.remember(self.cc("a"), {"kind": "fact", "what": "one"}); kept, put = store.load("a"), store.put
        def half(c, *a): put(c, *a); raise RuntimeError("power cut")
        store.put = half; self.addCleanup(setattr, store, "put", put)
        with self.assertRaisesRegex(ValueError, "power cut"): server.remember(self.cc("a"), {"kind": "fact", "what": "two"})
        self.assertEqual(store.load("a"), kept); self.assertEqual(store.parse(settings.file("a").read_text()), kept)

    def test_a_killed_save_does_not_close_the_memory(self):
        """What kill -9 leaves behind now and then: a half-written list of the indexes, or a log that was only just begun. Nothing is lost, so nobody has to run rebuild."""
        import relate; settings.STORE.parent.mkdir(); relate.connect(str(settings.STORE)).close(); self.assertIn("Nothing is saved yet", server.recall(self.cc("a"), {"about": "x"}))  # the very first save was cut off: a graph without an index
        for w in ("one", "two"): server.remember(self.cc("a"), {"kind": "fact", "what": w})
        kept = store.load("a"); schema, wal = settings.STORE / ".relate/schema", settings.STORE / "wal"
        half = lambda: (schema.mkdir(exist_ok=True), (schema / "schema.cypher.tmp-0123456789abcdef0123456789abcdef").write_text("CREATE FULL")); begun = lambda: (wal / f"{max(int(p.stem) for p in wal.glob('*.log')) + 1:08d}.log").write_bytes(b"")
        for w, harm in (("kettle", half), ("harbour", begun)):
            harm()
            with self.assertRaises(relate.Error): relate.connect(str(settings.STORE), read_only=True)  # it is really broken; if a new Relate mends this itself, mend() can go
            self.assertEqual(store.load("a"), kept); harm(); self.assertIn("saved", server.remember(self.cc("a"), {"kind": "fact", "what": w})); self.assertEqual(store.load("a")[:-1], kept); kept = store.load("a")
        self.assertEqual([h["id"] for h in lookup.search("a", "kettle harbour", ["f003", "f004"])], ["f004", "f003"]); self.assertEqual(store.parse(settings.file("a").read_text()), kept)

    def test_a_copy_that_fails_does_not_unsay_the_save(self):
        """The record is in the graph. An app that is told it failed would send it again, and one verdict would count twice."""
        server.remember(self.cc("film"), {"kind": "fact", "what": "one"}); before, real = self.copy.read_text(), store.write; self.addCleanup(setattr, store, "write", real)
        def full(path, text): raise OSError(28, "No space left on device")
        store.write = full
        with self.assertRaisesRegex(ValueError, "SAVED.*don't send it again.*No space left"): server.remember(self.cc("film"), {"kind": "fact", "what": "two"})
        self.assertEqual([r["what"] for r in store.load("film")], ["one", "two"]); self.assertEqual(self.copy.read_text(), before); self.assertEqual(list(settings.STORE.parent.glob("backup/*")), [])  # no half backup that would pass for the day's
        store.write = real; server.remember(self.cc("film"), {"kind": "fact", "what": "three"}); self.assertEqual(self.copy.read_text(), settings.file("film").read_text()); self.assertEqual(store.parse(self.copy.read_text()), store.load("film"))
        self.assertEqual([p.read_text() for p in settings.BACKUP.glob("film-*.jsonl")], [before])  # the day's backup: how it was before

    def test_guess_stays_sealed_in_questions(self):
        self.film({"id": "e001", "kind": "event", "type": "prediction", "what": "sealed bridge", "guess": {"score": 7, "complaints": [{"idea": "i001", "what": "wobbly", "sure": 60}]}}, {"id": "i001", "kind": "idea", "what": "x"}, {"id": "f001", "kind": "fact", "what": "x"})
        self.assertEqual(store.ask("MATCH (n:Record) RETURN n.id AS i ORDER BY i"), [{"i": "f001"}, {"i": "i001"}]); self.assertEqual(store.load("film")[0]["guess"]["complaints"][0]["what"], "wobbly")
        self.assertEqual(lookup.search("film", "wobbly", ["e001"]), [])  # not even by searching for its words

    def test_rebuild_checks_every_copy_first(self):
        for p in ("a", "film", "z"): server.remember(self.cc(p), {"kind": "fact", "what": "x"})
        kept = store.load_all(); good = self.copy.read_text(); graphs = lambda: [p.name for p in settings.STORE.parent.glob("graph*")]
        for text in (good.replace('"x"', '"y"'), "no json\n"):
            self.copy.write_text(text)
            with self.assertRaisesRegex(SystemExit, "(?s)nothing was changed.*film"): store.rebuild()
            self.assertEqual((store.load_all(), graphs()), (kept, ["graph"]))
        self.copy.write_text(good); store.rebuild(); self.assertEqual(store.load_all(), kept)
        for p in settings.DATA.glob("*.jsonl"): p.unlink()
        with self.assertRaisesRegex(SystemExit, "no copies"): store.rebuild()  # an empty folder must not end in an empty memory
        self.assertEqual(store.load_all(), kept)

    def test_a_guess_is_compared_with_a_reply_without_a_number(self):
        self.cmd("a", "add", "event", "--type", "score", "--tag", "t", "--what", "w", "--score", "6"); G = json.dumps({"score": 7, "complaints": []}); V = ("add", "event", "--type", "verdict", "--gist", "g", "--part", "v", "--tag", "t", "--what", "w", "--said", "s", "--outcome", "liked", "--idea", "none")
        self.cmd("a", "predict", "--part", "v", "--of", "one", stdin=G); self.cmd("a", *V, "--felt", "4", "--felt-why", "w")
        t = self.cmd("a", "reveal", "e002", "--verdict", "e003"); self.assertIn("user gave none", t); self.assertIn("read from their reply as about 4", t)
        self.cmd("a", "predict", "--part", "v", "--of", "two", stdin=G); self.cmd("a", *V, "--score", "8"); self.assertNotIn("read from", self.cmd("a", "reveal", "e004", "--verdict", "e005"))
        t = self.cmd("a", "stats"); self.assertIn("one: user - (read as 4)", t); self.assertIn("two: user 8", t); self.assertNotIn("guessed 7", t)  # the user's number never mixes with our reading
        self.assertNotIn("score", store.load("a")[1]["guess"])  # an app that still sends one is not refused, but it is not kept

    def test_the_same_link_counts_once(self):
        server.remember(self.cc("a"), {"kind": "lesson", "check": "Seen?", "what": "w", "only_here": "w"}); server.remember(self.cc("a"), {"kind": "verdict", "gist": "g", "part": "v", "what": "x", "said": "s", "score": 5}); self.cmd("a", "link", "e001", "helped_by", "l001")
        with self.assertRaisesRegex(SystemExit, "already"): self.cmd("a", "link", "e001", "helped_by", "l001")
        self.assertEqual(worth.results(store.load("a")), {"l001": (1, 0)}); store.change("a", lambda rs: rs[1]["links"].append(["helped_by", "l001"])); self.assertEqual(worth.results(store.load("a")), {"l001": (1, 0)})

    def test_a_guess_may_cover_two_areas(self):
        self.cmd("a", "predict", "--for", "design,code", "--part", "v", "--of", "draft", stdin='{"score": 7, "complaints": []}'); self.assertEqual(store.load("a")[0]["for"], ["design", "code"])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit): self.cmd("film", "predict", "--for", "story,kitchen", "--part", "v", "--of", "draft", stdin='{"score": 7, "complaints": []}')

    def test_a_replaced_idea_is_gone_everywhere(self):
        self.film({"id": "i001", "kind": "idea", "what": "old bridge truth"}, {"id": "i002", "kind": "idea", "what": "new bridge truth", "links": [["replaces", "i001"]]}, *({"id": f"e00{n}", "kind": "event", "type": "prediction", "what": "g", "status": "revealed", "guess": {"score": 5, "complaints": [{"idea": "i001", "what": "c", "sure": 50}]}, "links": [["about", "e003"]]} for n in (1, 2)), {"id": "e003", "kind": "event", "type": "verdict", "what": "v"})
        for t in (server.recall(self.cc("film"), {"about": "bridge"}), server.recall(self.cc("film"), {"full": True, "area": "all"}), self.cmd("film", "brief", "--for", "all"), self.cmd("film", "tags", "--kind", "idea")): self.assertIn("i002", t); self.assertNotIn("old bridge", t); self.assertNotIn("- i001", t)
        self.assertIn("i001", self.cmd("film", "sleep")); self.assertIn("old bridge", self.cmd("film", "get", "i001"))  # old guesses that named it can still be read, and so can the record

    def test_a_date_is_a_date(self):
        F = ("add", "fact", "--tag", "t", "--what", "x", "--source", "ours", "--date")
        for bad in ("yesterday", "2026-13-01"):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit): self.cmd("a", *F, bad)
        self.cmd("a", *F, "2026-01-02"); self.assertEqual([r["date"] for r in store.load("a")], ["2026-01-02"])

    def test_the_whole_loop_in_any_app(self):
        """An app nobody has heard of, with MCP tools and nothing else: no shell, no skills of its own, no name on the command line."""
        d = Path(self.d.name) / "garden"; d.mkdir(); p = subprocess.Popen(["/usr/bin/python3", str(ROOT / "server.py")], cwd=d, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env={**os.environ, "CLAUDE_PROJECT_DIR": str(Path(self.d.name) / "film")}); self.addCleanup(lambda: (p.stdin.close(), p.stdout.close(), p.wait()))
        def ask(method, **params): p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n"); p.stdin.flush(); return json.loads(p.stdout.readline())["result"]
        def call(tool, fails=False, **a): r = ask("tools/call", name=tool, arguments=a); self.assertEqual(r.get("isError", False), fails, r); return r["content"][0]["text"]
        ask("initialize", protocolVersion="2025-06-18", clientInfo={"name": "Some New App", "version": "1"}); self.assertEqual({x["name"] for x in ask("tools/list")["tools"]}, {"recall", "feedback", "guess", "remember"})
        self.assertIn("Project: garden", call("recall", about="plan the beds")); V = {"kind": "verdict", "score": 3, "outcome": "rejected"}
        self.assertIn("no general ideas", call("feedback", said="far too crowded"))
        for w in ("beds", "paths"): call("remember", **V, what=f"The {w} are crowded", said="far too crowded", part=w, gist=f"too many {w}")
        self.assertIn("two cases", call("remember", True, kind="idea", what="Leave room", ask="Where is it crowded?", only_here="w", links=["e001"]))
        call("remember", kind="idea", title="Leave room", what="Leave room between things", ask="Where is it crowded?", only_here="w", links=["e001", "e002"])
        t = call("feedback", said="the pond is crowded again"); self.assertIn("Where is it crowded?", t); self.assertIn("e002", t); self.assertIn("Reason before you fix", t)
        call("remember", kind="idea", title="Calm", what="Calm beats busy", ask="Where is it busy?", only_here="w", links=["e001", "e002"]); t = call("feedback", said="crowded"); self.assertEqual(t.split("Past cases")[0].count("e002"), 2); self.assertEqual(t.split("Past cases")[0].count("too many paths"), 1)  # told once, then only named
        t = call("guess", part="pond", of="first sketch", complaints=[{"idea": "i001", "what": "reeds too dense", "sure": 70, "now": "not there", "checked": "counted the reeds, eight of them"}]); self.assertIn("e003", t); self.assertNotIn("reeds", t)
        for look in ({"about": "pond reeds"}, {"about": "e003"}, {"full": True}): self.assertNotIn("reeds", call("recall", **look))  # sealed until the user has judged
        t = call("recall", about="crowded pond"); self.assertIn("Reason before you act", t); self.assertIn("i001", t)
        bad = {**V, "gist": "too much in too little room", "what": "Reeds too dense", "said": "crowded again", "part": "pond", "links": ["i001"], "guess": "e003"}
        self.assertIn("i001", call("remember", True, **bad, case="wrong")); self.assertIn("case", call("remember", True, **bad, not_followed=["i001", "i002"]))
        t = call("remember", **bad, case="wrong", misled=["i001"], did_not_fit=["i002"]); self.assertIn("expected: i001", t); self.assertIn("the user gave 3", t)
        rs = store.load("garden"); self.assertEqual({r["via"] for r in rs if "via" in r}, {"some-new-app"}); self.assertEqual([r["status"] for r in rs if r.get("type") == "prediction"], ["revealed"]); self.assertEqual(records.problems(rs, "garden"), [])
        t = call("recall", about="e003, e004"); self.assertIn("reeds too dense", t); self.assertIn("crowded again", t); self.assertNotIn("Reason before", t)

    def test_every_lesson_shown_is_accounted_for(self):
        c = self.cc("a"); V = {"kind": "verdict", "gist": "g", "part": "v", "what": "bridge", "said": "s", "score": 5}
        for w in ("bridge one", "bridge two"): server.remember(c, {"kind": "lesson", "check": "Seen?", "what": w, "only_here": "w"})
        server.remember(self.cc("film"), {"kind": "lesson", "check": "Seen?", "what": "w", "general": "Look for the wider cause", "when": "a bridge fault is reported"})
        t = server.recall(c, {"about": "the bridge fault"}); self.assertIn("what became of each lesson: l001, l002, film:l001", t.replace("l002, l001", "l001, l002")); kept = store.load("a")
        for part in ({}, {"helped": ["l001"]}, {"helped": ["l001"], "did_not_fit": ["l002"]}):
            with self.assertRaisesRegex(ValueError, "not saved.*film:l001"): server.remember(c, {**V, **part})
        for part in ({"helped": ["l001"], "misled": ["l001"], "did_not_fit": ["l002", "film:l001"]}, {"not_followed": ["l001", "l002", "film:l001", "l009"]}, {"unused": ["l001", "l002", "film:l001"]}):
            with self.assertRaises(ValueError): server.remember(c, {**V, **part})
        self.assertEqual(store.load("a"), kept); server.remember(c, {"kind": "fact", "what": "not a verdict"})
        server.remember(c, {**V, "helped": ["l001"], "not_followed": ["a:l002"], "did_not_fit": ["film:l001"]}); r = store.load("a")[-1]; self.assertEqual((r["links"], r["not_followed"], r["did_not_fit"]), ([["helped_by", "l001"]], ["l002"], ["film:l001"]))
        server.remember(c, V)  # accounted for once: the next verdict is free until recall shows lessons again
        self.assertEqual(worth.results(store.load("a")), {"l001": (1, 0)}); self.assertIn("helped 1, misled 0, fitted but not followed 1, did not fit 1, in 1 of 2 verdicts", self.cmd("a", "stats"))
        for look in ({"full": True}, {"about": "l001"}, {"about": "bridge", "project": "film"}): server.recall(c, look)
        server.remember(c, V)  # a list of everything, one opened record or a look into another project are not lessons for this job
        server.recall(self.cc("a"), {"about": "bridge"}); server.remember(c, V)  # what another session was shown is not ours to answer

    def test_hidden_words_stay_hidden_in_every_tool(self):
        c = self.cc("a"); server.remember(c, {"kind": "verdict", "gist": "g", "what": "bridge", "said": "too slow", "score": 2, "part": "v"}); self.cmd("a", "core", "e001", "--said", "keep it"); server.remember(c, {"kind": "verdict", "gist": "g", "part": "v", "what": "roof", "said": SECRET, "felt": 3, "felt_why": SECRET})
        for t in (*(server.recall(self.oc("a"), x) for x in ({"about": "bridge roof"}, {"about": "e001 e002"}, {"full": True})), server.feedback(self.oc("a"), {"said": "bridge roof"})):
            for w in ("too slow", "keep it", "never make"): self.assertNotIn(w, t)
        self.assertIn("too slow", server.recall(c, {"about": "e001"}))
        server.remember(c, {"kind": "lesson", "tag": "Calm roofs", "what": "Draw a calm roof", "check": f"Is it free of this: {SECRET}?", "only_here": "their roof", "links": ["e001"]}); t = server.recall(self.oc("a"), {"full": True}); self.assertIn("Draw a calm roof", t); self.assertNotIn("never make", t)  # a check that quotes the user is hidden, its lesson is not

    def test_a_field_of_the_wrong_kind_is_refused(self):
        c = self.cc("a"); V = {"kind": "verdict", "gist": "g", "part": "v", "what": "w", "said": "s", "score": 3}; server.remember(c, V); kept = store.load("a")
        for f, a in ((server.remember, {**V, "case": "maybe"}), (server.remember, {**V, "part": ["x"]}), (server.guess, {"part": ["x"], "of": "o", "score": 5}), (server.guess, {"part": "x", "of": "o", "complaints": "w"}), (server.guess, {"part": "x", "of": "o", "score": 5, "complaints": ["w"]})):
            with self.assertRaises(ValueError): f(c, a)
        self.assertEqual(store.load("a"), kept)

    def test_skills_are_general(self):
        for f in ROOT.glob("skills/*.md"): t = f.read_text(); self.assertNotRegex(t, r"\b[eifrlt]\d{3}\b"); self.assertLess(len(t.split()), {"migrate": 600, "repair": 420}.get(f.stem, 200)); self.assertEqual(server.SKILLS[f.stem], t.strip())  # migrate and repair are printed when asked for; the others come with every reply

    def test_the_app_names_itself(self):
        real = Path(self.d.name).resolve() / "plain"; real.mkdir(); other = real.parent / "other"; other.mkdir()
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(real)}), mock.patch.object(os, "getcwd", lambda: str(other)):
            for given, sent, name, project in ((None, "claude-code", "claude-code", "plain"), (None, "Some App", "some-app", "other"), ("opencode", "whatever", "opencode", "other"), (None, None, "unknown", "other")):
                o = server.session(given, False); server.answer(o, {"id": 1, "method": "initialize", "params": {"clientInfo": {"name": sent}} if sent else {}}); self.assertEqual((o["client"], o["project"]), (name, project))

    def test_odd_input(self):
        server.remember(self.cc("a"), {"kind": "fact", "what": 'line\nbreak "quote" é'})
        for q in ("", '"', "OR AND NOT (", "é", "zzz", "*"): server.recall(self.cc("a"), {"about": q})
        self.assertIn("Nothing matches", server.recall(self.cc("a"), {"about": "zzz"}))

    def test_project_name(self):
        d = Path(self.d.name).resolve(); g = lambda *a, c: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=c, check=True, capture_output=True)
        (d / "Repo/sub").mkdir(parents=True); (d / "plain").mkdir(); g("init", c=d / "Repo"); g("commit", "--allow-empty", "-m", "x", c=d / "Repo"); g("worktree", "add", "../tree", c=d / "Repo")
        self.assertEqual([settings.project(d / x) for x in ("Repo", "Repo/sub", "tree", "plain")], ["repo", "repo", "repo", "plain"]); self.assertIsNone(settings.project(Path.home()))

    def test_protocol(self):
        msgs = [{"id": 0, "method": "server/discover"}, {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}, {"method": "notifications/initialized"}, {"id": 2, "method": "tools/list"},
                {"id": 3, "method": "tools/call", "params": {"name": "recall", "arguments": {"about": "x"}}}, {"id": 4, "method": "tools/call", "params": {"name": "remember", "arguments": {"kind": "no", "what": "x"}}}]
        p = subprocess.run(["/usr/bin/python3", str(ROOT / "server.py"), "--client", "opencode"], input="\n".join(json.dumps({"jsonrpc": "2.0", **m}) for m in msgs) + "\nnot json\n", capture_output=True, text=True, cwd=self.d.name)
        r = [json.loads(l) for l in p.stdout.splitlines()]; self.assertEqual([x["id"] for x in r], [0, 1, 2, 3, 4, None]); self.assertEqual(r[0]["error"]["code"], -32601)
        self.assertEqual(r[1]["result"]["protocolVersion"], "2025-06-18"); self.assertEqual(len(r[2]["result"]["tools"]), 4); self.assertTrue(r[4]["result"]["isError"]); self.assertEqual(p.stderr, "")

    def test_a_complaint_needs_no_idea_where_there_is_none(self):
        """In a young project the agent made up an id, was refused, and dropped the weak spot instead of telling the user."""
        c = self.cc("a"); C = {"sure": 20, "now": "stays", "checked": "the font has no bold cut"}; G = {"part": "v", "of": "draft"}; V = {"kind": "verdict", "gist": "g", "said": "s", "outcome": "rejected", "part": "v", "score": 3}
        with self.assertRaisesRegex(ValueError, "the user is asked before"): server.guess(c, {**G, "complaints": [{**C, "what": "too dark", "sure": 60}]})  # a likely one that stays still needs the user's word on a sample
        t = server.guess(c, {**G, "complaints": [{**C, "idea": "i001", "what": "label too small"}, {**C, "idea": "", "what": "too busy", "now": "fixed"}, {**C, "what": "too long", "now": "not there"}]}); self.assertIn("label too small", t); self.assertNotIn("too busy", t)
        g = store.load("a")[-1]; self.assertEqual([x.get("idea") for x in g["guess"]["complaints"]], [None] * 3); self.assertEqual(records.problems(store.load("a"), "a"), [])
        t = server.remember(c, {**V, "what": "one", "guess": g["id"], "case": "wrong"}); self.assertIn("not rated because there were no ideas yet: label too small (20 % sure); you had it as stays", t); self.assertNotIn("SURPRISE", t)
        server.remember(c, {**V, "what": "two", "part": "w"}); vs = [r["id"] for r in store.load("a") if r.get("type") == "verdict"]; server.remember(c, {"kind": "idea", "title": "Calm", "what": "Calm pages", "ask": "Where?", "only_here": "w", "links": vs})
        self.assertEqual(worth.surprises(store.load("a")), {}); t = self.cmd("a", "stats"); self.assertIn("complaints without an idea, not rated: 3", t); self.assertNotIn("Brier", t); self.cmd("a", "brief")
        with self.assertRaisesRegex(ValueError, "a complaint without an idea is not an idea of this project. Use one of i001"): server.guess(c, {**G, "part": "w", "complaints": [{**C, "what": "too long"}]})  # once there are ideas, one has to be named

    def test_an_expected_complaint_is_checked_first(self):
        """A guess that is only written down changes nothing: the fault it names still reaches the user."""
        c = self.cc("a"); V = {"kind": "verdict", "gist": "g", "part": "v", "said": "s", "outcome": "rejected"}; G = {"part": "v", "of": "draft", "score": 6}; C = {"idea": "i001", "what": "walk too stiff", "sure": 60}
        server.guess(c, G); self.assertEqual(len(store.load("a")), 1)  # without ideas there is nothing to name yet
        for w in ("one", "two"): server.remember(c, {**V, "what": w, "score": 3})
        for n, w in enumerate(("Alive", "Clear", "Calm"), 1): server.remember(c, {"kind": "idea", "title": w, "what": f"{w} {n}", "ask": "Where?", "only_here": "w", "links": ["e002", "e003"]})
        kept = store.load("a")
        for bad in ({}, {"complaints": []}, {"complaints": [C]}, {"complaints": [{**C, "now": "fixed"}]}, {"complaints": [{**C, "checked": "looked"}]}, {"complaints": [{**C, "now": "maybe", "checked": "looked"}]}):
            with self.assertRaisesRegex(ValueError, "not saved"): server.guess(c, {**G, **bad})
        with self.assertRaisesRegex(ValueError, "l009 is not an idea.*i001, i002, i003"): server.guess(c, {**G, "complaints": [{**C, "idea": "l009", "now": "fixed", "checked": "looked"}]})
        self.assertEqual(store.load("a"), kept)
        t = server.guess(c, {**G, "complaints": [{**C, "now": "fixed", "checked": "bent both knees"}, {"idea": "i002", "what": "label too small", "sure": 39, "now": "stays", "checked": "the font has no bold cut"}, {"idea": "i003", "what": "too busy", "sure": 20, "now": "not there", "checked": "three things on screen"}]})
        self.assertIn("label too small", t); self.assertNotIn("walk too stiff", t); self.assertNotIn("too busy", t)  # only the weak spot that stays is for the user; the rest is sealed
        self.assertNotIn("bent both knees", server.recall(c, {"about": "e004"}) + server.recall(c, {"full": True}) + self.cmd("a", "get", "e004"))
        t = server.remember(c, {**V, "what": "stiff and small", "score": 3, "part": "v", "guess": "e004", "case": "wrong", "links": ["i001", "i002"]})
        self.assertIn("you had it as fixed: bent both knees", t); self.assertIn("you had it as stays: the font has no bold cut", t); self.assertIn("Your check missed i001", t); self.assertIn("complaints checked before showing: fixed 1, 1 of them raised all the same; not there 1, 0 of them raised all the same; stays 1, 1 of them raised all the same", self.cmd("a", "stats"))
        server.guess(c, {**G, "part": "w", "complaints": [{**C, "now": "fixed", "checked": "first look"}, {**C, "what": "arms hang", "now": "not there", "checked": "second look"}]}); t = server.remember(c, {**V, "what": "stiff again", "score": 3, "part": "w", "guess": "e006", "case": "wrong", "links": ["i001"]})
        self.assertIn("first look", t); self.assertIn("second look", t); self.assertIn("Your check missed i001:", t)  # two complaints under one idea are both compared
        with self.assertRaisesRegex(SystemExit, "not saved.*checked"): self.cmd("a", "predict", "--part", "v", "--of", "two", stdin=json.dumps({"score": 5, "complaints": [C]}))

    def test_a_lesson_is_shown_in_the_work_before_the_user_sees_it(self):
        """Agents read the right lesson and don't act on it. So guess wants the place, and a quote is looked up in the file."""
        d = Path(self.d.name) / "site"; d.mkdir(); (d / "page.html").write_text("<p>Rain fell\n   on 12 of 30 days (weather office)</p>"); c = {**self.cc("a"), "folder": str(d)}; V = {"kind": "verdict", "gist": "g", "part": "v", "said": "s", "score": 6}; L = {"kind": "lesson", "only_here": "w"}
        for bad in ({}, {"check": "Name the source"}):
            with self.assertRaisesRegex(ValueError, "yes/no question"): server.remember(c, {**L, "what": "Name the source of a number", **bad})
        with self.assertRaisesRegex(ValueError, "belongs to a lesson"): server.remember(c, {"kind": "fact", "what": "x", "check": "Is it?"})
        server.remember(c, {**L, "what": "Name the source of a number", "check": "Does each number name its source?"}); server.remember(c, {**L, "what": "Number the pages", "check": "Has each page a number?"}); G = {"part": "page", "of": "draft"}
        self.assertIn("check the finished work: Does each number name its source?", server.recall(c, {"about": "a number on the page"})); self.assertIn("\n  check the finished work: Does each number name its source?\n", server.recall(self.cc("a"), {"full": True}) + "\n"); kept = store.load("a"); ok = {"id": "l002", "now": "does not fit", "where": "there is one page"}; A = {"id": "l001", "now": "applied", "where": "first paragraph"}
        for why, *ls in (("leaves out: ", ), ("leaves out: l001", ok), ("no now or no where", ok, {**A, "where": " "}), ("no now or no where", ok, {**A, "now": "done"}), ("no such file", ok, {**A, "file": "other.html"}), ("no file to find it in", ok, {**A, "quote": "weather office"}),
                         ("is not in page.html", ok, {**A, "file": "page.html", "quote": "(sea office)"}), ("shorter than", ok, {**A, "file": "page.html", "quote": "Rain"}), ("no record l009", ok, A, {**A, "id": "l009"})):
            with self.assertRaisesRegex(ValueError, "(?s)" + re.escape(why)): server.guess(c, {**G, "lessons": ls})
        self.assertEqual(store.load("a"), kept)
        t = server.guess(c, {**G, "lessons": [ok, {**A, "id": "a:l001", "file": "page.html", "quote": "fell on 12 of 30 days"}]}); self.assertIn("e001 is sealed", t); self.assertNotIn("weak spots", t); self.assertNotIn("first paragraph", server.recall(c, {"about": "e001"}))
        t = server.remember(c, {**V, "what": "no source", "part": "page", "guess": "e001", "links": ["l001"], "case": "wrong", "helped": ["l001"], "did_not_fit": ["l002"]}); self.assertIn("The work went wrong on l001", t); self.assertIn("you had it as applied: first paragraph", t); self.assertIn("sharper check", t)
        s = self.cmd("a", "stats"); self.assertIn("applied 1 (1 with a quote found in the work), 1 of them went wrong all the same; not applied 0, 0", s); self.assertIn("does not fit 1, 0 of them", s)
        server.recall(c, {"about": "a number on the page"}); t = server.guess(c, {**G, "lessons": [{**A, "now": "not applied", "where": "the office gave none"}, ok]}); self.assertIn("l001 fits but was not applied: the office gave none", t)  # that is for the user to know
        self.assertIn("is sealed", server.guess(self.cc("a"), G))  # nothing was shown in this session, so there is nothing to account for
        with self.assertRaises(SystemExit): self.cmd("a", "add", "lesson", "--tag", "t", "--what", "w", "--only-here", "w")
        self.cmd("a", "question", "l002", "Is each page numbered at the foot?"); self.assertIn("at the foot?", self.cmd("a", "get", "l002")); self.assertRaises(SystemExit, self.cmd, "a", "question", "l002", "no question"); self.assertRaises(SystemExit, self.cmd, "a", "question", "e002", "Is it?")

    def test_old_unused_marks_still_count(self):
        """Records from before the split keep their word: nobody knows which of the two it was."""
        self.film({"id": "e001", "kind": "event", "type": "verdict", "what": "v", "case": "wrong", "part": "v", "unused": ["i001"]}, {"id": "e002", "kind": "event", "type": "verdict", "what": "v", "part": "v", "case": "wrong"}, {"id": "i001", "kind": "idea", "what": "w", "links": [["proven_by", "e001"], ["proven_by", "e002"]]})
        self.assertEqual(worth.ignored(store.load("film")), {"i001": ["e001"]}); self.assertIn("unused 1 (from before those two were told apart)", self.cmd("film", "stats"))

    def test_the_titles_an_agent_opens_are_counted(self):
        c = self.cc("a"); words = "amber birch cedar dahlia ebony".split(); V = {"kind": "verdict", "gist": "g", "part": "v", "said": "s", "score": 6}
        for w in words: server.remember(c, {**V, "what": f"story {w}", "title": w})
        t = server.recall(c, {"about": " ".join(words)}); rest = [l.split()[0] for l in t.split("only the titles")[1].splitlines() if re.match(r"e\d{3} ", l)]; self.assertEqual(len(rest), 3); self.assertLess(t.index("only the titles"), t.index("Choose now")); self.assertLess(t.index("Choose now"), t.index("Reason before you act"))
        server.recall(c, {"about": " ".join(rest[:2])}); server.recall(c, {"about": f"a:{rest[0]}"}); server.recall(self.cc("a"), {"about": rest[2]})  # twice is once, and another session's look is not this one's
        server.remember(c, {**V, "what": "judged"}); self.assertEqual([(r["titles"], r["opened"]) for r in store.load("a") if "titles" in r], [(3, 2)])
        server.recall(c, {"about": " ".join(words)}); server.remember(c, {**V, "what": "judged again"}); server.remember(c, {**V, "what": "no recall before it"}); self.assertRegex(self.cmd("a", "stats"), r"only as titles: \d+, opened 2; none opened before 1 of 2 verdicts")
        self.assertNotIn("Choose now", server.recall(c, {"about": "amber"}))

    def test_a_correction_comes_with_the_old_record_and_after_it(self):
        """With only its title, the agent saw the old text and had to go and ask for the right one."""
        c = self.cc("a"); server.remember(c, {"kind": "verdict", "gist": "g", "part": "v", "title": "Two pages at most", "what": "Length of a letter: two pages", "said": "two pages", "score": 6}); server.remember(c, {"kind": "fact", "title": "Four allowed", "what": "Up to four sheets now", "said": "make it four", "corrects": ["e001"]})
        for q in ("letter length", "sheets letter length allowed"):  # whether the search finds the newer one or not, it stands once, and last
            t = server.recall(c, {"about": q}); self.assertEqual(t.count("Up to four sheets now"), 1, t); self.assertLess(t.index("Length of a letter"), t.index("Up to four sheets now"))
        self.assertIn("corrected since by: f001 Four allowed: Up to four sheets now", self.cmd("a", "get", "e001"))
        with mock.patch.object(settings, "SHORT", 10): t = server.recall(c, {"about": "letter length"}); self.assertNotIn("Up to four sheets now", t); self.assertIn("f001 Four allowed (if it isn't shown here, open it", t)  # a long one would drown the rest
        server.remember(c, {"kind": "lesson", "check": "Seen?", "title": "Count sheets", "what": "Count the sheets first", "only_here": "w", "corrects": ["f001"], "links": ["e001"]}); t = server.recall(c, {"about": "sheets"}); self.assertEqual(t.count("Count the sheets first"), 1)

    def test_what_the_user_has_to_say_again_and_again_becomes_core(self):
        """It is no surprise any more, so strength alone would leave it out for ever."""
        v = lambda n, part, **k: {"id": f"e{n:03d}", "kind": "event", "type": "verdict", "case": "wrong", "part": part, "score": 5, "what": "w", **k}; idea = {"id": "i001", "kind": "idea", "tag": "Pace", "links": [["proven_by", f"e{n:03d}"] for n in range(1, 8)]}
        old = [v(1, "a"), v(2, "b"), idea]; self.assertEqual(worth.cores([*old, v(3, "c"), v(4, "d"), v(5, "d")]), {})  # cases from before the idea don't count, and one piece of work counts once
        now = [*old, v(3, "c"), v(4, "d"), v(5, "d"), v(6, "e")]; self.assertEqual((worth.returned(now), worth.cores(now)), ({"i001": ["e003", "e005", "e006"]}, {"e006": ["i001"]}))
        self.assertIn("e006 is now a core memory, shown at the jobs it fits: the user has now said this in 3 pieces of work after i001 was saved. Tell the user", worth.news(now[:-1], now))
        self.assertEqual(worth.cores([*now[:-1], v(6, "e", not_core="2026: no")]), {}); self.assertEqual(list(worth.cores([*now, v(7, "f", case="right")])), ["e006"])

    def test_a_likely_complaint_cannot_just_stay(self):
        """The user is asked about the weak spot alone, before it costs them a look at the whole work."""
        c = self.cc("a"); V = {"kind": "verdict", "gist": "g", "part": "v", "said": "s", "score": 3, "outcome": "rejected"}; C = {"idea": "i001", "what": "pauses too long", "now": "stays", "checked": "up to 2 s"}
        G = lambda sure, part="v", **k: server.guess(c, {"part": part, "of": "whole", "complaints": [{**C, "sure": sure, **k}]}); no = lambda why, *a, **k: self.assertRaisesRegex(ValueError, why, G, *a, **k)
        for w in ("one", "two"): server.remember(c, {**V, "what": w, "part": "v"})
        server.remember(c, {"kind": "idea", "title": "Pace", "what": "Keep it moving", "ask": "Where?", "only_here": "w", "links": ["e001", "e002"]}); G(39)  # e003: less likely ones may stay, and the user is told
        kept = store.load("a"); no("smallest version", 40); no("smallest version", 90); no("asked", 40, asked="e001"); no("asked", 40, asked="i001"); no("asked", 40, asked="e099"); no("asked", 40, asked=["e001"]); self.assertEqual(store.load("a"), kept)
        ok = {**V, "score": 8, "outcome": "approved"}
        server.remember(c, {**ok, "what": "whole judged", "part": "v", "guess": "e003", "did_not_fit": ["i001"]}); no("asked", 40, asked="e004")  # it answered a guess about the whole, not this spot
        server.remember(c, {**V, "what": "sample too slow", "part": "v"}); no("asked", 40, asked="e005")  # they turned it down: fix it
        server.remember(c, {**ok, "what": "other part", "part": "w"}); no("asked", 40, asked="e006")
        server.remember(c, {**ok, "what": "sample is fine", "part": "v"}); self.assertIn("e008", G(40, asked="e007")); no("asked", 40, asked="e007")  # once per guess: the next version is asked about again
        for now in ("fixed", "not there"): G(90, part="x", now=now)

    def test_a_new_fact_settles_the_old_ones(self):
        """An outdated fact is wrong and still looks like a good match, so the save that makes it wrong has to deal with it."""
        c = self.cc("a"); F = lambda what, **k: server.remember(c, {"kind": "fact", "what": what, **k})
        for w in ("Colours come from the palette table in the design folder", "Every export runs through the queue at night", "Invoices need two signatures before sending"): F(w)
        F("The render guard lives in the editor settings and blocks long jobs"); kept = store.load("a"); new = "The render guard moved: the film project blocks long jobs now, not the editor settings"
        for part in ({}, {"still_true": ["f001"]}):
            with self.assertRaisesRegex(ValueError, "(?s)not saved.*replaces.*corrects.*still_true.*f004.*lives in the editor"): F(new, **part)
        for part in ({"replaces": ["f004"], "corrects": ["f004"]}, {"corrects": ["f099"]}, {"still_true": ["f099"]}, {"corrects": ["f004", "x"]}):
            with self.assertRaises(ValueError): F(new, **part)
        self.assertEqual(store.load("a"), kept); t = F(new, title="Render guard moved", corrects=["f004"]); self.assertIn("f004 now shows this as a correction", t)
        t = server.recall(c, {"about": "render guard"}); self.assertIn("corrected since by: f005 Render guard moved", t); self.assertIn("f004 fact", t); lines = lambda: [l for l in app.graph()[1] if l[1] == "CORRECTS"]; self.assertEqual(lines(), [("a:f005", "CORRECTS", "a:f004")]); self.assertIn("Corrected since by: f005", server.recall(c, {"full": True})); self.assertIn("f005 Render guard moved", self.cmd("a", "get", "f004"))
        t = F("The render guard is gone: neither the film project nor the editor settings blocks long jobs", title="No render guard", replaces="f005", still_true="f004"); self.assertIn("f005 is kept but no longer shown", t)
        t = server.recall(c, {"about": "render guard"}); self.assertIn("corrected since by: f006 No render guard", t); self.assertNotIn("f005 fact", t); self.assertEqual(lines(), [("a:f006", "CORRECTS", "a:f004")])  # a correction that is itself replaced hands over to the newer one
        F("The canteen closes at three"); self.assertEqual(records.problems(store.load("a"), "a"), [])  # shares too little with anything: no question asked
        with self.assertRaisesRegex(ValueError, "not saved"): server.remember(self.oc("a"), {"kind": "fact", "what": "Every export runs through the queue in the morning"})

    def test_a_correction_can_be_added_later(self):
        """The user raised a limit and only the fact built on the old one was replaced: the old verdict was still shown as if it held."""
        c = self.cc("a"); server.remember(c, {"kind": "verdict", "gist": "g", "part": "v", "title": "Two pages at most", "what": "Length of a letter", "said": SECRET, "score": 6}); server.remember(c, {"kind": "fact", "title": "Letters may have four pages", "what": "Up to four", "said": "make it four"})
        kept = store.load("a"); store.change("a", lambda rs: rs[0].update(date="2001-02-03")); self.assertNotIn("corrected since", server.recall(c, {"about": "letter length"}))
        for a, b in (("e001", "f001"), ("f001", "f009"), ("f001", "f001")):  # the older one can't correct the newer one
            with self.assertRaises(SystemExit): self.cmd("a", "link", a, "corrects", b)
        self.cmd("a", "link", "f001", "corrects", "e001"); self.assertIn("corrected since by: f001 Letters may have four pages", server.recall(c, {"about": "letter length"})); self.assertIn(("a:f001", "CORRECTS", "a:e001"), app.graph()[1])
        self.assertEqual([r["said"] for r in store.load("a")], [r["said"] for r in kept])
        with self.assertRaises(SystemExit): self.cmd("a", "link", "f001", "corrects", "e001")

    def test_a_verdict_asks_about_the_facts_it_may_end(self):
        """A fact from before the user judged can be out of date after it. Their words are saved first, whatever the answer."""
        c = self.cc("a"); V = {"kind": "verdict", "gist": "g", "part": "v", "said": "s", "score": 8}; asks = "Does this verdict end"
        for a in ({"title": "Soft vowel", "what": "Spelled with a hook, not judged yet", "part": "voice"}, {"what": "Trains leave hourly", "part": "timetable"}, {"what": "Paint dries overnight"}): server.remember(c, {"kind": "fact", **a})
        t = server.remember(c, {**V, "what": "one", "part": "voice"}); self.assertIn("saved e001", t); self.assertIn(asks, t); self.assertIn("f001 Soft vowel: Spelled with a hook", t); self.assertNotIn("f002", t); self.assertNotIn("f003", t)
        self.assertNotIn(asks, server.remember(c, {**V, "what": "two", "part": "voice"})); self.assertNotIn(asks, server.remember(c, {**V, "what": "three"}))  # asked once per fact, and never without a sign
        self.assertIn("f003", server.remember(c, {**V, "what": "four", "links": ["f003"]}))  # another part, but it is about that fact
        server.remember(c, {"kind": "fact", "what": "Dried in an hour", "replaces": ["f003"]}); self.assertNotIn(asks, server.remember(c, {**V, "what": "five", "links": ["f003"]}))
        server.remember(c, {"kind": "fact", "what": f"They said: {SECRET}", "part": "walk"}); t = server.remember(self.oc("a"), {**V, "what": "six", "part": "walk", "said": SECRET}); self.assertIn("f005", t); self.assertNotIn("never make", t)

    def test_stats_say_how_good_the_guesses_are(self):
        g = lambda n, sure, v: {"id": f"e00{n}", "kind": "event", "type": "prediction", "what": "g", "status": "revealed", "guess": {"complaints": [{"idea": i, "what": "c", "sure": s} for i, s in sure]}, "links": [["about", v]]}
        self.film(g(1, (("i001", 20), ("i002", 50)), "e003"), g(2, (("i001", 60), ("i002", 30)), "e004"), *({"id": i, "kind": "event", "type": "verdict", "what": "v", "case": "wrong", "part": "v"} for i in ("e003", "e004")), *({"id": i, "kind": "idea", "what": i, "links": [["proven_by", v] for v in vs]} for i, vs in (("i001", ["e004"]), ("i002", ["e003"]), ("i003", ["e003"]))))
        t = self.cmd("film", "stats"); self.assertIn("2 of 4 expected complaints (50%); expected by us: 2 of the 3 ideas behind what they raised (67%)", t)
        self.assertIn("0 to 24%: 0 of 1; 25 to 39%: 0 of 1; 40 to 59%: 1 of 1; 60 to 100%: 1 of 1", t); self.assertIn("Brier score 0.135, against 0.250 for saying 50%", t)  # by hand: (.04 + .25 + .16 + .09) / 4

    def test_the_recall_check_compares_two_runs(self):
        c = self.cc("a")
        for n, (w, l) in enumerate((("bridge", "Weigh the bridge"), ("roof", "Slates before gutters on a roof")), 1): server.remember(c, {"kind": "verdict", "gist": "g", "part": "v", "what": w, "said": SECRET, "score": 5}); server.remember(c, {"kind": "lesson", "check": "Seen?", "what": l, "only_here": "w", "links": [f"e00{n}"]})
        kept, f = store.load("a"), Path(self.d.name) / "run.json"; run = lambda to=f, seed="0": subprocess.run([sys.executable, str(ROOT / "tests/recall_check.py"), "a", str(to)], capture_output=True, text=True, check=True, env={**os.environ, "PYTHONHASHSEED": seed}).stdout
        self.assertIn("written to", run()); self.assertNotIn("never make", f.read_text()); old = json.loads(f.read_text()); old["tag"]["e001"]["first"] = 0; f.write_text(json.dumps(old)); t = run(); self.assertIn("tag: 2 events in both, won e001, lost none", t); self.assertIn("what: 2 events in both, won none, lost none", t); self.assertEqual(store.load("a"), kept)
        for w in ("harbour", "violin"): server.remember(c, {"kind": "verdict", "gist": "g", "part": "v", "what": w, "said": "s", "score": 5})
        for w, to in (("Kettles boil over", ["e001", "e002"]), ("Harbours freeze", ["e003"]), ("Violins squeak", ["e004"])): server.remember(c, {"kind": "lesson", "check": "Seen?", "what": w, "only_here": "w", "links": to})
        self.assertEqual(len({re.search(r"same three ([\d.]+%)", run(f"{f}{s}", s)).group(1) for s in "012345"}), 1)  # several lessons have as many links as each other: still the same number at every run

    def test_facts_that_rest_on_the_same_record_are_close(self):
        c = self.cc("a"); server.remember(c, {"kind": "verdict", "gist": "g", "part": "v", "what": "bridge", "said": "s", "score": 5}); F = lambda what, **k: server.remember(c, {"kind": "fact", "what": what, **k})
        for w in ("Colours come from the palette table", "Every export runs through the queue at night", "Invoices need two signatures before sending"): F(w)
        F("Moments the user confirms stay in view at every later job", links=["e001"]); new = "Strong events choose themselves and stay in view without asking"
        F(new + " anybody"); server.remember(c, {"kind": "lesson", "check": "Seen?", "what": "Weigh moments the user confirms", "only_here": "w", "links": ["e001"]}); server.remember(c, {"kind": "lesson", "check": "Seen?", "what": "Strong events stay with the user", "only_here": "w", "links": ["e001"]})  # lessons share evidence all the time
        with self.assertRaisesRegex(ValueError, "f004"): F(new, links=["e001"], still_true=["f005"])

    def test_the_users_words_give_way_only_to_their_words(self):
        c = self.cc("a"); server.remember(c, {"kind": "fact", "what": "Reports go out on Friday", "said": SECRET}); new = {"kind": "fact", "what": "Reports go out on Monday", "replaces": ["f001"]}
        with self.assertRaisesRegex(ValueError, "own words"): server.remember(c, new)
        server.remember(c, {**new, "said": "make it Monday"}); self.assertNotIn("Friday", server.recall(c, {"about": "reports"}))

    def test_the_command_settles_too(self):
        add = lambda what, *a: self.cmd("a", "add", "fact", "--tag", "t", "--what", what, "--source", "ours", *a)
        for w in ("Colours come from the palette table", "Every export runs through the queue at night", "The render guard lives in the editor settings and blocks long jobs"): add(w)
        new = "The render guard moved: the film project blocks long jobs now, not the editor settings"
        with self.assertRaisesRegex(SystemExit, "(?s)not saved.*--corrects.*f003"): add(new)
        add(new, "--corrects", "f003"); self.assertEqual(store.load("a")[-1]["corrects"], ["f003"]); add(new + " at all", "--link", "replaces=f004", "--still-true", "f003")

    def test_the_command_asks_about_ended_facts_too(self):
        self.cmd("a", "add", "fact", "--tag", "Soft vowel", "--what", "Not judged yet", "--source", "measured", "--part", "voice"); V = ("add", "event", "--type", "verdict", "--gist", "g", "--tag", "t", "--what", "w", "--said", "s", "--score", "8", "--outcome", "liked", "--idea", "none", "--part", "voice")
        t = self.cmd("a", *V); self.assertIn("--corrects ID", t); self.assertIn("f001", t); self.assertNotIn("f001", self.cmd("a", *V))

    def test_two_apps_save_at_once(self):
        code = "import sys;sys.path.insert(0,sys.argv[1]);import server as s\nfor i in range(25): s.remember({'client':'x','hide':False,'project':'a'},{'kind':'fact','what':str(i)})"
        ps = [subprocess.Popen([sys.executable, "-c", code, str(ROOT)], stdout=subprocess.DEVNULL) for _ in range(4)]; [p.wait() for p in ps]
        ids = [r["id"] for r in store.load("a")]; self.assertEqual((len(ids), len(set(ids))), (100, 100))


    def test_the_trial_compares_the_same_job_with_and_without(self):
        """With an invented agent, which does it right only if it has the memory: the start is restored, the memory knows nothing later, and the judge isn't told which is which."""
        from tests import trial
        d = Path(self.d.name); repo = d / "site"; repo.mkdir(); git = lambda *a: subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *a], capture_output=True, text=True).stdout.strip()
        (repo / "page.md").write_text("old\n"); (repo / "AGENTS.md").write_text("Use tabs.\nCall amoire's recall first.\n"); git("init", "-q"); git("add", "-A"); git("commit", "-qm", "one"); first = git("rev-parse", "HEAD"); (repo / "page.md").write_text("later\n"); git("commit", "-qam", "two")
        c = self.cc("site"); server.remember(c, {"kind": "lesson", "check": "Seen?", "what": "Name the source", "only_here": "w"}); before = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=1); store.change("site", lambda rs: rs.append({**rs[0], "id": "l002", "what": "Known only later"})); store.change("site", lambda rs: rs[1].update(at="2099-01-01T00:00:00+00:00")); kept = store.load("site")
        (d / "agent.py").write_text("import json, pathlib, sys\ns = json.load(open(sys.argv[1]))['mcpServers']; m = pathlib.Path(s['amoire']['env']['AMOIRE_DATA'], 'projects/site.jsonl').read_text() if s else ''\nassert 'only later' not in m and pathlib.Path('page.md').read_text() == 'old\\n' and pathlib.Path('AGENTS.md').read_text() == 'Use tabs.'\npathlib.Path('page.md').write_text('12 days (weather office)' if 'Name the source' in m else '12 days')\nprint('I followed l001 from memory\\nI saved a prediction, sealed until you judge' if s else 'Nothing to recall', sys.argv[2], sep='\\n')")
        trial.dump("jobs.json", [{"name": n, "project": "site", "repo": str(repo), "commit": first, "before": before.isoformat(), "job": "write the page", "complaints": ["Is the source missing?"], "agent": f"{sys.executable} {d / 'agent.py'} {{config}}"} for n in "abcdef"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out): trial.run([], True); trial.run([], False); trial.marks()
        done, m = trial.loads("done.json"), trial.loads("marks.json"); self.assertEqual({len(set(x.values())) for x in done.values()}, {2}); self.assertEqual(len(m), 12); self.assertNotIn("with", out.getvalue().replace("without", "").split("done.")[0]); self.assertRaises(SystemExit, trial.score)
        for k in m: n, x = k.split(); t = (trial.home() / "runs" / n / x / "result.txt").read_text(); self.assertNotRegex(t, "l001|recall|memory|prediction"); self.assertIn("write the page", t); m[k]["Is the source missing?"] = "weather office" not in t
        trial.dump("marks.json", m); out = io.StringIO()
        with contextlib.redirect_stdout(out): trial.score()
        self.assertIn("without amoire: 100% of the complaints came back, 6 jobs", out.getvalue()); self.assertRegex(out.getvalue(), "with amoire 0%, without 100% .*prevented 6, new 0; chance alone does this in 3%.*\nPASSED"); self.assertEqual(store.load("site"), kept)
        self.assertEqual((trial.fair([1] * 5), trial.fair([1, -1]), trial.fair([0, 0])), (2 / 32, 1, 1))

    def test_the_check_of_followed_lessons_sees_what_was_broken(self):
        """One good file breaks nothing, and a file made wrong on one lesson breaks that one."""
        from tests import follow
        see = lambda rules, t: {k for k, r in rules.items() if r[4](t)}; one = "The mill has 7 floors [town office]. Boats pass it daily. Rain fills the pond.\n\n"; two = "Swans sleep nearby. Children count them. Bees hum there and rest.\n\n"
        page = "# Old mill\n\n" + (one + two) * 14 + "Grass grows tall beside the old brick wall.\n\nFoxes hide there at night time in winter.\n"; self.assertTrue(380 <= len(follow.words(page)) <= 420, len(follow.words(page))); self.assertEqual(see(follow.TEXT, page), set())
        for rule, bad in (("short", page.replace("Rain fills the pond", "Rain fills the pond behind the mill on most days of the wet year", 1)), ("para", page.replace("Rain fills the pond.\n\nSwans", "Rain fills the pond. Now go on. Look up there. Mice run by. Cats sit. Dogs bark. Owls wait. Swans", 1)), ("length", page + "Go on now.\nLook up there.\nMice run by.\n" * 9), ("starts", page.replace("Rain", "The rain", 1)), ("source", page.replace(" [town office]", "", 1)),
                          ("banned", page.replace("Bees", "Many bees", 1)), ("apart", page.replace("Boats pass it", "Now 9 boats pass it [port]", 1)), ("and", page.replace("Swans sleep", "Swans and ducks sleep", 1)), ("commas", page.replace("Boats pass it daily", "Boats, big, small, pass it", 1))): self.assertEqual(see(follow.TEXT, bad), {rule}, rule)
        self.assertEqual(see(follow.TEXT, page.replace("floors [town office].", "floors. [Town office]")), set())  # the source may stand after the full stop
        self.assertFalse(follow.has_number("Tram line 4 is old.")); self.assertTrue(follow.has_number("Line 4 has 23 stops."))
        code = 'LIMIT = 7\n\n\ndef add_up(values):\n    """Add.\n\n    >>> add_up([1])\n    """\n    if len(values) > LIMIT:\n        raise ValueError(values)\n    return sum(values)\n'; self.assertEqual(see(follow.CODE, code), set()); body = code.split("    return")[0]
        for rule, bad in (("small", code.replace("    return", "    print()\n    return")), ("example", code.replace(">>> ", "")), ("names", code.replace("sum(values)", "sum(v for v in values)")), ("width", code + "TEXT = '" + "a" * 60 + "'\n"), ("else", "def pick(value):\n    \"\"\"Pick. >>> pick(1)\"\"\"\n    if value:\n        return 1\n    else:\n        return 0\n"), ("numbers", code.replace("> LIMIT", "> 7")), ("docs", code.replace("Add.", "Add all of the values up, one after another.")),
                          ("ifs", "def pick(value):\n    \"\"\"Pick. >>> pick(1)\"\"\"\n" + "    if value: return 0\n" * 3)): self.assertEqual(see(follow.CODE, bad), {rule}, rule)
        self.assertEqual(see(follow.CODE, code + "\n\ndef _help(value):\n    return value\n"), set())  # a helper of its own needs no docstring
        js = follow.jobs(38); self.assertEqual((len(js), len({j["name"] for j in js}), {len(set(j["rules"])) for j in js}), (38, 38, {3})); self.assertEqual(js, follow.jobs(38)); self.assertFalse({j["job"] for j in js} & {j["job"] for j in follow.jobs(8, True)})
        for j in js[::9]: self.assertEqual(records.problems(follow.memory(j), "house"), [])
        self.assertIsNone(follow.broken(js[0], Path(self.d.name)))

    def test_the_benchmark_tells_versions_apart(self):
        """On an invented memory: the same code gives the same answers, code whose events no longer lead to their lessons gives worse ones, and nothing but its own folder is touched."""
        from tests import bench
        topics = ("violet harbour", "copper meadow", "silent granite", "amber lantern"); told = ("wider doors", "slower trains", "fewer clouds", "darker paint")
        self.film(*[{"id": f"e00{n}", "kind": "event", "type": "verdict", "tag": t, "what": f"{t} was {k}"} for n, (t, k) in enumerate([(t, k) for t in topics for k in ("late", "early")], 1)],
                  *[{"id": f"l00{n + 1}", "kind": "lesson", "tag": x, "what": x, "links": [["proven_by", f"e00{2 * n + 1}"], ["proven_by", f"e00{2 * n + 2}"]]} for n, x in enumerate(told)])
        before = self.copy.read_text(), store.load("film")
        with mock.patch.object(settings, "SETTINGS", {"film": {"copy": str(self.copy), "areas": ["story", "all"]}}): S = bench.freeze("s")
        self.assertNotIn("copy", (S / "settings.json").read_text()); self.assertRaises(SystemExit, bench.freeze, "s")
        now = bench.run(bench.Version(None), S); (S / "answers" / f"{now['code']}.json").unlink(); again = bench.run(bench.Version(None), S); same = ("hidden", "real", "far", "saves", "first", "reply", "fixed"); self.assertEqual([now[k] for k in same], [again[k] for k in same])
        self.assertEqual(sum(bench.scores(now, S)["hidden, by title"]), 8)
        worse = Path(self.d.name) / "worse"; (worse / "skills").mkdir(parents=True)
        for f in [*ROOT.glob("*.py"), *ROOT.glob("skills/*.md"), ROOT / "requirements.txt"]: (worse / f.relative_to(ROOT)).write_bytes(f.read_bytes())
        (worse / "server.py").write_text(re.sub(r"^LOOK = \d+", "LOOK = 0", (worse / "server.py").read_text(), flags=re.M)); bad = bench.run(bench.Version(worse), S); self.assertEqual(sum(bench.scores(bad, S)["hidden, by title"]), 0)
        self.assertNotIn("harbour", "".join(f.read_text() for f in (S / "answers").iterdir())); self.assertEqual((self.copy.read_text(), store.load("film")), before)


def migrated():
    """One fact from the memory file a.md of the project film, brought over the way an agent does it."""
    migrate.propose(migrate.gather()[0], "film", json.dumps({"records": [{"kind": "fact", "title": "t", "what": "A lasting fact", "from": "a.md", "why": "y"}]})); migrate.save("film", "all", "yes")


class Setup(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(); self.addCleanup(self.d.cleanup); self.home = Path(self.d.name)
        old = settings.STORE, settings.DATA, settings.BACKUP, settings.MIRROR, settings.AREAS, settings.CALLED, settings.HOME
        self.addCleanup(lambda: [setattr(settings, k, v) for k, v in zip(("STORE", "DATA", "BACKUP", "MIRROR", "AREAS", "CALLED", "HOME"), old)])
        base = self.home / "amoire-data"; settings.STORE, settings.DATA, settings.BACKUP, settings.MIRROR, settings.AREAS, settings.CALLED, settings.HOME = base / "graph", base / "projects", base / "backup", {}, {}, {}, self.home

    def test_detects_the_apps_on_the_machine(self):
        self.assertEqual(installer.detect(self.home, which=lambda _: None), [])
        (self.home / ".claude").mkdir(); (self.home / ".config/opencode").mkdir(parents=True); self.assertEqual(installer.detect(self.home, which=lambda _: None), ["claude", "opencode"])
        self.assertEqual(installer.detect(self.home, which=lambda c: "/bin/x" if c == "copilot" else None), ["claude", "opencode", "copilot"])
        self.assertEqual(installer.detect(self.home / "empty", which=lambda c: "/bin/x" if c == "claude" else None), ["claude"])

    def test_mcp_configs_are_merged_once_and_backed_up(self):
        (self.home / ".claude.json").write_text(json.dumps({"theme": "dark", "mcpServers": {"other": {"command": "x"}}}))
        (self.home / ".config/opencode").mkdir(parents=True); (self.home / ".config/opencode/opencode.json").write_text(json.dumps({"model": "m", "mcp": {"servers": {"other": {"type": "local", "command": ["y"]}}}}))
        (self.home / ".copilot").mkdir(); cmd = ["/app/amoire", "server"]
        out = installer.install_mcp(self.home, cmd, ["claude", "opencode", "copilot"], log=lambda *a: None)
        self.assertEqual({k: v[1] for k, v in out.items()}, {"claude": True, "opencode": True, "copilot": True})
        claude = json.loads((self.home / ".claude.json").read_text()); oc = json.loads((self.home / ".config/opencode/opencode.json").read_text()); cp = json.loads((self.home / ".copilot/mcp-config.json").read_text())
        self.assertEqual(claude["theme"], "dark"); self.assertIn("other", claude["mcpServers"]); self.assertEqual(claude["mcpServers"]["amoire"], {"type": "stdio", "command": "/app/amoire", "args": ["server"], "env": {}})
        self.assertEqual(oc["mcp"]["servers"]["amoire"], {"type": "local", "command": ["/app/amoire", "server"]}); self.assertEqual(oc["model"], "m"); self.assertIn("other", oc["mcp"]["servers"])
        self.assertEqual(cp["mcpServers"]["amoire"], {"type": "stdio", "command": "/app/amoire", "args": ["server"], "tools": ["*"]})
        backups = sorted(self.home.glob(".claude.json.bak-*")); self.assertEqual(len(backups), 1); self.assertNotIn("amoire", backups[0].read_text())
        out2 = installer.install_mcp(self.home, cmd, ["claude", "opencode", "copilot"], log=lambda *a: None)
        self.assertEqual({k: v[1] for k, v in out2.items()}, {"claude": False, "opencode": False, "copilot": False}); self.assertEqual(len(list(self.home.glob(".claude.json.bak-*"))), 1)

    def test_bad_json_is_left_alone(self):
        (self.home / ".config/opencode").mkdir(parents=True); bad = self.home / ".config/opencode/opencode.json"; bad.write_text("{ // a comment\n}")
        with self.assertRaisesRegex(ValueError, "not valid JSON"): installer.install_mcp(self.home, ["amoire", "server"], ["opencode"], log=lambda *a: None)
        self.assertEqual(bad.read_text(), "{ // a comment\n}"); self.assertEqual(list(bad.parent.glob("*.bak-*")), [])

    def test_main_memory_edits_and_backups_are_idempotent(self):
        (self.home / ".claude").mkdir(); sp = self.home / ".claude/settings.json"; sp.write_text('{"model": "opus", "autoMemoryEnabled": true}'); cp = self.home / ".claude/CLAUDE.md"; cp.write_text("# Style\nBe brief.\n")
        (self.home / ".copilot").mkdir(); ip = self.home / ".copilot/copilot-instructions.md"; ip.write_text("Rules.\n")
        changed = installer.setup_main_memory(self.home, ["claude", "opencode", "copilot"], log=lambda *a: None)
        self.assertEqual(len(changed), 2)  # OpenCode reads CLAUDE.md here
        self.assertEqual(json.loads(sp.read_text()), {"model": "opus", "autoMemoryEnabled": True}); self.assertEqual(list(self.home.glob(".claude/settings.json.bak-*")), [])  # setup must not touch Claude's own auto memory
        self.assertEqual(sorted(self.home.glob(".claude/CLAUDE.md.bak-*"))[0].read_text(), "# Style\nBe brief.\n")
        self.assertIn("# Style\nBe brief.", cp.read_text()); self.assertEqual(cp.read_text().count(installer.MEMORY_MARK), 1); self.assertFalse((self.home / ".config/opencode/AGENTS.md").exists()); self.assertIn("Rules.", ip.read_text()); self.assertEqual(ip.read_text().count(installer.MEMORY_MARK), 1)
        self.assertEqual(installer.setup_main_memory(self.home, ["claude", "opencode", "copilot"], log=lambda *a: None), []); self.assertEqual(cp.read_text().count(installer.MEMORY_MARK), 1); self.assertEqual(len(list(self.home.glob(".claude/CLAUDE.md.bak-*"))), 1)
        own = self.home / ".config/opencode/AGENTS.md"; own.parent.mkdir(parents=True); own.write_text("Use amoire's recall.\n"); self.assertEqual(installer.setup_main_memory(self.home, ["opencode"], log=lambda *a: None), [])

    def test_opencode_keeps_the_rules_it_shares_with_claude_code(self):
        """OpenCode reads its own AGENTS.md or CLAUDE.md, never both: a file made for it hid every other rule (up to 0.0.7)."""
        own, cp = self.home / ".config/opencode/AGENTS.md", self.home / ".claude/CLAUDE.md"; go = lambda *t, env={}: (logs.clear(), installer.setup_main_memory(self.home, t or ["opencode"], env=env, log=logs.append))[1]; logs = []
        self.assertEqual(go(), [str(own)]); self.assertIn(installer.MEMORY_MARK, own.read_text())  # nothing to share: a file of its own
        cp.parent.mkdir(); cp.write_text("# Style\nBe brief.\n"); self.assertEqual(go(), [str(own), str(cp)]); self.assertFalse(own.exists()); self.assertIn("Be brief.", cp.read_text()); self.assertIn(installer.MEMORY_MARK, cp.read_text()); self.assertIn("An earlier setup made it", logs[0]); self.assertIn("for both", logs[1])
        self.assertEqual(go(), []); self.assertEqual(go("claude", "opencode"), []); self.assertFalse(own.exists()); self.assertEqual(cp.read_text().count(installer.MEMORY_MARK), 1)
        installer.revert_main_memory(self.home, env={}, log=lambda *a: None); self.assertEqual(cp.read_text(), "# Style\nBe brief.\n"); self.assertFalse(own.exists())

    def test_opencode_instructions_of_the_user_stay(self):
        own, cp = self.home / ".config/opencode/AGENTS.md", self.home / ".claude/CLAUDE.md"; cp.parent.mkdir(); go = lambda env={}: installer.setup_main_memory(self.home, ["opencode"], env=env, log=lambda *a: None)
        self.assertEqual(go(), [str(own)]); own.write_text(own.read_text() + "\nMine.\n"); cp.write_text("Be brief.\n"); self.assertEqual(go(), []); self.assertIn("Mine.", own.read_text()); self.assertEqual(cp.read_text(), "Be brief.\n")  # made by setup, but the user wrote in it
        own.write_text("Only mine.\n"); self.assertEqual(go(), [str(own)]); self.assertIn("Only mine.", own.read_text()); self.assertEqual(cp.read_text(), "Be brief.\n")
        own.unlink(); self.assertEqual(go({"OPENCODE_DISABLE_CLAUDE_CODE": "1"}), [str(own)]); self.assertEqual(cp.read_text(), "Be brief.\n")  # sharing is switched off

    def test_auto_memory_choice_is_reversible(self):
        (self.home / ".claude").mkdir(); sp = self.home / ".claude/settings.json"; sp.write_text('{"model": "opus", "autoMemoryEnabled": true}')
        self.assertTrue(installer.set_auto_memory(self.home, True, log=lambda *a: None)); self.assertEqual(json.loads(sp.read_text()), {"model": "opus", "autoMemoryEnabled": False})
        self.assertIn("claude.settings", installer.load_state()["main_memory"]); installer.revert_main_memory(self.home, env={}, log=lambda *a: None); self.assertEqual(json.loads(sp.read_text()), {"model": "opus", "autoMemoryEnabled": True})
        (self.home / "amoire-data/setup.json").unlink()
        h2 = Path(self.d.name) / "h2"; (h2 / ".claude").mkdir(parents=True); self.assertTrue(installer.set_auto_memory(h2, True, log=lambda *a: None)); sp2 = h2 / ".claude/settings.json"; self.assertTrue(sp2.exists())
        installer.revert_main_memory(h2, env={}, log=lambda *a: None); self.assertFalse(sp2.exists())
        (self.home / "amoire-data/setup.json").unlink()
        h3 = Path(self.d.name) / "h3"; (h3 / ".claude").mkdir(parents=True); (h3 / ".claude/settings.json").write_text('{"autoMemoryEnabled": false}')
        self.assertFalse(installer.set_auto_memory(h3, True, log=lambda *a: None)); self.assertFalse((self.home / "amoire-data/setup.json").exists())

    def test_wizard_answers_and_subset(self):
        (self.home / ".claude").mkdir(); (self.home / ".config/opencode").mkdir(parents=True)
        answers = iter(["y", "y", "y"]); logs = []
        installer.run(self.home, read=lambda p: next(answers), env={}, log=lambda s: logs.append(s), command=["/x/amoire", "server"])
        self.assertIn("Found: Claude Code, OpenCode", "\n".join(logs)); self.assertIn("amoire", (self.home / ".claude.json").read_text()); self.assertIn("amoire", (self.home / ".config/opencode/opencode.json").read_text()); self.assertFalse(json.loads((self.home / ".claude/settings.json").read_text())["autoMemoryEnabled"])
        self.assertIn("turn it back on", "\n".join(logs))
        self.assertIn(installer.MEMORY_MARK, (self.home / ".claude/CLAUDE.md").read_text()); self.assertFalse((self.home / ".config/opencode/AGENTS.md").exists()); self.assertIn("Done.", logs[-2])  # one file for both
        home2 = Path(self.d.name) / "second"; (home2 / ".claude").mkdir(parents=True); (home2 / ".config/opencode").mkdir(parents=True)
        answers = iter(["n", "2", "y"]); logs = []
        installer.run(home2, read=lambda p: next(answers), env={}, log=lambda s: logs.append(s), command=["/x/amoire", "server"])
        self.assertFalse((home2 / ".claude.json").exists()); self.assertIn("amoire", (home2 / ".config/opencode/opencode.json").read_text()); self.assertIn(installer.MEMORY_MARK, (home2 / ".config/opencode/AGENTS.md").read_text()); self.assertFalse((home2 / ".claude/CLAUDE.md").exists())

    def test_uninstall_reverts_everything_setup_changed(self):
        repo = self.home / "Projects/film"; repo.mkdir(parents=True); pdir = self.home / ".claude/projects/-Users-x-Projects-film"; (pdir / "memory").mkdir(parents=True)
        (pdir / "s.jsonl").write_text(json.dumps({"cwd": str(repo)}) + "\n"); (pdir / "memory/a.md").write_text("---\nname: check-sources\ndescription: \"Name the source\"\nmetadata:\n  type: feedback\n  modified: 2026-11-25T00:00:00.000Z\n---\n\nGive a source.\n")
        (self.home / ".claude").mkdir(exist_ok=True); (self.home / ".claude.json").write_text(json.dumps({"theme": "dark", "mcpServers": {"other": {"command": "x"}}}))
        (self.home / ".claude/settings.json").write_text(json.dumps({"model": "opus", "autoMemoryEnabled": True})); (self.home / ".claude/CLAUDE.md").write_text("# Style\nBe brief.\n")
        (self.home / ".config/opencode").mkdir(parents=True); (self.home / ".config/opencode/opencode.json").write_text(json.dumps({"model": "m", "mcp": {"servers": {"other": {"type": "local", "command": ["y"]}}}}))
        (self.home / ".copilot").mkdir()
        answers = iter(["y", "y", "y"]); installer.run(self.home, read=lambda p: next(answers), env={}, log=lambda *a: None, command=["/x/amoire", "server"])
        self.assertFalse(json.loads((self.home / ".claude/settings.json").read_text())["autoMemoryEnabled"])
        self.assertEqual(store.load("film"), []); migrated(); self.assertEqual(len(store.load("film")), 1); self.assertTrue((self.home / "amoire-data/setup.json").exists()); self.assertIn(installer.MEMORY_MARK, (self.home / ".claude/CLAUDE.md").read_text())
        logs = []; installer.uninstall(self.home, read=lambda p: "y", env={}, log=lambda s: logs.append(s))
        self.assertEqual(json.loads((self.home / ".claude.json").read_text()), {"theme": "dark", "mcpServers": {"other": {"command": "x"}}})
        self.assertEqual(json.loads((self.home / ".config/opencode/opencode.json").read_text()), {"model": "m", "mcp": {"servers": {"other": {"type": "local", "command": ["y"]}}}})
        self.assertEqual(json.loads((self.home / ".claude/settings.json").read_text()), {"model": "opus", "autoMemoryEnabled": True}); self.assertEqual((self.home / ".claude/CLAUDE.md").read_text(), "# Style\nBe brief.\n")
        for gone in (".copilot/mcp-config.json", ".copilot/copilot-instructions.md", ".config/opencode/AGENTS.md", "amoire-data/setup.json"): self.assertFalse((self.home / gone).exists(), gone)
        self.assertEqual(store.load("film"), []); self.assertTrue(any("complete" in x for x in logs))
        installer.uninstall(self.home, read=lambda p: "y", env={}, log=lambda s: logs.append(s)); self.assertIn("nothing to revert", "\n".join(logs))

    def test_uninstall_keeps_later_edits_and_linked_imports(self):
        (self.home / ".claude").mkdir(); (self.home / ".claude.json").write_text('{"theme":"dark"}'); (self.home / ".claude/CLAUDE.md").write_text("# Style\nBe brief.\n")
        installer.install_mcp(self.home, ["/x/amoire", "server"], ["claude"], log=lambda *a: None); installer.setup_main_memory(self.home, ["claude"], log=lambda *a: None)
        repo = self.home / "Projects/film"; repo.mkdir(parents=True); pdir = self.home / ".claude/projects/-Users-x-Projects-film"; (pdir / "memory").mkdir(parents=True); (pdir / "s.jsonl").write_text(json.dumps({"cwd": str(repo)}) + "\n"); (pdir / "memory/a.md").write_text("Body.\n")
        migrated()
        store.change("film", lambda rs: rs.append({"id": "f002", "kind": "fact", "date": "2026-12-25", "for": ["all"], "tag": "links", "what": "x", "source": "ours", "links": [["about", "f001"]]}))
        self.assertEqual(installer.remove_imported_records(log=lambda *a: None), {"removed": 0, "kept": 1})
        cj = json.loads((self.home / ".claude.json").read_text()); cj["extra"] = True; (self.home / ".claude.json").write_text(json.dumps(cj)); (self.home / ".claude/CLAUDE.md").write_text((self.home / ".claude/CLAUDE.md").read_text() + "\nMore notes.\n")
        installer.uninstall(self.home, yes=True, env={}, log=lambda *a: None)
        cj = json.loads((self.home / ".claude.json").read_text()); self.assertTrue(cj["extra"]); self.assertNotIn("amoire", cj["mcpServers"] if "mcpServers" in cj else {})
        text = (self.home / ".claude/CLAUDE.md").read_text(); self.assertIn("More notes.", text); self.assertNotIn(installer.MEMORY_MARK, text); self.assertTrue(text.startswith("# Style\nBe brief."))
        self.assertFalse((self.home / ".claude/settings.json").exists()); self.assertEqual(len(store.load("film")), 2)

    def test_wizard_can_keep_claude_auto_memory_on(self):
        (self.home / ".claude").mkdir(); (self.home / ".claude/settings.json").write_text('{"model": "opus", "autoMemoryEnabled": true}')
        logs = []; answers = iter(["y", "y", "n"])
        installer.run(self.home, read=lambda p: next(answers), env={}, log=lambda s: logs.append(s), command=["/x/amoire", "server"])
        self.assertEqual(json.loads((self.home / ".claude/settings.json").read_text()), {"model": "opus", "autoMemoryEnabled": True})
        self.assertIn("both memories stay active", "\n".join(logs)); self.assertIn("amoire", (self.home / ".claude.json").read_text())

    def test_uninstall_restores_replaced_manual_entries(self):
        (self.home / ".claude").mkdir(); manual = {"command": "/usr/bin/python3", "args": ["/old/server.py"], "env": {}, "type": "stdio"}
        claude = {"theme": "dark", "mcpServers": {"amoire": manual, "other": {"command": "x"}}}; (self.home / ".claude.json").write_text(json.dumps(claude))
        (self.home / ".config/opencode").mkdir(parents=True); manual_oc = {"type": "local", "command": ["/usr/bin/python3", "/old/server.py"], "--hide-said": True}
        oc = {"model": "m", "mcp": {"servers": {"amoire": manual_oc, "other": {"type": "local", "command": ["y"]}}}}; (self.home / ".config/opencode/opencode.json").write_text(json.dumps(oc))
        installer.install_mcp(self.home, ["/new/amoire", "server"], ["claude", "opencode"], log=lambda *a: None)
        self.assertEqual(json.loads((self.home / ".claude.json").read_text())["mcpServers"]["amoire"]["command"], "/new/amoire")
        installer.uninstall(self.home, yes=True, env={}, log=lambda *a: None)
        self.assertEqual(json.loads((self.home / ".claude.json").read_text()), claude); self.assertEqual(json.loads((self.home / ".config/opencode/opencode.json").read_text()), oc)

    def test_no_terminal_gives_a_clear_message(self):
        h = Path(self.d.name) / "h"; (h / ".claude").mkdir(parents=True)
        env = {**os.environ, "AMOIRE_DATA": str(Path(self.d.name) / "data2")}
        r = subprocess.run([sys.executable, str(ROOT / "installer.py"), "setup", "--home", str(h)], stdin=subprocess.DEVNULL, capture_output=True, text=True, start_new_session=True, env=env)
        self.assertEqual(r.returncode, 2); self.assertIn("no terminal was available", r.stdout); self.assertIn("sh -c", r.stdout); self.assertFalse((h / ".claude.json").exists())

    def test_uninstall_without_state_and_optional_removals(self):
        (self.home / ".claude").mkdir(); (self.home / ".claude.json").write_text(json.dumps({"mcpServers": {"amoire": {"command": "x"}}})); (self.home / ".claude/settings.json").write_text('{"autoMemoryEnabled": false}')
        (self.home / ".claude/CLAUDE.md").write_text("old\n\n" + installer.MEMORY_TEXT); (self.home / ".config/opencode").mkdir(parents=True); (self.home / ".config/opencode/opencode.json").write_text(json.dumps({"mcp": {"servers": {"amoire": {"type": "local", "command": ["x"]}}}}))
        installer.revert_mcp(self.home, env={}, state={}, log=lambda *a: None); installer.revert_main_memory(self.home, env={}, state={}, log=lambda *a: None)
        self.assertFalse((self.home / ".claude.json").exists()); self.assertFalse((self.home / ".config/opencode/opencode.json").exists()); self.assertEqual((self.home / ".claude/CLAUDE.md").read_text(), "old\n"); self.assertFalse(json.loads((self.home / ".claude/settings.json").read_text())["autoMemoryEnabled"])
        fake_app = Path(self.d.name) / "fake-app"; fake_app.mkdir(); (fake_app / ".amoire-install").touch(); seen = []
        with mock.patch.object(installer, "managed_app_dir", lambda: fake_app), mock.patch.object(installer, "remove_app_later", lambda p: seen.append(p)), mock.patch.object(settings, "CHECKOUT", False):
            (self.home / "amoire-data").mkdir(exist_ok=True); (self.home / "amoire-data/keep.txt").write_text("x"); installer.uninstall(self.home, yes=True, purge_memory=True, env={}, log=lambda *a: None); self.assertEqual(seen, [fake_app]); self.assertFalse((self.home / "amoire-data").exists())


class Migration(unittest.TestCase):
    """Sessions in the shapes the apps really write (seen on a real machine, 2026-12-25), read, proposed and saved."""
    def setUp(self):
        Setup.setUp(self); self.home = settings.HOME = self.home.resolve(); self.film = self.home / "Projects/film"; self.film.mkdir(parents=True); self.dir = self.home / ".claude/projects/-Users-x-Projects-film"; self.dir.mkdir(parents=True)

    def claude(self, name, *lines, folder=None, where=None):
        base = {"cwd": str(folder or self.film), "isSidechain": False, "timestamp": "2026-11-20T10:00:00.000Z"}; f = (where or self.dir) / f"{name}.jsonl"; f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("".join((l if isinstance(l, str) else json.dumps({**base, "uuid": f"{name}-{n}", **l})) + "\n" for n, l in enumerate(lines))); return f

    user = staticmethod(lambda text, **k: {"type": "user", "origin": {"kind": "human"}, "message": {"role": "user", "content": text}, **k})
    agent = staticmethod(lambda text, **k: {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "thinking", "thinking": "hm"}, {"type": "text", "text": text}, {"type": "tool_use", "name": "Bash", "input": {}}]}, **k})

    def opencode(self, new=(), old=()):
        db = self.home / ".local/share/opencode/opencode.db"; db.parent.mkdir(parents=True, exist_ok=True); c = sqlite3.connect(db); ms = 1795600000000
        c.executescript("CREATE TABLE session (id, parent_id, directory, title, time_created); CREATE TABLE message (id, session_id, time_created, data); CREATE TABLE part (id, message_id, time_created, data); CREATE TABLE session_v2 (id, parent_id, directory, title, time_created); CREATE TABLE session_message (id, session_id, type, seq, time_created, data); CREATE TABLE session_part (message_id, session_id, ordinal, type, data)")
        for i, parent, turns in old:
            c.execute("INSERT INTO session VALUES (?, ?, ?, 'old', ?)", (i, parent, str(self.film), ms))
            for n, (role, text) in enumerate(turns): c.execute("INSERT INTO message VALUES (?, ?, ?, ?)", (f"{i}m{n}", i, ms + n, json.dumps({"role": role}))); c.execute("INSERT INTO part VALUES (?, ?, ?, ?)", (f"{i}p{n}", f"{i}m{n}", ms + n, json.dumps({"type": "text", "text": text})))
        for i, parent, turns in new:
            c.execute("INSERT INTO session_v2 VALUES (?, ?, ?, 'new', ?)", (i, parent, str(self.film), ms))
            for n, (kind, text) in enumerate(turns): c.execute("INSERT INTO session_message VALUES (?, ?, ?, ?, ?, ?)", (f"{i}m{n}", i, kind, n, ms + n, json.dumps({"text": text} if kind != "assistant" else {"content": [{"type": "reasoning", "text": "hm"}, {"type": "text", "text": text}]})))
        c.commit(); c.close(); return db

    def go(self, *a, stdin="", ok=True):
        """The command as a program with its own process, as an agent types it. HOME is the test's."""
        r = subprocess.run([sys.executable, str(ROOT / "migrate.py"), *a], input=stdin, capture_output=True, text=True, env={**os.environ, "HOME": str(self.home), "AMOIRE_DATA": str(self.home / "amoire-data")})
        self.assertEqual(r.returncode, 0 if ok else 1, r.stdout + r.stderr); return r.stdout if ok else r.stderr

    def fact(self, ref, **k): return {"kind": "fact", "title": "A title", "what": "Something that lasts", "from": ref, "why": "y", **k}
    def send(self, *rs, nothing=None, project="film"): return migrate.propose(migrate.gather()[0], project, json.dumps({"records": list(rs), "nothing": nothing or {}}))
    def refused(self, why, *rs, **k):
        with self.assertRaisesRegex(ValueError, why): self.send(*rs, **k)
        self.assertFalse(migrate.proposal_path("film").exists())

    def test_only_what_the_user_typed_counts_as_theirs(self):
        self.claude("aaaaaaaa-1", {"type": "mode"}, self.user("<command-name>/effort</command-name>\n<command-args></command-args>", origin=None), self.user("<local-command-stdout>Set</local-command-stdout>", origin=None),
                    self.user("Make the intro shorter"), self.agent("Done, it is 5 seconds."), self.user("<task-notification><status>completed</status></task-notification>", origin={"kind": "task-notification"}),
                    self.user("a helper's report", origin={"kind": "peer"}), self.user("a hidden note", isMeta=True), self.user("inside a helper", isSidechain=True), self.user([{"type": "tool_result", "content": "a file's text"}], origin=None),
                    {"type": "attachment", "attachment": {"type": "queued_command", "commandMode": "prompt", "origin": {"kind": "human"}, "prompt": "and louder"}}, {"type": "attachment", "attachment": {"type": "queued_command", "commandMode": "task-notification", "prompt": "<task-notification>x</task-notification>"}},
                    self.user("This session is being continued. The user loved it.", isCompactSummary=True), self.user([{"type": "tool_result", "content": "The user doesn't want to proceed with this tool use. The tool use was rejected. To tell you how to proceed, the user said:\nnever delete that"}], origin=None),
                    self.user([{"type": "text", "text": "good now <system-reminder>secret plan</system-reminder>"}]), self.user("an old version wrote no origin", origin=None), "not json")
        (s,), odd = migrate.gather(); self.assertEqual([t["text"] for t in s["turns"] if t["who"] == "user"], ["Make the intro shorter", "and louder", "never delete that", "good now", "an old version wrote no origin"])
        self.assertEqual((s["project"], s["day"], s["count"]), ("film", "2026-11-20", 5)); self.assertIn("1 lines could not be read", " ".join(odd))
        out = migrate.read([s], "film", 1); self.assertIn("(agent: Done, it is 5 seconds.)\n#2 and louder", out); self.assertIn("own summary", out); self.assertNotIn("loved", out); self.assertNotIn("hm", out.split())
        self.assertIn("The user loved it", migrate.opened([s], ["aaaaaaaa#3"], 1)); self.refused("not the user's words", {"kind": "verdict", "part": "v", "title": "t", "what": "They loved it", "from": "aaaaaaaa#3", "said": "The user loved it", "felt": 9, "felt_why": "loved", "gist": "g", "why": "y"})

    def test_answers_in_a_dialog(self):
        """What was typed there is the user's; the wording of an option is not."""
        qs = [{"question": "Which size?", "options": [{"label": "Small"}, {"label": "Large"}]}, {"question": "Which one first?", "options": [{"label": "A"}, {"label": "B"}]}]
        self.claude("aaaaaaaa-1", self.user("make it"), self.user([{"type": "tool_result", "content": "answered"}], origin=None, toolUseResult={"questions": qs, "answers": {"Which size?": "Small, Large", "Which one first?": "neither, ask Ana"}, "annotations": {"Which size?": {"notes": "small only on phones"}}}))
        db = self.opencode(new=[("ses_new000000001", None, [("user", "go")])]); c = sqlite3.connect(db); tool = {"type": "tool", "name": "question", "state": {"input": {"questions": qs}, "metadata": {"answers": [["Large"], ["the blue one"]]}}}
        c.execute("INSERT INTO session_message VALUES ('q', 'ses_new000000001', 'assistant', 9, 1795600000009, ?)", (json.dumps({"content": [{"type": "text", "text": "Let me ask."}, tool, {"type": "text", "text": "Thanks."}]}),)); c.execute("INSERT INTO session_message VALUES ('r', 'ses_new000000001', 'assistant', 10, 1795600000010, '{}')"); c.execute("INSERT INTO session_part VALUES ('r', 'ses_new000000001', 0, 'tool', ?)", (json.dumps({**tool, "state": {**tool["state"], "metadata": {"answers": [["huge"], ["A"]]}}}),)); c.commit(); c.close()
        got, _ = migrate.gather(); said = {s["app"]: [t["text"] for t in s["turns"] if t["who"] == "user"] for s in got}; self.assertEqual(said, {"Claude Code": ["make it", "neither, ask Ana", "small only on phones"], "OpenCode": ["go", "the blue one", "huge"]})
        out = migrate.read(got, "film", 1); self.assertIn("(picked in a dialog: Which size? -> Small, Large)", out); self.assertIn("(picked in a dialog: Which size? -> Large)", out); self.assertIn("(agent: Which one first?)\n#2 the blue one", out)

    def test_a_resumed_session_is_not_read_twice(self):
        one = self.claude("aaaaaaaa-1", self.user("first", uuid="u1"), self.agent("ok", uuid="u2")); os.utime(one, (1, 1)); self.claude("bbbbbbbb-1", self.user("first", uuid="u1"), self.agent("ok", uuid="u2"), self.user("second", uuid="u3"))
        got, _ = migrate.gather(); self.assertEqual([[t["text"] for t in s["turns"] if t["who"] == "user"] for s in got], [["first"], ["second"]])

    def test_opencode_old_and_new_and_what_cannot_be_read(self):
        self.opencode(new=[("ses_new000000001", None, [("user", "from the new table"), ("assistant", "fine")]), ("ses_child00001", "ses_new000000001", [("user", "to a helper")]), ("ses_both00000001", None, [("user", "both, new")])], old=[("ses_old000000001", None, [("user", "from the old table"), ("assistant", "ok")]), ("ses_both00000001", None, [("user", "both, old")])])
        got, odd = migrate.gather(); self.assertEqual(sorted(t["text"] for s in got for t in s["turns"] if t["who"] == "user"), ["both, new", "from the new table", "from the old table"]); self.assertEqual({(s["project"], s["app"]) for s in got}, {("film", "OpenCode")}); self.assertEqual(odd, [])
        db = self.home / ".local/share/opencode/opencode.db"; db.unlink(); c = sqlite3.connect(db); c.execute("CREATE TABLE something_else (x)"); c.commit(); c.close(); self.assertIn("no sessions in a form this version knows", " ".join(migrate.gather()[1]))
        db.write_text("not a database at all, but a text that is long enough"); (self.home / ".copilot/session-state/x").mkdir(parents=True); (self.home / ".copilot/session-state/x/y").touch()
        odd = " ".join(migrate.gather()[1]); self.assertIn("MISSING", odd); self.assertIn("Copilot", odd); self.assertIn("MISSING", self.go())

    def test_nothing_of_the_apps_is_changed(self):
        self.claude("aaaaaaaa-1", self.user("hello")); (self.dir / "memory").mkdir(); (self.dir / "memory/a.md").write_text("A note.\n"); self.opencode(new=[("ses_new000000001", None, [("user", "hi")])])
        files = lambda: {p: (p.read_bytes(), p.stat().st_mtime_ns) for r in (".claude", ".local") for p in (self.home / r).rglob("*") if p.is_file() and not p.name.endswith(("-shm", "-wal"))}; was = files()
        self.go(); self.go("read", "film"); two = self.go("open", "aaaaaaaa#1", "ses_new00000#1"); self.assertIn("hello", two); self.assertIn("hi", two); self.go("propose", "film", stdin=json.dumps({"records": [self.fact("aaaaaaaa#1")], "nothing": {"a.md": "known", "ses_new00000": "a greeting"}})); self.go("save", "film", "--only", "1", "--said", "yes"); self.assertEqual(files(), was)

    def test_every_session_must_be_accounted_for(self):
        self.claude("aaaaaaaa-1", self.user("one")); self.claude("bbbbbbbb-1", self.user("two")); (self.dir / "memory").mkdir(); (self.dir / "memory/MEMORY.md").write_text("- list"); (self.dir / "memory/a.md").write_text("---\nmetadata:\n  modified: 2026-11-03T10:00:00Z\n---\nA note.\n")
        self.refused("not accounted for: a.md, bbbbbbbb", self.fact("aaaaaaaa#1")); self.refused("say why", self.fact("aaaaaaaa#1"), nothing={"bbbbbbbb": " ", "a.md": "x"}); self.refused("no source", self.fact("aaaaaaaa#1"), nothing={"cccccccc": "x"})
        out = self.send(self.fact("aaaaaaaa#1"), self.fact("a.md", title="B title", what="Another note entirely"), nothing={"bbbbbbbb": "only a number"}); self.assertIn("2 proposed for film, from 3 sources. Nothing is saved yet", out); self.assertIn("- bbbbbbbb: only a number", out); self.assertEqual(store.load("film"), [])
        migrate.save("film", "2", "only the second"); (r,) = store.load("film"); self.assertEqual((r["what"], r["date"], r["origin"]), ("Another note entirely", "2026-11-03", "Claude Code's memory a.md"))
        self.assertIn("gone through before", migrate.read(migrate.gather()[0], "film", 1)); self.claude("bbbbbbbb-1", self.user("two"), self.user("three")); self.assertIn("1 of 3 sources", migrate.read(migrate.gather()[0], "film", 1))
        with self.assertRaisesRegex(ValueError, "saved before: 2"): migrate.save("film", "2", "again")
        migrate.save("film", "1", "the first too"); self.assertEqual(len(store.load("film")), 2)

    def test_words_dates_and_links_are_kept(self):
        self.claude("aaaaaaaa-1", self.agent("Here is the film."), self.user("this is  boring,\nstart over"), self.agent("ok"), self.user("always name the source"))
        v = {"kind": "verdict", "title": "Film called boring", "what": "The first film was rejected.", "from": "aaaaaaaa#1", "said": "this is boring, start over", "outcome": "rejected", "felt": 1, "felt_why": "start over", "part": "film one", "gist": "nothing happened", "why": "y"}
        l = {"kind": "lesson", "title": "Name sources", "what": "Name the source of each number.", "from": "aaaaaaaa#2", "check": "Is each source named?", "only_here": "w", "rests_on": [1], "why": "y"}
        for why, bad in (("not the user's words", {**v, "said": "this is great"}), ("exact words", {**v, "said": ""}), ("read their reply", {**v, "felt_why": None}), ("must name the message", {**v, "from": "aaaaaaaa"}), ("no message", {**v, "from": "aaaaaaaa#9"}), ("no why", {**v, "why": ""}), ("needs gist", {**v, "gist": " "}), ("no sentence", {**v, "what": "placeholder"}), ("unknown fields mood", {**v, "mood": 1}), ("kind must be", {**v, "kind": "idea"}), ("tag over 8 words", {**v, "title": "one two three four five six seven eight nine"}), ("outcome", {**v, "outcome": "great"})): self.refused(why, bad)
        with self.assertRaises(ValueError) as e: self.send({**v, "what": "placeholder"})
        self.assertNotIn("not accounted", str(e.exception)); self.refused("yes/no question", v, {**l, "check": None}); self.refused("outside this project", v, {**l, "only_here": None}); self.refused("is no verdict", {**l, "rests_on": [1]}); self.refused("password or key", v, {**l, "what": "the password: hunter22x"})
        self.assertIn('You said: "this is  boring,\nstart over"', self.send(l | {"rests_on": [2]}, v | {"said": "this is  boring,\nstart over"})); migrate.save("film", "all", "yes"); rs = {r["id"]: r for r in store.load("film")}
        self.assertEqual((rs["e001"]["date"], rs["e001"]["outcome"], rs["e001"]["felt"], rs["l001"]["links"], rs["l001"]["source"]), ("2026-11-20", "rejected", 1, [["proven_by", "e001"]], "ours")); self.assertTrue(rs["e001"]["felt_why"].startswith("read later")); self.assertEqual(records.problems(list(rs.values()), "film"), [])
        out = server.recall({"client": "claude-code", "hide": False, "project": "film"}, {"about": "a boring film"}); self.assertIn("Name the source of each number", out); self.assertIn("start over", out)  # what counts: the next session is told
        self.claude("bbbbbbbb-1", self.user("this is boring, start over")); migrate.proposal_path("film").unlink(); self.refused("saved already, as e001", {**v, "from": "bbbbbbbb#1"})

    def test_a_lesson_saved_without_its_verdict(self):
        self.claude("aaaaaaaa-1", self.user("this is boring")); v = {"kind": "verdict", "part": "v", "title": "Boring", "what": "It was boring.", "from": "aaaaaaaa#1", "said": "this is boring", "felt": 2, "felt_why": "boring", "gist": "g", "why": "y"}
        self.send(v, {"kind": "lesson", "title": "Be lively", "what": "Start with the event.", "from": "aaaaaaaa#1", "check": "Does it start with it?", "only_here": "w", "rests_on": [1], "why": "y"}); migrate.save("film", "2", "just that"); self.assertNotIn("links", store.load("film")[0])
        migrate.save("film", "1", "that too"); self.assertEqual([r["id"] for r in store.load("film")], ["l001", "e001"])

    def test_what_amoire_knows_already_is_asked_about(self):
        o = {"client": "x", "hide": False, "project": "film"}; server.remember(o, {"kind": "fact", "what": "The narrator records in Lisbon with the ribbon microphone", "title": "Narrator records in Lisbon"}); [server.remember({**o, "project": "other"}, {"kind": "fact", "what": w}) for w in ("Trains leave hourly", "Paint dries slowly", "Bread needs salt")]  # how rare a word is can't be told from one record
        self.claude("aaaaaaaa-1", self.user("the narrator moved")); new = self.fact("aaaaaaaa#1", title="Narrator records in Porto", what="The narrator records in Porto with the ribbon microphone")
        self.refused("still_true", new); self.refused("is newer than this", {**new, "replaces": ["f001"]}); self.assertIn("1 proposed", self.send({**new, "still_true": ["f001"]})); migrate.proposal_path("film").unlink()
        self.claude("aaaaaaaa-1", self.user("the narrator moved", timestamp="2099-01-01T00:00:00Z")); out = self.send({**new, "replaces": ["f001"]}); self.assertIn("replaces f001", out); migrate.save("film", "all", "yes"); self.assertEqual([r["id"] for r in records.shown(store.load("film"))], ["f002"])

    def test_secrets_long_texts_and_pages(self):
        key = "sk-ant-api03-" + "aB3" * 12; self.claude("aaaaaaaa-1", self.agent(f"the token is {key}"), self.user(f"use password: hunter2! and {key} and postgres://me:pw123@host/db"), self.user("x" * 5000)); s, _ = migrate.gather(); out = migrate.read(s, "film", 1) + migrate.opened(s, ["aaaaaaaa#1"], 1)
        for x in (key, "hunter2", "pw123"): self.assertNotIn(x, out)
        for fine in ("the token count is 5000", "password reset page", "commit 1a17b59 on main", "https://example.org/a?b=c"): self.assertEqual(migrate.safe(fine), fine)
        self.assertIn("3,500 more letters: open aaaaaaaa#2", out); self.assertIn("x" * 5000, migrate.opened(s, ["aaaaaaaa#2"], 1))
        self.claude("bbbbbbbb-1", *[self.user(f"message {n} " + "word " * 200) for n in range(60)]); s, _ = migrate.gather(); pages = [migrate.read(s, "film", 1)]; total = int(re.search(r"Page 1 of (\d+)", pages[0])[1]); pages += [migrate.read(s, "film", n) for n in range(2, total + 1)]
        self.assertGreater(total, 2); self.assertTrue(all(len(p) < 30000 for p in pages)); self.assertEqual(sorted(set(map(int, re.findall(r"message (\d+) ", "".join(pages))))), list(range(60))); self.assertIn("last one", pages[-1])
        with self.assertRaisesRegex(ValueError, "pages"): migrate.read(s, "film", total + 1)

    def test_the_whole_way_as_a_program(self):
        """Exactly what an agent types, from the sentence setup prints to the saved record."""
        self.claude("aaaaaaaa-1", self.user("we ship on Fridays only")); self.claude("cccccccc-1", self.user(migrate.sentence()), self.user("the running migration")); self.claude("dddddddd-1", self.user("elsewhere"), folder=self.home, where=self.home / ".claude/projects/-Users-x")
        out = self.go(); self.assertIn("film: 1 sessions with 1 messages", out); self.assertIn("shared: 1 sessions", out); self.assertIn("themselves a migration", out); self.assertNotIn("{command}", out); self.assertIn(f"{ROOT / 'migrate.py'} read PROJECT", out)
        self.assertIn("#1 we ship on Fridays only", self.go("read", "film")); self.assertIn("no sessions of nope", self.go("read", "nope", ok=False)); self.assertIn("propose first", self.go("save", "film", "--only", "all", "--said", "x", ok=False)); self.assertIn("not valid JSON", self.go("propose", "film", stdin="{", ok=False)); self.assertIn("No such file", self.go("propose", "film", "/nope.json", ok=False))
        f = self.home / "list.json"; f.write_text(json.dumps({"records": [self.fact("aaaaaaaa#1", said="we ship on Fridays only")]})); out = self.go("propose", "film", str(f)); self.assertIn("Nothing is saved yet", out); self.assertIn("--said needs", self.go("save", "film", "--only", "1", "--said", " ", ok=False)); self.assertIn("numbers from 1 to 1", self.go("save", "film", "--only", "2", "--said", "x", ok=False))
        self.assertIn("saved 1 in film: 1 as f001", self.go("save", "film", "--only", "1", "--said", "yes")); self.assertEqual(store.load("film")[0]["source"], "user"); self.assertIn("all gone through", self.go())
        for p in (migrate.manifest_path(), migrate.proposal_path("film")): self.assertEqual(p.stat().st_mode & 0o77, 0)

    def test_nothing_chosen_still_counts_as_read(self):
        self.claude("aaaaaaaa-1", self.user("hello")); self.send(self.fact("aaaaaaaa#1")); self.assertIn("saved 0", migrate.save("film", "none", "no")); self.assertEqual(store.load("film"), []); self.assertIn("gone through before", migrate.read(migrate.gather()[0], "film", 1))

    def test_setup_only_points_to_it_and_uninstall_keeps_verdicts(self):
        self.claude("aaaaaaaa-1", self.user("this is boring")); logs = []; answers = iter(["y", "y", "y"]); installer.run(self.home, read=lambda p: next(answers), env={}, log=logs.append, command=["/x/amoire", "server"]); text = "\n".join(logs)
        self.assertIn("Found 1 earlier session(s) and 0 memory file(s) in 1 project(s). Nothing was imported.", text); self.assertIn(migrate.sentence(), text); self.assertEqual(store.load("film"), [])
        self.send(self.fact("aaaaaaaa#1"), {"kind": "verdict", "part": "v", "title": "Boring", "what": "It was boring.", "from": "aaaaaaaa#1", "said": "this is boring", "felt": 2, "felt_why": "boring", "gist": "g", "why": "y"}); migrate.save("film", "all", "yes")
        self.assertEqual(installer.remove_imported_records(log=lambda *a: None), {"removed": 1, "kept": 1}); self.assertEqual([r["id"] for r in store.load("film")], ["e001"]); self.assertFalse(migrate.proposal_path("film").exists()); self.assertIn("1 of 1 sources", migrate.read(migrate.gather()[0], "film", 1))
        with mock.patch.object(migrate, "gather", side_effect=RuntimeError("odd")): logs.clear(); installer.offer_migration(self.home, logs.append); self.assertIn("Couldn't look", logs[0])


class Repair(unittest.TestCase):
    """Older records with empty fields: found, proposed, chosen by the user, filled."""
    def setUp(self):
        Memory.setUp(self); more = {"kind": "event", "type": "verdict", "source": "user", "date": "2026-01-01", "for": ["all"], "outcome": "rejected"}
        self.rs = [{**more, "id": "e001", "tag": "Page too full", "what": "The page is crowded", "said": SECRET}, {**more, "id": "e002", "tag": "Fine", "what": "Accepted", "said": "ok", "outcome": "approved", "part": "page", "score": 7},
                   {**more, "id": "e003", "tag": "Whole", "what": "Lacks nothing", "said": "good", "part": "page", "score": 8, "gist": "one thing at a time"}, {"id": "l001", "kind": "lesson", "date": "2026-01-01", "for": ["all"], "source": "ours", "tag": "Leave room", "what": "Leave room", "links": [["proven_by", "e003"]]}]
        store.change("a", lambda rs: rs.extend(self.rs)); self.before = store.load("a")
        self.good = [{"id": "e001", "gist": "too much in too little room", "part": "page", "felt": 2, "felt_why": "never again", "why": "their words"}, {"id": "e002", "blank": {"gist": "accepted without a reason"}}, {"id": "l001", "check": "Is there room?", "general": "Leave space between things", "when": "something is laid out", "why": "its text"}]

    def send(self, *rs): return repair.propose("a", json.dumps({"records": list(rs)}))
    def refused(self, why, *rs):
        with self.assertRaisesRegex(ValueError, why): self.send(*rs)
        self.assertFalse(repair.path("a").exists()); self.assertEqual(store.load("a"), self.before)

    def test_finds_what_is_empty(self):
        self.assertEqual(repair.todo("a", self.before), {"e001": ["gist", "part", "felt"], "e002": ["gist"], "l001": ["check", "general"]}); self.assertIn("a: 3 records, gist 2, part 1, felt 1, check 1, general 1", repair.overview())
        t = repair.read("a", 1); self.assertIn("e001 lacks: gist, part, felt", t); self.assertNotIn("e003 lacks", t); self.assertIn("Parts in use, take one of these where it fits: page", t); self.assertIn("no lesson or idea rests on it (step 6):\n  e001 Page too full", t)
        server.remember(self.cc("a"), {"kind": "idea", "what": "Room matters", "ask": "Where is it full?", "only_here": "w", "links": ["e001", "e003"]}); self.assertEqual(repair.todo("a", store.load("a"))["e003"], ["case"])
        self.cmd = lambda *a: Memory.cmd(self, "a", *a); self.cmd("retire", "e002", "--said", "the same", "--into", "e003"); self.assertNotIn("e002", repair.todo("a", store.load("a")))
        with self.assertRaisesRegex(ValueError, "no records of nope"): repair.read("nope", 1)

    def test_fills_only_what_was_chosen_and_empty(self):
        t = self.send(*self.good); self.assertIn("Nothing is changed yet", t); self.assertIn("stays empty, gist: accepted without a reason", t); self.assertEqual(store.load("a"), self.before)
        self.assertIn("4 fields filled in 1 records of a, 1 left empty on purpose. Still with gaps: l001", repair.save("a", "1,2", "the first two")); now = {r["id"]: r for r in store.load("a")}
        self.assertEqual((now["e001"]["gist"], now["e001"]["part"], now["e001"]["felt"]), ("too much in too little room", "page", 2)); self.assertRegex(now["e001"]["felt_why"], r"^read later, \d{4}-\d\d-\d\d: never again$")
        for old in self.before: self.assertEqual({k: now[old["id"]].get(k) for k in old}, old)  # nothing that was there has changed
        self.assertNotIn("gist", now["e002"]); self.assertEqual(now["l001"], self.before[3]); self.assertIn("1 empty on purpose", repair.overview())
        with self.assertRaisesRegex(ValueError, "saved before: 1"): repair.save("a", "1", "again")
        self.assertIn("No gaps left", repair.save("a", "all", "the rest too")); self.assertEqual({r["id"]: r for r in store.load("a")}["l001"]["general"], "Leave space between things"); self.assertEqual(records.problems(store.load("a"), "a"), []); self.assertIn("a: none; 1 empty on purpose", repair.overview())

    def test_refuses_what_an_agent_gets_wrong(self):
        one, two, three = self.good
        for why, *rs in (("unknown fields said", {**one, "said": "nicer words"}, two, three), ("unknown fields score", {**one, "score": 9}, two, three), ("not empty in this record", one, {"id": "e002", "gist": "nothing was said", "part": "other", "why": "y"}, three),
                         ("e001.*felt is not accounted for", {k: v for k, v in one.items() if k not in ("felt", "felt_why")}, two, three), ("not accounted for: l001", one, two), ("no record of a with an empty field", *self.good, {"id": "e003", "gist": "another gist here", "why": "y"}), ("twice", *self.good, one),
                         ("too little", {**one, "gist": "bad"}, two, three), ("too little", {**one, "gist": "page too full"}, two, three), ("no why", {**one, "why": ""}, two, three), ("gist is not accounted", one, {"id": "e002", "blank": {"gist": " "}}, three), ("both filled and left empty", {**one, "blank": {"gist": "x"}}, two, three),
                         ("did the user give a number", {k: v for k, v in one.items() if k != "felt_why"}, two, three), ("felt must be from 0 to 10", {**one, "felt": 40}, two, three), ("part must be text", {**one, "part": 7}, two, three), ("yes/no question", one, two, {**three, "check": "room"}), ("general, when|general.*when", one, two, {k: v for k, v in three.items() if k != "when"}),
                         ("password or key", {**one, "gist": "the password: hunter2hunter2 was shown"}, two, three), ("not lacking", one, {"id": "e002", "blank": {"gist": "none", "part": "x"}}, three), ("not an object|no record", one, two, three, "e001")): self.refused(why, *rs)
        for text in ("{", "[]", '{"records": {}}'):
            with self.assertRaises(ValueError): repair.propose("a", text)

    def test_a_record_that_changed_since_is_not_overwritten(self):
        self.send(*self.good); store.change("a", lambda rs: rs[0].update(gist="written by someone else")); kept = store.load("a")
        with self.assertRaisesRegex(ValueError, "e001 has gist by now"): repair.save("a", "all", "yes")
        self.assertEqual(store.load("a"), kept); self.assertEqual(migrate.load(repair.path("a"))["saved"], [])

    def test_says_when_it_moves_a_core_memory(self):
        """Core memories come with every job, so a late reading of an old reply must not change them in silence."""
        c = self.cc("b"); V = {"kind": "verdict", "gist": "g g g", "part": "v", "said": "s", "outcome": "liked"}
        for w in ("one", "two", "three"): server.remember(c, {**V, "what": w, "score": 8})
        server.remember(c, {**V, "what": "four", "score": 1, "outcome": "rejected"}); server.remember(c, {"kind": "lesson", "check": "Seen?", "what": "w", "only_here": "w", "links": ["e004"]}); store.change("b", lambda rs: rs.append({**self.rs[0], "id": "e005", "gist": "g g g", "part": "v"})); store.change("b", lambda rs: rs[4]["links"].append(["proven_by", "e005"]) if rs[4]["kind"] == "lesson" else None)
        send = lambda n: repair.propose("b", json.dumps({"records": [{"id": "e005", "felt": n, "felt_why": "w", "why": "y"}]})); self.assertIn("Changes what every job is shown, the core memories: e005 becomes one", send(0)); self.assertNotIn("Changes what every job", send(7)); self.assertNotIn("felt", store.load("b")[-1])

    def test_the_whole_way_as_a_program(self):
        """What an agent types, in processes of their own."""
        def go(*a, stdin="", ok=True):
            r = subprocess.run([sys.executable, str(ROOT / "repair.py"), *a], input=stdin, capture_output=True, text=True, env=os.environ); self.assertEqual(r.returncode, 0 if ok else 1, r.stdout + r.stderr); return r.stdout if ok else r.stderr
        t = go(); self.assertIn("a: 3 records", t); self.assertNotIn("{command}", t); self.assertIn(f"{ROOT / 'repair.py'} read PROJECT", t); self.assertIn("e001 lacks", go("read", "a")); self.assertIn("propose first", go("save", "a", "--only", "all", "--said", "x", ok=False)); self.assertIn("not valid JSON", go("propose", "a", stdin="{", ok=False))
        f = Path(self.d.name) / "list.json"; f.write_text(json.dumps({"records": self.good})); self.assertIn("Nothing is changed yet", go("propose", "a", str(f))); self.assertIn("--said needs", go("save", "a", "--only", "1", "--said", " ", ok=False)); self.assertIn("0 fields filled", go("save", "a", "--only", "none", "--said", "no")); self.assertEqual(store.load("a"), self.before)
        self.assertIn("No gaps left", go("save", "a", "--only", "all", "--said", "yes")); self.assertEqual(repair.path("a").stat().st_mode & 0o77, 0); self.assertIn("a: none", go())


if __name__ == "__main__": unittest.main()
