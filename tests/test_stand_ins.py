"""Run with: python3 -m unittest tests.test_stand_ins"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import stand_ins  # noqa: E402 (the import needs tests/ on the path first)

SCRIPT = "#!/usr/bin/env python3\nimport sys\nprint('stood in', ' '.join(sys.argv[1:]))\n"


class StandIns(unittest.TestCase):
    def test_a_stand_in_on_path_answers_for_its_name_with_its_arguments(self):
        with tempfile.TemporaryDirectory() as tmp:
            stand_ins.install(tmp, "probe-cmd", SCRIPT)
            with mock.patch.dict(os.environ, {"PATH": tmp + os.pathsep + os.environ["PATH"]}):
                done = subprocess.run(["probe-cmd", "issue", "view", "12"], capture_output=True, text=True,
                                      encoding="utf-8")
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "stood in issue view 12"))

    def test_the_path_it_returns_runs_the_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = stand_ins.install(tmp, "probe-cmd", SCRIPT)
            done = subprocess.run([str(path), "x"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.stdout.strip(), "stood in x")

    def test_a_shell_stand_in_is_skipped_on_windows_and_runs_elsewhere(self):
        with tempfile.TemporaryDirectory() as tmp:
            if os.name == "nt":
                with self.assertRaises(unittest.SkipTest):
                    stand_ins.install(tmp, "sh-cmd", "#!/bin/sh\necho hi\n")
            else:
                path = stand_ins.install(tmp, "sh-cmd", "#!/bin/sh\necho hi\n")
                self.assertEqual(subprocess.run([str(path)], capture_output=True, text=True,
                                                encoding="utf-8").stdout.strip(), "hi")


if __name__ == "__main__":
    unittest.main()
