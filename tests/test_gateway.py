"""scripts/gateway.py: one way in and one way out for a caller's jobs (SPEC-007)."""
import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import gateway  # noqa: E402 (after the sys.path line above)

T0 = datetime(2026, 12, 21, 9, 0, 0)


class Gate(unittest.TestCase):
    """A gateway whose state folder is a temporary one, with a clock the test moves."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.calls = Path(tmp.name) / ".loop" / "calls"
        self.now = T0
        for patch in (mock.patch.object(gateway, "CALLS", self.calls),
                      mock.patch.object(gateway, "clock", lambda: self.now),
                      mock.patch.dict(os.environ, {}, clear=False)):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop("SANVIO_HOLD", None)
        os.environ.pop("SANVIO_KEEP_DAYS", None)

    def later(self, **kw):
        self.now += timedelta(**kw)

    def log(self, job="report"):
        path = self.calls / (job + ".jsonl")
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def state(self, job="report"):
        return json.loads((self.calls / (job + ".json")).read_text())

    def invoke(self, door="chat", job="report", **kw):
        return gateway.invoke("workflows", job, door, **kw)


class InvokeAndFinish(Gate):
    def test_invoke_opens_one_request_and_finish_closes_it_with_one_line(self):
        for door, request in (("chat", None), ("loop", "acme/app#12:1"), ("schedule", "report:mon 08:00:t")):
            with self.subTest(door=door):
                run = self.invoke(door, request=request)
                self.assertEqual(list(self.state()["open"]), [run])
                self.later(minutes=3)
                gateway.finish(run)
                self.assertEqual(self.state()["open"], {})
                line = self.log()[-1]
                self.assertEqual((line["run"], line["door"], line["outcome"], line["caller"]),
                                 (run, door, "done", "workflows"))
                self.assertEqual(line["minutes"], 3.0)
        self.assertEqual(len(self.log()), 3)

    def test_the_run_id_is_the_job_and_the_time(self):
        self.assertEqual(self.invoke(), "report-20261221T090000000000")

    def test_who_asked_is_kept_for_each_door(self):
        with mock.patch.object(gateway.getpass, "getuser", return_value="pat"):
            run = self.invoke()
        self.assertEqual(self.state()["open"][run]["asked_by"], "pat")
        gateway.finish(run)
        run = self.invoke("loop", request="acme/app#12:1")
        self.assertEqual(self.state()["open"][run]["asked_by"], "acme/app#12:1")
        gateway.finish(run)
        run = self.invoke("chat", parent="intake-20261221T080000000000", request="intake-x:report")
        self.assertEqual(self.state()["open"][run]["asked_by"], "intake-20261221T080000000000")

    def test_a_failed_outcome_and_fields_are_recorded(self):
        run = self.invoke()
        gateway.finish(run, "failed", {"gate": "fail"})
        self.assertEqual((self.log()[-1]["outcome"], self.log()[-1]["fields"]), ("failed", {"gate": "fail"}))

    def test_finish_refuses_an_unknown_run_and_writes_nothing(self):
        with self.assertRaisesRegex(gateway.Refused, "no open run report-1"):
            gateway.finish("report-1")
        self.assertEqual(self.log(), [])

    def test_finish_refuses_a_run_closed_twice(self):
        run = self.invoke()
        gateway.finish(run)
        with self.assertRaisesRegex(gateway.Refused, "already closed"):
            gateway.finish(run)
        self.assertEqual(len(self.log()), 1)

    def test_a_bad_job_name_or_door_is_refused_with_no_line(self):
        for job, door in (("../x", "chat"), ("Report", "chat"), ("report", "email")):
            with self.subTest(job=job, door=door), self.assertRaises(gateway.Refused):
                gateway.invoke("workflows", job, door)
        self.assertFalse(self.calls.exists() and any(self.calls.glob("*.jsonl")))


class RequestIds(Gate):
    def test_loop_and_schedule_need_a_request_id_and_write_no_line_without_one(self):
        for door in ("loop", "schedule"):
            with self.subTest(door=door), self.assertRaisesRegex(gateway.Refused, "needs a request id"):
                self.invoke(door)
        self.assertEqual(self.log(), [])

    def test_a_chat_call_gets_a_new_request_id_each_time(self):
        first = self.invoke()
        gateway.finish(first)
        self.later(seconds=1)
        second = self.invoke()
        self.assertNotEqual(self.log()[0]["request"], self.state()["open"][second]["request"])

    def test_a_duplicate_request_is_refused_naming_the_run_that_has_it(self):
        run = self.invoke("loop", request="acme/app#12:1")
        gateway.finish(run)
        self.later(minutes=1)
        with self.assertRaisesRegex(gateway.Refused, "duplicate.*" + run):
            self.invoke("loop", request="acme/app#12:1")
        line = self.log()[-1]
        self.assertEqual((line["outcome"], line["step"]), ("refused", "dedupe"))

    def test_an_open_request_is_a_duplicate_too(self):
        run = self.invoke("schedule", request="t1")
        with self.assertRaisesRegex(gateway.Refused, run):
            gateway.invoke("workflows", "report", "schedule", request="t1")

    def test_a_refused_request_can_be_retried(self):
        run = self.invoke()
        with self.assertRaises(gateway.Refused):
            self.invoke("loop", request="acme/app#12:1")
        gateway.finish(run)
        retry = self.invoke("loop", request="acme/app#12:1")
        self.assertIn(retry, self.state()["open"])


class OneRunAtATime(Gate):
    def test_a_second_run_of_the_same_job_is_refused_from_every_door(self):
        run = self.invoke("schedule", request="t1")
        for door, request in (("chat", None), ("loop", "acme/app#1:1")):
            with self.subTest(door=door), self.assertRaisesRegex(gateway.Refused, "already open.*" + run):
                self.invoke(door, request=request)
        self.assertEqual([line["step"] for line in self.log()], ["lock", "lock"])

    def test_another_job_runs_beside_it(self):
        self.invoke()
        self.assertTrue(gateway.invoke("workflows", "intake", "chat"))

    def test_a_run_past_the_timeout_is_closed_as_abandoned_and_the_new_one_starts(self):
        old = self.invoke()
        self.later(seconds=gateway.TIMEOUT + 1)
        new = self.invoke()
        self.assertEqual(list(self.state()["open"]), [new])
        line = self.log()[0]
        self.assertEqual((line["run"], line["outcome"]), (old, "abandoned"))
        with self.assertRaisesRegex(gateway.Refused, "closed as abandoned"):
            gateway.finish(old)

    def test_a_callers_timeout_is_used(self):
        self.invoke(timeout=60)
        self.later(seconds=61)
        self.invoke()
        self.assertEqual(self.log()[0]["outcome"], "abandoned")

    def expire_during_pre_invoke(self, result):
        def hook(entry, point, **kwargs):
            if point == "pre:invoke" and entry["request"] == "first":
                self.assertFalse((self.calls / "report.lock").exists())
                self.later(seconds=61)
                self.second = self.invoke("schedule", request="second")
                if isinstance(result, Exception):
                    raise result
                return result

        with mock.patch.object(gateway, "run_hooks", hook):
            with self.assertRaisesRegex(gateway.Refused, "closed.*pre:invoke"):
                self.invoke("schedule", request="first", timeout=60)
        self.assertEqual(list(self.state()["open"]), [self.second])
        gateway.finish(self.second)
        self.assertEqual([(line["request"], line["outcome"]) for line in self.log()],
                         [("first", "abandoned"), ("second", "done")])

    def test_a_late_hook_success_cannot_start_an_abandoned_run(self):
        self.expire_during_pre_invoke(None)

    def test_a_late_hook_block_cannot_refuse_an_abandoned_run_again(self):
        self.expire_during_pre_invoke("hook refused")

    def test_a_late_hook_error_cannot_fail_an_abandoned_run_again(self):
        self.expire_during_pre_invoke(ValueError("bad hook"))


class Policy(Gate):
    def test_the_callers_refusal_is_refused_and_recorded(self):
        def policy(job, door):
            return "it's retired" if job == "report" else None
        with self.assertRaisesRegex(gateway.Refused, "it's retired"):
            self.invoke(policy=policy)
        line = self.log()[-1]
        self.assertEqual((line["outcome"], line["step"]), ("refused", "policy"))
        self.assertEqual(self.state()["open"], {})

    def test_policy_comes_after_dedupe_and_before_the_lock(self):
        order = []
        run = self.invoke("loop", request="r1", policy=lambda j, d: order.append("policy"))
        gateway.finish(run)
        with self.assertRaises(gateway.Refused):
            self.invoke("loop", request="r1", policy=lambda j, d: order.append("policy"))
        self.assertEqual(order, ["policy"])


class Errors(Gate):
    def test_an_unexpected_error_names_the_step_and_still_records(self):
        def policy(job, door):
            raise ValueError("the secret input text")
        with self.assertRaises(gateway.Failed) as caught:
            self.invoke(policy=policy)
        self.assertIn("policy", str(caught.exception))
        self.assertNotIn("secret input", str(caught.exception))
        line = self.log()[-1]
        self.assertEqual((line["outcome"], line["step"]), ("failed", "policy"))


class Keeping(Gate):
    def finished_long_ago(self):
        run = self.invoke("loop", request="old")
        gateway.finish(run)
        self.later(days=91)
        gateway.finish(self.invoke())
        return run

    def test_finished_requests_and_lines_past_the_keep_days_are_pruned(self):
        self.finished_long_ago()
        self.assertNotIn("old", self.state()["done"])
        self.assertEqual(len(self.log()), 1)

    def test_keep_days_is_read_from_the_environment(self):
        os.environ["SANVIO_KEEP_DAYS"] = "200"
        self.finished_long_ago()
        self.assertIn("old", self.state()["done"])

    def test_a_keep_days_that_makes_no_sense_is_the_default(self):
        for value in ("0", "-5", "soon", " "):
            os.environ["SANVIO_KEEP_DAYS"] = value
            self.assertEqual(gateway.keep_days(), gateway.KEEP_DAYS, value)

    def test_a_very_long_keep_days_keeps_everything(self):
        os.environ["SANVIO_KEEP_DAYS"] = "9999999999"
        self.finished_long_ago()
        self.assertIn("old", self.state()["done"])

    def test_nothing_is_pruned_under_a_hold(self):
        os.environ["SANVIO_HOLD"] = "on"
        self.finished_long_ago()
        self.assertIn("old", self.state()["done"])
        self.assertEqual(len(self.log()), 2)


class HalfLine(Gate):
    """A power cut can leave half a line at the end of a job's call log (#145)."""
    HALF = b'{"asked_by": "pat", "calle'

    def setUp(self):
        super().setUp()
        gateway.finish(self.invoke())
        self.path = self.calls / "report.jsonl"
        self.aside = self.calls / "report.jsonl.bad"

    def invoke(self, *args, **kwargs):
        self.later(seconds=1)  # a run's id is the time it opened
        return super().invoke(*args, **kwargs)

    def said(self, call, *args, **kwargs):
        """(what the call returned, its lines on stderr)."""
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            found = call(*args, **kwargs)
        return found, err.getvalue().splitlines()

    def test_the_job_still_runs_and_the_half_line_is_moved_aside_with_one_warning(self):
        with open(self.path, "ab") as out:
            out.write(self.HALF)
        run, said = self.said(self.invoke)
        self.assertEqual(len(said), 1, said)
        self.assertTrue(said[0].startswith("WARN "), said)
        self.assertIn("report.jsonl.bad", said[0])
        self.assertNotIn("asked_by", said[0])
        self.assertEqual(self.said(gateway.finish, run), (None, []))
        self.assertEqual([line["outcome"] for line in self.log()], ["done", "done"])
        self.assertEqual(self.aside.read_bytes(), self.HALF + b"\n")

    def test_a_run_that_was_open_when_it_happened_finishes(self):
        run = self.invoke()
        with open(self.path, "ab") as out:
            out.write(self.HALF)
        _, said = self.said(gateway.finish, run)
        self.assertEqual(len(said), 1, said)
        self.assertEqual([line["run"] for line in self.log()][1:], [run])
        self.assertEqual(self.state()["open"], {})

    def test_other_lines_that_arent_one_of_its_own_are_moved_aside_too(self):
        good = self.path.read_bytes()
        bad = [b"\x00\x00\x00", b"[1]", b'{"run": "x"}', b'{"time": 5}', b"\xff\xfe", b"[" * 100_000]
        self.path.write_bytes(b"\n".join(bad) + b"\n\n" + good)
        _, said = self.said(self.invoke)
        self.assertEqual(len(said), 1, said)
        self.assertEqual(self.path.read_bytes(), good)
        self.assertEqual(self.aside.read_bytes(), b"\n".join(bad) + b"\n")

    def test_under_a_hold_nothing_moves_and_the_next_line_starts_on_its_own(self):
        os.environ["SANVIO_HOLD"] = "on"
        with open(self.path, "ab") as out:
            out.write(self.HALF)
        before = self.path.read_bytes()
        run, said = self.said(self.invoke)
        self.assertEqual((self.said(gateway.finish, run), said), ((None, []), []))
        after = self.path.read_bytes()
        self.assertTrue(after.startswith(before + b"\n"))
        self.assertEqual(json.loads(after.splitlines()[-1].decode())["run"], run)
        self.assertFalse(self.aside.exists())

    def test_what_was_moved_aside_goes_after_the_keep_days(self):
        self.aside.write_bytes(b"old\n")
        for days, there in ((89, True), (91, False)):
            when = (self.now - timedelta(days=days)).timestamp()
            os.utime(self.aside, (when, when))
            self.said(gateway.finish, self.invoke())
            self.assertEqual(self.aside.exists(), there)

    def test_a_finish_that_fails_partway_leaves_one_line_and_the_next_one_closes_the_run(self):
        for step in ("prune", "write_state"):
            with self.subTest(step=step):
                run = self.invoke()
                with mock.patch.object(gateway, step, side_effect=OSError("disk")), self.assertRaises(gateway.Failed):
                    gateway.finish(run)
                self.assertEqual(list(self.state()["open"]), [run])
                gateway.finish(run, "failed")
                self.assertEqual([line["outcome"] for line in self.log() if line["run"] == run], ["done"])
                self.assertEqual(self.state()["open"], {})
                self.assertIn({"run": run, "closed": self.now.isoformat(), "outcome": "done"},
                              list(self.state()["done"].values()))

    def test_a_retry_naming_another_outcome_says_which_one_the_log_has(self):
        run = self.invoke()
        with mock.patch.object(gateway, "write_state", side_effect=OSError("disk")), self.assertRaises(gateway.Failed):
            gateway.finish(run)
        _, said = self.said(gateway.finish, run, "failed")
        self.assertEqual(said, ["WARN {} was already logged as done, so it stays done".format(run)])

    def test_a_blocked_step_whose_state_write_fails_leaves_one_line(self):
        for close in ("finish", "sweep"):
            with self.subTest(close=close):
                run = self.invoke(steps=["draft"])
                with mock.patch.object(gateway, "run_hooks", return_value="blocked"), \
                        mock.patch.object(gateway, "write_state", side_effect=OSError("disk")), \
                        self.assertRaises((gateway.Failed, gateway.Refused, OSError)):
                    gateway.at(run, "pre:draft")
                self.assertEqual(list(self.state()["open"]), [run])
                if close == "finish":
                    self.said(gateway.finish, run, "failed")
                else:
                    self.later(minutes=31)
                    gateway.finish(self.invoke())
                self.assertEqual([line["outcome"] for line in self.log() if line["run"] == run], ["refused"])

    def test_a_blocked_step_tried_again_after_its_state_write_failed_leaves_one_line(self):
        run = self.invoke(steps=["draft"])
        with mock.patch.object(gateway, "run_hooks", return_value="blocked"):
            with mock.patch.object(gateway, "write_state", side_effect=OSError("disk")), self.assertRaises(OSError):
                gateway.at(run, "pre:draft")
            with self.assertRaisesRegex(gateway.Refused, "stopped: blocked"):
                gateway.at(run, "pre:draft")
        self.assertEqual([line["outcome"] for line in self.log() if line["run"] == run], ["refused"])
        self.assertEqual(self.state()["open"], {})

    def test_a_duplicate_refused_in_the_same_clock_tick_doesnt_stand_in_for_the_run(self):
        run = self.invoke("loop", request="twice")
        with self.assertRaisesRegex(gateway.Refused, "duplicate"):
            gateway.invoke("workflows", "report", "loop", request="twice")
        gateway.finish(run)
        self.assertEqual([line["outcome"] for line in self.log() if line["run"] == run], ["refused", "done"])

    def test_a_line_with_an_outcome_the_gateway_never_writes_isnt_taken_for_the_runs(self):
        run = self.invoke()
        request = self.state()["open"][run]["request"]
        with open(self.path, "a") as out:
            for outcome in ("\x1b[2Jfine", ["done"], None):
                out.write(json.dumps({"time": self.now.isoformat(), "run": run, "request": request,
                                      "outcome": outcome}) + "\n")
        self.assertEqual(self.said(gateway.finish, run), (None, []))
        self.assertEqual(self.log()[-1]["outcome"], "done")
        self.assertEqual([done["outcome"] for done in self.state()["done"].values()], ["done", "done"])

    def test_every_file_it_replaces_or_moves_lines_to_is_synced_first(self):
        with open(self.path, "ab") as out:
            out.write(self.HALF)
        done, real_replace, real_sync = [], gateway.os.replace, gateway.os.fsync

        def sync(handle):
            done.append("sync")
            real_sync(handle)

        def replace(source, target):
            done.append(Path(target).name)
            real_replace(source, target)
        with mock.patch.object(gateway.os, "fsync", sync), mock.patch.object(gateway.os, "replace", replace):
            self.said(gateway.finish, self.invoke())
        self.assertEqual(done[:3], ["sync", "sync", "report.jsonl"])  # the lines moved aside, then the log without them
        for before, name in zip(done, done[1:]):
            self.assertTrue(name == "sync" or before == "sync", done)

    def test_a_run_a_failed_finish_left_open_isnt_logged_again_as_abandoned(self):
        run = self.invoke()
        with mock.patch.object(gateway, "write_state", side_effect=OSError("disk")), self.assertRaises(gateway.Failed):
            gateway.finish(run)
        self.later(minutes=31)
        self.invoke()
        self.assertEqual([line["outcome"] for line in self.log() if line["run"] == run], ["done"])


class Hooks(Gate):
    """SPEC-007 T002: the factory's entries marked "for", a job's own, at the gateway's points and the caller's."""

    STEPS = ("draft", "gate")

    def setUp(self):
        super().setUp()
        self.root = self.calls.parent.parent
        self.config = self.root / "loop.json"
        self.factory = []
        patch = mock.patch.object(gateway, "CONFIG", self.config)
        patch.start()
        self.addCleanup(patch.stop)

    def hook(self, at, body="", **settings):
        script = self.root / "hook-{}.py".format(len(list(self.root.glob("hook-*.py"))))
        script.write_text("import json, sys, time\nevent = json.load(sys.stdin)\n"
                          "open({!r}, 'a').write(json.dumps(event) + chr(10))\n{}\n".format(
                              str(self.root / "seen.jsonl"), body))
        return dict({"at": at, "run": '"{}" "{}"'.format(sys.executable, script)}, **settings)

    def add(self, *entries):
        self.factory += list(entries)
        self.config.write_text(json.dumps({"hooks": self.factory}))

    def seen(self, at=None):
        path = self.root / "seen.jsonl"
        found = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        return [event for event in found if at in (None, event["at"])]

    def call(self, door="chat", **kw):
        return gateway.invoke("workflows", "report", door, steps=self.STEPS, **kw)

    def test_hooks_run_at_every_point_in_order_and_each_gets_the_same_keys(self):
        points = ["pre:request", "pre:invoke", "pre:draft", "post:draft", "pre:gate", "post:gate", "post:invoke",
                  "post:request"]
        self.add(*[self.hook(at, **{"for": "workflows"}) for at in points + ["pre:handoff"]])
        run = self.call(folder="/f/report")
        for step in ("draft", "gate"):
            gateway.at(run, "pre:" + step)
            gateway.at(run, "post:" + step, {"gate": "pass"} if step == "gate" else None)
        self.later(minutes=2)
        gateway.finish(run, fields={"gate": "pass"})
        child = gateway.invoke("workflows", "intake", "chat", request=run + ":intake", parent=run, steps=self.STEPS)
        self.assertEqual([event["at"] for event in self.seen()], points + ["pre:handoff", "pre:request", "pre:invoke"])
        self.assertEqual([(e["job"], e["parent"]) for e in self.seen("pre:handoff")], [("intake", run)])
        self.assertIn(child, json.loads((self.calls / "intake.json").read_text())["open"])
        keys = {"v", "at", "time", "caller", "job", "door", "run", "request", "parent", "outcome", "minutes",
                "fields", "folder"}
        for event in self.seen():
            self.assertEqual(set(event), keys, event["at"])
        for event in self.seen()[:len(points)]:
            self.assertEqual((event["run"], event["folder"], event["caller"]), (run, "/f/report", "workflows"))
        self.assertEqual(self.seen("post:gate")[0]["fields"], {"gate": "pass"})
        self.assertEqual(self.seen("post:request")[0]["outcome"], "done")
        self.assertIsNone(self.seen("pre:invoke")[0]["outcome"])

    def test_only_this_callers_and_this_jobs_entries_run(self):
        self.add(self.hook("pre:request", **{"for": "workflows"}), self.hook("pre:request", **{"for": "other"}),
                 self.hook("pre:request", **{"for": "workflows/intake"}), self.hook("pre:request"),
                 self.hook("pre:request", **{"for": "workflows/report"}))
        self.call()
        self.assertEqual(len(self.seen()), 2)

    def test_a_jobs_own_hooks_run_after_the_factorys_at_the_same_point(self):
        order = str(self.root / "order.txt")
        self.add(self.hook("pre:invoke", "open({!r}, 'a').write('factory')".format(order), **{"for": "workflows"}))
        self.call(job_hooks=[self.hook("pre:invoke", "open({!r}, 'a').write('job')".format(order))])
        self.assertEqual((self.root / "order.txt").read_text(), "factoryjob")

    def test_a_block_before_a_hand_off_stops_the_next_job(self):
        self.add(self.hook("pre:handoff", "sys.exit(3)", on_fail="block", **{"for": "workflows"}))
        with self.assertRaisesRegex(gateway.Refused, "pre:handoff"):
            gateway.invoke("workflows", "intake", "chat", request="p:intake", parent="report-1", steps=self.STEPS)
        line = json.loads((self.calls / "intake.jsonl").read_text())
        self.assertEqual((line["outcome"], line["step"]), ("refused", "pre:handoff"))

    def test_a_block_before_the_request_or_the_run_or_a_step_stops_it_and_records_where(self):
        for at in ("pre:request", "pre:invoke", "pre:draft"):
            with self.subTest(at=at):
                self.factory = []
                self.add(self.hook(at, "sys.exit(3)", on_fail="block", **{"for": "workflows"}))
                with self.assertRaisesRegex(gateway.Refused, "the {} hook failed".format(at)) as caught:
                    run = self.call()
                    gateway.at(run, at)
                self.assertNotIn("hook-", str(caught.exception))
                line = self.log()[-1]
                self.assertEqual((line["outcome"], line["step"]), ("refused", at))
                self.assertEqual(self.state()["open"], {})
                self.later(seconds=1)

    def test_a_failing_hook_that_may_not_block_only_warns(self):
        self.add(self.hook("post:draft", "sys.exit(2)", **{"for": "workflows"}))
        run = self.call()
        with mock.patch("sys.stderr") as err:
            self.assertIsNone(gateway.at(run, "post:draft"))
        self.assertIn("post:draft", "".join(c.args[0] for c in err.write.call_args_list))
        self.assertIn(run, self.state()["open"])

    def test_a_refusal_and_its_warning_name_the_point_and_the_run_and_never_the_command(self):
        """SEC-005: a caller may show both where other people read."""
        for number, (at, extra) in enumerate((("pre:handoff", {"parent": "a-1"}), ("pre:request", {}),
                                              ("pre:invoke", {}))):
            with self.subTest(at=at):
                self.factory = []
                self.add(dict(self.hook(at, "sys.exit(1)", on_fail="block"), **{"for": "workflows"}))
                self.now += timedelta(seconds=1)
                run = "report-" + self.now.strftime("%Y%m%dT%H%M%S%f")
                with mock.patch("sys.stderr", new_callable=io.StringIO) as said, \
                        self.assertRaises(gateway.Refused) as caught:
                    self.call(**extra)
                self.assertEqual(str(caught.exception), "{} stopped: the {} hook failed (exit 1)".format(run, at))
                self.assertIn("WARN the {} hook failed (exit 1)".format(at), said.getvalue())
                self.assertNotIn(sys.executable, said.getvalue())

    def test_bad_entries_are_refused_by_their_place_and_recorded(self):
        good = {"at": "pre:draft", "run": "true", "for": "workflows"}
        for bad, where in ((dict(good, at="during:draft"), "hooks entry 2"),
                           (dict(good, at="pre:lunch"), "hooks entry 2"),
                           (dict(good, at="post:draft", on_fail="block"), "hooks entry 2"),
                           (dict(good, extra=1), "hooks entry 2")):
            with self.subTest(bad=bad):
                self.factory = []
                self.add({"at": "pre:build", "run": "true"}, bad)
                with self.assertRaisesRegex(gateway.Refused, where):
                    self.call()
                self.assertEqual((self.log()[-1]["outcome"], self.log()[-1]["step"]), ("refused", "hooks"))
                self.later(seconds=1)

    def test_a_job_entry_may_add_but_never_carry_for_or_reset_a_factory_entry(self):
        factory = {"at": "pre:draft", "run": "scan", "on_fail": "block", "for": "workflows"}
        self.add(factory)
        for bad, said in (({"at": "pre:draft", "run": "scan", "on_fail": "warn"}, "changes the factory's"),
                          ({"at": "pre:draft", "run": "scan"}, "changes the factory's"),
                          (dict(factory), "unknown key")):
            with self.subTest(bad=bad), self.assertRaisesRegex(gateway.Refused, "job's hooks entry 1.*" + said):
                self.call(job_hooks=[bad])
            self.later(seconds=1)

    def test_a_during_hook_runs_beside_a_schedule_run_and_ends_with_it(self):
        self.add(self.hook("during:invoke", "time.sleep(30)", **{"for": "workflows"}))
        run = self.call("schedule", request="t1")
        with gateway.during(run):
            for _ in range(100):
                if self.seen():
                    break
                gateway.time.sleep(0.1)
        self.assertEqual([event["at"] for event in self.seen()], ["during:invoke"])

    def test_at_refuses_a_point_that_isnt_the_callers(self):
        run = self.call()
        for point in ("pre:review", "pre:request", "during:draft"):
            with self.subTest(point=point), self.assertRaises(gateway.Refused):
                gateway.at(run, point)

    def test_hooks_read_when_the_call_opens_are_the_ones_its_steps_run(self):
        self.add(self.hook("pre:draft", **{"for": "workflows"}))
        run = self.call()
        self.config.write_text(json.dumps({"hooks": []}))
        gateway.at(run, "pre:draft")
        self.assertEqual(len(self.seen()), 1)


class LinkedCheckout(unittest.TestCase):
    """A run in a checkout of its own, as the loop's are, gets the main folder's hooks, run from there."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.main, self.linked = Path(tmp.name).resolve() / "main", Path(tmp.name).resolve() / "linked"
        (self.main / "scripts").mkdir(parents=True)
        for name in ("gateway.py", "hooks.py"):
            (self.main / "scripts" / name).write_bytes((ROOT / "scripts" / name).read_bytes())
        self.hook("main")
        (self.main / ".gitignore").write_text("loop.json\n.loop/\n__pycache__/\n")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "factory")
        self.git("worktree", "add", "-q", "-b", "loop/issue-1", str(self.linked))
        (self.main / "loop.json").write_text(json.dumps({"hooks": [
            {"at": "pre:request", "for": "workflows", "run": '"{}" scripts/note.py'.format(sys.executable)}]}))

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test"] + list(args),
                       cwd=str(self.main), check=True, capture_output=True)

    def hook(self, whose, root=None):
        ((root or self.main) / "scripts" / "note.py").write_text(
            "import sys\nsys.stdin.read()\nopen({!r}, 'a').write({!r})\n".format(
                str(self.main.parent / "ran"), whose + " "))

    def invoke(self, root):
        env = {key: value for key, value in os.environ.items() if not key.startswith("SANVIO_")}
        return subprocess.run([sys.executable, str(root / "scripts" / "gateway.py"), "invoke", "report", "--caller",
                               "workflows", "--as", "chat"], cwd=str(root), env=env, capture_output=True, text=True)

    def ran(self):
        path = self.main.parent / "ran"
        return path.read_text().split() if path.exists() else []

    def test_the_main_folders_hooks_run_though_the_checkout_has_no_loop_json(self):
        done = self.invoke(self.linked)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(self.ran(), ["main"])
        self.assertTrue((self.linked / ".loop" / "calls" / "report.json").exists())  # its log is still its own
        self.assertFalse((self.main / ".loop").exists())

    def test_a_loop_json_or_a_hooks_script_changed_in_the_checkout_isnt_used(self):
        self.hook("linked", self.linked)
        (self.linked / "loop.json").write_text(json.dumps({"hooks": [
            {"at": "pre:request", "for": "workflows", "run": "exit 1", "on_fail": "block"}]}))
        self.assertEqual(self.invoke(self.linked).returncode, 0)
        self.assertEqual(self.ran(), ["main"])

    def test_the_main_folder_uses_its_own(self):
        self.assertEqual(self.invoke(self.main).returncode, 0)
        self.assertEqual(self.ran(), ["main"])

    def refused(self, checkout):
        done = self.invoke(checkout)
        self.assertEqual((done.returncode, done.stderr), (1, "this checkout's main folder can't be found, so its "
                                                             "hooks can't be read\n"))
        self.assertEqual(self.ran(), [])

    def test_a_checkout_whose_main_folder_cant_be_found_is_refused(self):
        (self.linked / ".git").unlink()  # Windows hides it, and won't open a hidden file to write over it
        (self.linked / ".git").write_text("not a link\n")
        self.refused(self.linked)

    def test_a_checkout_of_a_bare_repo_has_no_main_folder_so_its_refused(self):
        for bare in (".git", "factory.git"):  # the first looks like a main folder's, and its parent isn't one
            with self.subTest(bare=bare):
                home = self.main.parent / ("home-" + bare)
                self.git("clone", "-q", "--bare", str(self.main), str(home / bare))
                self.git("-C", str(home / bare), "worktree", "add", "-q", "--detach", str(home / "work"))
                (home / "work" / "loop.json").write_text((self.main / "loop.json").read_text())
                self.refused(home / "work")

    def test_a_checkout_of_a_repo_whose_git_folder_is_elsewhere_is_refused_and_its_main_folder_isnt(self):
        other = self.main.parent / "other"
        (self.main.parent / "kept").mkdir()
        self.git("clone", "-q", "--separate-git-dir", str(self.main.parent / "kept" / ".git"), str(self.main),
                 str(other))
        self.git("-C", str(other), "worktree", "add", "-q", "--detach", str(self.main.parent / "beside"))
        self.refused(self.main.parent / "beside")
        (other / "loop.json").write_text((self.main / "loop.json").read_text())
        self.assertEqual(self.invoke(other).returncode, 0)
        self.assertEqual(self.ran(), ["main"])


class Command(unittest.TestCase):
    def run_gateway(self, folder, *args):
        env = dict(os.environ, SANVIO_GATEWAY_CALLS=str(folder))
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "gateway.py")] + list(args),
                              capture_output=True, text=True, env=env)

    def test_invoke_prints_the_run_and_finish_closes_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            opened = self.run_gateway(tmp, "invoke", "report", "--caller", "workflows", "--as", "chat")
            self.assertEqual(opened.returncode, 0, opened.stderr)
            run = opened.stdout.split()[1]
            self.assertTrue(opened.stdout.startswith("run report-"))
            closed = self.run_gateway(tmp, "finish", run, "--field", "gate=pass")
            self.assertEqual(closed.returncode, 0, closed.stderr)
            line = json.loads((Path(tmp) / "report.jsonl").read_text())
            self.assertEqual(line["fields"], {"gate": "pass"})

    def test_a_refusal_is_one_line_and_exit_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            done = self.run_gateway(tmp, "invoke", "report", "--caller", "workflows", "--as", "loop")
            self.assertEqual(done.returncode, 1)
            self.assertEqual(len(done.stderr.strip().splitlines()), 1)


class Core(unittest.TestCase):
    def test_the_gateway_knows_no_caller(self):
        self.assertNotIn("workflow", (ROOT / "scripts" / "gateway.py").read_text().lower())


class TheSkeletonsCopy(unittest.TestCase):
    def test_the_gateway_is_the_skeletons_file_byte_for_byte(self):
        self.assertEqual(
            hashlib.sha256((ROOT / "scripts" / "gateway.py").read_bytes()).hexdigest(),
            "f07176b901b04c4ea2210cadfd49e249e9d2408b47311ff462bee8fdbdebc7b4",
            "scripts/gateway.py isn't the file Sanvio Factory Skeleton has at commit "
            "8746356360201bafa4bf63ddaf5714bd54e07eab. The two copies change together: make the change in both, "
            "then update this hash and commit.")


if __name__ == "__main__":
    unittest.main()
