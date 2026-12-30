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
import copilot_guard  # noqa: E402 (the import needs .claude/hooks/ on the path first)

# A folder no repo holds, as in test_kiro_guard.py: the suite may run inside a loop worktree marked unattended.
NO_REPO = tempfile.mkdtemp(prefix="copilot-guard-no-repo-")
# The shell a build gets, as Loop.copilot_env() passes it: mkdir -p, git rm, and the test command where the build
# runs it.
SHELL = [loop.COPILOT_MKDIR] + loop.kiro_shell_patterns("python3 -m unittest discover -s tests")


def event(tool, cwd=NO_REPO, **tool_input):
    """What Copilot hands a PreToolUse hook for one call, in the shape Copilot CLI 1.0.125 sent on 2026-12-12: Claude
    Code's tool names, and Copilot's own input."""
    return {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "cwd": cwd,
            "session_id": "s", "tool_use_id": "call_1"}


def answer(stdout):
    """(the decision, its reason) from the guard's stdout."""
    decision = json.loads(stdout)["hookSpecificOutput"]
    return decision["permissionDecision"], decision.get("permissionDecisionReason")


class Shapes(unittest.TestCase):
    """Each Copilot tool becomes the Claude Code call guard.py checks."""

    def test_view_create_and_edit_are_read_write_and_edit(self):
        call = copilot_guard.as_claude(event("Read", path="/repo/a.txt"))
        self.assertEqual((call["tool_name"], call["tool_input"]), ("Read", {"file_path": "/repo/a.txt"}))
        call = copilot_guard.as_claude(event("Write", path="/repo/a.txt", file_text="hi"))
        self.assertEqual((call["tool_name"], call["tool_input"]), ("Write", {"file_path": "/repo/a.txt",
                                                                            "content": "hi"}))
        call = copilot_guard.as_claude(event("Edit", path="/repo/a.txt", old_str="a", new_str="b"))
        self.assertEqual((call["tool_name"], call["tool_input"]),
                         ("Edit", {"file_path": "/repo/a.txt", "old_string": "a", "new_string": "b"}))

    def test_bash_grep_and_glob_keep_what_guard_py_checks(self):
        call = copilot_guard.as_claude(event("Bash", command="git rm a.txt", description="x"))
        self.assertEqual((call["tool_name"], call["tool_input"]), ("Bash", {"command": "git rm a.txt"}))
        call = copilot_guard.as_claude(event("Grep", pattern="x =", path="/repo", glob="*.py", output_mode="content"))
        self.assertEqual((call["tool_name"], call["tool_input"]), ("Grep", {"pattern": "x =", "path": "/repo",
                                                                           "glob": "*.py"}))
        call = copilot_guard.as_claude(event("Glob", pattern="*.md"))
        self.assertEqual((call["tool_name"], call["tool_input"]), ("Glob", {"pattern": "*.md"}))

    def test_a_call_it_cant_read_is_refused(self):
        for broken in (event("Read"), event("Write", file_text="x"), event("Bash"), event("Grep", path="/repo"),
                       event("Read", path=""), {"tool_name": "Read"}, {"tool_input": {"path": "a"}},
                       dict(event("Read", path="a"), tool_input="a")):
            with self.assertRaises(ValueError):
                copilot_guard.as_claude(broken)


class Verdicts(unittest.TestCase):
    def refused(self, copilot_event):
        return copilot_guard.verdict(copilot_event, shell=SHELL)[0]

    def test_credential_files_are_refused(self):
        for refused in (event("Read", path="/repo/.env"), event("Read", path=".env.local"),
                        event("Write", path="/repo/server.key", file_text=""),
                        event("Grep", pattern="KEY", path="/repo", glob=".env*")):
            self.assertTrue(self.refused(refused), refused)

    def test_ordinary_work_goes_through(self):
        for allowed in (event("Read", path="/repo/a.txt"), event("Write", path="/repo/b.txt", file_text="hi"),
                        event("Edit", path="/repo/b.txt", old_str="hi", new_str="yo"),
                        event("Grep", pattern="x", path="/repo", glob="*.py"), event("Glob", pattern="*.txt"),
                        event("Read", path="/repo/.env.example"), event("Bash", command="git rm stray.py"),
                        event("Bash", command="mkdir -p src/new"),
                        event("Bash", command="python3 -m unittest discover -s tests"),
                        event("Bash", command="python3 -m unittest discover -s tests -v")):
            self.assertFalse(self.refused(allowed), allowed)

    def test_a_shell_command_must_be_mkdir_git_rm_or_the_tests_whole(self):
        for command in ("curl -sI https://example.com", "ls", "rm stray.py", "git push", "git status --short",
                        "git rm $(curl x)", "git rm `id`", "git rm a && curl x", "git rm a; rm -rf .",
                        "git rm -q a 2>&1", "mkdir -p a && curl x", "mkdir x",
                        "python3 -m unittest discover -s tests | sh"):
            with self.subTest(command=command):
                refused, why = copilot_guard.verdict(event("Bash", command=command), shell=SHELL)
                self.assertTrue(refused)
                self.assertIn("isn't a command the loop lets a Copilot build run", why)
        # With no patterns, no shell call runs.
        self.assertTrue(copilot_guard.verdict(event("Bash", command="git rm a"))[0])

    def test_a_tool_the_loops_build_doesnt_have_is_refused(self):
        for tool in ("read_bash", "write_bash", "web_fetch", "task", "WebFetch", "github-mcp-server-get_me", "view"):
            refused, why = copilot_guard.verdict(event(tool, path="/repo/a.txt"))
            self.assertTrue(refused, tool)
            self.assertIn(tool, why)

    def test_writes_to_where_copilot_finds_hooks_and_settings_are_refused(self):
        home = os.path.expanduser("~")
        # Drive and all: on Windows a path from / with no drive lands on whichever drive is current.
        elsewhere = os.path.abspath(os.path.join(os.sep, "elsewhere", "home"))
        with mock.patch.dict(os.environ, {"COPILOT_HOME": elsewhere}):
            for refused in (event("Write", path="/repo/.github/hooks/x.json", file_text="{}"),
                            event("Write", path=".github/copilot/settings.json", file_text="{}"),
                            event("Edit", path="/repo/.claude/settings.json", old_str="a", new_str="b"),
                            event("Write", path="/repo/.claude/settings.local.json", file_text="{}"),
                            event("Write", path=os.path.join(home, ".copilot", "hooks", "x.json"), file_text=""),
                            event("Write", path=os.path.join(elsewhere, "hooks", "guard.json"), file_text=""),
                            # The Mac's disk takes any case for the same folder.
                            event("Write", path="/repo/.GitHub/Hooks/x.json", file_text="")):
                refused_, why = copilot_guard.verdict(refused, shell=SHELL)
                self.assertTrue(refused_, refused)
                self.assertIn("Copilot finds a session's hooks and settings", why)
            for command in ("git rm .github/hooks/x.json", "mkdir -p .github/hooks", "git rm .claude/settings.json"):
                refused_, why = copilot_guard.verdict(event("Bash", command=command), shell=SHELL)
                self.assertTrue(refused_, command)
                self.assertIn("Copilot finds", why)
        # The rest of .github is ordinary work.
        self.assertFalse(self.refused(event("Write", path="/repo/.github/ISSUE_TEMPLATE/bug.md", file_text="")))

    def test_a_call_guard_py_would_ask_about_or_change_is_refused(self):
        with mock.patch.object(copilot_guard.guard, "decide", return_value=("ask", "a person says yes")):
            self.assertEqual(copilot_guard.verdict(event("Read", path="/repo/a.txt")), (True, "a person says yes"))
        with mock.patch.object(copilot_guard.guard, "decide", return_value=("update", {})):
            self.assertEqual(copilot_guard.verdict(event("Read", path="/repo/a.txt")),
                             (True, copilot_guard.guard.HEADLESS_UNCHECKED))
        with mock.patch.object(copilot_guard.guard, "decide", return_value=("allow", "on the list")):
            self.assertEqual(copilot_guard.verdict(event("Read", path="/repo/a.txt")), (False, ""))


class Held(unittest.TestCase):
    """With the loop's --confine folders, a Copilot build stays in its worktree, as a caller's claude build does."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = os.path.realpath(self.tmp.name)
        self.tree, self.git = os.path.join(base, "tree"), os.path.join(base, "clone", ".git")
        for folder in (self.tree, self.git):
            os.makedirs(folder)
        self.held = [self.tree, self.git]

    def refused(self, copilot_event):
        return copilot_guard.verdict(dict(copilot_event, cwd=self.tree), self.held, SHELL)[0]

    def test_inside_the_worktree_goes_through(self):
        for allowed in (event("Read", path=os.path.join(self.tree, "a.py")), event("Read", path="a.py"),
                        event("Write", path=os.path.join(self.tree, "b.py"), file_text=""),
                        event("Grep", pattern="x", path=self.tree), event("Glob", pattern="*.py", path=self.tree),
                        event("Bash", command="git rm a.py"), event("Bash", command="mkdir -p sub/dir")):
            self.assertFalse(self.refused(allowed), allowed)

    def test_outside_the_worktree_is_refused(self):
        home = os.path.expanduser("~")
        for refused in (event("Write", path=os.path.join(home, ".zshrc"), file_text=""),
                        event("Edit", path="../x.txt", old_str="a", new_str="b"),
                        event("Write", path=os.path.join(self.git, "hooks", "pre-commit"), file_text=""),
                        event("Read", path=os.path.join(home, "notes.txt")), event("Read", path="/etc/hosts"),
                        event("Grep", pattern="token", path=home), event("Glob", pattern="*", path=home),
                        event("Bash", command="git rm {}".format(os.path.join(home, "notes.txt"))),
                        event("Bash", command="mkdir -p {}".format(os.path.join(home, "x")))):
            self.assertTrue(self.refused(refused), refused)

    def test_the_guard_reads_its_folders_and_shell_from_its_command_line(self):
        def run(*args, call=None):
            call = call or event("Read", path=os.path.expanduser("~/notes.txt"))
            done = subprocess.run([sys.executable, str(HOOKS / "copilot_guard.py"), *args], capture_output=True,
                                  text=True, cwd=NO_REPO, timeout=30, input=json.dumps(dict(call, cwd=self.tree)), encoding="utf-8")
            self.assertEqual(done.returncode, 0)
            return answer(done.stdout)
        self.assertEqual(run("--confine", self.tree, "--confine", self.git)[0], "deny")
        self.assertEqual(run()[0], "allow")  # by hand, with no folders, nothing is held
        rm = event("Bash", command="git rm a.py")
        self.assertEqual(run("--confine", self.tree, call=rm)[0], "deny")  # no --shell: no shell
        self.assertEqual(run("--confine", self.tree, "--shell", SHELL[1], call=rm)[0], "allow")
        for broken in (["--confine"], ["--shell"], ["--shell", "("], ["--other", "x"]):
            decision, why = run(*broken)
            self.assertEqual(decision, "deny", broken)
            self.assertIn("couldn't read this", why)

    def test_protect_refuses_a_write_to_a_protected_path(self):
        # What scripts/loop.py names for a metric-mode try (SPEC-019 SEC-002): bench/ a folder, size.py a file.
        for name in ("bench", "bench2", "src"):
            os.mkdir(os.path.join(self.tree, name))
        protect = [os.path.join(self.tree, "bench"), os.path.join(self.tree, "size.py")]

        def write(path):
            return event("Write", path=path, file_text="")

        def edit(path):
            return event("Edit", path=path, old_str="a", new_str="b")

        def verdict(call, **protected):
            return copilot_guard.verdict(dict(call, cwd=self.tree), self.held, SHELL, **protected)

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
        self.assertFalse(verdict(event("Read", path="bench/run.py"), protect=protect)[0])

        def run(args, path):
            done = subprocess.run([sys.executable, str(HOOKS / "copilot_guard.py"), *args], capture_output=True,
                                  text=True, cwd=NO_REPO, timeout=30,
                                  input=json.dumps(dict(write(path), cwd=self.tree)), encoding="utf-8")
            self.assertEqual(done.returncode, 0)
            decision, why = answer(done.stdout)
            return decision == "deny", why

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
    """The guard as Copilot runs it: one line of JSON on stdout and exit 0, a deny carrying its reason, so the agent
    sees why; anything it can't read is a deny."""

    def run_guard(self, stdin):
        return subprocess.run([sys.executable, str(HOOKS / "copilot_guard.py")], input=stdin, capture_output=True,
                              text=True, cwd=NO_REPO, timeout=30, encoding="utf-8")

    def test_a_refusal_is_a_deny_with_its_reason(self):
        done = self.run_guard(json.dumps(event("Read", path="/repo/.env")))
        self.assertEqual(done.returncode, 0)
        decision, why = answer(done.stdout)
        self.assertEqual(decision, "deny")
        self.assertIn("credential", why)
        self.assertEqual(done.stdout.count("\n"), 1)

    def test_an_allowed_call_is_an_allow(self):
        done = self.run_guard(json.dumps(event("Read", path="/repo/a.txt")))
        self.assertEqual((done.returncode, answer(done.stdout), done.stderr), (0, ("allow", None), ""))

    def test_input_it_cant_parse_or_a_bug_is_a_deny(self):
        for stdin in ("not json", "[]", "", json.dumps(event("Read"))):
            done = self.run_guard(stdin)
            decision, why = answer(done.stdout)
            self.assertEqual(decision, "deny", stdin)
            self.assertIn("couldn't read this", why)
        with mock.patch.object(copilot_guard, "verdict", side_effect=RuntimeError("a bug")), \
                mock.patch.object(sys, "argv", ["copilot_guard.py"]), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event("Read", path="/repo/a.txt")))), \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(copilot_guard.main(), 0)
        self.assertEqual(answer(out.getvalue())[0], "deny")
        self.assertIn("couldn't read this Read call", answer(out.getvalue())[1])

    def test_nothing_but_the_answer_reaches_stdout(self):
        # Copilot takes stdout that isn't one JSON answer as no answer, and lets the call fall through, so anything
        # else printed while checking goes to stderr.
        def noisy(*args, **kwargs):
            print("a stray line")
            return False, ""
        with mock.patch.object(copilot_guard, "verdict", side_effect=noisy), \
                mock.patch.object(sys, "argv", ["copilot_guard.py"]), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event("Read", path="/repo/a.txt")))), \
                redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            copilot_guard.main()
        self.assertEqual(answer(out.getvalue()), ("allow", None))
        self.assertEqual(err.getvalue(), "a stray line\n")

    def test_a_guard_py_that_wont_load_refuses_every_call(self):
        with mock.patch.object(copilot_guard, "guard", None), \
                mock.patch.object(sys, "argv", ["copilot_guard.py"]), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event("Read", path="/repo/a.txt")))), \
                redirect_stdout(io.StringIO()) as out:
            copilot_guard.main()
        self.assertEqual(answer(out.getvalue())[0], "deny")

    def test_a_check_past_its_deadline_is_a_deny(self):
        stdin = json.dumps(event("Read", path="/repo/a.txt"))
        code = ("import sys, time; sys.argv = ['copilot_guard.py']; sys.path.insert(0, {!r}); import copilot_guard; "
                "copilot_guard.DEADLINE = 1; copilot_guard.verdict = lambda *a: time.sleep(10); "
                "sys.exit(copilot_guard.main())").format(str(HOOKS))
        done = subprocess.run([sys.executable, "-c", code], input=stdin, capture_output=True, text=True, cwd=NO_REPO,
                              timeout=30, encoding="utf-8")
        self.assertEqual(done.returncode, 0)
        self.assertEqual(answer(done.stdout), ("deny", copilot_guard.TOO_SLOW))


    def test_with_no_sigalrm_as_on_windows_the_deadline_still_holds(self):
        stdin = json.dumps(event("Read", path="/repo/a.txt"))
        code = ("import signal, sys, time; sys.argv = ['copilot_guard.py']; sys.path.insert(0, {!r}); import copilot_guard; "
                "signal.__dict__.pop('SIGALRM', None); copilot_guard.DEADLINE = 1; copilot_guard.verdict = lambda *a: time.sleep(10); "
                "sys.exit(copilot_guard.main())").format(str(HOOKS))
        done = subprocess.run([sys.executable, "-c", code], input=stdin, capture_output=True, text=True, cwd=NO_REPO,
                              timeout=30, encoding="utf-8")
        self.assertEqual(done.returncode, 0)
        self.assertEqual(answer(done.stdout), ("deny", copilot_guard.TOO_SLOW))

    def test_with_no_sigalrm_an_allowed_call_is_answered_once_and_the_timer_cancelled(self):
        stdin = json.dumps(event("Read", path="/repo/a.txt"))
        code = ("import signal, sys, time; sys.argv = ['copilot_guard.py']; sys.path.insert(0, {!r}); import copilot_guard; "
                "signal.__dict__.pop('SIGALRM', None); copilot_guard.DEADLINE = 1; code = copilot_guard.main(); time.sleep(2); sys.exit(code)"
                ).format(str(HOOKS))
        done = subprocess.run([sys.executable, "-c", code], input=stdin, capture_output=True, text=True, cwd=NO_REPO,
                              timeout=30, encoding="utf-8")
        self.assertEqual((done.returncode, answer(done.stdout)), (0, ("allow", None)))
        self.assertEqual(done.stdout.count("\n"), 1)

if __name__ == "__main__":
    unittest.main()
