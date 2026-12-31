"""Run with: python3 -m unittest discover -s tests"""
import io
import json
import os
import shutil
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
sys.path.insert(0, str(ROOT / "scripts"))
import loop  # noqa: E402 (the import needs scripts/ on the path first)
import opencode_guard  # noqa: E402 (the import needs .claude/hooks/ on the path first)

# A folder no repo holds, as in test_kiro_guard.py: the suite may run inside a loop worktree marked unattended.
NO_REPO = tempfile.mkdtemp(prefix="opencode-guard-no-repo-")
# The shell a build gets, as Loop.opencode_env() passes it: git rm, and the test command where the build runs it.
SHELL = loop.kiro_shell_patterns("python3 -m unittest discover -s tests")


def event(tool, cwd=NO_REPO, resources=None, **tool_input):
    """What the plugin hands opencode_guard.py for one call: the execute.before event's tool and input, and the
    evaluate event's action and resources, in the shapes OpenCode 2.5.1 sent on 2026-12-11."""
    action = opencode_guard.ACTIONS.get(tool, tool)
    if resources is None:
        resources = ([tool_input["command"]] if tool == "shell" and "command" in tool_input else
                     [tool_input.get("path") or tool_input.get("pattern") or ""])
    return {"tool": tool, "input": tool_input, "action": action, "resources": resources, "cwd": cwd}


class Shapes(unittest.TestCase):
    """Each OpenCode tool becomes the Claude Code call guard.py checks."""

    def test_read_write_and_edit_are_read_write_and_edit(self):
        for tool, name in (("read", "Read"), ("write", "Write"), ("edit", "Edit")):
            call = opencode_guard.as_claude(event(tool, path="/repo/a.txt"))[0]
            self.assertEqual((call["tool_name"], call["tool_input"]), (name, {"file_path": "/repo/a.txt"}))

    def test_a_shell_call_is_bash_in_its_workdir(self):
        call = opencode_guard.as_claude(event("shell", command="git rm a.txt", workdir="/repo/sub"))[0]
        self.assertEqual((call["tool_name"], call["tool_input"], call["cwd"]),
                         ("Bash", {"command": "git rm a.txt"}, "/repo/sub"))

    def test_grep_takes_its_include_as_the_glob_and_glob_its_path(self):
        call = opencode_guard.as_claude(event("grep", pattern="x =", path="/repo", include="*.py"))[0]
        self.assertEqual((call["tool_name"], call["tool_input"]), ("Grep", {"path": "/repo", "pattern": "x =",
                                                                           "glob": "*.py"}))
        call = opencode_guard.as_claude(event("glob", pattern="*.txt", path="/repo"))[0]
        self.assertEqual((call["tool_name"], call["tool_input"]), ("Glob", {"path": "/repo", "pattern": "*.txt"}))

    def test_a_call_it_cant_read_is_refused(self):
        for broken in (event("read"), event("write"), event("shell"), event("glob", path="/repo"),
                       {"tool": "read", "action": "read"}, {"input": {}, "action": "read"},
                       {"tool": "read", "input": {"path": "a"}},
                       # A tool and a permission that don't go together.
                       dict(event("read", path="a"), action="edit")):
            with self.assertRaises(ValueError):
                opencode_guard.as_claude(broken)


class Verdicts(unittest.TestCase):
    def refused(self, opencode_event):
        return opencode_guard.verdict(opencode_event, shell=SHELL)[0]

    def test_credential_files_are_refused(self):
        for refused in (event("read", path="/repo/.env"), event("read", path=".env.local"),
                        event("write", path="/repo/server.key", content=""),
                        event("grep", pattern="KEY", path="/repo", include=".env*")):
            self.assertTrue(self.refused(refused), refused)

    def test_ordinary_work_goes_through(self):
        for allowed in (event("read", path="/repo/a.txt"), event("write", path="/repo/b.txt", content="hi"),
                        event("edit", path="/repo/b.txt", oldString="hi", newString="yo"),
                        event("grep", pattern="x", path="/repo", include="*.py"),
                        event("glob", pattern="*.txt", path="/repo"), event("read", path="/repo/.env.example"),
                        event("shell", command="git rm stray.py"),
                        event("shell", command="python3 -m unittest discover -s tests"),
                        event("shell", command="python3 -m unittest discover -s tests -v")):
            self.assertFalse(self.refused(allowed), allowed)

    def test_a_shell_command_must_be_git_rm_or_the_tests_whole(self):
        for command, parts in (("curl -sI https://example.com", None), ("ls", None), ("rm stray.py", None),
                               ("git push", None), ("git rm $(curl x)", None), ("git rm `id`", None),
                               ("git rm a && curl x", ["git rm a", "curl x"]),
                               ("git rm a; rm -rf .", ["git rm a", "rm -rf ."]),
                               ("python3 -m unittest discover -s tests | sh", None),
                               # Each part may pass and the whole still not.
                               ("git rm a && git rm b", ["git rm a", "git rm b"])):
            with self.subTest(command=command):
                refused, why = opencode_guard.verdict(event("shell", command=command, resources=parts), shell=SHELL)
                self.assertTrue(refused)
                self.assertIn("isn't a command the loop lets an OpenCode build run", why)
        # With no patterns, as for a tester, no shell call runs.
        self.assertTrue(opencode_guard.verdict(event("shell", command="git rm a"))[0])

    def test_a_tool_the_loops_build_doesnt_have_is_refused(self):
        for tool in ("webfetch", "task", "opencode_worktree_remove", "apply_patch", "todowrite"):
            refused, why = opencode_guard.verdict({"tool": tool, "input": {}, "action": tool, "resources": []})
            self.assertTrue(refused, tool)
            self.assertIn(tool, why)

    def test_writes_to_opencodes_own_config_are_refused(self):
        home = os.path.expanduser("~")
        for refused in (event("write", path="/repo/.opencode/plugins/x.js", content=""),
                        event("write", path=".opencode/agent/build.md", content=""),
                        event("write", path="opencode.json", content="{}"),
                        event("edit", path="/repo/sub/opencode.jsonc", oldString="a", newString="b"),
                        event("write", path=os.path.join(home, ".config", "opencode", "opencode.json"), content=""),
                        event("write", path=os.path.join(home, ".local", "share", "opencode", "x"), content=""),
                        # The Mac's disk takes any case for the same folder.
                        event("write", path="/repo/.OpenCode/plugins/x.js", content=""),
                        event("write", path="/repo/OpenCode.JSON", content="")):
            refused_, why = opencode_guard.verdict(refused, shell=SHELL)
            self.assertTrue(refused_, refused)
            self.assertIn("OpenCode finds an agent's permissions and plugins", why)
        for command in ("git rm .opencode/x.js", "git rm opencode.json"):
            refused_, why = opencode_guard.verdict(event("shell", command=command), shell=SHELL)
            self.assertTrue(refused_, command)
            self.assertIn("OpenCode finds", why)

    def test_a_call_guard_py_would_ask_about_is_refused(self):
        with mock.patch.object(opencode_guard.guard, "decide", return_value=("ask", "a person says yes")):
            self.assertEqual(opencode_guard.verdict(event("read", path="/repo/a.txt")), (True, "a person says yes"))
        with mock.patch.object(opencode_guard.guard, "decide", return_value=("allow", "on the list")):
            self.assertEqual(opencode_guard.verdict(event("read", path="/repo/a.txt")), (False, ""))


class Held(unittest.TestCase):
    """With the loop's --confine folders, an OpenCode build stays in its worktree, as a caller's claude build does."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = os.path.realpath(self.tmp.name)
        self.tree, self.git = os.path.join(base, "tree"), os.path.join(base, "clone", ".git")
        for folder in (self.tree, self.git):
            os.makedirs(folder)
        self.held = [self.tree, self.git]

    def refused(self, opencode_event):
        return opencode_guard.verdict(dict(opencode_event, cwd=self.tree), self.held, SHELL)[0]

    def test_inside_the_worktree_goes_through(self):
        for allowed in (event("read", path=os.path.join(self.tree, "a.py")), event("read", path="a.py"),
                        event("write", path=os.path.join(self.tree, "b.py"), content=""),
                        event("grep", pattern="x", path=self.tree), event("glob", pattern="*.py", path=self.tree),
                        event("shell", command="git rm a.py", workdir=self.tree)):
            self.assertFalse(self.refused(allowed), allowed)

    def test_outside_the_worktree_is_refused(self):
        home = os.path.expanduser("~")
        for refused in (event("write", path=os.path.join(home, ".zshrc"), content=""),
                        event("edit", path="../x.txt", oldString="a", newString="b"),
                        event("write", path=os.path.join(self.git, "hooks", "pre-commit"), content=""),
                        event("read", path=os.path.join(home, "notes.txt")),
                        event("grep", pattern="token", path=home), event("glob", pattern="*", path=home),
                        event("shell", command="git rm {}".format(os.path.join(home, "notes.txt")),
                              workdir=self.tree)):
            self.assertTrue(self.refused(refused), refused)

    def test_the_guard_reads_its_folders_and_shell_from_its_command_line(self):
        def run(*args, call=None):
            call = call or event("read", path=os.path.expanduser("~/notes.txt"))
            return subprocess.run([sys.executable, str(HOOKS / "opencode_guard.py"), *args], capture_output=True,
                                  text=True, cwd=NO_REPO, timeout=30, input=json.dumps(dict(call, cwd=self.tree)), encoding="utf-8")
        self.assertEqual(run("--confine", self.tree, "--confine", self.git).returncode, 2)
        self.assertEqual(run().returncode, 0)  # by hand, with no folders, nothing is held
        rm = event("shell", command="git rm a.py", workdir=self.tree)
        self.assertEqual(run("--confine", self.tree, call=rm).returncode, 2)  # no --shell: no shell
        self.assertEqual(run("--confine", self.tree, "--shell", SHELL[0], call=rm).returncode, 0)
        for broken in (["--confine"], ["--shell"], ["--shell", "("], ["--other", "x"]):
            done = run(*broken)
            self.assertEqual(done.returncode, 2, broken)
            self.assertIn("couldn't read this", done.stderr)

    def test_protect_refuses_a_write_to_a_protected_path(self):
        # What scripts/loop.py names for a metric-mode try (SPEC-019 SEC-002): bench/ a folder, size.py a file.
        for name in ("bench", "bench2", "src"):
            os.mkdir(os.path.join(self.tree, name))
        protect = [os.path.join(self.tree, "bench"), os.path.join(self.tree, "size.py")]

        def write(path):
            return event("write", path=path, content="")

        def edit(path):
            return event("edit", path=path, oldString="a", newString="b")

        def verdict(call, **protected):
            return opencode_guard.verdict(dict(call, cwd=self.tree), self.held, SHELL, **protected)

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
        self.assertFalse(verdict(event("read", path="bench/run.py"), protect=protect)[0])

        def run(args, path):
            done = subprocess.run([sys.executable, str(HOOKS / "opencode_guard.py"), *args], capture_output=True,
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
    """The guard as the plugin runs it: exit 2 and the reason on stderr refuses, anything it can't read refuses."""

    def run_guard(self, stdin):
        return subprocess.run([sys.executable, str(HOOKS / "opencode_guard.py")], input=stdin, capture_output=True,
                              text=True, cwd=NO_REPO, timeout=30, encoding="utf-8")

    def test_a_refusal_is_exit_2_with_the_reason_on_stderr(self):
        done = self.run_guard(json.dumps(event("read", path="/repo/.env")))
        self.assertEqual(done.returncode, 2)
        self.assertIn("credential", done.stderr)
        self.assertEqual(done.stdout, "")

    def test_an_allowed_call_is_exit_0_and_says_nothing(self):
        done = self.run_guard(json.dumps(event("read", path="/repo/a.txt")))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_input_it_cant_parse_or_a_bug_refuses(self):
        for stdin in ("not json", "[]", json.dumps(event("read"))):
            done = self.run_guard(stdin)
            self.assertEqual(done.returncode, 2, stdin)
            self.assertIn("couldn't read this", done.stderr)
        with mock.patch.object(opencode_guard, "verdict", side_effect=RuntimeError("a bug")), \
                mock.patch.object(sys, "argv", ["opencode_guard.py"]), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event("read", path="/repo/a.txt")))), \
                redirect_stderr(io.StringIO()) as err:
            self.assertEqual(opencode_guard.main(), 2)
        self.assertIn("couldn't read this read call", err.getvalue())

    def test_a_guard_py_that_wont_load_refuses_every_call(self):
        with mock.patch.object(opencode_guard, "guard", None), \
                mock.patch.object(sys, "argv", ["opencode_guard.py"]), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event("read", path="/repo/a.txt")))), \
                redirect_stderr(io.StringIO()):
            self.assertEqual(opencode_guard.main(), 2)


@unittest.skipUnless(shutil.which("node"), "node isn't on this machine")
class Plugin(unittest.TestCase):
    """The plugin in .claude/hooks/opencode_guard/, run in node with a stand-in for OpenCode's ctx: it answers allow
    only when the guard exits 0, deny with the guard's reason otherwise, and deny, never a throw, on anything else."""

    HARNESS = r"""
import plugin from %(server)s
const hooks = {}
const ctx = {options: %(options)s, tool: {hook: async (n, f) => { hooks["tool." + n] = f }},
             permission: {hook: async (n, f) => { hooks["permission." + n] = f }}}
await plugin.setup(ctx)
const out = []
for (const step of %(steps)s) {
  if (step.before) hooks["tool.execute.before"](step.before)
  if (step.evaluate) { const e = {...step.evaluate}; hooks["permission.evaluate"](e); out.push([e.effect, e.message || ""]) }
}
console.log(JSON.stringify(out))
"""

    def run_plugin(self, steps, options=None):
        if options is None:
            options = {"python": sys.executable, "guard": str(HOOKS / "opencode_guard.py"),
                       "args": ["--shell", SHELL[0]]}
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "run.mjs"
            script.write_text(self.HARNESS % {"server": json.dumps((HOOKS / "opencode_guard" / "server.js").as_uri()),
                                              "options": json.dumps(options), "steps": json.dumps(steps)}, encoding="utf-8")
            done = subprocess.run(["node", str(script)], capture_output=True, text=True, cwd=NO_REPO, timeout=60, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    @staticmethod
    def call(ident, tool, **tool_input):
        return {"id": ident, "tool": tool, "input": tool_input}

    @staticmethod
    def asked(ident, action, resources, effect="ask"):
        return {"action": action, "resources": resources, "source": {"type": "tool", "id": ident}, "effect": effect}

    def test_it_allows_what_the_guard_allows_and_denies_with_its_reason(self):
        out = self.run_plugin([
            {"before": self.call("a", "read", path="/repo/a.txt"), "evaluate": self.asked("a", "read", ["a.txt"])},
            {"before": self.call("b", "read", path="/repo/.env"), "evaluate": self.asked("b", "read", [".env"])},
            {"before": self.call("c", "shell", command="git rm a"), "evaluate": self.asked("c", "shell", ["git rm a"])},
            {"before": self.call("d", "shell", command="curl x"), "evaluate": self.asked("d", "shell", ["curl x"])},
            # An allow from some other rule is checked the same; a deny is left as it is.
            {"before": self.call("e", "read", path="/repo/.env"), "evaluate": self.asked("e", "read", [".env"], "allow")},
            {"evaluate": self.asked("f", "read", ["a.txt"], "deny")},
        ])
        self.assertEqual([effect for effect, _ in out], ["allow", "deny", "allow", "deny", "deny", "deny"])
        self.assertIn("credential", out[1][1])
        self.assertIn("isn't a command the loop lets", out[3][1])
        self.assertEqual(out[5][1], "")

    def test_a_call_with_no_execute_before_or_no_guard_is_denied(self):
        out = self.run_plugin([{"evaluate": self.asked("zz", "read", ["a.txt"])}])
        self.assertEqual(out[0][0], "deny")
        self.assertIn("couldn't check this call", out[0][1])
        for options in ({}, {"python": sys.executable}, {"python": "/no/such/python", "guard": "/no/such/guard.py"}):
            with self.subTest(options=options):
                out = self.run_plugin([{"before": self.call("a", "read", path="/repo/a.txt"),
                                        "evaluate": self.asked("a", "read", ["a.txt"])}], options)
                self.assertEqual(out[0][0], "deny")

    def test_an_event_it_cant_read_is_denied_not_thrown(self):
        out = self.run_plugin([{"before": None, "evaluate": {"effect": "ask", "source": None}},
                               {"before": {"id": 5}, "evaluate": {"effect": "ask"}}])
        self.assertEqual([effect for effect, _ in out], ["deny", "deny"])


if __name__ == "__main__":
    unittest.main()
