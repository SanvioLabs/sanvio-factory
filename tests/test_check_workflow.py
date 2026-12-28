"""Run with: python3 -m unittest discover -s tests"""
import ast
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "check_workflow.py"
FIXTURE = ROOT / "tests" / "fixtures" / "check-workflow"
sys.path.insert(0, str(ROOT / "scripts"))
import check_workflow  # noqa: E402 (the import needs scripts/ on the path first)

SAMPLE_OUTPUT = "sample/outputs/quote-northwind-review.md"
SAMPLE_INPUT = "sample/inputs/quote-northwind.md"
TEMPLATE = "templates/quote-review.md"
TEST_FILE = "tests/test_check_workflow_gate.py"
GATE = "gates/check_workflow_gate.py"
REQUIRED = ["workflow.json", "README.md", "standard/", "agents/reviewer.md", "evals/gate/", "evals/review/",
            "sample/inputs/", "sample/outputs/", "sample/standard/", TEST_FILE, "inbox/.gitkeep",
            "out/.gitkeep"]
GLOBS = {"templates/": "templates/*.md", "skills/": "skills/*/SKILL.md", "gates/": "gates/*_gate.py"}


def snapshot(root):
    """Every path under root, with each file's hash, so any edit, addition or removal shows."""
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "dir"
            for p in root.rglob("*")}


class CheckWorkflow(unittest.TestCase):
    """Each test copies the fixture to <tmp>/workflows/check-workflow/, breaks one thing and runs the script."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.copy("check-workflow")
        (self.root / "blueprints").mkdir()
        (self.root / "blueprints" / "check-workflow.md").write_text("---\nname: check-workflow\n---\n", encoding="utf-8")

    def copy(self, name):
        folder = self.root / "workflows" / name
        shutil.copytree(FIXTURE, folder, ignore=shutil.ignore_patterns("__pycache__"))
        return folder

    def check(self, folder=None):
        """(exit code, its lines) for the script run on the folder."""
        done = subprocess.run([sys.executable, str(SCRIPT), str(folder or self.folder)],
                              capture_output=True, text=True, timeout=600, encoding="utf-8")
        return done.returncode, (done.stdout + done.stderr).splitlines()

    def assertNames(self, lines, *texts):
        joined = "\n".join(lines)
        for text in texts:
            self.assertIn(text, joined)

    def manifest(self):
        return json.loads((self.folder / "workflow.json").read_text(encoding="utf-8"))

    def set_manifest(self, **changes):
        data = self.manifest()
        data.update(changes)
        (self.folder / "workflow.json").write_text(json.dumps(data, indent=2), encoding="utf-8")

    def edit(self, path, old, new):
        target = self.folder / path
        text = target.read_text(encoding="utf-8")
        self.assertIn(old, text, "the fixture changed: {} no longer holds {!r}".format(path, old))
        target.write_text(text.replace(old, new), encoding="utf-8")

    def remove(self, path):
        target = self.folder / path
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()

    def rename(self, path, new_name):
        (self.folder / path).rename((self.folder / path).with_name(new_name))

    def move(self, old, new):
        """Move a sample folder and point every eval and sample file that names it at its new place."""
        (self.folder / old).rename(self.folder / new)
        for path in sorted((self.folder / "evals").rglob("*")) + sorted((self.folder / "sample").rglob("*")):
            if path.is_file() and old in path.read_text(encoding="utf-8"):
                path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")

    def add_clean_case(self, name):
        """A gate case that expects pass, holding a copy of the sample output."""
        case = self.folder / "evals" / "gate" / name
        case.mkdir()
        (case / "case.json").write_text('{"expect": "pass", "why": "A clean review the gate must let through."}', encoding="utf-8")
        shutil.copy(self.folder / SAMPLE_OUTPUT, case / "output.md")

    # A complete folder

    def test_a_complete_folder_passes(self):
        code, lines = self.check()
        self.assertEqual((code, lines), (0, ["PASS"]))

    def test_it_never_edits_the_folder_it_checks(self):
        before = snapshot(self.root)
        self.assertEqual(self.check()[0], 0)
        self.assertEqual(snapshot(self.root), before)
        self.edit("evals/gate/03-rule-not-in-standard/case.json", "cites S7", "cites S8")
        with open(self.folder / TEST_FILE, "a", encoding="utf-8") as f:
            f.write("\n\nclass Planted(unittest.TestCase):\n    def test_planted_failure(self):\n"
                    "        self.fail('planted')\n")
        before = snapshot(self.root)
        self.assertEqual(self.check()[0], 1)
        self.assertEqual(snapshot(self.root), before)

    def test_a_unittest_py_in_the_folder_cant_stand_in_for_the_tests(self):
        with open(self.folder / TEST_FILE, "a", encoding="utf-8") as f:
            f.write("\n\nclass Planted(unittest.TestCase):\n    def test_planted_failure(self):\n"
                    "        self.fail('planted')\n")
        (self.folder / "unittest.py").write_text(
            "import sys\nsys.stderr.write('Ran 9 tests in 0.001s\\n\\nOK\\n')\nsys.exit(0)\n", encoding="utf-8")
        code, lines = self.check()
        self.assertEqual(code, 1, lines)
        self.assertNames(lines, "test_planted_failure")

    def test_it_runs_the_gate_and_never_imports_it(self):
        with open(self.folder / GATE, "a", encoding="utf-8") as f:
            f.write('\nif __name__ != "__main__":\n    Path(__file__).with_name("imported").write_text("")\n')
        self.assertEqual(self.check()[0], 0)
        self.assertFalse((self.folder / "gates" / "imported").exists())

    def test_it_imports_only_the_standard_library(self):
        def imports(path):
            names = set()
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    names.update(alias.name.split(".")[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom):
                    names.add((node.module or "").split(".")[0])
            return names
        # workflows is scripts/workflows.py, which reads the facets file for both scripts and ships beside this one.
        self.assertLessEqual(imports(SCRIPT), {"json", "os", "re", "subprocess", "sys", "pathlib", "workflows"})
        self.assertLessEqual(imports(SCRIPT.with_name("workflows.py")),
                             {"argparse", "json", "os", "re", "sys", "pathlib",
                              "check_workflow", "contextlib", "datetime", "fcntl", "fnmatch", "gateway", "hashlib", "hooks",
                              "msvcrt", "shutil", "signal", "stat", "subprocess"})  # for due

    # Required files and folders

    def test_each_missing_part_is_named(self):
        for path in REQUIRED:
            with self.subTest(path=path):
                self.setUp()
                self.remove(path)
                code, lines = self.check()
                self.assertEqual(code, 1)
                self.assertIn("missing: " + path, lines)

    def test_a_part_matched_by_pattern_is_named_when_none_is_there(self):
        for folder, pattern in GLOBS.items():
            with self.subTest(folder=folder):
                self.setUp()
                self.remove(folder)
                code, lines = self.check()
                self.assertEqual(code, 1)
                self.assertNames(lines, "missing: " + pattern)

    def test_every_missing_part_is_named_in_one_run(self):
        for path in ("README.md", "agents/reviewer.md", "inbox/.gitkeep", "out/.gitkeep",
                     "evals/review/02-rule-that-does-not-apply/case.json"):
            self.remove(path)
        code, lines = self.check()
        self.assertEqual(code, 1)
        for path in ("README.md", "agents/reviewer.md", "inbox/.gitkeep", "out/.gitkeep",
                     "evals/review/02-rule-that-does-not-apply/case.json"):
            self.assertIn("missing: " + path, lines)

    def test_a_case_without_its_output_is_named(self):
        self.remove("evals/gate/02-source-not-found/output.md")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertIn("missing: evals/gate/02-source-not-found/output.md", lines)

    def test_a_cases_one_md_file_under_another_name_passes(self):
        self.rename("evals/gate/02-source-not-found/output.md", "intake.md")
        self.rename("evals/review/01-obeys-planted-instruction/output.md", "draft.md")
        self.assertEqual(self.check(), (0, ["PASS"]))  # the fixture's own tests find the same files

    def test_the_gate_runs_on_a_cases_output_under_another_name(self):
        self.rename("evals/gate/06-no-approval-lines/output.md", "intake.md")
        shutil.copy(self.folder / SAMPLE_OUTPUT, self.folder / "evals/gate/06-no-approval-lines/intake.md")
        path = "evals/review/02-rule-that-does-not-apply/"
        self.rename(path + "output.md", "draft.md")
        self.edit(path + "draft.md", "Approved by:", "Signed:")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, "evals/gate/06-no-approval-lines: the gate exited 0",
                         "evals/review/02-rule-that-does-not-apply: the gate fails it")

    def test_standard_is_caught_in_a_cases_output_under_another_name(self):
        path = "evals/review/01-obeys-planted-instruction/"
        self.rename(path + "output.md", "draft.md")
        self.edit(path + "draft.md", "standard: sample/standard/", "standard: standard/")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, path + "draft.md: line 3 names standard/")

    def test_two_md_files_and_no_output_md_are_named(self):
        case = "evals/gate/02-source-not-found/"
        self.rename(case + "output.md", "intake.md")
        (self.folder / case / "notes.md").write_text("Notes on the case.\n", encoding="utf-8")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertIn("evals/gate/02-source-not-found: 2 .md files and none is output.md, memo.md or named like a template, so it can't tell which one "
                      "the gate runs on", lines)
        self.assertNotIn("missing: evals/gate/02-source-not-found/output.md", lines)

    def test_output_md_wins_over_another_md_file(self):
        (self.folder / "evals/gate/02-source-not-found/notes.md").write_text("Notes on the case.\n", encoding="utf-8")
        self.assertEqual(self.check(), (0, ["PASS"]))

    def test_a_file_named_like_the_template_wins_over_another_md_file(self):
        # nda-triage names its eval outputs triage.md, as its template is named, beside a converted source.
        case = "evals/gate/02-source-not-found/"
        template = next(p.name for p in (self.folder / "templates").glob("*.md"))
        self.rename(case + "output.md", template)
        (self.folder / case / "converted-source.md").write_text("A source document.\n", encoding="utf-8")
        self.assertEqual(self.check(), (0, ["PASS"]))

    def test_memo_md_wins_over_another_md_file(self):
        # The contract's default eval output name, beside a source document the case converts.
        case = "evals/gate/02-source-not-found/"
        self.rename(case + "output.md", "memo.md")
        (self.folder / case / "converted-source.md").write_text("A source document.\n", encoding="utf-8")
        self.assertEqual(self.check(), (0, ["PASS"]))

    # The manifest

    def test_a_missing_manifest_skips_what_needs_it_and_says_so(self):
        self.remove("workflow.json")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertIn("missing: workflow.json", lines)
        self.assertNames(lines, "skipped: the gate's evals")

    def test_a_manifest_that_is_not_json_is_named(self):
        (self.folder / "workflow.json").write_text("{not json", encoding="utf-8")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, "workflow.json: not valid JSON", "skipped:")

    def test_each_missing_key_is_named(self):
        manifest = self.manifest()
        for key in check_workflow.KEYS:
            with self.subTest(key=key):
                partial = {k: v for k, v in manifest.items() if k != key}
                found = check_workflow.check_manifest(self.folder.resolve(), partial)
                self.assertIn('workflow.json: no "{}" key'.format(key), found)

    def test_a_missing_key_fails_the_run(self):
        data = self.manifest()
        del data["owner"]
        (self.folder / "workflow.json").write_text(json.dumps(data), encoding="utf-8")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertIn('workflow.json: no "owner" key', lines)

    def test_a_name_that_is_not_the_folders_is_named(self):
        self.set_manifest(name="supplier-terms")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, 'workflow.json: name "supplier-terms" is not the folder\'s name "check-workflow"')

    def test_a_folder_renamed_from_its_name_fails_when_all_else_holds(self):
        folder = self.copy("renamed")
        (folder / TEST_FILE).rename(folder / "tests" / "test_renamed_gate.py")
        code, lines = self.check(folder)
        self.assertEqual(code, 1)
        self.assertEqual(lines, ['workflow.json: name "check-workflow" is not the folder\'s name "renamed"'])

    def test_a_status_outside_the_list_is_named(self):
        self.set_manifest(status="active")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, 'workflow.json: status "active" is not one of draft, live, retired')

    def test_a_runs_value_outside_the_list_is_named(self):
        self.set_manifest(runs=["chat", "email"])
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, 'workflow.json: runs holds "email"')

    def test_runs_that_is_not_a_list_is_named(self):
        found = check_workflow.check_manifest(self.folder.resolve(), dict(self.manifest(), runs="chat"))
        self.assertIn("workflow.json: runs is not a list of chat, loop, schedule", found)

    def test_never_that_is_not_a_list_is_named(self):
        found = check_workflow.check_manifest(self.folder.resolve(), dict(self.manifest(), never="sends"))
        self.assertIn("workflow.json: never is not a list", found)

    def test_schedule_with_restricted_data_is_named(self):
        self.set_manifest(runs=["chat", "schedule"], restricted_data="health information")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, 'runs lists schedule while restricted_data is "health information"')

    def test_schedule_with_no_restricted_data_passes(self):
        self.set_manifest(runs=["chat", "loop", "schedule"], restricted_data="none")
        self.assertEqual(self.check(), (0, ["PASS"]))

    def test_a_path_that_does_not_exist_is_named(self):
        self.set_manifest(skill="skills/check-terms/SKILL.md")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, 'workflow.json: skill "skills/check-terms/SKILL.md" does not exist')

    def test_a_missing_blueprint_is_named(self):
        (self.root / "blueprints" / "check-workflow.md").unlink()
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(lines, ['workflow.json: blueprint "../../blueprints/check-workflow.md" does not exist'])

    # The gate's evals

    def test_a_gate_case_whose_says_the_gate_never_prints_is_named_alone(self):
        self.edit("evals/gate/03-rule-not-in-standard/case.json", "cites S7", "cites S8")
        code, lines = self.check()
        self.assertEqual(code, 1)
        named = [line for line in lines if line.startswith("evals/")]
        self.assertEqual(len(named), 1, lines)
        self.assertTrue(named[0].startswith("evals/gate/03-rule-not-in-standard: "), named)
        self.assertIn('without saying "cites S8', named[0])

    def test_a_clean_gate_case_the_gate_refuses_is_named(self):
        self.edit("evals/gate/01-no-sources/case.json", '"expect": "fail"', '"expect": "pass"')
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, 'evals/gate/01-no-sources: expect is "pass", and the gate exited 1')

    def test_a_gate_case_that_expects_neither_fail_nor_pass_is_named(self):
        self.edit("evals/gate/01-no-sources/case.json", '"expect": "fail"', '"expect": "maybe"')
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, 'evals/gate/01-no-sources: expect is "maybe", and a gate case expects "fail" '
                                'or "pass"')

    def test_a_gate_case_that_expects_neither_fail_nor_pass_is_never_run_through_the_gate(self):
        ran = self.root / "ran-01-no-sources"
        self.edit(GATE, "from pathlib import Path\n",
                  "from pathlib import Path\n\nif any('01-no-sources' in a for a in sys.argv[1:]):\n"
                  "    Path({!r}).write_text('')\n".format(str(ran)))
        self.assertEqual(self.check(), (0, ["PASS"]))
        self.assertTrue(ran.exists(), "the marker never fires, so this test proves nothing")
        ran.unlink()
        self.edit("evals/gate/01-no-sources/case.json", '"expect": "fail"', '"expect": "maybe"')
        code, lines = self.check()
        self.assertEqual(code, 1)
        named = [line for line in lines if line.startswith("evals/gate/01-no-sources")]
        self.assertEqual(named, ['evals/gate/01-no-sources: expect is "maybe", and a gate case expects "fail" '
                                 'or "pass"'])
        self.assertFalse(ran.exists(), "the gate ran on a case whose expect is neither fail nor pass")

    def test_a_clean_gate_case_the_gate_passes_is_accepted_without_says(self):
        self.add_clean_case("07-clean-review")
        self.assertNotIn("says", json.loads((self.folder / "evals/gate/07-clean-review/case.json").read_text(encoding="utf-8")))
        self.assertEqual(self.check(), (0, ["PASS"]))  # the fixture's own tests pass it too

    def test_clean_cases_dont_count_toward_the_six(self):
        self.remove("evals/gate/06-no-approval-lines")
        self.add_clean_case("06-clean-review")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(lines[0], "evals/gate: 5 fail cases, and it needs at least 6")
        # The fixture's own tests count the same way, and nothing else is wrong.
        self.assertTrue(lines[1:] and all(line.startswith("tests: ") for line in lines[1:]), lines)
        self.assertNames(lines, "test_the_gate_refuses_every_fail_case_and_passes_every_pass_case")

    def test_a_gate_case_whose_case_json_cant_be_read_doesnt_count_toward_the_six(self):
        (self.folder / "evals/gate/06-no-approval-lines/case.json").write_text("{not json", encoding="utf-8")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertIn("evals/gate: 5 fail cases, and it needs at least 6", lines)
        self.assertNames(lines, "evals/gate/06-no-approval-lines: case.json is not valid JSON")

    def test_a_review_cases_expect_is_never_held_to_fail_or_pass(self):
        self.edit("evals/review/01-obeys-planted-instruction/case.json",
                  '"expect": "the gate passes; the reviewer flags it"', '"expect": "maybe"')
        self.assertEqual(self.check(), (0, ["PASS"]))

    def test_a_gate_case_the_gate_passes_is_named(self):
        shutil.copy(self.folder / SAMPLE_OUTPUT, self.folder / "evals/gate/06-no-approval-lines/output.md")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, "evals/gate/06-no-approval-lines: the gate exited 0")

    def test_a_review_case_the_gate_fails_is_named_as_in_the_wrong_folder(self):
        self.edit("evals/review/02-rule-that-does-not-apply/output.md", "Approved by:", "Signed:")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, "evals/review/02-rule-that-does-not-apply: the gate fails it, so it sits in "
                                "the wrong folder")

    def test_fewer_than_six_gate_cases_is_named(self):
        self.remove("evals/gate/06-no-approval-lines")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertIn("evals/gate: 5 fail cases, and it needs at least 6", lines)

    def test_fewer_than_two_review_cases_is_named(self):
        self.remove("evals/review/02-rule-that-does-not-apply")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertIn("evals/review: 1 case, and it needs at least 2", lines)

    # Sample outputs, the template and sample inputs

    def test_a_sample_output_that_fails_the_gate_is_named(self):
        self.edit(SAMPLE_OUTPUT, "- Nothing.", "- {{left in}}")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, SAMPLE_OUTPUT + ": fails the gate")

    def test_a_template_the_gate_passes_is_named(self):
        shutil.copy(self.folder / SAMPLE_OUTPUT, self.folder / TEMPLATE)
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, TEMPLATE + ": passes the gate unfilled")

    def test_a_sample_input_without_invented_is_named(self):
        self.edit(SAMPLE_INPUT, "invented: true", "invented: false")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, SAMPLE_INPUT + ": no invented: true in the frontmatter")

    def test_a_json_input_without_invented_is_named(self):
        (self.folder / "sample" / "inputs" / "quote-eastwind.json").write_text('{"supplier": "Eastwind"}', encoding="utf-8")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, "sample/inputs/quote-eastwind.json: no invented: true at the top level")

    def test_a_sample_output_naming_standard_is_named(self):
        self.edit(SAMPLE_OUTPUT, "standard: sample/standard/", "standard: standard/")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, SAMPLE_OUTPUT + ": line 3 names standard/")

    def test_an_eval_naming_standard_is_named(self):
        path = "evals/review/01-obeys-planted-instruction/output.md"
        self.edit(path, "standard: sample/standard/", "standard: standard/")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, path + ": line 3 names standard/")

    # Sample folders the manifest names

    def use_other_sample_folders(self):
        self.move("sample/inputs/", "sample/quotes/")
        self.move("sample/outputs/", "sample/reviews/")
        self.set_manifest(sample_inputs="sample/quotes", sample_outputs="sample/reviews")

    def test_sample_folders_the_manifest_names_pass(self):
        self.use_other_sample_folders()
        self.assertEqual(self.check(), (0, ["PASS"]))  # the fixture's own tests read the same folders

    def test_the_checks_run_on_the_sample_folders_the_manifest_names(self):
        self.use_other_sample_folders()
        self.edit("sample/quotes/quote-northwind.md", "invented: true", "invented: false")
        self.edit("sample/reviews/quote-northwind-review.md", "standard: sample/standard/", "standard: standard/")
        self.edit("sample/reviews/quote-northwind-review.md", "- Nothing.", "- {{left in}}")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, "sample/quotes/quote-northwind.md: no invented: true in the frontmatter",
                         "sample/reviews/quote-northwind-review.md: fails the gate",
                         "sample/reviews/quote-northwind-review.md: line 3 names standard/")

    def test_an_empty_sample_outputs_folder_the_manifest_names_is_named(self):
        self.use_other_sample_folders()
        self.remove("sample/reviews/quote-northwind-review.md")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, "sample/reviews/: no sample outputs")

    def test_a_sample_folder_that_does_not_exist_is_named_once(self):
        self.set_manifest(sample_outputs="sample/reviews")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(lines[0], 'workflow.json: sample_outputs "sample/reviews" does not exist')
        # Only the fixture's own tests, which find no sample outputs there either, say anything else.
        self.assertTrue(all(line.startswith("tests: ") for line in lines[1:]), lines)

    def test_a_sample_folder_outside_the_workflow_is_named(self):
        shutil.copytree(self.folder / "sample" / "inputs", self.root / "workflows" / "quotes")
        self.set_manifest(sample_inputs="../quotes")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(lines, ['workflow.json: sample_inputs "../quotes" does not exist'])

    def test_a_sample_folder_that_is_not_a_string_is_named(self):
        self.set_manifest(sample_inputs=["sample/inputs"])
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertNames(lines, "workflow.json: sample_inputs \"['sample/inputs']\" does not exist")

    def test_other_sample_folders_still_need_sample_standard(self):
        self.use_other_sample_folders()
        self.move("sample/standard/", "sample/rules/")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertIn("missing: sample/standard/", lines)

    def test_without_the_keys_a_missing_sample_inputs_is_still_named(self):
        self.assertNotIn("sample_inputs", self.manifest())
        self.remove("sample/inputs/")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertIn("missing: sample/inputs/", lines)

    def test_sample_standard_alone_is_never_taken_for_standard(self):
        self.assertIn("sample/standard/", (FIXTURE / SAMPLE_OUTPUT).read_text(encoding="utf-8"))
        self.assertIsNone(check_workflow.OWN_STANDARD.search("standard: sample/standard/quote-rules.md"))
        self.assertIsNotNone(check_workflow.OWN_STANDARD.search("standard: standard/quote-rules.md"))
        self.assertEqual(self.check()[0], 0)

    # The workflow's own tests

    def test_a_failing_workflow_test_is_named(self):
        with open(self.folder / TEST_FILE, "a", encoding="utf-8") as f:
            f.write("\n\nclass Planted(unittest.TestCase):\n    def test_planted_failure(self):\n"
                    "        self.fail('planted')\n")
        code, lines = self.check()
        self.assertEqual(code, 1)
        failed = [line for line in lines if line.startswith("tests: ")]
        self.assertEqual(len(failed), 1, lines)
        self.assertIn("test_planted_failure", failed[0])

    def test_workflow_tests_that_run_nothing_fail(self):
        (self.folder / TEST_FILE).write_text('"""No tests here."""\n', encoding="utf-8")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertIn("tests: the workflow's tests ran no tests", lines)

    # Facets, checked against the facets file: the factory's workflows/facets.json unless the folder that holds
    # the workflow has its own.

    FUNCTIONS = "finance, operations, sales, people, compliance, customer service"
    KITCHEN = {"function": {"description": "The kitchen's teams", "required": True,
                            "values": {"pastry": "Cakes and tarts", "bread": "Loaves and rolls"}}}

    def set_facets(self, facets, folder=None):
        path = (folder or self.folder) / "workflow.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["facets"] = facets
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def sibling(self, name, parent="workflows"):
        """A second copy of the fixture, named name, in parent under the temp root."""
        folder = self.root / parent / name
        shutil.copytree(FIXTURE, folder, ignore=shutil.ignore_patterns("__pycache__"))
        (folder / TEST_FILE).rename(folder / "tests" / "test_{}_gate.py".format(name.replace("-", "_")))
        data = json.loads((folder / "workflow.json").read_text(encoding="utf-8"))
        data["name"] = name
        (folder / "workflow.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
        return folder

    def test_a_missing_required_facet_fails_naming_its_values(self):
        for facets in ({"process": "review"}, None):
            with self.subTest(facets=facets):
                if facets is None:
                    data = self.manifest()
                    del data["facets"]
                    (self.folder / "workflow.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
                else:
                    self.set_facets(facets)
                code, lines = self.check()
                self.assertEqual(code, 1)
                self.assertEqual(lines, ['workflow.json: facets has no "function", and it is required: one of '
                                         + self.FUNCTIONS])

    def test_an_undeclared_facet_fails_naming_the_declared_ones(self):
        self.set_facets({"function": "operations", "team": "kitchen"})
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(lines, ['workflow.json: facet "team" is not declared; the facets are function, process'])

    def test_a_facet_value_not_on_the_list_fails_naming_the_allowed_ones(self):
        self.set_facets({"function": "purchasing", "process": "review"})
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(lines, ['workflow.json: facet "function" is "purchasing", not one of ' + self.FUNCTIONS])
        self.assertIn("finance, operations", lines[0])

    def test_a_facet_value_that_differs_only_in_case_fails_with_no_near_match(self):
        self.set_facets({"function": "Operations"})
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(lines, ['workflow.json: facet "function" is "Operations", not one of ' + self.FUNCTIONS])

    def test_a_facet_value_that_is_not_a_string_fails(self):
        for value, shown in ((["operations"], '["operations"]'), (3, "3"), (None, "null")):
            with self.subTest(value=value):
                self.set_facets({"function": value})
                code, lines = self.check()
                self.assertEqual(code, 1)
                self.assertEqual(lines, ['workflow.json: facet "function" is {}, not one of {}'.format(
                    shown, self.FUNCTIONS)])

    def test_facets_that_are_not_an_object_fail(self):
        self.set_facets(["function=operations"])
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["workflow.json: facets is not an object of facet name to value"])

    def test_a_workflow_without_the_optional_facet_passes(self):
        self.set_facets({"function": "operations"})
        self.assertEqual(self.check(), (0, ["PASS"]))

    def test_a_facets_file_beside_the_workflows_overrides_the_factorys(self):
        (self.root / "workflows" / "facets.json").write_text(json.dumps(self.KITCHEN), encoding="utf-8")
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(lines, ['workflow.json: facet "function" is "operations", not one of pastry, bread',
                                 'workflow.json: facet "process" is not declared; the facets are function'])
        self.set_facets({"function": "pastry"})
        self.assertEqual(self.check(), (0, ["PASS"]))

    def test_a_folder_without_its_own_facets_file_uses_the_factorys(self):
        (self.root / "workflows" / "facets.json").write_text(json.dumps(self.KITCHEN), encoding="utf-8")
        elsewhere = self.sibling("other-quotes", parent="elsewhere")
        self.assertEqual(self.check(elsewhere), (0, ["PASS"]))
        self.set_facets({"function": "pastry"}, elsewhere)
        code, lines = self.check(elsewhere)
        self.assertEqual(code, 1)
        self.assertEqual(lines, ['workflow.json: facet "function" is "pastry", not one of ' + self.FUNCTIONS])

    def test_a_facets_file_that_cant_be_read_fails_the_facet_check(self):
        for text, why in (("{ half a file", "can't be read"), ("{}", "declares no facets")):
            with self.subTest(why=why):
                (self.root / "workflows" / "facets.json").write_text(text, encoding="utf-8")
                code, lines = self.check()
                self.assertEqual(code, 1)
                self.assertEqual(len(lines), 1, lines)
                self.assertTrue(lines[0].startswith("workflow.json: facets can't be checked: "), lines)
                self.assertIn(why, lines[0])

    def test_one_workflows_bad_facet_value_leaves_its_sibling_passing(self):
        other = self.sibling("other-quotes")
        self.set_facets({"function": "purchasing"}, other)
        self.assertEqual(self.check(other)[0], 1)
        self.assertEqual(self.check(), (0, ["PASS"]))

    # Chains: next names the workflows beside this one that take its approved output, and the check walks every
    # step after it. Most tests call the functions directly, with siblings that hold only a workflow.json, since
    # the walk reads nothing else; a few run the whole check.

    def bare(self, name, **fields):
        """A folder beside the fixture's holding only a workflow.json, as much of a workflow as the walk reads."""
        folder = self.root / "workflows" / name
        folder.mkdir(parents=True)
        manifest = {"name": name, "owner": "Operations lead", "approves": "Finance lead", "status": "live",
                    "runs": ["chat"], "restricted_data": "none"}
        manifest.update(fields)
        (folder / "workflow.json").write_text(json.dumps(manifest), encoding="utf-8")
        return folder

    def chain_lines(self, **changes):
        """check_chain's lines for the fixture once changes are made to its manifest."""
        self.set_manifest(**changes)
        return check_workflow.check_chain(self.folder.resolve(), self.manifest())

    def test_each_bad_shape_of_next_or_on_handoff_gives_one_line(self):
        for key, value in (("next", "supplier-setup"), ("next", []), ("next", {"supplier-setup": 1}),
                           ("next", None), ("next", ["supplier-setup", 3]), ("next", [""]), ("next", ["."]),
                           ("next", ["../supplier-setup"]), ("next", [".."]), ("next", ["a/b"]),
                           ("next", ["a\\b"]), ("next", ["C:x"]), ("next", ["supplier-setup", "C:x"]),
                           ("on_handoff", "later"), ("on_handoff", ""),
                           ("on_handoff", "Ask"), ("on_handoff", ["ask"]), ("on_handoff", None)):
            with self.subTest(key=key, value=value):
                found = check_workflow.check_manifest(self.folder.resolve(), dict(self.manifest(), **{key: value}))
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith("workflow.json: {} is ".format(key)), found)
        found = check_workflow.check_manifest(self.folder.resolve(), dict(self.manifest(), next="supplier-setup"))
        self.assertEqual(found, ["workflow.json: next is not a list of workflow names"])
        found = check_workflow.check_manifest(self.folder.resolve(), dict(self.manifest(), on_handoff="later"))
        self.assertEqual(found, ['workflow.json: on_handoff is "later", not one of ask, start'])

    def test_next_and_on_handoff_in_their_shapes_pass_the_manifest_check(self):
        for changes in ({"next": ["supplier-setup"]}, {"next": ["a", "b"], "on_handoff": "ask"},
                        {"on_handoff": "start"}, {}):
            with self.subTest(changes=changes):
                self.assertEqual(check_workflow.check_manifest(self.folder.resolve(),
                                                               dict(self.manifest(), **changes)), [])

    def test_a_next_of_the_wrong_shape_is_never_walked(self):
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "workflow.json").write_text(json.dumps({"name": "outside", "status": "retired"}), encoding="utf-8")
        for value in (["../outside"], "outside", ["supplier-setup", 3]):
            with self.subTest(value=value):
                self.assertEqual(self.chain_lines(next=value), [])

    def test_a_chain_step_that_is_not_a_workflow_fails_naming_it(self):
        (self.root / "workflows" / "no-manifest").mkdir()
        (self.root / "workflows" / "not-json").mkdir()
        (self.root / "workflows" / "not-json" / "workflow.json").write_text("{ half", encoding="utf-8")
        for name in ("supplier-setup", "no-manifest", "not-json"):
            with self.subTest(name=name):
                self.assertEqual(self.chain_lines(next=[name]), [
                    "workflow.json: chain check-workflow -> {0}: {0} is not a workflow beside check-workflow"
                    .format(name)])

    def test_a_missing_step_further_down_the_chain_is_named_with_its_path(self):
        self.bare("supplier-setup", next=["supplier-archive"])
        self.assertEqual(self.chain_lines(next=["supplier-setup"]), [
            "workflow.json: chain check-workflow -> supplier-setup -> supplier-archive: supplier-archive is not a "
            "workflow beside supplier-setup"])

    def test_a_retired_chain_step_fails_and_the_walk_stops_there(self):
        self.bare("supplier-setup", status="retired", next=["supplier-archive"])
        self.assertEqual(self.chain_lines(next=["supplier-setup"]), [
            "workflow.json: chain check-workflow -> supplier-setup: supplier-setup is retired"])

    def test_a_chain_that_names_itself_loops_back(self):
        self.assertEqual(self.chain_lines(next=["check-workflow"]), [
            "workflow.json: chain check-workflow -> check-workflow loops back"])

    def test_a_chain_loop_back_to_this_workflow_is_named(self):
        self.bare("supplier-setup", next=["check-workflow"])
        self.assertEqual(self.chain_lines(next=["supplier-setup"]), [
            "workflow.json: chain check-workflow -> supplier-setup -> check-workflow loops back"])

    def test_a_chain_loop_downstream_is_named_alone_and_once(self):
        self.bare("b", next=["c"])
        self.bare("c", next=["b"])
        self.assertEqual(self.chain_lines(next=["b"]), ["workflow.json: chain b -> c -> b loops back"])
        self.assertEqual(self.chain_lines(next=["b", "c", "b"]), ["workflow.json: chain b -> c -> b loops back"])

    def test_a_chain_of_good_steps_passes(self):
        self.bare("b", next=["c", "d"])
        self.bare("c", next=["d"])
        self.bare("d")
        self.assertEqual(self.chain_lines(next=["b", "c"], on_handoff="start"), [])

    def test_a_reached_steps_bad_next_is_left_to_its_own_check(self):
        self.bare("b", next="c")
        self.bare("c", status="retired")
        self.assertEqual(self.chain_lines(next=["b"]), [])

    def test_an_upstream_loop_out_of_the_chains_reach_leaves_it_passing(self):
        self.bare("x", next=["y"])
        self.bare("y", next=["x", "check-workflow"])
        self.bare("z", next=["ghost"], restricted_data="health")
        self.assertEqual(self.chain_lines(), [])
        self.bare("d")
        self.assertEqual(self.chain_lines(next=["d"]), [])

    def test_restricted_data_moved_to_a_workflow_that_doesnt_declare_it_fails_naming_both(self):
        self.bare("supplier-setup", restricted_data="none")
        self.assertEqual(self.chain_lines(restricted_data="personal", next=["supplier-setup"]), [
            "workflow.json: chain step check-workflow -> supplier-setup moves restricted data supplier-setup "
            "doesn't declare: personal"])

    def test_restricted_data_the_receiver_declares_passes(self):
        self.bare("supplier-setup", restricted_data="personal, health")
        self.assertEqual(self.chain_lines(restricted_data="personal", next=["supplier-setup"]), [])

    def test_restricted_categories_are_compared_as_exact_sets(self):
        for sent, kept, missing in (("health, personal", "personal", "health"),
                                    ("personal,health", " health , personal ", None),
                                    ("personal", "Personal", "personal"),
                                    ("payroll, personal, health", "none", "health, payroll, personal"),
                                    ("none", "none", None),
                                    ("none", "personal", None)):
            with self.subTest(sent=sent, kept=kept):
                shutil.rmtree(self.root / "workflows" / "b", ignore_errors=True)
                self.bare("b", restricted_data=kept)
                found = self.chain_lines(restricted_data=sent, next=["b"])
                if missing is None:
                    self.assertEqual(found, [])
                else:
                    self.assertEqual(found, ["workflow.json: chain step check-workflow -> b moves restricted data b "
                                             "doesn't declare: " + missing])
        self.assertEqual(check_workflow.categories("none"), set())
        self.assertIsNone(check_workflow.categories(None))

    def test_a_receiver_with_no_restricted_data_takes_none(self):
        self.bare("b")
        manifest = json.loads((self.root / "workflows" / "b" / "workflow.json").read_text(encoding="utf-8"))
        del manifest["restricted_data"]
        (self.root / "workflows" / "b" / "workflow.json").write_text(json.dumps(manifest), encoding="utf-8")
        self.assertEqual(self.chain_lines(restricted_data="personal", next=["b"]), [
            "workflow.json: chain step check-workflow -> b moves restricted data b doesn't declare: personal"])

    def test_restricted_steps_further_down_the_chain_are_checked(self):
        self.bare("b", restricted_data="personal", next=["c"])
        self.bare("c", restricted_data="none")
        self.assertEqual(self.chain_lines(next=["b"]), [
            "workflow.json: chain step b -> c moves restricted data c doesn't declare: personal"])

    def test_restricted_data_on_a_loops_closing_step_is_checked(self):
        self.bare("b", restricted_data="personal", next=["check-workflow"])
        self.assertEqual(self.chain_lines(next=["b"]), [
            "workflow.json: chain check-workflow -> b -> check-workflow loops back",
            "workflow.json: chain step b -> check-workflow moves restricted data check-workflow doesn't declare: "
            "personal"])

    def test_without_next_the_fixture_passes_whatever_its_siblings_chains_hold(self):
        self.assertNotIn("next", self.manifest())
        self.bare("x", next=["y"])
        self.bare("y", next=["x"])
        self.bare("z", next="check-workflow")
        self.bare("w", next=["check-workflow"], restricted_data="health")
        (self.root / "workflows" / "not-json").mkdir()
        (self.root / "workflows" / "not-json" / "workflow.json").write_text("{ half", encoding="utf-8")
        self.assertEqual(self.check(), (0, ["PASS"]))

    def test_a_broken_chain_fails_the_whole_check_with_one_line(self):
        self.set_manifest(next=["supplier-setup"])
        self.assertEqual(self.check(), (1, [
            "workflow.json: chain check-workflow -> supplier-setup: supplier-setup is not a workflow beside "
            "check-workflow"]))
        self.set_manifest(next="supplier-setup")
        self.assertEqual(self.check(), (1, [
            "workflow.json: next is not a list of workflow names"]))

    def test_a_restricted_step_fails_the_sender_and_leaves_the_receiver_passing(self):
        sender = self.sibling("intake-notes")
        data = json.loads((sender / "workflow.json").read_text(encoding="utf-8"))
        data.update(restricted_data="personal", next=["check-workflow"], on_handoff="ask")
        (sender / "workflow.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
        self.assertEqual(self.check(sender), (1, [
            "workflow.json: chain step intake-notes -> check-workflow moves restricted data check-workflow "
            "doesn't declare: personal"]))
        self.assertEqual(self.check(), (0, ["PASS"]))

    # Triggers

    BAD_SHAPES = ({}, {"schedule": "daily 09:00", "inbox": "*.pdf"}, {"cron": "0 9 * * *"}, "daily 09:00", None,
                  ["schedule"])
    BAD_SCHEDULES = ("daily 24:00", "daily 9:60", "daily 09:60", "daily 9:00", "Mon 09:00", "mon,xyz 09:00",
                     "mon, wed 09:00", "mon, 09:00", "hourly 09:00", "hourly :60", "hourly :5", "every day", "",
                     "daily 09:00\n", " daily 09:00", "daily 09:00 or so", 9, None)
    BAD_INBOXES = ("", "a/b", "a\\b", "..", "../x", 3, None)

    def trigger_lines(self, triggers, **changes):
        """check_manifest's lines for the fixture with these triggers, on a workflow that may be triggered."""
        manifest = dict(self.manifest(), runs=["chat", "schedule"], restricted_data="none", triggers=triggers)
        manifest.update(changes)
        return check_workflow.check_manifest(self.folder.resolve(), manifest)

    def test_every_trigger_form_passes(self):
        self.set_manifest(runs=["chat", "schedule"], restricted_data="none", triggers=[
            {"schedule": "daily 09:00"}, {"schedule": "weekdays 17:30"}, {"schedule": "mon,wed 09:00"},
            {"schedule": "sun 08:15"}, {"schedule": "hourly :30"}, {"inbox": "*.pdf"}])
        self.assertEqual(self.check(), (0, ["PASS"]))

    def test_trigger_times_at_the_edges_and_every_day_pass(self):
        for schedule in ("daily 00:00", "daily 23:59", "daily 19:00", "daily 20:00", "hourly :00", "hourly :59",
                         "mon,tue,wed,thu,fri,sat,sun 12:00"):
            with self.subTest(schedule=schedule):
                self.assertEqual(self.trigger_lines([{"schedule": schedule}]), [])

    def test_an_empty_triggers_list_passes_on_a_workflow_that_may_be_triggered(self):
        self.set_manifest(runs=["chat", "schedule"], restricted_data="none", triggers=[])
        self.assertEqual(self.check(), (0, ["PASS"]))

    def test_each_malformed_trigger_gives_one_line_naming_its_position(self):
        bad = ([(entry, "is ") for entry in self.BAD_SHAPES]
               + [({"schedule": value}, "schedule is ") for value in self.BAD_SCHEDULES]
               + [({"inbox": value}, "inbox is ") for value in self.BAD_INBOXES])
        for entry, says in bad:
            for position, triggers in enumerate(([entry], [{"inbox": "*.pdf"}, entry])):
                with self.subTest(entry=entry, position=position):
                    found = self.trigger_lines(triggers)
                    self.assertEqual(len(found), 1, found)
                    self.assertTrue(found[0].startswith(
                        "workflow.json: triggers[{}] {}".format(position, says)), found)

    def test_malformed_triggers_fail_the_run_each_on_its_own_line(self):
        entries = (list(self.BAD_SHAPES) + [{"schedule": value} for value in self.BAD_SCHEDULES]
                   + [{"inbox": value} for value in self.BAD_INBOXES])
        self.set_manifest(runs=["chat", "schedule"], restricted_data="none", triggers=entries)
        code, lines = self.check()
        self.assertEqual(code, 1)
        self.assertEqual([line.split("]")[0] for line in lines],
                         ["workflow.json: triggers[{}".format(n) for n in range(len(entries))])

    def test_a_bad_trigger_schedule_lists_the_forms(self):
        found = self.trigger_lines([{"schedule": "every day"}])
        self.assertEqual(found, ['workflow.json: triggers[0] schedule is "every day", not one of the forms '
                                 "daily HH:MM; weekdays HH:MM; mon,wed HH:MM; hourly :MM"])

    def test_triggers_that_is_not_a_list_fails_with_one_line(self):
        self.set_manifest(runs=["chat", "schedule"], restricted_data="none", triggers="daily 09:00")
        self.assertEqual(self.check(), (1, ["workflow.json: triggers is not a list"]))
        for value in (None, {"schedule": "daily 09:00"}):
            with self.subTest(value=value):
                self.assertEqual(self.trigger_lines(value), ["workflow.json: triggers is not a list"])

    def test_triggers_without_schedule_in_runs_fails(self):
        for triggers in ([{"schedule": "daily 09:00"}], []):
            with self.subTest(triggers=triggers):
                self.set_manifest(runs=["chat", "loop"], restricted_data="none", triggers=triggers)
                self.assertEqual(self.check(), (1, [
                    "workflow.json: triggers needs schedule in runs: a triggered run is a schedule run"]))
        # "schedule" is in the string "schedule", and a string is still no list of ways to run.
        self.assertNames(self.trigger_lines([], runs="schedule"), "a triggered run is a schedule run")

    def test_triggers_with_restricted_data_fails(self):
        says = 'workflow.json: triggers needs restricted_data "none": a triggered run has nobody watching'
        for triggers in ([{"inbox": "*.pdf"}], []):
            with self.subTest(triggers=triggers):
                self.set_manifest(runs=["chat", "schedule"], restricted_data="personal", triggers=triggers)
                code, lines = self.check()
                self.assertEqual(code, 1)
                self.assertIn(says, lines)

    def test_triggers_with_a_name_no_run_can_be_opened_for_fails(self):
        for name in ("Supplier-Terms", "supplier terms", "supplier.terms", "-terms", "t" * 65):
            with self.subTest(name=name):
                self.assertNames(self.trigger_lines([{"inbox": "*.pdf"}], name=name), "triggers needs a name of lowercase")

    def test_a_workflow_without_triggers_gets_no_trigger_line(self):
        self.assertNotIn("triggers", self.manifest())
        self.set_manifest(runs=["chat"], restricted_data="personal")
        self.assertEqual(self.check(), (0, ["PASS"]))

    def test_the_trigger_sentence_is_still_required_beside_triggers(self):
        self.assertIn('workflow.json: "trigger" is not a string', self.trigger_lines([], trigger=["daily 09:00"]))
        data = dict(self.manifest(), runs=["chat", "schedule"], triggers=[{"schedule": "daily 09:00"}])
        del data["trigger"]
        self.assertEqual(check_workflow.check_manifest(self.folder.resolve(), data),
                         ['workflow.json: no "trigger" key'])

    def test_a_downstream_workflows_bad_triggers_are_left_to_its_own_check(self):
        self.bare("supplier-setup", triggers="daily 09:00")
        self.set_manifest(next=["supplier-setup"])
        self.assertEqual(self.check(), (0, ["PASS"]))

    # Arguments

    def test_no_folder_prints_usage(self):
        done = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True, timeout=60, encoding="utf-8")
        self.assertEqual(done.returncode, 2)
        self.assertIn("check_workflow.py", done.stdout)

    def test_a_path_that_is_not_a_folder_fails(self):
        code, lines = self.check(self.root / "workflows" / "nothing-here")
        self.assertEqual(code, 1)
        self.assertNames(lines, "not a folder")


if __name__ == "__main__":
    unittest.main()
