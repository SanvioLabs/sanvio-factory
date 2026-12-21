"""The workflow's trust tests. Run from its folder: python3 -m unittest discover -s tests"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent
GATE = "gates/check_workflow_gate.py"
TEMPLATE = "templates/quote-review.md"


def gate(path):
    """(exit code, stdout and stderr together) for the gate run from the workflow's folder."""
    done = subprocess.run([sys.executable, GATE, str(path)], cwd=str(FOLDER), capture_output=True,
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

    def test_the_template_fails_until_it_is_filled_in(self):
        code, output = gate(TEMPLATE)
        self.assertEqual(code, 1)
        self.assertIn("template text left in", output)

    def test_every_sample_input_is_invented(self):
        inputs = [p for p in sample("sample_inputs", "sample/inputs").iterdir() if p.is_file()]
        self.assertTrue(inputs)
        for path in inputs:
            with self.subTest(input=path.name):
                self.assertTrue(invented(path), "{} lacks invented: true".format(path.name))


if __name__ == "__main__":
    unittest.main()
