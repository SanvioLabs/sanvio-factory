#!/usr/bin/env python3
"""Run SQL against a folder store, with the same views Grafana reads, without Grafana.

    uv run --no-project --with duckdb==1.5.6 --with pytz python3 examples/usage-store/query.py \\
        --store ~/demo-store "SELECT project, count(*) FROM loop_runs GROUP BY 1"
    ... query.py --store ~/demo-store queries/rq-2.sql           # a query file, as the dashboards run it
    ... query.py --store ~/demo-store --csv out.csv "SELECT ..."   # the rows as CSV, for a notebook or a sheet

Every view in queries/views.sql is there: loop_runs, loop_steps, loop_beats, loop_prs, bundles, heartbeats and the
rest. As in Grafana, queries/lock.sql then shuts the store's DuckDB off from every file but the store's own, so
this reads the store and writes nothing. In a notebook, connect() gives the same connection.
"""
import argparse
import csv
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUERIES = HERE / "queries"


def connect(store, detailed=False):
    """A DuckDB connection with the store's views loaded and its access locked to the store."""
    import duckdb
    root = str(Path(os.path.expanduser(str(store))).resolve())
    db = duckdb.connect()
    for name in ["views.sql"] + (["views-detailed.sql"] if detailed else []) + ["lock.sql"]:
        # The root goes into SQL string literals, so a quote in a folder's name is doubled, as SQL escapes it.
        db.execute((QUERIES / name).read_text(encoding="utf-8").replace("${USAGE_ROOT}", root.replace("'", "''")))
    return db


def sql_of(text):
    """The SQL: a .sql file's contents (a path, or a name under queries/), or the text itself."""
    for candidate in (Path(text), QUERIES / text, HERE / text):
        if candidate.suffix == ".sql" and candidate.is_file():
            return candidate.read_text(encoding="utf-8")
    return text


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--store", required=True, help="the store's folder, the one with accepted/ in it")
    parser.add_argument("--detailed", action="store_true", help="also load the detailed views (RQ-6)")
    parser.add_argument("--csv", help="write the rows to this CSV file instead of printing them")
    parser.add_argument("sql", help="SQL, or a .sql file such as queries/rq-2.sql")
    args = parser.parse_args(argv)
    if not (Path(os.path.expanduser(args.store)) / "accepted").is_dir():
        parser.error("{} has no accepted/ folder: run validator.py --folder on it first".format(args.store))
    try:
        import duckdb  # noqa: F401 (checked here so a missing install gets a plain answer, not a traceback)
    except ImportError:
        parser.error("DuckDB isn't installed: run this with uv run --no-project --with duckdb==1.5.6 "
                     "--with pytz python3 ...")
    cursor = connect(args.store, args.detailed).execute(sql_of(args.sql))
    head = [d[0] for d in cursor.description]
    rows = cursor.fetchall()
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(head)
            writer.writerows(rows)
        print("{} rows to {}".format(len(rows), args.csv))
        return 0
    cells = [head] + [["" if v is None else str(v) for v in row] for row in rows]
    widths = [min(40, max(len(row[i]) for row in cells)) for i in range(len(head))]
    for n, row in enumerate(cells):
        print("  ".join(value[:40].ljust(widths[i]) for i, value in enumerate(row)).rstrip())
        if n == 0:
            print("  ".join("-" * w for w in widths))
    print("({} rows)".format(len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
