"""Run with: python3 -m unittest discover -s tests"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
HOOKS = ROOT / ".claude" / "hooks"
PLUGIN = ROOT / ".opencode" / "plugins" / "factory-guard" / "index.js"
sys.path.insert(0, str(HOOKS))
import opencode_session  # noqa: E402 (the import needs .claude/hooks/ on the path first)

# A folder no repo holds: the suite may run inside a loop worktree marked unattended, where guard.py asks nobody.
NO_REPO = tempfile.mkdtemp(prefix="opencode-session-no-repo-")
PATCH = "*** Begin Patch\n*** {}\n+x\n*** End Patch"


def setUpModule():
    patch = mock.patch.dict(os.environ)
    patch.start()
    unittest.addModuleCleanup(patch.stop)
    for name in [name for name in os.environ if name.startswith("SANVIO_")]:
        del os.environ[name]


def effect(tool, cwd=NO_REPO, **tool_input):
    return opencode_session.verdict({"tool": tool, "input": tool_input, "cwd": cwd})[0]


class Verdicts(unittest.TestCase):
    """What guard.py says in Claude Code is what a person's OpenCode session gets."""

    def test_a_credential_is_refused_by_every_way_in(self):
        self.assertEqual(effect("read", path=".env"), "deny")
        self.assertEqual(effect("write", path="certs/server.pem", content="x"), "deny")
        self.assertEqual(effect("edit", path=".env", oldString="a", newString="b"), "deny")
        self.assertEqual(effect("grep", pattern="KEY", path=".env"), "deny")
        self.assertEqual(effect("shell", command="cat .env"), "deny")
        self.assertEqual(effect("shell", command="cd /tmp && cat .env"), "deny")

    def test_ordinary_work_goes_through(self):
        for tool, tool_input in (("read", {"path": "README.md"}), ("write", {"path": "a.txt", "content": "x"}),
                                 ("glob", {"pattern": "*.py"}), ("grep", {"pattern": "x"}),
                                 ("shell", {"command": "git status"}), ("question", {}), ("skill", {"id": "learn"}),
                                 ("subagent", {"agent": "explore"}), ("webfetch", {"url": "https://example.com"})):
            self.assertEqual(effect(tool, **tool_input), "allow", tool)

    def test_a_patch_is_held_to_every_file_it_names(self):
        self.assertEqual(effect("patch", patchText=PATCH.format("Update File: a.txt")), "allow")
        for header in ("Add File: .env", "Update File: .env", "Delete File: .env",
                       "Update File: a.txt\n*** Move to: .env", "Add File: a.txt\n+x\n*** Add File: .env"):
            self.assertEqual(effect("patch", patchText=PATCH.format(header)), "deny", header)

    def test_a_tool_the_guard_doesnt_know_is_asked(self):
        for tool in ("jira_create_issue", "automation_create", "opencode_worktree_remove"):
            self.assertEqual(effect(tool), "ask", tool)

    def test_a_change_to_opencodes_own_settings_is_asked(self):
        for path in ("opencode.json", "opencode.jsonc", ".opencode/plugins/x.js", "~/.config/opencode/opencode.json"):
            self.assertEqual(effect("write", path=path, content="{}"), "ask", path)
        self.assertEqual(effect("shell", command="rm -r .opencode"), "ask")
        self.assertEqual(effect("read", path="opencode.json"), "allow")

    def test_what_guard_py_asks_is_asked(self):
        with mock.patch.object(opencode_session.guard, "decide", return_value=("ask", "a person says")):
            self.assertEqual(opencode_session.verdict({"tool": "shell", "input": {"command": "ls"}, "cwd": NO_REPO}),
                             ("ask", "a person says"))

    def test_an_answer_this_cant_pass_on_is_refused(self):
        with mock.patch.object(opencode_session.guard, "decide", return_value=("update", {"command": "ls -a"})):
            self.assertEqual(effect("shell", command="ls"), "deny")

    def test_a_workdir_is_taken_from_the_sessions_folder(self):
        elsewhere = os.path.abspath(os.sep + "elsewhere")  # with a drive, on Windows
        for workdir, cwd in (("sub", os.path.join(NO_REPO, "sub")), (elsewhere, elsewhere)):
            call = opencode_session.as_claude("shell", {"command": "ls", "workdir": workdir}, NO_REPO)[0]
            self.assertEqual(call["cwd"], cwd)


class Main(unittest.TestCase):
    def run_main(self, text, hooks=HOOKS):
        done = subprocess.run([sys.executable, str(hooks / "opencode_session.py")], input=text, capture_output=True,
                              text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_a_call_it_cant_read_is_refused(self):
        for text in ("", "not json", "[]", "{}", '{"tool": "read", "cwd": "/repo"}',
                     '{"tool": "read", "input": {}, "cwd": "/repo"}', '{"tool": "read", "input": {"path": "a"}}',
                     '{"tool": "patch", "input": {"patchText": "nothing"}, "cwd": "/repo"}'):
            self.assertEqual(self.run_main(text)["effect"], "deny", text)

    def test_with_guard_py_missing_or_broken_every_call_is_refused(self):
        call = json.dumps({"tool": "shell", "input": {"command": "ls"}, "cwd": NO_REPO})
        self.assertEqual(self.run_main(call)["effect"], "allow")
        with tempfile.TemporaryDirectory() as folder:
            for name in ("opencode_session.py", "opencode_guard.py"):
                shutil.copy(HOOKS / name, folder)
            self.assertEqual(self.run_main(call, Path(folder))["effect"], "deny")
            Path(folder, "guard.py").write_text("raise RuntimeError('broken')\n", encoding="utf-8")
            self.assertEqual(self.run_main(call, Path(folder))["effect"], "deny")


@unittest.skipUnless(shutil.which("node"), "node isn't on this machine")
class Plugin(unittest.TestCase):
    """The plugin, run in node with a stand-in for OpenCode's ctx."""

    HARNESS = r"""
import plugin, { check, UNGUARDED } from %(plugin)s
const hooks = {}
const transforms = []
const agent = {id: "build", permissions: %(rules)s}
const editor = {list: () => [agent], update: (id, change) => change(agent)}
const ctx = {location: {directory: %(cwd)s},
             tool: {hook: async (n, f) => { hooks["tool." + n] = f }},
             permission: {hook: async (n, f) => { hooks["permission." + n] = f }},
             agent: {transform: async (f) => { transforms.push(f); f(editor) }}}
await plugin.setup(ctx)
const out = {atSetup: transforms.length, answers: []}
for (const step of %(steps)s) {
  if (step.before) await hooks["tool.execute.before"](step.before)
  if (step.evaluate) { const e = {...step.evaluate}; await hooks["permission.evaluate"](e); out.answers.push([e.effect, e.message || ""]) }
}
out.transforms = transforms.length
out.rules = agent.permissions
out.unguarded = UNGUARDED
const node = process.execPath
out.checks = []
for (const command of [["/no/such/program"], [node, "-e", "process.exit(3)"], [node, "-e", "console.log('hi')"],
                       [node, "-e", "console.log('{\"effect\":\"maybe\"}')"], [node, "-e", "setInterval(() => {}, 1000)"]])
  out.checks.push((await check({tool: "read", input: {}}, command, command[2]?.startsWith("setInterval") ? 300 : 20000)).effect)
console.log(JSON.stringify(out))
"""

    def run_plugin(self, steps=(), rules=()):
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "run.mjs"
            script.write_text(self.HARNESS % {"plugin": json.dumps(PLUGIN.as_uri()), "cwd": json.dumps(NO_REPO),
                                              "steps": json.dumps(list(steps)), "rules": json.dumps(list(rules))},
                              encoding="utf-8")
            done = subprocess.run(["node", str(script)], capture_output=True, text=True, timeout=120, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    @staticmethod
    def step(ident, tool, action, before="allow", **tool_input):
        return {"before": {"id": ident, "tool": tool, "input": tool_input},
                "evaluate": {"action": action, "resources": ["x"], "source": {"type": "tool", "id": ident},
                             "effect": before}}

    def test_it_tightens_and_never_loosens(self):
        out = self.run_plugin([self.step("a", "shell", "shell", command="ls"),
                               self.step("b", "shell", "shell", before="ask", command="ls"),
                               self.step("c", "shell", "shell", command="cat .env"),
                               self.step("d", "jira_create", "jira_create"),
                               self.step("e", "read", "external_directory", path=".env")])
        self.assertEqual([answer[0] for answer in out["answers"]], ["allow", "ask", "deny", "ask", "deny"])
        self.assertIn("credential", out["answers"][2][1])

    def test_a_call_it_never_saw_is_refused(self):
        event = {"action": "read", "resources": ["a"], "effect": "allow"}
        out = self.run_plugin([{"evaluate": dict(event, source={"type": "tool", "id": "unseen"})}, {"evaluate": event}])
        self.assertEqual([answer[0] for answer in out["answers"]], ["deny", "deny"])

    def test_anything_but_a_clear_answer_is_a_deny(self):
        self.assertEqual(self.run_plugin()["checks"], ["deny"] * 5)

    def test_it_takes_out_only_the_rule_that_asks_while_theres_no_guard(self):
        """opencode.json's first rule asks before every call. OpenCode adds the config's rules after setup, so the
        plugin takes it out at the first call, once, and leaves every other rule in its place."""
        config = json.loads((ROOT / "opencode.json").read_text(encoding="utf-8"))["permissions"]
        mine = [{"action": "*", "resource": "*", "effect": "ask"}, {"action": "shell", "resource": "**", "effect": "ask"}]
        out = self.run_plugin([self.step("a", "shell", "shell", command="ls"),
                               self.step("b", "shell", "shell", command="ls")], rules=config + mine)
        self.assertEqual((out["atSetup"], out["transforms"]), (0, 1))
        self.assertEqual(config[0], out["unguarded"])
        self.assertEqual(out["rules"], config[1:] + mine)
        self.assertEqual(self.run_plugin(rules=config)["rules"], config)

    def test_code_mode_is_off(self):
        """OpenCode 2.5.1 asks no permission before `execute`, so no plugin can refuse it. A deny takes it away and
        gives the agent its tools one by one, and each of those is checked."""
        config = json.loads((ROOT / "opencode.json").read_text(encoding="utf-8"))
        self.assertIn({"action": "execute", "resource": "*", "effect": "deny"}, config["permissions"])


if __name__ == "__main__":
    unittest.main()
