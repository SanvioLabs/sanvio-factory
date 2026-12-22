"""Run with: python3 -m unittest discover -s tests

Every worked workflow in examples/workflows/ passes scripts/check_workflow.py, the
supplier-terms example is the one the plan describes, supplier-setup takes its
hand-off, and the build-workflow skill names what stops it and what proves it's done.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples" / "workflows"
BLUEPRINTS = ROOT / "examples" / "blueprints"
CHECK = ROOT / "scripts" / "check_workflow.py"
SKILL = ROOT / "skills" / "build-workflow" / "SKILL.md"
SUPPLIER_TERMS = EXAMPLES / "supplier-terms"
SUPPLIER_SETUP = EXAMPLES / "supplier-setup"
# Two or more capitalised words in a row: how a person's or a company's name reads.
NAME = re.compile(r"\b[A-Z][a-z]+(?: [A-Z][a-z]+)+\b")
# The harness's own names, in the gate's licence line. Every other name comes from the blueprint.
HARNESS_NAMES = ["Sanvio Factory", "Sanvio Labs"]


def workflow_folders(root):
    """The folders failures() checks: root's own subfolders, and nothing else."""
    return sorted(p for p in Path(root).iterdir() if p.is_dir() and not p.name.startswith((".", "__")))


def failures(root, only=None):
    """{folder name: what the check printed} for each folder in root whose check doesn't print PASS.

    Only root's own subfolders are checked, or only the one named `only`: a loose file such as a
    README is skipped, and nothing outside root (people's own workflows/, the tests' fixtures) is
    looked at.
    """
    found = {}
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    for folder in workflow_folders(root):
        if only is not None and folder.name != only:
            continue
        done = subprocess.run([sys.executable, str(CHECK), str(folder)], capture_output=True, text=True,
                              timeout=600, env=env, encoding="utf-8")
        output = done.stdout + done.stderr
        if done.returncode != 0 or done.stdout.strip() != "PASS":
            found[folder.name] = output
    return found


def snapshot(root):
    """{path under root: its SHA-256, or "dir"}, so a test can show nothing under root changed."""
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "dir"
            for p in Path(root).rglob("*") if "__pycache__" not in p.parts}


def is_part_of(words, names):
    """True when words, a list, run in that order inside one of the names."""
    phrase = " {} ".format(" ".join(words))
    return bool(words) and any(phrase in " {} ".format(name) for name in names)


class ExampleWorkflows(unittest.TestCase):
    def test_every_example_workflow_passes_the_check(self):
        self.assertTrue(workflow_folders(EXAMPLES), "examples/workflows/ holds no workflow, so nothing shows one passing")
        self.assertEqual(failures(EXAMPLES), {})

    def test_every_example_still_passes_in_the_other_shapes_the_contract_allows(self):
        """A workflow built from an example keeps its own tests passing when it renames a case's output,
        adds a clean gate case, or keeps its samples in folders workflow.json names. Every example is copied
        side by side, as in the repo, so a chain's `next` resolves; only the one under test is changed and
        checked."""
        for example in workflow_folders(EXAMPLES):
            with self.subTest(example=example.name), tempfile.TemporaryDirectory() as tmp:
                shutil.copytree(BLUEPRINTS, Path(tmp) / "blueprints")
                for each in workflow_folders(EXAMPLES):
                    shutil.copytree(each, Path(tmp) / "workflows" / each.name,
                                    ignore=shutil.ignore_patterns("__pycache__"))
                folder = Path(tmp) / "workflows" / example.name
                for old, new in (("sample/inputs/", "sample/given/"), ("sample/outputs/", "sample/made/")):
                    (folder / old).rename(folder / new)
                    for path in sorted((folder / "evals").rglob("*")) + sorted((folder / "sample").rglob("*")):
                        if path.is_file() and old in path.read_text(encoding="utf-8"):
                            path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
                manifest = json.loads((folder / "workflow.json").read_text(encoding="utf-8"))
                manifest.update(sample_inputs="sample/given", sample_outputs="sample/made")
                (folder / "workflow.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
                for kind in ("gate", "review"):
                    first = sorted(p for p in (folder / "evals" / kind).iterdir() if p.is_dir())[0]
                    (first / "output.md").rename(first / "draft.md")
                clean = folder / "evals" / "gate" / "99-clean-output"
                clean.mkdir()
                (clean / "case.json").write_text('{"expect": "pass", "why": "A finished output the gate lets through."}', encoding="utf-8")
                shutil.copy(sorted((folder / "sample" / "made").glob("*.md"))[0], clean / "finished.md")
                self.assertEqual(failures(folder.parent, only=example.name), {})


class SupplierTermsExample(unittest.TestCase):
    def test_its_manifest_is_a_draft_that_runs_in_chat_and_the_loop(self):
        manifest = json.loads((SUPPLIER_TERMS / "workflow.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["blueprint"], "../../blueprints/supplier-terms.md")
        self.assertEqual(manifest["runs"], ["chat", "loop"])
        self.assertEqual(manifest["status"], "draft")
        self.assertEqual(manifest["restricted_data"], "none")
        self.assertEqual((SUPPLIER_TERMS / manifest["blueprint"]).resolve(), BLUEPRINTS / "supplier-terms.md")

    def test_it_names_no_one_the_blueprint_does_not(self):
        allowed = NAME.findall((BLUEPRINTS / "supplier-terms.md").read_text(encoding="utf-8")) + HARNESS_NAMES
        for name in ("Juniper Bakery", "Maya Okafor", "Tom Reyes"):
            self.assertIn(name, allowed)
        files = [p for p in SUPPLIER_TERMS.rglob("*") if p.is_file() and p.suffix in (".md", ".json", ".py")]
        self.assertTrue(files)
        for path in files:
            for found in NAME.findall(path.read_text(encoding="utf-8")):
                words = found.split()
                # A capitalised word that starts a sentence ("Dear", "Only") may lead into a name.
                with self.subTest(file=path.relative_to(SUPPLIER_TERMS).as_posix(), name=found):
                    self.assertTrue(is_part_of(words, allowed) or is_part_of(words[1:], allowed),
                                    "{} isn't a name the blueprint uses".format(found))

    def test_the_names_check_catches_a_new_name(self):
        allowed = NAME.findall((BLUEPRINTS / "supplier-terms.md").read_text(encoding="utf-8")) + HARNESS_NAMES
        for found in ("Sarah Chen", "Dear Sarah Chen", "Hollow Oak Bakery"):
            words = found.split()
            self.assertFalse(is_part_of(words, allowed) or is_part_of(words[1:], allowed), found)


class SupplierSetupExample(unittest.TestCase):
    def manifest(self, folder):
        return json.loads((folder / "workflow.json").read_text(encoding="utf-8"))

    def test_its_manifest_is_a_finance_drafting_workflow_that_takes_a_hand_off(self):
        manifest = self.manifest(SUPPLIER_SETUP)
        self.assertEqual(manifest["facets"], {"function": "finance", "process": "drafting"})
        self.assertEqual(manifest["restricted_data"], "none")
        self.assertEqual(manifest["inputs"], "inbox/")
        self.assertTrue((SUPPLIER_SETUP / "inbox").is_dir())
        self.assertEqual(manifest["runs"], ["chat", "loop", "schedule"])
        self.assertEqual(manifest["triggers"], [{"inbox": "from-supplier-terms-*"}])
        self.assertEqual(manifest["status"], "draft")
        self.assertEqual(manifest["blueprint"], "../../blueprints/supplier-setup.md")
        self.assertEqual((SUPPLIER_SETUP / manifest["blueprint"]).resolve(), BLUEPRINTS / "supplier-setup.md")
        self.assertNotIn("source", manifest)

    def test_supplier_terms_still_has_no_schedule_and_no_triggers(self):
        terms = self.manifest(SUPPLIER_TERMS)
        self.assertNotIn("schedule", terms["runs"])
        self.assertNotIn("triggers", terms)

    def test_supplier_terms_hands_on_to_it_and_nothing_else_names_next(self):
        self.assertEqual(self.manifest(SUPPLIER_TERMS)["next"], ["supplier-setup"])
        for name in ("event-contacts", "supplier-setup"):
            with self.subTest(workflow=name):
                self.assertNotIn("next", self.manifest(EXAMPLES / name))

    def test_a_hand_off_from_supplier_terms_would_land_in_its_inbox_and_changes_nothing(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import workflow_runs
        before = snapshot(EXAMPLES)
        planned = workflow_runs.check_handoff(str(EXAMPLES), "supplier-terms", self.manifest(SUPPLIER_TERMS),
                                              "supplier-terms-20261219T120000000000", Path("out/x.md"))
        self.assertEqual(len(planned), 1)
        receiver, _, target = planned[0]
        self.assertEqual(receiver, "supplier-setup")
        self.assertEqual(Path(target).parent.resolve(), (SUPPLIER_SETUP / "inbox").resolve())
        self.assertEqual(snapshot(EXAMPLES), before)

    def test_it_names_no_one_the_blueprint_does_not(self):
        allowed = NAME.findall((BLUEPRINTS / "supplier-setup.md").read_text(encoding="utf-8")) + HARNESS_NAMES
        for name in ("Juniper Bakery", "Maya Okafor", "Tom Reyes", "Hollow Oak Mills"):
            self.assertIn(name, allowed)
        files = [p for p in SUPPLIER_SETUP.rglob("*") if p.is_file() and p.suffix in (".md", ".json", ".py")]
        self.assertTrue(files)
        for path in files:
            for found in NAME.findall(path.read_text(encoding="utf-8")):
                words = found.split()
                with self.subTest(file=path.relative_to(SUPPLIER_SETUP).as_posix(), name=found):
                    self.assertTrue(is_part_of(words, allowed) or is_part_of(words[1:], allowed),
                                    "{} isn't a name the blueprint uses".format(found))


class TheHelper(unittest.TestCase):
    """A copy of the example and its chain partner in a throwaway folder, laid out as in the repo so their
    blueprints and supplier-terms' `next` resolve."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.root = self.tmp / "examples" / "workflows"
        self.copy = self.root / "supplier-terms"
        self.partner = self.root / "supplier-setup"
        shutil.copytree(SUPPLIER_TERMS, self.copy, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(SUPPLIER_SETUP, self.partner, ignore=shutil.ignore_patterns("__pycache__"))
        (self.tmp / "examples" / "blueprints").mkdir()
        for name in ("supplier-terms.md", "supplier-setup.md"):
            shutil.copy(BLUEPRINTS / name, self.tmp / "examples" / "blueprints" / name)

    def test_the_untouched_copy_passes(self):
        self.assertEqual(failures(self.root), {})

    def test_a_copy_with_a_gate_case_removed_fails(self):
        shutil.rmtree(self.copy / "evals" / "gate" / "01-renewal-clause-missed")
        found = failures(self.root)
        self.assertEqual(list(found), ["supplier-terms"])
        self.assertIn("test_every_named_defect_has_a_gate_case", found["supplier-terms"])

    def test_a_loose_file_in_the_root_is_not_a_workflow(self):
        (self.root / "README.md").write_text("# Worked workflows\n", encoding="utf-8")
        self.assertEqual(workflow_folders(self.root), [self.partner, self.copy])
        self.assertEqual(failures(self.root), {})

    def test_it_never_looks_in_workflows_or_the_fixtures(self):
        # Record every folder failures() hands to the check, without running it.
        checked = []

        def record(command, **kwargs):
            checked.append(Path(command[2]))
            return subprocess.CompletedProcess(command, 0, "PASS\n", "")

        with mock.patch("subprocess.run", side_effect=record):
            self.assertEqual(failures(EXAMPLES), {})
        visible = {p for p in EXAMPLES.iterdir() if p.is_dir() and not p.name.startswith((".", "__"))}
        self.assertTrue(visible)
        self.assertEqual(set(checked), visible)
        for folder in checked:
            with self.subTest(folder=str(folder)):
                self.assertEqual(folder.parent, EXAMPLES)
                for elsewhere in (ROOT / "workflows", ROOT / "tests" / "fixtures"):
                    self.assertNotIn(elsewhere, folder.parents)


class BuildWorkflowSkill(unittest.TestCase):
    def setUp(self):
        self.text = SKILL.read_text(encoding="utf-8")

    def test_it_stops_on_either_key(self):
        for key in ("`outcome`", "`standard_status`", "`build`", "`written`", "`write-standard`", "`no-fit`"):
            self.assertIn(key, self.text)

    def test_it_never_overwrites_a_workflow(self):
        self.assertIn("exists already", self.text)

    def test_it_is_done_only_when_the_check_prints_pass(self):
        self.assertIn("check_workflow.py", self.text)
        self.assertIn("python3 scripts/check_workflow.py workflows/<name>", self.text)
        self.assertIn("only when it prints `PASS`", self.text)

    def test_it_never_edits_what_it_is_checked_against(self):
        self.assertIn("Never edit the blueprint", self.text)


if __name__ == "__main__":
    unittest.main()
