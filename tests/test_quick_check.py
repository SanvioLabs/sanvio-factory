"""Run with: python3 -m unittest discover -s tests"""
import contextlib
import io
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import quick_check  # noqa: E402 (the import needs scripts/ on the path first)

PASSES = [sys.executable, "-c", "pass"]
# It reports on stderr, as unittest does, so its output only shows if stderr is kept.
FAILS = [sys.executable, "-c", "import sys; sys.stderr.write('it broke here\\n'); sys.exit(1)"]
WARNS = [sys.executable, "-c", "print('PASS fine'); print('WARN mods: older'); print('     note: run this'); "
         "print('PASS also fine')"]


# What check_setup.py prints, in its own form: a line an item, with the fix or note indented under it.
SETUP_PASSING = ["PASS python: 3.12", "WARN mods: older", "     note: run this", "PASS links: all work"]
SETUP_FAILING = SETUP_PASSING + ["FAIL hook: off", "     fix: switch it on"]


def run(parts, argv=()):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = quick_check.main(list(argv), parts=parts)
    return code, out.getvalue()


def prints(lines, code=0):
    """A stand-in part that prints these lines and exits with this code."""
    return [sys.executable, "-c", "import sys; print(sys.argv[1]); sys.exit(int(sys.argv[2]))",
            "\n".join(lines), str(code)]


def records(log, name, code=0):
    """A stand-in part that adds its name to the log each time it runs, then exits with this code."""
    return [sys.executable, "-c",
            "import sys; open(sys.argv[1], 'a').write(sys.argv[2] + '\\n'); sys.exit(int(sys.argv[3]))",
            str(log), name, str(code)]


class QuickCheck(unittest.TestCase):
    def test_a_failing_part_doesnt_stop_the_others_and_fails_the_run(self):
        code, out = run([("first", PASSES), ("broken", FAILS), ("last", PASSES)])
        self.assertEqual(code, 1)
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("PASS first"))
        self.assertTrue(any(line.startswith("FAIL broken") for line in lines))
        self.assertTrue(any(line.startswith("PASS last") for line in lines))
        self.assertIn("it broke here", out)
        self.assertRegex(lines[-1], r"^2 of 3 parts passed in \d+\.\d seconds$")

    def test_every_part_passing_exits_0(self):
        code, out = run([("one", PASSES), ("two", PASSES)])
        self.assertEqual(code, 0)
        self.assertRegex(out.splitlines()[-1], r"^2 of 2 parts passed in \d+\.\d seconds$")

    def test_a_passing_part_shows_its_warnings_and_nothing_else(self):
        code, out = run([("setup", WARNS)])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("PASS setup"))
        self.assertIn("WARN mods: older", out)
        self.assertIn("note: run this", out)
        self.assertNotIn("fine", out)

    def test_a_command_that_cant_start_fails_its_part(self):
        code, out = run([("gone", [str(ROOT / "no-such-command")]), ("after", PASSES)])
        self.assertEqual(code, 1)
        self.assertIn("FAIL gone", out)
        self.assertIn("PASS after", out)


class ShowSetup(unittest.TestCase):
    FLAG = ["--show-setup"]

    def runs(self, setup_code):
        """(exit code, the names of the parts that ran, in order) with the flag."""
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "ran.txt"
            code, _ = run([("setup", records(log, "setup", setup_code)), ("links", records(log, "links")),
                           ("tests", records(log, "tests"))], self.FLAG)
            return code, log.read_text(encoding="utf-8").splitlines()

    def test_each_part_runs_once_when_all_pass(self):
        self.assertEqual(self.runs(0), (0, ["setup", "links", "tests"]))

    def test_each_part_runs_once_when_setup_fails(self):
        self.assertEqual(self.runs(1), (1, ["setup", "links", "tests"]))

    def test_every_setup_line_shows_once_as_printed(self):
        for name, lines, code in (("PASS", SETUP_PASSING, 0), ("FAIL", SETUP_FAILING, 1)):
            with self.subTest(setup=name):
                got, out = run([("setup", prints(lines, code)), ("links", PASSES)], self.FLAG)
                self.assertEqual(got, code)
                printed = out.splitlines()
                self.assertRegex(printed[0], r"^" + name + r" setup \(\d+\.\ds\)$")
                self.assertEqual(printed[1:1 + len(lines)], lines)
                for line in lines:
                    self.assertEqual(out.count(line.strip()), 1, line)

    def test_a_later_part_failing_fails_the_run(self):
        code, out = run([("setup", prints(SETUP_PASSING)), ("links", FAILS), ("tests", PASSES)], self.FLAG)
        self.assertEqual(code, 1)
        self.assertRegex(out.splitlines()[-1], r"^2 of 3 parts passed in ")

    def test_the_other_parts_print_as_they_do_without_it(self):
        code, out = run([("setup", PASSES), ("links", prints(["PASS ordinary", "WARN odd"]))], self.FLAG)
        self.assertEqual(code, 0)
        self.assertNotIn("ordinary", out)
        self.assertIn("    WARN odd", out.splitlines())
        code, out = run([("setup", PASSES), ("links", prints(["broken link"], 1))], self.FLAG)
        self.assertEqual(code, 1)
        self.assertIn("    broken link", out.splitlines())

    def test_without_it_setup_stays_short_and_indented(self):
        code, out = run([("setup", prints(SETUP_PASSING))])
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines()[1:-1], ["    WARN mods: older", "         note: run this"])
        code, out = run([("setup", prints(SETUP_FAILING, 1))])
        self.assertEqual(code, 1)
        self.assertEqual(out.splitlines()[1:-1], ["    " + line for line in SETUP_FAILING])


class Parts(unittest.TestCase):
    def test_the_quick_list_is_these_modules_in_this_order(self):
        self.assertEqual(quick_check.MODULES, (
            "test_check_setup", "test_skills", "test_steering", "test_tickets", "test_link_files", "test_gate",
            "test_pre_commit", "test_plugins", "test_mod_versions", "test_changelog", "test_names",
            "test_old_names", "test_check_blueprint"))

    def test_each_module_is_a_test_file(self):
        for module in quick_check.MODULES:
            with self.subTest(module=module):
                self.assertTrue((ROOT / "tests" / (module + ".py")).is_file())

    def test_it_doesnt_run_its_own_tests(self):
        self.assertNotIn("test_quick_check", quick_check.MODULES)

    def test_it_runs_the_setup_check_the_link_check_and_the_modules(self):
        commands = [" ".join(command) for _, command in quick_check.default_parts()]
        self.assertTrue(any(re.search(r"scripts/check_setup\.py$", command) for command in commands))
        self.assertTrue(any(command.endswith("scripts/link_files.py --check") for command in commands))
        tests = [command for _, command in quick_check.default_parts() if "unittest" in command]
        self.assertEqual(len(tests), 1)
        self.assertEqual(tests[0][-len(quick_check.MODULES):], ["tests." + m for m in quick_check.MODULES])

    def test_help_prints_usage_and_runs_no_part(self):
        result = subprocess.run([sys.executable, str(ROOT / "scripts" / "quick_check.py"), "--help"],
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0)
        self.assertIn("usage:", result.stdout)
        self.assertNotIn("parts passed", result.stdout)


if __name__ == "__main__":
    unittest.main()
