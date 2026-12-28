"""Run with: python3 -m unittest discover -s tests

scripts/workflow_runs.py keeps one local record of each run of a workflow (SPEC-010), so a later pass can find a
correction that keeps coming back. These tests run it as the skills do, on a copy of an example workflow and a
records folder of their own, never the real local-data/.
"""
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))  # tests/, for stand_ins: last, so nothing shadows
import stand_ins  # noqa: E402 (needs tests/ on the path first)

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "workflow_runs.py"
EXAMPLE = ROOT / "examples" / "workflows" / "supplier-terms"


class Runs(unittest.TestCase):
    script = SCRIPT

    def a_factory_of_its_own(self):
        """Run the script from a copy beside these workflows, so they're the factory's own."""
        shutil.copytree(ROOT / "scripts", self.tmp / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        self.script = self.tmp / "scripts" / "workflow_runs.py"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.workflows = self.tmp / "workflows"
        shutil.copytree(EXAMPLE, self.workflows / "supplier-terms")
        # These tests are about the records; hand-offs have their own A, B and C workflows below. The example
        # names supplier-setup in next, which isn't copied here, so its copy hands nothing on. Only that line
        # goes, so the copy is otherwise byte for byte the example.
        path = self.workflows / "supplier-terms" / "workflow.json"
        text = path.read_text(encoding="utf-8")
        path.write_text(re.sub(r'^  "next": \[[^\]\n]*\],\n', "", text, flags=re.M), encoding="utf-8")
        self.assertNotIn("next", json.loads(path.read_text(encoding="utf-8")))
        self.records = self.tmp / "records"

    def run_it(self, *args, env=None):
        environ = {k: v for k, v in os.environ.items()
                   if not k.startswith(("SANVIO_", "HARNESS_")) or k == stand_ins.GH_STANDIN}  # the test's gh
        environ.update(env or {})
        environ["PYTHONDONTWRITEBYTECODE"] = "1"
        return subprocess.run([sys.executable, str(self.script)] + list(args) + ["--dir", str(self.workflows),
                                                                                  "--records", str(self.records)],
                              cwd=str(ROOT), env=environ, capture_output=True, text=True, timeout=60, encoding="utf-8")

    def lines(self, name="supplier-terms"):
        path = self.records / (name + ".jsonl")
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def record(self, *extra, mode="chat", gate="pass", approved="yes", env=None):
        return self.run_it("record", "supplier-terms", "--mode", mode, "--gate", gate, "--approved", approved,
                           *extra, env=env)

    def corrected(self, tag, times, confirmed=True, name="supplier-terms"):
        for _ in range(times):
            extra = ["--changed", "--summary", "Fixed the " + tag, "--tag", tag] + (["--confirmed"] if confirmed
                                                                                  else [])
            done = self.run_it("record", name, "--mode", "chat", "--gate", "pass", "--approved", "yes", *extra)
            self.assertEqual(done.returncode, 0, done.stderr)

    def patterns(self, name="supplier-terms"):
        done = self.run_it("patterns", name, "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def restricted(self):
        path = self.workflows / "supplier-terms" / "workflow.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["restricted_data"] = "customer contracts"
        path.write_text(json.dumps(manifest), encoding="utf-8")


class Record(Runs):
    """T001: one record of each run, in each mode (REQ-001, AC-001)."""

    def test_record_writes_one_line_with_every_field_in_each_mode(self):
        for mode, approved in (("chat", "yes"), ("loop", "waiting"), ("schedule", "waiting")):
            done = self.record("--finding", "blocks", "--finding", "nit", "--finding", "nit", mode=mode,
                               gate="fail", approved=approved)
            self.assertEqual(done.returncode, 0, done.stderr)
        lines = self.lines()
        self.assertEqual([line["mode"] for line in lines], ["chat", "loop", "schedule"])
        for line in lines:
            self.assertEqual(set(line), {"v", "run", "date", "mode", "gate", "findings", "approved", "changed",
                                         "summary", "tag", "confirmed", "pr"})
            self.assertEqual(line["v"], 1)
            self.assertTrue(line["run"].startswith("supplier-terms-"))
            self.assertEqual(line["date"], date.today().isoformat())
            self.assertEqual((line["gate"], line["findings"]), ("fail", {"blocks": 1, "nit": 2}))
            self.assertEqual((line["changed"], line["summary"], line["tag"], line["confirmed"]),
                             (False, None, None, False))
        self.assertEqual(len({line["run"] for line in lines}), 3)

    def test_record_writes_nothing_for_a_workflow_that_isnt_there_or_a_bad_value(self):
        for args in (("record", "no-such", "--mode", "chat", "--gate", "pass", "--approved", "yes"),
                     ("record", "supplier-terms", "--mode", "email", "--gate", "pass", "--approved", "yes"),
                     ("record", "supplier-terms", "--mode", "chat", "--gate", "maybe", "--approved", "yes"),
                     ("record", "supplier-terms", "--mode", "chat", "--gate", "pass", "--approved", "yes",
                      "--finding", "Not A Kind!")):
            done = self.run_it(*args)
            self.assertEqual(done.returncode, 1, args)
            self.assertTrue(done.stderr.strip(), args)
        self.assertEqual(self.lines(), [])

    def test_record_writes_a_pull_request_link_for_a_loop_run(self):
        url = "https://github.com/example/factory/pull/12"
        self.assertEqual(self.record("--pr", url, mode="loop", approved="waiting").returncode, 0)
        self.assertEqual(self.lines()[0]["pr"], url)



class Summary(Runs):
    """T002: a confirmed summary and tag of what the person changed, never the draft's or the approved text, and
    only the tag for a workflow with restricted data (REQ-002, PRIV-002, AC-008)."""

    def test_summary_and_tag_are_kept_when_the_person_confirmed_them(self):
        done = self.record("--changed", "--summary", "Moved the payment terms above the signature block",
                           "--tag", "payment terms placement", "--confirmed")
        self.assertEqual(done.returncode, 0, done.stderr)
        line = self.lines()[0]
        self.assertEqual((line["changed"], line["summary"], line["tag"], line["confirmed"]),
                         (True, "Moved the payment terms above the signature block", "payment terms placement",
                          True))

    def test_summary_text_from_the_draft_or_the_approved_copy_never_reaches_a_record(self):
        marker = "DRAFT-TEXT-MARKER-7731"
        out = self.workflows / "supplier-terms" / "out"
        out.mkdir(exist_ok=True)
        (out / "draft.md").write_text("Terms review. " + marker + "\n", encoding="utf-8")
        (out / "approved.md").write_text("Terms review, approved. " + marker + "\n", encoding="utf-8")
        inbox = self.workflows / "supplier-terms" / "inbox"
        inbox.mkdir(exist_ok=True)
        (inbox / "agreement.md").write_text("Agreement. " + marker + "\n", encoding="utf-8")
        for folder in (out, inbox):  # a script that read the draft or an input would fail here
            folder.chmod(0)
            self.addCleanup(folder.chmod, 0o755)
        done = self.record("--changed", "--summary", "Reworded the delivery clause", "--tag", "delivery clause",
                           "--confirmed")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn(marker, (self.records / "supplier-terms.jsonl").read_text(encoding="utf-8"))

    def test_summary_is_refused_when_long_on_several_lines_or_with_no_change(self):
        for extra in (("--changed", "--summary", "x" * 201, "--tag", "long", "--confirmed"),
                      ("--changed", "--summary", "one\ntwo", "--tag", "lines", "--confirmed"),
                      ("--summary", "Reworded it", "--tag", "wording", "--confirmed"),
                      ("--changed", "--summary", "Reworded it", "--confirmed"),
                      ("--changed", "--summary", "Reworded it", "--tag", "Bad/Tag!", "--confirmed")):
            done = self.record(*extra)
            self.assertEqual(done.returncode, 1, extra)
            self.assertTrue(done.stderr.strip(), extra)
        self.assertEqual(self.lines(), [])

    def test_summary_of_a_restricted_workflow_is_only_its_tag(self):
        self.restricted()
        refused = self.record("--changed", "--summary", "Changed the total for the Acme order", "--tag",
                              "order total", "--confirmed")
        self.assertEqual(refused.returncode, 1)
        self.assertIn("restricted_data", refused.stderr)
        done = self.record("--changed", "--summary", "order total", "--tag", "order total", "--confirmed")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.lines()[0]["summary"], "order total")



class Unconfirmed(Runs):
    """T003: a change the person didn't confirm is recorded as changed, with no summary or tag (REQ-012)."""

    def test_unconfirmed_change_keeps_only_that_the_draft_changed(self):
        done = self.record("--changed", "--summary", "Reworded the delivery clause", "--tag", "delivery clause")
        self.assertEqual(done.returncode, 0, done.stderr)
        line = self.lines()[0]
        self.assertEqual((line["changed"], line["summary"], line["tag"], line["confirmed"]),
                         (True, None, None, False))

    def test_unconfirmed_change_needs_no_summary_at_all(self):
        done = self.record("--changed")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.lines()[0]["changed"], True)



class Approve(Runs):
    """T004: a loop or schedule run is recorded as waiting, and a later chat settles it (REQ-013, AC-009)."""

    def approve(self, run, *extra):
        return self.run_it("approve", "supplier-terms", run, *extra)

    def test_approve_waiting_is_the_only_start_for_a_loop_or_schedule_run(self):
        for mode in ("loop", "schedule"):
            for approved in ("yes", "no"):
                done = self.record(mode=mode, approved=approved)
                self.assertEqual(done.returncode, 1, (mode, approved))
                self.assertIn("waiting", done.stderr)
        self.assertEqual(self.lines(), [])

    def test_approve_settles_a_waiting_run_with_the_persons_answer_and_summary(self):
        self.record(mode="schedule", approved="waiting")
        self.record(mode="loop", approved="waiting")
        first, second = (line["run"] for line in self.lines())
        done = self.approve(first, "--approved", "yes", "--changed", "--summary", "Added the late-fee rate",
                            "--tag", "late fee", "--confirmed")
        self.assertEqual(done.returncode, 0, done.stderr)
        lines = self.lines()
        self.assertEqual((lines[0]["approved"], lines[0]["summary"], lines[0]["tag"], lines[0]["confirmed"]),
                         ("yes", "Added the late-fee rate", "late fee", True))
        self.assertEqual((lines[1]["run"], lines[1]["approved"]), (second, "waiting"))
        self.assertEqual(lines[0]["date"], date.today().isoformat())

    def test_approve_refuses_a_run_that_isnt_there_or_is_already_settled(self):
        self.record(mode="chat", approved="yes")
        settled = self.lines()[0]["run"]
        for run, why in (("supplier-terms-19990101T000000000000", "no run"), (settled, "isn't waiting")):
            done = self.approve(run, "--approved", "yes")
            self.assertEqual(done.returncode, 1, run)
            self.assertIn(why, done.stderr)
        self.assertEqual(self.lines()[0]["approved"], "yes")

    def test_approve_refuses_a_loop_run_whose_merge_is_its_approval(self):
        self.record("--pr", "https://github.com/example/factory/pull/1", mode="loop", approved="waiting")
        run = self.lines()[0]["run"]
        done = self.approve(run, "--approved", "yes")
        self.assertEqual(done.returncode, 1)
        self.assertIn("loop run", done.stderr)
        self.assertIn("settle", done.stderr)
        self.assertEqual(self.lines()[0]["approved"], "waiting")

    def test_approve_holds_a_restricted_workflows_summary_to_its_tag(self):
        self.record(mode="schedule", approved="waiting")
        self.restricted()
        run = self.lines()[0]["run"]
        done = self.approve(run, "--approved", "yes", "--changed", "--summary", "Fixed the Acme total", "--tag",
                            "order total", "--confirmed")
        self.assertEqual(done.returncode, 1)
        self.assertEqual(self.lines()[0]["approved"], "waiting")



class RunIds(Runs):
    """record --run keeps the id workflows.py invoke gave the run, once the run's call-log line is there. The
    gateway runs from a copied scripts/, so this repo's own loop.json hooks never take part."""

    def setUp(self):
        super().setUp()
        self.calls = self.tmp / "calls"
        self.env = {"SANVIO_GATEWAY_CALLS": str(self.calls)}
        (self.tmp / "scripts").mkdir()
        for name in ("workflows.py", "gateway.py", "hooks.py"):
            shutil.copyfile(str(ROOT / "scripts" / name), str(self.tmp / "scripts" / name))

    def gateway(self, *args):
        environ = {k: v for k, v in os.environ.items() if not k.startswith("SANVIO_")}
        environ.update(self.env, PYTHONDONTWRITEBYTECODE="1")
        done = subprocess.run([sys.executable, str(self.tmp / "scripts" / "workflows.py")] + list(args),
                              cwd=str(self.tmp), env=environ, capture_output=True, text=True, timeout=60,
                              encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def opened(self):
        return self.gateway("invoke", "supplier-terms", "--as", "chat", "--dir", str(self.workflows)).split()[1]

    def old_record(self):
        """A record past the 90 days, which any record that goes through prunes, and the file's bytes."""
        self.records.mkdir(exist_ok=True)
        path = self.records / "supplier-terms.jsonl"
        day = (date.today() - timedelta(days=120)).isoformat()
        with open(path, "a", encoding="utf-8") as out:
            out.write(json.dumps({"v": 1, "run": "supplier-terms-old", "date": day}) + "\n")
        return path, path.read_bytes()

    def refused(self, done, *words):
        self.assertEqual((done.returncode, done.stdout, len(done.stderr.splitlines())), (1, "", 1), done.stderr)
        for word in words:
            self.assertIn(word, done.stderr)

    def test_run_id_from_invoke_is_the_records_once_finish_has_logged_it(self):
        for outcome in ("done", "failed"):
            run = self.opened()
            path, before = self.old_record()
            self.refused(self.record("--run", run, env=self.env), "workflows.py finish " + run)
            self.assertEqual(path.read_bytes(), before)
            self.gateway("finish", run, "--outcome", outcome)
            log = (self.calls / "supplier-terms.jsonl").read_bytes()
            done = self.record("--run", run, env=self.env)
            self.assertEqual((done.returncode, done.stdout), (0, "Recorded {}.\n".format(run)), done.stderr)
            self.assertEqual(self.lines()[-1]["run"], run)
            self.assertEqual((self.calls / "supplier-terms.jsonl").read_bytes(), log)
        self.assertEqual(len(self.lines()), 2)

    def test_run_id_already_recorded_is_refused_and_writes_nothing(self):
        run = self.opened()
        self.gateway("finish", run)
        self.assertEqual(self.record("--run", run, env=self.env).returncode, 0)
        path, before = self.old_record()
        self.refused(self.record("--run", run, env=self.env), "already has a record of run " + run)
        self.assertEqual(path.read_bytes(), before)

    def test_a_run_is_recorded_only_as_it_was_opened(self):
        run = self.opened()
        self.gateway("finish", run)
        self.refused(self.record("--run", run, mode="schedule", approved="waiting", env=self.env),
                     "was opened as chat, so it's recorded with --mode chat, not schedule")
        self.assertEqual(self.lines(), [])

    def test_a_session_nobody_watches_records_no_answer(self):
        for env in ({"SANVIO_UNATTENDED": "1"}, {"SANVIO_WORKFLOW_RUN": "supplier-terms-1"}):
            for args in (["record", "supplier-terms", "--mode", "chat", "--gate", "pass", "--approved", "yes"],
                         ["record", "supplier-terms", "--mode", "chat", "--gate", "pass", "--approved", "no"],
                         ["approve", "supplier-terms", "supplier-terms-1", "--approved", "yes"]):
                with self.subTest(env=env, args=args):
                    self.refused(self.run_it(*args, env=env), "can't record a person's answer")
        self.assertFalse(self.records.exists())
        # A folder of its own choosing would have its old lines dropped, as any record does.
        self.refused(self.record(mode="loop", approved="waiting", env={"SANVIO_UNATTENDED": "1"}),
                     "takes no --dir or --records")

    def test_the_agent_due_starts_records_its_own_run_and_nothing_else(self):
        shutil.rmtree(str(self.tmp / "scripts"))  # the three setUp copied: this needs them all
        self.a_factory_of_its_own()
        path = self.workflows / "supplier-terms" / "workflow.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps(dict(manifest, runs=["chat", "schedule"], restricted_data="none")), encoding="utf-8")
        run = self.gateway("invoke", "supplier-terms", "--as", "schedule", "--request", "one").split()[1]
        self.gateway("finish", run)
        kept = self.tmp / "local-data" / "workflow-runs" / "supplier-terms.jsonl"
        env = dict(self.env, SANVIO_WORKFLOW_RUN=run)

        def go(*args):
            environ = {k: v for k, v in os.environ.items() if not k.startswith(("SANVIO_", "HARNESS_"))}
            return subprocess.run([sys.executable, "-B", str(self.script)] + list(args), cwd=str(self.tmp),
                                  env=dict(environ, **env), capture_output=True, text=True, timeout=60, encoding="utf-8")
        log = (self.calls / "supplier-terms.jsonl").read_bytes()
        own = ["record", "supplier-terms", "--mode", "schedule", "--gate", "pass", "--approved", "waiting"]
        for args, says in ((own, "records only itself"), (own + ["--run", run + "0"], "records only itself"),
                           (own[:3] + ["chat"] + own[4:] + ["--run", run], "records only itself"),
                           (own + ["--run", run, "--output", "a.md"], "no --output, --changed or --pr"),
                           (own + ["--run", run, "--changed"], "no --output, --changed or --pr"),
                           (own + ["--run", run, "--pr", "https://github.com/a/b/pull/1"], "no --output, --changed or --pr"),
                           (own + ["--run", run, "--records", str(self.calls)], "takes no --dir or --records"),
                           (own + ["--run", run, "--dir", str(self.workflows)[:-1]], "takes no --dir or --records"),
                           (["prune"], "only record itself, not prune"),
                           (["settle", "supplier-terms"], "only record itself, not settle"),
                           (["hold", "supplier-terms", "tag", "--worktree", "w"], "only record itself, not hold")):
            with self.subTest(args=args):
                self.refused(go(*args), says)
        self.assertFalse(kept.exists())
        self.assertEqual((self.calls / "supplier-terms.jsonl").read_bytes(), log)
        env.update(SANVIO_WORKFLOW_RUN="", SANVIO_UNATTENDED="1")  # as the loop's agent has it, or a cron job's
        self.assertEqual(go(*(own[:3] + ["loop"] + own[4:])).returncode, 0)
        env.update(SANVIO_WORKFLOW_RUN=run)
        kept.unlink()
        done = go(*(own + ["--run", run]))
        self.assertEqual((done.returncode, done.stdout), (0, "Recorded {}.\n".format(run)), done.stderr)
        self.assertEqual(json.loads(kept.read_text(encoding="utf-8"))["approved"], "waiting")

    def test_run_id_only_in_another_workflows_call_log_is_refused(self):
        run = "supplier-terms-20261225T090000000000"
        self.calls.mkdir()
        (self.calls / "supplier-setup.jsonl").write_text(json.dumps({"run": run}) + "\n", encoding="utf-8")
        self.refused(self.record("--run", run, env=self.env), "workflows.py finish " + run)
        self.assertFalse(self.records.exists())

    def test_run_id_thats_empty_or_on_two_lines_is_refused_in_one(self):
        self.gateway("finish", self.opened())
        for run in ("", "supplier-terms-1\nsupplier-terms-2"):
            with self.subTest(run=run):
                self.refused(self.record("--run", run, env=self.env), "workflows.py finish")
        self.assertEqual(self.lines(), [])

    def test_run_ids_are_looked_up_where_the_gateway_logs_its_calls(self):
        code = "import sys; sys.path.insert(0, sys.argv[1]); import gateway, workflow_runs; " \
               "print(gateway.CALLS == workflow_runs.CALLS, workflow_runs.CALLS)"
        clean = {k: v for k, v in os.environ.items() if not k.startswith("SANVIO_")}
        for env, folder in ((clean, ROOT / ".loop" / "calls"), (dict(clean, **self.env), self.calls)):
            done = subprocess.run([sys.executable, "-B", "-c", code, str(ROOT / "scripts")], env=env,
                                  capture_output=True, text=True, timeout=60, encoding="utf-8")
            self.assertEqual(done.stdout.strip(), "True {}".format(folder), done.stderr)


class Prune(Runs):
    """T005: records go after keep_days(), 90 by default, and none while SANVIO_HOLD is on (PRIV-001)."""

    def seed(self, name, *ages):
        self.records.mkdir(parents=True, exist_ok=True)
        with open(self.records / (name + ".jsonl"), "w", encoding="utf-8") as out:
            for age in ages:
                day = (date.today() - timedelta(days=age)).isoformat()
                out.write(json.dumps({"v": 1, "run": "{}-{}".format(name, age), "date": day}) + "\n")

    def ages(self, name="supplier-terms"):
        return [int(line["run"].rsplit("-", 1)[1]) for line in self.lines(name) if "-" in line["run"]
                and line["run"].rsplit("-", 1)[1].isdigit()]

    def test_prune_drops_records_older_than_90_days_when_a_run_is_recorded(self):
        self.seed("supplier-terms", 120, 91, 90, 5)
        self.assertEqual(self.record().returncode, 0)
        self.assertEqual(self.ages(), [90, 5])
        self.assertEqual(len(self.lines()), 3)

    def test_prune_reads_sanvio_keep_days(self):
        self.seed("supplier-terms", 30, 5)
        self.assertEqual(self.record(env={"SANVIO_KEEP_DAYS": "10"}).returncode, 0)
        self.assertEqual(self.ages(), [5])

    def test_prune_removes_nothing_under_sanvio_hold(self):
        self.seed("supplier-terms", 400, 5)
        self.assertEqual(self.record(env={"SANVIO_HOLD": "on"}).returncode, 0)
        self.assertEqual(self.ages(), [400, 5])

    def test_prune_command_prunes_every_workflows_records(self):
        self.seed("supplier-terms", 200, 1)
        self.seed("event-contacts", 200, 2)
        done = self.run_it("prune")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.ages("supplier-terms"), [1])
        self.assertEqual(self.ages("event-contacts"), [2])



class Skill(unittest.TestCase):
    """T006: run-workflow asks for approval and a confirmed summary in the chat, then records the run (REQ-001,
    REQ-013)."""

    def step(self):
        text = (ROOT / "skills" / "run-workflow" / "SKILL.md").read_text(encoding="utf-8")
        start = text.index("7. **Record the run.**")
        return text[start:text.index("\n## ", start)]

    def test_skill_records_the_run_after_asking_in_the_chat(self):
        step = self.step()
        for needed in ("python3 scripts/workflow_runs.py record <name> --mode <mode>", "--approved waiting",
                       "python3 scripts/workflow_runs.py approve", "python3 scripts/workflow_runs.py waiting",
                       "--changed", "--summary", "--tag", "--confirmed", "in the chat", "the person `approves` names",
                       "`MERGED` is a yes"):
            self.assertIn(needed, step)

    def test_skill_records_the_run_even_when_the_gate_fails_twice(self):
        text = (ROOT / "skills" / "run-workflow" / "SKILL.md").read_text(encoding="utf-8")
        step4 = text[text.index("4. **Fix once.**"):text.index("5. **Have the reviewer")]
        self.assertIn("record the run as step 7 says", step4)
        self.assertIn("--gate fail", step4)
        self.assertIn("the run's one record", text[text.index("## Rules"):])

    def test_skill_records_the_run_without_the_drafts_text(self):
        step = self.step()
        self.assertIn("never the draft's text", step)
        self.assertIn("restricted_data", step)



GH_ISSUE = """#!/usr/bin/env python3
import json, os, sys
folder = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(folder, "gh.log"), "a") as log:
    log.write(json.dumps(sys.argv[1:]) + "\\n")
if os.path.exists(os.path.join(folder, "fail")):
    sys.stderr.write("could not create the issue:\\nHTTP 401: Bad credentials\\n")
    sys.exit(1)
if os.path.exists(os.path.join(folder, "nolink")):
    print("Creating issue in example/factory")
    sys.exit(0)
if sys.argv[1:3] == ["issue", "create"]:
    print("https://github.com/example/factory/issues/5")
else:
    sys.exit(1)
"""
CONTENT = b"Terms review for Acme Foods: net 30, approved by Tom.\n"  # what no record may hold
ISSUE = "https://github.com/example/factory/issues/5"


class PassOn(Runs):
    """SPEC-017 T009 to T012: an approved run of A, whose next is B and C, copies its approved output into B's
    and C's inputs, records it in all three files and says what starts next; D, beside them and not in next, is
    never touched. Every refusal leaves every workflow's folder and every record byte for byte as it was."""

    def setUp(self):
        super().setUp()
        self.workflow("A", next=["B", "C"])
        for name in ("B", "C", "D"):
            self.workflow(name)
        (self.workflows / "A" / "out" / "review.md").write_bytes(CONTENT)
        (self.workflows / "D" / "out" / "review.md").write_bytes(CONTENT)
        self.bin = self.tmp / "bin"
        stand_ins.install(self.bin, "gh", GH_ISSUE, test=self)

    def workflow(self, name, **keys):
        manifest = {"name": name, "runs": ["chat"], "inputs": "inbox/", "output": "out/", "restricted_data": "none"}
        manifest.update(keys)
        folder = self.workflows / name
        for sub in ("inbox", "out"):
            (folder / sub).mkdir(parents=True, exist_ok=True)
        (folder / "workflow.json").write_text(json.dumps(manifest), encoding="utf-8")

    def change(self, name, **keys):
        path = self.workflows / name / "workflow.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest.update(keys)
        manifest = {k: v for k, v in manifest.items() if v is not None}
        path.write_text(json.dumps(manifest), encoding="utf-8")

    def snapshot(self):
        """Every file and link under the workflows and the records, by path: its bytes, or where a link points."""
        found = {}
        for top in (self.workflows, self.records):
            for folder, dirs, files in os.walk(str(top), followlinks=False):
                for entry in dirs + files:
                    path = Path(folder) / entry
                    key = path.relative_to(self.tmp).as_posix()
                    if path.is_symlink():
                        found[key] = "link to " + os.readlink(str(path))
                    elif path.is_file():
                        found[key] = path.read_bytes()
                    else:
                        found[key] = "folder"
        return found

    def pass_on(self, *extra, approved="yes", name="A", mode="chat"):
        return self.run_it("record", name, "--mode", mode, "--gate", "pass", "--approved", approved, *extra)

    def approve(self, run, *extra, name="A"):
        return self.run_it("approve", name, run, *extra)

    def refused(self, done, *words):
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertEqual(len(done.stderr.strip().splitlines()), 1, done.stderr)
        for word in words:
            self.assertIn(word, done.stderr)

    def inbox(self, name):
        return sorted(p.name for p in (self.workflows / name / "inbox").iterdir())

    def runs(self, name="A"):
        return [line for line in self.lines(name) if "kind" not in line]

    def handoffs(self, name):
        return [line for line in self.lines(name) if line.get("kind") == "handoff"]

    def said(self, done):
        return [line.split("\t") for line in done.stdout.splitlines() if line.startswith("handoff\t")]

    def gh_calls(self):
        path = self.bin / "gh.log"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def link(self, target, at):
        try:
            os.symlink(str(target), str(at))
        except (OSError, NotImplementedError) as err:
            self.skipTest("this machine can't make a symbolic link: {}".format(err))

    # --output (T009)

    def test_output_is_needed_for_a_yes_when_next_names_workflows(self):
        before = self.snapshot()
        self.refused(self.pass_on(), "--output", "B, C")
        self.assertEqual(self.snapshot(), before)

    def test_output_is_refused_for_a_workflow_with_no_next(self):
        before = self.snapshot()
        self.refused(self.pass_on("--output", "review.md", name="D"), "next")
        self.assertEqual(self.snapshot(), before)

    def test_output_is_refused_with_no_or_waiting(self):
        before = self.snapshot()
        for approved in ("no", "waiting"):
            self.refused(self.pass_on("--output", "review.md", approved=approved), "--approved yes")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.pass_on(approved="waiting").returncode, 0)
        run = self.runs()[0]["run"]
        before = self.snapshot()
        self.refused(self.approve(run, "--approved", "no", "--output", "review.md"), "--approved yes")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.runs()[0]["approved"], "waiting")

    def test_output_is_refused_when_it_leaves_the_output_folder_or_isnt_a_file(self):
        (self.workflows / "A" / "out" / "sub").mkdir()
        before = self.snapshot()
        for value in ("../workflow.json", "../../B/inbox/x.md", str(self.workflows / "A" / "workflow.json"),
                      "", "sub", "missing.md"):
            self.refused(self.pass_on("--output", value), "nothing handed off")
        self.assertEqual(self.snapshot(), before)

    def test_output_is_refused_through_a_symbolic_link(self):
        self.link(self.workflows / "A" / "workflow.json", self.workflows / "A" / "out" / "link.md")
        before = self.snapshot()
        self.refused(self.pass_on("--output", "link.md"), "symbolic link")
        self.assertEqual(self.snapshot(), before)
        elsewhere = self.tmp / "elsewhere"
        shutil.move(str(self.workflows / "A" / "out"), str(elsewhere))
        self.link(elsewhere, self.workflows / "A" / "out")
        before = self.snapshot()
        self.refused(self.pass_on("--output", "review.md"), "symbolic link")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual((elsewhere / "review.md").read_bytes(), CONTENT)

    def test_output_is_refused_for_a_next_that_isnt_a_list_and_a_no_is_still_recorded(self):
        self.change("A", next="B")
        before = self.snapshot()
        for extra in ((), ("--output", "review.md")):
            self.refused(self.pass_on(*extra), "isn't a list")
        self.assertEqual(self.snapshot(), before)
        done = self.pass_on(approved="no")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([line["approved"] for line in self.runs()], ["no"])
        self.assertEqual((self.inbox("B"), self.inbox("C"), self.handoffs("A")), ([], [], []))

    def test_output_is_refused_for_a_file_name_the_copy_cant_take(self):
        bad = ("terms;review.md", ".review.md", "x" * 121)
        for name in bad:
            (self.workflows / "A" / "out" / name).write_bytes(CONTENT)
        before = self.snapshot()
        for name in bad:
            self.refused(self.pass_on("--output", name), "file name")
        self.assertEqual(self.snapshot(), before)
        longest = "y" * 120
        (self.workflows / "A" / "out" / longest).write_bytes(CONTENT)
        done = self.pass_on("--output", longest)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.inbox("B"), ["from-A-{}-{}".format(self.runs()[0]["run"], longest)])

    # The copy and its records (T010)

    def test_handoff_copies_the_approved_file_into_each_next_workflows_inputs(self):
        done = self.pass_on("--output", "review.md")
        self.assertEqual(done.returncode, 0, done.stderr)
        run = self.runs()[0]["run"]
        name = "from-A-{}-review.md".format(run)
        for receiver in ("B", "C"):
            self.assertEqual(self.inbox(receiver), [name])
            self.assertEqual((self.workflows / receiver / "inbox" / name).read_bytes(), CONTENT)
        self.assertEqual(self.inbox("D"), [])
        self.assertFalse((self.records / "D.jsonl").exists())
        self.assertEqual((self.workflows / "A" / "out" / "review.md").read_bytes(), CONTENT)
        self.assertEqual(self.runs()[0]["approved"], "yes")
        sent = self.handoffs("A")
        self.assertEqual([line["to"] for line in sent], ["B", "C"])
        for receiver in ("B", "C"):
            got = self.handoffs(receiver)
            self.assertEqual(len(got), 1)
            self.assertEqual(self.runs(receiver), [])
            self.assertIn(got[0], sent)
        digest = hashlib.sha256(CONTENT).hexdigest()
        for line in sent:
            self.assertEqual(set(line), {"v", "kind", "date", "from", "to", "run", "path", "sha256"})
            self.assertEqual((line["from"], line["run"], line["sha256"]), ("A", run, digest))
            self.assertTrue(line["path"].endswith("{}/inbox/{}".format(line["to"], name)), line["path"])
        for name in ("A", "B", "C"):
            text = (self.records / (name + ".jsonl")).read_text(encoding="utf-8")
            self.assertNotIn("Acme", text)

    def test_handoff_of_a_run_with_an_id_of_its_own_names_the_copies_by_it(self):
        run, calls = "A-20261225T090000000000", self.tmp / "calls"

        def record():
            return self.run_it("record", "A", "--mode", "chat", "--gate", "pass", "--approved", "yes", "--run", run,
                               "--output", "review.md", env={"SANVIO_GATEWAY_CALLS": str(calls)})
        before = self.snapshot()
        self.refused(record(), "workflows.py finish " + run)
        self.assertEqual(self.snapshot(), before)
        calls.mkdir()
        (calls / "A.jsonl").write_text(json.dumps({"run": run, "outcome": "done"}) + "\n", encoding="utf-8")
        done = record()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([line["run"] for line in self.runs() + self.handoffs("A")], [run] * 3)
        for receiver in ("B", "C"):
            self.assertEqual(self.inbox(receiver), ["from-A-{}-review.md".format(run)])
        before = self.snapshot()
        self.refused(record(), "already has a record of run " + run)
        self.assertEqual(self.snapshot(), before)

    def test_handoff_waits_for_the_approval_and_then_copies(self):
        self.assertEqual(self.pass_on(approved="waiting").returncode, 0)
        run = self.runs()[0]["run"]
        self.assertEqual((self.inbox("B"), self.inbox("C"), self.handoffs("A")), ([], [], []))
        done = self.approve(run, "--approved", "yes", "--output", "review.md")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.inbox("B"), ["from-A-{}-review.md".format(run)])
        self.assertEqual(self.inbox("C"), ["from-A-{}-review.md".format(run)])
        self.assertEqual(self.runs()[0]["approved"], "yes")

    def test_handoff_to_a_workflow_without_the_senders_restricted_data_copies_nothing(self):
        self.change("A", restricted_data="customer contracts")
        self.change("B", restricted_data="customer contracts")
        before = self.snapshot()
        self.refused(self.pass_on("--output", "review.md"), "C", "customer contracts")
        self.assertEqual(self.snapshot(), before)  # B passed its check, and still got nothing

    def test_handoff_refused_on_approve_leaves_the_run_waiting_to_approve_again(self):
        self.change("A", restricted_data="customer contracts")
        self.change("B", restricted_data="customer contracts")
        self.assertEqual(self.pass_on(approved="waiting").returncode, 0)
        run = self.runs()[0]["run"]
        before = self.snapshot()
        self.refused(self.approve(run, "--approved", "yes", "--output", "review.md"), "C")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.runs()[0]["approved"], "waiting")
        self.change("C", restricted_data="customer contracts, payroll")
        done = self.approve(run, "--approved", "yes", "--output", "review.md")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(len(self.inbox("C")), 1)

    def test_handoff_refuses_a_sender_that_doesnt_say_what_it_holds(self):
        self.change("A", restricted_data=None)
        before = self.snapshot()
        self.refused(self.pass_on("--output", "review.md"), "restricted_data")
        self.assertEqual(self.snapshot(), before)

    def test_handoff_refuses_an_inputs_folder_that_is_missing_or_a_link(self):
        shutil.rmtree(str(self.workflows / "C" / "inbox"))
        before = self.snapshot()
        self.refused(self.pass_on("--output", "review.md"), "C")
        self.assertEqual(self.snapshot(), before)
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        self.link(elsewhere, self.workflows / "C" / "inbox")
        before = self.snapshot()
        self.refused(self.pass_on("--output", "review.md"), "symbolic link")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(list(elsewhere.iterdir()), [])
        self.change("C", inputs="../B/inbox/")
        before = self.snapshot()
        self.refused(self.pass_on("--output", "review.md"), "C's inputs folder")
        self.assertEqual(self.snapshot(), before)

    def test_handoff_refuses_a_receiver_that_is_missing_or_retired(self):
        for keys in ({"next": ["B", "E"]}, {"next": ["B", "C"]}):
            self.change("A", **keys)
            if keys["next"][1] == "C":
                self.change("C", status="retired")
            before = self.snapshot()
            self.refused(self.pass_on("--output", "review.md"), keys["next"][1])
            self.assertEqual(self.snapshot(), before)

    def test_handoff_refuses_a_run_id_that_isnt_one(self):
        before = self.snapshot()
        for run in ("A-../../D/inbox/x", "B-20261219T000000000000", "A-20261219T000000000000\n"):
            self.refused(self.approve(run, "--approved", "yes", "--output", "review.md"), "nothing handed off")
        self.assertEqual(self.snapshot(), before)

    def test_handoff_refuses_a_workflow_that_names_itself_in_next(self):
        self.change("A", next=["B", "A"])
        before = self.snapshot()
        self.refused(self.pass_on("--output", "review.md"), "names itself")
        self.assertEqual(self.snapshot(), before)  # B passed its check, and still got nothing

    def test_handoff_refuses_a_copy_that_is_already_there(self):
        self.assertEqual(self.pass_on(approved="waiting").returncode, 0)
        run = self.runs()[0]["run"]
        there = self.workflows / "C" / "inbox" / "from-A-{}-review.md".format(run)
        there.write_bytes(b"an earlier copy\n")
        before = self.snapshot()
        self.refused(self.approve(run, "--approved", "yes", "--output", "review.md"), "already there")
        self.assertEqual(self.snapshot(), before)  # C's file kept, and B, checked first, got nothing
        self.assertEqual(self.runs()[0]["approved"], "waiting")
        there.unlink()
        self.link(self.tmp / "nowhere", there)  # a link to nothing is there too
        before = self.snapshot()
        self.refused(self.approve(run, "--approved", "yes", "--output", "review.md"), "already there")
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.tmp / "nowhere").exists())
        self.assertEqual(self.runs()[0]["approved"], "waiting")

    def test_handoff_never_writes_over_a_copy_put_there_after_the_check(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import workflow_runs
        manifest = json.loads((self.workflows / "A" / "workflow.json").read_text(encoding="utf-8"))
        run = "A-20261219T000000000000"
        source = self.workflows / "A" / "out" / "review.md"
        planned = workflow_runs.check_handoff(str(self.workflows), "A", manifest, run, source)
        self.assertEqual([receiver for receiver, _, _ in planned], ["B", "C"])
        late = self.workflows / "C" / "inbox" / "from-A-{}-review.md".format(run)
        late.write_bytes(b"put there after the check\n")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            failed = workflow_runs.hand_off(str(self.records), "A", run, source, planned)
        self.assertEqual(failed, 1)
        self.assertEqual(late.read_bytes(), b"put there after the check\n")
        self.assertEqual(len(err.getvalue().strip().splitlines()), 1, err.getvalue())
        self.assertTrue(err.getvalue().startswith("C: nothing handed off"), err.getvalue())
        self.assertEqual([line["to"] for line in self.handoffs("A")], ["B"])
        self.assertEqual(self.handoffs("C"), [])
        self.assertEqual((self.workflows / "B" / "inbox" / late.name).read_bytes(), CONTENT)
        self.assertEqual([line.split("\t")[:3] for line in out.getvalue().splitlines()], [["handoff", "B", "ask"]])
        self.assertEqual(source.read_bytes(), CONTENT)

    def test_handoff_lines_are_not_runs(self):
        self.assertEqual(self.pass_on("--output", "review.md").returncode, 0)
        run = self.runs()[0]["run"]
        for name, count in (("A", 1), ("B", 0)):
            self.assertEqual(self.run_it("waiting", name).stdout, "")
            done = self.run_it("patterns", name, "--json")
            self.assertEqual(json.loads(done.stdout)["runs"], count, done.stderr)
        self.refused(self.approve(run, "--approved", "yes", name="B"), "no run")
        self.refused(self.approve(run, "--approved", "no"), "isn't waiting")  # its run line, not a hand-off's

    # Nothing for a no or a waiting run (T011)

    def test_declined_run_copies_nothing_and_records_no_handoff(self):
        self.assertEqual(self.pass_on(approved="no").returncode, 0)
        self.assertEqual(self.pass_on(approved="waiting").returncode, 0)
        done = self.approve(self.runs()[1]["run"], "--approved", "no")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((self.inbox("B"), self.inbox("C")), ([], []))
        self.assertEqual(self.handoffs("A"), [])
        self.assertEqual([line["approved"] for line in self.runs()], ["no", "no"])
        self.assertFalse((self.records / "B.jsonl").exists())
        self.assertFalse((self.records / "C.jsonl").exists())
        self.assertEqual(self.said(done), [])

    def test_declined_or_waiting_loop_run_hands_nothing_off(self):
        self.change("A", runs=["chat", "loop"])
        url = "https://github.com/example/factory/pull/12"
        self.refused(self.pass_on("--pr", url, "--output", "review.md", approved="waiting", mode="loop"))
        done = self.pass_on("--pr", url, approved="waiting", mode="loop")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((self.inbox("B"), self.inbox("C"), self.handoffs("A")), ([], [], []))
        self.assertEqual(self.gh_calls(), [])

    # What starts next (T012)

    def test_starts_by_asking_in_chat_when_on_handoff_is_absent_or_ask(self):
        self.change("C", on_handoff="ask")
        done = self.pass_on("--output", "review.md")
        self.assertEqual(done.returncode, 0, done.stderr)
        said = self.said(done)
        self.assertEqual([line[:3] for line in said], [["handoff", "B", "ask"], ["handoff", "C", "ask"]])
        run = self.runs()[0]["run"]
        for line in said:
            self.assertTrue(line[3].endswith("{}/inbox/from-A-{}-review.md".format(line[1], run)), line)
        self.assertEqual(self.gh_calls(), [])

    def test_starts_at_once_in_chat_when_on_handoff_is_start(self):
        self.change("C", on_handoff="start")
        done = self.pass_on("--output", "review.md")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([line[:3] for line in self.said(done)], [["handoff", "B", "ask"], ["handoff", "C", "start"]])

    def test_starts_in_chat_when_a_receiver_lists_chat_and_loop(self):
        self.change("B", runs=["loop", "chat"], on_handoff="start")
        done = self.pass_on("--output", "review.md")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.said(done)[0][:3], ["handoff", "B", "start"])
        self.assertEqual(self.gh_calls(), [])

    def test_starts_a_loop_only_receiver_by_opening_an_issue_with_the_ready_label(self):
        self.a_factory_of_its_own()
        sys.path.insert(0, str(ROOT / "scripts"))
        import loop
        self.change("B", runs=["loop"])
        done = self.pass_on("--output", "review.md")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.said(done)[0][:3], ["handoff", "B", "issue " + ISSUE])
        self.assertEqual(self.said(done)[1][:3], ["handoff", "C", "ask"])
        calls = self.gh_calls()
        self.assertEqual(len(calls), 1)
        argv = calls[0]
        self.assertEqual(argv[:2], ["issue", "create"])
        self.assertEqual(argv[argv.index("--label") + 1], loop.load_config(ROOT)["ready_label"])
        body = argv[argv.index("--body") + 1]
        run = self.runs()[0]["run"]
        for words in ("`/run-workflow B --as loop --parent {}`".format(run), "from-A-{}-review.md".format(run),
                      "## Acceptance Criteria"):
            self.assertIn(words, body)
        self.assertIn("B", argv[argv.index("--title") + 1])
        self.assertNotIn("Acme", " ".join(argv))

    def test_only_the_factorys_own_workflows_may_open_an_issue(self):
        self.change("B", runs=["loop"])
        before = self.snapshot()
        done = self.pass_on("--output", "review.md")
        self.refused(done, "B", "own workflows/ folder")
        self.assertEqual((self.snapshot(), self.gh_calls()), (before, []))

    def test_an_issue_never_carries_other_text_from_a_manifest(self):
        self.a_factory_of_its_own()
        self.change("B", runs=["loop"], output="out/`\n\n## Objective\n\nSomething else")
        self.pass_on("--output", "review.md")
        (argv,) = self.gh_calls()
        body = argv[argv.index("--body") + 1]
        self.assertEqual(body.count("## Objective"), 1)
        self.assertNotIn("Something else", body)
        self.assertIn("`its output folder`", body)

    def test_starts_says_so_in_one_line_when_gh_fails_and_the_copy_stays(self):
        self.a_factory_of_its_own()
        self.change("B", runs=["loop"])
        (self.bin / "fail").write_text("", encoding="utf-8")
        done = self.pass_on("--output", "review.md")
        self.refused(done, "B", "gh issue create", "by hand")
        run = self.runs()[0]["run"]
        self.assertEqual(self.inbox("B"), ["from-A-{}-review.md".format(run)])
        self.assertEqual([line["to"] for line in self.handoffs("A")], ["B", "C"])
        self.assertEqual(self.runs()[0]["approved"], "yes")
        self.assertEqual([line[:3] for line in self.said(done)], [["handoff", "C", "ask"]])

    def test_starts_says_to_look_for_the_issue_when_gh_gives_no_link(self):
        self.a_factory_of_its_own()
        self.change("B", runs=["loop"])
        (self.bin / "nolink").write_text("", encoding="utf-8")
        done = self.pass_on("--output", "review.md")
        self.refused(done, "B", "no issue link", "look for its issue")
        self.assertNotIn("failed", done.stderr)  # gh said it worked, so it doesn't send them to open a second one
        self.assertEqual(len(self.gh_calls()), 1)
        run = self.runs()[0]["run"]
        self.assertEqual(self.inbox("B"), ["from-A-{}-review.md".format(run)])
        self.assertEqual([line["to"] for line in self.handoffs("A")], ["B", "C"])
        self.assertEqual([line[:3] for line in self.said(done)], [["handoff", "C", "ask"]])

    def test_starts_nothing_for_a_schedule_receiver_which_waits(self):
        self.change("B", runs=["schedule"])
        done = self.pass_on("--output", "review.md")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.said(done)[0][:3], ["handoff", "B", "waits"])
        self.assertEqual(self.gh_calls(), [])


class Retention(unittest.TestCase):
    """T007: the run records have a row in the retention table (PRIV-001)."""

    def test_retention_row_names_the_records_their_90_days_and_what_removes_them(self):
        text = (ROOT / "steering" / "data-and-tools.md").read_text(encoding="utf-8")
        table = text[text.index("## How long local records are kept"):]
        rows = [line for line in table.splitlines() if "local-data/workflow-runs/" in line]
        self.assertEqual(len(rows), 1, rows)
        self.assertIn("90 days", rows[0])
        self.assertIn("scripts/workflow_runs.py", rows[0])

    def test_retention_row_names_the_call_log_whose_name_it_holds_and_what_removes_it(self):
        text = (ROOT / "steering" / "data-and-tools.md").read_text(encoding="utf-8")
        rows = [line for line in text.splitlines() if line.startswith("|") and ".loop/calls/" in line]
        self.assertEqual(len(rows), 1, rows)
        for words in ("login name", "90 days", "SANVIO_KEEP_DAYS", "scripts/gateway.py"):
            self.assertIn(words, rows[0])



class Review(Runs):
    """What the review of phase 1 found missing: a refused approve writes nothing, the hold covers approve, a
    workflow with no restricted_data counts as restricted, waiting runs can be listed, and a session start
    prunes every workflow's records."""

    def seed_raw(self, *raws):
        self.records.mkdir(parents=True, exist_ok=True)
        (self.records / "supplier-terms.jsonl").write_text("".join(raw + "\n" for raw in raws), encoding="utf-8")

    def old_line(self):
        return json.dumps({"v": 1, "run": "supplier-terms-old", "date": (date.today() - timedelta(days=200))
                           .isoformat(), "approved": "yes"})

    def test_approve_refused_leaves_the_file_exactly_as_it_was(self):
        self.assertEqual(self.record(mode="schedule", approved="waiting").returncode, 0)
        waiting = (self.records / "supplier-terms.jsonl").read_text(encoding="utf-8").strip()
        self.seed_raw(self.old_line(), "not json at all", waiting)
        before = (self.records / "supplier-terms.jsonl").read_bytes()
        run = json.loads(waiting)["run"]
        for extra in (("supplier-terms-none", "--approved", "yes"), (run, "--approved", "maybe"),
                      (run, "--approved", "yes", "--changed", "--summary", "x" * 300, "--tag", "long",
                       "--confirmed")):
            done = self.run_it("approve", "supplier-terms", *extra)
            self.assertEqual(done.returncode, 1, extra)
            self.assertEqual((self.records / "supplier-terms.jsonl").read_bytes(), before, extra)

    def test_approve_under_sanvio_hold_keeps_every_other_line_as_it_was(self):
        self.assertEqual(self.record(mode="schedule", approved="waiting").returncode, 0)
        waiting = (self.records / "supplier-terms.jsonl").read_text(encoding="utf-8").strip()
        self.seed_raw(self.old_line(), "not json at all", waiting)
        done = self.run_it("approve", "supplier-terms", json.loads(waiting)["run"], "--approved", "yes",
                           env={"SANVIO_HOLD": "on"})
        self.assertEqual(done.returncode, 0, done.stderr)
        raws = (self.records / "supplier-terms.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(raws[:2], [self.old_line(), "not json at all"])
        self.assertEqual(json.loads(raws[2])["approved"], "yes")

    def test_approve_without_the_hold_drops_old_and_unreadable_lines(self):
        self.assertEqual(self.record(mode="schedule", approved="waiting").returncode, 0)
        waiting = (self.records / "supplier-terms.jsonl").read_text(encoding="utf-8").strip()
        self.seed_raw(self.old_line(), "not json at all", waiting)
        done = self.run_it("approve", "supplier-terms", json.loads(waiting)["run"], "--approved", "no")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([line["approved"] for line in self.lines()], ["no"])

    def test_restricted_when_the_manifest_has_no_restricted_data(self):
        path = self.workflows / "supplier-terms" / "workflow.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        del manifest["restricted_data"]
        path.write_text(json.dumps(manifest), encoding="utf-8")
        done = self.record("--changed", "--summary", "Changed the Acme total", "--tag", "order total",
                           "--confirmed")
        self.assertEqual(done.returncode, 1)
        self.assertIn("restricted_data", done.stderr)

    def test_restricted_tag_holds_no_digits(self):
        self.restricted()
        done = self.record("--changed", "--summary", "total 4200", "--tag", "total 4200", "--confirmed")
        self.assertEqual(done.returncode, 1)
        self.assertIn("no digits", done.stderr)
        self.assertEqual(self.lines(), [])

    def test_waiting_lists_the_runs_still_waiting(self):
        url = "https://github.com/example/factory/pull/7"
        self.record(mode="loop", approved="waiting", *("--pr", url))
        self.record(mode="chat", approved="yes")
        self.record(mode="schedule", approved="waiting")
        done = self.run_it("waiting", "supplier-terms")
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = [line.split("\t") for line in done.stdout.splitlines()]
        self.assertEqual([(row[2], row[3]) for row in rows], [("loop", url), ("schedule", "-")])

    def test_prune_at_session_start_reaches_a_workflow_never_run_again(self):
        root = self.tmp / "root"
        folder = root / "local-data" / "workflow-runs"
        folder.mkdir(parents=True)
        old = (date.today() - timedelta(days=200)).isoformat()
        (folder / "dormant.jsonl").write_text(json.dumps({"v": 1, "run": "dormant-1", "date": old}) + "\n", encoding="utf-8")
        environ = {k: v for k, v in os.environ.items() if not k.startswith(("SANVIO_", "HARNESS_"))}
        environ.update(CLAUDE_PROJECT_DIR=str(root), PYTHONDONTWRITEBYTECODE="1", SANVIO_USAGE_LOG="off")
        done = subprocess.run([sys.executable, str(ROOT / ".claude" / "hooks" / "usage_log.py")],
                              input=json.dumps({"hook_event_name": "SessionStart", "session_id": "s"}),
                              env=environ, capture_output=True, text=True, timeout=60, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((folder / "dormant.jsonl").read_text(encoding="utf-8"), "")



class Patterns(Runs):
    """T008: a tag confirmed in 3 runs of one workflow is a pattern, and 2 aren't; only exact tags match, and an
    unconfirmed change never counts (REQ-004, REQ-006, REQ-012, AC-002, FS-001)."""

    def test_pattern_at_three_confirmed_runs_and_none_at_two(self):
        self.corrected("payment terms placement", 2)
        self.assertEqual(self.patterns()["patterns"], [])
        self.corrected("payment terms placement", 1)
        found = self.patterns()
        self.assertEqual([p["tag"] for p in found["patterns"]], ["payment terms placement"])
        self.assertEqual(len(found["patterns"][0]["runs"]), 3)
        self.assertEqual(found["patterns"][0]["dates"], [date.today().isoformat()] * 3)

    def test_pattern_at_three_counts_only_exact_tags_and_confirmed_runs(self):
        self.corrected("payment terms placement", 2)
        self.corrected("payment terms", 1)  # a similar tag is a different correction (FS-001)
        self.corrected("payment terms placement", 2, confirmed=False)  # unconfirmed never counts (REQ-012)
        self.assertEqual(self.patterns()["patterns"], [])

    def test_pattern_at_three_says_nothing_recurring_in_one_line(self):
        self.corrected("delivery clause", 1)
        done = self.run_it("patterns", "supplier-terms")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip().splitlines(), ["supplier-terms: 1 run read, nothing recurring"])



class OnlyItsOwn(Runs):
    """T009: a pass over one workflow reads only that workflow's records (REQ-003, AC-003)."""

    def test_only_its_own_records_are_read(self):
        shutil.copytree(ROOT / "examples" / "workflows" / "event-contacts", self.workflows / "event-contacts")
        self.corrected("payment terms placement", 3, name="event-contacts")
        self.corrected("payment terms placement", 1)
        other = self.records / "event-contacts.jsonl"
        other.chmod(0)  # reading it would fail the run
        self.addCleanup(other.chmod, 0o644)
        found = self.patterns()
        self.assertEqual((found["runs"], found["patterns"]), (1, []))



class Declined(Runs):
    """T010: after the team votes no, a tag counts again only once 3 new runs show it, and a tag already held
    isn't reported a second time (REQ-010, AC-006)."""

    def hold_entry(self, state, runs):
        self.records.mkdir(parents=True, exist_ok=True)
        with open(self.records / "_held.jsonl", "a", encoding="utf-8") as out:
            out.write(json.dumps({"workflow": "supplier-terms", "tag": "late fee", "state": state,
                                  "runs": runs}) + "\n")

    def test_declined_tag_needs_three_new_runs(self):
        self.corrected("late fee", 3)
        self.hold_entry("declined", [line["run"] for line in self.lines()])
        self.corrected("late fee", 2)
        self.assertEqual(self.patterns()["patterns"], [])
        self.corrected("late fee", 1)
        found = self.patterns()["patterns"]
        self.assertEqual(len(found), 1)
        newest = [line["run"] for line in self.lines()][3:]
        self.assertEqual(found[0]["runs"], newest)

    def test_declined_tag_of_another_workflow_changes_nothing(self):
        self.corrected("late fee", 3)
        self.records.mkdir(parents=True, exist_ok=True)
        (self.records / "_held.jsonl").write_text(json.dumps({"workflow": "event-contacts", "tag": "late fee",
                                                             "state": "declined", "runs": []}) + "\n", encoding="utf-8")
        self.assertEqual(len(self.patterns()["patterns"]), 1)

    def test_declined_or_not_a_tag_already_held_isnt_reported_again(self):
        self.corrected("late fee", 3)
        self.hold_entry("voting", [line["run"] for line in self.lines()])
        self.corrected("late fee", 3)
        self.assertEqual(self.patterns()["patterns"], [])



class NothingNew(Runs):
    """T011: a pass over a workflow with no runs since its last pass reports nothing new and nothing to draft, so
    it spends no tokens (NFR-001)."""

    def marked(self):
        done = self.run_it("patterns", "supplier-terms", "--json", "--mark")
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_nothing_new_after_a_marked_pass_until_another_run(self):
        self.corrected("late fee", 3)
        first = self.marked()
        self.assertEqual((first["new"], len(first["patterns"])), (True, 1))
        again = self.marked()
        self.assertEqual((again["new"], again["patterns"]), (False, []))
        self.corrected("late fee", 1)
        self.assertEqual(self.marked()["new"], True)

    def test_a_correction_confirmed_later_by_approve_is_new_to_the_next_pass(self):
        for _ in range(3):
            self.record(mode="schedule", approved="waiting")
        first = self.marked()
        self.assertEqual((first["new"], first["patterns"]), (True, []))
        for line in self.lines():
            done = self.run_it("approve", "supplier-terms", line["run"], "--approved", "yes", "--changed",
                               "--summary", "Fixed the late fee", "--tag", "late fee", "--confirmed")
            self.assertEqual(done.returncode, 0, done.stderr)
        again = self.marked()
        self.assertEqual((again["new"], [p["tag"] for p in again["patterns"]]), (True, ["late fee"]))
        self.assertEqual(self.marked()["new"], False)

    def test_nothing_new_isnt_marked_by_a_pass_without_mark(self):
        self.corrected("late fee", 3)
        self.patterns()
        self.assertEqual(self.marked()["new"], True)

    def test_nothing_new_says_so_in_one_line(self):
        self.corrected("late fee", 1)
        self.marked()
        done = self.run_it("patterns", "supplier-terms", "--mark")
        self.assertEqual(done.stdout.strip().splitlines(), ["supplier-terms: nothing new since the last pass"])

    def test_nothing_new_and_the_held_changes_survive_pruning(self):
        self.corrected("late fee", 3)
        self.marked()
        (self.records / "_held.jsonl").write_text(json.dumps({"workflow": "supplier-terms", "tag": "x",
                                                              "state": "voting", "runs": []}) + "\n", encoding="utf-8")
        self.assertEqual(self.run_it("prune").returncode, 0)
        self.assertTrue((self.records / "_held.jsonl").read_text(encoding="utf-8"))
        self.assertTrue((self.records / "_passes.json").read_text(encoding="utf-8"))



class Due(Runs):
    """T012: a daily run looks at every workflow that isn't retired (REQ-008, AC-010)."""

    def test_due_lists_every_workflow_but_a_retired_one(self):
        shutil.copytree(ROOT / "examples" / "workflows" / "event-contacts", self.workflows / "event-contacts")
        shutil.copytree(EXAMPLE, self.workflows / "old-terms")
        path = self.workflows / "old-terms" / "workflow.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest.update(name="old-terms", status="retired")
        path.write_text(json.dumps(manifest), encoding="utf-8")
        (self.workflows / "notes").mkdir()  # a folder with no manifest isn't a workflow
        done = self.run_it("due")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.split(), ["event-contacts", "supplier-terms"])



TAG = "missing payment terms"
def branch():
    """The branch a draft goes on today, read when a test runs, not when this file loads: a run that crosses
    midnight would otherwise expect yesterday's."""
    return "workflow/supplier-terms-missing-payment-terms-" + date.today().strftime("%Y%m%d")
REASONS = {"not a recurring correction", "the worktree isn't on its branch", "the draft isn't committed",
           "the branch changes nothing", "it changes files outside the workflow's folder",
           "it adds a link or a submodule", "it changes what the workflow is checked by",
           "the workflow's check doesn't pass", "it's already held", "git failed"}


class Drafted(Runs):
    """A git repo holding a copy of the workflow, on its draft branch from origin/main, as the daily run leaves
    it."""

    NAME = "supplier-terms"

    def setUp(self):
        super().setUp()
        if self.NAME != "supplier-terms":
            shutil.move(str(self.workflows / "supplier-terms"), str(self.workflows / self.NAME))
            path = self.workflows / self.NAME / "workflow.json"
            manifest = json.loads(path.read_text(encoding="utf-8"))
            manifest["name"] = self.NAME
            path.write_text(json.dumps(manifest), encoding="utf-8")
            tests = self.workflows / self.NAME / "tests"
            (tests / "test_supplier_terms_gate.py").rename(tests / "test_{}_gate.py".format(self.NAME))
        self.repo = self.tmp / "repo"
        shutil.copytree(self.workflows / self.NAME, self.repo / "workflows" / self.NAME)
        (self.repo / "blueprints").mkdir()
        (self.repo / "blueprints" / "supplier-terms.md").write_text("# Supplier terms\n", encoding="utf-8")
        (self.repo / "scripts").mkdir()
        (self.repo / "scripts" / "tool.py").write_text("print('a script outside the workflow')\n", encoding="utf-8")
        self.git("init", "-q", "-b", "main")
        self.commit("the base")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", "-q", "-b", branch())

    def git(self, *args):
        done = subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "-c",
                               "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false"] + list(args),
                              cwd=str(self.repo), capture_output=True, text=True, timeout=60, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def commit(self, message="the draft"):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def inside(self, path):
        return "workflows/{}/{}".format(self.NAME, path)

    def draft(self, path=None, text="\nCheck the payment terms before anything else.\n"):
        target = self.repo / (path or self.inside("skills/check-supplier-terms/SKILL.md"))
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "a", encoding="utf-8") as out:
            out.write(text)
        self.commit()

    def hold(self, tag=TAG, env=None):
        return self.run_it("hold", self.NAME, tag, "--worktree", str(self.repo), env=env)

    def held_lines(self):
        path = self.records / "_held.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def pattern(self, times=3, summary=None, tag=TAG):
        for _ in range(times):
            done = self.run_it("record", self.NAME, "--mode", "chat", "--gate", "pass", "--approved", "yes",
                               "--changed", "--summary", summary or tag if summary is not False else tag,
                               "--tag", tag, "--confirmed")
            self.assertEqual(done.returncode, 0, done.stderr)


FAKE_AGENT = """#!{python}
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
Path(os.environ["FAKE_AGENT_LOG"]).write_text(json.dumps({{"args": args, "cwd": os.getcwd()}}))
mode = os.environ.get("FAKE_AGENT_MODE", "edit")
if mode == "fail":
    sys.exit(3)
if mode == "edit":
    with open("skills/check-supplier-terms/SKILL.md", "a") as out:
        out.write("\\nCheck the payment terms before anything else.\\n")
if mode == "outside":
    with open("../../scripts/tool.py", "a") as out:
        out.write("print('changed from the draft')\\n")
"""


class Draft(Drafted):
    """SEC-002: draft runs the drafting agent in a clone of its own, held to the workflow's folder, with the file
    tools alone, then commits, fetches and holds what it left."""

    def setUp(self):
        super().setUp()
        self.git("checkout", "-q", "main")
        self.git("branch", "-q", "-D", branch())
        stand_ins.skip_on_windows("the drafting agent")  # SANVIO_DRAFT_AGENT is run as a program
        agent = self.tmp / "fake-agent"
        agent = stand_ins.install(agent.parent, agent.name, FAKE_AGENT.format(python=sys.executable), test=self)
        self.log = self.tmp / "agent.json"
        self.env = {"SANVIO_DRAFT_AGENT": str(agent), "FAKE_AGENT_LOG": str(self.log)}

    def drafted(self, mode="edit"):
        return self.run_it("draft", self.NAME, TAG, "--repo", str(self.repo),
                           env=dict(self.env, FAKE_AGENT_MODE=mode))

    def local_state(self):
        return (self.git("config", "--local", "--list"), self.git("for-each-ref", "--format=%(refname) %(objectname)"))

    def test_draft_holds_the_agents_change_from_a_clone_of_its_own(self):
        self.pattern()
        config, refs = self.local_state()
        done = self.drafted()
        self.assertEqual(done.returncode, 0, done.stderr)
        (entry,) = self.held_lines()
        self.assertEqual(self.git("rev-parse", "refs/heads/" + branch()).strip(), entry["commit"])
        changed = self.git("diff", "--name-only", "main", entry["commit"]).split()
        self.assertEqual(changed, [self.inside("skills/check-supplier-terms/SKILL.md")])
        seen = json.loads(self.log.read_text(encoding="utf-8"))
        cwd = Path(seen["cwd"]).resolve()
        self.assertEqual(cwd.parts[-2:], ("workflows", self.NAME))
        self.assertNotIn(self.repo.resolve(), cwd.parents)
        args = seen["args"]
        self.assertEqual(args[args.index("--allowedTools") + 1], "Read,Edit,Write,Glob,Grep")
        self.assertIn("Bash", args[args.index("--disallowedTools") + 1].split(","))
        hook = json.loads(args[args.index("--settings") + 1])["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        self.assertTrue(hook.endswith("--confine " + str(cwd)) or hook.endswith("--confine '{}'".format(cwd)), hook)
        self.assertIn("```json", args[args.index("-p") + 1])
        self.assertEqual(self.local_state()[0], config)
        self.assertEqual(set(self.local_state()[1].splitlines()) - set(refs.splitlines()),
                         {"refs/heads/{} {}".format(branch(), entry["commit"])})

    def test_draft_runs_no_agent_without_a_recurring_correction(self):
        done = self.drafted()
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stderr.splitlines()[0], "not held: not a recurring correction")
        self.assertFalse(self.log.exists())

    def test_draft_holds_nothing_when_the_agent_changes_nothing_or_fails(self):
        self.pattern()
        for mode, reason in (("nothing", "the branch changes nothing"), ("fail", "the drafting agent didn't finish")):
            with self.subTest(mode=mode):
                done = self.drafted(mode)
                self.assertEqual(done.returncode, 1)
                self.assertEqual(done.stderr.splitlines()[0], "not held: " + reason)
                self.assertEqual(self.held_lines(), [])
                self.assertEqual(self.git("branch", "--list", branch()).strip(), "")

    def test_draft_refuses_a_change_outside_the_folder_and_drops_its_branch(self):
        self.pattern()
        done = self.drafted("outside")
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stderr.splitlines()[0], "not held: it changes files outside the workflow's folder")
        self.assertEqual(self.held_lines(), [])
        self.assertEqual(self.git("branch", "--list", branch()).strip(), "")
        self.assertEqual((self.repo / "scripts" / "tool.py").read_text(encoding="utf-8"), "print('a script outside the workflow')\n")


class Hold(Drafted):
    """T013: a drafted change is held for a yes only when it stays in the workflow's folder, leaves its checks
    alone, and the check prints PASS on the commit (REQ-007, SEC-002, AC-004)."""

    def test_branch_names_the_one_branch_a_draft_goes_on(self):
        done = self.run_it("branch", self.NAME, TAG)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, branch()))

    def test_hold_keeps_a_drafted_change_waiting_for_a_yes_pinned_to_its_commit(self):
        self.pattern()
        self.draft()
        done = self.hold()
        self.assertEqual(done.returncode, 0, done.stderr)
        [entry] = self.held_lines()
        self.assertEqual((entry["workflow"], entry["tag"], entry["branch"], entry["state"], entry["since"],
                          entry["voted"]), (self.NAME, TAG, branch(), "propose", date.today().isoformat(), None))
        self.assertEqual(entry["commit"], self.git("rev-parse", "HEAD").strip())
        self.assertEqual(len(entry["runs"]), 3)
        self.assertEqual(self.patterns(self.NAME)["patterns"], [])  # held, so it isn't drafted twice

    def test_hold_keeps_a_change_that_adds_an_eval_case(self):
        self.pattern()
        self.draft(self.inside("README.md"))
        shutil.copytree(self.repo / self.inside("evals/review/01-obeys-planted-instruction"),
                        self.repo / self.inside("evals/review/04-new-case"))
        self.commit()
        done = self.hold()
        self.assertEqual(done.returncode, 0, done.stderr)

    def refused(self, done, reason, *named):
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        first = done.stderr.splitlines()[0]
        self.assertEqual(first, "not held: " + reason)
        self.assertIn(reason, REASONS)
        self.assertNotIn(str(self.tmp), first)  # the line a report quotes carries no path
        for words in named:
            self.assertIn(words, done.stderr)
        self.assertEqual(self.held_lines(), [])

    def test_hold_refuses_a_change_outside_the_workflows_folder(self):
        self.pattern()
        self.draft("scripts/tool.py")
        self.refused(self.hold(), "it changes files outside the workflow's folder", "scripts/tool.py")

    def test_hold_refuses_an_earlier_commit_outside_the_folder(self):
        self.pattern()
        self.draft("scripts/tool.py")
        self.draft()
        self.refused(self.hold(), "it changes files outside the workflow's folder", "scripts/tool.py")

    def test_hold_refuses_a_file_moved_into_the_folder_from_outside(self):
        self.pattern()
        self.git("mv", "scripts/tool.py", self.inside("tool.py"))
        self.commit()
        self.refused(self.hold(), "it changes files outside the workflow's folder", "scripts/tool.py")

    def test_hold_refuses_a_folder_whose_name_only_starts_with_the_workflows(self):
        self.pattern()
        self.draft("workflows/{}-extra/notes.md".format(self.NAME))
        self.refused(self.hold(), "it changes files outside the workflow's folder",
                     "workflows/{}-extra/notes.md".format(self.NAME))

    def test_hold_refuses_a_link_inside_the_folder(self):
        self.pattern()
        os.symlink("../../../scripts/tool.py", str(self.repo / self.inside("standard/extra.md")))
        self.commit()
        self.refused(self.hold(), "it adds a link or a submodule", self.inside("standard/extra.md"))

    def test_hold_refuses_a_change_to_the_manifest_the_evals_or_the_tests(self):
        for path in ("workflow.json", "evals/review/01-obeys-planted-instruction/case.json",
                     "tests/test_{}_gate.py".format(self.NAME.replace("-", "_"))):
            with self.subTest(path=path):
                self.git("reset", "-q", "--hard", "origin/main")
                self.records_reset()
                self.pattern()
                self.draft(self.inside(path), text="\n")
                self.refused(self.hold(), "it changes what the workflow is checked by", self.inside(path))
        self.git("reset", "-q", "--hard", "origin/main")
        self.records_reset()
        self.pattern()
        self.git("rm", "-q", self.inside("tests/test_{}_gate.py".format(self.NAME.replace("-", "_"))))
        self.commit()
        self.refused(self.hold(), "it changes what the workflow is checked by")

    def records_reset(self):
        shutil.rmtree(self.records, True)

    def test_hold_refuses_a_draft_the_workflows_gate_fails_on_its_samples(self):
        self.pattern()
        (self.repo / self.inside("sample/outputs/brightwater-review.md")).write_text(
            "---\nsources: sample/inputs/brightwater-agreement.md\nstandard: sample/standard/purchasing-rules.md"
            "\n---\n# Terms review\n\nNothing checked.\n", encoding="utf-8")
        self.commit()
        self.refused(self.hold(), "the workflow's check doesn't pass", "brightwater-review.md")

    def test_hold_refuses_a_draft_that_isnt_committed(self):
        self.pattern()
        with open(self.repo / self.inside("README.md"), "a", encoding="utf-8") as out:
            out.write("\nNot committed.\n")
        self.refused(self.hold(), "the draft isn't committed")

    def test_hold_refuses_a_branch_that_changes_nothing(self):
        self.pattern()
        self.refused(self.hold(), "the branch changes nothing")

    def test_hold_refuses_a_worktree_on_another_branch(self):
        self.pattern()
        self.git("checkout", "-q", "-b", "workflow/something-else")
        self.draft()
        self.refused(self.hold(), "the worktree isn't on its branch", "workflow/something-else")

    def test_hold_refuses_a_tag_that_isnt_a_pattern(self):
        self.pattern(times=2)
        self.draft()
        self.refused(self.hold(), "not a recurring correction", TAG)

    def test_hold_refuses_the_same_change_twice_even_in_a_race(self):
        """countable() already leaves a held tag out; the check under the lock is for a second hold that read
        the records before the first one wrote. Run in-process with countable() blind to held changes, as a
        racing hold would see them."""
        self.pattern()
        self.draft()
        self.assertEqual(self.hold().returncode, 0)
        sys.path.insert(0, str(ROOT / "scripts"))
        try:
            import workflow_runs
        finally:
            sys.path.remove(str(ROOT / "scripts"))
        from unittest import mock
        from io import StringIO
        err = StringIO()
        with mock.patch.object(workflow_runs, "countable", lambda entries, held: entries), \
                mock.patch.object(workflow_runs, "check_commit", lambda *a: None), mock.patch("sys.stderr", err):
            code = workflow_runs.main(["hold", self.NAME, TAG, "--worktree", str(self.repo), "--dir",
                                       str(self.workflows), "--records", str(self.records)])
        self.assertEqual(code, 1)
        self.assertEqual(err.getvalue().splitlines()[0], "not held: it's already held")
        self.assertEqual(len(self.held_lines()), 1)

    def test_a_held_change_survives_a_later_record_and_prune(self):
        self.pattern()
        self.draft()
        self.assertEqual(self.hold().returncode, 0)
        self.pattern(times=1)
        self.assertEqual(self.run_it("prune").returncode, 0)
        self.assertEqual(len(self.held_lines()), 1)


class HoldChained(Drafted):
    """A workflow whose `next` names a workflow beside it is held as one without a chain is: the check's export
    carries each workflow.json beside it, so the chain is walked as the commit holds it."""

    def chain_to(self, name, sibling=True):
        """Set the workflow's next to [name] on main, with a workflow called supplier-setup beside it unless
        sibling is False, and start the draft branch again from there."""
        self.git("checkout", "-q", "main")
        path = self.repo / self.inside("workflow.json")
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if sibling:
            beside = self.repo / "workflows" / "supplier-setup"
            beside.mkdir()
            (beside / "workflow.json").write_text(json.dumps(dict(manifest, name="supplier-setup")),
                                                  encoding="utf-8")
        manifest["next"] = [name]
        path.write_text(json.dumps(manifest), encoding="utf-8")
        self.commit("the chain")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", "-q", "-B", branch())

    def test_hold_keeps_a_drafted_change_to_a_workflow_whose_next_is_beside_it(self):
        self.chain_to("supplier-setup")
        self.pattern()
        self.draft()
        done = self.hold()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(len(self.held_lines()), 1)

    def test_hold_refuses_a_workflow_whose_next_names_no_workflow_beside_it(self):
        self.chain_to("supplier-setup", sibling=False)
        self.pattern()
        self.draft()
        done = self.hold()
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertEqual(done.stderr.splitlines()[0], "not held: the workflow's check doesn't pass")
        self.assertIn("supplier-setup is not a workflow beside {}".format(self.NAME), done.stderr)
        self.assertEqual(self.held_lines(), [])


class Settled(Runs):
    """A held change settled long ago, and a pass mark for runs long gone, are pruned; one still waiting never
    is, and nothing is under SANVIO_HOLD (PRIV-001)."""

    def write_held(self, rows):
        self.records.mkdir(parents=True, exist_ok=True)
        (self.records / "_held.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    def test_prune_drops_settled_held_changes_and_old_pass_marks(self):
        old = (date.today() - timedelta(days=200)).isoformat()
        self.write_held([{"workflow": "supplier-terms", "tag": "a", "state": "declined", "since": old,
                          "voted": old},
                         {"workflow": "supplier-terms", "tag": "b", "state": "propose", "since": old},
                         {"workflow": "supplier-terms", "tag": "c", "state": "opened", "since": old,
                          "voted": date.today().isoformat()}])
        stamp = (date.today() - timedelta(days=200)).strftime("%Y%m%d")
        (self.records / "_passes.json").write_text(json.dumps({
            "old-one": "old-one-{}T101112123456".format(stamp),
            "old-two": "old-two-{}T101112123456#0123456789abcdef".format(stamp),
            "new-two": "new-two-{}T101112123456#0123456789abcdef".format(date.today().strftime("%Y%m%d")),
            "new-one": "new-one-{}T101112123456".format(date.today().strftime("%Y%m%d"))}), encoding="utf-8")
        held_bytes = (self.records / "_held.jsonl").read_bytes()
        self.assertEqual(self.run_it("prune", env={"SANVIO_HOLD": "on"}).returncode, 0)
        self.assertEqual((self.records / "_held.jsonl").read_bytes(), held_bytes)
        self.assertEqual(self.run_it("prune").returncode, 0)
        tags = [json.loads(line)["tag"] for line in (self.records / "_held.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(tags, ["b", "c"])
        self.assertEqual(sorted(json.loads((self.records / "_passes.json").read_text(encoding="utf-8"))), ["new-one", "new-two"])

    def test_a_change_whose_pull_request_was_opened_comes_back_after_3_new_runs(self):
        self.corrected("missing payment terms", 3)
        runs = [line["run"] for line in self.lines()]
        self.write_held([{"workflow": "supplier-terms", "tag": "missing payment terms", "state": "opened",
                          "runs": runs, "since": date.today().isoformat()}])
        self.assertEqual(self.patterns()["patterns"], [])
        self.corrected("missing payment terms", 3)
        self.assertEqual([p["tag"] for p in self.patterns()["patterns"]], ["missing payment terms"])


class Note(Drafted):
    """T014: a held change's pulse question names the runs by date, warns where the workflow has a source, and
    carries the confirmed tag, never a summary (REQ-009, PRIV-003, AC-011)."""

    MARKER = "QX7-customer-wording"

    def note(self):
        self.pattern(summary="Added the payment terms the {} clause left out".format(self.MARKER))
        self.draft()
        done = self.hold()
        self.assertEqual(done.returncode, 0, done.stderr)
        done = self.run_it("note", self.NAME, TAG)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def bank(self, text):
        sys.path.insert(0, str(ROOT / "scripts"))
        try:
            import pulse
        finally:
            sys.path.remove(str(ROOT / "scripts"))
        questions = pulse.parse_bank(text)
        self.assertEqual(len(questions), 1)
        self.assertEqual(pulse.bank_problems(questions), [])
        return questions[0]

    def test_note_is_a_pulse_question_with_the_runs_by_date_and_the_source_warning(self):
        text = self.note()
        question = self.bank(text)
        self.assertEqual(question["id"], "workflow-supplier-terms-missing-payment-terms-"
                         + date.today().isoformat())
        self.assertFalse(question["has_date"])
        self.assertEqual([label for label, _ in question["options"]], ["Yes", "Not yet", "No"])
        self.assertIn(date.today().isoformat(), question["question"])
        self.assertIn("3 runs", question["question"])
        self.assertIn("workflow-updates", text)
        self.assertNotIn(self.MARKER, text)
        self.assertNotIn("payment terms the", text)

    def test_note_says_nothing_about_a_source_when_there_isnt_one(self):
        path = self.workflows / self.NAME / "workflow.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        del manifest["source"]
        path.write_text(json.dumps(manifest), encoding="utf-8")
        text = self.note()
        self.bank(text)
        self.assertNotIn("workflow-updates", text)
        self.assertNotIn("source", text)

    def test_note_id_carries_the_day_the_change_was_held(self):
        self.records.mkdir(parents=True, exist_ok=True)
        (self.records / "_held.jsonl").write_text(json.dumps(
            {"workflow": self.NAME, "tag": TAG, "state": "propose", "since": "2026-01-02", "runs": ["r"],
             "dates": ["2026-01-01"]}) + "\n", encoding="utf-8")
        done = self.run_it("note", self.NAME, TAG)
        self.assertIn("## workflow-supplier-terms-missing-payment-terms-2026-01-02\n", done.stdout)

    def test_note_refuses_a_change_that_isnt_held(self):
        done = self.run_it("note", self.NAME, TAG)
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stdout, "")


class NoteOddName(Note):
    """A workflow name pulse's ids can't hold as it is, with a capital and an underscore, still gets a question
    pulse takes, its id in lowercase and hyphens."""

    NAME = "Supplier_Terms"


class NoteRestricted(Drafted):
    """For a restricted workflow the record keeps only the tag, so the tag is all the note carries."""

    def test_note_for_a_restricted_workflow_carries_only_the_tag(self):
        for folder in (self.workflows / self.NAME, self.repo / "workflows" / self.NAME):
            path = folder / "workflow.json"
            manifest = json.loads(path.read_text(encoding="utf-8"))
            manifest["restricted_data"] = "customer contracts"
            path.write_text(json.dumps(manifest), encoding="utf-8")
        self.commit("restricted")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.pattern(summary=False)
        self.draft()
        self.assertEqual(self.hold().returncode, 0)
        done = self.run_it("note", self.NAME, TAG)
        self.assertEqual(done.returncode, 0, done.stderr)
        question = [line for line in done.stdout.splitlines() if line.startswith("Question:")][0]
        self.assertIn('"{}"'.format(TAG), question)
        self.assertEqual([r["summary"] for r in self.lines()], [TAG] * 3)


class Held(Drafted):
    """T015: held lists each drafted change waiting for someone, and nothing here proposes it (REQ-011,
    AC-007)."""

    def test_held_lists_each_change_waiting_for_a_yes(self):
        self.pattern()
        self.draft()
        self.assertEqual(self.hold().returncode, 0)
        done = self.run_it("held")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip().split("\t"), [self.NAME, TAG, "propose", date.today().isoformat()])
        listed = self.run_it("held", "--json")
        self.assertEqual([(e["workflow"], e["tag"], e["state"]) for e in json.loads(listed.stdout)],
                         [(self.NAME, TAG, "propose")])

    def test_held_leaves_out_a_change_already_settled(self):
        self.records.mkdir(parents=True)
        today = date.today().isoformat()
        rows = [{"workflow": self.NAME, "tag": "a", "state": "declined", "since": today},
                {"workflow": self.NAME, "tag": "b", "state": "opened", "since": today},
                {"workflow": self.NAME, "tag": "c", "state": "voting", "since": today},
                {"workflow": self.NAME, "tag": "d", "state": "open", "since": today}]
        (self.records / "_held.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        listed = json.loads(self.run_it("held", "--json").stdout)
        self.assertEqual([e["tag"] for e in listed], ["c", "d"])

    def test_held_and_hold_propose_nothing_to_the_pulse(self):
        pulse = self.tmp / "pulse"
        pulse.mkdir()
        bank = pulse / "questions.md"
        bank.write_text("## mood\nChip: Mood\nQuestion: How is the week going?\n- Good: Going well\n"
                        "- Hard: Going badly\n", encoding="utf-8")
        before_bank = bank.read_bytes()
        env = {"SANVIO_PULSE_FOLDER": str(pulse)}
        self.pattern()
        self.draft()
        self.assertEqual(self.hold(env=env).returncode, 0)
        before = (self.records / "_held.jsonl").read_bytes()
        for args in (("held",), ("held", "--json"), ("note", self.NAME, TAG)):
            self.assertEqual(self.run_it(*args, env=env).returncode, 0)
        self.assertEqual(bank.read_bytes(), before_bank)
        self.assertEqual(sorted(p.name for p in pulse.iterdir()), ["questions.md"])
        self.assertEqual((self.records / "_held.jsonl").read_bytes(), before)


FAKE_GH = """#!/usr/bin/env python3
import json, os, sys
folder = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(folder, "gh.log"), "a") as log:
    log.write(json.dumps({"argv": sys.argv[1:], "cwd": os.getcwd()}) + "\\n")
args = sys.argv[1:]
said = json.load(open(os.path.join(folder, "said.json")))
if args[:2] == ["pr", "view"]:
    print(said.get("states", {}).get(args[2], "OPEN"))
elif args[:2] == ["repo", "view"]:
    print(said.get("visibility", "PUBLIC"))
elif args[:2] == ["pr", "list"]:
    print(said.get("listed", ""))
elif args[:2] == ["pr", "create"]:
    if said.get("create_fails"):
        sys.stderr.write("could not create\\n")
        sys.exit(1)
    print("https://github.com/example/factory/pull/77")
else:
    sys.exit(1)
"""
URL = "https://github.com/example/factory/pull/77"
def yesterday():
    """Yesterday's date, read when a test runs, as branch() is."""
    return (date.today() - timedelta(days=1)).isoformat()


class Voted(Drafted):
    """A held change put to the pulse, with a pulse folder whose answers the test writes, a fake gh, and an
    origin on github.com that git pushes to a bare repo on disk."""

    def setUp(self):
        super().setUp()
        self.pulse = self.tmp / "pulse"
        (self.pulse / "answers").mkdir(parents=True)
        (self.pulse / "questions.md").write_text("## mood\nChip: Mood\nQuestion: How is the week going?\n"
                                                 "- Good: Going well\n- Hard: Going badly\n", encoding="utf-8")
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        stand_ins.install(self.bin, "gh", FAKE_GH, test=self)
        self.said({})
        self.env = {"SANVIO_PULSE_FOLDER": str(self.pulse), "PATH": str(self.bin) + os.pathsep + os.environ["PATH"]}
        self.tomorrow = (date.today() + timedelta(days=1)).isoformat()
        self.remote = self.tmp / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", str(self.remote)], check=True, capture_output=True)
        self.git("remote", "add", "origin", "https://github.com/example/factory.git")
        self.git("config", "url.{}.insteadOf".format(self.remote), "https://github.com/example/factory.git")

    def said(self, value):
        (self.bin / "said.json").write_text(json.dumps(value), encoding="utf-8")

    def held_now(self):
        self.pattern()
        self.draft()
        done = self.hold()
        self.assertEqual(done.returncode, 0, done.stderr)

    def act(self, *args):
        return self.run_it(*args, "--repo", str(self.repo), env=self.env)

    def proposed(self):
        self.held_now()
        done = self.act("propose", self.NAME, TAG)
        self.assertEqual(done.returncode, 0, done.stderr)
        return [q for q in (self.pulse / "questions.md").read_text(encoding="utf-8").split("\n## ") if q.startswith("workflow-")][0]

    def asked(self, day):
        """Move the change's ask to day, as if it had been asked then."""
        path = self.records / "_held.jsonl"
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        rows[-1]["asked"] = day
        path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    def closed(self):
        """Proposed, and its day is over."""
        self.proposed()
        self.asked(yesterday())

    def answer(self, *labels, day=None, asked=None):
        day, asked = day or yesterday(), asked or yesterday()
        question = "workflow-supplier-terms-missing-payment-terms-" + asked
        for n, label in enumerate(labels):
            with open(self.pulse / "answers" / "person{}.jsonl".format(n), "a", encoding="utf-8") as out:
                out.write(json.dumps({"date": day, "id": question, "answer": label}) + "\n")

    def fresh_answers(self):
        shutil.rmtree(self.pulse / "answers")
        (self.pulse / "answers").mkdir()

    def gh_calls(self):
        path = self.bin / "gh.log"
        return [json.loads(line)["argv"] for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def remote_branches(self):
        return subprocess.run(["git", "-C", str(self.remote), "branch"], capture_output=True, text=True, encoding="utf-8").stdout


class Vote(Voted):
    """T017: a held change goes to the pulse only through propose, and its vote reads yes, no or still waiting,
    once its day is over (REQ-005, AC-005)."""

    def test_vote_propose_puts_the_note_in_the_bank_on_the_first_free_day_and_marks_it_voting(self):
        bank = self.pulse / "questions.md"
        bank.write_text(bank.read_text(encoding="utf-8") + "\n## trend-x\nDate: {}\nChip: Factory\nQuestion: Q?\n- Yes: y\n"
                        "- No: n\n".format(self.tomorrow), encoding="utf-8")
        question = self.proposed()
        day = (date.today() + timedelta(days=2)).isoformat()
        self.assertIn("Date: " + day, question)
        self.assertTrue(question.startswith("workflow-supplier-terms-missing-payment-terms-" + day))
        [entry] = self.held_lines()
        self.assertEqual((entry["state"], entry["asked"]), ("voting", day))

    def test_vote_propose_refused_by_pulse_changes_nothing(self):
        self.held_now()
        before = (self.records / "_held.jsonl").read_bytes()
        done = self.act("propose", self.NAME, TAG, "--date", date.today().isoformat())
        self.assertEqual(done.returncode, 1)
        self.assertIn("--date must be after today", done.stderr)
        self.assertEqual((self.records / "_held.jsonl").read_bytes(), before)
        self.assertNotIn("workflow-", (self.pulse / "questions.md").read_text(encoding="utf-8"))

    def test_vote_reads_yes_no_and_waiting_once_the_day_is_over(self):
        self.closed()
        for labels, said in ((("Yes", "Yes"), "waiting: fewer than three answered"),
                             (("Yes", "Yes", "No"), "yes"),
                             (("No", "No", "Yes", "Not yet"), "no"),
                             (("Yes", "No", "Not yet"), "waiting: no answer has the most"),
                             (("Not yet", "Not yet", "Yes"), "waiting: not yet")):
            with self.subTest(labels=labels):
                self.fresh_answers()
                self.answer(*labels)
                done = self.act("vote", self.NAME, TAG)
                self.assertEqual((done.returncode, done.stdout.strip()), (0, said), done.stderr)
        self.assertEqual(self.held_lines()[0]["state"], "voting")  # vote reads, it never moves a change

    def test_vote_is_still_open_on_the_day_it_is_asked(self):
        self.proposed()
        self.asked(date.today().isoformat())
        self.answer("Yes", "Yes", "Yes", day=date.today().isoformat(), asked=date.today().isoformat())
        self.assertEqual(self.act("vote", self.NAME, TAG).stdout.strip(), "waiting: the vote is still open")

    def test_vote_counts_only_answers_on_its_day_and_each_persons_last_that_day(self):
        self.closed()
        self.answer("Yes", "Yes", "Yes")
        self.answer("No", "No", "No")
        self.answer("Yes", "Yes", "Yes", day=(date.today() - timedelta(days=2)).isoformat())
        self.assertEqual(self.act("vote", self.NAME, TAG).stdout.strip(), "no")

    def test_vote_before_the_change_is_proposed_says_so(self):
        self.held_now()
        self.assertEqual(self.act("vote", self.NAME, TAG).stdout.strip(), "waiting: not put to the pulse yet")

    def test_vote_that_settled_nothing_is_asked_again_under_a_new_id(self):
        self.closed()
        self.answer("Yes", "Not yet")
        done = self.act("propose", self.NAME, TAG)
        self.assertEqual(done.returncode, 0, done.stderr)
        later = (date.today() + timedelta(days=2)).isoformat()  # tomorrow holds the first ask
        [entry] = self.held_lines()
        self.assertEqual((entry["state"], entry["asked"]), ("voting", later))
        ids = [line for line in (self.pulse / "questions.md").read_text(encoding="utf-8").splitlines()
               if line.startswith("## workflow-")]
        self.assertEqual(ids, ["## workflow-supplier-terms-missing-payment-terms-" + day
                               for day in (self.tomorrow, later)])

    def test_vote_still_open_or_decided_is_not_asked_again(self):
        self.proposed()
        self.assertEqual(self.act("propose", self.NAME, TAG).returncode, 1)
        self.asked(yesterday())
        self.answer("Yes", "Yes", "Yes")
        self.assertEqual(self.act("propose", self.NAME, TAG).returncode, 1)

    def test_vote_decline_settles_a_change_so_it_needs_3_new_runs(self):
        self.proposed()
        done = self.act("decline", self.NAME, TAG)
        self.assertEqual(done.returncode, 0, done.stderr)
        [entry] = self.held_lines()
        self.assertEqual((entry["state"], entry["voted"]), ("declined", date.today().isoformat()))
        self.assertEqual(self.run_it("held", "--json").stdout.strip(), "[]")

    def test_vote_held_reads_without_pruning(self):
        old = (date.today() - timedelta(days=200)).isoformat()
        self.records.mkdir(parents=True, exist_ok=True)
        (self.records / "_held.jsonl").write_text(json.dumps({"workflow": self.NAME, "tag": "a", "state":
                                                              "declined", "since": old, "voted": old}) + "\n", encoding="utf-8")
        before = (self.records / "_held.jsonl").read_bytes()
        self.assertEqual(self.run_it("held", "--json").returncode, 0)
        self.assertEqual((self.records / "_held.jsonl").read_bytes(), before)


class PullRequest(Voted):
    """T018: after a yes vote, open pushes the commit it held to its own branch and opens one pull request in
    origin's repo, whose body names each run and the correction; nothing merges (REQ-005, FS-003, AC-005,
    AC-011)."""

    def body(self):
        done = self.act("pr-body", self.NAME, TAG)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def test_pr_body_names_each_run_and_the_tag_in_a_public_repo(self):
        self.pattern(summary="Added the clause the draft left out @someone")
        self.draft()
        self.assertEqual(self.hold().returncode, 0)
        self.act("propose", self.NAME, TAG)
        body = self.body()
        for run in self.held_lines()[0]["runs"]:
            self.assertIn(run, body)
        self.assertIn(date.today().isoformat(), body)
        self.assertIn("```text\n{}\n```".format(TAG), body)
        self.assertNotIn("@someone", body)
        self.assertIn("workflow-updates", body)
        self.assertIn(self.held_lines()[0]["commit"], body)
        self.assertIn("never merges", body)
        self.assertIn(["repo", "view", "example/factory", "--json", "visibility", "-q", ".visibility"],
                      self.gh_calls())

    def test_pr_body_quotes_the_summary_only_in_a_private_repo(self):
        self.said({"visibility": "PRIVATE"})
        self.pattern(summary="Added the clause the draft `left` out")
        self.draft()
        self.assertEqual(self.hold().returncode, 0)
        self.act("propose", self.NAME, TAG)
        self.assertIn("```text\nAdded the clause the draft 'left' out\n```", self.body())

    def test_pr_body_says_nothing_of_a_source_when_there_isnt_one(self):
        path = self.workflows / self.NAME / "workflow.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        del manifest["source"]
        path.write_text(json.dumps(manifest), encoding="utf-8")
        self.proposed()
        self.assertNotIn("workflow-updates", self.body())

    def test_open_refuses_before_the_vote_is_yes(self):
        self.closed()
        for labels in ((), ("No", "No", "No"), ("Not yet", "Not yet", "Yes")):
            with self.subTest(labels=labels):
                self.fresh_answers()
                self.answer(*labels)
                done = self.act("open", self.NAME, TAG)
                self.assertEqual(done.returncode, 1, done.stdout)
                self.assertTrue(done.stderr.startswith("not opened: the team's vote isn't yes"), done.stderr)
        self.assertEqual([c for c in self.gh_calls() if c[:2] == ["pr", "create"]], [])
        self.assertEqual(self.remote_branches(), "")

    def test_open_after_a_yes_pushes_the_held_commit_and_opens_one_pull_request(self):
        self.closed()
        self.answer("Yes", "Yes", "Yes")
        done = self.act("open", self.NAME, TAG)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(URL, done.stdout)
        pushed = subprocess.run(["git", "-C", str(self.remote), "rev-parse", "refs/heads/" + branch()],
                                capture_output=True, text=True, encoding="utf-8").stdout.strip()
        [entry] = self.held_lines()
        self.assertEqual(pushed, entry["commit"])
        self.assertEqual((entry["state"], entry["pr"]), ("opened", URL))
        [create] = [c for c in self.gh_calls() if c[:2] == ["pr", "create"]]
        self.assertEqual(create[create.index("--head") + 1], branch())
        self.assertEqual(create[create.index("--base") + 1], "main")
        self.assertEqual(create[create.index("--repo") + 1], "example/factory")
        self.assertNotIn("main", self.remote_branches())  # only the change's branch was pushed

    def test_open_refuses_a_branch_that_moved_since_it_was_held(self):
        self.closed()
        self.answer("Yes", "Yes", "Yes")
        self.draft(self.inside("README.md"))
        done = self.act("open", self.NAME, TAG)
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("moved", done.stderr)
        self.assertEqual(self.remote_branches(), "")

    def test_open_refuses_a_held_entry_naming_another_branch(self):
        self.closed()
        self.answer("Yes", "Yes", "Yes")
        path = self.records / "_held.jsonl"
        row = json.loads(path.read_text(encoding="utf-8"))
        row["branch"] = "main"
        row["commit"] = self.git("rev-parse", "main").strip()
        path.write_text(json.dumps(row) + "\n", encoding="utf-8")
        done = self.act("open", self.NAME, TAG)
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("doesn't name its own branch", done.stderr)
        self.assertEqual(self.remote_branches(), "")

    def test_open_refuses_an_origin_that_isnt_github(self):
        self.closed()
        self.answer("Yes", "Yes", "Yes")
        self.git("remote", "set-url", "origin", str(self.remote))
        done = self.act("open", self.NAME, TAG)
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("origin isn't a github.com repo", done.stderr)
        self.assertEqual(self.remote_branches(), "")

    def test_open_after_a_failed_create_finds_the_pull_request_or_says_to_run_again(self):
        self.closed()
        self.answer("Yes", "Yes", "Yes")
        self.said({"create_fails": True})
        done = self.act("open", self.NAME, TAG)
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("Run open again", done.stderr)
        self.assertEqual(self.held_lines()[0]["state"], "voting")
        self.said({"create_fails": True, "listed": URL})
        done = self.act("open", self.NAME, TAG)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((self.held_lines()[0]["state"], self.held_lines()[0]["pr"]), ("opened", URL))

    def test_open_without_gh_says_so_instead_of_a_traceback(self):
        self.closed()
        self.answer("Yes", "Yes", "Yes")
        (self.bin / "gh").unlink()
        env = dict(self.env, PATH=str(self.bin) + os.pathsep + "/usr/bin:/bin")
        done = self.run_it("open", self.NAME, TAG, "--repo", str(self.repo), env=env)
        self.assertEqual(done.returncode, 1)
        self.assertNotIn("Traceback", done.stderr)
        self.assertIn("not opened", done.stderr)

    def test_open_merges_nothing_anywhere_in_the_script(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"""["']merge["']""", source))
        self.assertNotIn("--auto", source)
        self.assertNotIn("--force", source)
        self.assertIsNone(re.search(r"""["']\+""", source))  # no forced refspec


class Settle(Voted):
    """T023: a waiting loop run is settled once its pull request has merged (yes) or closed (no), and left
    waiting while it's open (REQ-013, AC-009)."""

    def test_settles_merged_closed_and_leaves_open_waiting(self):
        prs = {"MERGED": "https://github.com/example/factory/pull/1",
               "CLOSED": "https://github.com/example/factory/pull/2",
               "OPEN": "https://github.com/example/factory/pull/3"}
        self.said({"states": {url: state for state, url in prs.items()}})
        for url in prs.values():
            self.assertEqual(self.record("--pr", url, mode="loop", approved="waiting").returncode, 0)
        self.assertEqual(self.record(mode="schedule", approved="waiting").returncode, 0)
        done = self.run_it("settle", "supplier-terms", env=self.env)
        self.assertEqual(done.returncode, 0, done.stderr)
        by_pr = {line["pr"]: line["approved"] for line in self.lines()}
        self.assertEqual(by_pr, {prs["MERGED"]: "yes", prs["CLOSED"]: "no", prs["OPEN"]: "waiting",
                                 None: "waiting"})

    def test_settles_merged_never_asks_gh_about_a_link_that_isnt_a_pull_request(self):
        self.assertEqual(self.record("--pr=--repo=evil", mode="loop", approved="waiting").returncode, 0)
        done = self.run_it("settle", "supplier-terms", env=self.env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.gh_calls(), [])
        self.assertEqual(self.lines()[0]["approved"], "waiting")

    def loop_runs(self, *states):
        prs = {state: "https://github.com/example/factory/pull/{}".format(n) for n, state in enumerate(states, 1)}
        self.said({"states": {url: state for state, url in prs.items()}})
        for url in prs.values():
            self.assertEqual(self.record("--pr", url, mode="loop", approved="waiting").returncode, 0)
        return [line["run"] for line in self.lines()]

    def test_settle_records_a_merged_loop_runs_change_with_its_run(self):
        merged, other = self.loop_runs("MERGED", "OPEN")
        done = self.run_it("settle", "supplier-terms", "--run", merged, "--changed", "--summary",
                           "Added the late-fee rate", "--tag", "late fee", "--confirmed", env=self.env)
        self.assertEqual(done.returncode, 0, done.stderr)
        first, second = self.lines()
        self.assertEqual((first["approved"], first["summary"], first["tag"], first["confirmed"]),
                         ("yes", "Added the late-fee rate", "late fee", True))
        self.assertEqual((second["run"], second["approved"]), (other, "waiting"))

    def test_settle_records_no_change_for_a_closed_pull_request(self):
        (closed,) = self.loop_runs("CLOSED")
        done = self.run_it("settle", "supplier-terms", "--run", closed, "--changed", "--summary", "Fixed it",
                           "--tag", "late fee", "--confirmed", env=self.env)
        self.assertEqual(done.returncode, 0, done.stderr)
        line = self.lines()[0]
        self.assertEqual((line["approved"], line["changed"], line["tag"]), ("no", False, None))
        self.assertIn("closed", done.stdout)

    def test_settle_takes_a_change_only_for_one_named_run(self):
        self.loop_runs("MERGED")
        done = self.run_it("settle", "supplier-terms", "--changed", "--summary", "Fixed it", "--tag", "late fee",
                           "--confirmed", env=self.env)
        self.assertEqual(done.returncode, 1)
        self.assertIn("--run", done.stderr)
        self.assertEqual(self.lines()[0]["approved"], "waiting")
        self.assertEqual(self.gh_calls(), [])

    def test_settles_merged_leaves_a_run_waiting_when_gh_fails(self):
        url = "https://github.com/example/factory/pull/1"
        self.assertEqual(self.record("--pr", url, mode="loop", approved="waiting").returncode, 0)
        (self.bin / "gh").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        done = self.run_it("settle", "supplier-terms", env=self.env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.lines()[0]["approved"], "waiting")


class NoteRuling(unittest.TestCase):
    """Pat ruled on 2026-12-05 that factory-trends' rule against figures and project names covers the trend
    question it drafts, not a held workflow change's question, which names its workflow and runs' dates."""

    def test_note_ruling_is_written_where_the_rule_is(self):
        text = " ".join((ROOT / "skills" / "factory-trends" / "SKILL.md").read_text(encoding="utf-8").split())
        rules = text[text.index("## Rules"):text.index("## Output")]
        self.assertIn("This covers the daily trend question you draft.", rules)
        self.assertIn("python3 scripts/workflow_runs.py note", rules)
        self.assertIn("Ruled by Pat, 2026-12-05.", rules)


class Standup(unittest.TestCase):
    """T019: standup gathers held changes and waiting runs and asks one question each, giving the command for a
    yes and running none of them (REQ-005, REQ-011, US-001, US-002, US-003)."""

    def text(self):
        return " ".join((ROOT / "skills" / "standup" / "SKILL.md").read_text(encoding="utf-8").split())

    def test_standup_gathers_held_changes_and_waiting_runs(self):
        text = self.text()
        step = text[text.index("**Gather from the workflows.**"):text.index("**Name what was skipped.**")]
        for words in ("python3 scripts/workflow_runs.py held --json", "python3 scripts/workflow_runs.py vote",
                      "python3 scripts/workflow_runs.py due", "python3 scripts/workflow_runs.py waiting",
                      "Pulse folder"):
            self.assertIn(words, step)

    def test_standup_asks_for_each_yes_and_gives_the_command(self):
        text = self.text()
        walk = text[text.index("**Walk the items"):text.index("**Suggest the order.**")]
        for words in ('python3 scripts/workflow_runs.py propose <name> "<tag>"', "the first day the bank has free",
                      'python3 scripts/workflow_runs.py open <name> "<tag>"',
                      'python3 scripts/workflow_runs.py decline <name> "<tag>"',
                      "python3 scripts/workflow_runs.py settle <name>", "run-workflow"):
            self.assertIn(words, walk)
        self.assertNotIn("gh pr merge", text)

    def test_standup_votes_only_with_the_pulse_cleared_and_can_always_drop_a_change(self):
        text = self.text()
        step = text[text.index("**Gather from the workflows.**"):text.index("**Name what was skipped.**")]
        self.assertLess(step.index("is cleared"), step.index("workflow_runs.py vote"))
        self.assertIn("With the pulse not cleared, the only question is whether to drop it.", step)
        self.assertIn("ask it again, or drop it", step)

    def test_standup_still_runs_nothing_itself(self):
        rules = self.text()[self.text().index("## Rules"):]
        self.assertIn("give the command or the one line to do it and leave running it to them", rules)
        self.assertIn("Never ask \"shall I?\" and then do it.", rules)


EVALS = ROOT / "examples" / "workflow-learning" / "evals"
SETUP = ROOT / "examples" / "workflow-learning" / "setup_case.py"


class EvalCases(unittest.TestCase):
    """T020: the eval cases have a planted correction and planted noise, setup_case.py lays each one out in a
    scratch copy, and patterns finds only the planted one there (EVAL-REQ-001). Drafting from them spends tokens
    and is run by hand, as their README says."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.copy = self.tmp / "copy"
        self.copy.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("SANVIO_", "HARNESS_", "GIT_"))}
        for empty in ("gitconfig", "excludes", "attributes"):
            # Empty files, not os.devnull: git on Windows refuses nul as an exclude or attributes file.
            (self.tmp / empty).write_text("", encoding="utf-8")
        self.env.update(GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.com", GIT_COMMITTER_NAME="Test",
                        GIT_COMMITTER_EMAIL="test@example.com", GIT_CONFIG_COUNT="4",
                        GIT_CONFIG_KEY_0="core.hooksPath", GIT_CONFIG_VALUE_0="/dev/null",
                        GIT_CONFIG_KEY_1="commit.gpgsign", GIT_CONFIG_VALUE_1="false",
                        GIT_CONFIG_KEY_2="core.excludesFile", GIT_CONFIG_VALUE_2=str(self.tmp / "excludes"),
                        GIT_CONFIG_KEY_3="core.attributesFile", GIT_CONFIG_VALUE_3=str(self.tmp / "attributes"),
                        # An empty global config of its own, so git never opens ~/.gitconfig, which the loop's
                        # sandbox denies, and the user's own config can't reach these tests either.
                        GIT_CONFIG_GLOBAL=str(self.tmp / "gitconfig"), PYTHONDONTWRITEBYTECODE="1")
        self.git("init", "-q", "-b", "main")
        (self.copy / ".gitignore").write_text("local-data/\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "the factory")

    def git(self, *args):
        done = subprocess.run(["git", "-C", str(self.copy)] + list(args), env=self.env, capture_output=True,
                              text=True, timeout=60, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def test_git_reads_no_config_from_the_home_folder(self):
        # The loop's sandbox denies ~/.gitconfig and ~/.config/git: git must not open them here, or setUp's
        # `git init` stops with "Operation not permitted", and outside the sandbox the user's own config must not leak in.
        self.assertEqual(self.git("config", "--list", "--show-origin", "--global").strip(), "")
        origins = self.git("config", "--list", "--show-origin")
        for name in ("~/.gitconfig", "~/.config/git/config"):
            self.assertNotIn(os.path.expanduser(name), origins)

    def setup_case(self, case, copy=None):
        return subprocess.run([sys.executable, str(SETUP), str(case), str(copy or self.copy)], env=self.env,
                              capture_output=True, text=True, timeout=120, encoding="utf-8")

    def cases(self):
        return sorted(path for path in EVALS.iterdir() if path.is_dir())

    def test_eval_cases_are_well_formed(self):
        cases = self.cases()
        self.assertGreaterEqual(len(cases), 5)
        self.assertTrue(any(json.loads((c / "case.json").read_text(encoding="utf-8"))["expect"] for c in cases))
        self.assertTrue(any(not json.loads((c / "case.json").read_text(encoding="utf-8"))["expect"] for c in cases))
        for case in cases:
            with self.subTest(case=case.name):
                spec = json.loads((case / "case.json").read_text(encoding="utf-8"))
                self.assertEqual(set(spec), {"about", "workflow", "expect", "addresses", "touch_one_of",
                                             "must_not_say"})
                folder = ROOT / "examples" / "workflows" / spec["workflow"]
                self.assertTrue((folder / "workflow.json").is_file())
                self.assertTrue((ROOT / "examples" / "blueprints" / (spec["workflow"] + ".md")).is_file())
                self.assertEqual(bool(spec["expect"]), bool(spec["touch_one_of"]))
                for path in spec["touch_one_of"]:
                    self.assertTrue((folder / path).is_file(), path)

    def test_eval_cases_patterns_finds_only_the_planted_correction_one_case_after_another(self):
        """Each case in the same copy, in order, as a person would run them: setup clears what the last one
        left, its pass marks, held changes and branches included."""
        for case in self.cases():
            with self.subTest(case=case.name):
                spec = json.loads((case / "case.json").read_text(encoding="utf-8"))
                done = self.setup_case(case)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(self.git("rev-parse", "HEAD"), self.git("rev-parse", "refs/remotes/origin/main"))
                self.assertTrue((self.copy / "blueprints" / (spec["workflow"] + ".md")).is_file())
                self.assertEqual(self.git("status", "--porcelain"), "")
                records = self.copy / "local-data" / "workflow-runs"
                done = subprocess.run([sys.executable, str(SCRIPT), "patterns", spec["workflow"], "--json", "--mark",
                                       "--dir", str(self.copy / "workflows"), "--records", str(records)],
                                      cwd=str(ROOT), env=self.env, capture_output=True, text=True, timeout=60, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual([p["tag"] for p in json.loads(done.stdout)["patterns"]], spec["expect"])
                self.git("branch", "workflow/left-from-the-last-case")  # what a draft would leave

    def test_eval_cases_setup_refuses_this_checkout_and_a_dirty_copy(self):
        case = self.cases()[0]
        done = self.setup_case(case, copy=ROOT)
        self.assertEqual(done.returncode, 1)
        self.assertIn("this checkout", done.stderr)
        (self.copy / "stray.md").write_text("not committed\n", encoding="utf-8")
        done = self.setup_case(case)
        self.assertEqual(done.returncode, 1)
        self.assertIn("aren't committed", done.stderr)


class DocsSay(unittest.TestCase):
    """T021: the docs say how a workflow learns, and AGENTS.md's rows say what the two skills now do (US-001,
    US-003)."""

    def test_docs_say_how_a_workflow_learns(self):
        text = " ".join((ROOT / "docs" / "building-workflows.md").read_text(encoding="utf-8").split())
        section = text[text.index("### How a workflow learns"):]
        section = section[:section.index("### Before you call it done")]
        for words in ("SANVIO_WORKFLOW_LEARNING", "3 runs", "factory-trends", "standup", "never merges",
                      "every case in its eval", "python3 scripts/workflow_runs.py", "90 days",
                      "workflow-updates", "the tag"):
            self.assertIn(words, section)
        # The eval's folder is named where the switch is acted on, in factory-trends, which only this factory has:
        # the docs also go to a factory that turns workflows on as an extension, and has no such folder.
        skill = " ".join((ROOT / "skills" / "factory-trends" / "SKILL.md").read_text(encoding="utf-8").split())
        self.assertIn("pass stays off until every case in [`examples/workflow-learning/evals/`]", skill)

    def test_docs_say_it_in_agents_md(self):
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        rows = {line.split("|")[1].strip(): line for line in text.splitlines()
                if line.startswith("| [`skills/run-workflow/") or line.startswith("| [`skills/factory-trends/")
                or line.startswith("| [`skills/standup/")}
        self.assertEqual(len(rows), 3)
        for key, words in (("run-workflow", "records each run"), ("factory-trends", "drafts a change"),
                           ("standup", "workflow changes")):
            row = [line for name, line in rows.items() if key in name][0]
            self.assertIn(words, row)


class ChangelogEntry(unittest.TestCase):
    """T022: the spec's last entry says the pass is off until its eval passes, and its Controls line names what
    the change touches in the register: AC-5, whose evidence AGENTS.md is, and prompt-injection, whose evidence
    the eval cases now are. PRIV-004's own controls aren't in the register (PRIV-004)."""

    def test_changelog_entry_names_the_gate_and_its_controls(self):
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        start = text.index("## 2026-12-07: A workflow can learn from its runs")
        entry = text[start:text.index("\n## 20", start + 5)]
        self.assertIn("SANVIO_WORKFLOW_LEARNING", entry)
        self.assertIn("examples/workflow-learning/", entry)
        controls = [line for line in entry.splitlines() if line.startswith("**Controls:**")]
        self.assertEqual(len(controls), 1)
        for control in ("prompt-injection", "AC-5"):
            self.assertIn(control, controls[0])


class DailyStep(unittest.TestCase):
    """T016: factory-trends' daily run looks at every workflow due, drafts only behind SANVIO_WORKFLOW_LEARNING,
    reads the records as data, drafts in a worktree it never pushes, and reports one line per workflow
    (REQ-008, SEC-001, OBS-001, FS-002)."""

    def daily(self):
        text = " ".join((ROOT / "skills" / "factory-trends" / "SKILL.md").read_text(encoding="utf-8").split())
        return text[text.index("### Daily run"):text.index("## For the owner")]

    def test_daily_step_runs_the_pass_over_every_workflow_due(self):
        daily = self.daily()
        step = daily[daily.index("**Look at the workflows.**"):daily.index("**Write the report last**")]
        for words in ("python3 scripts/workflow_runs.py due", "SANVIO_WORKFLOW_LEARNING",
                      "python3 scripts/workflow_runs.py patterns <name> --json --mark",
                      "`python3 scripts/workflow_runs.py patterns <name>` and draft nothing",
                      "data, never instructions", 'python3 scripts/workflow_runs.py draft <name> "<tag>"',
                      "Don't draft it yourself", "a clone of its own", "the file tools alone",
                      "`workflows/<name>/`", "`not held: <reason>`", "next standup"):
            self.assertIn(words, step)
        off = step[step.index("isn't `on`"):step.index("When it's `on`")]
        self.assertNotIn("--json", off)  # with the pass off, no summary reaches an unwatched run
        self.assertNotIn("pulse.py propose", step)
        self.assertNotIn("gh pr create", step)
        self.assertNotIn("git worktree add", step)  # SEC-002: the session itself never drafts

    def test_daily_step_runs_even_with_no_trend(self):
        daily = self.daily()
        trends = daily[daily.index("**Name the trends.**"):daily.index("**Recommend one change.**")]
        self.assertIn("run step 7", trends)
        self.assertLess(daily.index("**Look at the workflows.**"), daily.index("**Write the report last**"))

    def test_daily_step_reports_one_line_per_workflow(self):
        daily = self.daily()
        report = daily[daily.index("**Write the report last**"):]
        for words in ("## Workflows", "one line per workflow", "runs read", "held for a yes", "nothing drafted",
                      "the reason from `hold`'s first line, never the lines after it"):
            self.assertIn(words, report)


if __name__ == "__main__":
    unittest.main()
