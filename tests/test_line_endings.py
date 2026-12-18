"""Run with: python3 -m unittest discover -s tests

Text files check out with LF on Windows too (#1074). Git for Windows sets
core.autocrlf=true system-wide, which without a .gitattributes rule writes every
text file with CRLF, and sh then stops on the shell scripts' `case ... in\\r`.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Keep the person's own git config, and any repo a calling hook points at, out of these runs.
ISOLATED = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
ISOLATED.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

ATTRIBUTES = b"* text=auto eol=lf\n"
SCRIPTS = [
    ".claude/hooks/python.sh",
    ".githooks/pre-commit",
    "bin/factory",
    "examples/context-connector/demo.sh",
    "skills/review-ticket/scripts/run-fixtures.sh",
]
RUN_SH = b'#!/bin/sh\ncase "$1" in\n  *) echo ok ;;\nesac\n'
BLOB = b"\x00\x01binary\r\n\x00\xff\r\nend\n"


def git(cwd, *args):
    result = subprocess.run(["git", *args], cwd=str(cwd), env=ISOLATED,
                            capture_output=True, text=True, encoding="utf-8")
    if result.returncode != 0:
        raise AssertionError("git %s failed: %s" % (" ".join(args), result.stderr))
    return result.stdout


class RepoLineEndings(unittest.TestCase):
    def test_scripts_check_out_lf(self):
        out = git(ROOT, "check-attr", "eol", "--", *SCRIPTS)
        lines = out.splitlines()
        self.assertEqual(len(lines), len(SCRIPTS), out)
        for line in lines:
            self.assertTrue(line.endswith(": eol: lf"), line)

    def test_index_has_no_crlf(self):
        out = git(ROOT, "ls-files", "--eol")
        bad = [line for line in out.splitlines()
               if line.split()[0] in ("i/crlf", "i/mixed")]
        self.assertEqual(bad, [])


class AutocrlfClone(unittest.TestCase):
    """A clone made with core.autocrlf=true, as Git for Windows makes one."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)

    def clone(self, with_attributes):
        src = self.base / "src"
        src.mkdir()
        git(src, "init", "-q")
        if with_attributes:
            (src / ".gitattributes").write_bytes(ATTRIBUTES)
        (src / "run.sh").write_bytes(RUN_SH)
        (src / "blob.bin").write_bytes(BLOB)
        git(src, "add", "-A")
        git(src, "-c", "user.name=Test", "-c", "user.email=test@example.com",
            "commit", "-q", "-m", "files")
        dst = self.base / "dst"
        git(self.base, "-c", "core.autocrlf=true", "clone", "-q", str(src), str(dst))
        return dst

    def test_autocrlf_checkout_keeps_lf(self):
        if shutil.which("sh") is None:
            self.skipTest("no sh on this machine to run the checked-out script")
        dst = self.clone(with_attributes=True)
        self.assertNotIn(b"\r", (dst / "run.sh").read_bytes())
        result = subprocess.run(["sh", "run.sh"], cwd=str(dst), env=ISOLATED,
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")
        # The rule leaves a binary file as it was committed.
        self.assertEqual((dst / "blob.bin").read_bytes(), BLOB)

    def test_without_attributes_autocrlf_writes_crlf(self):
        # The control: without the rule this git writes CRLF, so the test above
        # passes because of .gitattributes, not because of this machine's git.
        dst = self.clone(with_attributes=False)
        self.assertIn(b"\r\n", (dst / "run.sh").read_bytes())


if __name__ == "__main__":
    unittest.main()
