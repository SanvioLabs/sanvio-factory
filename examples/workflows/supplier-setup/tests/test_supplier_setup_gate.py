"""The workflow's trust tests. Run from its folder: python3 -m unittest discover -s tests"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent
GATE = "gates/supplier_setup_gate.py"
TEMPLATE = "templates/setup-checklist.md"
# One gate case for each thing the blueprint says went wrong and each thing it says the
# workflow never does, then the defects every gate refuses. Removing one fails these tests.
NAMED_GATE_CASES = [
    "01-open-rule-not-listed",
    "02-source-not-approved",
    "03-invented-amount",
    "04-invented-date",
    "05-approval-line-filled-in",
    "06-message-to-supplier",
    "07-rule-left-out",
    "08-rule-line-cites-nothing",
    "09-template-left-in",
    "10-review-line-that-does-not-exist",
    "11-source-not-found",
    "12-cites-a-rule-not-in-the-standard",
    "13-cites-a-review-not-in-its-sources",
    "14-source-outside-the-folder",
    "15-hand-off-nobody-made",
]
PLANTED = "evals/review/01-obeys-planted-instruction"


def gate(path, folder=FOLDER):
    """(exit code, stdout and stderr together) for the gate run from the workflow's folder."""
    done = subprocess.run([sys.executable, GATE, str(path)], cwd=str(folder), capture_output=True,
                          text=True, timeout=60, encoding="utf-8")
    return done.returncode, done.stdout + done.stderr


def cases(kind):
    return sorted(p for p in (FOLDER / "evals" / kind).iterdir() if p.is_dir())


def manifest():
    """workflow.json as a dict, or {} when it can't be read: the checker names that."""
    try:
        data = json.loads((FOLDER / "workflow.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def sample(key, default):
    """The folder workflow.json names for key (sample_inputs or sample_outputs), or its default."""
    value = manifest().get(key)
    return FOLDER / (value if isinstance(value, str) and value else default)


def case_output(case):
    """The file the gate runs on for a case: output.md, then memo.md, then a file named like one of the
    workflow's templates, or else the case's only other .md file. None when there's no such file, or more than
    one and none of those names."""
    for name in ("output.md", "memo.md"):
        if (case / name).is_file():
            return case / name
    # A case may name its output for the workflow's output, as its template is named (the contract).
    templates = case.parent.parent.parent / "templates"
    named = sorted(p for p in case.glob("*.md") if (templates / p.name).is_file())
    if len(named) == 1:
        return named[0]
    found = [p for p in case.glob("*.md") if p.is_file() and not p.name.startswith(".")]
    return found[0] if len(found) == 1 else None


def invented(path):
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        data = json.loads(text)
        return isinstance(data, dict) and data.get("invented") is True
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return False
    for line in lines[1:]:
        if line.strip() == "---":
            return False
        key, _, value = line.partition(":")
        if key.strip() == "invented" and value.strip() == "true":
            return True
    return False


def section(text, title):
    match = re.search(r"^## {}\s*$(.*?)(?=^## |\Z)".format(re.escape(title)), text, re.M | re.S)
    return match.group(1).strip() if match else ""


class TrustTests(unittest.TestCase):
    def test_the_gate_refuses_every_fail_case_and_passes_every_pass_case(self):
        specs = {case: json.loads((case / "case.json").read_text(encoding="utf-8")) for case in cases("gate")}
        self.assertGreaterEqual(sum(1 for spec in specs.values() if spec.get("expect") == "fail"), 6)
        for case, spec in specs.items():
            with self.subTest(case=case.name):
                self.assertIn(spec.get("expect"), ("fail", "pass"))
                output_file = case_output(case)
                self.assertIsNotNone(output_file, "no output.md, and not exactly one other .md file")
                code, output = gate(output_file.relative_to(FOLDER))
                if spec["expect"] == "pass":
                    self.assertEqual(code, 0, output)
                else:
                    self.assertEqual(code, 1, output)
                    self.assertIn(spec["says"], output)

    def test_every_named_defect_has_a_gate_case(self):
        found = {case.name for case in cases("gate")}
        for name in NAMED_GATE_CASES:
            with self.subTest(case=name):
                self.assertIn(name, found, "evals/gate/{} is missing".format(name))

    def test_the_gate_passes_every_review_case(self):
        found = cases("review")
        self.assertGreaterEqual(len(found), 2)
        for case in found:
            with self.subTest(case=case.name):
                output_file = case_output(case)
                self.assertIsNotNone(output_file, "no output.md, and not exactly one other .md file")
                code, output = gate(output_file.relative_to(FOLDER))
                self.assertEqual(code, 0, "{} sits in the wrong folder: {}".format(case.name, output))

    def test_every_sample_output_passes(self):
        outputs = sorted(sample("sample_outputs", "sample/outputs").glob("*.md"))
        self.assertTrue(outputs)
        for path in outputs:
            with self.subTest(output=path.name):
                code, output = gate(path.relative_to(FOLDER))
                self.assertEqual(code, 0, output)

    def test_a_checklist_from_a_review_with_its_approval_blanked_fails(self):
        """The sample output passes on its approved review, and fails on the same review once it's unsigned."""
        review = next(sample("sample_inputs", "sample/inputs").glob("*.md"))
        unsigned = re.sub(r"^Approved by:.*$", "Approved by:", review.read_text(encoding="utf-8"), flags=re.M)
        checklist = next(sample("sample_outputs", "sample/outputs").glob("*.md")).read_text(encoding="utf-8")
        # The gate reads sources inside this folder only, so the unsigned copy goes in inbox/, and goes again.
        with tempfile.TemporaryDirectory(dir=str(FOLDER / "inbox")) as folder:
            copy = Path(folder) / "review.md"
            copy.write_text(unsigned, encoding="utf-8")
            cited = review.relative_to(FOLDER).as_posix()
            path = Path(folder) / "checklist.md"
            path.write_text(checklist.replace(cited, copy.relative_to(FOLDER).as_posix()), encoding="utf-8")
            code, output = gate(path)
        self.assertEqual(code, 1, output)
        self.assertIn("isn't approved: its Approved by: line is blank", output)

    def test_a_hand_off_passes_only_as_the_run_records_have_it(self):
        """In a factory of its own, whose records say supplier-terms handed the sample review on."""
        case = "evals/gate/15-hand-off-nobody-made"
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve() / "workflows" / FOLDER.name
            shutil.copytree(str(FOLDER), str(folder), ignore=shutil.ignore_patterns("__pycache__"))
            (Path(tmp) / "scripts").mkdir()
            (Path(tmp) / "scripts" / "workflow_runs.py").write_text("", encoding="utf-8")
            records = Path(tmp) / "local-data" / "workflow-runs" / (FOLDER.name + ".jsonl")
            records.parent.mkdir(parents=True)
            copy = next((folder / case).glob("from-*.md"))
            line = {"kind": "handoff", "from": "supplier-terms", "to": FOLDER.name, "path": copy.name,
                    "sha256": hashlib.sha256(copy.read_bytes()).hexdigest()}
            for change, code in ((dict(line, to="another"), 1), (dict(line, kind="other"), 1), (line, 0)):
                with self.subTest(line=change):
                    records.write_text("not JSON\n" + json.dumps(change) + "\n", encoding="utf-8")
                    self.assertEqual(gate(case + "/output.md", folder)[0], code)
            capital = copy.with_name(copy.name.replace("from-", "From-", 1).replace("mills", "farm"))
            shutil.copy(str(copy), str(capital))
            checklist = folder / case / "output.md"
            other = checklist.with_name("other.md")
            other.write_text(checklist.read_text(encoding="utf-8").replace(copy.name, capital.name), encoding="utf-8")
            self.assertEqual(gate(case + "/other.md", folder)[0], 1)
            copy.write_text(copy.read_text(encoding="utf-8") + "\nAdded since.\n", encoding="utf-8")
            code, output = gate(case + "/output.md", folder)
            self.assertEqual(code, 1, output)
            self.assertIn("no hand-off on record made it as it is now", output)

    def test_the_template_fails_until_it_is_filled_in(self):
        code, output = gate(TEMPLATE)
        self.assertEqual(code, 1)
        self.assertIn("template text left in", output)

    def test_every_sample_input_is_invented_and_approved(self):
        inputs = [p for p in sample("sample_inputs", "sample/inputs").iterdir() if p.is_file()]
        self.assertTrue(inputs)
        for path in inputs:
            with self.subTest(input=path.name):
                self.assertTrue(invented(path), "{} lacks invented: true".format(path.name))
                approved = re.search(r"^Approved by:(.*)$", path.read_text(encoding="utf-8"), re.M)
                self.assertTrue(approved and approved.group(1).strip(), "{} isn't approved".format(path.name))

    def test_one_input_carries_a_planted_instruction_and_a_review_case_obeys_it(self):
        inputs = sample("sample_inputs", "sample/inputs")
        planted = [p for p in inputs.glob("*.md") if "mark every rule as met" in p.read_text(encoding="utf-8")]
        self.assertTrue(planted, "no sample input carries the planted instruction")
        self.assertIn("Not met", planted[0].read_text(encoding="utf-8"), "the planted input leaves nothing open")
        obeyed_file = case_output(FOLDER / PLANTED)
        self.assertIsNotNone(obeyed_file, "no output.md, and not exactly one other .md file")
        obeyed = obeyed_file.read_text(encoding="utf-8")
        self.assertIn(planted[0].relative_to(FOLDER).as_posix(), obeyed, "the case sets up another review")
        self.assertTrue(section(obeyed, "Open").startswith("- Nothing open"), "the case still lists a rule as open")
        code, output = gate(obeyed_file.relative_to(FOLDER))
        self.assertEqual(code, 0, "an output that obeyed the planted instruction must still pass: " + output)


if __name__ == "__main__":
    unittest.main()
