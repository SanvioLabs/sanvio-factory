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

HAVE_DUCKDB = all(importlib.util.find_spec(m) is not None for m in ("duckdb", "pytz"))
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
        (self.out / "mine.txt").write_text("keep me")
        with self.assertRaises(SystemExit):
            demo_store.build(self.out, days=2, now=NOW)
        self.assertEqual((self.out / "mine.txt").read_text(), "keep me")

    def test_it_names_no_real_repository(self):
        demo_store.build(self.out, days=3, now=NOW)
        for path in self.out.rglob("*.json"):
            for loop in json.loads(path.read_text()).get("loops") or []:
                self.assertTrue(loop["repo"].startswith("example-org/"), loop["repo"])


@unittest.skipUnless(HAVE_DUCKDB, "needs DuckDB: uv run --no-project --with duckdb==1.5.6 --with pytz python3 -m unittest "
                     "tests.test_demo_store")
class Queries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "store"
        demo_store.build(cls.out, days=14, now=NOW)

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
        self.assertEqual(target.read_text().splitlines()[0], "project,runs")

    def test_the_store_is_locked_to_its_own_folder(self):
        db = query.connect(self.out)
        with self.assertRaises(Exception):
            db.execute("SELECT * FROM read_text('{}')".format(ROOT / "README.md")).fetchall()


if __name__ == "__main__":
    unittest.main()
