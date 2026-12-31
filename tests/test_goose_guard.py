"""Run with: python3 -m unittest discover -s tests"""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
HOOKS = ROOT / ".claude" / "hooks"
sys.path.insert(0, str(HOOKS))
sys.path.insert(0, str(ROOT / "scripts"))
import loop  # noqa: E402 (the import needs scripts/ on the path first)
import goose_guard  # noqa: E402 (the import needs .claude/hooks/ on the path first)

# A folder no repo holds, as in test_kiro_guard.py: the suite may run inside a loop worktree marked unattended.
NO_REPO = os.path.realpath(tempfile.mkdtemp(prefix="goose-guard-no-repo-"))
# The shell a build gets, as Loop.goose_env() passes it: reading, git rm, and the test command where the build runs it.
SHELL = list(loop.GOOSE_READ_SHELL) + loop.kiro_shell_patterns("python3 -m unittest discover -s tests")


def event(tool, cwd=NO_REPO, **tool_input):
    """What Goose hands a PreToolUse hook for one call, in the shape Goose 1.63.0 sent on 2026-12-12."""
    return {"event": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "working_dir": cwd,
            "matcher_context": tool, "tool_call_id": "call_1", "session_id": "s"}


def answer(stdout):
    """(the decision, its reason) from the guard's stdout."""
    decision = json.loads(stdout)
    return decision["decision"], decision.get("reason")


class Shapes(unittest.TestCase):
    """Each Goose tool becomes the Claude Code call guard.py checks, in the session's working_dir."""

    def test_write_edit_shell_and_tree(self):
        call = goose_guard.as_claude(event("write", path="a.txt", content="hi"))
        self.assertEqual((call["tool_name"], call["tool_input"], call["cwd"]),
                         ("Write", {"file_path": "a.txt", "content": "hi"}, NO_REPO))
        call = goose_guard.as_claude(event("edit", path="/repo/a.txt", before="a", after="b"))
        self.assertEqual((call["tool_name"], call["tool_input"]),
                         ("Edit", {"file_path": "/repo/a.txt", "old_string": "a", "new_string": "b"}))
        call = goose_guard.as_claude(event("shell", command="cat a.txt"))
        self.assertEqual((call["tool_name"], call["tool_input"]), ("Bash", {"command": "cat a.txt"}))
        call = goose_guard.as_claude(event("tree", path="src"))
        self.assertEqual((call["tool_name"], call["tool_input"]), ("Glob", {"path": "src", "pattern": "**"}))
        call = goose_guard.as_claude(event("tree"))
        self.assertEqual(call["tool_input"], {"path": NO_REPO, "pattern": "**"})

    def test_a_call_it_cant_read_is_refused(self):
        for broken in (event("write", content="x"), event("shell"), event("edit", before="a"),
                       event("write", path=""), {"tool_name": "write"}, {"tool_input": {"path": "a"}},
                       dict(event("write", path="a"), tool_input="a"),
                       # No working_dir, or a relative one: a relative path would resolve against the guard's own
                       # folder, which is where Goose runs it.
                       dict(event("write", path="a"), working_dir=None), dict(event("write", path="a"), working_dir="x")):
            with self.assertRaises(ValueError):
                goose_guard.as_claude(broken)


class Verdicts(unittest.TestCase):
    def refused(self, goose_event):
        return goose_guard.verdict(goose_event, shell=SHELL)[0]

    def test_credential_files_are_refused(self):
        for refused in (event("shell", command="cat .env"), event("shell", command="head -n 3 .env.local"),
                        event("write", path="/repo/server.key", content=""),
                        event("edit", path=".env", before="a", after="b")):
            self.assertTrue(self.refused(refused), refused)

    def test_ordinary_work_goes_through(self):
        for allowed in (event("shell", command="cat README.md"), event("shell", command="head -n 20 src/a.py"),
                        event("shell", command="sed -n 1,40p src/a.py"), event("shell", command="ls -la src"),
                        event("shell", command="grep -n 'def main' src/a.py"), event("shell", command="wc -l a b"),
                        event("shell", command="cat .env.example"), event("write", path="sub/deep/b.txt", content=""),
                        event("edit", path="b.txt", before="hi", after="yo"), event("tree"),
                        event("shell", command="git rm stray.py"),
                        event("shell", command="python3 -m unittest discover -s tests")):
            self.assertFalse(self.refused(allowed), allowed)

    def test_a_shell_command_must_be_a_read_git_rm_or_the_tests_whole(self):
        for command in ("curl -sI https://example.com", "rm stray.py", "git push", "git status --short",
                        "cat README.md | head -3", "cat a; curl x", "cat $(echo a)", "cat `id`", "cat *.py",
                        "cat ~/notes.txt", "cat a > b", "grep -rn x .", "grep -R x src", "grep -d recurse x .",
                        "grep --include=x y z", "grep '-r' x .", "sed -n 1p a; rm b", "sed -i s/a/b/ a",
                        "git rm $(curl x)", "git rm a && curl x", "python3 -m unittest discover -s tests | sh"):
            with self.subTest(command=command):
                refused, why = goose_guard.verdict(event("shell", command=command), shell=SHELL)
                self.assertTrue(refused)
        refused, why = goose_guard.verdict(event("shell", command="curl x"), shell=SHELL)
        self.assertIn("isn't a command the loop lets a Goose build run", why)
        # With no patterns, no shell call runs.
        self.assertTrue(goose_guard.verdict(event("shell", command="cat a"))[0])

    def test_a_tool_the_loops_build_doesnt_have_is_refused(self):
        for tool in ("load_skill", "read_image", "summon", "code_execution", "Read", "fetch"):
            refused, why = goose_guard.verdict(event(tool, path="/repo/a.txt"))
            self.assertTrue(refused, tool)
            self.assertIn(tool, why)

    def test_writes_to_where_goose_finds_plugins_and_settings_are_refused(self):
        # Drive and all: on Windows a path from / with no drive lands on whichever drive is current.
        elsewhere = os.path.abspath(os.path.join(os.sep, "elsewhere", "home"))
        with mock.patch.dict(os.environ, {"GOOSE_PATH_ROOT": elsewhere}):
            for refused in (event("write", path=".agents/plugins/x/hooks/hooks.json", content="{}"),
                            event("write", path="/repo/.config/goose/settings.json", content="{}"),
                            event("edit", path="/repo/.config/goose/settings.local.json", before="a", after="b"),
                            event("write", path=os.path.join(elsewhere, "config", "config.yaml"), content=""),
                            # The Mac's disk takes any case for the same folder.
                            event("write", path="/repo/.Agents/plugins/x.json", content="")):
                refused_, why = goose_guard.verdict(refused, shell=SHELL)
                self.assertTrue(refused_, refused)
                self.assertIn("Goose finds a session's plugins and hooks", why)
            for command in ("git rm .agents/plugins/x", "git rm .config/goose/settings.json",
                            "cat $GOOSE_PATH_ROOT/x"):
                refused_, why = goose_guard.verdict(event("shell", command=command), shell=SHELL)
                self.assertTrue(refused_, command)
        # The rest of .config is ordinary work.
        self.assertFalse(self.refused(event("write", path="/repo/.config/app.toml", content="")))

    def test_a_call_guard_py_would_ask_about_or_change_is_refused(self):
        with mock.patch.object(goose_guard.guard, "decide", return_value=("ask", "a person says yes")):
            self.assertEqual(goose_guard.verdict(event("write", path="a.txt", content="")),
                             (True, "a person says yes"))
        with mock.patch.object(goose_guard.guard, "decide", return_value=("update", {})):
            self.assertEqual(goose_guard.verdict(event("write", path="a.txt", content="")),
                             (True, goose_guard.guard.HEADLESS_UNCHECKED))
        with mock.patch.object(goose_guard.guard, "decide", return_value=("allow", "on the list")):
            self.assertEqual(goose_guard.verdict(event("write", path="a.txt", content="")), (False, ""))


class Held(unittest.TestCase):
    """With the loop's --confine folders, a Goose build stays in its worktree, as a caller's claude build does."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = os.path.realpath(self.tmp.name)
        self.tree, self.git = os.path.join(base, "tree"), os.path.join(base, "clone", ".git")
        for folder in (self.tree, self.git):
            os.makedirs(folder)
        self.held = [self.tree, self.git]

    def refused(self, goose_event):
        return goose_guard.verdict(dict(goose_event, working_dir=self.tree), self.held, SHELL)[0]

    def test_inside_the_worktree_goes_through(self):
        for allowed in (event("shell", command="cat a.py"), event("shell", command="head -n 3 src/a.py"),
                        event("write", path="sub/b.py", content=""),
                        event("write", path=os.path.join(self.tree, "b.py"), content=""),
                        event("edit", path="b.py", before="a", after="b"), event("tree"), event("tree", path="src"),
                        event("shell", command="git rm a.py"), event("shell", command="ls")):
            self.assertFalse(self.refused(allowed), allowed)

    def test_outside_the_worktree_is_refused(self):
        home = os.path.expanduser("~")
        for refused in (event("write", path=os.path.join(home, ".zshrc"), content=""),
                        event("edit", path="../x.txt", before="a", after="b"),
                        event("write", path=os.path.join(self.git, "hooks", "pre-commit"), content=""),
                        event("shell", command="cat ../x"), event("shell", command="cat /etc/hosts"),
                        event("shell", command="ls {}".format(home)), event("tree", path=home),
                        event("shell", command="git rm {}".format(os.path.join(home, "notes.txt")))):
            self.assertTrue(self.refused(refused), refused)

    def test_the_guard_reads_its_folders_and_shell_from_its_command_line(self):
        def run(*args, call=None):
            call = call or event("write", path=os.path.expanduser("~/notes.txt"), content="")
            done = subprocess.run([sys.executable, str(HOOKS / "goose_guard.py"), *args], capture_output=True,
                                  text=True, cwd=NO_REPO, timeout=30,
                                  input=json.dumps(dict(call, working_dir=self.tree)), encoding="utf-8")
            self.assertEqual(done.returncode, 0)
            return answer(done.stdout)
        self.assertEqual(run("--confine", self.tree, "--confine", self.git)[0], "block")
        self.assertEqual(run()[0], "allow")  # by hand, with no folders, nothing is held
        cat = event("shell", command="cat a.py")
        self.assertEqual(run("--confine", self.tree, call=cat)[0], "block")  # no --shell: no shell
        self.assertEqual(run("--confine", self.tree, "--shell", SHELL[0], call=cat)[0], "allow")
        for broken in (["--confine"], ["--shell"], ["--shell", "("], ["--other", "x"]):
            decision, why = run(*broken)
            self.assertEqual(decision, "block", broken)
            self.assertIn("couldn't read this", why)

    def test_protect_refuses_a_write_to_a_protected_path(self):
        # What scripts/loop.py names for a metric-mode try (SPEC-019 SEC-002): bench/ a folder, size.py a file.
        for name in ("bench", "bench2", "src"):
            os.mkdir(os.path.join(self.tree, name))
        protect = [os.path.join(self.tree, "bench"), os.path.join(self.tree, "size.py")]

        def write(path):
            return event("write", path=path, content="")

        def edit(path):
            return event("edit", path=path, before="a", after="b")

        def verdict(call, **protected):
            return goose_guard.verdict(dict(call, working_dir=self.tree), self.held, SHELL, **protected)

        paths = ["size.py", os.path.join(self.tree, "size.py"), "SIZE.py", "bench/run.py", "bench/new/case.py",
                 "Bench/new.py", "src/../bench/run.py"]
        if os.name != "nt":  # making a link there needs a right a test may not have
            os.symlink(protect[0], os.path.join(self.tree, "src", "way-in"))
            paths.append("src/way-in/run.py")
        for call in (write, edit):
            for path in paths:
                with self.subTest(call=call.__name__, path=path):
                    refused, why = verdict(call(path), protect=protect)
                    self.assertTrue(refused)
                    self.assertIn("protected", why)
                    self.assertFalse(verdict(call(path))[0])  # as before, with no --protect
            for path in ("bench2/run.py", "src/app.py", "src/bench/run.py"):
                self.assertFalse(verdict(call(path), protect=protect)[0], path)
        self.assertFalse(verdict(event("shell", command="cat bench/run.py"), protect=protect)[0])

        def run(args, path):  # from another folder than the worktree, as Goose runs its hook
            done = subprocess.run([sys.executable, str(HOOKS / "goose_guard.py"), *args], capture_output=True,
                                  text=True, cwd=NO_REPO, timeout=30,
                                  input=json.dumps(dict(write(path), working_dir=self.tree)), encoding="utf-8")
            self.assertEqual(done.returncode, 0)
            decision, why = answer(done.stdout)
            return decision == "block", why

        flags = ["--confine", self.tree, "--protect", protect[0], "--protect", protect[1]]
        for path in ("bench/run.py", "size.py"):
            refused, why = run(flags, path)
            self.assertTrue(refused)
            self.assertIn("protected", why)
        self.assertFalse(run(flags, "src/app.py")[0])
        for broken in (["--protect"], ["--protect", " "]):
            refused, why = run(flags + broken, "src/app.py")
            self.assertTrue(refused)
            self.assertIn("couldn't read this", why)


class Main(unittest.TestCase):
    """The guard as Goose runs it: one line of JSON on stdout and exit 0, always. Goose takes empty output from a hook
    that exited 0 as an allow, so an answer is always printed, and anything it can't read is a block."""

    def run_guard(self, stdin):
        return subprocess.run([sys.executable, str(HOOKS / "goose_guard.py")], input=stdin, capture_output=True,
                              text=True, cwd=NO_REPO, timeout=30, encoding="utf-8")

    def test_a_refusal_is_a_block_with_its_reason(self):
        done = self.run_guard(json.dumps(event("write", path=".env", content="")))
        self.assertEqual(done.returncode, 0)
        decision, why = answer(done.stdout)
        self.assertEqual(decision, "block")
        self.assertIn("credential", why)
        self.assertEqual(done.stdout.count("\n"), 1)

    def test_an_allowed_call_is_an_explicit_allow(self):
        done = self.run_guard(json.dumps(event("write", path="a.txt", content="")))
        self.assertEqual((done.returncode, answer(done.stdout), done.stderr), (0, ("allow", None), ""))

    def test_input_it_cant_parse_or_a_bug_is_a_block(self):
        for stdin in ("not json", "[]", "", json.dumps(event("write"))):
            done = self.run_guard(stdin)
            decision, why = answer(done.stdout)
            self.assertEqual(decision, "block", stdin)
            self.assertIn("couldn't read this", why)
        with mock.patch.object(goose_guard, "verdict", side_effect=RuntimeError("a bug")), \
                mock.patch.object(sys, "argv", ["goose_guard.py"]), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event("write", path="a", content="")))), \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(goose_guard.main(), 0)
        self.assertEqual(answer(out.getvalue())[0], "block")

    def test_nothing_but_the_answer_reaches_stdout(self):
        def noisy(*args, **kwargs):
            print("a stray line")
            return False, ""
        with mock.patch.object(goose_guard, "verdict", side_effect=noisy), \
                mock.patch.object(sys, "argv", ["goose_guard.py"]), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event("write", path="a", content="")))), \
                redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            goose_guard.main()
        self.assertEqual(answer(out.getvalue()), ("allow", None))
        self.assertEqual(err.getvalue(), "a stray line\n")

    def test_a_guard_py_that_wont_load_refuses_every_call(self):
        with mock.patch.object(goose_guard, "guard", None), \
                mock.patch.object(sys, "argv", ["goose_guard.py"]), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event("write", path="a", content="")))), \
                redirect_stdout(io.StringIO()) as out:
            goose_guard.main()
        self.assertEqual(answer(out.getvalue())[0], "block")

    def test_a_check_past_its_deadline_is_a_block(self):
        stdin = json.dumps(event("write", path="a", content=""))
        code = ("import sys, time; sys.argv = ['goose_guard.py']; sys.path.insert(0, {!r}); import goose_guard; "
                "goose_guard.DEADLINE = 1; goose_guard.verdict = lambda *a: time.sleep(10); "
                "sys.exit(goose_guard.main())").format(str(HOOKS))
        done = subprocess.run([sys.executable, "-c", code], input=stdin, capture_output=True, text=True, cwd=NO_REPO,
                              timeout=30, encoding="utf-8")
        self.assertEqual(done.returncode, 0)
        self.assertEqual(answer(done.stdout), ("block", goose_guard.TOO_SLOW))


    def test_with_no_sigalrm_as_on_windows_the_deadline_still_holds(self):
        stdin = json.dumps(event("write", path="a.txt", content=""))
        code = ("import signal, sys, time; sys.argv = ['goose_guard.py']; sys.path.insert(0, {!r}); import goose_guard; "
                "signal.__dict__.pop('SIGALRM', None); goose_guard.DEADLINE = 1; goose_guard.verdict = lambda *a: time.sleep(10); "
                "sys.exit(goose_guard.main())").format(str(HOOKS))
        done = subprocess.run([sys.executable, "-c", code], input=stdin, capture_output=True, text=True, cwd=NO_REPO,
                              timeout=30, encoding="utf-8")
        self.assertEqual(done.returncode, 0)
        self.assertEqual(answer(done.stdout), ("block", goose_guard.TOO_SLOW))

    def test_with_no_sigalrm_an_allowed_call_is_answered_once_and_the_timer_cancelled(self):
        stdin = json.dumps(event("write", path="a.txt", content=""))
        code = ("import signal, sys, time; sys.argv = ['goose_guard.py']; sys.path.insert(0, {!r}); import goose_guard; "
                "signal.__dict__.pop('SIGALRM', None); goose_guard.DEADLINE = 1; code = goose_guard.main(); time.sleep(2); sys.exit(code)"
                ).format(str(HOOKS))
        done = subprocess.run([sys.executable, "-c", code], input=stdin, capture_output=True, text=True, cwd=NO_REPO,
                              timeout=30, encoding="utf-8")
        self.assertEqual((done.returncode, answer(done.stdout)), (0, ("allow", None)))
        self.assertEqual(done.stdout.count("\n"), 1)

if __name__ == "__main__":
    unittest.main()
