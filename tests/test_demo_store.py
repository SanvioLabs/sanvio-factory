"""The invented usage store (examples/usage-store/demo_store.py) and the query runner beside it.

The store has to stay in the shape every view and panel reads, so these build one and run every query file over
it: a change to usage_shape.py or the views that the generator doesn't follow fails here, not in front of someone
trying the dashboards. The SQL tests need DuckDB and skip without it:

    uv run --no-project --with duckdb==1.5.6 --with pytz python3 -m unittest tests.test_demo_store
"""
import contextlib
import datetime
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STORE = ROOT / "examples" / "usage-store"
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(STORE))
import demo_store  # noqa: E402 (the imports need those folders on the path first)
import query  # noqa: E402 (same reason)
import loop  # noqa: E402 (same reason)

HAVE_DUCKDB = all(importlib.util.find_spec(m) is not None for m in ("duckdb", "pytz"))
# For the tests that compare two builds. The query tests build as of now, since some panels only look at the last
# few days and a fixed date would leave them empty a week later.
NOW = datetime.datetime(2026, 12, 9, 15, 30, tzinfo=datetime.timezone.utc)
# Not queries a panel runs on its own: the views and the lock load first, and RQ-6 needs the detailed views.
NOT_PANELS = {"views.sql", "views-detailed.sql", "lock.sql", "rq-6.sql"}


class Generator(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name) / "store"

    def test_every_object_it_writes_is_accepted(self):
        counts = demo_store.build(self.out, days=10, now=NOW)
        self.assertGreater(counts["sorted"], 10)
        self.assertEqual(counts["rejected"], 0)
        self.assertFalse(list(self.out.glob("rejected/**/*.json")))

    def test_the_same_seed_and_moment_give_the_same_store(self):
        other = Path(self.tmp.name) / "again"
        demo_store.build(self.out, days=5, seed=3, now=NOW)
        demo_store.build(other, days=5, seed=3, now=NOW)
        names = sorted(str(p.relative_to(self.out)) for p in self.out.rglob("*.json"))
        self.assertEqual(names, sorted(str(p.relative_to(other)) for p in other.rglob("*.json")))
        for name in names:
            self.assertEqual((self.out / name).read_bytes(), (other / name).read_bytes(), name)

    def test_it_refuses_a_folder_with_anything_in_it(self):
        self.out.mkdir()
        (self.out / "mine.txt").write_text("keep me", encoding="utf-8")
        with self.assertRaises(SystemExit):
            demo_store.build(self.out, days=2, now=NOW)
        self.assertEqual((self.out / "mine.txt").read_text(encoding="utf-8"), "keep me")

    def bundles(self):
        """Each general bundle in the store, leaving out the validator's _shape/ placeholders."""
        for path in self.out.rglob("accepted/**/general/*.json"):
            obj = json.loads(path.read_text(encoding="utf-8"))
            if obj.get("kind") == "bundle":
                yield obj

    def runs(self):
        for obj in self.bundles():
            yield from obj["loop"]

    def test_runs_use_the_loops_own_words(self):
        demo_store.build(self.out, days=10, now=NOW)
        self.assertEqual(demo_store.FIX_REASONS, loop.FIX_REASONS)
        steps = set()
        for run in self.runs():
            self.assertLessEqual(set(run["tests"]), {"passed", "failed"})
            self.assertLessEqual(set(run["verdicts"]), {"PASS", "FIX"})
            self.assertLessEqual({r for reasons in run["fix_reasons"] for r in reasons}, set(loop.FIX_REASONS))
            names = [step for step, _ in run["steps"]]
            steps.update(names)
            self.assertEqual(names[0], "SHAPE")
            self.assertEqual(names.count("VALIDATE"), run["rounds"])
        self.assertLessEqual(steps, set(loop.RUN_STEPS) | {""})

    def test_never_more_approvals_than_asks(self):
        demo_store.build(self.out, days=20, now=NOW)
        for obj in self.bundles():
            usage = obj["usage"]
            for name, n in usage["ask_approved"].items():
                self.assertLessEqual(n, usage["guard_ask"].get(name, 0), obj["period"])

    def test_a_few_factory_versions_not_one_a_day(self):
        demo_store.build(self.out, days=28, now=NOW)
        versions = {obj["factory"]["changelog"] for obj in self.bundles()}
        self.assertLessEqual(len(versions), len(demo_store.VERSIONS))

    def test_a_heartbeat_has_a_working_loop_even_when_every_draw_says_idle(self):
        # alert-budget.sql reads a running issue; with none, the panel was empty on about one date in twenty.
        class Idle:
            def random(self):
                return 0.99

            def randint(self, low, high):
                return low

            def choice(self, items):
                return items[0]

            def uniform(self, low, high):
                return low

        spec = {"loops": {"one": "sonnet", "two": "opus"}, "plan": ("max", "5x")}
        loops = demo_store.heartbeat("node-a", spec, {}, Idle(), NOW)["loops"]
        self.assertEqual([one["issue"] for one in loops], [None, 1])
        self.assertEqual(loops[1]["budget"], 8_000_000)
        self.assertIsNotNone(loops[1]["tokens"])

    def test_it_names_no_real_repository(self):
        demo_store.build(self.out, days=3, now=NOW)
        for path in self.out.rglob("*.json"):
            for loop in json.loads(path.read_text(encoding="utf-8")).get("loops") or []:
                self.assertTrue(loop["repo"].startswith("example-org/"), loop["repo"])


@unittest.skipUnless(HAVE_DUCKDB, "needs DuckDB: uv run --no-project --with duckdb==1.5.6 --with pytz python3 -m unittest "
                     "tests.test_demo_store")
class Queries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "it's here"  # a quote in the folder's name, which the SQL must escape
        demo_store.build(cls.out, days=14)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_query_file_returns_rows(self):
        db = query.connect(self.out, detailed=True)
        files = sorted(p for p in (STORE / "queries").glob("*.sql") if p.name not in NOT_PANELS)
        self.assertGreater(len(files), 10)
        for path in files:
            with self.subTest(path.name):
                rows = db.execute(path.read_text(encoding="utf-8")).fetchall()
                self.assertTrue(rows, "{} returned nothing on the demo store".format(path.name))

    def test_rq6_reads_the_detailed_bundles(self):
        rows = query.connect(self.out, detailed=True).execute(query.sql_of("rq-6.sql")).fetchall()
        self.assertTrue(rows)

    def test_the_runner_writes_csv(self):
        target = Path(self.tmp.name) / "runs.csv"
        with contextlib.redirect_stdout(io.StringIO()):
            code = query.main(["--store", str(self.out), "--csv", str(target),
                               "SELECT project, count(*) AS runs FROM loop_runs GROUP BY 1"])
        self.assertEqual(code, 0)
        self.assertEqual(target.read_text(encoding="utf-8").splitlines()[0], "project,runs")

    def test_the_store_is_locked_to_its_own_folder(self):
        db = query.connect(self.out)
        with self.assertRaises(Exception):
            db.execute("SELECT * FROM read_text('{}')".format(ROOT / "README.md")).fetchall()


if __name__ == "__main__":
    unittest.main()
