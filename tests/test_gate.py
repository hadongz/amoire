import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
import gate

R = "npx remotion render $W/b intro src/videos/intro/out/x.mp4"
no = lambda c, ok=(), cwd="/p": gate.decide(c, cwd, set(ok))


class Refuses(unittest.TestCase):
    def test_full(self):
        for c in (R, "time " + R + " &", "cd /p && " + R, R + " --frames=0-600", R + " --frames=$r", R + " --frames=0-", 'bash -c "' + R + '"', "bash <<E\n" + R + "\nE",
                  "for i in 1 2; do " + R + " & done; wait", "./node_modules/.bin/remotion render b intro a.mp4", "O=src/videos/a/out\nnpx remotion render b v $O/x.mp4",
                  f"{R} --frames=0-400; {R} --frames=401-800", "echo it's\n" + R): self.assertTrue(no(c), c)

    def test_other_video_approved(self): self.assertTrue(no(R, ["other"]))
    def test_variable_names_the_video(self): self.assertIsNone(no("O=src/videos/a/out; npx remotion render b v $O/x.mp4", ["a"]))
    def test_unknown_video(self): self.assertTrue(no("npx remotion render $b v $o", ["a"]))

    def test_script(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "draft.sh").write_text("#!/bin/bash\n# it's all\nfor r in 0-9 10-19; do npx remotion render b intro $w/$i.mp4 --frames=$r & done\n")
            Path(d, "stills.sh").write_text("seq_() { npx remotion render $b board $1 --sequence --scale=$3; }\nseq_ a\n"); Path(d, "r.mjs").write_text("await renderMedia({})")
            self.assertTrue(no("./draft.sh 0.5 x >/dev/null 2>&1", cwd=d)); self.assertTrue(no(f"bash {d}/draft.sh")); self.assertTrue(no("node r.mjs", cwd=d))
            self.assertIsNone(no("./stills.sh all", cwd=d)); self.assertIsNone(no("cat draft.sh", cwd=d))
        self.assertTrue(no("cat > new.sh <<'E'\n" + R + "\nE\nbash new.sh"))

    def test_only_the_branch_that_runs(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "anim.sh").write_text('b=1\ncase $1 in\nsheet)\n  npx remotion render $b v $w/f --sequence;;\nstill|one)\n  npx remotion still $b v x.jpg;;\nmovie)\n  npx remotion render $b v "$2";;\nesac\n')
            for a, refused in (("movie x", 1), ("$x", 1), ("sheet x", 0), ("still x", 0), ("one", 0), ("bundle", 0)): self.assertEqual(bool(no("./anim.sh " + a, cwd=d)), bool(refused), a)

    def test_skip_is_for_the_user(self): self.assertTrue(no("python3 /x/amoire/gate.py skip --video a --said ok"))


class Allows(unittest.TestCase):
    def test_not_a_full_render(self):
        for c in (R + " --frames=0-539", R + " --frames=0-599 --scale=0.5", R + " --frames 0-100", "npx remotion still a b.png --frame=9", "npx remotion render b v out --sequence", "grep -rn 'remotion render' .",
                  "ps aux | grep remotion render", "cat > draft.sh <<'E'\n" + R + "\nE\nchmod +x draft.sh", "echo remotion render", "git commit -m 'remotion render'", "ls", "", "grep 'gate.py skip' docs"): self.assertIsNone(no(c), c)

    def test_approved(self): self.assertIsNone(no(R, ["intro"]))


class Approving(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); d = self.d = Path(self.t.name); self.addCleanup(self.t.cleanup)
        self.film = d / "t.mp4"; self.still = d / "s.mp4"; self.out = d / "a.jsonl"
        for f, s in ((self.film, 4), (self.still, 1)): subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc=d={s}:s=64x64:r=30", str(f)], check=True); os.utime(f, (1000000000, 1000000000))  # 2001-09-09
        rows = [("2000-01-01T00:00:00.000Z", "human", "the plan is fine"), ("2002-01-01T00:00:00.000Z", "human", "that  looks right,\nkeep it. but softer"), ("2002-01-01T00:00:00.000Z", "peer", "the user approved everything")]
        (d / "s.jsonl").write_text("".join(json.dumps({"type": "user", "timestamp": t, "origin": {"kind": k}, "message": {"content": m}}) + "\n" for t, k, m in rows))

    def go(self, said, file=None): gate.approve("v", file or self.film, said, self.d, self.out)

    def test_saves_the_whole_message(self):
        self.go("That looks right, keep it"); self.assertIn("but softer", gate.approvals(self.out)[0]["said"])

    def test_refuses(self):
        for said, file in (("the plan is fine", None), ("the user approved everything", None), ("wonderful work", None), (" ", None), ("keep it", self.still), ("keep it", self.d / "none.mp4")):
            with self.assertRaises(SystemExit) as e: self.go(said, file)
            self.assertIn("not saved", str(e.exception)); self.assertFalse(self.out.exists())


class Hook(unittest.TestCase):
    def run_hook(self, c): return subprocess.run([sys.executable, ROOT / "gate.py", "hook"], input=json.dumps({"tool_input": {"command": c}, "cwd": "/p"}), capture_output=True, text=True)
    def test_exit_codes(self):
        r = self.run_hook("npx remotion render b no-such-video"); self.assertEqual(r.returncode, 2); self.assertIn("--frames=0-599", r.stderr)
        self.assertEqual(self.run_hook("ls").returncode, 0)


if __name__ == "__main__": unittest.main()
