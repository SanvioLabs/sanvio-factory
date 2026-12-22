"""scripts/hooks.py, the one hook runner (SPEC-006, the skeleton's SPEC-007). Copied from Sanvio Factory Skeleton at
b2d46ad15d52c16b193c81a7c830cba58ebcfc00, without its OneRunner class, which checks the skeleton's own loop."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import hooks  # noqa: E402

POINTS = ["pre:draft", "during:draft", "post:draft", "pre:gate", "post:gate"]
MAY_BLOCK = ["pre:draft", "post:gate"]


class ARunnerOfItsOwn(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.warned, self.running = [], []

    def runner(self, *entries):
        self.assertIsNone(hooks.problem(list(entries), POINTS, MAY_BLOCK))
        return hooks.Runner(
            list(entries), self.root, lambda at, subject, **told: json.dumps(dict(told, at=at, about=subject)),
            lambda subject: self.root / "hooks.txt", lambda text, subject: self.warned.append((text, subject)),
            started=lambda name, pid, subject: self.running.append(name),
            ended=lambda name: self.running.remove(name))

    def hook(self, at, body="", **settings):
        script = self.root / "hook-{}.py".format(len(list(self.root.glob("hook-*"))))
        script.write_text("import json, os, sys, time\nevent = json.load(sys.stdin)\n"
                          "open('seen.txt', 'a').write(json.dumps([event, os.getcwd()]) + chr(10))\n" + body)
        return dict({"at": at, "run": '"{}" "{}"'.format(sys.executable, script)}, **settings)

    def seen(self):
        return [json.loads(line) for line in (self.root / "seen.txt").read_text().splitlines()]

    def test_a_points_hooks_run_in_order_from_the_root_with_what_the_caller_tells_them(self):
        runner = self.runner(self.hook("pre:gate"), self.hook("post:gate"), self.hook("pre:gate"))
        self.assertIsNone(runner.run("pre:gate", "weekly", door="chat"))
        self.assertEqual([event for event, _ in self.seen()], [{"at": "pre:gate", "about": "weekly", "door": "chat"}] * 2)
        self.assertEqual(Path(self.seen()[0][1]).resolve(), self.root)
        self.assertEqual((self.warned, self.running), ([], []))

    def test_a_block_stops_the_hooks_after_it_and_its_reason_never_names_the_command(self):
        runner = self.runner(self.hook("pre:draft", "sys.exit(4)", on_fail="block"), self.hook("pre:draft"))
        self.assertEqual(runner.run("pre:draft", "weekly"), "the pre:draft hook failed (exit 4)")
        self.assertEqual(len(self.seen()), 1)
        self.assertIn("hook-0.py", self.warned[0][0])  # the warning, which stays on this machine, does

    def test_a_timeout_is_a_failure_and_a_warning_isnt_a_block(self):
        runner = self.runner(self.hook("post:gate", "time.sleep(60)", timeout=1), self.hook("post:gate"))
        self.assertIsNone(runner.run("post:gate"))
        self.assertIn("timed out", self.warned[0][0])
        self.assertEqual(len(self.seen()), 2)

    def test_a_during_hook_ends_with_its_step(self):
        runner = self.runner(self.hook("during:draft", every=0.2))
        with runner.during("draft", "weekly"):
            for _ in range(100):
                if (self.root / "seen.txt").exists() and len(self.seen()) > 1:
                    break
                hooks.time.sleep(0.1)
        self.assertGreater(len(self.seen()), 1)
        self.assertEqual(self.running, [])

    def test_only_the_callers_points_and_blocks_are_allowed(self):
        self.assertIn("entry 1", hooks.problem([{"at": "pre:build", "run": "x"}], POINTS, MAY_BLOCK))
        self.assertIn("entry 1", hooks.problem([{"at": "pre:gate", "run": "x", "on_fail": "block"}], POINTS, MAY_BLOCK))
        self.assertIsNone(hooks.problem([{"at": "post:gate", "run": "x", "on_fail": "block"}], POINTS, MAY_BLOCK))
        self.assertIsNone(hooks.problem(None, POINTS, MAY_BLOCK))


class TheSkeletonsCopy(unittest.TestCase):
    def test_the_runner_is_the_skeletons_file_byte_for_byte(self):
        self.assertEqual(
            hashlib.sha256((ROOT / "scripts" / "hooks.py").read_bytes()).hexdigest(),
            "77143a482a537b25488c4cf72a6bbbc18dfbb940da27de9df29127aa541c91b2",
            "scripts/hooks.py isn't the file Sanvio Factory Skeleton has at commit "
            "b2d46ad15d52c16b193c81a7c830cba58ebcfc00. The two copies change together: make the change in both, "
            "then update this hash and commit.")


if __name__ == "__main__":
    unittest.main()
