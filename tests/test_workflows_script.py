"""Run with: python3 -m unittest discover -s tests

scripts/workflows.py lists the workflows in a folder and shows one only in a way
it may run, and the run-workflow skill runs it first and never sends.
"""
import contextlib
import hashlib
import io
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

ROOT= Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "workflows.py"
GATEWAY = ROOT / "scripts" / "gateway.py"  # a smaller factory's core may not have it
# Why the tests that need it are skipped. tests/test_extensions_manifest.py looks for it, so none is skipped there.
NO_GATEWAY = "scripts/gateway.py isn't in this factory's core, and these tests run it"
SKILL = ROOT / "skills" / "run-workflow" / "SKILL.md"
EXAMPLES = "examples/workflows"


def run(*args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, str(SCRIPT)] + list(args), cwd=str(ROOT), env=env,
                          capture_output=True, text=True, timeout=60, encoding="utf-8")


def snapshot(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "dir"
            for p in root.rglob("*")}


class TheExample(unittest.TestCase):
    def test_list_names_supplier_terms_with_its_owner_status_and_runs(self):
        done = run("list", "--dir", EXAMPLES)
        self.assertEqual(done.returncode, 0, done.stderr)
        owner = json.loads((ROOT / EXAMPLES / "supplier-terms" / "workflow.json").read_text(encoding="utf-8"))["owner"]
        self.assertIn("supplier-terms\t{}\tdraft\tchat,loop\tfunction=finance,process=review".format(owner),
                      done.stdout.splitlines())

    def test_show_prints_paths_from_the_root(self):
        done = run("show", "supplier-terms", "--dir", EXAMPLES)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('"gate": "examples/workflows/supplier-terms/gates/supplier_terms_gate.py"', done.stdout)
        self.assertIn('"blueprint": "examples/blueprints/supplier-terms.md"', done.stdout)
        manifest = json.loads(done.stdout)
        self.assertTrue((ROOT / manifest["gate"]).is_file())
        self.assertTrue((ROOT / manifest["blueprint"]).is_file())

    def test_a_missing_name_exits_1_and_names_it(self):
        done = run("show", "no-such-workflow", "--dir", EXAMPLES)
        self.assertEqual(done.returncode, 1)
        self.assertIn("no workflow named no-such-workflow", done.stderr)
        self.assertEqual(done.stdout, "")

    def test_a_name_that_climbs_out_is_refused(self):
        done = run("show", "../supplier-terms", "--dir", EXAMPLES + "/supplier-terms")
        self.assertEqual(done.returncode, 1)
        self.assertIn("no workflow named ../supplier-terms", done.stderr)
        self.assertEqual(done.stdout, "")

    def test_it_runs_only_in_the_ways_its_runs_list(self):
        self.assertEqual(run("show", "supplier-terms", "--dir", EXAMPLES, "--as", "schedule").returncode, 1)
        self.assertEqual(run("show", "supplier-terms", "--dir", EXAMPLES, "--as", "loop").returncode, 0)

    def test_leaving_out_as_acts_as_chat(self):
        default = run("show", "supplier-terms", "--dir", EXAMPLES)
        chat = run("show", "supplier-terms", "--dir", EXAMPLES, "--as", "chat")
        self.assertEqual(default.returncode, 0, default.stderr)
        self.assertEqual(default.stdout, chat.stdout)

    def test_chain_supplier_terms_prints_it_then_supplier_setup(self):
        done = run("chain", "supplier-terms", "--dir", EXAMPLES)
        self.assertEqual(done.returncode, 0, done.stderr)
        names = [line.split("\t")[0] for line in done.stdout.splitlines()]
        self.assertEqual(names, ["supplier-terms", "supplier-setup"])
        self.assertNotIn("event-contacts", names)


class TempWorkflows(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name) / "workflows"
        self.dir.mkdir()

    def add(self, name, **fields):
        manifest = {"name": name, "owner": "Ana Ruiz, office lead", "status": "live", "runs": ["chat"],
                    "gate": "gates/{}_gate.py".format(name), "restricted_data": "none"}
        manifest.update(fields)
        (self.dir / name).mkdir()
        (self.dir / name / "workflow.json").write_text(json.dumps(manifest), encoding="utf-8")

    def show(self, name, mode=None):
        args = ["show", name, "--dir", str(self.dir)] + (["--as", mode] if mode else [])
        return run(*args)

    def test_a_retired_workflow_is_refused_in_every_mode(self):
        self.add("old-quotes", status="retired", runs=["chat", "loop", "schedule"])
        for mode in ("chat", "loop", "schedule"):
            done = self.show("old-quotes", mode)
            self.assertEqual(done.returncode, 1, mode)
            self.assertIn("retired", done.stderr)
            self.assertEqual(done.stdout, "")

    def test_restricted_data_is_refused_on_a_schedule_only(self):
        self.add("payroll", runs=["chat", "schedule"], restricted_data="personal")
        scheduled = self.show("payroll", "schedule")
        self.assertEqual(scheduled.returncode, 1)
        self.assertIn("restricted data", scheduled.stderr)
        self.assertEqual(self.show("payroll", "chat").returncode, 0)

    def test_names_that_reach_outside_one_workflow_folder_are_refused(self):
        self.add("new-quotes")
        (self.dir / "workflow.json").write_text(json.dumps({"name": "the folder itself", "runs": ["chat"]}), encoding="utf-8")
        for name in (".", "", "new-quotes\\..", "..\\workflows"):
            done = self.show(name)
            self.assertEqual(done.returncode, 1, repr(name))
            self.assertIn("no workflow named", done.stderr)
            self.assertEqual(done.stdout, "")

    def test_a_schedule_with_restricted_data_not_stated_is_refused(self):
        self.add("weekly-orders", runs=["schedule"])
        path = self.dir / "weekly-orders" / "workflow.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        del manifest["restricted_data"]
        path.write_text(json.dumps(manifest), encoding="utf-8")
        done = self.show("weekly-orders", "schedule")
        self.assertEqual(done.returncode, 1)
        self.assertIn("not stated", done.stderr)
        self.assertEqual(done.stdout, "")

    def test_a_broken_manifest_is_reported_and_the_others_still_list(self):
        self.add("new-quotes")
        for name, text in (("not-json", "{ half a manifest"), ("a-list", "[1, 2]")):
            (self.dir / name).mkdir()
            (self.dir / name / "workflow.json").write_text(text, encoding="utf-8")
        listed = run("list", "--dir", str(self.dir))
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertEqual(listed.stdout.splitlines(), ["new-quotes\tAna Ruiz, office lead\tlive\tchat\t"])
        self.assertIn("can't be read", listed.stderr)
        self.assertIn("isn't a JSON object", listed.stderr)
        for name, why in (("not-json", "can't be read"), ("a-list", "isn't a JSON object")):
            done = self.show(name)
            self.assertEqual(done.returncode, 1, name)
            self.assertIn(why, done.stderr)
            self.assertEqual(done.stdout, "")

    def test_a_schedule_with_no_restricted_data_is_allowed(self):
        self.add("weekly-orders", runs=["schedule"], restricted_data="none")
        done = self.show("weekly-orders", "schedule")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["name"], "weekly-orders")

    def test_one_refusal_leaves_the_next_workflow_runnable(self):
        self.add("old-quotes", status="retired")
        self.add("new-quotes")
        self.assertEqual(self.show("old-quotes").returncode, 1)
        done = self.show("new-quotes")
        self.assertEqual(done.returncode, 0, done.stderr)
        gate = json.loads(done.stdout)["gate"]
        self.assertEqual(Path(os.path.normpath(str(ROOT / gate))), (self.dir / "new-quotes" / "gates" /
                                                                    "new-quotes_gate.py").resolve())

    def test_dir_lists_only_that_folders_workflows(self):
        self.add("new-quotes")
        done = run("list", "--dir", str(self.dir))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.splitlines(), ["new-quotes\tAna Ruiz, office lead\tlive\tchat\t"])

    def test_an_empty_folder_says_so_and_exits_0(self):
        done = run("list", "--dir", str(self.dir))
        self.assertEqual(done.returncode, 0)
        self.assertIn("no workflows in", done.stdout)

    def test_list_and_show_change_no_file(self):
        self.add("old-quotes", status="retired")
        self.add("new-quotes", runs=["chat", "schedule"], restricted_data="personal")
        (self.dir / "new-quotes" / "notes.md").write_text("kept as it is\n", encoding="utf-8")
        before = snapshot(self.dir.parent)
        run("list", "--dir", str(self.dir))
        for name in ("old-quotes", "new-quotes", "missing"):
            for mode in ("chat", "loop", "schedule"):
                self.show(name, mode)
        self.assertEqual(snapshot(self.dir.parent), before)


sys.path.insert(0, str(ROOT / "scripts"))
import workflows  # noqa: E402 (the import needs scripts/ on the path first)

FUNCTIONS = ["finance", "operations", "sales", "people", "compliance", "customer service"]
PROCESSES = ["intake", "review", "scoring", "drafting", "reporting"]


class Facets(unittest.TestCase):
    """The facets file declares each facet and its values; list shows a workflow's facets and filters by them."""

    setUp = TempWorkflows.setUp
    add = TempWorkflows.add

    def listed(self, *facets, where=None):
        args = ["list", "--dir", where or str(self.dir)]
        for pair in facets:
            args += ["--facet", pair]
        return run(*args)

    def names(self, done):
        return [line.split("\t")[0] for line in done.stdout.splitlines()]

    def test_read_facets_refuses_each_bad_file_with_one_line(self):
        good = {"description": "The team", "values": {"finance": "Money in and out"}}
        for text, why in (
                ("{ half a file", "can't be read"),
                ("[1, 2]", "isn't a JSON object"),
                ("{}", "declares no facets"),
                (json.dumps({"function": "finance"}), 'facet "function" isn\'t an object'),
                (json.dumps({"function": dict(good, description="")}), 'facet "function" has no description'),
                (json.dumps({"function": {"values": good["values"]}}), 'facet "function" has no description'),
                (json.dumps({"function": dict(good, values={})}), 'facet "function" has no values'),
                (json.dumps({"function": {"description": "The team"}}), 'facet "function" has no values'),
                (json.dumps({"function": dict(good, values={"finance": ""})}),
                 'value "finance" of facet "function" has no description'),
                (json.dumps({"function": dict(good, required="yes")}), "required that isn't true or false")):
            with self.subTest(why=why, text=text):
                path = self.dir / "facets.json"
                path.write_text(text, encoding="utf-8")
                facets, problem = workflows.read_facets(path)
                self.assertIsNone(facets)
                self.assertIn(why, problem)
                self.assertNotIn("\n", problem)

    def test_read_facets_takes_a_missing_required_as_optional(self):
        path = self.dir / "facets.json"
        path.write_text(json.dumps({"function": {"description": "The team", "values": {"finance": "Money"}}}),
                        encoding="utf-8")
        facets, problem = workflows.read_facets(path)
        self.assertIsNone(problem)
        self.assertNotIn("required", facets["function"])

    def test_the_shipped_facets_file_loads_with_its_values(self):
        facets, problem = workflows.read_facets(ROOT / "workflows" / "facets.json")
        self.assertIsNone(problem)
        self.assertEqual(list(facets), ["function", "process"])
        self.assertIs(facets["function"]["required"], True)
        self.assertIs(facets["process"].get("required", False), False)
        self.assertEqual(list(facets["function"]["values"]), FUNCTIONS)
        self.assertEqual(list(facets["process"]["values"]), PROCESSES)

    def test_the_facets_file_is_the_folders_own_else_the_factorys(self):
        self.assertEqual(workflows.facets_file(self.dir), ROOT / "workflows" / "facets.json")
        (self.dir / "facets.json").write_text("{}", encoding="utf-8")
        self.assertEqual(workflows.facets_file(self.dir), self.dir / "facets.json")

    def test_list_facet_function_finance_lists_the_two_supplier_examples(self):
        done = self.listed("function=finance", where=EXAMPLES)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.names(done), ["supplier-setup", "supplier-terms"])

    def test_list_facet_function_operations_lists_neither_example_and_exits_0(self):
        done = self.listed("function=operations", where=EXAMPLES)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, "")

    def test_a_repeated_facet_keeps_only_workflows_matching_every_pair(self):
        self.add("terms", facets={"function": "finance", "process": "review"})
        self.add("invoices", facets={"function": "finance", "process": "intake"})
        self.add("leads", facets={"function": "sales", "process": "review"})
        self.assertEqual(self.names(self.listed("function=finance")), ["invoices", "terms"])
        self.assertEqual(self.names(self.listed("function=finance", "process=review")), ["terms"])
        self.assertEqual(self.names(self.listed("process=review", "function=sales")), ["leads"])
        both = self.listed("function=finance", "function=sales")
        self.assertEqual(both.returncode, 0, both.stderr)
        self.assertEqual(both.stdout, "")

    def test_a_facet_value_with_a_space_splits_on_the_first_equals_only(self):
        self.add("complaints", facets={"function": "customer service"})
        self.add("terms", facets={"function": "finance"})
        done = self.listed("function=customer service")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.splitlines(),
                         ["complaints\tAna Ruiz, office lead\tlive\tchat\tfunction=customer service"])

    def test_an_undeclared_facet_or_value_exits_1_with_one_line(self):
        self.add("terms", facets={"function": "finance"})
        for pair, says in (("team=kitchen", '"team" isn\'t a declared facet; the facets are function, process'),
                           ("function=Finance", '"Finance" isn\'t a value of function; its values are finance, '),
                           ("function=purchasing", '"purchasing" isn\'t a value of function'),
                           ("function", "isn't NAME=VALUE"),
                           ("=finance", "isn't NAME=VALUE")):
            with self.subTest(pair=pair):
                done = self.listed(pair)
                self.assertEqual(done.returncode, 1)
                self.assertEqual(done.stdout, "")
                self.assertEqual(len(done.stderr.splitlines()), 1, done.stderr)
                self.assertIn(says, done.stderr)

    def test_a_bad_facets_file_blocks_the_facet_filter_but_not_the_listing(self):
        self.add("terms", facets={"function": "finance"})
        (self.dir / "facets.json").write_text("{ half a file", encoding="utf-8")
        done = self.listed("function=finance")
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stdout, "")
        self.assertEqual(len(done.stderr.splitlines()), 1, done.stderr)
        self.assertIn("--facet can't be used: ", done.stderr)
        plain = self.listed()
        self.assertEqual(plain.returncode, 0, plain.stderr)
        self.assertEqual(self.names(plain), ["terms"])

    def test_a_folders_own_facets_file_is_the_one_the_facet_filter_reads(self):
        self.add("loaves", facets={"function": "bread"})
        (self.dir / "facets.json").write_text(json.dumps(
            {"function": {"description": "The kitchen's teams", "required": True,
                          "values": {"bread": "Loaves and rolls"}}}), encoding="utf-8")
        done = self.listed("function=bread")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.names(done), ["loaves"])
        self.assertEqual(self.listed("function=finance").returncode, 1)

    def test_the_last_column_is_the_facets_in_the_manifests_order(self):
        self.add("terms", facets={"process": "review", "function": "finance"})
        done = self.listed()
        self.assertEqual(done.stdout.splitlines(),
                         ["terms\tAna Ruiz, office lead\tlive\tchat\tprocess=review,function=finance"])

    def test_the_example_lists_its_facets_in_the_fifth_column(self):
        done = self.listed(where=EXAMPLES)
        self.assertEqual(done.returncode, 0, done.stderr)
        lines = {line.split("\t")[0]: line.split("\t") for line in done.stdout.splitlines()}
        self.assertEqual(lines["supplier-terms"][4], "function=finance,process=review")
        self.assertEqual(lines["supplier-setup"][4], "function=finance,process=drafting")
        self.assertEqual(lines["event-contacts"][4], "function=sales,process=intake")

    def test_a_broken_manifest_is_still_reported_while_the_others_are_filtered_by_facet(self):
        self.add("terms", facets={"function": "finance"})
        self.add("leads", facets={"function": "sales"})
        (self.dir / "not-json").mkdir()
        (self.dir / "not-json" / "workflow.json").write_text("{ half a manifest", encoding="utf-8")
        done = self.listed("function=sales")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.names(done), ["leads"])
        self.assertIn("can't be read", done.stderr)

    def test_a_workflow_with_no_facets_lists_without_a_facet_and_drops_out_with_one(self):
        self.add("plain")
        self.add("terms", facets={"function": "finance"})
        done = self.listed()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.splitlines(), ["plain\tAna Ruiz, office lead\tlive\tchat\t",
                                                    "terms\tAna Ruiz, office lead\tlive\tchat\tfunction=finance"])
        self.assertEqual(self.names(self.listed("function=finance")), ["terms"])

    def test_facets_that_arent_an_object_show_empty_and_never_match(self):
        self.add("odd", facets=["function=finance"])
        done = self.listed()
        self.assertEqual(done.stdout.splitlines(), ["odd\tAna Ruiz, office lead\tlive\tchat\t"])
        self.assertEqual(self.listed("function=finance").stdout, "")


class Chain(unittest.TestCase):
    """chain prints the chain through a workflow: what leads to it, it, and what it leads to, one step a line."""

    setUp = TempWorkflows.setUp
    add = TempWorkflows.add

    def chain(self, name):
        return run("chain", name, "--dir", str(self.dir))

    def line(self, name, approves="Finance lead", runs="chat"):
        return "\t".join([name, "Ana Ruiz, office lead", approves, runs])

    def test_chain_prints_upstream_then_the_workflow_then_downstream(self):
        self.add("intake", approves="Office lead", next=["terms"])
        self.add("terms", approves="Finance lead", runs=["chat", "loop"], next=["setup", "archive"])
        self.add("setup", approves="Purchasing lead", next=["archive"])
        self.add("archive", approves="Records lead", status="retired")
        done = self.chain("terms")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.splitlines(), [self.line("intake", "Office lead"),
                                                    self.line("terms", runs="chat,loop"),
                                                    self.line("setup", "Purchasing lead"),
                                                    self.line("archive", "Records lead")])
        self.assertEqual(self.chain("archive").stdout.splitlines()[0], self.line("intake", "Office lead"))

    def test_chain_breaks_ties_by_name(self):
        self.add("terms", approves="Finance lead", next=["zeta", "alpha"])
        self.add("zeta", approves="Finance lead")
        self.add("alpha", approves="Finance lead")
        done = self.chain("terms")
        self.assertEqual([line.split("\t")[0] for line in done.stdout.splitlines()], ["terms", "alpha", "zeta"])

    def test_chain_leaves_out_workflows_not_on_it(self):
        self.add("terms", approves="Finance lead", next=["setup"])
        self.add("setup", approves="Finance lead")
        self.add("leads", approves="Finance lead")
        self.add("vendors", approves="Finance lead", next=["setup"])
        done = self.chain("terms")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([line.split("\t")[0] for line in done.stdout.splitlines()], ["terms", "setup"])
        alone = self.chain("leads")
        self.assertEqual(alone.stdout.splitlines(), [self.line("leads")])

    def test_chain_with_a_loop_ends_and_prints_each_step_once(self):
        self.add("intake", approves="Finance lead", next=["terms"])
        self.add("terms", approves="Finance lead", next=["setup"])
        self.add("setup", approves="Finance lead", next=["terms", "setup"])
        done = self.chain("terms")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([line.split("\t")[0] for line in done.stdout.splitlines()], ["intake", "setup", "terms"])

    def test_chain_skips_a_next_that_names_no_workflow(self):
        self.add("terms", approves="Finance lead", next=["ghost", "broken"])
        (self.dir / "broken").mkdir()
        (self.dir / "broken" / "workflow.json").write_text("{ half", encoding="utf-8")
        done = self.chain("terms")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.splitlines(), [self.line("terms")])

    def test_chain_of_a_missing_or_climbing_name_exits_1(self):
        self.add("terms", approves="Finance lead")
        (self.dir / "workflow.json").write_text(json.dumps({"name": "the folder itself"}), encoding="utf-8")
        for name in ("missing", "../workflows/terms", "..", ".", "", "terms\\.."):
            with self.subTest(name=name):
                done = self.chain(name)
                self.assertEqual(done.returncode, 1)
                self.assertIn("no workflow named", done.stderr)
                self.assertEqual(done.stdout, "")

    def test_chain_of_a_workflow_that_cant_be_read_exits_1(self):
        (self.dir / "terms").mkdir()
        (self.dir / "terms" / "workflow.json").write_text("[1, 2]", encoding="utf-8")
        done = self.chain("terms")
        self.assertEqual(done.returncode, 1)
        self.assertIn("isn't a JSON object", done.stderr)
        self.assertEqual(done.stdout, "")

    def test_chain_changes_no_file(self):
        self.add("terms", approves="Finance lead", next=["setup"])
        self.add("setup", approves="Finance lead", next=["terms"])
        before = snapshot(self.dir.parent)
        for name in ("terms", "setup", "missing"):
            self.chain(name)
        self.assertEqual(snapshot(self.dir.parent), before)


GOOD_SOURCE = {"repo": "https://example.invalid/acme/wf.git", "ref": "main", "path": "workflows/new-quotes",
               "commit": "0123456789abcdef0123456789abcdef01234567"}


class Source(unittest.TestCase):
    """A `source` block, where the workflow was installed from, is shown only when it's sound."""

    setUp = TempWorkflows.setUp
    add = TempWorkflows.add
    show = TempWorkflows.show

    def with_source(self, name="new-quotes", **changes):
        source = dict(GOOD_SOURCE, **changes)
        self.add(name, source=source)
        return self.show(name)

    def test_a_good_source_shows_with_it_unchanged(self):
        done = self.with_source()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["source"], GOOD_SOURCE)

    def test_no_source_shows_as_it_always_did(self):
        self.add("new-quotes")
        done = self.show("new-quotes")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("source", json.loads(done.stdout))

    def test_each_bad_source_is_refused_with_its_reason(self):
        bad = [
            ({"repo": "http://example.invalid/acme/wf.git"}, "https://"),
            ({"repo": "ssh://git@example.invalid/acme/wf.git"}, "https://"),
            ({"repo": "git@example.invalid:acme/wf.git"}, "https://"),
            ({"repo": "https://u:p" + "@example.invalid/acme/wf.git"}, "credentials"),
            ({"repo": 7}, "https://"),
            ({"repo": "https://"}, "https://"),
            ({"repo": "https://example.invalid/acme/wf.git --upload-pack=x"}, "https://"),
            ({"repo": "https://example.invalid/acme/\twf.git"}, "https://"),
            ({"ref": ""}, "ref"),
            ({"ref": 3}, "ref"),
            ({"ref": "--upload-pack=x"}, "ref"),
            ({"ref": "-main"}, "ref"),
            ({"path": "/abs"}, "path"),
            ({"path": ""}, "path"),
            ({"path": "/"}, "path"),
            ({"path": "a/../b"}, "path"),
            ({"path": ".."}, "path"),
            ({"path": "a/./b"}, "path"),
            ({"path": "."}, "path"),
            ({"path": "a//b"}, "path"),
            ({"path": "a\\b"}, "path"),
            ({"commit": "0123456789abcdef0123456789abcdef0123456"}, "commit"),
            ({"commit": "0123456789ABCDEF0123456789ABCDEF01234567"}, "commit"),
            ({"commit": "0123456789abcdef0123456789abcdef0123456g"}, "commit"),
            ({"commit": "main"}, "commit"),
        ]
        for number, (changes, why) in enumerate(bad):
            with self.subTest(changes=changes):
                done = self.with_source("quotes-{}".format(number), **changes)
                self.assertEqual(done.returncode, 1, done.stdout)
                self.assertIn("source", done.stderr)
                self.assertIn(why, done.stderr)
                self.assertEqual(done.stdout, "")

    def test_a_source_that_isnt_an_object_is_refused(self):
        self.add("new-quotes", source="https://example.invalid/acme/wf.git")
        done = self.show("new-quotes")
        self.assertEqual(done.returncode, 1)
        self.assertIn("isn't an object", done.stderr)

    def test_the_example_records_a_sound_source_and_still_shows(self):
        manifest = json.loads((ROOT / EXAMPLES / "supplier-terms" / "workflow.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["source"]["path"], "examples/workflows/supplier-terms")
        done = run("show", "supplier-terms", "--dir", EXAMPLES)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["source"], manifest["source"])


class FromRoot(unittest.TestCase):
    """A manifest path is written relative to the factory, or in full where there's no relative path."""

    def setUp(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        self.addCleanup(sys.path.remove, str(ROOT / "scripts"))
        import workflows
        self.workflows = workflows

    def test_a_path_inside_the_factory_is_relative(self):
        self.assertEqual(self.workflows.from_root(ROOT / "workflows" / "x", "../../docs/"), "docs/")

    def test_a_path_on_another_drive_is_written_in_full(self):
        from unittest import mock
        with mock.patch.object(self.workflows.os.path, "relpath", side_effect=ValueError("path is on mount 'C:'")):
            got = self.workflows.from_root(Path("/elsewhere/x"), "brief.md")
        self.assertEqual(got, Path(os.path.normpath("/elsewhere/x/brief.md")).as_posix())


MONDAY = "2026-12-21 "  # the day most of these tests happen on
# The agent `due` starts here: it logs its arguments and folder, does what a test adds, closes and records the run
# its prompt names, and exits as told.
FAKE_AGENT = """import json, os, sys
from pathlib import Path
note = None
name, run = sys.argv[2].split()[1], sys.argv[2].split("--run ")[1]
{body}
with open({log!r}, "a", encoding="utf-8") as log:
    log.write(json.dumps(dict(args=sys.argv[1:], cwd=os.getcwd(), note=note)) + "\\n")
if {finishes!r}:  # as run-workflow does, through workflows.py finish
    sys.path.insert(0, {scripts!r})
    import gateway
    gateway.finish(run)
if {records!r}:  # as run-workflow's last step does, through workflow_runs.py record
    os.makedirs({records!r}, exist_ok=True)
    with open(os.path.join({records!r}, name + ".jsonl"), "a", encoding="utf-8") as runs:
        runs.write(json.dumps(dict(run=run, mode="schedule")) + "\\n")
sys.exit({code})
"""
# Run mid-run by the agent: whether the workflow's lock is held, what's recorded as fired, and whether the firing in
# progress is this run's.
LOOK = """sys.path.insert(0, {scripts!r})
import workflows
try:
    workflows.lock_file(Path({lock!r})).close()
    note = ["free"]
except workflows.InProgress:
    note = ["held"]
state = json.loads(Path({state!r}).read_text(encoding="utf-8"))
note += [state["fired"], state["firing"]["run"] == run]
"""
# A separate process that takes a lock and keeps it until it's killed.
HOLDER = """import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import workflows
handle = workflows.lock_file(Path(sys.argv[2]))
print("held", flush=True)
sys.stdin.read()
"""


class Stopped(BaseException):
    """Stands in for a kill or a power cut: like them, nothing in `due` catches it."""


def at(text):
    """The local time a test calls now: a full date and time, or only a time, on MONDAY."""
    return datetime.fromisoformat(text if "-" in text else MONDAY + text)


@unittest.skipUnless(GATEWAY.is_file(), NO_GATEWAY)
class DueTriggers(unittest.TestCase):
    """due starts one run for each trigger that's due, with the clock, the agent and the folders passed in, so
    no real agent starts and no test waits for a time. The gateway's call log is in a temporary folder and it
    reads no loop.json, so this repo's own hooks never take part."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.dir = self.root / "workflows"
        self.dir.mkdir()
        self.state = self.root / "state" / "workflow-triggers"
        self.records = self.root / "state" / "workflow-runs"
        self.log = self.root / "agent.log"
        self.calls = self.root / "calls"
        import gateway  # here, because a smaller factory's core may not have it
        self.gateway = gateway
        for patch in (mock.patch.object(gateway, "CALLS", self.calls),
                      mock.patch.object(gateway, "CONFIG", self.root / "loop.json"),
                      mock.patch.dict(os.environ, SANVIO_GATEWAY_CALLS=str(self.calls))):  # the agent's own import
            patch.start()
            self.addCleanup(patch.stop)
        self.fake()

    def fake(self, body="", code=0, finishes=True, records=True):
        script = self.root / "agent.py"
        script.write_text(FAKE_AGENT.format(
            body=body, log=str(self.log), code=code, finishes=finishes, scripts=str(ROOT / "scripts"),
            records=str(self.records) if records else ""), encoding="utf-8")
        self.agent = [sys.executable, "-B", str(script)]

    def call_log(self, name="terms"):
        """The workflow's lines in the gateway's call log, oldest first."""
        path = self.calls / (name + ".jsonl")
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def outcomes(self, name="terms"):
        return [line["outcome"] for line in self.call_log(name)]

    def open_runs(self, name="terms"):
        return list(json.loads((self.calls / (name + ".json")).read_text(encoding="utf-8"))["open"])

    def chat(self, name="terms"):
        """The id of a chat run of the workflow, left open."""
        return self.gateway.invoke("workflows", name, "chat")

    def add(self, name, *triggers, **fields):
        """A workflow whose manifest passes check_manifest, with these triggers."""
        folder = self.dir / name
        for part in ("inbox", "out"):
            (folder / part).mkdir(parents=True)
        (folder / "inbox" / ".gitkeep").write_text("", encoding="utf-8")
        (folder / "part.md").write_text("Any part that only has to be there.\n", encoding="utf-8")
        manifest = {"name": name, "description": "A test workflow", "owner": "Ana Ruiz, office lead", "status": "live",
                    "runs": ["chat", "schedule"], "trigger": "When it says", "inputs": "inbox/", "output": "out/",
                    "approves": "Finance lead", "receives": "Purchasing", "never": ["sends anything"],
                    "restricted_data": "none", "triggers": list(triggers)}
        manifest.update({key: "part.md" for key in ("standard", "skill", "gate", "reviewer", "template", "blueprint")})
        manifest.update(fields)
        self.write_manifest(name, manifest)

    def write_manifest(self, name, manifest):
        (self.dir / name / "workflow.json").write_text(json.dumps(manifest), encoding="utf-8")

    def drop(self, workflow, name, text="A quote.\n", modified=1000):
        """A file in the workflow's inbox, modified at a time the test picks, in seconds."""
        path = self.dir / workflow / "inbox" / name
        path.write_text(text, encoding="utf-8")
        os.utime(str(path), ns=(modified * 10**9, modified * 10**9))
        return path

    def due(self, now, **options):
        """(exit code, stdout's lines, stderr's lines) for one `due` at this time."""
        options.setdefault("timeout", 60)
        clock = now if callable(now) else lambda: at(now)
        out, err = io.StringIO(), io.StringIO()
        self.printed = out  # for a `due` that's stopped, which returns nothing
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = workflows.due(self.dir, self.state, options.pop("agent", self.agent), clock, **options)
        return code, out.getvalue().splitlines(), err.getvalue().splitlines()

    def cut(self, point, now, **options):
        """One `due` at this time, stopped dead at this point: just after its first, second or third save ("save 1"),
        just after the run is open ("opened"), as the agent starts ("agent"), or once it has ended ("ended")."""
        save, opening, running, saves = workflows.save_state, workflows.open_run, workflows.run_agent, []

        def stop(here):
            if here == point:
                raise Stopped()

        def save_state(path, state):
            save(path, state)
            saves.append(path)
            stop("save {}".format(len(saves)))

        def open_run(*args, **more):
            run = opening(*args, **more)
            stop("opened")
            return run

        def run_agent(*args):
            stop("agent")
            line = running(*args)
            stop("ended")
            return line
        with mock.patch.multiple(workflows, save_state=save_state, open_run=open_run, run_agent=run_agent):
            with self.assertRaises(Stopped):
                self.due(now, **options)

    def started(self):
        """What the agent logged for each run so far, oldest first."""
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()] if self.log.exists() else []

    def names(self):
        return [entry["args"][1].split()[1] for entry in self.started()]

    def hold(self, name):
        """A live process holding the workflow's lock."""
        self.state.mkdir(parents=True, exist_ok=True)
        holder = subprocess.Popen([sys.executable, "-B", "-c", HOLDER, str(ROOT / "scripts"),
                                   str(self.state / (name + ".lock"))],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")

        def end():
            holder.kill()
            holder.communicate()
        self.addCleanup(end)
        self.assertEqual(holder.stdout.readline().strip(), "held")
        return holder

    # Schedules

    def test_due_starts_each_schedule_form_at_its_time_and_not_before(self):
        for number, (schedule, seen, before, on_time) in enumerate((
                ("daily 07:00", "2026-12-20 12:00", "2026-12-21 06:59:59", "2026-12-21 07:00"),
                ("daily 00:00", "2026-12-20 12:00", "2026-12-20 23:59:59", "2026-12-21 00:00"),
                ("weekdays 07:00", "2026-12-18 07:00", "2026-12-21 06:59:59", "2026-12-21 07:00"),  # over a weekend
                ("mon,wed 07:00", "2026-12-21 07:00", "2026-12-23 06:59:59", "2026-12-23 07:00"),
                ("mon 07:00", "2026-12-14 07:00", "2026-12-21 06:59:59", "2026-12-21 07:00"),  # a whole week
                ("sun 07:00", "2026-12-21 07:00", "2026-12-27 06:59:59", "2026-12-27 07:00"),
                ("hourly :15", "2026-12-21 07:15", "2026-12-21 08:14:59", "2026-12-21 08:15"),
                ("hourly :50", "2026-12-20 23:50", "2026-12-21 00:49:59", "2026-12-21 00:50"))):
            with self.subTest(schedule=schedule):
                name = "form-{}".format(number)
                self.add(name, {"schedule": schedule})
                self.assertEqual(self.due(seen), (0, [], []))
                self.assertEqual(self.due(before), (0, [], []))
                code, out, err = self.due(on_time)
                self.assertEqual((code, len(out), err), (0, 1, []), out)
                self.assertIn(name, out[0])
                self.assertIn(schedule, out[0])
                self.assertEqual(self.names()[number:], [name])
                (self.dir / name / "workflow.json").unlink()

    def test_due_starts_a_schedule_seen_late_after_its_time(self):
        self.add("terms", {"schedule": "daily 07:00"})
        self.due("2026-12-20 12:00")
        self.assertEqual(len(self.due("09:37")[1]), 1)
        self.assertEqual(self.names(), ["terms"])

    def test_due_records_a_schedules_first_sighting_and_starts_nothing(self):
        self.add("terms", {"schedule": "daily 07:00"})
        self.assertEqual(self.due("09:00"), (0, [], []))
        self.assertEqual(self.started(), [])
        state = json.loads((self.state / "terms.json").read_text(encoding="utf-8"))
        self.assertEqual(state["fired"], {"schedule daily 07:00": "2026-12-21T09:00:00"})
        self.assertEqual(self.due("23:59"), (0, [], []))

    def test_due_never_starts_twice_for_the_same_scheduled_time(self):
        self.add("terms", {"schedule": "daily 07:00"})
        self.due("2026-12-20 12:00")
        self.assertEqual(len(self.due("07:00")[1]), 1)
        for later in ("07:00", "07:05", "23:59", "2026-12-22 06:59"):
            self.assertEqual(self.due(later), (0, [], []), later)
        self.assertEqual(len(self.due("2026-12-22 07:00")[1]), 1)
        self.assertEqual(self.names(), ["terms", "terms"])

    def test_due_starts_one_run_for_several_missed_times(self):
        self.add("terms", {"schedule": "hourly :00"})
        self.due("2026-12-18 07:00")
        self.assertEqual(len(self.due("09:30")[1]), 1)
        self.assertEqual(self.due("09:31"), (0, [], []))
        self.assertEqual(self.names(), ["terms"])

    def test_due_still_starts_a_time_that_passed_during_a_long_run(self):
        self.add("terms", {"schedule": "hourly :00"})
        self.due("06:30")
        times = iter([at("07:00"), at("08:10"), at("08:10")])  # any later reading is after the run
        self.assertEqual(len(self.due(lambda: next(times))[1]), 1)
        self.assertEqual(len(self.due("08:10")[1]), 1)

    def test_due_starts_one_run_for_each_due_trigger_in_the_manifests_order(self):
        self.add("terms", {"schedule": "daily 07:00"}, {"inbox": "*.pdf"}, {"schedule": "hourly :30"})
        self.due("06:45")
        self.drop("terms", "a.pdf")
        code, out, _ = self.due("07:30")
        self.assertEqual(code, 0)
        self.assertEqual([("daily 07:00" in line, "*.pdf" in line, "hourly :30" in line) for line in out],
                         [(True, False, False), (False, True, False), (False, False, True)])
        self.assertEqual(self.names(), ["terms"] * 3)

    def test_due_keeps_a_schedules_last_firing_when_the_triggers_are_reordered(self):
        self.add("terms", {"schedule": "daily 07:00"}, {"schedule": "daily 08:00"})
        self.due("07:30")
        manifest = json.loads((self.dir / "terms" / "workflow.json").read_text(encoding="utf-8"))
        manifest["triggers"].reverse()
        self.write_manifest("terms", manifest)
        out = self.due("08:00")[1]
        self.assertEqual(len(out), 1)
        self.assertIn("daily 08:00", out[0])

    # The inbox

    def test_due_starts_one_run_for_every_new_inbox_file(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        self.drop("terms", "b.pdf")
        code, out, err = self.due("07:00")
        self.assertEqual((code, len(out), err), (0, 1, []))
        self.assertIn("terms", out[0])
        self.assertIn("*.pdf", out[0])
        self.assertEqual(self.due("07:05"), (0, [], []))
        self.assertEqual(self.names(), ["terms"])
        state = json.loads((self.state / "terms.json").read_text(encoding="utf-8"))
        self.assertEqual([entry[0] for entry in state["taken"]], ["a.pdf", "b.pdf"])

    def test_due_starts_again_for_an_inbox_file_whose_name_size_or_time_changed(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf", "one", 1000)
        self.assertEqual(len(self.due("07:00")[1]), 1)
        self.drop("terms", "a.pdf", "longer", 1000)
        self.assertEqual(len(self.due("07:05")[1]), 1, "only its size changed")
        path = self.drop("terms", "a.pdf", "longer", 1001)
        self.assertEqual(len(self.due("07:10")[1]), 1, "only its modified time changed")
        path.rename(path.with_name("b.pdf"))
        self.assertEqual(len(self.due("07:15")[1]), 1, "only its name changed")
        self.drop("terms", "a.pdf", "one", 1000)
        self.assertEqual(self.due("07:20"), (0, [], []), "an earlier run took this very file")

    def test_due_leaves_a_file_that_lands_mid_run_for_the_next_run(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        late = self.dir / "terms" / "inbox" / "late.pdf"
        self.fake("Path({!r}).write_text('late', encoding='utf-8')".format(str(late)))
        self.assertEqual(len(self.due("07:00")[1]), 1)
        self.fake()
        self.assertEqual(len(self.due("07:05")[1]), 1)
        self.assertEqual(self.due("07:10"), (0, [], []))

    def test_due_takes_a_file_once_when_two_inbox_globs_match_it(self):
        self.add("terms", {"inbox": "*.pdf"}, {"inbox": "quote-*"})
        self.drop("terms", "quote-1.pdf")
        for options in ({"dry_run": True}, {}):
            out = self.due("07:00", **options)[1]
            self.assertEqual(len(out), 1, out)
            self.assertIn("*.pdf", out[0])
        self.assertEqual(self.names(), ["terms"])

    def test_due_never_starts_for_a_gitkeep_a_subfolder_or_a_name_that_doesnt_match(self):
        self.add("everything", {"inbox": "*"})
        (self.dir / "everything" / "inbox" / "folder").mkdir()
        (self.dir / "everything" / "inbox" / "folder" / "a.pdf").write_text("inside", encoding="utf-8")
        self.add("pdfs", {"inbox": "*.pdf"})
        for name in ("a.docx", "b.PDF", ".hidden.pdf"):
            self.drop("pdfs", name)
        self.assertEqual(self.due("07:00"), (0, [], []))
        self.assertEqual(self.started(), [])
        self.add("hidden", {"inbox": ".hid*"})
        self.drop("hidden", ".hidden.pdf")
        self.due("07:05")
        self.assertEqual(self.names(), ["hidden"])

    # The lock and the record

    def test_due_starts_nothing_while_a_live_process_holds_the_lock_then_takes_a_dead_ones(self):
        self.add("a-other", {"inbox": "*.pdf"})
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("a-other", "a.pdf")
        self.drop("terms", "a.pdf")
        holder = self.hold("terms")
        for options in ({"dry_run": True}, {}):
            code, out, err = self.due("07:00", **options)
            self.assertEqual((code, len(out), err), (0, 2, []), out)
            self.assertIn("a-other", out[0])
            self.assertIn("terms", out[1])
            self.assertIn("a run is in progress", out[1])
        self.assertEqual(self.names(), ["a-other"])
        self.assertFalse((self.state / "terms.json").exists())
        holder.kill()
        holder.wait(timeout=60)
        self.assertEqual(len(self.due("07:05")[1]), 1)
        self.assertEqual(self.names(), ["a-other", "terms"])

    def test_due_holds_the_lock_during_the_run_and_records_the_firing_only_after(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        lock, state = self.state / "terms.lock", self.state / "terms.json"
        self.fake(LOOK.format(scripts=str(ROOT / "scripts"), lock=str(lock), state=str(state)))
        self.assertEqual(self.due("07:00")[0], 0)
        self.assertEqual([entry["note"] for entry in self.started()], [["held", {}, True]])
        self.assertEqual(self.saved()["fired"], {"inbox *.pdf": "2026-12-21T07:00:00"})
        workflows.lock_file(lock).close()  # free again, or this raises InProgress
        self.assertEqual(sorted(p.name for p in self.state.iterdir()), ["terms.json", "terms.lock"])

    # The agent

    def test_due_runs_the_agent_with_the_run_workflow_prompt_from_the_factory_root(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        code, out, _ = self.due("07:00")
        self.assertEqual(code, 0)
        self.assertIn("exited 0", out[0])
        logged, = self.started()
        call, = self.call_log()
        self.assertRegex(call["run"], r"\Aterms-\d{8}T\d{12}\Z")
        self.assertEqual(logged["args"], ["-p", "/run-workflow terms --as schedule --run " + call["run"]])
        self.assertEqual(Path(logged["cwd"]).resolve(), ROOT)

    def test_due_takes_the_agent_from_the_environment_and_claude_without_it(self):
        state = ROOT / "local-data" / "workflow-triggers"
        with mock.patch.object(workflows, "due", return_value=0) as called, mock.patch.dict(os.environ):
            os.environ.pop("SANVIO_WORKFLOW_AGENT", None)
            self.assertEqual(workflows.main(["due"]), 0)
            os.environ["SANVIO_WORKFLOW_AGENT"] = "/opt/my tools/agent"
            self.assertEqual(workflows.main(["due", "--dry-run", "--dir", str(self.dir)]), 0)
        default, named = called.call_args_list
        self.assertEqual(default[0][:3], (ROOT / "workflows", state, ["claude"]))
        self.assertIs(default[1]["dry_run"], False)
        self.assertEqual(named[0][:3], (self.dir, state, ["/opt/my tools/agent"]))
        self.assertIs(named[1]["dry_run"], True)

    def test_due_says_how_a_failed_run_ended_and_doesnt_try_it_again(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        self.fake(code=3, finishes=False, records=False)
        code, out, err = self.due("07:00")
        self.assertEqual((code, len(out), err), (0, 1, []))
        self.assertIn("exited 3", out[0])
        self.assertIn("not tried again", out[0])
        self.assertEqual((self.outcomes(), self.open_runs()), (["failed"], []))
        self.assertEqual(self.due("07:05"), (0, [], []))

    def test_due_calls_a_run_failed_when_the_agent_recorded_it_and_then_exited_3(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        self.fake(code=3)
        code, out, err = self.due("07:00")
        self.assertEqual((code, len(out), err), (0, 1, []))
        self.assertIn("FAILED, the agent exited 3", out[0])
        self.assertEqual(self.outcomes(), ["done"])  # as the agent closed it: it isn't closed again

    def test_due_says_a_run_that_left_no_record_failed_though_the_agent_exited_0(self):
        """An agent refused a tool, with nobody there to allow it, stops, says so and still exits 0."""
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        self.due("07:00")  # an earlier run's record is no proof of this one
        self.drop("terms", "b.pdf")
        self.fake(finishes=False, records=False)
        code, out, err = self.due("07:05")
        self.assertEqual((code, len(out), err), (0, 1, []))
        self.assertIn("FAILED, the agent exited 0 but recorded no run", out[0])
        self.assertIn('asks for: claude "/run-workflow ', out[0])  # a session, so a person can answer what it asks
        self.assertIn('"/run-workflow terms --as schedule"', out[0])  # with no --run, since this one is closed
        self.assertEqual((self.outcomes(), self.open_runs()), (["done", "failed"], []))
        self.assertEqual(self.due("07:10"), (0, [], []))

    def test_due_judges_a_run_by_its_own_id_and_no_other_line(self):
        """A record of another run, one in another workflow's file, a hand-off's line and a line that isn't JSON
        all land while the agent runs, and none is a record of its run."""
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        other = "\n".join((
            "folder = Path({!r})".format(str(self.records)), "folder.mkdir(parents=True)",
            "lines = [json.dumps(dict(run='terms-20261221T070000000000')), json.dumps(dict(run=run, kind='handoff')),",
            "         '{ half a line', json.dumps([run]), json.dumps(run)]",
            "(folder / 'terms.jsonl').write_text(chr(10).join(lines) + chr(10), encoding='utf-8')",
            "(folder / 'other.jsonl').write_text(json.dumps(dict(run=run)) + chr(10), encoding='utf-8')"))
        self.fake(other, records=False)
        self.assertIn("recorded no run", self.due("07:00")[1][0])
        self.fake()  # and its own record counts among the same lines
        self.drop("terms", "b.pdf")
        self.assertIn("exited 0 and recorded the run", self.due("07:05")[1][0])

    def test_due_stops_an_agent_that_runs_past_the_timeout_and_records_the_firing(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        self.fake("import time; time.sleep(600)")
        code, out, err = self.due("07:00", timeout=0.2)
        self.assertEqual((code, len(out), err), (0, 1, []))
        self.assertIn("stopped after 0.2 seconds", out[0])
        self.assertEqual(self.started(), [])
        self.assertEqual((self.outcomes(), self.open_runs()), (["failed"], []))
        self.assertEqual(self.due("07:05"), (0, [], []))
        self.fake()
        self.drop("terms", "b.pdf")
        self.assertIn("recorded the run", self.due("07:10")[1][0])  # the stopped run doesn't hold the workflow

    def test_due_stops_what_the_agent_started_too(self):
        child = "import sys, time; time.sleep(4); open(sys.argv[1], 'w').close()"
        self.fake("import subprocess, time\nsubprocess.Popen([sys.executable, '-c', {!r}, {!r}])\ntime.sleep(60)".format(
            child, str(self.root / "outlived")))
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        self.assertIn("was stopped after 2 seconds", self.due("07:00", timeout=2)[1][0])
        time.sleep(4)
        self.assertFalse((self.root / "outlived").exists())

    def test_due_starts_an_agent_the_scripts_know_nobody_watches(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        self.fake("open({!r}, 'w').write(os.environ[{!r}])".format(str(self.root / "mark"), workflows.RUN_MARK))
        self.due("07:00")
        self.assertEqual((self.root / "mark").read_text(), self.call_log()[0]["run"])

    def test_an_unattended_run_starts_no_other_and_closes_only_its_own(self):
        with mock.patch.dict(os.environ, {workflows.RUN_MARK: "terms-1"}):
            for args in (["due"], ["due", "--dry-run"], ["invoke", "terms", "--as", "chat"],
                         ["at", "terms-2", "pre:draft"], ["finish", "terms-2"]):
                with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()) as err:
                    self.assertEqual(workflows.main(args), 1)
                    self.assertIn("is refused: an unattended run can", err.getvalue())
            with mock.patch.object(workflows, "through_gateway", return_value=0) as through:
                self.assertEqual((workflows.main(["at", "terms-1", "pre:draft"]), workflows.main(["finish", "terms-1"])),
                                 (0, 0))
            self.assertEqual(through.call_count, 2)

    def test_show_names_the_new_files_to_the_run_they_started_and_no_other(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        self.due("07:00")
        self.drop("terms", 'b "new".pdf' if os.name != "nt" else "b new.pdf")
        shown = {}

        def run_agent(agent, name, run, *rest):
            for mark in (run, "terms-other", None):
                with mock.patch.dict(os.environ, {workflows.RUN_MARK: mark or ""}), \
                        contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(workflows.show(self.dir, "terms", "schedule"), 0)
                shown[mark == run, bool(mark)] = json.loads(out.getvalue()).get("new_inputs")
            return "ran"
        with mock.patch.object(workflows, "TRIGGER_STATE", self.state), \
                mock.patch.object(workflows, "run_agent", run_agent):
            self.due("07:05")
        (named,), others = shown.pop((True, True)), list(shown.values())
        self.assertTrue(named.endswith('/inbox/b "new".pdf' if os.name != "nt" else "/inbox/b new.pdf"), named)
        self.assertEqual(others, [None, None])

    def test_due_waits_for_a_file_to_sit_still(self):
        self.add("terms", {"inbox": "*.pdf"})
        for age, started in ((0, 0), (59, 0), (60, 1)):
            self.drop("terms", "a.pdf", modified=int(at("07:00").timestamp()) - age)
            self.assertEqual(len(self.due("07:00")[1]), started, age)
        self.drop("terms", "b.pdf", modified=int(at("07:05").timestamp()) + 5)  # a file share's clock, a little ahead
        self.assertEqual(self.due("07:05")[1], [])
        self.drop("terms", "b.pdf", modified=int(at("09:00").timestamp()))  # dated well ahead: not held back
        self.assertEqual(len(self.due("07:05")[1]), 1)

    def test_due_starts_at_most_a_days_worth_of_inbox_runs_for_a_workflow(self):
        self.add("terms", {"inbox": "*.pdf"}, {"schedule": "daily 07:30"})
        self.due("07:00")
        with mock.patch.object(workflows, "INBOX_RUNS", 2):
            for minute in ("07:01", "07:02"):
                self.drop("terms", "a.pdf", text=minute, modified=int(minute[-1]))
                self.assertIn("started terms: inbox", self.due(minute)[1][0])
            self.drop("terms", "a.pdf", text="a third", modified=3)
            code, out, err = self.due("07:31")
            self.assertEqual((code, len(out), err), (0, 2, []), out)
            self.assertIn("waiting terms: inbox *.pdf: 2 inbox runs started in the last day", out[0])
            self.assertIn("wait until 2026-12-22 07:01", out[0])
            self.assertIn("started terms: schedule daily 07:30", out[1])  # a schedule is never held back
            self.assertIn("waiting", self.due("2026-12-22T07:00")[1][0])
            self.assertIn("started terms: inbox", self.due("2026-12-22T07:01")[1][0])  # and the file wasn't lost

    def test_the_limit_and_the_wait_go_by_the_time_each_run_starts(self):
        """Two inbox triggers and a clock that moves ten minutes with each run, as a real one does."""
        self.add("terms", {"inbox": "*.pdf"}, {"inbox": "*.txt"})
        clock, running = [at("07:00")], workflows.run_agent

        def run_agent(*args):
            clock[0] += timedelta(minutes=10)
            if not (self.dir / "terms" / "inbox" / "b.txt").exists():
                self.drop("terms", "b.txt", modified=int(clock[0].timestamp()) - 1)  # saved as the run ends
            return running(*args)
        self.drop("terms", "a.pdf")
        with mock.patch.object(workflows, "run_agent", run_agent), mock.patch.object(workflows, "INBOX_RUNS", 3):
            self.assertEqual(len(self.due(lambda: clock[0])[1]), 1)  # b.txt hasn't sat still
            clock[0] += timedelta(minutes=5)
            for number in range(3):
                self.drop("terms", "a.pdf", text="a" * (number + 2), modified=number + 2)
                self.drop("terms", "b.txt", text="b" * (number + 2), modified=number + 2)
                self.due(lambda: clock[0])
        self.assertEqual(len(self.started()), 3)
        self.assertEqual(len(self.saved()["inbox_runs"]), 3)

    def test_a_file_that_goes_while_the_links_are_looked_for_stops_nothing(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        real = os.walk

        def walk(*args, **more):
            for base, folders, files in real(*args, **more):
                yield base, folders, files + ["gone.tmp"]
        with mock.patch.object(workflows.os, "walk", walk):
            code, out, err = self.due("07:00")
        self.assertEqual((code, len(out), err), (0, 1, []))

    def test_a_link_put_there_during_one_triggers_run_stops_the_next(self):
        self.add("terms", {"inbox": "*.pdf"}, {"inbox": "*.txt"})
        (self.root / "secret.txt").write_text("Not for the agent.\n", encoding="utf-8")
        link = self.dir / "terms" / "inbox" / "b.txt"
        try:
            link.symlink_to(self.root / "secret.txt")
        except OSError:
            self.skipTest("this account can't make a link")
        link.unlink()
        self.fake("os.symlink({!r}, {!r})".format(str(self.root / "secret.txt"), str(link)))
        self.drop("terms", "a.pdf")
        code, out, err = self.due("07:00")
        self.assertEqual((code, len(out), len(err)), (1, 1, 1), out + err)
        self.assertIn('its inputs hold a link, "b.txt"', err[0])
        self.assertEqual(len(self.started()), 1)

    def test_show_prints_a_file_name_the_output_has_no_code_for(self):
        self.add("terms", {"inbox": "*.pdf"})
        for encoding, plain in (("cp1252", False), ("utf-8", True)):
            out = io.TextIOWrapper(io.BytesIO(), encoding=encoding)
            with mock.patch.object(workflows, "files_of_run", return_value=["\u898b\u7a4d.pdf"]), \
                    mock.patch.object(sys, "stdout", out):
                self.assertEqual(workflows.show(self.dir, "terms", "schedule"), 0)
            out.flush()
            text = out.buffer.getvalue().decode(encoding)
            self.assertTrue(json.loads(text)["new_inputs"][0].endswith("/\u898b\u7a4d.pdf"))
            self.assertEqual("\u898b" in text, plain)

    @unittest.skipIf(os.name == "nt", "Windows ends a process with no signal to catch")
    def test_a_signal_that_ends_due_ends_its_agent_too(self):
        """Also when a second one follows while an agent that ignores the first is being ended."""
        for name in ("SIGTERM", "SIGHUP", "SIGINT"):
            with self.subTest(signal=name):
                mark = self.root / name
                self.fake("import signal, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
                          "open({!r}, 'w').write(str(os.getpid()))\ntime.sleep(60)".format(str(mark)))
                # A shell's background job, or nohup, starts a program with some of these ignored: put them back.
                driver = ("import signal, sys; from pathlib import Path; sys.path.insert(0, {!r}); import workflows; "
                          "signal.signal(signal.SIGHUP, signal.SIG_DFL); "
                          "signal.signal(signal.SIGINT, signal.default_int_handler); "
                          "workflows.run_agent({!r}, 'terms', 'terms-1', 60, Path({!r}))").format(
                              str(ROOT / "scripts"), self.agent, str(self.records))
                proc = subprocess.Popen([sys.executable, "-B", "-c", driver], stderr=subprocess.DEVNULL)
                self.addCleanup(proc.wait)
                self.addCleanup(proc.kill)
                until = time.monotonic() + 20
                while not (mark.exists() and mark.read_text()) and time.monotonic() < until:
                    time.sleep(0.05)
                proc.send_signal(getattr(signal, name))
                time.sleep(0.5)
                for again in (signal.SIGINT, signal.SIGTERM):
                    proc.send_signal(again)
                code = proc.wait(timeout=20)
                self.assertIn(code, (-signal.SIGINT, 128 + signal.SIGINT) if name == "SIGINT" else
                              (128 + getattr(signal, name),))
                with self.assertRaises(ProcessLookupError):
                    os.kill(int(mark.read_text()), 0)

    def test_a_file_named_as_a_hand_off_counts_only_when_one_on_record_made_it(self):
        import workflow_runs
        self.add("terms", next=["setup"])
        self.add("setup", {"inbox": "*.md"})
        self.fake("sys.path.insert(0, {!r})\nimport workflows\n"
                  "note = [f[0] for f in sorted(workflows.read_state(Path({!r}))[0]['firing']['files'])]".format(
                      str(ROOT / "scripts"), str(self.state / "setup.json")))
        run = "terms-20261219T120000000000"
        source = self.root / "review.md"
        source.write_text("Approved.\n", encoding="utf-8")
        inbox = self.dir / "setup" / "inbox"
        real = inbox / "from-terms-{}-review.md".format(run)
        with contextlib.redirect_stdout(io.StringIO()):
            workflow_runs.hand_off(str(self.records), "terms", run, source, [("setup", {"runs": ["schedule"]}, real)])
        os.utime(str(real), (1000, 1000))
        self.drop("setup", "from-terms-forged.md")
        self.drop("setup", "from-elsewhere.md")
        code, out, err = self.due("07:00")
        self.assertEqual((code, len(out), len(err)), (1, 1, 1), out + err)
        self.assertIn('skipped a file in setup: inbox *.md: "from-terms-forged.md" is named as a hand-off', err[0])
        self.assertEqual(self.started()[-1]["note"], ["from-elsewhere.md", real.name])
        code, out, err = self.due("07:05")  # said until it's taken out, and never run
        self.assertEqual((code, out, len(err)), (1, [], 1))
        (inbox / "from-terms-forged.md").unlink()
        self.assertEqual(self.due("07:10"), (0, [], []))
        real.write_text("Approved, and changed since.\n", encoding="utf-8")
        os.utime(str(real), (1000, 1000))
        self.assertIn(real.name, self.due("07:15")[2][0])
        self.assertEqual(len(self.started()), 1)

    def test_a_named_hand_off_is_refused_whatever_state_its_sender_is_in(self):
        self.add("setup", {"inbox": "*.md"})
        self.drop("setup", "From-terms-x.md")
        sender = self.dir / "terms" / "workflow.json"
        sender.parent.mkdir()
        for text in ("not JSON", '{"next": "setup"}', '{"next": ["setup"]}'):
            with self.subTest(sender=text):
                sender.write_text(text, encoding="utf-8")
                self.assertIn('"From-terms-x.md" is named as a hand-off', " ".join(self.due("07:00")[2]))
        shutil.rmtree(str(sender.parent))
        self.records.mkdir(parents=True, exist_ok=True)
        with open(self.records / "setup.jsonl", "a", encoding="utf-8") as out:
            out.write(json.dumps({"kind": "handoff", "from": "terms", "to": "setup", "path": "from-terms-1.md",
                                  "sha256": "0"}) + "\n")
        self.assertIn('"From-terms-x.md" is named as a hand-off', self.due("07:00")[2][0])
        self.assertEqual(self.started(), [])

    def test_a_huge_or_unreadable_named_hand_off_stops_nothing_else(self):
        self.add("terms", next=["setup"])
        self.add("setup", {"inbox": "*.md"})
        self.add("zebra", {"inbox": "*.md"})
        self.records.mkdir(parents=True, exist_ok=True)
        for name in ("from-terms-huge.md", "from-terms-shut.md"):
            path = self.drop("setup", name)
            with open(self.records / "setup.jsonl", "a", encoding="utf-8") as out:
                out.write(json.dumps({"kind": "handoff", "from": "terms", "to": "setup", "path": name, "sha256":
                                      hashlib.sha256(path.read_bytes()).hexdigest()}) + "\n")
        self.drop("setup", "plain.md")
        self.drop("zebra", "z.md")
        real = open

        def shut(path, *args, **more):
            if str(path).endswith("from-terms-shut.md"):
                raise PermissionError("not for you")
            return real(path, *args, **more)
        with mock.patch.object(workflows, "HANDOFF_BYTES", 3), mock.patch("builtins.open", shut):
            code, out, err = self.due("07:00")
        self.assertEqual((code, len(out), len(err)), (1, 2, 1), out + err)
        self.assertIn("(and 1 more) is named as a hand-off", err[0])
        self.assertEqual(self.names(), ["setup", "zebra"])

    def test_due_starts_nothing_while_the_inputs_hold_a_link(self):
        secret = self.root / "secret.pdf"
        secret.write_text("Not for the agent.\n", encoding="utf-8")
        for place in ("a.pdf", "notes.txt", os.path.join("older", "a.pdf")):
            with self.subTest(place=place):
                name = "terms-{}".format(len(place))
                self.add(name, {"inbox": "*.pdf"}, {"schedule": "daily 06:00"})
                self.drop(name, "real.pdf")
                link = self.dir / name / "inbox" / place
                link.parent.mkdir(exist_ok=True)
                try:
                    link.symlink_to(secret)
                except OSError:
                    self.skipTest("this account can't make a link")
                for dry_run in (True, False):
                    code, out, err = self.due("07:00", dry_run=dry_run)
                    self.assertEqual((code, out, len(err)), (1, [], 1))
                    self.assertIn("skipped {}: its inputs hold a link, {}".format(name, json.dumps(place)), err[0])
                link.unlink()
                self.assertIn("started " + name, self.due("07:05")[1][0])

    def test_the_inputs_folder_itself_may_be_a_link(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        inbox = self.dir / "terms" / "inbox"
        inbox.rename(self.root / "shared")
        try:
            inbox.symlink_to(self.root / "shared", target_is_directory=True)
        except OSError:
            self.skipTest("this account can't make a link")
        self.assertIn("started terms", self.due("07:00")[1][0])

    @unittest.skipUnless(os.name == "nt", "only Windows looks in the current folder")
    def test_the_agent_never_comes_from_the_current_folder_on_windows(self):
        (self.root / "claude-test.cmd").write_text("@exit 0\n", encoding="utf-8")
        (self.root / "bin").mkdir()
        before = os.getcwd()
        self.addCleanup(os.chdir, before)
        os.chdir(str(self.root))
        with mock.patch.dict(os.environ, PATH=str(self.root / "bin")):
            self.assertIsNone(workflows.on_path("claude-test"))
            (self.root / "bin" / "claude-test.cmd").write_text("@exit 0\n", encoding="utf-8")
            self.assertEqual(Path(workflows.on_path("claude-test")), self.root / "bin" / "claude-test.cmd")
        os.chdir(before)

    def test_due_records_nothing_for_an_agent_that_cant_start_and_exits_1_after_the_rest(self):
        self.add("a-terms", {"inbox": "*.pdf"}, {"schedule": "daily 07:00"})
        self.add("b-terms", {"inbox": "*.pdf"})
        for name in ("a-terms", "b-terms"):
            self.drop(name, "a.pdf")
        code, out, err = self.due("07:30", agent=[str(self.root / "no-such-agent")])
        self.assertEqual((code, out, len(err)), (1, [], 2))
        self.assertIn("a-terms", err[0])
        self.assertIn("SANVIO_WORKFLOW_AGENT", err[0])
        self.assertIn("b-terms", err[1])
        self.assertFalse(self.calls.exists())  # found missing before any run was opened
        self.assertEqual(self.due("07:35")[0], 0)
        self.assertEqual(self.names(), ["a-terms", "b-terms"])

    def test_due_closes_the_run_and_keeps_the_firing_when_a_found_agent_cant_start(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        with mock.patch.object(workflows.subprocess, "Popen", side_effect=PermissionError("not for this machine")):
            code, out, err = self.due("07:00")
        self.assertEqual((code, out, len(err)), (1, [], 1), err)
        self.assertIn("couldn't start terms: inbox *.pdf: not for this machine", err[0])
        self.assertIn("SANVIO_WORKFLOW_AGENT", err[0])
        self.assertEqual((self.outcomes(), self.open_runs()), (["failed"], []))
        self.assertNotIn("inbox_runs", self.saved())  # no agent ran, so it isn't one of the day's 24
        self.assertEqual(len(self.due("07:05")[1]), 1)
        self.assertEqual(len(self.started()), 1)
        self.assertEqual(self.due("07:10"), (0, [], []))

    def test_a_schedule_whose_agent_couldnt_start_runs_once_it_can(self):
        self.add("terms", {"schedule": "daily 07:00"})
        self.due("06:00")
        for _ in range(2):
            with mock.patch.object(workflows.subprocess, "Popen", side_effect=PermissionError("not for this machine")):
                self.assertEqual(self.due("07:00")[0], 1)
        self.assertEqual(len(self.due("07:05")[1]), 1)
        self.assertEqual((len(self.started()), self.due("07:10")), (1, (0, [], [])))

    def test_a_schedule_that_fired_under_a_clock_set_ahead_counts_from_now(self):
        self.add("terms", {"schedule": "daily 07:00"})
        self.due("2027-01-20T06:00")
        code, out, err = self.due("2026-12-21T06:00")
        self.assertEqual((code, len(out), err), (0, 1, []))
        self.assertIn("counting terms: schedule daily 07:00 from now: it last fired at 2027-01-20 06:00", out[0])
        self.assertEqual((self.due("2026-12-21T06:05"), self.started()), ((0, [], []), []))
        self.assertEqual(len(self.due("2026-12-21T07:00")[1]), 1)
        self.assertEqual(self.due("2026-12-21T05:30"), (0, [], []))  # within two hours is autumn's repeated one

    def test_a_failed_run_names_the_files_it_had(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "good.pdf")
        self.drop("terms", "bad.pdf")
        self.fake("sys.exit(3)")
        out = self.due("07:00")[1]
        self.assertTrue(out[0].endswith('is not tried again. Its files: "bad.pdf", "good.pdf".'), out)

    def test_due_takes_a_relative_agent_from_the_factory_root(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        there = os.path.join("tools", "agent")
        with mock.patch.object(workflows.shutil, "which", return_value=None) as which, \
                mock.patch.object(workflows, "on_path", return_value=None) as on_path:
            self.assertEqual(self.due("07:00", agent=[there])[0], 1)
            self.assertEqual(self.due("07:00", agent=["claude"])[0], 1)
        self.assertEqual([call[0] for call in which.call_args_list], [(str(ROOT / there),)])
        self.assertEqual([call[0] for call in on_path.call_args_list], [("claude",)])

    # Through the gateway

    def test_due_opens_each_run_by_the_schedule_door_with_the_firing_as_its_request(self):
        self.add("terms", {"schedule": "daily 07:00"}, {"inbox": "*.pdf"})
        self.due("2026-12-20 12:00")
        self.drop("terms", "a.pdf")
        self.assertEqual(len(self.due("07:05:30")[1]), 2)
        self.assertEqual([(line["caller"], line["door"], line["outcome"], line["request"]) for line in self.call_log()],
                         [("workflows", "schedule", "done", "terms:schedule daily 07:00@2026-12-21T07:00:00"),
                          ("workflows", "schedule", "done", "terms:inbox *.pdf@2026-12-21T07:05:30")])

    def test_due_refuses_a_retired_workflow_once_and_starts_no_agent(self):
        self.add("terms", {"inbox": "*.pdf"}, status="retired")
        self.drop("terms", "a.pdf")
        code, out, err = self.due("07:00")
        self.assertEqual((code, len(out), err), (0, 1, []))
        self.assertRegex(out[0], r"\Arefused terms: .*retired\Z")
        self.assertEqual(self.outcomes(), ["refused"])
        self.assertEqual(self.due("07:05"), (0, [], []))
        self.assertEqual(self.started(), [])

    def test_due_waits_while_a_chat_has_the_workflow_open_then_takes_the_file(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.add("z-other", {"inbox": "*.pdf"})
        for name in ("terms", "z-other"):
            self.drop(name, "a.pdf")
        run = self.chat()
        code, out, err = self.due("07:00")
        self.assertEqual((code, len(out), err), (0, 2, []), out)
        self.assertEqual(out[0], "waiting terms: terms is already open: " + run)
        self.assertIn("started z-other", out[1])
        self.assertEqual((self.open_runs(), self.outcomes()), ([run], ["refused"]))
        self.assertFalse((self.state / "terms.json").exists())  # nothing fired and no file taken
        self.gateway.finish(run)
        code, out, err = self.due("07:05")
        self.assertEqual((code, len(out), err), (0, 1, []), out)
        self.assertIn("started terms: inbox *.pdf", out[0])
        self.assertEqual(self.names(), ["z-other", "terms"])
        self.assertEqual(self.due("07:10"), (0, [], []))

    def test_a_chat_run_open_for_hours_still_holds_the_workflow_and_a_forgotten_one_lets_go(self):
        self.add("terms", {"schedule": "daily 07:00"})
        self.due("2026-12-20 12:00")
        folder = self.dir / "terms"
        run = workflows.open_run(folder, workflows.read_manifest(folder / "workflow.json")[0], "chat", None)
        opened = self.gateway.clock()
        for hours in (0.6, 11.9):  # its approver is slow to answer
            with mock.patch.object(self.gateway, "clock", lambda: opened + workflows.timedelta(hours=hours)):
                self.assertEqual(self.due("07:00"), (0, ["waiting terms: terms is already open: " + run], []))
        self.assertEqual((self.open_runs(), self.started()), ([run], []))
        with mock.patch.object(self.gateway, "clock", lambda: opened + workflows.timedelta(hours=12.1)):
            self.assertIn("started terms", self.due("07:05")[1][0])
        self.assertIn("abandoned", self.outcomes())

    def test_a_scheduled_time_that_comes_while_a_chat_run_is_open_starts_once_it_closes(self):
        self.add("terms", {"schedule": "daily 07:00"})
        self.due("2026-12-20 12:00")
        run = self.chat()
        for at in ("07:00", "07:05"):
            self.assertEqual(self.due(at), (0, ["waiting terms: terms is already open: " + run], []))
        self.gateway.finish(run)
        self.assertEqual(len(self.due("07:10")[1]), 1)
        self.assertEqual(self.names(), ["terms"])
        self.assertEqual(self.due("07:15"), (0, [], []))

    def test_during_hooks_run_beside_the_agent_due_starts(self):
        self.add("terms", {"inbox": "*.pdf"}, hooks=[
            {"at": "during:" + around, "every": 60, "run": '"{}" -c "open(r\'{}\', \'a\').write(\'x\')"'.format(
                sys.executable, self.root / around)} for around in ("request", "invoke")])
        self.drop("terms", "a.pdf")
        self.fake("import time, os\nend = time.time() + 20\nwhile time.time() < end and not all("
                               "os.path.exists(p) for p in {!r}): time.sleep(0.05)\n".format(
                                   [str(self.root / around) for around in ("request", "invoke")]))
        code, out, err = self.due("07:00")
        self.assertEqual((code, len(out), err), (0, 1, []), out)
        self.assertTrue((self.root / "request").exists() and (self.root / "invoke").exists())

    def test_due_never_runs_one_firing_twice_when_its_record_is_lost(self):
        """As when the machine stops after the run and before the firing is recorded."""
        self.add("terms", {"schedule": "daily 07:00"})
        self.due("2026-12-20 12:00")
        path = self.state / "terms.json"
        before = path.read_bytes()
        self.assertEqual(len(self.due("07:00")[1]), 1)
        path.write_bytes(before)
        code, out, err = self.due("07:05")
        self.assertEqual((code, len(out), err), (0, 1, []))
        self.assertIn("refused terms: duplicate request", out[0])
        self.assertEqual(self.names(), ["terms"])
        self.assertEqual(self.due("07:10"), (0, [], []))
        self.assertEqual(len(self.due("2026-12-22 07:00")[1]), 1)

    def test_due_tries_a_firing_again_when_the_gateway_failed_before_the_run_was_open(self):
        self.add("a-terms", {"inbox": "*.pdf"})
        self.add("b-terms", {"inbox": "*.pdf"})
        for name in ("a-terms", "b-terms"):
            self.drop(name, "a.pdf")
        self.calls.mkdir()
        (self.calls / "a-terms.json").write_text("{ half a state", encoding="utf-8")
        code, out, err = self.due("07:00")
        self.assertEqual((code, len(out), len(err)), (1, 1, 1), out + err)
        self.assertIn("started b-terms", out[0])
        self.assertIn("gateway failed at invoke for a-terms", err[0])
        self.assertFalse((self.state / "a-terms.json").exists())
        (self.calls / "a-terms.json").unlink()
        self.assertEqual(len(self.due("07:05")[1]), 1)
        self.assertEqual(self.names(), ["b-terms", "a-terms"])

    def test_due_records_the_firing_when_the_gateway_cant_close_the_run(self):
        self.add("terms", {"inbox": "*.pdf"})
        for number, (error, said) in enumerate((
                (self.gateway.Failed("the gateway failed at finish for x"), "the gateway failed at finish for x"),
                (ValueError("half a state"), "ValueError"))):
            with self.subTest(said=said):
                self.drop("terms", "{}.pdf".format(number))
                # Only `due`'s own finish fails: the agent closes the run in a process of its own.
                with mock.patch.object(self.gateway, "finish", side_effect=error):
                    code, out, err = self.due("07:0{}".format(number))
                self.assertEqual((code, len(out), len(err)), (1, 1, 1), out + err)
                self.assertIn("recorded the run", out[0])
                self.assertIn(said, err[0])
                self.assertNotIn("half a state", err[0])
                self.assertEqual(self.due("07:30"), (0, [], []))

    def test_due_leaves_another_workflows_open_run_log_and_firing_as_they_were(self):
        self.add("a-terms", {"inbox": "*.pdf"})
        self.add("b-terms", {"inbox": "*.pdf"})
        self.drop("b-terms", "a.pdf")
        self.due("07:00")
        self.chat("b-terms")
        paths = [self.calls / "b-terms.json", self.calls / "b-terms.jsonl", self.state / "b-terms.json",
                 self.records / "b-terms.jsonl"]
        before = [path.read_bytes() for path in paths]
        self.drop("a-terms", "a.pdf")
        self.assertEqual(len(self.due("07:05")[1]), 1)
        self.fake(finishes=False, records=False)
        self.drop("a-terms", "b.pdf")
        self.assertIn("FAILED", self.due("07:10")[1][0])
        self.assertEqual([path.read_bytes() for path in paths], before)

    # Stopped partway

    def test_due_stopped_just_after_an_inbox_run_never_runs_the_same_files_again(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        self.cut("ended", "07:00")
        code, out, err = self.due("07:05")
        self.assertEqual(self.names(), ["terms"])
        self.assertEqual((code, len(out), err), (0, 1, []), out)
        self.assertRegex(out[0], r"\Afinished terms: inbox \*\.pdf: ")
        self.assertEqual(self.due("07:10"), (0, [], []))

    def test_due_stopped_between_opening_a_scheduled_run_and_its_agent_runs_it_next_time(self):
        self.add("terms", {"schedule": "daily 07:00"})
        self.due("2026-12-20 12:00")
        self.cut("opened", "07:00")
        self.assertEqual(self.names(), [])
        code, out, err = self.due("07:05")
        self.assertEqual(self.names(), ["terms"])
        self.assertEqual((code, len(out), err), (0, 1, []), out)
        self.assertIn("started terms: schedule daily 07:00", out[0])
        self.assertEqual((self.outcomes(), self.open_runs()), (["failed", "done"], []))
        self.assertEqual(self.due("07:10"), (0, [], []))

    def saved(self, name="terms"):
        return json.loads((self.state / (name + ".json")).read_text(encoding="utf-8"))

    def test_due_settles_a_firing_wherever_an_earlier_due_was_stopped(self):
        """At 07:00, at each point, for each kind of trigger: never two agents for one firing, and always a line."""
        for kind, value in (("inbox", "*.pdf"), ("schedule", "daily 07:00")):
            for point, before, later, said, after, fired, outcomes in (
                    ("save 1", 0, "07:05", "started", 1, "07:05", ["done"]),
                    ("opened", 0, "07:05", "started", 1, "07:05", ["failed", "done"]),
                    ("save 2", 0, "07:30", "unfinished", 0, "07:00", ["failed"]),
                    ("agent", 0, "07:30", "unfinished", 0, "07:00", ["failed"]),
                    ("ended", 1, "07:05", "finished", 1, "07:00", ["done"]),
                    ("save 3", 1, "07:05", None, 1, "07:00", ["done"])):
                with self.subTest(kind=kind, point=point):
                    name = "{}-{}".format(kind, point.replace(" ", "-"))
                    label = "{} {}".format(kind, value)
                    self.add(name, {kind: value})
                    self.due("2026-12-20 12:00")
                    if kind == "inbox":
                        self.drop(name, "a.pdf")
                    inputs = snapshot(self.dir)
                    self.cut(point, "07:00")
                    self.assertEqual(self.names().count(name), before)
                    if point == "save 3":  # printed before that save, or nobody would ever see it
                        self.assertIn("started {}: {}: ".format(name, label), self.printed.getvalue())
                    code, out, err = self.due(later)
                    self.assertEqual((code, len(out), err), (0, 1 if said else 0, []), out)
                    if said:
                        self.assertEqual(out[0].split(": ")[:2], ["{} {}".format(said, name), label])
                    self.assertEqual(self.names().count(name), after)
                    self.assertEqual((self.outcomes(name), self.open_runs(name)), (outcomes, []))
                    state = self.saved(name)
                    state.pop("inbox_runs", None)
                    self.assertEqual(sorted(state), ["fired", "taken"])  # nothing in progress, no id spent
                    self.assertEqual(state["fired"], {label: "2026-12-21T{}:00".format(fired)})
                    self.assertEqual([entry[0] for entry in state["taken"]], ["a.pdf"] if kind == "inbox" else [])
                    self.assertEqual(self.due("07:45"), (0, [], []))
                    self.assertEqual(self.names().count(name), after)
                    self.assertEqual(snapshot(self.dir), inputs)
                    (self.dir / name / "workflow.json").unlink()

    def test_due_gives_each_retry_of_a_stopped_firing_a_request_id_of_its_own(self):
        """Stopped twice in a row, and tried again at the very same time."""
        for kind, value in (("inbox", "*.pdf"), ("schedule", "daily 07:00")):
            with self.subTest(kind=kind):
                self.add(kind, {kind: value})
                self.due("2026-12-20 12:00")
                if kind == "inbox":
                    self.drop(kind, "a.pdf")
                self.cut("opened", "07:00")
                self.cut("opened", "07:00")
                code, out, err = self.due("07:00")
                self.assertEqual((code, len(out), err), (0, 1, []), out)
                self.assertEqual(self.names().count(kind), 1)
                plain = "{0}:{0} {1}@2026-12-21T07:00:00".format(kind, value)
                self.assertEqual([(line["request"], line["outcome"]) for line in self.call_log(kind)],
                                 [(plain, "failed"), (plain + "#2", "failed"), (plain + "#3", "done")])
                self.assertEqual(self.due("07:05"), (0, [], []))
                (self.dir / kind / "workflow.json").unlink()

    def test_a_retry_that_waits_for_a_chat_run_starts_once_it_closes(self):
        """Its first request id is closed by then, so a retry that forgot that would be refused as a duplicate."""
        self.add("terms", {"schedule": "daily 07:00"})
        self.due("2026-12-20 12:00")
        self.cut("opened", "07:00")
        self.gateway.finish(self.open_runs()[0], "failed")
        chat = self.chat()
        for now in ("07:05", "07:10"):
            self.assertEqual(self.due(now), (0, ["waiting terms: terms is already open: " + chat], []))
            self.assertEqual(sorted(self.saved()), ["fired", "spent", "taken", "unstarted"])
            self.assertEqual(self.open_runs(), [chat])
        self.gateway.finish(chat)
        self.assertIn("started terms", self.due("07:15")[1][0])
        self.assertEqual(self.names(), ["terms"])
        self.assertEqual(sorted(self.saved()), ["fired", "taken"])
        self.assertEqual(self.due("07:20"), (0, [], []))

    def test_due_waits_for_a_stopped_dues_agent_until_its_time_is_up(self):
        self.add("terms", {"inbox": "*.pdf"}, {"inbox": "*.txt"})
        self.drop("terms", "a.pdf")
        self.cut("agent", "07:00")
        self.drop("terms", "b.txt")
        run, = self.open_runs()
        before = (self.state / "terms.json").read_bytes()
        code, out, err = self.due("07:29:59")
        self.assertEqual((code, len(out), err), (0, 1, []), out)
        self.assertTrue(out[0].startswith("waiting terms: inbox *.pdf: run {} ".format(run)), out)
        self.assertEqual(((self.state / "terms.json").read_bytes(), self.open_runs(), self.started()),
                         (before, [run], []))
        code, out, err = self.due("07:30")
        self.assertEqual((code, len(out), err), (0, 2, []), out)
        self.assertTrue(out[0].startswith("unfinished terms: inbox *.pdf: "), out)
        self.assertTrue(out[1].startswith("started terms: inbox *.txt: "), out)
        self.assertEqual((self.names(), self.outcomes()), (["terms"], ["failed", "done"]))

    def test_due_names_an_unfinished_runs_files_and_still_takes_one_that_landed_after_the_stop(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "b.pdf")
        self.drop("terms", "a.pdf")
        self.cut("agent", "07:00")
        self.drop("terms", "late.pdf")
        run, = self.open_runs()
        code, out, err = self.due("07:30")
        self.assertEqual((code, len(out), err), (0, 2, []), out)
        self.assertIn(run, out[0])
        self.assertIn('Its files: "a.pdf", "b.pdf". ', out[0])
        self.assertTrue(out[0].endswith('hand: claude "/run-workflow terms --as schedule"'), out)
        self.assertTrue(out[1].startswith("started terms: "), out)
        self.assertEqual([entry[0] for entry in self.saved()["taken"]], ["a.pdf", "b.pdf", "late.pdf"])
        self.assertEqual(self.due("07:35"), (0, [], []))

    def test_a_scheduled_time_that_passed_since_the_stop_still_fires(self):
        self.add("terms", {"schedule": "hourly :00"})
        self.due("06:30")
        self.cut("agent", "07:00")
        code, out, err = self.due("08:10")
        self.assertEqual((code, len(out), err), (0, 2, []), out)
        self.assertTrue(out[0].startswith("unfinished terms: schedule hourly :00: "), out)
        self.assertNotIn("Its files", out[0])
        self.assertTrue(out[1].startswith("started terms: schedule hourly :00: "), out)
        self.assertEqual(self.names(), ["terms"])

    def test_due_settling_a_firing_leaves_other_runs_and_other_workflows_as_they_were(self):
        self.add("a-terms", {"inbox": "*.pdf"})
        self.add("b-terms", {"inbox": "*.pdf"})
        self.drop("b-terms", "a.pdf")
        self.due("07:00")
        self.chat("b-terms")
        paths = [self.calls / "b-terms.json", self.calls / "b-terms.jsonl", self.state / "b-terms.json",
                 self.records / "b-terms.jsonl"]
        before = [path.read_bytes() for path in paths]
        self.drop("a-terms", "a.pdf")
        self.cut("opened", "07:05")
        self.assertEqual(len(self.due("07:10")[1]), 1)
        self.drop("a-terms", "b.pdf")
        self.cut("agent", "07:15")
        self.gateway.finish(self.open_runs("a-terms")[0], "failed")
        chat = self.chat("a-terms")  # a person's own run of the same workflow, opened since
        self.assertTrue(self.due("07:20")[1][0].startswith("unfinished a-terms: "))
        self.assertEqual(self.open_runs("a-terms"), [chat])
        self.assertEqual([path.read_bytes() for path in paths], before)

    def test_a_refused_or_waiting_firing_leaves_nothing_in_progress(self):
        self.add("a-refused", {"inbox": "*.pdf"}, status="retired")
        self.add("b-waiting", {"inbox": "*.pdf"})
        self.drop("b-waiting", "a.pdf")
        self.due("07:00")
        before = (self.state / "b-waiting.json").read_bytes()
        for name in ("a-refused", "b-waiting"):
            self.drop(name, "b.pdf")
        self.chat("b-waiting")
        out = self.due("07:05")[1]
        self.assertEqual([line.split(":")[0] for line in out], ["refused a-refused", "waiting b-waiting"])
        self.assertEqual(sorted(self.saved("a-refused")), ["fired", "taken", "unstarted"])
        self.assertEqual((self.state / "b-waiting.json").read_bytes(), before)

    def test_due_keeps_a_stopped_firing_while_the_gateway_cant_settle_it(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        self.cut("opened", "07:00")
        kept, calls = self.state / "terms.json", self.calls / "terms.json"
        before, gateways = kept.read_bytes(), calls.read_bytes()
        calls.write_text("{ half a state", encoding="utf-8")
        tries = [self.due("07:05")]
        calls.write_bytes(gateways)
        with mock.patch.object(workflows, "no_gateway", return_value="there's no gateway"):
            tries.append(self.due("07:05"))
        failed = self.gateway.Failed("the gateway failed at finish for x")
        with mock.patch.object(self.gateway, "finish", side_effect=failed):
            tries.append(self.due("07:05"))
        for (code, out, err), said in zip(tries, ("the gateway failed at reading the open runs for terms: ",
                                                  "couldn't settle terms: inbox *.pdf: there's no gateway",
                                                  "the gateway failed at finish for x")):
            self.assertEqual((code, out, len(err)), (1, [], 1), err)
            self.assertTrue(err[0].startswith(said), err)
        self.assertEqual((kept.read_bytes(), self.started()), (before, []))
        self.assertEqual(len(self.due("07:10")[1]), 1)
        self.assertEqual((self.names(), self.outcomes()), (["terms"], ["failed", "done"]))

    def test_due_needs_no_gateway_to_settle_a_run_that_was_recorded(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        self.cut("ended", "07:00")
        with mock.patch.object(workflows, "no_gateway", return_value="there's no gateway"):
            code, out, err = self.due("07:05")
        self.assertEqual((code, len(out), err), (0, 1, []), out)
        self.assertTrue(out[0].startswith("finished terms: "), out)

    def test_due_says_so_when_a_stopped_firings_trigger_is_gone(self):
        self.add("terms", {"inbox": "*.pdf"}, {"inbox": "*.txt"})
        self.drop("terms", "a.pdf")
        self.cut("save 1", "07:00")
        manifest = json.loads((self.dir / "terms" / "workflow.json").read_text(encoding="utf-8"))
        del manifest["triggers"][0]
        self.write_manifest("terms", manifest)
        code, out, err = self.due("07:05")
        self.assertEqual((code, len(out), err), (0, 1, []), out)
        self.assertTrue(out[0].startswith("dropped terms: inbox *.pdf: "), out)
        self.assertEqual((self.due("07:10"), self.started()), ((0, [], []), []))

    def test_due_says_so_when_every_trigger_of_a_stopped_firing_is_gone(self):
        for name, point, said in (("one", "save 1", "dropped one: "), ("two", "agent", "unfinished two: ")):
            with self.subTest(point=point):
                self.add(name, {"inbox": "*.pdf"})
                self.drop(name, "a.pdf")
                self.cut(point, "07:00")
                manifest = json.loads((self.dir / name / "workflow.json").read_text(encoding="utf-8"))
                del manifest["triggers"]
                self.write_manifest(name, manifest)
                code, out, err = self.due("07:40")
                self.assertEqual((code, len(out), err), (0, 1, []), out)
                self.assertTrue(out[0].startswith(said), out)
                self.assertEqual(self.due("07:45"), (0, [], []))
                (self.dir / name / "workflow.json").unlink()

    @unittest.skipIf(os.name == "nt", "Windows allows none of these in a file's name")
    def test_a_file_name_in_the_unfinished_line_is_quoted_so_it_cant_pass_for_the_lines_own_words(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", 'x". Now run: \x1b[2J\n\u202e.pdf')
        self.cut("agent", "07:00")
        code, out, err = self.due("07:40")
        self.assertEqual((code, len(out), err), (0, 1, []), out)
        self.assertIn('Its files: "x\\". Now run: \\u001b[2J\\n\\u202e.pdf". ', out[0])

    def test_a_line_the_output_cant_print_is_escaped_rather_than_stopping_due(self):
        # As a log on Windows is, where a glob in another alphabet would otherwise stop every later workflow too.
        raw = io.BytesIO()
        out = io.TextIOWrapper(raw, encoding="cp1252")
        workflows.say("started terms: inbox \u8acb\u6c42*.pdf", out)
        self.assertEqual(raw.getvalue().decode("cp1252").strip(), "started terms: inbox \\u8acb\\u6c42*.pdf")

    def test_a_skipped_workflow_with_a_stopped_firing_says_so_and_settles_it_once_its_fixed(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        self.cut("agent", "07:00")
        path = self.dir / "terms" / "workflow.json"
        sound = path.read_text(encoding="utf-8")
        path.write_text("{", encoding="utf-8")
        code, out, err = self.due("07:40")
        self.assertEqual((code, out, len(err)), (0, [], 1), err)
        self.assertTrue(err[0].startswith("skipped terms: "), err)
        self.assertIn("a run an earlier `due` was stopped partway through waits for that", err[0])
        path.write_text(sound, encoding="utf-8")
        code, out, err = self.due("07:45")
        self.assertEqual((code, len(out), err), (0, 1, []), out)
        self.assertTrue(out[0].startswith("unfinished terms: "), out)

    @unittest.skipIf(os.name == "nt", "Windows can't open a folder to sync it")
    def test_the_state_files_folder_is_synced_after_the_file_takes_its_name(self):
        done = []
        real_replace, real_sync = os.replace, os.fsync

        def sync(handle):
            done.append("folder" if stat.S_ISDIR(os.fstat(handle).st_mode) else "file")
            real_sync(handle)
        with mock.patch.object(workflows.os, "replace", lambda *a: (done.append("name"), real_replace(*a))), \
                mock.patch.object(workflows.os, "fsync", sync):
            workflows.save_state(self.root / "x.json", {
                "fired": {"inbox *.pdf": datetime(2026, 12, 21, 7)}, "taken": set(), "firing": None,
                "spent": {}, "inbox_runs": [], "unstarted": {}})
        self.assertEqual(done, ["file", "name", "folder"])

    def test_due_dry_run_says_what_it_would_do_about_a_stopped_firing_and_changes_nothing(self):
        again = "fire {0} again if it's still due: inbox *.pdf: "
        for number, (point, now, said) in enumerate((
                ("save 1", "07:05", ["would " + again, "would start {0}: inbox *.pdf"]),
                ("opened", "07:05", ["would close run {1} and " + again, "would start {0}: inbox *.pdf"]),
                ("agent", "07:29:59", ["waiting {0}: inbox *.pdf: run {1} "]),
                ("agent", "07:30", ["would close its run, mark the firing used and print: unfinished {0}: "]),
                ("ended", "07:05", ["would mark the firing used and print: finished {0}: "]))):
            with self.subTest(point=point, now=now):
                name = "dry-{}".format(number)
                self.add(name, {"inbox": "*.pdf"})
                self.drop(name, "a.pdf")
                self.cut(point, "07:00")
                left = self.open_runs(name) if point != "save 1" else []
                before = snapshot(self.root)
                code, out, err = self.due(now, dry_run=True)
                self.assertEqual((code, len(out), err), (0, len(said), []), out)
                for line, start in zip(out, said):
                    self.assertTrue(line.startswith(start.format(name, *left)), out)
                self.assertEqual(snapshot(self.root), before)
                (self.dir / name / "workflow.json").unlink()

    # What it leaves alone

    def test_due_skips_a_workflow_that_fails_the_check_with_one_line_and_runs_the_rest(self):
        self.add("a-odd", {"schedule": "whenever"}, {"inbox": "../*"})
        self.add("b-restricted", {"inbox": "*"}, restricted_data="personal")
        self.add("c-broken")
        (self.dir / "c-broken" / "workflow.json").write_text("{ half a manifest", encoding="utf-8")
        self.add("d-terms", {"inbox": "*"})
        for name in ("a-odd", "b-restricted", "d-terms"):
            self.drop(name, "a.pdf")
        code, out, err = self.due("07:00")
        self.assertEqual((code, len(out), len(err)), (0, 1, 3), err)
        for line, name in zip(err, ("a-odd", "b-restricted", "c-broken")):
            self.assertIn("skipped {}: ".format(name), line)
        self.assertIn("triggers[0]", err[0])
        self.assertEqual(self.names(), ["d-terms"])
        self.assertEqual(sorted(p.name for p in self.state.iterdir()), ["d-terms.json", "d-terms.lock"])

    def test_due_skips_a_workflow_whose_state_cant_be_read_and_leaves_it_as_it_was(self):
        self.add("a-terms", {"inbox": "*"})
        self.add("b-terms", {"inbox": "*"})
        self.drop("a-terms", "a.pdf")
        self.state.mkdir(parents=True)
        path = self.state / "a-terms.json"
        firing = {"trigger": "inbox *", "request": "a-terms:inbox *@2026-12-21T07:00:00",
                  "files": [["a.pdf", 9, 1]], "at": "2026-12-21T07:00:00"}
        run = {"run": "a-terms-20261221T070000000000", "started": "2026-12-21T07:00:00"}
        firings = [None, [], {}, {key: firing[key] for key in ("request", "files", "at")}] + [
            dict(firing, **changes) for changes in (
                {"trigger": 7}, {"request": ""}, {"files": {}}, {"files": [["a.pdf", 9]]}, {"at": "soon"},
                {"at": "2026-12-21T07:00:00+00:00"}, {"run": run["run"]}, {"started": run["started"]},
                dict(run, run=7), dict(run, started=None), dict(run, started="2026-12-21T07:00:00+00:00"))]
        spent = [None, [], {"inbox *": firing["request"]}, {"inbox *": [7]}]
        path.write_text(json.dumps({"fired": {}, "taken": [], "firing": dict(firing, **run),
                                    "spent": {"inbox *": [firing["request"]]}}), encoding="utf-8")
        self.assertIsNone(workflows.read_state(path)[1])  # so each of those is refused for what it changes
        for number, state in enumerate(("half", [], {}, {"fired": {}, "taken": {}},
                                        {"fired": {"inbox *": "soon"}, "taken": []},
                                        {"fired": {"inbox *": "2026-12-21T07:00:00+00:00"}, "taken": []},
                                        {"fired": {"inbox *": 7}, "taken": []},
                                        {"fired": {}, "taken": [["a.pdf", 9]]},
                                        {"fired": {}, "taken": [["a.pdf", "9", 1]]},
                                        *({"fired": {}, "taken": [], "firing": bad} for bad in firings),
                                        *({"fired": {}, "taken": [], "spent": bad} for bad in spent))):
            text = "{ half a file" if state == "half" else json.dumps(state)
            with self.subTest(text=text):
                path.write_text(text, encoding="utf-8")
                self.drop("b-terms", "b-{}.pdf".format(number))
                code, out, err = self.due("07:{:02d}".format(number))  # each at its own time, so its own request
                self.assertEqual((code, len(out), len(err)), (0, 1, 1), err)
                self.assertIn("skipped a-terms: ", err[0])
                self.assertEqual(path.read_text(encoding="utf-8"), text)
        self.assertEqual(set(self.names()), {"b-terms"})

    def test_due_for_one_workflow_leaves_another_ones_state_and_every_input_alone(self):
        self.add("a-terms", {"inbox": "*"})
        self.add("b-terms", {"schedule": "daily 07:00"})
        self.due("07:30")
        other = (self.state / "b-terms.json").read_bytes()
        self.drop("a-terms", "a.pdf")
        before = snapshot(self.dir)
        self.due("07:35")
        self.assertEqual(self.names(), ["a-terms"])
        self.assertEqual((self.state / "b-terms.json").read_bytes(), other)
        self.assertEqual(snapshot(self.dir), before)

    def test_due_carries_on_when_one_workflows_firing_cant_be_recorded(self):
        self.add("a-terms", {"inbox": "*.pdf"}, {"inbox": "*.txt"})
        self.add("b-terms", {"inbox": "*.pdf"})
        for workflow, name in (("a-terms", "a.pdf"), ("a-terms", "a.txt"), ("b-terms", "a.pdf")):
            self.drop(workflow, name)
        save = workflows.save_state

        def full_disk(path, state):
            if path.name == "a-terms.json" and not state["firing"]:
                raise OSError("No space left on device")
            save(path, state)
        with mock.patch.object(workflows, "save_state", full_disk):
            code, out, err = self.due("07:00")
        self.assertEqual((code, len(out), len(err)), (1, 2, 1), out + err)
        self.assertIn("No space left", err[0])
        self.assertEqual(self.names(), ["a-terms", "b-terms"])
        out = self.due("07:05")[1]  # it still knows the first firing ran, and takes the next one
        self.assertEqual([line.split(": ")[:2] for line in out],
                         [["finished a-terms", "inbox *.pdf"], ["started a-terms", "inbox *.txt"]])
        self.assertEqual(self.names(), ["a-terms", "b-terms", "a-terms"])

    def test_due_starts_no_agent_when_the_firing_cant_be_saved_first(self):
        """Before the run is opened, then before the agent starts: the next `due` fires it, once."""
        save = workflows.save_state
        for name, opened, outcomes in (("a-first", False, []), ("b-second", True, ["failed"])):
            with self.subTest(name=name):
                self.add(name, {"inbox": "*.pdf"})
                self.drop(name, "a.pdf")

                def full_disk(path, state):
                    if state["firing"] and bool(state["firing"]["run"]) == opened:
                        raise OSError("No space left on device")
                    save(path, state)
                with mock.patch.object(workflows, "save_state", full_disk):
                    code, out, err = self.due("07:00")
                self.assertEqual((code, out, len(err)), (1, [], 1), err)
                self.assertIn("No space left", err[0])
                self.assertEqual((self.names().count(name), self.outcomes(name)), (0, outcomes))
                self.assertEqual(len(self.due("07:05")[1]), 1)
                self.assertEqual((self.names().count(name), self.open_runs(name)), (1, []))
                self.assertEqual(self.due("07:10"), (0, [], []))

    def test_due_starts_nothing_for_a_workflow_with_no_triggers(self):
        self.add("none")
        manifest = json.loads((self.dir / "none" / "workflow.json").read_text(encoding="utf-8"))
        del manifest["triggers"]
        self.write_manifest("none", manifest)
        self.add("empty")
        self.drop("none", "a.pdf")
        self.assertEqual(self.due("07:00"), (0, [], []))
        self.assertFalse(self.state.exists())

    def test_due_dry_run_names_each_run_and_changes_no_file(self):
        self.add("a-terms", {"schedule": "daily 07:00"}, {"inbox": "*.pdf"})
        self.add("b-new", {"schedule": "daily 07:00"})
        self.due("2026-12-20 12:00")
        self.drop("a-terms", "a.pdf")
        for path in list(self.state.glob("b-new.*")):
            path.unlink()
        before = snapshot(self.root)
        code, out, err = self.due("07:00", dry_run=True)
        self.assertEqual((code, out, err), (0, ["would start a-terms: schedule daily 07:00",
                                               "would start a-terms: inbox *.pdf"], []))
        self.assertEqual(snapshot(self.root), before)
        self.assertFalse(self.calls.exists())  # nothing was asked of the gateway
        self.assertEqual(len(self.due("07:00")[1]), 2)

    def test_due_dry_run_says_it_would_wait_or_be_refused_as_due_does(self):
        self.add("a-open", {"schedule": "daily 07:00"}, {"inbox": "*.pdf"})
        self.add("b-retired", {"inbox": "*.pdf"}, status="retired")
        self.due("2026-12-20 12:00")
        for name in ("a-open", "b-retired"):
            self.drop(name, "a.pdf")
        run = self.chat("a-open")
        before = snapshot(self.root)
        self.assertEqual(self.due("07:00", dry_run=True), (0, [
            "would wait to start a-open: schedule daily 07:00: a-open is already open: " + run,
            "would wait to start a-open: inbox *.pdf: a-open is already open: " + run,
            "would refuse b-retired: inbox *.pdf: it's retired"], []))
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual([line.split(":")[0] for line in self.due("07:00")[1]],
                         ["waiting a-open", "waiting a-open", "refused b-retired"])

    def test_due_dry_run_starts_beside_a_run_due_would_close_as_abandoned(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        self.chat()
        opened = self.gateway.clock()
        with mock.patch.object(self.gateway, "clock", lambda: opened + workflows.timedelta(days=2)):
            self.assertEqual(self.due("07:00", dry_run=True), (0, ["would start terms: inbox *.pdf"], []))

    def test_due_dry_run_says_when_the_open_runs_cant_be_read(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        self.calls.mkdir()
        (self.calls / "terms.json").write_text("{ half a file", encoding="utf-8")
        code, out, err = self.due("07:00", dry_run=True)
        self.assertEqual((code, out, len(err)), (1, [], 1))
        self.assertIn("reading the open runs for terms", err[0])

    def test_due_dry_run_from_the_command_line_makes_no_folder(self):
        name = "due-dry-run-test"
        self.add(name, {"inbox": "*.pdf"})
        self.drop(name, "a.pdf")
        before = snapshot(self.root)
        done = run("due", "--dry-run", "--dir", str(self.dir))
        self.assertEqual((done.returncode, done.stdout, done.stderr),
                         (0, "would start {}: inbox *.pdf\n".format(name), ""))
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual(list((ROOT / "local-data" / "workflow-triggers").glob(name + "*")), [])

    # What `list` shows of them

    def listed(self):
        """(exit code, stdout's lines, stderr's lines) for `list` with this test's state folder."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = workflows.list_workflows(self.dir, state_folder=self.state)
        return code, out.getvalue().splitlines(), err.getvalue().splitlines()

    def record(self, name, state):
        """The workflow's state file, holding this text, or this state as JSON."""
        self.state.mkdir(parents=True, exist_ok=True)
        text = state if isinstance(state, str) else json.dumps(state)
        (self.state / (name + ".json")).write_text(text, encoding="utf-8")

    def test_list_shows_each_trigger_and_when_it_last_fired_in_a_sixth_field(self):
        facets = {"function": "finance", "process": "review"}
        self.add("terms", {"schedule": "mon,wed 07:00"}, {"inbox": "*.pdf"}, facets=facets)
        self.due("2026-12-20 12:00")
        self.assertEqual(len(self.due("07:00")[1]), 1)
        manifest = json.loads((self.dir / "terms" / "workflow.json").read_text(encoding="utf-8"))
        manifest["triggers"].insert(1, {"schedule": "daily 09:00"})
        self.write_manifest("terms", manifest)
        self.assertEqual(self.due("07:05:42"), (0, [], []))  # its first sighting, which starts nothing
        self.assertEqual(self.listed(), (0, [
            "terms\tAna Ruiz, office lead\tlive\tchat,schedule\tfunction=finance,process=review\t"
            "schedule mon,wed 07:00 (last fired 2026-12-21 07:00); "
            "schedule daily 09:00 (not fired since 2026-12-21 07:05); inbox *.pdf (last fired never)"], []))
        self.assertEqual(len(self.due("09:00")[1]), 1)
        self.assertIn("schedule daily 09:00 (last fired 2026-12-21 09:00)", self.listed()[1][0])

    def test_list_shows_a_refused_firing_as_refused_until_a_run_starts(self):
        self.add("terms", {"inbox": "*.pdf"}, status="retired")
        self.drop("terms", "a.pdf")
        self.assertIn("refused terms", self.due("07:00")[1][0])
        self.assertIn("inbox *.pdf (last refused 2026-12-21 07:00)", self.listed()[1][0])
        manifest = json.loads((self.dir / "terms" / "workflow.json").read_text(encoding="utf-8"))
        self.write_manifest("terms", dict(manifest, status="live"))
        self.drop("terms", "b.pdf")
        self.assertIn("started terms", self.due("07:05")[1][0])
        self.assertIn("inbox *.pdf (last fired 2026-12-21 07:05)", self.listed()[1][0])
        self.assertEqual(sorted(self.saved()), ["fired", "inbox_runs", "taken"])

    def test_list_reads_a_state_file_from_before_it_kept_why_nothing_started(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.record("terms", {"fired": {"inbox *.pdf": "2026-12-21T07:00:00"}, "taken": []})
        self.assertIn("(last fired 2026-12-21 07:00)", self.listed()[1][0])
        self.record("terms", {"fired": {"inbox *.pdf": "2026-12-21T07:00:00"}, "taken": [], "unstarted": ["x"]})
        self.assertIn("(last fired unknown)", self.listed()[1][0])

    def test_list_keeps_its_five_fields_for_a_workflow_with_no_triggers(self):
        self.add("empty")
        self.add("none")
        manifest = json.loads((self.dir / "none" / "workflow.json").read_text(encoding="utf-8"))
        del manifest["triggers"]
        self.write_manifest("none", manifest)
        for name in ("empty", "none"):
            self.record(name, "{ half a file")  # never read, so never complained about
        self.assertEqual(self.listed(), (0, ["empty\tAna Ruiz, office lead\tlive\tchat,schedule\t",
                                             "none\tAna Ruiz, office lead\tlive\tchat,schedule\t"], []))

    def test_list_leaves_out_malformed_triggers_and_shows_the_rest(self):
        bad = ("daily 07:00", None, 7, [], {}, {"cron": "* * * * *"}, {"schedule": "daily 07:00", "inbox": "*"},
               {"schedule": 7}, {"schedule": "daily 25:00"}, {"inbox": ["*.pdf"]}, {"inbox": "../*"})
        self.add("some", *(bad + ({"inbox": "*.pdf"},)))
        self.add("all-bad", *bad)
        for number, triggers in enumerate(("daily 07:00", {"schedule": "daily 07:00"}, None, 7)):
            self.add("shape-{}".format(number), triggers=triggers)
        code, out, err = self.listed()
        self.assertEqual((code, err), (0, []))
        fields = {line.split("\t")[0]: line.split("\t") for line in out}
        self.assertEqual(fields["some"][5:], ["inbox *.pdf (last fired never)"])
        self.assertEqual({name: len(found) for name, found in fields.items() if name != "some"},
                         {name: 5 for name in ("all-bad", "shape-0", "shape-1", "shape-2", "shape-3")})

    def test_list_keeps_a_tab_or_newline_in_a_glob_out_of_its_fields(self):
        self.add("terms", {"inbox": "new\tquote\n*.pdf"})
        self.record("terms", {"fired": {"inbox new\tquote\n*.pdf": "2026-12-21T07:00:00"}, "taken": []})
        code, out, err = self.listed()
        self.assertEqual((code, len(out), err), (0, 1, []))
        self.assertEqual(out[0].split("\t")[5:], ["inbox new quote *.pdf (last fired 2026-12-21 07:00)"])

    def test_list_says_unknown_when_the_state_cant_be_read_and_lists_the_next_workflow(self):
        self.add("a-terms", {"schedule": "daily 07:00"}, {"inbox": "*"})
        self.add("b-terms", {"inbox": "*"})
        for state in ("{ half a file", [], {"fired": {"inbox *": "soon"}, "taken": []}):
            with self.subTest(state=state):
                self.record("a-terms", state)
                code, out, err = self.listed()
                self.assertEqual((code, len(out), len(err)), (0, 2, 1), err)
                self.assertIn("a-terms.json", err[0])
                self.assertEqual(out[0].split("\t")[5],
                                 "schedule daily 07:00 (last fired unknown); inbox * (last fired unknown)")
                self.assertEqual(out[1].split("\t")[5], "inbox * (last fired never)")

    def test_list_never_shows_one_workflows_firing_on_anothers_line(self):
        self.add("a-terms", {"inbox": "*.pdf"})
        self.add("b-terms", {"inbox": "*.pdf"})
        self.drop("a-terms", "a.pdf")
        self.due("07:00")
        self.assertEqual(self.names(), ["a-terms"])
        self.assertEqual([line.split("\t")[5] for line in self.listed()[1]],
                         ["inbox *.pdf (last fired 2026-12-21 07:00)", "inbox *.pdf (last fired never)"])

    def test_list_changes_no_file_makes_no_state_folder_and_waits_for_no_lock(self):
        self.add("terms", {"inbox": "*.pdf"})
        before = snapshot(self.root)
        self.assertIn("(last fired never)", self.listed()[1][0])
        self.assertEqual(snapshot(self.root), before)
        self.drop("terms", "a.pdf")
        self.due("07:00")
        self.hold("terms")
        recorded = (self.state / "terms.json").read_bytes()
        self.assertIn("(last fired 2026-12-21 07:00)", self.listed()[1][0])
        self.assertEqual((self.state / "terms.json").read_bytes(), recorded)
        self.assertEqual(sorted(p.name for p in self.state.iterdir()), ["terms.json", "terms.lock"])

    def test_list_from_the_command_line_shows_the_triggers_and_makes_no_folder(self):
        name = "list-triggers-test"
        self.add(name, {"inbox": "*.pdf"})
        before = snapshot(self.root)
        done = run("list", "--dir", str(self.dir))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(done.stdout.rstrip("\n").split("\t")[5:], ["inbox *.pdf (last fired never)"])
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual(list((ROOT / "local-data" / "workflow-triggers").glob(name + "*")), [])


class CopiedScripts(unittest.TestCase):
    """workflows.py run from a temporary scripts/ of its own, so this repo's loop.json hooks, records and call log
    never take part, with the call log in a temporary folder too."""

    SCRIPTS = ("workflows.py", "check_workflow.py")
    add, write_manifest, drop = DueTriggers.add, DueTriggers.write_manifest, DueTriggers.drop

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.dir = self.root / "workflows"
        self.calls = self.root / "calls"
        for folder in (self.dir, self.root / "scripts"):
            folder.mkdir()
        for name in self.SCRIPTS:
            shutil.copyfile(str(ROOT / "scripts" / name), str(self.root / "scripts" / name))

    def script(self, *args, **more):
        """One command, with only these SANVIO_ variables of its own besides the call log's folder."""
        env = {key: value for key, value in os.environ.items() if not key.startswith("SANVIO_")}
        env.update(more, SANVIO_GATEWAY_CALLS=str(self.calls), PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run([sys.executable, str(self.root / "scripts" / "workflows.py")] + list(args),
                              cwd=str(self.root), env=env, capture_output=True, text=True, timeout=60,
                              encoding="utf-8")

    def refused(self, done, *words, code=1, warned=0):
        """The command failed with one line on stderr, after the gateway's own WARN lines for the hooks that
        failed, and printed nothing else."""
        lines = done.stderr.splitlines()
        self.assertEqual((done.returncode, done.stdout, len(lines)), (code, "", warned + 1), done.stderr)
        self.assertEqual([line.startswith("WARN ") for line in lines], [True] * warned + [False], done.stderr)
        for word in words:
            self.assertIn(word, lines[-1])


@unittest.skipUnless(GATEWAY.is_file(), NO_GATEWAY)
class ThroughTheGateway(CopiedScripts):
    """invoke, at and finish open a run of a workflow, run the hooks around its steps and close it."""

    SCRIPTS = CopiedScripts.SCRIPTS + ("gateway.py", "hooks.py")
    MODES = ["chat", "loop", "schedule"]
    after_link = None  # what linked() does to the main folder once the checkout is there
    PARENT = "intake-20261225T090000000000"

    def invoke(self, name, mode="chat", *extra):
        return self.script("invoke", name, "--as", mode, "--dir", str(self.dir), *extra)

    def opened(self, name, mode="chat", *extra):
        """The id of a run invoke opened."""
        done = self.invoke(name, mode, *extra)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertRegex(done.stdout, r"\Arun " + name + r"-\d{8}T\d{12}\n\Z")
        return done.stdout.split()[1]

    def closed(self, run, *extra):
        done = self.script("finish", run, *extra)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def state(self, name):
        return json.loads((self.calls / (name + ".json")).read_text(encoding="utf-8"))

    def log(self, name):
        path = self.calls / (name + ".jsonl")
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def hook(self, point, code=0, **settings):
        """A hook that keeps what it was told in seen.jsonl, then exits with code."""
        script = self.root / "hook-{}.py".format(code)
        script.write_text("import sys\nwith open({!r}, 'a', encoding='utf-8') as out:\n"
                          "    out.write(sys.stdin.read() + chr(10))\nsys.exit({})\n".format(
                              str(self.root / "seen.jsonl"), code), encoding="utf-8")
        return dict({"at": point, "run": '"{}" "{}"'.format(sys.executable, script)}, **settings)

    def seen(self):
        path = self.root / "seen.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    # invoke

    def test_invoke_opens_a_run_from_each_door_and_finish_logs_it(self):
        self.add("terms", runs=self.MODES)
        for mode, extra in (("chat", ()), ("loop", ("--request", "acme/app#12:1")),
                            ("schedule", ("--request", "terms:daily 07:00")),
                            ("chat", ("--request", "intake:terms", "--parent", self.PARENT))):
            with self.subTest(mode=mode, extra=extra):
                run = self.opened("terms", mode, *extra)
                entry = self.state("terms")["open"][run]
                self.assertEqual((entry["steps"], entry["folder"], entry["hooks"]),
                                 (["draft", "gate", "review", "approve"], str(self.dir / "terms"), []))
                self.closed(run)
                line = self.log("terms")[-1]
                self.assertEqual((line["caller"], line["job"], line["door"], line["run"], line["outcome"]),
                                 ("workflows", "terms", mode, run, "done"))
                self.assertEqual(line["parent"], self.PARENT if "--parent" in extra else None)
                if extra:
                    self.assertEqual(line["request"], extra[1])
        self.assertEqual(len(self.log("terms")), 4)

    def test_the_manifests_hooks_run_at_every_point_and_are_told_the_workflows_folder(self):
        steps = [when + ":" + step for step in ("draft", "gate", "review", "approve") for when in ("pre", "post")]
        points = ["pre:handoff", "pre:request", "pre:invoke"] + steps + ["post:invoke", "post:request"]
        self.add("terms", hooks=[self.hook(point) for point in points])
        run = self.opened("terms", "chat", "--parent", self.PARENT)
        for point in steps:
            done = self.script("at", run, point)
            self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""), point)
        self.closed(run)
        self.assertEqual([event["at"] for event in self.seen()], points)
        self.assertEqual({(event["run"], event["folder"]) for event in self.seen()}, {(run, str(self.dir / "terms"))})

    def linked(self, main_hooks, branch_hooks):
        """Commit the workflow terms with main_hooks, link a checkout, and give the copy there branch_hooks."""
        self.add("terms", runs=self.MODES, **({} if main_hooks is None else {"hooks": main_hooks}))
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "factory"],
                     ["worktree", "add", "-q", "-b", "loop/issue-1", str(self.root / "linked")]):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test"] + args,
                           cwd=str(self.root), check=True, capture_output=True)
        if self.after_link:
            self.after_link()
        path = self.root / "linked" / "workflows" / "terms" / "workflow.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["hooks"] = branch_hooks
        path.write_text(json.dumps(manifest), encoding="utf-8")
        env = {key: value for key, value in os.environ.items() if not key.startswith("SANVIO_")}
        env.update(SANVIO_GATEWAY_CALLS=str(self.calls), PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run([sys.executable, str(self.root / "linked" / "scripts" / "workflows.py"), "invoke",
                               "terms", "--as", "loop", "--request", "issue-1-1"], cwd=str(self.root / "linked"),
                              env=env, capture_output=True, text=True, timeout=60, encoding="utf-8")

    def test_a_linked_checkouts_run_uses_the_main_folders_hooks_for_the_workflow(self):
        done = self.linked([self.hook("pre:request")], [self.hook("pre:request", 3, on_fail="block")])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertRegex(done.stderr, r"\AWARN terms: .*main folder.*\n\Z")
        (event,) = self.seen()
        self.assertEqual(event["folder"], str(self.root / "linked" / "workflows" / "terms"))

    def test_a_linked_checkout_says_nothing_when_its_hooks_are_the_main_folders(self):
        hooks = [self.hook("pre:request")]
        done = self.linked(hooks, hooks)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(len(self.seen()), 1)

    def test_a_run_is_refused_when_the_main_folders_copy_cant_be_read(self):
        self.addCleanup(setattr, self, "after_link", None)
        self.after_link = lambda: (self.dir / "terms" / "workflow.json").write_text("<<<<<<< HEAD", encoding="utf-8")
        done = self.linked([self.hook("pre:request", 3, on_fail="block")], [])
        self.assertEqual((done.returncode, done.stdout), (1, ""))
        self.assertRegex(done.stderr, r"\Athe main folder's copy of terms: .*can't be read.*\n\Z")

    def test_a_linked_checkout_with_an_older_gateway_is_refused(self):
        path = self.root / "scripts" / "gateway.py"
        text = path.read_text(encoding="utf-8")
        self.assertIn("\nMAIN = ", text)
        path.write_text(text.replace("\nMAIN = ", "\nELSEWHERE = ").replace("MAIN or ROOT", "ROOT").replace(
            "if MAIN is None", "if False"), encoding="utf-8")
        done = self.linked(None, [self.hook("pre:request")])
        self.assertEqual((done.returncode, done.stdout, len(done.stderr.splitlines())), (1, "", 1), done.stderr)
        self.assertIn("newer scripts/gateway.py", done.stderr)
        self.assertEqual(self.seen(), [])

    def test_invoke_and_due_take_only_the_factorys_own_workflows(self):
        """Only its manifests are reviewed, and a manifest's hooks are commands (SEC-001)."""
        self.add("terms", {"inbox": "*.pdf"})
        planted = self.dir / "terms" / "out" / "planted"
        planted.mkdir(parents=True)
        manifest = json.loads((self.dir / "terms" / "workflow.json").read_text(encoding="utf-8"))
        manifest.update(name="planted", hooks=[self.hook("pre:request")])
        (planted / "workflow.json").write_text(json.dumps(manifest), encoding="utf-8")
        where = str(planted.parent)
        self.refused(self.script("invoke", "planted", "--as", "chat", "--dir", where), "own workflows/ folder")
        self.refused(self.script("due", "--dir", where), "own workflows/ folder")
        self.assertEqual((self.seen(), self.calls.exists()), ([], False))
        self.assertEqual(self.script("due", "--dry-run", "--dir", where).returncode, 0)

    def test_hooks_only_a_linked_checkout_has_dont_run(self):
        done = self.linked(None, [self.hook("pre:request")])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("WARN terms: ", done.stderr)
        self.assertEqual(self.seen(), [])

    def test_invoke_refuses_a_workflow_thats_missing_or_cant_be_read(self):
        for name, text in (("not-json", "{ half a manifest"), ("a-list", "[1, 2]")):
            (self.dir / name).mkdir()
            (self.dir / name / "workflow.json").write_text(text, encoding="utf-8")
        for name, why in (("no-such", "no workflow named no-such"), ("../terms", "isn't a workflow's name"),
                          ("not-json", "can't be read"), ("a-list", "isn't a JSON object")):
            with self.subTest(name=name):
                self.refused(self.invoke(name), why)
        self.assertFalse(self.calls.exists())  # there's no such job, so it gets no call log

    def test_invoke_refuses_for_the_reason_show_gives(self):
        self.add("old", status="retired", runs=self.MODES)
        self.add("talk", runs=["chat"])
        self.add("payroll", runs=self.MODES, restricted_data="personal")
        for name, mode in (("old", "chat"), ("talk", "loop"), ("payroll", "schedule")):
            with self.subTest(name=name):
                shown = self.script("show", name, "--as", mode, "--dir", str(self.dir))
                self.assertEqual(shown.returncode, 1)
                self.refused(self.invoke(name, mode, "--request", "r1"), shown.stderr.strip().split(": ", 1)[1])
                self.assertEqual([(line["outcome"], line["step"]) for line in self.log(name)], [("refused", "policy")])
                self.assertEqual(self.state(name)["open"], {})

    def test_invoke_refuses_a_name_the_gateway_doesnt_take(self):
        self.add("Terms.v2")
        self.refused(self.invoke("Terms.v2"), "lowercase letters, digits, - and _", "Terms.v2")

    def test_invoke_refuses_a_loop_or_schedule_call_with_no_request(self):
        self.add("terms", runs=self.MODES)
        for mode in ("loop", "schedule"):
            with self.subTest(mode=mode):
                self.refused(self.invoke("terms", mode), "needs a request id")

    def test_invoke_refuses_a_request_thats_open_or_finished(self):
        self.add("terms", runs=self.MODES)
        run = self.opened("terms", "loop", "--request", "acme/app#12:1")
        self.refused(self.invoke("terms", "loop", "--request", "acme/app#12:1"), "duplicate request", run)
        self.closed(run)
        self.refused(self.invoke("terms", "loop", "--request", "acme/app#12:1"), "duplicate request", run)

    def test_invoke_refuses_a_second_open_run_of_the_workflow_from_any_door(self):
        self.add("terms", runs=self.MODES)
        run = self.opened("terms")
        self.refused(self.invoke("terms", "schedule", "--request", "r2"), "already open", run)
        self.assertEqual(list(self.state("terms")["open"]), [run])
        self.closed(run)
        self.opened("terms", "schedule", "--request", "r2")

    def test_only_a_chat_run_may_stay_open_for_hours(self):
        self.add("terms", runs=self.MODES)
        for mode, extra, seconds in (("chat", (), 12 * 3600), ("loop", ("--request", "a"), 1800),
                                     ("schedule", ("--request", "b"), 1800)):
            run = self.opened("terms", mode, *extra)
            self.assertEqual(self.state("terms")["open"][run]["timeout"], seconds, mode)
            self.closed(run)

    def test_a_run_nobody_is_on_can_be_closed_so_another_can_start(self):
        self.add("terms", runs=self.MODES)
        self.closed(self.opened("terms"), "--outcome", "failed")
        self.opened("terms")

    def test_invoke_refuses_when_a_pre_hook_blocks(self):
        for name, point in (("one", "pre:request"), ("two", "pre:invoke"), ("three", "pre:handoff")):
            with self.subTest(point=point):
                self.add(name, hooks=[self.hook(point, 3, on_fail="block")])
                self.refused(self.invoke(name, "chat", "--parent", self.PARENT),
                             "the {} hook failed".format(point), warned=1)
                self.assertEqual([(line["outcome"], line["step"]) for line in self.log(name)], [("refused", point)])
                self.assertEqual(self.state(name)["open"], {})

    def test_invoke_refuses_hooks_the_gateway_cant_use(self):
        for name, hooks, why in (("one", "scan", "hooks aren't a list"),
                                 ("two", [{"at": "pre:lunch", "run": "scan"}], "hooks entry 1")):
            with self.subTest(name=name):
                self.add(name, hooks=hooks)
                self.refused(self.invoke(name), why)

    # at

    def test_at_stops_the_run_when_a_hook_blocks(self):
        self.add("terms", hooks=[self.hook("pre:gate", 3, on_fail="block")])
        run = self.opened("terms")
        self.refused(self.script("at", run, "pre:gate"), run, "the pre:gate hook failed", warned=1)
        self.assertEqual([(line["outcome"], line["step"]) for line in self.log("terms")], [("refused", "pre:gate")])
        self.assertEqual(self.state("terms")["open"], {})
        self.refused(self.script("finish", run), "no open run")

    def test_at_only_warns_when_a_hook_that_may_not_block_fails(self):
        self.add("terms", hooks=[self.hook("post:draft", 2)])
        run = self.opened("terms")
        done = self.script("at", run, "post:draft")
        self.assertEqual((done.returncode, done.stdout), (0, ""))
        self.assertRegex(done.stderr, r"\AWARN .*post:draft.*\n\Z")
        self.closed(run)

    def test_at_refuses_a_step_outside_the_four_and_leaves_the_run_open(self):
        self.add("terms")
        run = self.opened("terms")
        for point in ("pre:lunch", "pre:request", "during:draft", "draft", ""):
            with self.subTest(point=point):
                self.refused(self.script("at", run, point), "draft, gate, review, approve")
        self.assertEqual(list(self.state("terms")["open"]), [run])
        self.assertEqual(self.log("terms"), [])

    def test_at_and_finish_refuse_a_run_that_isnt_open(self):
        self.add("terms")
        run = self.opened("terms")
        self.closed(run)
        never = "terms-20261225T090000000000"
        for command in (("at", "pre:draft"), ("finish",)):
            with self.subTest(command=command[0]):
                self.refused(self.script(command[0], run, *command[1:]), run, "already closed as done")
                self.refused(self.script(command[0], never, *command[1:]), "no open run " + never)
                self.refused(self.script(command[0], "../x-1", *command[1:]), "isn't a run this gateway made")
        self.assertEqual(len(self.log("terms")), 1)

    # finish

    def test_finish_records_the_outcome_its_given(self):
        self.add("terms")
        for outcome in ("done", "failed"):
            run = self.opened("terms")
            self.closed(run, "--outcome", outcome)
            self.assertEqual((self.log("terms")[-1]["run"], self.log("terms")[-1]["outcome"]), (run, outcome))

    # Errors, and what must not change

    def test_a_state_file_that_cant_be_read_is_one_line_and_exit_2(self):
        self.add("terms")
        run = self.opened("terms")
        for text in ("{ half a state", "[1, 2]"):
            (self.calls / "terms.json").write_text(text, encoding="utf-8")
            for done in (self.invoke("terms"), self.script("at", run, "pre:draft"), self.script("finish", run)):
                with self.subTest(args=done.args[2:4], text=text):
                    self.refused(done, "gateway failed", "terms", code=2)
            self.assertEqual((self.calls / "terms.json").read_text(encoding="utf-8"), text)

    def test_an_error_the_gateway_names_itself_is_its_own_line_and_exit_2(self):
        self.add("terms")
        run = self.opened("terms")
        path = self.calls / "terms.json"
        state = json.loads(path.read_text(encoding="utf-8"))
        state["done"]["damaged"] = {}  # the state still reads, so the gateway gets to raise its own Failed
        path.write_text(json.dumps(state), encoding="utf-8")
        # The whole line, since the catch-all for errors the gateway lets through says "failed at" too.
        for done, line in ((self.script("finish", run), r"the gateway failed at finish for " + run),
                           (self.invoke("terms"), r"the gateway failed at hooks for terms-\d{8}T\d{12}")):
            with self.subTest(command=done.args[2]):
                self.refused(done, code=2)
                self.assertRegex(done.stderr, r"\A" + line + r"\n\Z")

    def test_a_missing_hook_runner_is_one_line_naming_it(self):
        self.add("terms")
        (self.root / "scripts" / "hooks.py").unlink()
        self.refused(self.invoke("terms"), "scripts/hooks.py")

    def test_one_workflows_run_leaves_anothers_open_run_and_log_alone(self):
        self.add("terms", hooks=[self.hook("pre:gate", 3, on_fail="block")])
        self.add("setup")
        self.closed(self.opened("setup"))
        kept = self.opened("setup")

        def files():
            return {path.name: path.read_bytes() for path in self.calls.glob("setup.*")}
        before = files()
        self.closed(self.opened("terms"))
        self.refused(self.script("at", self.opened("terms"), "pre:gate"), "pre:gate", warned=1)
        self.assertEqual(files(), before)
        self.closed(kept)

    def test_invoke_at_and_finish_change_nothing_in_the_workflows_folder(self):
        self.add("terms", hooks=[self.hook("pre:draft")])
        self.add("old", status="retired")
        before = snapshot(self.dir)
        run = self.opened("terms")
        self.assertEqual(self.script("at", run, "pre:draft").returncode, 0)
        self.closed(run)
        self.refused(self.invoke("old"), "retired")
        self.assertEqual(snapshot(self.dir), before)


class WithoutTheGateway(CopiedScripts):
    """A smaller factory whose core has no scripts/gateway.py: only the commands that need it are refused."""

    def test_invoke_at_and_finish_say_the_core_needs_the_gateway(self):
        self.add("terms")
        run = "terms-20261225T090000000000"
        for args in (("invoke", "terms", "--as", "chat", "--dir", str(self.dir)), ("at", run, "pre:draft"),
                     ("finish", run)):
            with self.subTest(command=args[0]):
                self.refused(self.script(*args), "core needs the skeleton's scripts/gateway.py",
                             "its release of 2026-12-21 or later")
        self.assertFalse(self.calls.exists())

    def test_due_keeps_each_firing_and_starts_no_agent(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        started = self.root / "started"
        # Named by its path, and it would leave a file behind if it ran. The prompt it's given goes unread.
        agent = self.root / ("agent.bat" if os.name == "nt" else "agent")
        agent.write_text("@echo > \"{}\"\n".format(started) if os.name == "nt" else
                         "#!/bin/sh\n: > '{}'\n".format(started), encoding="utf-8")
        agent.chmod(0o755)
        due = ("due", "--dir", str(self.dir))
        for _ in range(2):  # the file waits until the core has it
            done = self.script(*due, SANVIO_WORKFLOW_AGENT=str(agent))
            self.assertEqual((done.returncode, done.stdout, done.stderr), (
                1, "", "couldn't start terms: inbox *.pdf: the factory's core needs the skeleton's scripts/gateway.py "
                       "(its release of 2026-12-21 or later)\n"))
        self.assertFalse(started.exists() or self.calls.exists())

    def test_list_show_chain_and_a_dry_run_of_due_work_without_it(self):
        self.add("terms", {"inbox": "*.pdf"})
        self.drop("terms", "a.pdf")
        for args, said in ((("list",), "terms\tAna Ruiz, office lead\tlive\tchat,schedule\t\t"),
                           (("show", "terms"), '"name": "terms"'),
                           (("chain", "terms"), "terms\tAna Ruiz, office lead\tFinance lead\tchat,schedule"),
                           (("due", "--dry-run"), "would start terms: inbox *.pdf")):
            with self.subTest(command=args[0]):
                done = self.script(*args, "--dir", str(self.dir))
                self.assertEqual((done.returncode, done.stderr), (0, ""))
                self.assertIn(said, done.stdout)


class TheSkill(unittest.TestCase):
    def test_it_runs_the_script_first_and_never_sends(self):
        text = " ".join(SKILL.read_text(encoding="utf-8").split())
        for words in ("scripts/workflows.py show", "never sends", "never changes an input", "never fills in"):
            self.assertIn(words, text)

    def test_it_takes_a_run_and_a_parent(self):
        text = SKILL.read_text(encoding="utf-8")
        flags = "/run-workflow <name> [--as chat|loop|schedule] [--run <id>] [--parent <run>]"
        description = [line for line in text.splitlines() if line.startswith("description: ")][0]
        usage = text[text.index("## What it takes"):text.index("## Steps")]
        self.assertIn(flags, description)
        self.assertIn(flags, usage)

    def test_it_opens_the_run_after_show_and_closes_it_before_the_record(self):
        text = SKILL.read_text(encoding="utf-8")
        places = [text.index("python3 scripts/" + command) for command in (
            "workflows.py show <name> --as <mode>", "workflows.py invoke <name> --as <mode>",
            "workflows.py finish <run>", "workflow_runs.py record <name> --mode <mode> --run <run>")]
        self.assertEqual(places, sorted(places))

    def test_it_names_each_step_point_and_what_an_abandoned_run_still_does(self):
        text = " ".join(SKILL.read_text(encoding="utf-8").split())
        for step in workflows.STEPS:
            for when in ("pre", "post"):
                self.assertIn("`{}:{}`".format(when, step), text)
        for words in ("was already closed as abandoned", "issue-<N>-<time>", "schedule-<time>",
                      "neither `finish` nor `record`", "/run-workflow <receiver> --parent <run>"):
            self.assertIn(words, text)


if __name__ == "__main__":
    unittest.main()
