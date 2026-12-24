import json, os, sqlite3, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
import app, gate, memory, server

SECRET = "please never make the robot walk like that again"


class Memory(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(); self.addCleanup(self.d.cleanup); d = Path(self.d.name)
        old = memory.STORE, memory.DATA, memory.BACKUP, memory.MIRROR, memory.AREAS, memory.CALLED; self.addCleanup(lambda: [setattr(memory, k, v) for k, v in zip(("STORE", "DATA", "BACKUP", "MIRROR", "AREAS", "CALLED"), old)])
        (d / "film").mkdir(); self.copy = d / "film/memory.jsonl"; memory.STORE, memory.DATA, memory.BACKUP, memory.MIRROR, memory.AREAS = d / "store/graph", d / "store/projects", d / "store/backup", {"film": self.copy}, {"film": ["story", "all"]}; memory.CALLED = {}
        self.cc = lambda p: {"client": "claude-code", "hide": False, "project": p}
        self.oc = lambda p: {"client": "opencode", "hide": True, "project": p}

    def film(self, *rs):
        more = {"prediction": {"part": "v", "status": "sealed", "guess": {"score": 7, "complaints": []}}, "verdict": {"said": "ok", "outcome": "liked"}, "idea": {"ask": "q"}, "rule": {"test": "t"}}
        memory.write(memory.file("film"), "".join(json.dumps({"date": "2026-01-01", "for": ["all"], "tag": "t", "source": "user", **more.get(r.get("type") or r["kind"], {}), **r}) + "\n" for r in rs)); self.copy.write_text(memory.file("film").read_text()); memory.adopt("film")

    def test_both_apps_share_and_projects_do_not(self):
        server.remember(self.cc("board"), {"kind": "lesson", "only_here": "w", "what": "Check the regulator's polarity before power-up"})
        server.remember(self.oc("web"), {"kind": "fact", "what": "Deploys go through staging"})
        server.remember(self.oc("web"), {"kind": "fact", "what": "The user prefers short answers", "shared": True})
        self.assertIn("polarity", server.recall(self.oc("board"), {"about": "power regulators"}))
        self.assertNotIn("polarity", server.recall(self.cc("web"), {"about": "power regulators polarity"}))
        for p in ("web", "board", None): self.assertIn("short answers", server.recall(self.cc(p), {"about": "answer"}))
        self.assertIn("polarity", server.recall(self.cc("web"), {"about": "polarity", "project": "Board"}))

    def test_quotes_hidden(self):
        server.remember(self.cc("a"), {"kind": "verdict", "felt": 5, "felt_why": "w", "what": "Robot walk disliked", "said": SECRET})
        server.remember(self.cc("a"), {"kind": "lesson", "only_here": "w", "what": f"They said: {SECRET.upper()}!"})
        self.assertIn(SECRET, server.recall(self.cc("a"), {"about": "robot"}))
        t = server.recall(self.oc("a"), {"about": "robot"}); self.assertIn("Robot walk disliked", t); self.assertNotIn("never make", t.lower())

    def test_replace(self):
        server.remember(self.cc("a"), {"kind": "fact", "what": "Uses node 20"}); server.remember(self.cc("a"), {"kind": "fact", "what": "Uses node 24", "replaces": "f001"})
        for t in (server.recall(self.cc("a"), {"about": "node"}), server.recall(self.cc("a"), {"full": True})): self.assertIn("24", t); self.assertNotIn("node 20", t)
        self.assertEqual(len(memory.load("a")), 2)
        with self.assertRaises(ValueError): server.remember(self.cc("b"), {"kind": "fact", "what": "x", "replaces": "f001"})

    def test_links_draw_the_map(self):
        server.remember(self.cc("a"), {"kind": "verdict", "felt": 5, "felt_why": "w", "what": "Lid too slow", "said": "too slow"}); server.remember(self.oc("a"), {"kind": "lesson", "only_here": "w", "what": "Open lids fast", "links": ["e001"]})
        self.assertIn("supports l001", server.remember(self.cc("a"), {"kind": "verdict", "felt": 5, "felt_why": "w", "what": "Door too slow", "said": "slow", "links": ["l001"]}))
        self.film({"id": "e001", "kind": "event", "type": "prediction", "what": "sealed"}, {"id": "i001", "kind": "idea", "tag": "Alive", "what": "x", "links": [["proven_by", "e002"], ["proven_by", "e001"]]}, {"id": "e002", "kind": "event", "type": "verdict", "what": "stiff", "part": "v"})
        nodes, links = app.graph(); k = {n["key"]: n for n in nodes}
        self.assertEqual(set(k), {"project:a", "a:e001", "a:e002", "a:l001", "project:film", "part:film/v", "film:i001", "film:e002"}); self.assertEqual(k["film:i001"]["group"], "lesson")
        self.assertEqual({l for l in links if l[1] != "PART_OF"}, {("a:l001", "PROVEN_BY", "a:e001"), ("a:l001", "PROVEN_BY", "a:e002"), ("film:i001", "PROVEN_BY", "film:e002")}); self.assertIn(("film:e002", "PART_OF", "part:film/v"), links)

    def test_lesson_comes_with_its_event(self):
        for a in ({"kind": "verdict", "felt": 5, "felt_why": "w", "what": "The bridge scene felt dead", "said": "boring", "title": "dead scene"}, {"kind": "lesson", "only_here": "w", "what": "Let the ground react", "links": ["e001"]}, {"kind": "lesson", "only_here": "w", "what": "Weigh voices evenly"},
                  *({"kind": "fact", "what": f"bridge number {i}", "title": "n"} for i in range(9))): server.remember(self.cc("a"), a)
        t = server.recall(self.cc("a"), {"about": "animate the bridge scene"}); self.assertLess(t.index("ground react"), t.index("bridge scene")); self.assertIn("learned from: e001", t); self.assertNotIn("voices", t)
        self.assertEqual(t.count("bridge"), server.MAX_EVENTS); self.assertIn("voices", server.recall(self.cc("a"), {"about": "voice"}))
        self.film({"id": "r001", "kind": "rule", "what": "short lines", "status": "waiting"}); self.assertIn("not approved", server.recall(self.cc("film"), {"about": "lines"}))

    def test_no_score_means_read_the_reply(self):
        v = {"kind": "verdict", "what": "intro", "said": "fine, next"}
        with self.assertRaisesRegex(ValueError, "read their reply"): server.remember(self.cc("a"), v)
        for bad in ({"felt": 7}, {"felt": 11, "felt_why": "w"}):
            with self.assertRaises(ValueError): server.remember(self.cc("a"), {**v, **bad})
        self.assertEqual(memory.load("a"), [])
        server.remember(self.cc("a"), {**v, "felt": 7, "felt_why": "moves on"}); server.remember(self.cc("a"), {**v, "score": 8, "felt": 2, "felt_why": "w"})
        server.remember(self.cc("a"), {**v, "felt_why": "a bare choice"}); self.assertIsNone(memory.mark(memory.load("a")[2]))
        a, b = memory.load("a")[:2]; self.assertEqual((a["felt"], a.get("score"), b["score"], b.get("felt")), (7, None, 8, None))  # a reading never sits next to, or poses as, the user's number
        t = server.recall(self.cc("a"), {"about": "intro"}); self.assertIn("no score given; read from their reply as about 7/10", t); self.assertIn("the user gave it 8/10", t)

    def test_results_move_lessons(self):
        self.assertEqual(memory.trust((0, 0)), 1); self.assertAlmostEqual(memory.trust((1, 0)), 7 / 6); self.assertAlmostEqual(memory.trust((0, 1)), 5 / 6); self.assertLess(memory.trust((999, 0)), 1.5); self.assertGreater(memory.trust((0, 999)), .5)
        c, V = self.cc("a"), {"kind": "verdict", "said": "s", "score": 5}
        server.remember(c, {**V, "what": "bridge dull"}); server.remember(c, {"kind": "lesson", "only_here": "w", "what": "Alpha", "links": ["e001"]}); server.remember(c, {"kind": "lesson", "only_here": "w", "what": "Beta", "links": ["e001"]})
        order = lambda: [r["id"] for r in server.pick("a", server.records("a"), "bridge")[0]]
        self.assertEqual(order(), ["l001", "l002"]); server.remember(c, {**V, "what": "roof", "misled": ["l001"], "helped": ["l002"]}); self.assertEqual(order(), ["l002", "l001"])
        t = server.recall(c, {"about": "bridge"}); self.assertIn("helped 1, misled 0", t); self.assertIn("helped 0, misled 1", t)
        self.assertNotIn("l001", [i for h in memory.search("a", "roof", ["e002", "l001", "l002"]) for i in h["near"]])  # being misled is no recommendation
        for bad in ({**V, "what": "x", "helped": ["l009"]}, {"kind": "fact", "what": "x", "helped": ["l001"]}):
            with self.assertRaises(ValueError): server.remember(c, bad)

    def test_strength(self):
        v = lambda i, s: {"id": f"e{i:03d}", "type": "verdict", "score": s}
        self.assertEqual(memory.strengths([v(1, 8), v(2, 8)]), {})  # nothing to compare with yet
        s = memory.strengths([v(1, 8), v(2, 8), v(3, 8), v(4, 8), v(5, 1), v(6, 5)]); self.assertEqual((s["e004"], s["e006"]), (0, 0)); self.assertAlmostEqual(s["e005"], .8 * .7)
        g = {"id": "e000", "type": "prediction", "status": "sealed", "guess": {"score": 2}, "links": [["about", "e001"]]}
        self.assertEqual(memory.strengths([g, v(1, 8)]), {}); self.assertAlmostEqual(memory.strengths([{**g, "status": "revealed"}, v(1, 8)])["e001"], .6 * .6)

    def test_core_is_always_shown(self):
        c = self.cc("a")
        for i in range(3): server.remember(c, {"kind": "verdict", "what": f"draft {i}", "said": "ok", "score": 8})
        self.assertIn("core memory", server.remember(c, {"kind": "verdict", "what": "The first film", "said": SECRET, "score": 1})); self.assertNotIn("core", memory.load("a")[3])  # suggested, never decided for the user
        def cmd(*a):
            old, sys.argv = sys.argv, ["memory.py", "--project", "a", *a]
            try: memory.main()
            finally: sys.argv = old
        cmd("core", "e004", "--said", "keep this one"); t = server.recall(c, {"about": "zzz"}); self.assertIn("Core memories", t); self.assertIn(SECRET, t); self.assertNotIn("Nothing matches", t); self.assertIn("Core memories", server.recall(c, {"full": True}))
        self.assertEqual(server.recall(c, {"about": "first film"}).count("e004 verdict"), 1); self.assertNotIn("never make", server.recall(self.oc("a"), {"about": "zzz"}))
        for i in range(5): server.remember(c, {"kind": "fact", "what": f"fact {i}"})
        for i in range(1, 5): cmd("core", f"f00{i}", "--said", "yes")
        with self.assertRaisesRegex(SystemExit, "nothing is"): cmd("core", "f005", "--said", "yes")
        cmd("core", "f001", "--said", "no longer", "--off"); cmd("core", "f005", "--said", "yes"); self.assertEqual(sum("core" in r for r in memory.load("a")), 5)

    def test_traits(self):
        c = self.cc("a")
        for w in ("one", "two"): server.remember(c, {"kind": "verdict", "what": w, "said": "next", "felt": 7, "felt_why": "moves on"})
        T = {"kind": "trait", "what": "Moving on without a word means yes"}
        for bad in ({}, {"seen": ["a:e001"]}, {"seen": ["a:e001", "a:e001"]}, {"seen": ["a:e001", "a:e009"]}, {"seen": ["a:e001", "e002"]}):
            with self.assertRaises(ValueError): server.remember(c, {**T, **bad})
        server.remember(c, {**T, "seen": ["a:e001", "a:e002"]}); self.assertEqual(memory.load("shared")[0]["id"], "t001")
        self.assertIn(("shared:t001", "SEEN_IN", "a:e002"), app.graph()[1])
        t = server.recall(self.cc("other"), {"about": "zzz"}); self.assertIn("tends to react", t); self.assertIn("Moving on", t); self.assertIn("Moving on", server.recall(c, {"full": True}))
        server.remember(c, {"kind": "trait", "what": "Says so when unhappy", "said": "I will tell you", "replaces": "t001"}); self.assertNotIn("Moving on", server.recall(c, {"about": "zzz"}))

    def test_only_general_lessons_travel(self):
        c, G = self.cc("film"), {"kind": "lesson", "what": "Scene 4 bug: e001 again", "area": "all"}; server.remember(c, {"kind": "verdict", "what": "bridge", "said": SECRET, "score": 3, "part": "bridge"})
        ok = {"general": "A reported fault is a sample of a wider cause", "when": "a bug or fault is reported and you are about to fix it"}
        for bad in ({}, {"general": "x"}, {"when": "x"}, {**ok, "only_here": "x"}, {**ok, "general": "Look at the bridge first"}, {**ok, "general": "What the Film taught"}, {**ok, "when": "like e001"}):
            with self.assertRaisesRegex(ValueError, "not saved"): server.remember(c, {**G, **bad})
        server.remember(c, {**G, **ok}); server.remember(c, {**G, "what": "Fault in the bug scene: reported lamps", "only_here": "about lamps"})
        t = server.recall(self.cc("web"), {"about": "fix the reported login bug"}); self.assertIn("film:l001", t); self.assertIn("holds when", t); self.assertNotIn("Scene 4", t); self.assertNotIn("lamps", t); self.assertNotIn(SECRET, t)
        self.assertNotIn("film:", server.recall(self.cc("web"), {"about": "a bug"}))  # one word in common is no match
        self.assertNotIn("film:l001", server.recall(c, {"about": "fix the reported login bug"})); self.assertIn("film:l001", server.recall(self.cc("web"), {"full": True}))
        memory.change("film", lambda rs: next(r for r in rs if r["id"] == "l001").update(retired="x")); self.assertNotIn("film:", server.recall(self.cc("web"), {"about": "fix the reported login bug"}))

    def test_a_lesson_proves_itself_elsewhere(self):
        server.remember(self.cc("film"), {"kind": "lesson", "what": "w", "general": "Look for the wider cause", "when": "a bug is reported"}); server.remember(self.cc("web"), {"kind": "fact", "what": "Asks for proof", "shared": True})
        V = {"kind": "verdict", "what": "login", "said": "good", "score": 8}
        for bad in ("film:l009", "nope:l001", "l001"):
            with self.assertRaises(ValueError): server.remember(self.cc("web"), {**V, "helped": [bad]})
        server.remember(self.cc("web"), {**V, "helped": ["film:l001", "shared:f001"]}); kept = memory.load_all(); self.assertEqual(kept["web"][0]["links"], [["helped_by", "film:l001"], ["helped_by", "shared:f001"]])
        self.assertIn("helped 1, misled 0", server.recall(self.cc("shop"), {"about": "a bug was reported"})); self.assertEqual(memory.won(kept)["film:l001"], (1, 0)); self.assertIn("helped 1", server.recall(self.cc("film"), {"about": "w"}))
        self.assertIn(("web:e001", "HELPED_BY", "film:l001"), app.graph()[1]); self.assertEqual(memory.ask("MATCH (v:Verdict)-[:HELPED_BY]->(l:Lesson) RETURN v.project AS v, l.project AS l"), [{"v": "web", "l": "film"}])
        memory.change("film", lambda rs: rs[0].update(cues=["x"])); self.assertEqual(memory.load("web"), kept["web"])  # rewriting the lesson keeps the link to it
        memory.rebuild(); self.assertEqual(memory.load_all()["web"], kept["web"]); self.assertEqual(set(memory.load_all()), {"film", "web", "shared"})

    def test_evidence_from_another_project(self):
        film, web = self.cc("film"), self.cc("web"); L = {"kind": "lesson", "what": "Ask for a small sample first", "only_here": "w"}
        server.remember(film, {"kind": "verdict", "what": "The bridge felt dead", "said": SECRET, "score": 3}); server.remember(film, {"kind": "lesson", "what": "Weigh voices evenly", "only_here": "w"})
        self.film(*memory.load("film"), {"id": "e002", "kind": "event", "type": "prediction", "what": "sealed"})
        for bad in ("film:e009", "nope:e001", "film:l001", "film:e002", "e001"):  # not there, no such project, no verdict, a sealed guess, not in this project
            with self.assertRaises(ValueError): server.remember(web, {**L, "links": [bad]})
        with self.assertRaises(ValueError): server.remember(web, {"kind": "verdict", "what": "x", "said": "x", "score": 5, "links": ["film:e001"]})
        self.assertEqual(memory.load("web"), [])
        server.remember(web, {**L, "links": ["film:e001"]}); server.remember(web, {"kind": "fact", "what": "Study of one film", "links": ["film:e001", "web:l001", "l001"]}); kept = memory.load_all()
        self.assertEqual([r["links"] for r in kept["web"]], [[["proven_by", "film:e001"]], [["about", "film:e001"], ["about", "l001"]]])
        self.assertLessEqual({("web:l001", "PROVEN_BY", "film:e001"), ("web:f001", "ABOUT", "film:e001")}, set(app.graph()[1]))
        self.assertNotIn("voices", server.recall(film, {"about": "bridge"}))  # web's l001 rests on it, film's own l001 does not
        t = server.recall(web, {"about": "small sample"}); self.assertIn("web", t); self.assertNotIn(SECRET, t); self.assertNotIn("bridge", t)
        memory.rebuild(); self.assertEqual(memory.load_all(), kept)
        def cmd(*a):
            old, sys.argv = sys.argv, ["memory.py", "--project", "web", *a]
            try: memory.main()
            finally: sys.argv = old
        for bad in ("film:e009", "film:l001"):
            with self.assertRaises(SystemExit): cmd("link", "f001", "proven_by", bad)
            with self.assertRaises(SystemExit): cmd("add", "fact", "--tag", "t", "--what", "x", "--source", "ours", "--link", f"proven_by={bad}")
        self.assertEqual(memory.load("web"), kept["web"]); cmd("link", "f001", "proven_by", "film:e001"); self.assertIn(["proven_by", "film:e001"], memory.load("web")[1]["links"])

    def test_the_map_shows_what_is_general(self):
        server.remember(self.cc("film"), {"kind": "lesson", "what": "w", "only_here": "x"}); self.assertNotIn("general", {n["key"] for n in app.graph()[0]})
        for p in ("film", "web"): server.remember(self.cc(p), {"kind": "lesson", "what": "w", "general": "Look for the wider cause", "when": "a bug is reported"})
        nodes, links = app.graph(); self.assertEqual([n["group"] for n in nodes if n["key"] == "general"], ["hub"])
        self.assertEqual([l for l in links if "general" in l], [("film:l002", "GENERAL", "general"), ("web:l001", "GENERAL", "general")])

    def test_refused(self):
        for o, a in ((self.cc("a"), {"kind": "verdict", "felt": 5, "felt_why": "w", "what": "x"}), (self.cc("a"), {"kind": "fact", "what": " "}), (self.cc(None), {"kind": "fact", "what": "x"}), (self.cc("film"), {"kind": "fact", "what": "x", "area": "kitchen"}), (self.cc("a"), {"kind": "lesson", "only_here": "w", "what": "x", "links": ["e9"]})):
            with self.assertRaises(ValueError): server.remember(o, a)
        self.assertEqual(memory.names(), [])

    def test_guesses_and_retired_stay_hidden(self):
        self.film({"id": "e001", "kind": "event", "type": "prediction", "what": "sealed bridge", "status": "sealed"}, {"id": "e002", "kind": "event", "type": "review", "what": "old bridge", "retired": "x"}, {"id": "e003", "kind": "event", "type": "verdict", "what": "good bridge", "outcome": "liked", "said": "ok"})
        t = server.recall(self.cc("film"), {"about": "bridge"}); self.assertIn("good", t); self.assertNotIn("sealed", t); self.assertNotIn("old bridge", t)

    def test_copy_in_the_project(self):
        server.remember(self.cc("film"), {"kind": "fact", "what": "one"}); self.assertEqual(self.copy.read_text(), memory.file("film").read_text())
        self.copy.write_text(self.copy.read_text() + json.dumps({"id": "f002", "kind": "fact"}) + "\n")  # someone used the old tool
        with self.assertRaisesRegex(ValueError, "f002"): server.remember(self.cc("film"), {"kind": "fact", "what": "two"})
        self.assertEqual(len(memory.load("film")), 1); self.assertIn("f002", self.copy.read_text())

    def test_the_users_words_cannot_change(self):
        server.remember(self.cc("a"), {"kind": "verdict", "felt": 5, "felt_why": "w", "what": "w", "said": "no"})
        for f in (lambda rs: rs[0].update(said="yes"), lambda rs: rs.clear()):
            with self.assertRaises(SystemExit): memory.change("a", f)
        self.assertEqual(memory.load("a")[0]["said"], "no")

    def test_the_graph_is_the_memory(self):
        server.remember(self.cc("film"), {"kind": "verdict", "felt": 5, "felt_why": "w", "what": "stiff", "said": "no", "part": "v"}); server.remember(self.cc("film"), {"kind": "lesson", "only_here": "w", "what": "loosen", "links": ["e001"]}); kept = memory.load("film")
        self.assertEqual(memory.ask("MATCH (l:Lesson)-[:PROVEN_BY]->(v:Verdict)-[:PART_OF]->(m:Part)-[:PART_OF]->(p:Project) RETURN l.id AS l, v.said AS s, m.name AS m, p.name AS p"), [{"l": "l001", "s": "no", "m": "v", "p": "film"}])
        memory.ask("MATCH (n) DETACH DELETE n"); self.assertEqual(memory.load("film"), kept)  # a question can't change the memory
        with self.assertRaises(ValueError): memory.ask("MATCH (")
        self.copy.unlink(); memory.file("film").unlink(); self.assertEqual(memory.load("film"), kept); memory.change("film", lambda rs: None); self.assertEqual(memory.parse(self.copy.read_text()), kept)
        for p in memory.STORE.rglob("*"):
            if p.is_file(): p.write_bytes(b"broken")
        r = server.answer(self.cc("film"), {"id": 1, "method": "tools/call", "params": {"name": "recall", "arguments": {"about": "x"}}})["result"]; self.assertTrue(r["isError"]); self.assertIn("rebuild", r["content"][0]["text"])
        memory.rebuild(); self.assertEqual(memory.load("film"), kept)

    def test_a_project_may_call_a_part_something_else(self):
        memory.CALLED = {"film": "scene"}; self.film({"id": "f001", "kind": "fact", "what": "x", "scene": "s1"}); before = self.copy.read_text()
        self.assertEqual(memory.load("film")[0]["part"], "s1"); memory.change("film", lambda rs: None); self.assertEqual(self.copy.read_text(), before)
        server.remember(self.cc("film"), {"kind": "fact", "what": "y", "part": "s2"}); self.assertIn('"scene": "s2"', self.copy.read_text()); self.assertEqual(memory.foreign(c := memory.connect(), "film", memory.get(c, "film")), []); c.close()

    def test_a_failed_save_changes_nothing(self):
        server.remember(self.cc("a"), {"kind": "fact", "what": "one"}); kept, put = memory.load("a"), memory.put
        def half(c, *a): put(c, *a); raise RuntimeError("power cut")
        memory.put = half; self.addCleanup(setattr, memory, "put", put)
        with self.assertRaisesRegex(ValueError, "power cut"): server.remember(self.cc("a"), {"kind": "fact", "what": "two"})
        self.assertEqual(memory.load("a"), kept); self.assertEqual(memory.parse(memory.file("a").read_text()), kept)

    def test_guess_stays_sealed_in_questions(self):
        self.film({"id": "e001", "kind": "event", "type": "prediction", "what": "sealed bridge", "guess": {"score": 7, "complaints": [{"idea": "i001", "what": "wobbly", "sure": 60}]}}, {"id": "i001", "kind": "idea", "what": "x"}, {"id": "f001", "kind": "fact", "what": "x"})
        self.assertEqual(memory.ask("MATCH (n:Record) RETURN n.id AS i ORDER BY i"), [{"i": "f001"}, {"i": "i001"}]); self.assertEqual(memory.load("film")[0]["guess"]["complaints"][0]["what"], "wobbly")
        self.assertEqual(memory.search("film", "wobbly", ["e001"]), [])  # not even by searching for its words

    def test_odd_input(self):
        server.remember(self.cc("a"), {"kind": "fact", "what": 'line\nbreak "quote" é'})
        for q in ("", '"', "OR AND NOT (", "é", "zzz", "*"): server.recall(self.cc("a"), {"about": q})
        self.assertIn("Nothing matches", server.recall(self.cc("a"), {"about": "zzz"}))

    def test_project_name(self):
        d = Path(self.d.name).resolve(); g = lambda *a, c: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=c, check=True, capture_output=True)
        (d / "Repo/sub").mkdir(parents=True); (d / "plain").mkdir(); g("init", c=d / "Repo"); g("commit", "--allow-empty", "-m", "x", c=d / "Repo"); g("worktree", "add", "../tree", c=d / "Repo")
        self.assertEqual([memory.project(d / x) for x in ("Repo", "Repo/sub", "tree", "plain")], ["repo", "repo", "repo", "plain"]); self.assertIsNone(memory.project(Path.home()))

    def test_protocol(self):
        msgs = [{"id": 0, "method": "server/discover"}, {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}, {"method": "notifications/initialized"}, {"id": 2, "method": "tools/list"},
                {"id": 3, "method": "tools/call", "params": {"name": "recall", "arguments": {"about": "x"}}}, {"id": 4, "method": "tools/call", "params": {"name": "remember", "arguments": {"kind": "no", "what": "x"}}}]
        p = subprocess.run(["/usr/bin/python3", str(ROOT / "server.py"), "--client", "opencode"], input="\n".join(json.dumps({"jsonrpc": "2.0", **m}) for m in msgs) + "\nnot json\n", capture_output=True, text=True, cwd=self.d.name)
        r = [json.loads(l) for l in p.stdout.splitlines()]; self.assertEqual([x["id"] for x in r], [0, 1, 2, 3, 4, None]); self.assertEqual(r[0]["error"]["code"], -32601)
        self.assertEqual(r[1]["result"]["protocolVersion"], "2025-06-18"); self.assertEqual(len(r[2]["result"]["tools"]), 2); self.assertTrue(r[4]["result"]["isError"]); self.assertEqual(p.stderr, "")

    def test_two_apps_save_at_once(self):
        code = "import sys;sys.path.insert(0,sys.argv[1]);import memory as m,server as s;from pathlib import Path;m.STORE=Path(sys.argv[2]);m.DATA=m.STORE.parent/'projects';m.BACKUP=m.STORE.parent/'b'\nfor i in range(25): s.remember({'client':'x','hide':False,'project':'a'},{'kind':'fact','what':str(i)})"
        ps = [subprocess.Popen([sys.executable, "-c", code, str(ROOT), str(memory.STORE)], stdout=subprocess.DEVNULL) for _ in range(4)]; [p.wait() for p in ps]
        ids = [r["id"] for r in memory.load("a")]; self.assertEqual((len(ids), len(set(ids))), (100, 100))


class GateEverywhere(unittest.TestCase):
    def test_project_without_video_folders(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d).resolve() / "promo"; p.mkdir(); (p / "package.json").write_text("{}")
            self.assertIn("promo", gate.decide("npx remotion render b out.mp4", str(p), set())); self.assertIsNone(gate.decide("npx remotion render b out.mp4", str(p), {"promo"}))
            (p / "src/videos").mkdir(parents=True); self.assertIn("<slug>", gate.decide("npx remotion render b out.mp4", str(p), {"promo"}))

    def test_opencode_messages(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d).resolve() / "o.db"; c = sqlite3.connect(db); c.execute("create table session_v2(id, parent_id, directory)"); c.execute("create table session_message(session_id, type, time_created, data)")
            c.executemany("insert into session_v2 values (?,?,?)", [("s", None, str(db.parent)), ("agent", "s", str(db.parent)), ("else", None, "/x")])
            c.executemany("insert into session_message values (?,?,?,?)", [(s, t, 1766500000000, json.dumps({"text": f"{s} {t}"})) for s in ("s", "agent", "else") for t in ("user", "synthetic")]); c.commit(); c.close()
            self.assertEqual(list(gate.opencode_messages(db.parent / "out/t.mp4", db)), [("2025-12-23T14:26:40.000Z", "s user")])


if __name__ == "__main__": unittest.main()
