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

    def test_a_shell_stand_in_runs_with_its_arguments(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = stand_ins.install(tmp, "sh-cmd", "#!/bin/sh\necho \"hi $*\"\nexit 3\n")
            done = subprocess.run([str(path), "a", "b"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual((done.returncode, done.stdout.strip()), (3, "hi a b"))

    def test_the_windows_wrapper_runs_the_shell_script_with_its_arguments_stdin_and_exit_code(self):
        shell = stand_ins.bash()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sh-cmd"
            wrapper = stand_ins.shell_wrapper(path, "#!/bin/sh\nread line\necho \"$line $1\"\nexit 4\n", shell)
            self.assertTrue(wrapper.startswith(stand_ins.PYTHON_SHEBANGS))
            path.write_text(wrapper, encoding="utf-8")
            # Bytes: a text-mode pipe on Windows would send \r\n, which sh's read keeps.
            done = subprocess.run([sys.executable, str(path), "arg"], input=b"from stdin\n", capture_output=True)
        self.assertEqual((done.returncode, done.stdout.decode("utf-8").strip()), (4, "from stdin arg"))


class WindowsBash(unittest.TestCase):
    def layout(self, tmp, *names):
        for name in names:
            (Path(tmp) / name).mkdir(parents=True, exist_ok=True)
            (Path(tmp) / name / "bash.exe").write_text("", encoding="utf-8")

    def test_wsl_bash_under_the_system_root_is_passed_over_for_the_next_on_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.layout(tmp, "Windows/System32", "Git/bin")
            path = os.pathsep.join([str(Path(tmp, "Windows", "System32")), str(Path(tmp, "Git", "bin"))])
            got = stand_ins.windows_bash(path, str(Path(tmp, "Windows")), "")
        self.assertEqual(got, str(Path(tmp, "Git", "bin", "bash.exe")))

    def test_the_windowsapps_alias_is_passed_over_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.layout(tmp, "Microsoft/WindowsApps")
            got = stand_ins.windows_bash(str(Path(tmp, "Microsoft", "WindowsApps")), str(Path(tmp, "Windows")), "")
        self.assertIsNone(got)

    def test_with_none_on_path_it_is_found_beside_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.layout(tmp, "Git/bin")
            got = stand_ins.windows_bash("", "", str(Path(tmp, "Git", "mingw64", "libexec", "git-core")))
        self.assertEqual(got, str(Path(tmp, "Git", "bin", "bash.exe")))

    def test_with_no_bash_anywhere_a_test_asking_for_one_is_skipped(self):
        with mock.patch.object(stand_ins, "_found_bash", return_value=None):
            with self.assertRaises(unittest.SkipTest):
                stand_ins.bash()


if __name__ == "__main__":
    unittest.main()


class PythonScript(unittest.TestCase):
    """A stand-in is Python by a usual shebang, or by one naming a Python program's path, as sys.executable."""

    def test_python_by_its_shebang(self):
        for first in ("#!/usr/bin/env python3", "#!/usr/bin/python3", "#!" + sys.executable,
                      r"#!C:\hostedtoolcache\windows\Python\3.13.1\x64\python.exe", "#!/opt/py/bin/python3.13"):
            self.assertTrue(stand_ins.python_script(first + "\nprint(1)\n"), first)

    def test_a_shell_script_is_not(self):
        for first in ("#!/bin/sh", "#!/usr/bin/env bash", "echo hi"):
            self.assertFalse(stand_ins.python_script(first + "\n"), first)


class RemoveTreeWithin(unittest.TestCase):
    """remove_tree_within() gives up after its deadline with the error, rather than retrying forever (#1052)."""

    def test_a_folder_that_goes_is_removed(self):
        tmp = tempfile.mkdtemp()
        (Path(tmp) / "f.txt").write_text("x", encoding="utf-8")
        stand_ins.remove_tree_within(tmp, seconds=1)
        self.assertFalse(Path(tmp).exists())

    def test_one_already_gone_is_fine(self):
        stand_ins.remove_tree_within(Path(tempfile.gettempdir()) / "no-such-folder-1052", seconds=1)

    def test_a_held_file_fails_with_the_error_once_the_time_is_up(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(stand_ins.remove_tree, tmp)
        with mock.patch.object(stand_ins, "remove_tree", side_effect=PermissionError("held")) as tried, \
                mock.patch.object(stand_ins.time, "sleep"):
            with self.assertRaises(PermissionError):
                stand_ins.remove_tree_within(tmp, seconds=0)
        self.assertEqual(tried.call_count, 1)


class CommandLine(unittest.TestCase):
    """command_line() quotes for the shell the loop runs a command in: cmd.exe on Windows, sh elsewhere."""

    def test_sh_gets_single_quotes(self):
        self.assertEqual(stand_ins.command_line("/a b/python", "x", windows=False), "'/a b/python' x")

    def test_cmd_gets_double_quotes(self):
        self.assertEqual(stand_ins.command_line(r"C:\a b\python.exe", "x", windows=True), r'"C:\a b\python.exe" x')
