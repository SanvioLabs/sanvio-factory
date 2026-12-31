"""Run with: python3 -m unittest discover -s tests"""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
HOOKS = ROOT / ".claude" / "hooks"
sys.path.insert(0, str(HOOKS))
import kiro_guard  # noqa: E402 (the import needs .claude/hooks/ on the path first)

# A folder no repo holds, as in test_agent_hooks.py: the suite may run inside a loop worktree marked unattended.
NO_REPO = tempfile.mkdtemp(prefix="kiro-guard-no-repo-")


def event(tool, cwd=NO_REPO, **tool_input):
    """A preToolUse event in the shape kiro-cli 3.1.0 sends, as captured from live sessions on 2026-12-03."""
    return {"hook_event_name": "preToolUse", "cwd": cwd, "session_id": "s", "tool_name": tool,
            "tool_tags": [tool, "@builtin"], "tool_input": dict(tool_input, __tool_use_purpose="a step")}


def read(*paths, mode="Line"):
    return event("read", operations=[{"path": path, "mode": mode} for path in paths])


class Shapes(unittest.TestCase):
    """Each Kiro tool becomes the Claude Code call guard.py checks."""

    def test_each_read_operation_is_its_own_read(self):
        calls = kiro_guard.as_claude(read("/repo/a.txt", "/repo/b.txt"))
        self.assertEqual([(c["tool_name"], c["tool_input"]) for c in calls],
                         [("Read", {"file_path": "/repo/a.txt"}), ("Read", {"file_path": "/repo/b.txt"})])

    def test_a_directory_listing_is_a_glob_and_a_search_is_a_grep(self):
        self.assertEqual(kiro_guard.as_claude(read("/repo/sub", mode="Directory"))[0]["tool_input"],
                         {"pattern": "*", "path": "/repo/sub"})
        search = event("read", operations=[{"path": "/repo", "mode": "Search", "pattern": "x"}])
        self.assertEqual(kiro_guard.as_claude(search)[0]["tool_name"], "Grep")

    def test_an_image_read_checks_every_path(self):
        image = event("read", operations=[{"mode": "Image", "image_paths": ["/repo/a.png", "/home/me/.ssh/id_rsa"]}])
        self.assertEqual([c["tool_input"]["file_path"] for c in kiro_guard.as_claude(image)],
                         ["/repo/a.png", "/home/me/.ssh/id_rsa"])

    def test_a_write_is_write_when_it_creates_and_edit_otherwise(self):
        self.assertEqual(kiro_guard.as_claude(event("write", command="create", path="/r/b.txt", content="hi"))[0]
                         ["tool_name"], "Write")
        self.assertEqual(kiro_guard.as_claude(event("write", command="strReplace", path="/r/b.txt", oldStr="hi",
                                                    newStr="yo"))[0]["tool_name"], "Edit")

    def test_a_shell_call_is_bash_in_its_working_dir(self):
        call = kiro_guard.as_claude(event("shell", command="ls", working_dir="/repo/sub"))[0]
        self.assertEqual((call["tool_name"], call["tool_input"], call["cwd"]), ("Bash", {"command": "ls"}, "/repo/sub"))

    def test_grep_takes_its_include_as_the_glob(self):
        call = kiro_guard.as_claude(event("grep", path="/repo", pattern="x =", include="*.py", case_sensitive=False,
                                          output_mode="content"))[0]
        self.assertEqual((call["tool_name"], call["tool_input"]), ("Grep", {"path": "/repo", "pattern": "x =",
                                                                           "glob": "*.py"}))


class Verdicts(unittest.TestCase):
    def refused(self, kiro_event):
        return kiro_guard.verdict(kiro_event)[0]

    def test_credential_reads_are_refused_from_every_tool(self):
        for refused in (read("/repo/.env"), read("/repo/a.txt", "/repo/.env.local"), event("shell", command="cat .env"),
                        event("write", command="create", path="/repo/server.key", content=""),
                        event("grep", path="/repo", pattern="KEY", include=".env*"),
                        event("shell", command="printenv")):
            self.assertTrue(self.refused(refused), refused)

    def test_ordinary_work_goes_through(self):
        for allowed in (read("/repo/a.txt"), read("/repo/sub", mode="Directory"), event("shell", command="ls"),
                        event("write", command="create", path="/repo/b.txt", content="hi"),
                        event("grep", path="/repo", pattern="x", include="*.py"),
                        event("glob", pattern="*.txt", path="/repo"), read("/repo/.env.example")):
            self.assertFalse(self.refused(allowed), allowed)

    def test_a_tool_the_loops_agent_doesnt_have_is_refused(self):
        for tool in ("aws", "delegate", "knowledge", "@github/create_issue", "web_fetch"):
            refused, why = kiro_guard.verdict(event(tool, anything="x"))
            self.assertTrue(refused, tool)
            self.assertIn(tool, why)

    def test_a_call_it_cant_read_is_refused(self):
        for broken in (event("read"), event("read", operations=[]), event("read", operations=[{"mode": "Line"}]),
                       event("write", command="create"), event("shell"), event("glob", path="/repo"),
                       {"tool_name": "read"}, {"tool_input": {}}):
            with self.assertRaises(ValueError):
                kiro_guard.as_claude(broken)

    def test_writes_to_kiros_own_control_folders_are_refused(self):
        home = os.path.expanduser("~")
        for refused in (event("write", command="create", path="/repo/.kiro/agents/sanvio-factory-0.json", content=""),
                        event("write", command="create", path=".kiro/settings/cli.json", content=""),
                        event("write", command="create", path=".kiro/hooks/h.json", content=""),
                        event("write", command="create", path=os.path.join(home, ".kiro", "x"), content=""),
                        event("shell", command="cp a.json .kiro/agents/x.json"),
                        event("shell", command="echo {} > ~/.kiro/agents/x.json"),
                        event("shell", command="rm $HOME/.kiro/settings/cli.json"),
                        # The Mac's disk takes any case for the same folder.
                        event("write", command="create", path=os.path.join(home, ".KIRO", "agents", "x.json"),
                              content=""),
                        event("write", command="create", path="/repo/.Kiro/Agents/x.json", content=""),
                        event("shell", command="cp a.json .KIRO/AGENTS/x.json")):
            refused_, why = kiro_guard.verdict(refused)
            self.assertTrue(refused_, refused)
            self.assertIn("Kiro finds an agent's tools and hooks", why)
        # A project's own steering is its business.
        self.assertFalse(self.refused(event("write", command="create", path="/repo/.kiro/steering/x.md", content="")))

    def test_a_call_guard_py_would_ask_about_is_refused(self):
        with mock.patch.object(kiro_guard.guard, "decide", return_value=("ask", "a person says yes")):
            self.assertEqual(kiro_guard.verdict(read("/repo/a.txt")), (True, "a person says yes"))
        with mock.patch.object(kiro_guard.guard, "decide", return_value=("allow", "on the list")):
            self.assertEqual(kiro_guard.verdict(read("/repo/a.txt")), (False, ""))


class Held(unittest.TestCase):
    """With the loop's --confine folders, a Kiro build stays in its worktree, as a caller's claude build does."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = os.path.realpath(self.tmp.name)
        self.tree, self.git = os.path.join(base, "tree"), os.path.join(base, "clone", ".git")
        for folder in (self.tree, self.git):
            os.makedirs(folder)
        self.held = [self.tree, self.git]

    def refused(self, kiro_event):
        return kiro_guard.verdict(dict(kiro_event, cwd=self.tree), self.held)[0]

    def test_inside_the_worktree_goes_through(self):
        for allowed in (read(os.path.join(self.tree, "a.py")), read("a.py"),
                        event("write", command="create", path=os.path.join(self.tree, "b.py"), content=""),
                        event("grep", path=self.tree, pattern="x"), event("glob", pattern="*.py", path=self.tree),
                        event("shell", command="python3 -m unittest discover -s tests", working_dir=self.tree)):
            self.assertFalse(self.refused(allowed), allowed)

    def test_outside_the_worktree_is_refused(self):
        home = os.path.expanduser("~")
        for refused in (event("write", command="create", path=os.path.join(home, ".zshrc"), content=""),
                        event("write", command="create",
                              path=os.path.join(home, "Library", "LaunchAgents", "x.plist"), content=""),
                        event("write", command="strReplace", path="../x.txt", oldStr="a", newStr="b"),
                        event("write", command="create", path=os.path.join(self.git, "hooks", "pre-commit"),
                              content=""),
                        read(os.path.join(home, ".git-credentials")), read(os.path.join(home, "notes.txt")),
                        event("read", operations=[{"path": home, "mode": "Search", "pattern": "token"}]),
                        event("grep", path=home, pattern="token"), read(home, mode="Directory"),
                        event("shell", command="cat {}".format(os.path.join(home, "notes.txt")),
                              working_dir=self.tree)):
            self.assertTrue(self.refused(refused), refused)

    def test_the_hook_reads_its_folders_from_its_command_line(self):
        def run(*args):
            return subprocess.run([sys.executable, str(HOOKS / "kiro_guard.py"), *args], capture_output=True,
                                  text=True, cwd=NO_REPO, timeout=30,
                                  input=json.dumps(dict(read(os.path.expanduser("~/notes.txt")), cwd=self.tree)), encoding="utf-8")
        self.assertEqual(run("--confine", self.tree, "--confine", self.git).returncode, 2)
        self.assertEqual(run().returncode, 0)  # by hand, with no folders, nothing is held
        broken = run("--confine")
        self.assertEqual(broken.returncode, 2)
        self.assertIn("couldn't read this", broken.stderr)

    def test_protect_refuses_a_write_to_a_protected_path(self):
        # What scripts/loop.py names for a metric-mode try (SPEC-019 SEC-002): bench/ a folder, size.py a file.
        for name in ("bench", "bench2", "src"):
            os.mkdir(os.path.join(self.tree, name))
        protect = [os.path.join(self.tree, "bench"), os.path.join(self.tree, "size.py")]

        def write(path):
            return event("write", command="create", path=path, content="")

        def edit(path):
            return event("write", command="strReplace", path=path, oldStr="a", newStr="b")

        def verdict(call, **protected):
            return kiro_guard.verdict(dict(call, cwd=self.tree), self.held, **protected)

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
        self.assertFalse(verdict(read("bench/run.py"), protect=protect)[0])

        def run(args, path):
            done = subprocess.run([sys.executable, str(HOOKS / "kiro_guard.py"), *args], capture_output=True,
                                  text=True, cwd=NO_REPO, timeout=30,
                                  input=json.dumps(dict(write(path), cwd=self.tree)), encoding="utf-8")
            return done.returncode == 2, done.stderr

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
    """The hook as Kiro runs it: exit 2 and the reason on stderr refuses, anything it can't read refuses too."""

    def run_hook(self, stdin):
        return subprocess.run([sys.executable, str(HOOKS / "kiro_guard.py")], input=stdin, capture_output=True,
                              text=True, cwd=NO_REPO, timeout=30, encoding="utf-8")

    def test_a_refusal_is_exit_2_with_the_reason_on_stderr(self):
        done = self.run_hook(json.dumps(read("/repo/.env")))
        self.assertEqual(done.returncode, 2)
        self.assertIn("credential", done.stderr)
        self.assertEqual(done.stdout, "")

    def test_an_allowed_call_is_exit_0_and_says_nothing(self):
        done = self.run_hook(json.dumps(read("/repo/a.txt")))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_input_it_cant_parse_or_a_bug_refuses(self):
        for stdin in ("not json", "[]", json.dumps(event("read"))):
            done = self.run_hook(stdin)
            self.assertEqual(done.returncode, 2, stdin)
            self.assertIn("couldn't read this", done.stderr)
        with mock.patch.object(kiro_guard, "verdict", side_effect=RuntimeError("a bug")), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(read("/repo/a.txt")))), \
                redirect_stderr(io.StringIO()) as err:
            self.assertEqual(kiro_guard.main(), 2)
        self.assertIn("couldn't read this read call", err.getvalue())

    def test_a_guard_py_that_wont_load_refuses_every_call(self):
        with mock.patch.object(kiro_guard, "guard", None), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(read("/repo/a.txt")))), \
                redirect_stderr(io.StringIO()):
            self.assertEqual(kiro_guard.main(), 2)


if __name__ == "__main__":
    unittest.main()
