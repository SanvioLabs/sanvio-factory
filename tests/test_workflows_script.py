"""Run with: python3 -m unittest discover -s tests

scripts/workflows.py lists the workflows in a folder and shows one only in a way
it may run, and the run-workflow skill runs it first and never sends.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "workflows.py"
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

    def test_the_example_lists_its_facets_in_the_last_column(self):
        done = self.listed(where=EXAMPLES)
        self.assertEqual(done.returncode, 0, done.stderr)
        lines = {line.split("\t")[0]: line.split("\t") for line in done.stdout.splitlines()}
        self.assertEqual(lines["supplier-terms"][-1], "function=finance,process=review")
        self.assertEqual(lines["supplier-setup"][-1], "function=finance,process=drafting")
        self.assertEqual(lines["event-contacts"][-1], "function=sales,process=intake")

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


class TheSkill(unittest.TestCase):
    def test_it_runs_the_script_first_and_never_sends(self):
        text = " ".join(SKILL.read_text(encoding="utf-8").split())
        for words in ("scripts/workflows.py show", "never sends", "never changes an input", "never fills in"):
            self.assertIn(words, text)


if __name__ == "__main__":
    unittest.main()
