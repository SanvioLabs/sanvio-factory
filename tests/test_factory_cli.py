"""Run with: python3 -m unittest discover -s tests"""
import sys
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))  # tests/, for stand_ins: last, so nothing shadows
import stand_ins  # noqa: E402 (needs tests/ on the path first)

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "bin" / "factory"
APPROVED = "# approved\nRead\nGrep\nBash(gh pr view:*)\n"
TOOLS = "Read, Grep, Bash(gh pr view:*)"
PASSED = "Read,Grep,Bash(gh pr view:*)"  # the checked entries, as bin/factory passes them on

# Stands in for claude: writes where it ran, $SANVIO_HEADLESS and its argv, one per line.
# pwd -W where Git bash has it: its pwd -P says /c/x for what Windows calls C:/x.
FAKE_CLAUDE = """#!/bin/sh
{ pwd -W 2>/dev/null || pwd -P; printf '%s\\n' "$SANVIO_HEADLESS"; printf '%s\\n' "$@"; } > "$RECORD"
"""


def skill(root, name, extra):
    folder = root / "skills" / name
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text("---\nname: {}\ndescription: A skill.\n{}---\n\n# {}\n".format(name, extra, name), encoding="utf-8")


# Under Git bash, bin/factory doubles the skill's slash so a native claude.exe gets one /. The stand-in claude is a
# script bash runs itself, which keeps both.
SLASH = "//" if os.name == "nt" else "/"


class FactoryCli(unittest.TestCase):
    """bin/factory copied into a fake harness, run from another folder, with a fake claude on PATH."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        tmp = Path(self.dir.name).resolve()
        self.root = tmp / "harness"
        (self.root / "bin").mkdir(parents=True)
        shutil.copy2(SCRIPT, self.root / "bin" / SCRIPT.name)
        (self.root / "bin" / SCRIPT.name).chmod(0o755)  # test_the_script_is_executable checks the real bits
        (self.root / "bin" / "factory-tools").write_text(APPROVED, encoding="utf-8")
        skill(self.root, "x", "headless: true\nheadless-tools: {}\n".format(TOOLS))
        skill(self.root, "plain", "headless-tools: Read\n")
        fake = tmp / "fakebin"
        fake.mkdir()
        stand_ins.install(fake, "claude", FAKE_CLAUDE, test=self)
        self.elsewhere = tmp / "elsewhere"
        self.elsewhere.mkdir()
        self.record = tmp / "record"
        self.env = dict(os.environ, PATH="{}{}{}".format(fake, os.pathsep, os.environ["PATH"]), RECORD=str(self.record))
        self.env.pop("SANVIO_HEADLESS", None)
        self.env.pop("HARNESS_HEADLESS", None)  # the guard still reads it, so the fake must not inherit it

    def tearDown(self):
        self.dir.cleanup()

    def run_harness(self, *args, name="factory"):
        script = str(self.root / "bin" / name)
        # A /bin/sh script: Windows runs it through Git's bash, as a person there would.
        program = [stand_ins.bash(), script] if os.name == "nt" else [script]
        return subprocess.run(program + list(args), cwd=self.elsewhere,
                              env=self.env, capture_output=True, text=True, timeout=30, encoding="utf-8")

    def recorded(self):
        return self.record.read_text(encoding="utf-8").splitlines()

    def test_the_script_is_executable(self):
        self.assertTrue(os.access(SCRIPT, os.X_OK), "chmod +x bin/factory")
        self.assertFalse((ROOT / "bin" / "harness").exists(), "bin/harness went with the old names")

    def test_a_headless_skill_runs_from_the_root_with_only_its_tools(self):
        result = self.run_harness("x", "a", "b")
        self.assertEqual(result.returncode, 0, result.stderr)
        cwd, headless, *argv = self.recorded()
        self.assertEqual(Path(cwd), self.root)
        self.assertEqual(headless, "1")
        self.assertEqual(argv, ["-p", SLASH + "x a b", "--permission-mode", "default", "--strict-mcp-config", "--tools",
                                "Read,Grep,Bash",
                                "--allowedTools", PASSED])

    def test_json_asks_for_json_output(self):
        result = self.run_harness("--json", "x")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.recorded()[2:], ["-p", SLASH + "x", "--output-format", "json", "--permission-mode", "default",
                                               "--strict-mcp-config",
                                               "--tools", "Read,Grep,Bash", "--allowedTools", PASSED])

    @unittest.skipIf(os.name == "nt", "it stands in a uname for Git bash's; on Windows the real one answers")
    def test_under_git_bash_the_skill_s_slash_is_doubled_so_it_reaches_claude_as_one(self):
        # Git bash passes // as /, and would turn a lone /x into a Windows path for claude.exe.
        uname = Path(self.dir.name).resolve() / "fakebin" / "uname"
        stand_ins.install(uname.parent, uname.name, "#!/bin/sh\necho MINGW64_NT-10.0-26100\n", test=self)
        result = self.run_harness("x", "a")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.recorded()[2:4], ["-p", "//x a"])

    def assert_refused(self, *args):
        result = self.run_harness(*args)
        self.assertEqual(result.returncode, 2)
        self.assertTrue(result.stderr.strip())
        self.assertFalse(self.record.exists(), "claude started")

    def test_a_skill_not_marked_headless_is_refused(self):
        self.assert_refused("plain")

    def test_a_missing_skill_is_refused(self):
        self.assert_refused("nope")

    def test_a_path_is_refused(self):
        self.assert_refused("../x")

    @unittest.skipIf(os.name == "nt", "Windows passes an argument to Git bash split at its newline")
    def test_a_name_with_a_newline_is_refused(self):
        self.assert_refused("x\nx")

    def test_a_flag_for_a_name_is_refused(self):
        self.assert_refused("-p")

    def test_no_skill_is_refused(self):
        self.assert_refused()

    def test_a_tool_the_approved_list_lacks_is_refused(self):
        skill(self.root, "wide", "headless: true\nheadless-tools: Read, Bash(git diff:*)\n")
        self.assert_refused("wide")

    def test_a_second_allowed_tools_line_is_refused(self):
        skill(self.root, "twice", "headless: true\nheadless-tools: Read\nheadless-tools: Read, Bash(rm:*)\n")
        self.assert_refused("twice")

    def test_a_key_spelled_with_a_space_still_counts_as_a_second_line(self):
        skill(self.root, "spaced", "headless: true\nheadless-tools: Read\nheadless-tools : Read, Bash(rm:*)\n")
        self.assert_refused("spaced")

    def test_an_indented_frontmatter_line_is_refused(self):
        skill(self.root, "indented", "headless: true\nheadless-tools: Read,\n  Bash(rm:*)\n")
        self.assert_refused("indented")

    def test_an_entry_that_matches_a_file_name_is_still_checked_as_written(self):
        (self.root / "Bash(gh pr view:x)").write_text("", encoding="utf-8")
        skill(self.root, "glob", "headless: true\nheadless-tools: Read, Bash(gh pr view:*)\n")
        result = self.run_harness("glob")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.recorded()[-1], "Read,Bash(gh pr view:*)")

    def test_a_folded_allowed_tools_value_is_refused(self):
        skill(self.root, "folded", "headless: true\nheadless-tools: >-\n  Read\n")
        self.assert_refused("folded")


if __name__ == "__main__":
    unittest.main()
