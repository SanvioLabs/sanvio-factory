"""Run with: python3 -m unittest tests.test_windows_suite"""
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import windows_suite  # noqa: E402 (the import needs scripts/ on the path first)

# Made-up unittest -v output: three results, one with its docstring on its own line, two tracebacks.
OUTPUT = """test_a (test_x.TestOne.test_a) ... ok
test_b (test_x.TestOne.test_b)
Says what b checks. ... FAIL
test_c (test_x.TestTwo.test_c) ... ERROR
test_d (test_x.TestTwo.test_d) ... skipped 'needs a Mac'

======================================================================
FAIL: test_b (test_x.TestOne.test_b)
Says what b checks.
----------------------------------------------------------------------
Traceback (most recent call last):
  File "C:\\\\a\\\\tests\\\\test_x.py", line 3, in test_b
AssertionError: 'C:\\\\Users\\\\r\\\\x' != '/tmp/y'

======================================================================
ERROR: test_c (test_x.TestTwo.test_c)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "C:\\\\a\\\\tests\\\\test_x.py", line 9, in test_c
AttributeError: module 'os' has no attribute 'setsid'

----------------------------------------------------------------------
Ran 4 tests in 0.010s

FAILED (failures=1, errors=1, skipped=1)
"""


class Read(unittest.TestCase):
    def test_it_counts_each_kind_of_result_a_docstring_line_included(self):
        seen = windows_suite.read(OUTPUT)
        self.assertEqual((seen["counts"]["ok"], seen["counts"]["FAIL"], seen["counts"]["ERROR"],
                          seen["counts"]["skipped"]), (1, 1, 1, 1))
        self.assertTrue(seen["finished"])

    def test_each_failure_carries_its_traceback_s_last_line_with_paths_taken_out(self):
        failures = windows_suite.read(OUTPUT)["failures"]
        self.assertEqual(failures, [
            ("FAIL", "test_b (test_x.TestOne.test_b)", "AssertionError: '<path>' != '<path>'"),
            ("ERROR", "test_c (test_x.TestTwo.test_c)", "AttributeError: module 'os' has no attribute 'setsid'")])

    def test_a_run_cut_off_says_so_and_names_the_test_it_was_in(self):
        seen = windows_suite.read("test_a (test_x.T.test_a) ... ok\ntest_hang (test_x.T.test_hang) ... ")
        self.assertFalse(seen["finished"])
        self.assertEqual(seen["last"], "test_hang (test_x.T.test_hang)")


class Cause(unittest.TestCase):
    def test_numbers_and_addresses_dont_split_one_cause_in_two(self):
        self.assertEqual(windows_suite.cause("x\nOSError: [WinError 1234] at 0xdeadbeef"),
                         windows_suite.cause("y\nOSError: [WinError 5678] at 0x0badf00d"))

    def test_an_empty_traceback_still_has_a_cause(self):
        self.assertEqual(windows_suite.cause("  \n"), "(no traceback)")


class Pieces(unittest.TestCase):
    def test_a_small_module_runs_whole_and_a_large_one_by_class_each_class_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            tests = Path(tmp)
            (tests / "test_small.py").write_text("class A(object):\n    pass\n", encoding="utf-8")
            many = "".join("class T{}(object):\n    pass\n".format(n) for n in range(windows_suite.SPLIT_OVER + 5))
            (tests / "test_big.py").write_text(many, encoding="utf-8")
            got = windows_suite.pieces(tests)
        names = [name for name, _ in got]
        self.assertIn("test_small", names)
        self.assertEqual(len([n for n in names if n.startswith("test_big[")]), windows_suite.SHARDS)
        keys = [arg for name, args in got if name.startswith("test_big[") for arg in args if arg.startswith("test_big.T")]
        self.assertEqual(sorted(keys), sorted("test_big.T{}.".format(n) for n in range(windows_suite.SPLIT_OVER + 5)))
        self.assertEqual(dict(got)["test_small"], ["-p", "test_small.py"])


    def test_a_class_past_tests_per_piece_runs_in_pieces_of_its_own_each_test_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            tests = Path(tmp)
            count = windows_suite.TESTS_PER_PIECE * 2 + 1
            body = "".join("    def test_{}(self):\n        pass\n".format(n) for n in range(count))
            small = "".join("class T{}(unittest.TestCase):\n    def test_x(self):\n        pass\n".format(n)
                            for n in range(windows_suite.SPLIT_OVER))
            mixin = "class Mixed(Base, unittest.TestCase):\n" + body
            (tests / "test_big.py").write_text("import unittest\nclass Huge(unittest.TestCase):\n" + body + small
                                               + mixin, encoding="utf-8")
            got = dict(windows_suite.pieces(tests))
        own = [name for name in got if name.startswith("test_big[Huge ")]
        self.assertEqual(own, ["test_big[Huge 1/3]", "test_big[Huge 2/3]", "test_big[Huge 3/3]"])
        keys = [arg for name in own for arg in got[name] if arg.startswith("*.")]
        self.assertEqual(sorted(keys), sorted("*.Huge.test_{}".format(n) for n in range(count)))
        sharded = [arg for name, args in got.items() if name not in own for arg in args]
        self.assertNotIn("test_big.Huge.", sharded)
        self.assertIn("test_big.Mixed.", sharded)  # a class that may inherit tests keeps running whole

    def test_a_name_pattern_with_a_star_selects_that_test_alone(self):
        loader = unittest.TestLoader()
        loader.testNamePatterns = ["*.Case.test_a"]
        case = type("Case", (unittest.TestCase,), {"test_a": lambda self: None, "test_a_b": lambda self: None,
                                                    "__module__": "m"})
        self.assertEqual(loader.getTestCaseNames(case), ["test_a"])

class Summary(unittest.TestCase):
    def test_a_timeout_names_where_it_hung_and_causes_are_grouped_most_first(self):
        hung = windows_suite.read("test_h (test_y.T.test_h) ... ")
        text, bad = windows_suite.summary([("test_x", 1, windows_suite.read(OUTPUT)), ("test_y", "timeout", hung)])
        self.assertTrue(bad)
        self.assertIn("| test_y | timed out in test_h (test_y.T.test_h) |", text)
        self.assertIn("| test_x | failed | 1 | 1 | 1 | 1 |", text)
        self.assertIn("1 tests: <code>AttributeError: module 'os' has no attribute 'setsid'</code>", text)

    def test_a_piece_faulthandler_ended_reads_as_timed_out_in_its_last_test(self):
        dumped = windows_suite.read("test_h (test_y.T.test_h) ... Timeout (0:24:00)!\nThread 0x1 (most recent call "
                                    "first):\n  File \"x.py\", line 4 in test_h\n")
        text, bad = windows_suite.summary([("test_y", 1, dumped)])
        self.assertTrue(bad)
        self.assertIn("| test_y | timed out in test_h (test_y.T.test_h) |", text)

    def test_all_passing_is_not_bad(self):
        text, bad = windows_suite.summary([("test_x", 0, windows_suite.read("t (m.C.t) ... ok\n\nRan 1 test in 0s\n"))])
        self.assertFalse(bad)
        self.assertIn("| test_x | passed |", text)


class Emit(unittest.TestCase):
    def test_the_summary_is_written_as_utf8_on_a_console_that_cant_encode_it(self):
        # Windows' console is cp1252, which has no arrow: on 2026-12-17 printing a cause with one raised
        # UnicodeEncodeError after every piece had run, and the run's summary came out empty.
        raw = io.BytesIO()
        console = io.TextIOWrapper(raw, encoding="cp1252")
        console.write("before ")
        windows_suite.emit("cause: a \u2192 b", console)
        self.assertEqual(raw.getvalue().decode("utf-8"), "before cause: a \u2192 b\n")


if __name__ == "__main__":
    unittest.main()
