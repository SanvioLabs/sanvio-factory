"""scripts/run_tests.py runs the tests as unittest does and keeps a status file for the run.

Every test here runs the script on a small suite in a temporary folder that is its own
git repo, never on this repo's suite, and checks that nothing it ran left a status file in
this clone's `.sanvio/tests/`.
"""
import datetime
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
SCRIPT = SCRIPTS / "run_tests.py"

PASSING = """import unittest

class T(unittest.TestCase):
    def test_a(self):
        pass

    def test_b(self):
        pass
"""

FAILING = """import unittest

class T(unittest.TestCase):
    def test_a(self):
        pass

    def test_b(self):
        self.fail("no")

    def test_c(self):
        raise RuntimeError("broken")

    @unittest.skip("not today")
    def test_d(self):
        pass
"""

# test_a finishes at once; test_b makes the file named in STARTED, if any, then waits for the file named in
# WAIT_FOR, or for `seconds`.
SLOW = """import os, time, unittest

class T(unittest.TestCase):
    def test_a(self):
        pass

    def test_b(self):
        if os.environ.get("STARTED"):
            open(os.environ["STARTED"], "w").close()
        end = time.time() + {seconds}
        while time.time() < end and not os.path.exists(os.environ.get("WAIT_FOR", "")):
            time.sleep(0.05)
"""


def git_env(ceiling):
    """An environment with no git settings from outside: no GIT_* variable, no user config."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_CEILING_DIRECTORIES=ceiling,
               GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")
    return env


def clone_status_folder():
    out = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                         cwd=ROOT, capture_output=True, text=True, check=True, encoding="utf-8")
    return Path(out.stdout.strip()).parent / ".sanvio" / "tests"


class ReplaceRetries(unittest.TestCase):
    """The status file's replace is tried again after a PermissionError, as Windows gives one while it's open."""

    def setUp(self):
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.remove, str(SCRIPTS))
        import run_tests
        self.run_tests = run_tests

    def test_a_replace_refused_once_is_tried_again(self):
        slept = []
        with mock.patch.object(self.run_tests.os, "replace", side_effect=[PermissionError(13, "in use"), None]) as rep:
            self.run_tests.replace("a", "b", sleep=slept.append)
        self.assertEqual(rep.call_count, 2)
        self.assertEqual(slept, [self.run_tests.REPLACE_WAIT])

    def test_a_replace_refused_every_time_raises_after_the_last_try(self):
        slept = []
        with mock.patch.object(self.run_tests.os, "replace", side_effect=PermissionError(13, "in use")) as rep:
            with self.assertRaises(PermissionError):
                self.run_tests.replace("a", "b", sleep=slept.append)
        self.assertEqual(rep.call_count, self.run_tests.REPLACE_TRIES)
        self.assertEqual(len(slept), self.run_tests.REPLACE_TRIES - 1)

    def test_another_error_is_raised_at_once(self):
        with mock.patch.object(self.run_tests.os, "replace", side_effect=FileNotFoundError(2, "gone")) as rep:
            with self.assertRaises(FileNotFoundError):
                self.run_tests.replace("a", "b", sleep=lambda _: None)
        self.assertEqual(rep.call_count, 1)


class RunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.env = git_env(str(self.tmp))
        self.addCleanup(self.left_nothing_in_this_clone)

    def left_nothing_in_this_clone(self):
        folder = clone_status_folder()
        for path in folder.glob("*.json") if folder.is_dir() else []:
            try:
                worktree = json.loads(path.read_text(encoding="utf-8")).get("worktree", "")
            except (OSError, ValueError):
                continue
            self.assertFalse(str(worktree).startswith(str(self.tmp)),
                             f"{path} came from this test's run")

    def git(self, cwd, *args):
        subprocess.run(["git", *args], cwd=cwd, env=self.env, check=True, capture_output=True)

    def repo(self, name="repo", files=None):
        path = self.tmp / name
        (path / "tests").mkdir(parents=True)
        for file, text in (files or {"test_x.py": PASSING}).items():
            (path / "tests" / file).write_text(text, encoding="utf-8")
        self.git(path, "init", "-q", "-b", "trunk")
        return path

    def run_script(self, cwd, *args, heartbeat=None, env=None):
        return subprocess.run(self.command(*args, heartbeat=heartbeat), cwd=cwd, env=env or self.env,
                              capture_output=True, text=True, timeout=60, encoding="utf-8")

    def command(self, *args, heartbeat=None):
        if heartbeat is None:
            return [sys.executable, str(SCRIPT), *args]
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import run_tests; "
                f"run_tests.HEARTBEAT = {heartbeat}; run_tests.main(sys.argv[2:])")
        return [sys.executable, "-c", code, str(SCRIPTS), *args]

    def statuses(self, repo):
        folder = repo / ".sanvio" / "tests"
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))]

    def only_status(self, repo):
        found = self.statuses(repo)
        self.assertEqual(len(found), 1, found)
        return found[0]

    # The run itself

    def test_with_no_arguments_it_runs_what_unittest_discover_runs(self):
        repo = self.repo(files={"test_x.py": PASSING, "test_y.py": FAILING})
        ours = self.run_script(repo)
        theirs = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                                cwd=repo, env=self.env, capture_output=True, text=True, timeout=60, encoding="utf-8")
        self.assertEqual(ours.returncode, theirs.returncode)
        self.assertNotEqual(ours.returncode, 0)
        self.assertIn("Ran 6 tests", ours.stderr)
        self.assertIn("FAILED (failures=1, errors=1, skipped=1)", ours.stderr)
        self.assertIn("RuntimeError: broken", ours.stderr)

    def test_a_passing_run_exits_0_and_records_passed(self):
        repo = self.repo()
        out = self.run_script(repo)
        self.assertEqual(out.returncode, 0, out.stderr)
        status = self.only_status(repo)
        self.assertEqual(status["state"], "passed")
        self.assertEqual(status["exit_code"], 0)
        self.assertEqual((status["total"], status["ran"], status["failed"], status["skipped"]), (2, 2, 0, 0))
        self.assertEqual(status["worktree"], str(repo))
        self.assertEqual(status["branch"], "trunk")
        self.assertIsInstance(status["pid"], int)
        for field in ("started", "updated", "ended"):
            self.assertIsNotNone(datetime.datetime.fromisoformat(status[field]).tzinfo, field)

    def test_a_failing_run_records_failures_and_errors_together(self):
        repo = self.repo(files={"test_y.py": FAILING})
        out = self.run_script(repo)
        self.assertEqual(out.returncode, 1)
        status = self.only_status(repo)
        self.assertEqual(status["state"], "failed")
        self.assertEqual(status["exit_code"], 1)
        self.assertEqual((status["total"], status["ran"], status["failed"], status["skipped"]), (4, 4, 2, 1))

    def test_names_run_only_what_they_name(self):
        repo = self.repo(files={"test_x.py": PASSING, "test_y.py": FAILING})
        out = self.run_script(repo, "tests.test_x")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("Ran 2 tests", out.stderr)
        self.assertEqual(self.only_status(repo)["total"], 2)

    def test_flags_alone_still_run_the_whole_suite(self):
        repo = self.repo(files={"test_x.py": PASSING, "test_y.py": FAILING})
        out = self.run_script(repo, "-v")
        self.assertIn("Ran 6 tests", out.stderr)
        self.assertIn("test_a (", out.stderr)

    def test_a_detached_head_records_an_empty_branch(self):
        repo = self.repo()
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-q", "-m", "one")
        self.git(repo, "checkout", "-q", "--detach")
        self.run_script(repo)
        self.assertEqual(self.only_status(repo)["branch"], "")

    def test_a_run_started_in_a_subfolder_names_the_worktree_root(self):
        repo = self.repo()
        self.run_script(repo / "tests", "test_x")
        self.assertEqual(self.only_status(repo)["worktree"], str(repo))

    # Where the file goes

    def linked(self):
        repo = self.repo()
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-q", "-m", "one")
        wt = self.tmp / "wt"
        self.git(repo, "worktree", "add", "-q", "-b", "side", str(wt))
        return repo, wt

    def test_a_run_in_a_linked_worktree_lands_in_the_main_clone(self):
        repo, wt = self.linked()
        out = self.run_script(wt)
        self.assertEqual(out.returncode, 0, out.stderr)
        status = self.only_status(repo)
        self.assertEqual(status["worktree"], str(wt))
        self.assertEqual(status["branch"], "side")
        self.assertFalse((wt / ".sanvio").exists())

    def test_two_runs_at_once_in_two_worktrees_write_two_files(self):
        repo, wt = self.linked()
        procs = [subprocess.Popen(self.command(), cwd=where, env=self.env,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                 for where in (repo, wt)]
        for p in procs:
            self.assertEqual(p.wait(timeout=60), 0)
        found = self.statuses(repo)
        self.assertEqual(sorted(s["worktree"] for s in found), sorted([str(repo), str(wt)]))
        self.assertTrue(all(s["state"] == "passed" for s in found))

    # While it runs

    def test_it_writes_while_one_test_runs_long_and_never_half_a_file(self):
        repo = self.repo(files={"test_x.py": SLOW.format(seconds=2)})
        proc = subprocess.Popen(self.command(heartbeat=0.1), cwd=repo, env=self.env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(proc.kill)
        folder = repo / ".sanvio" / "tests"
        beats = set()
        while proc.poll() is None:
            for path in folder.glob("*.json"):
                try:
                    text = path.read_text(encoding="utf-8")
                except FileNotFoundError:
                    continue
                except PermissionError:  # Windows, as the next status is swapped in: not readable for that moment
                    continue
                status = json.loads(text)  # a half-written file fails here
                if status["state"] == "running" and status["ran"] == 1:
                    beats.add(status["updated"])
            time.sleep(0.02)
        self.assertEqual(proc.returncode, 0)
        self.assertGreaterEqual(len(beats), 3, "updated didn't move while test_b ran")
        self.assertEqual([p.name for p in folder.iterdir() if not p.name.endswith(".json")], [])

    @unittest.skipIf(sys.platform == "win32", "Ctrl-C is a POSIX signal here")
    def test_ctrl_c_records_failed_with_exit_code_130(self):
        repo = self.repo(files={"test_x.py": SLOW.format(seconds=30)})
        started = self.tmp / "test_b-started"
        proc = subprocess.Popen(self.command(), cwd=repo, env=dict(self.env, STARTED=str(started)),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(proc.kill)
        # Once test_b is running, not once test_a is counted: in between, Ctrl-C would stop the run before
        # unittest counted test_b (#911).
        deadline = time.time() + 20
        while time.time() < deadline and not started.exists():
            time.sleep(0.05)
        if not started.exists():
            self.fail("test_b never started within 20 seconds")
        proc.send_signal(signal.SIGINT)
        self.assertEqual(proc.wait(timeout=20), 130)
        status = self.only_status(repo)
        # unittest ends the test Ctrl-C stopped before the interrupt leaves it, so it counts.
        self.assertEqual((status["state"], status["exit_code"], status["ran"]), ("failed", 130, 2))

    # When it can't keep the file

    def test_an_unwritable_folder_still_runs_the_tests_and_says_so_once(self):
        repo = self.repo(files={"test_y.py": FAILING})
        (repo / ".sanvio").write_text("a file where the folder would go", encoding="utf-8")
        out = self.run_script(repo)
        self.assertEqual(out.returncode, 1)
        self.assertIn("Ran 4 tests", out.stderr)
        self.assertEqual(out.stderr.count("run_tests: can't keep a status file"), 1, out.stderr)

    def test_outside_a_git_repo_it_runs_the_tests_and_says_so(self):
        plain = self.tmp / "plain"
        (plain / "tests").mkdir(parents=True)
        (plain / "tests" / "test_x.py").write_text(PASSING, encoding="utf-8")
        out = self.run_script(plain)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("Ran 2 tests", out.stderr)
        self.assertIn("run_tests: can't keep a status file (this isn't a git repo)", out.stderr)
        self.assertFalse((plain / ".sanvio").exists())

    # Keeping

    def test_a_start_removes_status_files_over_30_days_old_and_nothing_else(self):
        repo = self.repo()
        folder = repo / ".sanvio" / "tests"
        folder.mkdir(parents=True)
        utc = datetime.timezone.utc
        old = (datetime.datetime.now(utc) - datetime.timedelta(days=31)).isoformat()
        recent = (datetime.datetime.now(utc) - datetime.timedelta(days=29)).isoformat()
        (folder / "old.json").write_text(json.dumps({"updated": old}), encoding="utf-8")
        (folder / "recent.json").write_text(json.dumps({"updated": recent}), encoding="utf-8")
        (folder / "broken.json").write_text("{not json", encoding="utf-8")
        (folder / "nofield.json").write_text("{}", encoding="utf-8")
        (folder / "notes.txt").write_text(old, encoding="utf-8")
        self.run_script(repo)
        left = sorted(p.name for p in folder.iterdir())
        self.assertNotIn("old.json", left)
        for name in ("recent.json", "broken.json", "nofield.json", "notes.txt"):
            self.assertIn(name, left)
        self.assertEqual(len(left), 5)

    def test_a_repo_with_its_own_names_module_imports_its_own(self):
        repo = self.repo(files={"test_x.py": "import unittest\nimport names\n\n\n"
                                              "class T(unittest.TestCase):\n"
                                              "    def test_a(self):\n"
                                              "        self.assertEqual(names.WHO, 'project')\n"})
        (repo / "names.py").write_text("WHO = 'project'\n", encoding="utf-8")
        result = self.run_script(repo)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_hold_keeps_every_status_file(self):
        repo = self.repo()
        folder = repo / ".sanvio" / "tests"
        folder.mkdir(parents=True)
        old = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=31)).isoformat()
        (folder / "old.json").write_text(json.dumps({"updated": old}), encoding="utf-8")
        self.run_script(repo, env=dict(self.env, SANVIO_HOLD="on"))
        self.assertIn("old.json", [p.name for p in folder.iterdir()])


if __name__ == "__main__":
    unittest.main()
