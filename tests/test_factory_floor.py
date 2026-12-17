"""Run with: python3 -m unittest discover -s tests"""
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MOD = ROOT / "examples" / "mods" / "factory-floor"
TYPES = MOD / "types" / "index.d.ts"

# The reading code the List and the Crew share, which hooks/logic.ts holds the one copy of.
SHARED = ["loopDir", "parseStatus", "loopLabel", "loopValue", "workingCount", "loopButtonLabel", "loopOptions",
          "projectName", "focusFile", "focusName", "ALL", "pickerOrder", "loopTag", "allActive"]


def sources():
    """The mod's own code: every .ts and .tsx that isn't a test, outside the types Claude Code lays."""
    out = []
    for path in sorted(MOD.rglob("*")):
        if path.suffix not in (".ts", ".tsx") or ".test." in path.name:
            continue
        if ".claude-plugin" in path.relative_to(MOD).parts:
            continue
        out.append(path)
    return out


class OneCopy(unittest.TestCase):
    """A mod test can't read files, so this checks the source that factory-floor's views read loops through one copy."""

    def test_the_sources_are_found(self):
        names = {p.name for p in sources()}
        self.assertTrue({"logic.ts", "crew-logic.ts", "crew.tsx", "register.tsx"} <= names, sorted(names))

    def test_each_shared_name_is_defined_once(self):
        text = "\n".join(p.read_text(encoding="utf-8") for p in sources())
        for name in SHARED:
            pattern = r"function {0}\b|const {0} =".format(re.escape(name))
            self.assertEqual(len(re.findall(pattern, text)), 1, name)

    def test_each_view_type_is_declared_once_and_the_crew_copies_are_gone(self):
        text = TYPES.read_text(encoding="utf-8")
        for name in ("Row", "Status", "Seen"):
            self.assertEqual(len(re.findall(r"type {}\b".format(name), text)), 1, name)
        self.assertEqual(re.findall(r"type Crew(?:Row|Status|Seen|Loop)\b", text), [])


def ignored(path):
    """Whether git ignores `path`, relative to the root. check-ignore exits 0 for an ignored path, 1 for one it isn't."""
    ran = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", path], capture_output=True)
    if ran.returncode not in (0, 1):
        raise AssertionError(ran.stderr.decode() or f"git check-ignore exited {ran.returncode}")
    return ran.returncode == 0


@unittest.skipUnless(shutil.which("git") and (ROOT / ".git").exists(), "needs git and a clone")
class OtherMachines(unittest.TestCase):
    """The list of other machines names hosts and folders, so it stays on this machine; the example ships."""

    def test_the_machines_file_is_ignored(self):
        self.assertTrue(ignored(".sanvio/factory-floor/machines.json"))

    def test_the_example_is_not_ignored(self):
        self.assertTrue((MOD / "machines.example.json").exists())
        self.assertFalse(ignored("examples/mods/factory-floor/machines.example.json"))


README = MOD / "README.md"


def paragraphs():
    """The README's paragraphs, split on blank lines, each with its whitespace collapsed to single spaces."""
    return [" ".join(block.split()) for block in re.split(r"\n\s*\n", README.read_text(encoding="utf-8")) if block.strip()]


def paragraph(test, phrase, start=False):
    """The one paragraph that holds `phrase`, or starts with it when `start` is set."""
    found = [p for p in paragraphs() if (p.startswith(phrase) if start else phrase in p)]
    test.assertEqual(len(found), 1, phrase)
    return found[0]


class Readme(unittest.TestCase):
    """The README says how fast a job's dot pulses on each surface, and what a pane behind another pane does."""

    DOT = "The dot beside a job the loop is on pulses"
    SCREEN = "Only the view on screen reads the loop's files"

    def test_the_dot_names_both_pulse_rates(self):
        text = paragraph(self, self.DOT)
        self.assertIn("about once a second in the terminal", text)
        self.assertIn("about once every two seconds in VS Code and Claude Desktop", text)

    def test_a_hidden_pane_does_not_redraw(self):
        text = paragraph(self, self.SCREEN, start=True)
        self.assertIn("behind another pane, neither view redraws", text)
        self.assertIn("the reads go on", text)
        self.assertIn("walks then", text)

    def test_the_dot_paragraph_keeps_the_rest(self):
        self.assertIn("If the loop dies mid-step", paragraph(self, self.DOT))

    def test_the_screen_paragraph_keeps_the_rest(self):
        self.assertIn("the list's two-second read", paragraph(self, self.SCREEN, start=True))

    def test_the_rate_is_stated_once(self):
        rated = [p for p in paragraphs() if re.search(r"once (?:a second|every)", p)]
        self.assertEqual(len(rated), 1, rated)
        self.assertIn(self.DOT, rated[0])


WORKFLOW_FIXTURES = MOD / "hooks" / "fixtures" / "workflows"
WORKFLOWS_TEST = MOD / "hooks" / "workflows.test.ts"


class WorkflowsView(unittest.TestCase):
    """The Workflows view never runs scripts/workflows.py, and a mod test can't run Python, so the same
    fixtures pin both: the script lists them as expected.tsv says, and the mod's test holds each fixture
    word for word and asserts expected.tsv's lines."""

    def listed(self):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "workflows.py"), "list", "--dir", str(WORKFLOW_FIXTURES)],
                              capture_output=True, text=True, timeout=60, encoding="utf-8")

    def expected(self):
        return (WORKFLOW_FIXTURES / "expected.tsv").read_text(encoding="utf-8").splitlines()

    def test_the_fixtures_are_the_four_folders(self):
        names = sorted(p.parent.name for p in WORKFLOW_FIXTURES.glob("*/workflow.json"))
        self.assertEqual(names, ["a-live", "b-draft", "broken", "c-retired"])

    def test_the_script_lists_the_fixtures_as_expected_tsv_says(self):
        ran = self.listed()
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(len(self.expected()), 3)
        self.assertEqual(ran.stdout.splitlines(), self.expected())

    def test_the_script_names_the_broken_manifest_on_stderr(self):
        self.assertIn(os.path.join("broken", "workflow.json"), self.listed().stderr)

    def test_each_fixture_is_word_for_word_in_the_mod_test(self):
        text = WORKFLOWS_TEST.read_text(encoding="utf-8")
        for path in sorted(WORKFLOW_FIXTURES.glob("*/workflow.json")):
            self.assertIn(path.read_text(encoding="utf-8").rstrip("\n"), text, path.parent.name)

    def test_the_mod_test_asserts_expected_tsv_lines(self):
        text = WORKFLOWS_TEST.read_text(encoding="utf-8")
        for line in self.expected():
            self.assertIn("'{}'".format(line.replace("\t", "\\t")), text)


if __name__ == "__main__":
    unittest.main()
