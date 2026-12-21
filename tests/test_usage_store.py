"""Run with: python3 -m unittest discover -s tests

The reference store in examples/usage-store/ (SPEC-004 phase 4): the validator, and the SQL every RQ panel
runs. The SQL tests need DuckDB and skip without it:

    uv run --no-project --with duckdb==1.5.6 --with pytz python3 -m unittest tests.test_usage_store

1.5.6 is the DuckDB the pinned Grafana plugin carries. All the data here is invented.
"""
import datetime
import importlib.util
import json
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
STORE = ROOT / "examples" / "usage-store"
sys.path.insert(0, str(ROOT / ".claude" / "hooks"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(STORE))
import export  # noqa: E402 (the imports need those folders on the path first)
import usage_shape  # noqa: E402 (same reason)
import send_usage  # noqa: E402 (same reason)


def setUpModule():
    """A heartbeat asks the machine's own claude for its login; here nothing does, unless a test says so."""
    patcher = mock.patch.object(send_usage, "claude_login", lambda: None)
    patcher.start()
    unittest.addModuleCleanup(patcher.stop)
import usage_log  # noqa: E402 (same reason)
import render  # noqa: E402 (same reason)
import validator  # noqa: E402 (same reason)

HAVE_DUCKDB = all(importlib.util.find_spec(m) is not None for m in ("duckdb", "pytz"))  # pytz: DuckDB returns time zones with it
PERSON = {"SANVIO_HEADLESS": "", "HARNESS_HEADLESS": "", "SANVIO_USAGE_LOG": "", "HARNESS_USAGE_LOG": ""}


def run_line(issue, ended, **extra):
    line = {"v": 1, "run": "{}-{}".format(issue, ended), "issue": issue, "project": None, "started": ended,
            "ended": ended, "outcome": "pr", "rounds": 2, "tests": ["fail", "pass"], "verdicts": ["FIX", "PASS"],
            "fix_reasons": [["tests-failed"], []], "tests_changed": [False, False], "tokens": 1000,
            "cost_usd": 1.5, "agent": "claude", "reviewer": "claude"}
    line.update(extra)
    return line


def write_lines(path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(l) + "\n" for l in lines), encoding="utf-8")


class Fixture(unittest.TestCase):
    """A repo with a usage log, loop runs and a live loop, sending into a folder store."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "repo"
        self.store = Path(self.tmp.name) / "store"
        self.repo.mkdir()
        patcher = mock.patch.dict(os.environ, PERSON)
        patcher.start()
        self.addCleanup(patcher.stop)
        (self.repo / ".sanvio").mkdir()
        (self.repo / ".sanvio" / "export.json").write_text(json.dumps(
            {"send": True, "store": {"kind": "folder", "path": str(self.store)}, "node": "bench", "auto": True}), encoding="utf-8")
        (self.repo / "loop.json").write_text(json.dumps({"max_issue_tokens": 10000}), encoding="utf-8")
        write_lines(usage_log.log_path(self.repo), [
            {"ts": "2026-11-20T09:00:00Z", "session": "a", "event": "skill", "name": "review-pr"},
            {"ts": "2026-11-20T09:05:00Z", "session": "a", "event": "skill", "name": "review-pr"},
            {"ts": "2026-11-20T09:10:00Z", "session": "a", "event": "agent", "name": "reviewer"},
            {"ts": "2026-11-21T09:00:00Z", "session": "b", "event": "guard_ask", "rule": "connector-write",
             "tool": "mcp__mail__send"},
            {"ts": "2026-11-21T09:00:01Z", "session": "b", "event": "ask_approved", "rule": "connector-write",
             "tool": "mcp__mail__send"},
        ])
        write_lines(self.repo / ".loop" / "history.jsonl", [
            run_line(1, "2026-11-20T10:00:00"), run_line(2, "2026-11-21T10:00:00", rounds=4, cost_usd=2.5)])

    def send_days(self):
        return send_usage.send_auto(self.repo, datetime.date(2026, 11, 21))


class Validator(Fixture):
    def test_good_objects_are_accepted_at_the_same_path_and_incoming_is_emptied(self):
        keys = self.send_days()
        results = validator.sort_all(validator.FolderStore(self.store))
        self.assertEqual(sorted(dest for dest, _ in results), sorted("accepted/" + k[len("incoming/"):] for k in keys))
        self.assertEqual(list((self.store / "incoming").rglob("*.json")), [])
        for key in validator.SHAPE_FILES:
            self.assertTrue((self.store / key).is_file(), key)

    def test_only_a_nodes_latest_heartbeat_is_kept(self):
        def beat(ts, name):
            obj = send_usage.heartbeat(self.repo)
            obj["ts"] = ts
            path = self.store / "incoming" / "bench" / "heartbeat" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(obj), encoding="utf-8")
        store = validator.FolderStore(self.store)
        beat("2026-11-28T10:00:00Z", "a.json")
        beat("2026-11-28T10:10:00Z", "b.json")
        self.assertEqual({dest for dest, _ in validator.sort_all(store)}, {"accepted/bench/heartbeat/latest.json"})
        beat("2026-11-28T09:50:00Z", "late.json")  # an older one arriving late doesn't replace it
        validator.sort_all(store)
        kept = sorted(p.name for p in (self.store / "accepted" / "bench" / "heartbeat").iterdir())
        self.assertEqual(kept, ["latest.json"])
        latest = json.loads((self.store / "accepted" / "bench" / "heartbeat" / "latest.json").read_text(encoding="utf-8"))
        self.assertEqual(latest["ts"], "2026-11-28T10:10:00Z")
        self.assertEqual(list((self.store / "incoming").rglob("*.json")), [])

    def test_an_object_off_the_shape_is_rejected_with_its_reason(self):
        self.send_days()
        bad = self.store / "incoming" / "bench" / "someone" / "general" / "x.json"
        bad.parent.mkdir(parents=True, exist_ok=True)
        bad.write_text(json.dumps({"kind": "bundle", "title": "Fix the payments bug"}), encoding="utf-8")
        results = dict(validator.sort_all(validator.FolderStore(self.store)))
        self.assertIn("rejected/bench/someone/general/x.json", results)
        reason = json.loads((self.store / "rejected/bench/someone/general/x.reason.json").read_text(encoding="utf-8"))["reason"]
        self.assertIn("title", reason)

    def test_a_bundle_filed_under_someone_else_is_rejected(self):
        found = export.bundle(self.repo, "2026-11-21", "2026-11-21")
        other = self.store / "incoming" / "bench" / "somebody-else" / "general" / (found["bundle_id"] + ".json")
        other.parent.mkdir(parents=True)
        other.write_text(json.dumps(found), encoding="utf-8")
        (dest, reason), = validator.sort_all(validator.FolderStore(self.store))
        self.assertTrue(dest.startswith("rejected/"))
        self.assertIn("path", reason)

    def accept(self, *bundles):
        store = validator.FolderStore(self.store)
        for found in bundles:
            store.write(send_usage.key_for(found, {"kind": "folder"}), json.dumps(found).encode("utf-8"))
            validator.sort_all(store)
        return sorted(p.name for p in (self.store / "marks").rglob("*.json"))

    def test_a_period_resent_with_the_same_chain_head_and_new_counts_marks_both(self):
        first = export.bundle(self.repo, "2026-11-20", "2026-11-20", last="2026-11-20")
        again = dict(first, usage=dict(first["usage"], sessions=99))
        self.assertEqual(self.accept(first, again), [first["bundle_id"] + ".before.json", first["bundle_id"] + ".json"])

    def test_different_periods_with_one_chain_head_are_not_marked(self):
        # a day's bundle and a sprint's, or yesterday's and today's, exported together: same head, other counts
        day = export.bundle(self.repo, "2026-11-21", "2026-11-21", last="2026-11-21")
        sprint = export.bundle(self.repo, "2026-11-01", "2026-11-21", last="2026-11-21")
        self.assertEqual(day["chain_head"], sprint["chain_head"])
        self.assertNotEqual(day["usage"], sprint["usage"])
        self.assertEqual(self.accept(day, sprint), [])

    def test_a_bundle_with_no_chain_head_after_one_with_one_marks_both(self):
        first = export.bundle(self.repo, "2026-11-20", "2026-11-20", last="2026-11-20")
        later = dict(export.bundle(self.repo, "2026-11-21", "2026-11-21", last="2026-11-21"), chain_head=None)
        self.assertEqual(self.accept(first, later), sorted([first["bundle_id"] + ".before.json", later["bundle_id"] + ".json"]))

    def test_a_folder_store_drops_what_is_older_than_its_days_and_keeps_the_shape_files(self):
        self.send_days()
        store = validator.FolderStore(self.store)
        validator.sort_all(store)
        accepted = sorted(store.keys("accepted/bench/"))
        old = self.store / accepted[0]
        os.utime(old, (0, 0))
        self.assertEqual(store.prune(90), [accepted[0]])
        self.assertFalse(old.exists())
        self.assertEqual(sorted(store.keys("accepted/bench/")), accepted[1:])
        for key in validator.SHAPE_FILES:
            os.utime(self.store / key, (0, 0))
        self.assertEqual(store.prune(90), [])

    def test_a_hold_keeps_what_is_older_than_its_days(self):
        self.send_days()
        store = validator.FolderStore(self.store)
        validator.sort_all(store)
        old = self.store / sorted(store.keys("accepted/bench/"))[0]
        os.utime(old, (0, 0))
        with mock.patch.dict(os.environ, {"SANVIO_HOLD": "on"}), mock.patch("sys.stdout"):
            self.assertEqual(validator.main(["--folder", str(self.store)]), 0)
        self.assertTrue(old.exists())

    def test_the_command_runs_over_a_folder(self):
        self.send_days()
        with mock.patch("sys.stdout"):
            self.assertEqual(validator.main(["--folder", str(self.store)]), 0)


class Provisioning(unittest.TestCase):
    """REQ-022: Grafana's files hold the SQL in queries/, and nothing that names a store or a secret."""

    def test_every_provisioning_file_is_what_render_writes(self):
        with mock.patch("sys.stdout"):
            self.assertEqual(render.main(["--check"]), 0, "run: python3 examples/usage-store/render.py")

    def test_every_panel_and_rule_runs_a_query_file_unchanged(self):
        texts = "".join(path.read_text(encoding="utf-8") for path in render.files())
        names = [p[0] for p in render.PANELS + render.DETAILED_PANELS + render.ACTIVITY_PANELS + render.HEALTH_PANELS]
        self.assertEqual(sorted(set(names) - {p[0] for p in render.ACTIVITY_PANELS + render.HEALTH_PANELS}),
                         sorted("rq-{}.sql".format(n) for n in range(1, 8)))
        names.append("nodes-boxes.sql")
        for name in names + [a[0] for a in render.ALERTS]:
            body = render.sql(name).splitlines()[-1].strip()
            self.assertIn(body, texts, name)

    def test_the_health_board_has_the_step_timeline_under_the_project_picker(self):
        board = json.loads(render.health())
        panels = {p["id"]: p for p in board["panels"]}
        self.assertEqual(sorted(panels), [1, 2, 3, 4, 5, 6])
        timeline = panels[6]
        self.assertEqual((timeline["type"], timeline["gridPos"]), ("state-timeline", {"h": 10, "w": 24, "x": 0, "y": 16}))
        self.assertEqual(timeline["targets"][0]["format"], render.TABLE)
        self.assertEqual(timeline["transformations"][0]["options"]["fields"], ["lane"])
        self.assertEqual((timeline["options"]["mergeValues"], timeline["options"]["showValue"]), (False, "auto"))
        patterns = [m["options"]["pattern"] for m in timeline["fieldConfig"]["defaults"]["mappings"]]
        # Slashed: Grafana reads a bare pattern as ^...$ around it, so "^BUILD( |$)" never matched "BUILD #12".
        self.assertEqual(patterns, ["/^SHAPE( |$)/", "/^BUILD( |$)/", "/^TEST( |$)/", "/^VALIDATE( |$)/", "/^SCALE( |$)/"])
        self.assertTrue(all("text" not in m["options"]["result"]
                            for m in timeline["fieldConfig"]["defaults"]["mappings"]))
        self.assertEqual([panels[n]["gridPos"]["y"] for n in (1, 2, 3, 4, 5)], [0, 6, 26, 33, 41])
        self.assertEqual([v["name"] for v in board["templating"]["list"]], ["project"])
        for n in (1, 2, 4, 5):
            self.assertNotIn("${project", panels[n]["targets"][0]["rawSql"], n)

    def test_the_floor_board_repeats_a_box_for_each_node_reading_only_that_node(self):
        board = json.loads(render.floor())
        (box,) = board["panels"]
        self.assertEqual((box["type"], box["title"], box["repeat"]), ("table", "$node", "node"))
        self.assertGreaterEqual(box["gridPos"]["h"], 14)  # 12 lines before it scrolls; 11 cut off a busy machine's last
        self.assertEqual([v["name"] for v in board["templating"]["list"]], ["node"])
        self.assertEqual(board["templating"]["list"][0]["query"], render.NODES)
        text = box["targets"][0]["rawSql"]
        for source in ("heartbeats", "loop_beats", "loop_runs"):
            self.assertIn("FROM (SELECT * FROM {} WHERE node IN (${{node:sqlstring}}))".format(source), text)
            self.assertNotRegex(text, r"FROM {}\b(?! WHERE node)".format(source))
        # A table with no header: every line the same height, as a stat panel's weren't, and the whole row colored.
        self.assertEqual((box["options"]["showHeader"], box["options"]["cellHeight"]), (False, "sm"))
        overrides = {o["matcher"]["options"]: {p["id"]: p["value"] for p in o["properties"]}
                     for o in box["fieldConfig"]["overrides"]}
        self.assertEqual((overrides["node"], overrides["n"]), ({"custom.hidden": True}, {"custom.hidden": True}))
        value = overrides["value"]
        self.assertEqual(value["custom.cellOptions"], {"type": "color-background", "mode": "basic", "applyToRow": True})
        patterns = [m["options"]["pattern"] for m in value["mappings"]]
        self.assertTrue(all(p.startswith("/") and p.endswith("/") for p in patterns), patterns)
        self.assertIn({"title": "Factory health", "type": "link", "url": "/d/factory-health", "icon": "dashboard"},
                      board["links"])

    def test_the_team_data_source_has_no_detailed_view_and_the_store_comes_from_the_environment(self):
        general = (STORE / "grafana" / "provisioning" / "datasources" / "usage.yaml").read_text(encoding="utf-8")
        self.assertNotIn("/detailed/", general)
        self.assertNotIn("VIEW commands", general)
        for path in render.files():
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"s3://[a-z0-9]", path)
            # the one address: the health dashboard's links to GitHub, built from each row's own repo
            self.assertNotRegex(text, r"https?://(?!github\.com/\$\{__data\.fields\.repo\}/)", path)

    def test_the_local_grafana_listens_on_loopback_only(self):
        compose = (STORE / "local" / "compose.yaml").read_text(encoding="utf-8")
        self.assertIn('"127.0.0.1:3000:3000"', compose)
        self.assertIn(":/store:ro", compose)

    def test_the_cloud_example_config_is_one_the_sender_takes(self):
        example = json.loads((STORE / "cloud" / "export.example.json").read_text(encoding="utf-8"))
        store = send_usage.store_of(example)
        self.assertEqual(store["kind"], "s3")
        self.assertTrue(store["detailed_key"].startswith("arn:"), "the bucket policy compares the key's ARN")

    def test_the_image_and_plugin_are_pinned(self):
        dockerfile = (STORE / "Dockerfile").read_text(encoding="utf-8")
        self.assertRegex(dockerfile, r"FROM grafana/grafana-oss:[0-9.]+-ubuntu@sha256:[0-9a-f]{64}")
        self.assertRegex(dockerfile, r"ARG PLUGIN_SHA256=[0-9a-f]{64}")
        self.assertIn("sha256sum -c", dockerfile)


def columns(sql):
    """Each read_json's columns in a SQL file: [{key: type}], in order."""
    out = []
    for block in re.findall(r"columns = \{(.*?)\n\s*\}\)", sql, re.S):
        out.append(dict(re.findall(r"'([a-z_]+)': '([^']*)'", block)))
    return out


def fields(kind):
    """The field names of the outermost STRUCT in a DuckDB type, such as STRUCT(a INT, "b" VARCHAR)[]."""
    body = kind[kind.index("STRUCT(") + len("STRUCT("):]
    depth, part, parts = 0, "", []
    for ch in body:
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                break
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(part)
            part = ""
        else:
            part += ch
    parts.append(part)
    return {p.strip().split()[0].strip('"') for p in parts}


class ViewsMatchTheShape(unittest.TestCase):
    """F11: the views name their columns, so a key added or renamed in usage_shape.py has to change them too.
    Runs without DuckDB, so CI catches the drift."""

    def setUp(self):
        queries = STORE / "queries"
        self.bundle, self.heartbeat = columns((queries / "views.sql").read_text(encoding="utf-8"))
        (self.detailed,) = columns((queries / "views-detailed.sql").read_text(encoding="utf-8"))

    def test_bundle_columns_are_the_bundle_keys(self):
        self.assertEqual(set(self.bundle), set(usage_shape.BUNDLE_KEYS))
        self.assertEqual(fields(self.bundle["usage"]), set(usage_shape.USAGE.keys))
        self.assertEqual(fields(self.bundle["loop"]), set(usage_shape.LOOP_RUN.keys))
        self.assertEqual(fields(self.bundle["loop_config"]), set(usage_shape.LOOP_CONFIG.keys))
        self.assertEqual(fields(self.bundle["factory"]), set(usage_shape.FACTORY.keys))
        self.assertEqual(fields(self.bundle["period"]), {"first", "last"})

    def test_heartbeat_columns_are_the_heartbeat_keys(self):
        self.assertEqual(set(self.heartbeat), set(usage_shape.HEARTBEAT_KEYS))
        self.assertEqual(fields(self.heartbeat["loops"]), set(usage_shape.LOOP_BEAT.keys))

    def test_detailed_columns_read_the_commands_whole(self):
        self.assertEqual(fields(self.detailed["commands"]), set(usage_shape.COMMAND.keys))


@unittest.skipUnless(HAVE_DUCKDB, "needs DuckDB: uv run --no-project --with duckdb==1.5.6 --with pytz python3 -m unittest "
                                  "tests.test_usage_store")
class Queries(Fixture):
    """AC-017's local half: each RQ file runs unchanged over a folder store's accepted/."""

    def connect(self, detailed=False):
        import duckdb
        db = duckdb.connect()
        files = ["views.sql"] + (["views-detailed.sql"] if detailed else []) + ["lock.sql"]
        for name in files:
            db.execute((STORE / "queries" / name).read_text(encoding="utf-8").replace("${USAGE_ROOT}", str(self.store)))
        return db

    def rows(self, name, detailed=False):
        db = self.connect(detailed)
        cursor = db.execute((STORE / "queries" / name).read_text(encoding="utf-8"))
        head = [d[0] for d in cursor.description]
        return [dict(zip(head, row)) for row in cursor.fetchall()]

    def test_an_empty_store_reads_as_no_rows_not_an_error(self):
        validator.sort_all(validator.FolderStore(self.store))
        for n in (1, 2, 3, 4, 5, 7):
            self.assertEqual(self.rows("rq-{}.sql".format(n)), [], n)
        for spec in render.HEALTH_PANELS:
            self.assertEqual(self.rows(spec[0]), [], spec[0])
        self.assertEqual(self.rows("rq-6.sql", detailed=True), [])

    def test_rq1_counts_skills_and_agents_across_bundles(self):
        self.send_days()
        validator.sort_all(validator.FolderStore(self.store))
        got = {(r["kind"], r["name"]): r["times"] for r in self.rows("rq-1.sql")}
        self.assertEqual(got, {("skill", "review-pr"): 2, ("agent", "reviewer"): 1})

    def test_rq2_and_rq3_count_each_run_once_however_many_bundles_carry_it(self):
        self.send_days()
        self.send_days()  # the same days again: the same bundle ids, replaced
        found = export.bundle(self.repo, "2026-11-01", "2026-11-21")  # a sprint bundle overlapping both
        send_usage.send_bundle(self.repo, json.dumps(found).encode("utf-8"), send_usage.store_of(export.config(self.repo)))
        validator.sort_all(validator.FolderStore(self.store))
        (cost,) = self.rows("rq-2.sql")
        self.assertEqual((cost["pull_requests"], cost["cost_usd"]), (2, 4.0))
        (rounds,) = self.rows("rq-3.sql")
        self.assertEqual((rounds["runs"], rounds["mean_rounds"]), (2, 3.0))

    def rq7(self, runs, projects=None):
        """RQ-7's rows after one bundle holding these factory runs, and {folder: runs} for each listed project."""
        write_lines(self.repo / ".loop" / "history.jsonl", runs)
        if projects:
            cfg = json.loads((self.repo / ".sanvio" / "export.json").read_text(encoding="utf-8"))
            (self.repo / ".sanvio" / "export.json").write_text(json.dumps(dict(cfg, export_projects={f: f for f in projects})), encoding="utf-8")
            for folder, lines in projects.items():
                write_lines(self.repo / ".loop" / "projects" / folder / "history.jsonl", lines)
        found = export.bundle(self.repo, "2026-11-01", "2026-11-21")
        send_usage.send_bundle(self.repo, json.dumps(found).encode("utf-8"), send_usage.store_of(export.config(self.repo)))
        validator.sort_all(validator.FolderStore(self.store))
        return {r["project"]: r for r in self.rows("rq-7.sql")}

    def test_rq7_counts_every_run_on_an_issue_that_reached_a_pull_request(self):
        got = self.rq7([run_line(5, "2026-11-20T10:00:00", outcome="blocked", cost_usd=2.0),
                        run_line(5, "2026-11-21T10:00:00", cost_usd=1.5)])
        self.assertEqual(got, {"factory": {"project": "factory", "issues_with_pr": 1, "all_in_cost_usd": 3.5,
                                           "usd_per_issue": 3.5, "no_pr_cost_usd": None, "no_pr_percent": None,
                                           "unpriced_runs": 0}})

    def test_rq7_keeps_one_issue_number_in_two_projects_apart(self):
        got = self.rq7([run_line(5, "2026-11-20T10:00:00", cost_usd=1.5)],
                       {"app": [run_line(5, "2026-11-20T11:00:00", project="app", outcome="blocked", cost_usd=3.0)]})
        self.assertEqual(got, {
            "factory": {"project": "factory", "issues_with_pr": 1, "all_in_cost_usd": 1.5, "usd_per_issue": 1.5,
                        "no_pr_cost_usd": None, "no_pr_percent": None, "unpriced_runs": 0},
            "app": {"project": "app", "issues_with_pr": 0, "all_in_cost_usd": None, "usd_per_issue": None,
                    "no_pr_cost_usd": 3.0, "no_pr_percent": 100.0, "unpriced_runs": 0}})
        self.assertEqual(list(got), ["factory", "app"])  # a project with no all-in cost sorts last

    def test_rq7_shows_spend_on_issues_with_no_pull_request_yet(self):
        (row,) = self.rq7([run_line(5, "2026-11-20T10:00:00", cost_usd=4.5),
                           run_line(6, "2026-11-20T11:00:00", outcome="blocked", cost_usd=1.0),
                           run_line(6, "2026-11-21T10:00:00", outcome="blocked", cost_usd=0.5)]).values()
        self.assertEqual((row["issues_with_pr"], row["all_in_cost_usd"], row["usd_per_issue"]), (1, 4.5, 4.5))
        self.assertEqual((row["no_pr_cost_usd"], row["no_pr_percent"]), (1.5, 25.0))

    def test_rq7_shows_a_cost_nobody_recorded_as_null_not_zero(self):
        (row,) = self.rq7([run_line(5, "2026-11-20T10:00:00", cost_usd=None)]).values()
        self.assertEqual(row["issues_with_pr"], 1)
        for column in ("all_in_cost_usd", "usd_per_issue", "no_pr_cost_usd", "no_pr_percent"):
            self.assertIsNone(row[column], column)
        self.assertEqual(row["unpriced_runs"], 1)

    def test_rq7_averages_only_issues_whose_every_run_recorded_a_cost(self):
        (row,) = self.rq7([run_line(5, "2026-11-20T10:00:00", cost_usd=4.0),
                           run_line(6, "2026-11-20T11:00:00", cost_usd=None)]).values()
        self.assertEqual((row["issues_with_pr"], row["all_in_cost_usd"], row["usd_per_issue"]), (2, 4.0, 4.0))
        self.assertEqual(row["unpriced_runs"], 1)

    def test_rq7_counts_the_unpriced_runs_a_partly_priced_issue_leaves_out_of_its_cost(self):
        (row,) = self.rq7([run_line(5, "2026-11-20T10:00:00", outcome="blocked", cost_usd=2.0),
                           run_line(5, "2026-11-21T10:00:00", cost_usd=None),
                           run_line(6, "2026-11-20T11:00:00", outcome="blocked", cost_usd=1.0),
                           run_line(6, "2026-11-21T11:00:00", outcome="blocked", cost_usd=None),
                           run_line(8, "2026-11-20T12:00:00", cost_usd=3.0)]).values()
        self.assertEqual((row["issues_with_pr"], row["all_in_cost_usd"], row["unpriced_runs"]), (2, 5.0, 2))
        self.assertEqual(row["usd_per_issue"], 3.0)  # issue 5's partial $2.00 isn't averaged as if it were whole
        self.assertEqual((row["no_pr_cost_usd"], row["no_pr_percent"]), (1.0, 16.7))

    def test_rq7_puts_a_project_named_factory_in_the_factorys_row_with_its_issues_apart(self):
        got = self.rq7([run_line(5, "2026-11-20T10:00:00", cost_usd=1.5)],
                       {"factory": [run_line(5, "2026-11-20T11:00:00", project="factory", cost_usd=2.5)]})
        self.assertEqual(list(got), ["factory"])
        row = got["factory"]
        self.assertEqual((row["issues_with_pr"], row["all_in_cost_usd"], row["usd_per_issue"]), (2, 4.0, 2.0))

    def test_rq7_keeps_each_run_with_no_issue_apart(self):
        (row,) = self.rq7([run_line(None, "2026-11-20T10:00:00", cost_usd=1.0),
                           run_line(None, "2026-11-20T11:00:00", outcome="blocked", cost_usd=3.0)]).values()
        self.assertEqual((row["issues_with_pr"], row["all_in_cost_usd"], row["no_pr_cost_usd"]), (1, 1.0, 3.0))

    def test_rq7_counts_a_run_with_no_outcome_as_no_pull_request(self):
        (row,) = self.rq7([run_line(7, "2026-11-20T10:00:00", outcome=None, cost_usd=1.0)]).values()
        self.assertEqual((row["issues_with_pr"], row["no_pr_cost_usd"], row["no_pr_percent"]), (0, 1.0, 100.0))

    def test_rq4_pairs_asks_with_approvals(self):
        self.send_days()
        validator.sort_all(validator.FolderStore(self.store))
        (row,) = self.rows("rq-4.sql")
        self.assertEqual((row["name"], row["asked"], row["approved"]), ("mcp__mail__send", 1, 1))

    def test_rq5_and_the_alerts_read_the_heartbeats(self):
        loop = self.repo / ".loop"
        (loop / "status.json").write_text(json.dumps({"queue": [{"number": 9}],
                                                      "issues": [{"number": 3, "state": "working", "tokens": 9000}]}), encoding="utf-8")
        (loop / "lock").write_text(str(os.getpid()), encoding="utf-8")
        send_usage.send_heartbeat(self.repo)
        validator.sort_all(validator.FolderStore(self.store))
        (node,) = self.rows("rq-5.sql")
        self.assertEqual((node["node"], node["loops_alive"], node["waiting"]), ("bench", 1, 1))
        (silent,) = self.rows("alert-silent-node.sql")
        self.assertLess(silent["minutes_silent"], 5)
        (spend,) = self.rows("alert-budget.sql")
        self.assertEqual((spend["run"], spend["percent_of_budget"]), ("bench/factory#3", 90.0))
        (loop_row,) = self.rows("health-loops.sql")  # RQ-8: what it's working on, ready to link
        self.assertEqual((loop_row["state"], loop_row["issue"], loop_row["round"], loop_row["pr"]),
                         ("working", 3, "0", None))

    def test_rq11_health_shows_each_nodes_claude_plan_and_each_loops_last_model(self):
        loop = self.repo / ".loop"
        (loop / "status.json").write_text(json.dumps({"queue": [], "issues": []}), encoding="utf-8")
        (loop / "lock").write_text(str(os.getpid()), encoding="utf-8")
        (loop / "issue-4").mkdir()
        (loop / "issue-4" / "usage.json").write_text(json.dumps([{"model": "claude-opus-5-5", "cost_usd": 1}]), encoding="utf-8")
        login = {"method": "claude.ai", "plan": "max", "tier": "max_20x"}
        with mock.patch.object(send_usage, "claude_login", lambda: login):
            send_usage.send_heartbeat(self.repo)
        validator.sort_all(validator.FolderStore(self.store))
        (node,) = self.rows("health-nodes.sql")
        self.assertEqual((node["claude_plan"], node["claude_tier"]), ("max", "max_20x"))
        (row,) = self.rows("health-loops.sql")
        self.assertEqual((row["loop"], row["model"]), ("factory", "claude-opus-5-5"))

    def floor(self):
        """Each node's box on the floor board, as {node: [(line, value), ...]} in the order the box shows them."""
        out = {}
        for row in self.rows("nodes-boxes.sql"):
            out.setdefault(row["node"], []).append((row["line"], row["value"]))
        return out

    def test_the_floor_shows_a_working_loop_its_step_issue_and_round(self):
        (self.repo / ".loop" / "status.json").write_text(json.dumps({"queue": [5], "issues": [
            {"number": 3, "state": "working", "step": "BUILD", "round": 2, "since": "2026-11-22T10:00:00"}]}), encoding="utf-8")
        (self.repo / ".loop" / "lock").write_text(str(os.getpid()), encoding="utf-8")
        login = {"method": "claude.ai", "plan": "max", "tier": "max_20x"}
        with mock.patch.object(send_usage, "claude_login", lambda: login):
            send_usage.send_heartbeat(self.repo)
        validator.sort_all(validator.FolderStore(self.store))
        (loop_row,) = self.rows("health-loops.sql")
        box = dict(self.floor()["bench"])
        self.assertEqual(box["Status"], "🟢 working")
        self.assertTrue(box["factory"].startswith("{} #3, round {}".format(loop_row["step"], loop_row["round"])),
                        box["factory"])
        self.assertEqual((box["Waiting"], box["Claude plan"], box["Last 7 days"]),
                         ("1 issue", "max max_20x", "0 runs, 0 pull requests"))
        self.assertEqual([line for line, _ in self.floor()["bench"]][0], "Status")
        self.assertEqual([line for line, _ in self.floor()["bench"]][-1], "Reported")

    def test_the_floor_shows_a_dead_loop_and_a_silent_node_in_red(self):
        (self.repo / ".loop" / "status.json").write_text(json.dumps({"queue": [], "issues": []}), encoding="utf-8")
        (self.repo / ".loop" / "lock").write_text("999999", encoding="utf-8")
        import loop
        with mock.patch.object(loop, "pid_alive", lambda pid: False):
            send_usage.send_heartbeat(self.repo)
        old = dict(send_usage.heartbeat(self.repo), node="gone", loops=[], ts="2026-01-01T00:00:00Z")
        path = self.store / "incoming" / "gone" / "heartbeat" / "old.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(old), encoding="utf-8")
        validator.sort_all(validator.FolderStore(self.store))
        floor = {node: dict(lines) for node, lines in self.floor().items()}
        self.assertEqual((floor["bench"]["Status"], floor["bench"]["factory"]), ("🔴 a loop died", "died"))
        self.assertEqual(floor["gone"]["Status"], "🔴 silent")

    def test_the_floor_counts_stopped_loops_on_one_line(self):
        (self.repo / ".loop" / "status.json").write_text(json.dumps({"queue": [], "issues": [], "ended": "stop"}), encoding="utf-8")
        (self.repo / ".loop" / "lock").unlink(missing_ok=True)
        send_usage.send_heartbeat(self.repo)
        validator.sort_all(validator.FolderStore(self.store))
        box = dict(self.floor()["bench"])
        self.assertNotIn("factory", box)
        self.assertEqual((box["Status"], box["Stopped"]), ("⚪ loops stopped", "1 loop"))

    def test_a_node_that_runs_no_loops_still_shows_in_nodes_now_with_its_plan(self):
        obj = dict(send_usage.heartbeat(self.repo), node="bot-host", loops=[],
                   claude={"method": "claude.ai", "plan": "team", "tier": "other"})
        self.assertEqual(usage_shape.problems(obj), [])
        path = self.store / "incoming" / "bot-host" / "heartbeat" / "h.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(obj), encoding="utf-8")
        validator.sort_all(validator.FolderStore(self.store))
        (node,) = self.rows("health-nodes.sql")
        self.assertEqual((node["node"], node["status"], node["claude_plan"], node["claude_tier"]),
                         ("bot-host", "reporting", "team", "other"))
        self.assertEqual((node["running"], node["stopped"], node["died"]), (0, 0, 0))

    def test_overlapping_bundles_count_each_day_once(self):
        # two default 14-day exports a day apart, both holding the same two review-pr lines
        store = send_usage.store_of(export.config(self.repo))
        for today in ("2026-11-21", "2026-11-22"):
            since = (datetime.date.fromisoformat(today) - datetime.timedelta(days=14)).isoformat()
            send_usage.send_bundle(self.repo, json.dumps(export.bundle(self.repo, since, today)).encode("utf-8"), store)
        validator.sort_all(validator.FolderStore(self.store))
        got = {(r["kind"], r["name"]): r["times"] for r in self.rows("rq-1.sql")}
        self.assertEqual(got[("skill", "review-pr")], 2)

    def test_a_loop_that_died_on_a_live_machine_raises_the_dead_loop_alert(self):
        (self.repo / ".loop" / "status.json").write_text(json.dumps({"queue": [], "issues": []}), encoding="utf-8")
        (self.repo / ".loop" / "lock").write_text("999999", encoding="utf-8")  # its lock left behind: killed, not stopped
        import loop
        with mock.patch.object(loop, "pid_alive", lambda pid: False):
            send_usage.send_heartbeat(self.repo)
        validator.sort_all(validator.FolderStore(self.store))
        (row,) = self.rows("alert-dead-loop.sql")
        self.assertEqual((row["loop"], row["stopped"]), ("bench/factory", 1))
        (silent,) = self.rows("alert-silent-node.sql")
        self.assertLess(silent["minutes_silent"], 5)  # the silent-node rule alone wouldn't have fired
        (health,) = self.rows("health-loops.sql")
        self.assertEqual((health["loop"], health["state"]), ("factory", "died"))
        (node,) = self.rows("health-nodes.sql")
        self.assertEqual((node["status"], node["running"], node["stopped"], node["died"]), ("reporting", 0, 0, 1))

    def test_a_loop_stopped_on_purpose_shows_in_rq5_and_raises_nothing(self):
        (self.repo / ".loop" / "status.json").write_text(json.dumps({"queue": [], "issues": [], "ended": "stop"}), encoding="utf-8")
        (self.repo / ".loop" / "lock").unlink(missing_ok=True)
        send_usage.send_heartbeat(self.repo)
        validator.sort_all(validator.FolderStore(self.store))
        (row,) = self.rows("alert-dead-loop.sql")
        self.assertEqual((row["loop"], row["stopped"]), ("bench/factory", 0))
        (node,) = self.rows("rq-5.sql")
        self.assertEqual((node["loops_alive"], node["loops_stopped_on_purpose"]), (0, 1))
        (health,) = self.rows("health-loops.sql")
        self.assertEqual(health["state"], "stopped")

    def test_health_lists_the_runs_that_opened_no_pull_request(self):
        self.rq7([run_line(1, "2026-11-20T10:00:00"), run_line(2, "2026-11-21T10:00:00", outcome="blocked"),
                  run_line(3, "2026-11-21T11:00:00", outcome="stopped")])
        failed = self.rows("health-failed-runs.sql")
        self.assertEqual([(r["issue"], r["outcome"]) for r in failed], [(3, "stopped"), (2, "blocked")])
        per_day = {(str(r["time"])[:10], r["outcome"]): r["runs"] for r in self.rows("health-failures-per-day.sql")}
        self.assertEqual(per_day, {("2026-11-21", "blocked"): 1, ("2026-11-21", "stopped"): 1})

    def test_pull_requests_by_project_count_an_issue_once_and_the_picker_narrows_every_activity_panel(self):
        self.rq7([run_line(1, "2026-11-20T10:00:00"), run_line(1, "2026-11-21T10:00:00"),
                  run_line(2, "2026-11-21T11:00:00", outcome="blocked"), run_line(3, "2026-11-21T12:00:00")])
        (prs,) = self.rows("activity-prs-by-project.sql")
        # issue 1 ran twice, one PR; no heartbeat carries them yet, so none is checked
        self.assertEqual((prs["project"], prs["not checked"], prs["merged"]), ("factory", 2, 0))
        db = self.connect()
        window = "$__timeFilter(CAST(started AS TIMESTAMP))"
        for panel in json.loads(render.activity())["panels"]:
            text = panel["targets"][0]["rawSql"]
            self.assertIn("${project:sqlstring}", text, panel["title"])
            self.assertIn(window, text, panel["title"])
            counts = {}
            for picked in ("'factory'", "'another'"):
                run = text.replace("${project:sqlstring}", picked).replace(
                    window, "CAST(started AS TIMESTAMP) IS NOT NULL")
                cursor = db.execute(run)
                head = [d[0] for d in cursor.description]
                counts[picked] = [dict(zip(head, row)) for row in cursor.fetchall()]
            if panel["title"].startswith("Work done"):
                self.assertEqual((len(counts["'factory'"]), len(counts["'another'"])), (4, 0))
            if panel["title"].startswith("Pull requests"):
                self.assertEqual(counts["'another'"], [])

    # -- RQ-10: the step timeline ------------------------------------------------------------------

    def utc_clock(self):
        """Run this test on a UTC clock, so a local time the loop writes here is its own UTC."""
        if not hasattr(time, "tzset"):
            self.skipTest("no tzset on this platform")
        zone = os.environ.get("TZ")
        os.environ["TZ"] = "UTC"
        time.tzset()
        self.addCleanup(time.tzset)
        self.addCleanup(lambda: os.environ.pop("TZ", None) if zone is None else os.environ.__setitem__("TZ", zone))

    def steps_store(self):
        """Two runs of issue 5 on node bench, one from before steps; on node other, issue 5 too, and a project's run."""
        self.utc_clock()
        write_lines(self.repo / ".loop" / "history.jsonl", [
            run_line(5, "2026-11-20T10:00:00", started="2026-11-20T09:00:00", run="5-2026-11-20T09:00:00",
                     steps=[["SHAPE", "2026-11-20T09:00:00"], ["BUILD", "2026-11-20T09:10:00"],
                            ["VALIDATE", "2026-11-20T09:40:00"]]),
            run_line(5, "2026-11-20T12:00:00", started="2026-11-20T11:00:00", run="5-2026-11-20T11:00:00",
                     outcome="blocked", steps=[["BUILD", "2026-11-20T11:00:00"]]),
            run_line(6, "2026-11-20T13:00:00")])
        found = export.bundle(self.repo, "2026-11-01", "2026-11-21")
        first = found["loop"][0]
        other = dict(found, node="other", bundle_id="d" * 64, loop=[
            dict(first, run="5-2026-11-20T09:30:00", started="2026-11-20T09:30:00", ended="2026-11-20T09:50:00",
                 steps=[["SHAPE", "2026-11-20T09:30:00Z"], ["BUILD", "2026-11-20T09:35:00Z"],
                        ["", "2026-11-20T09:50:00Z"]]),
            dict(first, run="7-2026-11-20T10:00:00", issue=7, project="app", started="2026-11-20T10:00:00",
                 ended="2026-11-20T10:30:00", steps=[["BUILD", "2026-11-20T10:00:00Z"], ["", "2026-11-20T10:30:00Z"]])])
        store = validator.FolderStore(self.store)
        for obj in (found, other):
            self.assertEqual(usage_shape.problems(obj), [])
            store.write(send_usage.key_for(obj, {"kind": "folder"}), json.dumps(obj).encode("utf-8"))
        validator.sort_all(store)

    def beat(self, ts, alive):
        """Node bench's heartbeat: its factory loop at BUILD on #9 and its app loop at VALIDATE on #3."""
        def loop(label, issue, step, since):
            return {"label": label, "alive": alive, "on_purpose": False, "waiting": 0, "issue": issue, "tokens": None,
                    "budget": None, "repo": None, "prs": [],
                    "work": [{"issue": issue, "step": step, "round": 1, "max_rounds": None, "pr": None,
                              "since": since, "tokens": None}]}
        obj = dict(send_usage.heartbeat(self.repo), ts=ts,
                   loops=[loop("factory", 9, "BUILD", "2026-11-21T08:30:00Z"),
                          loop("app", 3, "VALIDATE", "2026-11-21T08:45:00Z")])
        self.assertEqual(usage_shape.problems(obj), [])
        path = self.store / "incoming" / "bench" / "heartbeat" / (ts.replace(":", "") + ".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj), encoding="utf-8")
        validator.sort_all(validator.FolderStore(self.store))

    def test_loop_steps_end_each_step_at_the_next_or_at_the_runs_end(self):
        self.steps_store()
        cursor = self.connect().execute("SELECT * FROM loop_steps ORDER BY node, project, start")
        self.assertEqual([d[0] for d in cursor.description], ["node", "project", "issue", "run", "step", "start", "end"])
        utc = datetime.timezone.utc
        got = [(r[0], r[1], r[2], r[4], r[5].astimezone(utc).strftime("%d %H:%M"), r[6].astimezone(utc).strftime("%d %H:%M"))
               for r in cursor.fetchall()]
        # Issue 6's run, from before steps, has none; neither the other node's #5 nor #5's second run takes an end.
        self.assertEqual(got, [
            ("bench", "factory", 5, "SHAPE", "20 09:00", "20 09:10"),
            ("bench", "factory", 5, "BUILD", "20 09:10", "20 09:40"),
            ("bench", "factory", 5, "VALIDATE", "20 09:40", "20 10:00"),
            ("bench", "factory", 5, "BUILD", "20 11:00", "20 12:00"),
            ("other", "app", 7, "BUILD", "20 10:00", "20 10:30"),
            ("other", "factory", 5, "SHAPE", "20 09:30", "20 09:35"),
            ("other", "factory", 5, "BUILD", "20 09:35", "20 09:50")])

    def timeline(self, picked):
        """The step timeline panel's rendered SQL, with the picker set to picked and no time range, as lanes."""
        (panel,) = [p for p in json.loads(render.health())["panels"] if p["type"] == "state-timeline"]
        text = panel["targets"][0]["rawSql"]
        window = '$__timeFilter("end")'
        self.assertIn(window, text)
        cursor = self.connect().execute(
            text.replace("${project:sqlstring}", picked).replace(window, '"end" IS NOT NULL'))
        self.assertEqual([d[0] for d in cursor.description], ["time", "lane", "state"])
        lanes = {}
        for at, lane, state in cursor.fetchall():
            lanes.setdefault(lane, []).append((at.astimezone(datetime.timezone.utc).strftime("%d %H:%M"), state))
        return lanes

    def test_the_step_timeline_draws_a_lane_for_each_node_and_loop_and_the_picker_narrows_it(self):
        self.steps_store()
        self.beat("2026-11-21T09:00:00Z", alive=True)
        factory = self.timeline("'factory'")
        self.assertEqual(sorted(factory), ["bench / factory", "other / factory"])
        # Idle between runs is empty, and the live step runs from its start to the heartbeat.
        self.assertEqual(factory["bench / factory"], [
            ("20 09:00", "SHAPE #5"), ("20 09:10", "BUILD #5"), ("20 09:40", "VALIDATE #5"), ("20 10:00", None),
            ("20 11:00", "BUILD #5"), ("20 12:00", None), ("21 08:30", "BUILD #9"), ("21 09:00", None)])
        self.assertEqual(factory["other / factory"], [("20 09:30", "SHAPE #5"), ("20 09:35", "BUILD #5"),
                                                      ("20 09:50", None)])
        app = self.timeline("'app'")
        self.assertEqual(app, {"bench / app": [("21 08:45", "VALIDATE #3"), ("21 09:00", None)],
                               "other / app": [("20 10:00", "BUILD #7"), ("20 10:30", None)]})
        self.assertEqual(self.timeline("'another'"), {})
        # A loop that's no longer alive adds no live step.
        self.beat("2026-11-21T10:00:00Z", alive=False)
        self.assertEqual(self.timeline("'factory'")["bench / factory"][-2:], [("20 11:00", "BUILD #5"), ("20 12:00", None)])
        self.assertNotIn("bench / app", self.timeline("'app'"))

    def test_the_step_timeline_shows_the_step_that_began_last_where_two_issues_overlap(self):
        self.utc_clock()
        write_lines(self.repo / ".loop" / "history.jsonl", [
            run_line(1, "2026-11-20T10:00:00", started="2026-11-20T09:00:00", run="1-2026-11-20T09:00:00",
                     steps=[["BUILD", "2026-11-20T09:00:00"]]),
            run_line(2, "2026-11-20T09:45:00", started="2026-11-20T09:15:00", run="2-2026-11-20T09:15:00",
                     steps=[["SHAPE", "2026-11-20T09:15:00"], ["TEST", "2026-11-20T09:30:00"]])])
        found = export.bundle(self.repo, "2026-11-01", "2026-11-21")
        send_usage.send_bundle(self.repo, json.dumps(found).encode("utf-8"), send_usage.store_of(export.config(self.repo)))
        validator.sort_all(validator.FolderStore(self.store))
        self.assertEqual(self.timeline("'factory'")["bench / factory"], [
            ("20 09:00", "BUILD #1"), ("20 09:15", "SHAPE #2"), ("20 09:30", "TEST #2"), ("20 09:45", "BUILD #1"),
            ("20 10:00", None)])

    def test_rq9_counts_pull_requests_merged_and_closed_from_the_heartbeat(self):
        """RQ-9: each PR the loop opened, split by where it ended up, from the latest heartbeat."""
        self.rq7([run_line(1, "2026-11-20T10:00:00"), run_line(2, "2026-11-21T10:00:00"),
                  run_line(3, "2026-11-21T11:00:00")])
        rows = [{"number": 1, "state": "pr", "pr": "https://github.com/o/r/pull/11", "pr_opened_at": "2026-11-20T10:00:00",
                 "pr_state": "merged", "pr_closed_at": "2026-11-21T09:00:00Z"},
                {"number": 2, "state": "pr", "pr": "https://github.com/o/r/pull/12", "pr_opened_at": "2026-11-21T10:00:00",
                 "pr_state": "closed", "pr_closed_at": "2026-11-21T12:00:00Z"},
                {"number": 3, "state": "pr", "pr": "https://github.com/o/r/pull/13", "pr_opened_at": "2026-11-21T11:00:00"}]
        (self.repo / ".loop").mkdir(exist_ok=True)
        (self.repo / ".loop" / "status.json").write_text(json.dumps({"queue": [], "issues": rows}), encoding="utf-8")
        with mock.patch.object(send_usage, "PR_DAYS", 100000):
            send_usage.send_heartbeat(self.repo)
        validator.sort_all(validator.FolderStore(self.store))
        states = sorted(self.connect().execute("SELECT issue, state FROM loop_prs").fetchall())
        self.assertEqual(states, [(1, "merged"), (2, "closed"), (3, "open")])
        (prs,) = self.rows("activity-prs-by-project.sql")
        self.assertEqual({k: prs[k] for k in ("project", "merged", "closed", "still open", "not checked")},
                         {"project": "factory", "merged": 1, "closed": 1, "still open": 0, "not checked": 1})
        # The factory's loop here isn't running, so its open PR is not checked; once it runs, it's still open.
        (self.repo / ".loop" / "lock").write_text(str(os.getpid()), encoding="utf-8")  # this process: a running loop
        later = "2099-01-01T00:00:00Z"  # the store keeps only a node's newest heartbeat
        with mock.patch.object(send_usage, "PR_DAYS", 100000), \
                mock.patch.object(send_usage.usage_log, "stamp_of", lambda now=None: later):
            send_usage.send_heartbeat(self.repo)
        validator.sort_all(validator.FolderStore(self.store))
        (row,) = self.rows("activity-prs-by-project.sql")
        self.assertEqual((row["merged"], row["still open"], row["not checked"]), (1, 1, 0))

    def test_a_node_name_with_a_space_is_accepted_under_its_safe_name(self):
        cfg = json.loads((self.repo / ".sanvio" / "export.json").read_text(encoding="utf-8"))
        (self.repo / ".sanvio" / "export.json").write_text(json.dumps(dict(cfg, node="Bench Mac's")), encoding="utf-8")
        self.send_days()
        send_usage.send_heartbeat(self.repo)
        results = validator.sort_all(validator.FolderStore(self.store))
        self.assertTrue(results)
        self.assertTrue(all(reason is None for _, reason in results), results)
        self.assertEqual({r["node"] for r in self.rows("rq-5.sql")}, {"Bench_Mac_s"})

    def test_a_viewer_query_reads_the_store_and_no_other_file(self):
        validator.sort_all(validator.FolderStore(self.store))
        db = self.connect()
        with self.assertRaises(Exception):
            db.execute("SELECT * FROM read_text('/etc/hosts')").fetchall()
        with self.assertRaises(Exception):
            db.execute("SET enable_external_access = true")

    def test_rq6_reads_detailed_commands(self):
        usage_log.opt_in(self.repo, now=datetime.datetime(2026, 11, 20, tzinfo=datetime.timezone.utc))
        write_lines(usage_log.commands_path(self.repo), [
            {"ts": "2026-11-21T09:00:00Z", "session": "b", "verdict": "ran", "text": "git status", "redactions": 0},
            {"ts": "2026-11-21T09:01:00Z", "session": "b", "verdict": "refused", "text": "git push", "redactions": 0}])
        found = export.bundle(self.repo, "2026-11-20", "2026-11-21", "detailed")
        path = self.repo / "detailed.json"
        path.write_text(json.dumps(found), encoding="utf-8")
        send_usage.send_file(self.repo, path)
        validator.sort_all(validator.FolderStore(self.store))
        (row,) = self.rows("rq-6.sql", detailed=True)
        self.assertEqual((row["program"], row["runs"], row["refused"]), ("git", 2, 1))
        with self.assertRaises(Exception):
            self.rows("rq-6.sql")  # the general data source has no commands view


if __name__ == "__main__":
    unittest.main()
