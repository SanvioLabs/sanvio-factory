"""Run with: python3 -m unittest discover -s tests"""
import contextlib
import datetime
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock
sys.path.append(str(Path(__file__).resolve().parent))  # tests/, for stand_ins: last, so nothing shadows
import stand_ins  # noqa: E402 (needs tests/ on the path first)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / ".claude" / "hooks"))
sys.path.insert(0, str(ROOT / "scripts"))
import export  # noqa: E402 (needs scripts/ on the path first)
import send_usage  # noqa: E402 (same reason)


# A heartbeat asks the machine's own claude for its login. Tests answer for it, so they never run the real one;
# the login tests call the real function, kept here.
REAL_CLAUDE_LOGIN = send_usage.claude_login


def setUpModule():
    patcher = mock.patch.object(send_usage, "claude_login", lambda: None)
    patcher.start()
    unittest.addModuleCleanup(patcher.stop)
import usage_log  # noqa: E402 (same reason)

PERSON = {"SANVIO_HEADLESS": "", "HARNESS_HEADLESS": "", "SANVIO_USAGE_LOG": "", "HARNESS_USAGE_LOG": ""}


def run_main(root, *args, **env):
    """send_usage's main in root, as a person's session: (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.dict(os.environ, dict(PERSON, **env)), contextlib.redirect_stdout(out), \
            contextlib.redirect_stderr(err):
        code = send_usage.main(list(args), root=root)
    return code, out.getvalue(), err.getvalue()


class OptInAndOut(unittest.TestCase):
    def run_main(self, root, *args, **env):
        return run_main(root, *args, **env)

    def test_opt_in_then_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code, out, _ = self.run_main(root, "--opt-in", "detailed")
            self.assertEqual(code, 0)
            self.assertIn("Detailed mode is on until", out)
            self.assertTrue(usage_log.detailed_path(root).exists())
            self.assertEqual(self.run_main(root, "--opt-out")[:2], (0, "Detailed mode is off.\n"))
            self.assertEqual(self.run_main(root, "--opt-out")[:2], (0, "Detailed mode wasn't on.\n"))

    def test_a_headless_run_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = self.run_main(Path(tmp), "--opt-in", "detailed", SANVIO_HEADLESS="1")
            self.assertEqual(code, 1)
            self.assertIn("headless", err)
            self.assertFalse(usage_log.detailed_path(Path(tmp)).exists())

    def test_it_needs_one_of_the_two(self):
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stderr(io.StringIO()):
                send_usage.main([], root=Path("."))


COMMAND = {"ts": "2026-11-21T09:00:00Z", "session": "s1", "verdict": "ran", "text": "git status", "redactions": 0}
AWS_STAND_IN = """#!/bin/sh
# Records its arguments and the body it was given, as the real CLI would upload it.
printf '%s\\n' "$@" > "$RECORD/argv"
while [ $# -gt 0 ]; do
  if [ "$1" = "--body" ]; then cp "$2" "$RECORD/body"; fi
  shift
done
exit ${AWS_EXIT:-0}
"""


class Sending(unittest.TestCase):
    """SPEC-004 REQ-009 to REQ-012 and REQ-020, OBS-001."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        self.root.mkdir()
        self.store = Path(self.tmp.name) / "store"
        patcher = mock.patch.dict(os.environ, PERSON)
        patcher.start()
        self.addCleanup(patcher.stop)

    def config(self, **cfg):
        cfg.setdefault("send", True)
        path = self.root / ".sanvio" / "export.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(cfg), encoding="utf-8")

    def folder(self, **extra):
        self.config(store={"kind": "folder", "path": str(self.store)}, node="bench", **extra)

    def bundle_file(self, mode="general", **changes):
        found = export.bundle(self.root, "2026-11-20", "2026-11-21")
        if mode == "detailed":
            found = dict(found, mode="detailed", commands=[COMMAND])
        found.update(changes)
        path = self.root / "export.json"
        path.write_text(json.dumps(found, indent=2) + "\n", encoding="utf-8")
        return path

    def sent(self):
        return sorted(str(p.relative_to(self.store)) for p in self.store.rglob("*.json")) if self.store.exists() else []

    def log_events(self):
        path = usage_log.log_path(self.root)
        return [json.loads(l)["event"] for l in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def test_a_folder_store_gets_the_files_exact_bytes_under_incoming(self):
        self.folder()
        path = self.bundle_file()
        keys = send_usage.send_file(self.root, path)
        bundle = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(keys, ["incoming/bench/{}/general/{}.json".format(bundle["user"], bundle["bundle_id"])])
        self.assertEqual((self.store / keys[0]).read_bytes(), path.read_bytes())
        self.assertEqual(self.log_events(), ["export_sent"])
        self.assertEqual(json.loads((self.root / ".sanvio" / "usage" / "last-send").read_text(encoding="utf-8"))["mode"], "general")

    def test_a_bundle_with_a_runs_steps_lands_byte_for_byte_and_one_without_is_sent_too(self):
        self.folder()
        run = {"v": 2, "run": "4-2026-11-20T09:00:00", "issue": 4, "project": None, "started": "2026-11-20T09:00:00",
               "ended": "2026-11-20T10:00:00", "outcome": "pr", "rounds": 1, "tests": ["passed"],
               "verdicts": ["PASS"], "tokens": 100, "cost_usd": 0.1, "agent": "claude", "reviewer": "claude"}
        steps = [["SHAPE", "2026-11-20T09:00:00"], ["BUILD", "2026-11-20T09:05:00"], ["SCALE", "2026-11-20T09:55:00"]]
        history = self.root / ".loop" / "history.jsonl"
        history.parent.mkdir(parents=True, exist_ok=True)
        for lines, has_steps in (([dict(run, steps=steps)], True), ([run], False)):
            with self.subTest(has_steps=has_steps):
                history.write_text("".join(json.dumps(l) + "\n" for l in lines), encoding="utf-8")
                path = self.bundle_file()
                self.assertEqual("steps" in json.loads(path.read_text(encoding="utf-8"))["loop"][0], has_steps)
                keys = send_usage.send_file(self.root, path)
                self.assertEqual((self.store / keys[0]).read_bytes(), path.read_bytes())

    def test_an_extra_key_is_refused_and_nothing_lands(self):
        self.folder()
        path = self.bundle_file(title="Fix the payments bug for Acme")
        with self.assertRaises(send_usage.Refused):
            send_usage.send_file(self.root, path)
        self.assertEqual(self.sent(), [])
        self.assertEqual(self.log_events(), ["export_refused"])

    def test_a_command_a_second_scrub_would_change_is_refused(self):
        self.folder()
        token = "gh" + "p_" + "a1B2c3D4e5" * 4
        path = self.bundle_file("detailed")
        bundle = json.loads(path.read_text(encoding="utf-8"))
        bundle["commands"][0]["text"] = "git push " + token
        path.write_text(json.dumps(bundle), encoding="utf-8")
        with self.assertRaises(send_usage.Refused) as caught:
            send_usage.send_file(self.root, path)
        self.assertNotIn(token, str(caught.exception))
        self.assertEqual(self.sent(), [])

    def test_a_clean_detailed_bundle_lands_under_detailed(self):
        self.folder()
        keys = send_usage.send_file(self.root, self.bundle_file("detailed"))
        self.assertIn("/detailed/", keys[0])

    def test_with_no_store_nothing_opens_a_connection_or_a_process(self):
        self.config()
        path = self.bundle_file()
        def refuse(*args, **kwargs):
            raise AssertionError("opened a connection or a process")
        with mock.patch.object(socket, "socket", refuse), mock.patch.object(subprocess, "run", refuse), \
                mock.patch.object(subprocess, "Popen", refuse):
            code, _, err = run_main(self.root, str(path))
        self.assertEqual(code, 1)
        self.assertIn("no store is configured", err)

    def test_sending_off_sends_nothing_from_any_entry_point(self):
        """The send flag: absent or false, nothing leaves the machine, whatever the store says."""
        for flag in ({"send": False}, {"send": None}, {"send": "true"}, {}):
            with self.subTest(flag=flag):
                path = self.root / ".sanvio" / "export.json"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(dict({"store": {"kind": "s3", "bucket": "b", "profile": "p"},
                                                 "node": "bench", "auto": True}, **flag)), encoding="utf-8")
                bundle = self.bundle_file()
                def refuse(*args, **kwargs):
                    raise AssertionError("opened a connection or a process")
                with mock.patch.object(socket, "socket", refuse), mock.patch.object(subprocess, "run", refuse), \
                        mock.patch.object(subprocess, "Popen", refuse):
                    for args, code in (((str(bundle),), 1), (("--auto",), 0), (("--heartbeat",), 0)):
                        got, out, err = run_main(self.root, *args)
                        self.assertEqual(got, code, args)
                        self.assertIn("sending is off", out + err)
                    with self.assertRaises(send_usage.Off):
                        send_usage.send_file(self.root, bundle)
                self.assertEqual(self.log_events(), [], "a machine switched off logs no refusal")

    def test_sending_on_with_a_folder_store_sends(self):
        self.folder()
        keys = send_usage.send_file(self.root, self.bundle_file())
        self.assertEqual(len(keys), 1)
        self.config(store={"kind": "folder", "path": str(self.store)}, node="bench", send=False)
        with self.assertRaises(send_usage.Off):
            send_usage.send_file(self.root, self.bundle_file())
        self.assertEqual(len(self.sent()), 1)

    def test_auto_needs_the_switch_and_sends_two_general_days(self):
        self.folder()
        with self.assertRaises(send_usage.Refused):
            send_usage.send_auto(self.root, datetime.date(2026, 11, 21))
        self.folder(auto=True)
        keys = send_usage.send_auto(self.root, datetime.date(2026, 11, 21))
        self.assertEqual(len(keys), 2)
        days = sorted(json.loads((self.store / k).read_text(encoding="utf-8"))["period"]["first"] for k in keys)
        self.assertEqual(days, ["2026-11-20", "2026-11-21"])
        self.assertTrue(all("/general/" in k for k in keys))

    def test_auto_never_sends_detailed_even_while_it_is_on(self):
        self.folder(auto=True)
        usage_log.opt_in(self.root)
        keys = send_usage.send_auto(self.root)
        self.assertFalse(any("/detailed/" in k for k in keys))

    def test_an_s3_store_goes_through_the_cli_profile_with_the_files_bytes(self):
        record = Path(self.tmp.name) / "record"
        record.mkdir()
        bin_dir = Path(self.tmp.name) / "bin"
        bin_dir.mkdir()
        stand_ins.skip_on_windows("aws")  # the store's upload starts aws by name
        stand_ins.install(bin_dir, "aws", AWS_STAND_IN, test=self)
        self.config(store={"kind": "s3", "bucket": "b", "prefix": "team", "profile": "usage-writer",
                           "region": "us-east-2", "detailed_key": "alias/usage-detailed"}, node="bench")
        path = self.bundle_file("detailed")
        env = {"PATH": str(bin_dir) + os.pathsep + os.environ["PATH"], "RECORD": str(record)}
        with mock.patch.dict(os.environ, env):
            keys = send_usage.send_file(self.root, path)
        argv = (record / "argv").read_text(encoding="utf-8").split("\n")
        self.assertEqual(argv[:3], ["s3api", "put-object", "--bucket"])
        self.assertIn("usage-writer", argv)
        self.assertIn("alias/usage-detailed", argv)
        self.assertTrue(keys[0].startswith("team/incoming/bench/"))
        self.assertEqual((record / "body").read_bytes(), path.read_bytes())

    def test_a_refusing_store_is_reported_and_logged(self):
        bin_dir = Path(self.tmp.name) / "bin"
        bin_dir.mkdir()
        stand_ins.skip_on_windows("aws")
        stand_ins.install(bin_dir, "aws", "#!/bin/sh\necho 'An error occurred (AccessDenied)' >&2\nexit 254\n", test=self)
        self.config(store={"kind": "s3", "bucket": "b", "profile": "p"}, node="bench")
        with mock.patch.dict(os.environ, {"PATH": str(bin_dir) + os.pathsep + os.environ["PATH"]}):
            with self.assertRaises(send_usage.Refused) as caught:
                send_usage.send_file(self.root, self.bundle_file())
        self.assertIn("AccessDenied", str(caught.exception))
        self.assertEqual(self.log_events(), ["export_refused"])


    def test_a_folder_it_cannot_write_is_refused_and_logged(self):
        self.store.parent.mkdir(parents=True, exist_ok=True)
        self.store.write_text("a file, not a folder", encoding="utf-8")
        self.folder()
        with self.assertRaises(send_usage.Refused):
            send_usage.send_file(self.root, self.bundle_file())
        self.assertEqual(self.log_events(), ["export_refused"])

    def test_a_file_that_is_not_an_object_is_refused_and_logged(self):
        self.folder()
        path = self.root / "export.json"
        path.write_text("[]", encoding="utf-8")
        with self.assertRaises(send_usage.Refused):
            send_usage.send_file(self.root, path)
        self.assertEqual(self.log_events(), ["export_refused"])

    def test_each_send_says_where_it_went(self):
        self.folder()
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            self.assertEqual(send_usage.main([str(self.bundle_file())], root=self.root), 0)
        self.assertIn("To: the folder " + str(self.store), out.getvalue())

    def test_an_abbreviated_flag_is_refused(self):
        with mock.patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit):
            send_usage.main(["--opt-i", "detailed"], root=self.root)
        self.assertFalse(usage_log.detailed_path(self.root).exists())

    def test_a_node_name_is_made_safe_in_the_bundle_and_the_key(self):
        self.config(store={"kind": "folder", "path": str(self.store)}, node="Bench Mac's")
        (key,) = send_usage.send_file(self.root, self.bundle_file())
        self.assertTrue(key.startswith("incoming/Bench_Mac_s/"), key)
        self.assertEqual(json.loads((self.store / key).read_text(encoding="utf-8"))["node"], "Bench_Mac_s")


class ClaudeLogin(unittest.TestCase):
    """RQ-11: the machine's Claude plan from `claude auth status`, and a loop's last model from its usage records."""

    def folder(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)

    def fake_claude(self, status, code=0):
        stand_ins.skip_on_windows("claude")  # the login check runs the claude shutil.which gives it
        folder = self.folder()
        exe = folder / "claude"
        (folder / "status.json").write_text(json.dumps(status), encoding="utf-8")
        return str(stand_ins.install(exe.parent, exe.name, "#!/bin/sh\ncat '{}'\nexit {}\n".format(folder / "status.json",
                                                                                                    code), test=self))

    def login(self, status):
        with mock.patch.object(send_usage.shutil, "which", lambda name: self.fake_claude(status)):
            return REAL_CLAUDE_LOGIN()

    def test_only_the_method_plan_and_tier_leave_the_machine(self):
        got = self.login({"loggedIn": True, "authMethod": "claude.ai", "email": "someone@example.com",
                          "orgId": "8941d022-0000", "orgName": "someone@example.com's Organization",
                          "subscriptionType": "max", "planTier": "max_20x"})
        self.assertEqual(got, {"method": "claude.ai", "plan": "max", "tier": "max_20x"})
        beat = {"v": send_usage.usage_shape.V, "kind": "heartbeat", "node": "pi-1", "ts": "2026-12-05T10:00:00Z",
                "factory": {"commit": None, "changelog": None}, "loops": [], "claude": got}
        self.assertEqual(send_usage.usage_shape.problems(beat), [])
        self.assertTrue(send_usage.usage_shape.problems(dict(beat, claude=dict(got, plan="someone@example.com"))))
        self.assertEqual(self.login({"loggedIn": True, "authMethod": "claude.ai", "subscriptionType": "team",
                                     "planTier": "other"})["plan"], "team")

    def test_no_login_or_an_odd_answer_sends_nothing_of_it(self):
        self.assertIsNone(self.login({"loggedIn": False, "authMethod": "claude.ai", "subscriptionType": "max"}))
        self.assertIsNone(self.login({"loggedIn": True}))
        # a value off the shape's form is left out, never sent as it came
        self.assertEqual(self.login({"loggedIn": True, "authMethod": "claude.ai", "subscriptionType": "a b@c.d"}),
                         {"method": "claude.ai", "plan": None, "tier": None})

    def test_no_claude_anywhere_is_none(self):
        with mock.patch.object(send_usage.shutil, "which", lambda name: None), \
                mock.patch.object(send_usage, "CLAUDE_PLACES", ()):
            self.assertIsNone(REAL_CLAUDE_LOGIN())

    def test_a_loops_last_model_is_its_newest_usage_records(self):
        folder = self.folder()
        self.assertIsNone(send_usage.last_model(folder))
        for n, entries, when in ((1, [{"model": "claude-sonnet-5-5"}], 100), (2, [{"model": "claude-opus-5-5"},
                                                                               {"cost_usd": 1}], 200)):
            path = folder / "issue-{}".format(n) / "usage.json"
            path.parent.mkdir()
            path.write_text(json.dumps(entries), encoding="utf-8")
            os.utime(path, (when, when))
        self.assertEqual(send_usage.last_model(folder), "claude-opus-5-5")
        (folder / "issue-2" / "usage.json").write_text(json.dumps([{"model": "not a model name!"}]), encoding="utf-8")
        os.utime(folder / "issue-2" / "usage.json", (300, 300))
        self.assertEqual(send_usage.last_model(folder), "claude-sonnet-5-5")


class Heartbeat(unittest.TestCase):
    """SPEC-004 REQ-012: alive, waiting, the issue in progress; an unlisted project only alive and waiting."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def state(self, folder, alive, queue, rows):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "status.json").write_text(json.dumps({"queue": queue, "issues": rows}), encoding="utf-8")
        (folder / "lock").write_text(str(os.getpid() if alive else 999999), encoding="utf-8")

    def test_live_and_dead_loops_and_no_titles(self):
        (self.root / "loop.json").write_text(json.dumps({"max_issue_tokens": 5000, "projects": {"acme": {}}}), encoding="utf-8")
        (self.root / ".sanvio").mkdir()
        (self.root / ".sanvio" / "export.json").write_text(json.dumps({"node": "pi-1",
                                                                      "export_projects": {"acme": "web-app"}}), encoding="utf-8")
        working = {"number": 7, "title": "Fix the payments bug", "state": "working", "tokens": 1200}
        self.state(self.root / ".loop", True, [{"number": 8}], [working])
        self.state(self.root / ".loop" / "projects" / "acme", False, [], [working])
        self.state(self.root / ".loop" / "projects" / "secret-client", True, [{"number": 1}, {"number": 2}], [working])
        import loop
        with mock.patch.object(loop, "pid_alive", lambda pid: pid == os.getpid()):
            got = send_usage.heartbeat(self.root)
        self.assertEqual(send_usage.usage_shape.problems(got), [])
        loops = {l["label"]: l for l in got["loops"]}
        self.assertEqual(loops["factory"], {"label": "factory", "alive": True, "on_purpose": False, "waiting": 1,
                                            "issue": 7, "tokens": 1200, "budget": 5000, "repo": None,
                                            "work": [{"issue": 7, "step": "", "round": 0, "max_rounds": None,
                                                      "pr": None, "since": None, "tokens": 1200}],
                                            "prs": [], "model": None})
        # an unlisted project's loop says nothing of its issues
        self.assertEqual([l["work"] for l in got["loops"] if l["label"].startswith("project-")], [[]])
        self.assertEqual(loops["web-app"]["alive"], False)
        self.assertIsNone(loops["web-app"]["issue"])
        hidden = [l for label, l in loops.items() if label.startswith("project-")]
        self.assertEqual(len(hidden), 1)
        self.assertEqual((hidden[0]["alive"], hidden[0]["waiting"], hidden[0]["issue"]), (True, 2, None))
        text = json.dumps(got)
        for leak in ("payments", "secret-client", "acme"):
            self.assertNotIn(leak, text)

    def test_an_issue_that_ended_is_never_the_one_in_progress(self):
        """Each state a run ends in, newest first as the loop keeps its rows, above the issue it's really on."""
        import loop
        for ended in ("pr", "blocked", "stopped", "skipped", "no-gain"):
            with self.subTest(ended):
                done = {"number": 9, "state": ended, "step": "SCALE", "tokens": 900}
                working = {"number": 7, "state": "working", "step": "BUILD", "tokens": 1200}
                with mock.patch.object(loop, "pid_alive", lambda pid: pid == os.getpid()):
                    self.state(self.root / ".loop", True, [], [done])
                    alone = send_usage.beat(self.root / ".loop", "factory", None, True)
                    self.state(self.root / ".loop", True, [], [done, working])
                    beside = send_usage.beat(self.root / ".loop", "factory", None, True)
                self.assertEqual((alone["alive"], alone["issue"], alone["tokens"]), (True, None, None))
                self.assertEqual((beside["issue"], beside["tokens"]), (7, 1200))

    @unittest.skipUnless(hasattr(time, "tzset"), "sets the machine's zone with time.tzset, which Windows lacks")
    def test_a_listed_loop_reports_each_issue_its_step_and_its_repository(self):
        """RQ-8: what each loop is working on, at which step, and where to review it, with no title."""
        (self.root / "loop.json").write_text(json.dumps({"projects": {"acme": {}}}), encoding="utf-8")
        (self.root / ".sanvio").mkdir()
        (self.root / ".sanvio" / "export.json").write_text(json.dumps({"node": "pi-1",
                                                                      "export_projects": {"acme": "web-app"}}), encoding="utf-8")
        clone = self.root / "projects" / "acme"
        clone.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(clone)], check=True)
        # An origin carrying a user and token, as a node's App credential can put there. Invented, and built
        # here so no credential-shaped literal sits in the file: only owner/name may leave the machine.
        user, made_up = "x-access-token", "not" + "-a-real-one"
        origin = "https://{}:{}@github.com/Example-Org/web-app.git".format(user, made_up)
        subprocess.run(["git", "-C", str(clone), "remote", "add", "origin", origin], check=True)
        rows = [{"number": 12, "title": "Fix the payments bug", "state": "working", "step": "VALIDATE", "round": 2,
                 "max_rounds": 5, "pr": "https://github.com/Example-Org/web-app/pull/40",
                 "step_started": "2026-11-29T10:33:18", "tokens": 9000},
                {"number": 13, "title": "Other", "state": "working", "step": "BUILD", "round": 1, "pr": None,
                 "started": "2026-11-29T10:40:00", "tokens": 100},
                {"number": 9, "title": "Done one", "state": "pr", "step": "SCALE", "round": 3}]
        self.state(self.root / ".loop" / "projects" / "acme", True, [], rows)
        import loop
        with mock.patch.object(loop, "pid_alive", lambda pid: pid == os.getpid()), \
                mock.patch.dict(os.environ, {"TZ": "America/Los_Angeles"}):
            time.tzset()
            try:
                got = send_usage.heartbeat(self.root)
            finally:
                time.tzset()
        time.tzset()
        self.assertEqual(send_usage.usage_shape.problems(got), [])
        (web,) = [l for l in got["loops"] if l["label"] == "web-app"]
        self.assertEqual(web["repo"], "Example-Org/web-app")
        self.assertEqual(web["work"], [
            {"issue": 12, "step": "VALIDATE", "round": 2, "max_rounds": 5, "pr": 40, "since": "2026-11-29T18:33:18Z",
             "tokens": 9000},
            {"issue": 13, "step": "BUILD", "round": 1, "max_rounds": None, "pr": None, "since": "2026-11-29T18:40:00Z",
             "tokens": 100}])
        text = json.dumps(got)
        for leak in ("payments", made_up, user, "acme"):
            self.assertNotIn(leak, text)

    def test_only_a_loop_that_died_is_not_on_purpose(self):
        """A lock left behind, or an ended error, is a death; a stop, a --for, a finish or no run at all isn't."""
        cases = {"killed": ("lock", None), "error": (None, "error"), "stopped": (None, "stop"),
                 "for": (None, "for"), "done": (None, "done"), "older": (None, None), "never": ("none", None)}
        projects = self.root / ".loop" / "projects"
        for name, (lock, ended) in cases.items():
            folder = projects / name
            folder.mkdir(parents=True)
            if lock != "none":
                status = {"queue": [], "issues": []}
                if ended:
                    status["ended"] = ended
                (folder / "status.json").write_text(json.dumps(status), encoding="utf-8")
            if lock == "lock":
                (folder / "lock").write_text("999999", encoding="utf-8")
        (self.root / ".sanvio").mkdir()
        (self.root / ".sanvio" / "export.json").write_text(json.dumps(
            {"node": "pi-1", "export_projects": {name: name for name in cases}}), encoding="utf-8")
        import loop
        with mock.patch.object(loop, "pid_alive", lambda pid: False):
            got = send_usage.heartbeat(self.root)
        self.assertEqual(send_usage.usage_shape.problems(got), [])
        loops = {l["label"]: l for l in got["loops"]}
        self.assertEqual({name: loops[name]["on_purpose"] for name in cases},
                         {"killed": False, "error": False, "stopped": True, "for": True, "done": True,
                          "older": True, "never": True})
        self.assertTrue(all(loops[name]["alive"] is False for name in cases))

    def test_a_heartbeat_from_before_on_purpose_still_passes(self):
        beat = {"v": send_usage.usage_shape.V, "kind": "heartbeat", "node": "pi-1", "ts": "2026-11-27T10:00:00Z",
                "factory": {"commit": None, "changelog": None},
                "loops": [{"label": "factory", "alive": False, "waiting": 0, "issue": None, "tokens": None,
                           "budget": None}]}
        self.assertEqual(send_usage.usage_shape.problems(beat), [])
        beat["loops"][0]["on_purpose"] = "yes"
        self.assertTrue(send_usage.usage_shape.problems(beat))


if __name__ == "__main__":
    unittest.main()
