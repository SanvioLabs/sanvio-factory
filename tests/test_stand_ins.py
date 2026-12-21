"""Run with: python3 -m unittest tests.test_stand_ins"""
import os
import shutil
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
        stand_ins.skip_on_windows("probe-cmd")
        with tempfile.TemporaryDirectory() as tmp:
            stand_ins.install(tmp, "probe-cmd", SCRIPT)
            with mock.patch.dict(os.environ, {"PATH": tmp + os.pathsep + os.environ["PATH"]}):
                done = subprocess.run(["probe-cmd", "issue", "view", "12"], capture_output=True, text=True,
                                      encoding="utf-8")
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "stood in issue view 12"))

    def test_the_path_it_returns_runs_the_script(self):
        stand_ins.skip_on_windows("probe-cmd")
        with tempfile.TemporaryDirectory() as tmp:
            path = stand_ins.install(tmp, "probe-cmd", SCRIPT)
            done = subprocess.run([str(path), "x"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.stdout.strip(), "stood in x")

    def test_a_shell_stand_in_runs_with_its_arguments(self):
        stand_ins.skip_on_windows("sh-cmd")
        with tempfile.TemporaryDirectory() as tmp:
            path = stand_ins.install(tmp, "sh-cmd", "#!/bin/sh\necho \"hi $*\"\nexit 3\n")
            done = subprocess.run([str(path), "a", "b"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual((done.returncode, done.stdout.strip()), (3, "hi a b"))

    def test_the_windows_wrapper_runs_the_shell_script_with_its_arguments_stdin_and_exit_code(self):
        shell = stand_ins.bash()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sh-cmd"
            wrapper = stand_ins.shell_wrapper(path, "#!/bin/sh\nread line\necho \"$line $1\"\nexit 4\n", shell)
            self.assertTrue(stand_ins.python_script(wrapper))
            path.write_text(wrapper, encoding="utf-8")
            # Bytes: a text-mode pipe on Windows would send \r\n, which sh's read keeps.
            done = subprocess.run([sys.executable, str(path), "arg"], input=b"from stdin\n", capture_output=True)
        self.assertEqual((done.returncode, done.stdout.decode("utf-8").strip()), (4, "from stdin arg"))


class GhStandIn(unittest.TestCase):
    """gh stands in through SANVIO_GH_STANDIN, which scripts/loop.py's gh_argv() runs, on every OS, and no .exe is
    built for it or anything else (#1052)."""

    def test_the_variable_names_a_python_gh_for_its_test_alone(self):
        owner = unittest.TestCase()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, clear=False):
            os.environ.pop(stand_ins.GH_STANDIN, None)
            path = stand_ins.install(tmp, "gh", SCRIPT, test=owner)
            self.assertEqual(os.environ[stand_ins.GH_STANDIN], str(path))
            done = subprocess.run([sys.executable, os.environ[stand_ins.GH_STANDIN], "pr", "list"],
                                  capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(done.stdout.strip(), "stood in pr list")
            owner.doCleanups()
            self.assertNotIn(stand_ins.GH_STANDIN, os.environ)

    def test_a_shell_gh_runs_through_a_python_wrapper_with_its_arguments_and_exit_code(self):
        stand_ins.bash()  # skips where there's no bash
        owner = unittest.TestCase()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, clear=False):
            path = stand_ins.install(tmp, "gh", "#!/bin/sh\necho \"gh $*\"\nexit 5\n", test=owner)
            runs = os.environ[stand_ins.GH_STANDIN]
            self.assertNotEqual(runs, str(path))
            done = subprocess.run([sys.executable, runs, "api", "x"], capture_output=True)
            owner.doCleanups()
        self.assertEqual((done.returncode, done.stdout.decode("utf-8").strip()), (5, "gh api x"))

    def test_a_gh_with_no_test_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(TypeError):
            stand_ins.install(tmp, "gh", SCRIPT)

    def test_nothing_but_the_script_is_written(self):
        owner = unittest.TestCase()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, clear=False):
            stand_ins.install(tmp, "gh", SCRIPT, test=owner)
            stand_ins.install(tmp, "probe-cmd", SCRIPT)
            owner.doCleanups()
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["gh", "probe-cmd"])

    def test_no_exe_is_ever_built(self):
        source = (Path(__file__).resolve().parent / "stand_ins.py").read_text(encoding="utf-8")
        for word in ("ScriptMaker", "distlib", "def launcher", "pip._vendor"):
            self.assertNotIn(word, source)

    def test_another_stand_in_skips_on_windows_and_runs_elsewhere(self):
        with self.assertRaises(unittest.SkipTest) as said:
            stand_ins.skip_on_windows("claude", windows=True)
        self.assertIn("claude", str(said.exception))
        self.assertIsNone(stand_ins.skip_on_windows("claude", windows=False))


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


class LongPaths(unittest.TestCase):
    """skip_without_long_paths() skips only on a Windows machine whose LongPathsEnabled isn't 1."""

    def test_off_windows_long_paths_are_always_taken(self):
        self.assertTrue(stand_ins.long_paths(windows=False, read=lambda: 0))

    def test_on_windows_it_follows_long_paths_enabled(self):
        self.assertTrue(stand_ins.long_paths(windows=True, read=lambda: 1))
        self.assertFalse(stand_ins.long_paths(windows=True, read=lambda: 0))

    def test_a_setting_it_cant_read_counts_as_off(self):
        def unreadable():
            raise FileNotFoundError("no such value")
        self.assertFalse(stand_ins.long_paths(windows=True, read=unreadable))

    def test_the_skip_names_the_setting(self):
        with self.assertRaisesRegex(unittest.SkipTest, "LongPathsEnabled"):
            stand_ins.skip_without_long_paths(windows=True, read=lambda: 0)
        stand_ins.skip_without_long_paths(windows=True, read=lambda: 1)


class CmdStandIn(unittest.TestCase):
    """On Windows an az stand-in gets az.cmd beside it, which shutil.which finds as it finds the Azure CLI's own."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder, True)

    def test_on_windows_az_returns_its_cmd_which_runs_a_python_stand_in_with_this_python(self):
        runs = stand_ins.install(self.folder, "az", "#!/usr/bin/env python3\nprint('hi')\n", windows=True)
        self.assertEqual(runs, self.folder / "az.cmd")
        self.assertTrue((self.folder / "az").is_file())
        text = runs.read_bytes().decode("utf-8")
        self.assertEqual(text, '@"{}" "{}" %*\r\n@exit /b %ERRORLEVEL%\r\n'.format(sys.executable, self.folder / "az"))

    def test_a_shell_az_runs_through_bash(self):
        runs = stand_ins.install(self.folder, "az", "#!/bin/sh\nexit 0\n", windows=True)
        self.assertTrue(runs.read_text(encoding="utf-8").startswith('@"{}" '.format(stand_ins.bash())))

    def test_elsewhere_and_for_other_names_it_returns_the_script(self):
        self.assertEqual(stand_ins.install(self.folder, "az", "#!/bin/sh\n", windows=False), self.folder / "az")
        self.assertEqual(stand_ins.install(self.folder, "tmux", "#!/bin/sh\n", windows=True), self.folder / "tmux")
        self.assertFalse((self.folder / "az.cmd").exists())
        self.assertFalse((self.folder / "tmux.cmd").exists())


class RealAgentsOffPath(unittest.TestCase):
    """On Windows a folder holding a real agent comes off PATH, so a stand-in it can't find never gives way to it."""

    def test_on_windows_a_folder_holding_an_agent_is_dropped_and_the_rest_kept_in_order(self):
        held = {r"C:\Users\x\.local\bin": "claude", r"C:\npm": "codex"}
        which = lambda name, path: path if held.get(path) == name else None  # noqa: E731
        value = r"C:\Git\cmd;C:\Users\x\.local\bin;C:\Python;C:\npm"
        self.assertEqual(stand_ins.without_real_agents(value, windows=True, which=which), r"C:\Git\cmd;C:\Python")

    def test_elsewhere_path_is_left_alone(self):
        value = os.pathsep.join(["/usr/local/bin", "/usr/bin"])
        self.assertEqual(stand_ins.without_real_agents(value, windows=False, which=lambda name, path: path), value)

    def test_every_agent_the_loop_starts_by_name_is_covered(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
        import loop
        names = {"kiro-cli" if name == "kiro" else name for name in loop.AGENT_NAMES}
        self.assertEqual(names, set(stand_ins.REAL_AGENTS))
