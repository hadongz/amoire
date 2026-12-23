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
        server.remember(self.cc("board"), {"kind": "lesson", "what": "Check the regulator's polarity before power-up"})
        server.remember(self.oc("web"), {"kind": "fact", "what": "Deploys go through staging"})
        server.remember(self.oc("web"), {"kind": "fact", "what": "The user prefers short answers", "shared": True})
        self.assertIn("polarity", server.recall(self.oc("board"), {"about": "power regulators"}))
        self.assertNotIn("polarity", server.recall(self.cc("web"), {"about": "power regulators polarity"}))
        for p in ("web", "board", None): self.assertIn("short answers", server.recall(self.cc(p), {"about": "answer"}))
        self.assertIn("polarity", server.recall(self.cc("web"), {"about": "polarity", "project": "Board"}))

    def test_quotes_hidden(self):
        server.remember(self.cc("a"), {"kind": "verdict", "what": "Robot walk disliked", "said": SECRET})
        server.remember(self.cc("a"), {"kind": "lesson", "what": f"They said: {SECRET.upper()}!"})
        self.assertIn(SECRET, server.recall(self.cc("a"), {"about": "robot"}))
        t = server.recall(self.oc("a"), {"about": "robot"}); self.assertIn("Robot walk disliked", t); self.assertNotIn("never make", t.lower())

    def test_replace(self):
        server.remember(self.cc("a"), {"kind": "fact", "what": "Uses node 20"}); server.remember(self.cc("a"), {"kind": "fact", "what": "Uses node 24", "replaces": "f001"})
        for t in (server.recall(self.cc("a"), {"about": "node"}), server.recall(self.cc("a"), {"full": True})): self.assertIn("24", t); self.assertNotIn("node 20", t)
        self.assertEqual(len(memory.load("a")), 2)
        with self.assertRaises(ValueError): server.remember(self.cc("b"), {"kind": "fact", "what": "x", "replaces": "f001"})

    def test_links_draw_the_map(self):
        server.remember(self.cc("a"), {"kind": "verdict", "what": "Lid too slow", "said": "too slow"}); server.remember(self.oc("a"), {"kind": "lesson", "what": "Open lids fast", "links": ["e001"]})
        self.assertIn("supports l001", server.remember(self.cc("a"), {"kind": "verdict", "what": "Door too slow", "said": "slow", "links": ["l001"]}))
        self.film({"id": "e001", "kind": "event", "type": "prediction", "what": "sealed"}, {"id": "i001", "kind": "idea", "tag": "Alive", "what": "x", "links": [["proven_by", "e002"], ["proven_by", "e001"]]}, {"id": "e002", "kind": "event", "type": "verdict", "what": "stiff", "part": "v"})
        nodes, links = app.graph(); k = {n["key"]: n for n in nodes}
        self.assertEqual(set(k), {"project:a", "a:e001", "a:e002", "a:l001", "project:film", "part:film/v", "film:i001", "film:e002"}); self.assertEqual(k["film:i001"]["group"], "lesson")
        self.assertEqual({l for l in links if l[1] != "PART_OF"}, {("a:l001", "PROVEN_BY", "a:e001"), ("a:l001", "PROVEN_BY", "a:e002"), ("film:i001", "PROVEN_BY", "film:e002")}); self.assertIn(("film:e002", "PART_OF", "part:film/v"), links)

    def test_lesson_comes_with_its_event(self):
        for a in ({"kind": "verdict", "what": "The bridge scene felt dead", "said": "boring", "title": "dead scene"}, {"kind": "lesson", "what": "Let the ground react", "links": ["e001"]}, {"kind": "lesson", "what": "Weigh voices evenly"},
                  *({"kind": "fact", "what": f"bridge number {i}", "title": "n"} for i in range(9))): server.remember(self.cc("a"), a)
        t = server.recall(self.cc("a"), {"about": "animate the bridge scene"}); self.assertLess(t.index("ground react"), t.index("bridge scene")); self.assertIn("learned from: e001", t); self.assertNotIn("voices", t)
        self.assertEqual(t.count("bridge"), server.MAX_EVENTS); self.assertIn("voices", server.recall(self.cc("a"), {"about": "voice"}))
        self.film({"id": "r001", "kind": "rule", "what": "short lines", "status": "waiting"}); self.assertIn("not approved", server.recall(self.cc("film"), {"about": "lines"}))

    def test_refused(self):
        for o, a in ((self.cc("a"), {"kind": "verdict", "what": "x"}), (self.cc("a"), {"kind": "fact", "what": " "}), (self.cc(None), {"kind": "fact", "what": "x"}), (self.cc("film"), {"kind": "fact", "what": "x", "area": "kitchen"}), (self.cc("a"), {"kind": "lesson", "what": "x", "links": ["e9"]})):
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
        server.remember(self.cc("a"), {"kind": "verdict", "what": "w", "said": "no"})
        for f in (lambda rs: rs[0].update(said="yes"), lambda rs: rs.clear()):
            with self.assertRaises(SystemExit): memory.change("a", f)
        self.assertEqual(memory.load("a")[0]["said"], "no")

    def test_the_graph_is_the_memory(self):
        server.remember(self.cc("film"), {"kind": "verdict", "what": "stiff", "said": "no", "part": "v"}); server.remember(self.cc("film"), {"kind": "lesson", "what": "loosen", "links": ["e001"]}); kept = memory.load("film")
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
