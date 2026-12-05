"""Run with: python3 -m unittest discover -s tests

scripts/workflow_runs.py keeps one local record of each run of a workflow (SPEC-010), so a later pass can find a
correction that keeps coming back. These tests run it as the skills do, on a copy of an example workflow and a
records folder of their own, never the real local-data/.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "workflow_runs.py"
EXAMPLE = ROOT / "examples" / "workflows" / "supplier-terms"


class Runs(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.workflows = self.tmp / "workflows"
        shutil.copytree(EXAMPLE, self.workflows / "supplier-terms")
        self.records = self.tmp / "records"

    def run_it(self, *args, env=None):
        environ = {k: v for k, v in os.environ.items() if not k.startswith(("SANVIO_", "HARNESS_"))}
        environ.update(env or {})
        environ["PYTHONDONTWRITEBYTECODE"] = "1"
        return subprocess.run([sys.executable, str(SCRIPT)] + list(args) + ["--dir", str(self.workflows),
                                                                             "--records", str(self.records)],
                              cwd=str(ROOT), env=environ, capture_output=True, text=True, timeout=60)

    def lines(self, name="supplier-terms"):
        path = self.records / (name + ".jsonl")
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def record(self, *extra, mode="chat", gate="pass", approved="yes", env=None):
        return self.run_it("record", "supplier-terms", "--mode", mode, "--gate", gate, "--approved", approved,
                           *extra, env=env)

    def restricted(self):
        path = self.workflows / "supplier-terms" / "workflow.json"
        manifest = json.loads(path.read_text())
        manifest["restricted_data"] = "customer contracts"
        path.write_text(json.dumps(manifest))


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
        (out / "draft.md").write_text("Terms review. " + marker + "\n")
        (out / "approved.md").write_text("Terms review, approved. " + marker + "\n")
        done = self.record("--changed", "--summary", "Reworded the delivery clause", "--tag", "delivery clause",
                           "--confirmed")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn(marker, (self.records / "supplier-terms.jsonl").read_text())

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

    def test_approve_holds_a_restricted_workflows_summary_to_its_tag(self):
        self.record(mode="loop", approved="waiting")
        self.restricted()
        run = self.lines()[0]["run"]
        done = self.approve(run, "--approved", "yes", "--changed", "--summary", "Fixed the Acme total", "--tag",
                            "order total", "--confirmed")
        self.assertEqual(done.returncode, 1)
        self.assertEqual(self.lines()[0]["approved"], "waiting")



class Prune(Runs):
    """T005: records go after keep_days(), 90 by default, and none while SANVIO_HOLD is on (PRIV-001)."""

    def seed(self, name, *ages):
        self.records.mkdir(parents=True, exist_ok=True)
        with open(self.records / (name + ".jsonl"), "w") as out:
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
        text = (ROOT / "skills" / "run-workflow" / "SKILL.md").read_text()
        start = text.index("7. **Record the run.**")
        return text[start:text.index("\n## ", start)]

    def test_skill_records_the_run_after_asking_in_the_chat(self):
        step = self.step()
        for needed in ("python3 scripts/workflow_runs.py record <name> --mode <mode>", "--approved waiting",
                       "python3 scripts/workflow_runs.py approve", "--changed", "--summary", "--tag",
                       "--confirmed", "in the chat"):
            self.assertIn(needed, step)

    def test_skill_records_the_run_without_the_drafts_text(self):
        step = self.step()
        self.assertIn("never the draft's text", step)
        self.assertIn("restricted_data", step)



class Retention(unittest.TestCase):
    """T007: the run records have a row in the retention table (PRIV-001)."""

    def test_retention_row_names_the_records_their_90_days_and_what_removes_them(self):
        text = (ROOT / "steering" / "data-and-tools.md").read_text()
        table = text[text.index("## How long local records are kept"):]
        rows = [line for line in table.splitlines() if "local-data/workflow-runs/" in line]
        self.assertEqual(len(rows), 1, rows)
        self.assertIn("90 days", rows[0])
        self.assertIn("scripts/workflow_runs.py", rows[0])


if __name__ == "__main__":
    unittest.main()
