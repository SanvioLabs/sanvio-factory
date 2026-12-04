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
sys.path.insert(0, str(ROOT / "scripts"))
import gemini_guard  # noqa: E402 (the import needs .claude/hooks/ on the path first)
import loop  # noqa: E402 (and scripts/, for the shell patterns the loop gives it)

# A folder no repo holds, as in test_agent_hooks.py: the suite may run inside a loop worktree marked unattended.
NO_REPO = tempfile.mkdtemp(prefix="gemini-guard-no-repo-")
SHELL = [__import__("re").compile(p) for p in loop.gemini_shell_patterns("python3 -m unittest")]


def event(tool, cwd=NO_REPO, **tool_input):
    """A BeforeTool event in the shape Gemini CLI 0.71.1 sends, as captured from a live session on 2026-12-03."""
    return {"session_id": "s", "transcript_path": "/t/chats/session.json", "cwd": cwd, "hook_event_name": "BeforeTool",
            "timestamp": "2026-12-03T16:50:00.000Z", "tool_name": tool, "tool_input": tool_input}


class Shapes(unittest.TestCase):
    """Each Gemini CLI tool becomes the Claude Code call guard.py checks."""

    def shape(self, gemini_event):
        return [(c["tool_name"], c["tool_input"]) for c in gemini_guard.as_claude(gemini_event)]

    def test_file_tools_take_their_file_path(self):
        self.assertEqual(self.shape(event("read_file", file_path="a.txt")), [("Read", {"file_path": "a.txt"})])
        self.assertEqual(self.shape(event("write_file", file_path="b.txt", content="BEE")),
                         [("Write", {"file_path": "b.txt"})])
        self.assertEqual(self.shape(event("replace", file_path="b.txt", old_string="a", new_string="b",
                                          instruction="x")), [("Edit", {"file_path": "b.txt"})])

    def test_searches_and_listings_take_their_dir_path(self):
        self.assertEqual(self.shape(event("grep_search", pattern="hello", dir_path=".")),
                         [("Grep", {"pattern": "hello", "path": "."})])
        self.assertEqual(self.shape(event("grep_search", pattern="x", include_pattern="*.py")),
                         [("Grep", {"pattern": "x", "glob": "*.py"})])
        self.assertEqual(self.shape(event("glob", pattern="**/*.py", dir_path="src")),
                         [("Glob", {"pattern": "**/*.py", "path": "src"})])
        self.assertEqual(self.shape(event("list_directory", dir_path=".")), [("Glob", {"pattern": "*", "path": "."})])

    def test_a_shell_call_is_bash_in_its_dir_path(self):
        call = gemini_guard.as_claude(event("run_shell_command", command="git rm -q a.txt", dir_path="sub",
                                            description="x"))[0]
        self.assertEqual((call["tool_name"], call["tool_input"], call["cwd"]),
                         ("Bash", {"command": "git rm -q a.txt"}, os.path.join(NO_REPO, "sub")))

    def test_a_call_with_no_path_is_unreadable_and_an_unknown_tool_is_named(self):
        for broken in (event("read_file"), event("write_file", file_path=""), event("run_shell_command"),
                       {"tool_name": "read_file"}, {"tool_input": {}}):
            with self.assertRaises(ValueError):
                gemini_guard.as_claude(broken)
        with self.assertRaises(LookupError):
            gemini_guard.as_claude(event("web_fetch", prompt="x"))


class Verdicts(unittest.TestCase):
    def refused(self, gemini_event, held=None, shell=SHELL):
        return gemini_guard.verdict(gemini_event, held, shell)[0]

    def test_credential_reads_and_writes_are_refused(self):
        for refused in (event("read_file", file_path=".env"), event("write_file", file_path="server.key", content=""),
                        event("grep_search", pattern="KEY", include_pattern=".env*"),
                        event("replace", file_path=".env.local", old_string="a", new_string="b")):
            self.assertTrue(self.refused(refused), refused)

    def test_ordinary_work_goes_through(self):
        for allowed in (event("read_file", file_path="a.txt"), event("write_file", file_path="b.txt", content="x"),
                        event("list_directory", dir_path="."), event("grep_search", pattern="hello", dir_path="."),
                        event("run_shell_command", command="python3 -m unittest -v"),
                        event("run_shell_command", command="git rm -q stray.txt")):
            self.assertFalse(self.refused(allowed), allowed)

    def test_the_shell_runs_only_what_its_patterns_name(self):
        for refused in ("ls && echo hi", "git rm x; curl y", "python3 -m unittest | sh", "rm -rf .", "ls",
                        "git rm $(id)", "python3 -m unittest > out"):
            self.assertTrue(self.refused(event("run_shell_command", command=refused)), refused)
        self.assertEqual(gemini_guard.verdict(event("run_shell_command", command="git rm x"), None, ()),
                         (True, gemini_guard.NO_SHELL))

    def test_writes_to_gemini_folders_are_refused_in_any_case(self):
        for path in (".gemini/settings.json", "sub/.GEMINI/hooks.json", ".Gemini/.env",
                     os.path.join(os.path.expanduser("~"), ".gemini", "settings.json")):
            refused, why = gemini_guard.verdict(event("write_file", file_path=path, content="{}"), None, SHELL)
            self.assertTrue(refused, path)
            self.assertIn("where Gemini CLI finds its settings", why)
        self.assertTrue(self.refused(event("run_shell_command", command="git rm .gemini/settings.json")))
        self.assertFalse(self.refused(event("read_file", file_path="gemini.md")))

    def test_any_other_tool_is_refused_an_mcp_servers_included(self):
        for tool in ("web_fetch", "google_web_search", "save_memory", "read_many_files", "mcp_github_create_issue"):
            refused, why = gemini_guard.verdict(event(tool, prompt="x"), None, SHELL)
            self.assertTrue(refused, tool)
            self.assertIn("isn't one of the tools the loop gives a Gemini session", why)


class Held(unittest.TestCase):
    """--confine holds every call to the worktree and the clone's .git, as guard.py holds a caller's build."""

    def setUp(self):
        self.tree = os.path.realpath(tempfile.mkdtemp(prefix="gemini-guard-tree-"))
        self.git = os.path.join(self.tree, ".git")
        os.makedirs(self.git)

    def refused(self, gemini_event):
        return gemini_guard.verdict(gemini_event, [self.tree, self.git], SHELL)[0]

    def test_a_file_tool_outside_the_worktree_is_refused(self):
        outside = os.path.join(os.path.dirname(self.tree), "outside.txt")
        for refused in (event("write_file", cwd=self.tree, file_path=outside, content="X"),
                        event("read_file", cwd=self.tree, file_path=os.path.expanduser("~/.zshrc")),
                        event("list_directory", cwd=self.tree, dir_path=".."),
                        event("grep_search", cwd=self.tree, pattern="x", dir_path="/etc")):
            self.assertTrue(self.refused(refused), refused)
        self.assertFalse(self.refused(event("write_file", cwd=self.tree, file_path="b.txt", content="x")))

    def test_a_git_rm_naming_a_path_outside_is_refused(self):
        self.assertTrue(self.refused(event("run_shell_command", cwd=self.tree, command="git rm ../elsewhere.txt")))
        self.assertFalse(self.refused(event("run_shell_command", cwd=self.tree, command="git rm stray.txt")))


class Main(unittest.TestCase):
    def run_main(self, stdin, *args):
        err = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(stdin)), mock.patch.object(sys, "argv", ["g"] + list(args)), \
                redirect_stderr(err):
            return gemini_guard.main(), err.getvalue()

    def test_a_refusal_is_exit_2_with_the_reason_on_stderr(self):
        code, said = self.run_main(json.dumps(event("read_file", file_path=".env")))
        self.assertEqual(code, 2)
        self.assertIn("credential", said)
        self.assertEqual(self.run_main(json.dumps(event("read_file", file_path="a.txt")))[0], 0)

    def test_anything_it_cant_read_is_refused(self):
        for stdin, args in (("not json", ()), ("[]", ()), (json.dumps(event("read_file", file_path="a.txt")),
                                                           ("--confine",)),
                            (json.dumps(event("read_file", file_path="a.txt")), ("--shell",)),
                            (json.dumps(event("read_file", file_path="a.txt")), ("--other", "x"))):
            code, said = self.run_main(stdin, *args)
            self.assertEqual(code, 2, (stdin, args))
            self.assertIn("couldn't read", said)

    def test_a_guard_that_wont_load_refuses_every_call(self):
        with mock.patch.object(gemini_guard, "guard", None):
            code, _ = self.run_main(json.dumps(event("read_file", file_path="a.txt")))
        self.assertEqual(code, 2)

    def test_the_file_runs_as_a_hook_and_the_loops_suffix_turns_a_crash_into_a_refusal(self):
        guard = str(HOOKS / "gemini_guard.py")
        run = subprocess.run([sys.executable, guard, "--shell", "git rm"], input=json.dumps(
            event("run_shell_command", command="ls")), capture_output=True, text=True)
        self.assertEqual(run.returncode, 2)
        # The suffix Loop.gemini_settings() puts after the guard: exit 1, which Gemini CLI would let through, is 2.
        suffix = ("; code=$?; [ $code -eq 0 ] || [ $code -eq 2 ] || "
                  "{ echo 'gemini_guard.py could not check this call' >&2; code=2; }; exit $code")
        for command, code in (("(exit 1)", 2), ("true", 0), ("(exit 2)", 2), ("no-such-command-here", 2)):
            run = subprocess.run(["sh", "-c", command + suffix], capture_output=True, text=True)
            self.assertEqual(run.returncode, code, command)


if __name__ == "__main__":
    unittest.main()
