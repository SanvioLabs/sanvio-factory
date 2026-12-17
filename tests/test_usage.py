"""Run with: python3 -m unittest discover -s tests"""
import contextlib
import datetime
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / ".claude" / "hooks" / "usage_log.py"
sys.path.insert(0, str(ROOT / ".claude" / "hooks"))
sys.path.insert(0, str(ROOT / "scripts"))
import usage_log  # noqa: E402 (the imports need those folders on the path first)
import usage_report  # noqa: E402 (same reason)
from log_chain import link  # noqa: E402 (same reason)


def pre(tool, **tool_input):
    return usage_log.entry("PreToolUse", {"tool_name": tool, "tool_input": tool_input})


class LogPath(unittest.TestCase):
    def test_a_login_that_cant_be_read_logs_as_unknown_rather_than_failing(self):
        for error in (OSError("No username set in the environment"), KeyError("getpwuid(): uid not found")):
            with mock.patch.object(usage_log.getpass, "getuser", side_effect=error):
                self.assertEqual(usage_log.log_path(Path("/factory")).name, "unknown.jsonl", error)
        self.assertEqual(usage_log.log_path(Path("/factory"), user="pat").name, "pat.jsonl")


class Entries(unittest.TestCase):
    def test_a_skill_is_logged_by_name(self):
        self.assertEqual(pre("Skill", skill="review-pr"), {"event": "skill", "name": "review-pr"})

    def test_an_agent_is_logged_by_type(self):
        self.assertEqual(pre("Agent", subagent_type="reviewer", prompt="secret plan"),
                         {"event": "agent", "name": "reviewer"})

    def test_a_guard_refusal_is_logged_by_rule_without_the_path(self):
        line = pre("Read", file_path="/home/me/project/.env")
        self.assertEqual(line, {"event": "guard_deny", "rule": "credential-file"})
        self.assertEqual(pre("Bash", command="cat .env"), {"event": "guard_deny", "rule": "credential-command"})

    def test_a_connector_ask_names_the_tool(self):
        self.assertEqual(pre("mcp__gmail__send_email", to="x@example.com"),
                         {"event": "guard_ask", "rule": "connector-write", "tool": "mcp__gmail__send_email"})

    def test_an_approved_ask_is_logged_after_it_ran(self):
        line = usage_log.entry("PostToolUse", {"tool_name": "mcp__gmail__send_email", "tool_input": {}})
        self.assertEqual(line["event"], "ask_approved")

    def test_ordinary_calls_log_nothing(self):
        self.assertIsNone(pre("Read", file_path="README.md"))
        self.assertIsNone(pre("Bash", command="git status"))
        self.assertIsNone(usage_log.entry("PostToolUse", {"tool_name": "mcp__gmail__search", "tool_input": {}}))

    def test_a_slash_command_is_logged_without_its_arguments(self):
        line = usage_log.entry("UserPromptSubmit", {"prompt": "/review-pr the payments branch"})
        self.assertEqual(line, {"event": "command", "name": "review-pr"})

    def test_an_ordinary_prompt_is_not_logged(self):
        self.assertIsNone(usage_log.entry("UserPromptSubmit", {"prompt": "fix the login bug in /src/auth"}))

    def test_sessions_are_logged(self):
        self.assertEqual(usage_log.entry("SessionStart", {"source": "startup"})["event"], "session_start")
        self.assertEqual(usage_log.entry("SessionEnd", {"reason": "exit"})["event"], "session_end")

    def test_a_session_bin_factory_started_says_it_was_headless(self):
        with mock.patch.dict(os.environ, {"SANVIO_HEADLESS": "1"}):
            self.assertIs(usage_log.entry("SessionStart", {"source": "startup"})["headless"], True)
        with mock.patch.dict(os.environ):
            os.environ.pop("SANVIO_HEADLESS", None)
            os.environ.pop("HARNESS_HEADLESS", None)
            self.assertNotIn("headless", usage_log.entry("SessionStart", {"source": "startup"}))

    def test_a_headless_refusal_is_logged_as_headless_not_as_a_credential(self):
        with mock.patch.dict(os.environ, {"SANVIO_HEADLESS": "1"}):
            self.assertEqual(pre("Bash", command="npm test"), {"event": "guard_deny", "rule": "headless"})
            self.assertEqual(pre("mcp__claude_ai_Gmail__search_threads", query="x")["rule"], "headless")
            self.assertEqual(pre("Bash", command="cat .env")["rule"], "credential-command")
            # A path can't pass itself off as a headless refusal: the reason has to match exactly.
            self.assertEqual(pre("Read", file_path="A headless run/.env")["rule"], "credential-file")
            self.assertEqual(pre("Read", file_path="/etc/hosts"), {"event": "guard_deny", "rule": "headless"})
            self.assertEqual(pre("Glob", pattern="../**")["rule"], "headless")
            # A headless Grep the guard passes on with !*.git isn't a refusal, so it isn't logged.
            self.assertIsNone(pre("Grep", pattern="x", path="projects/app"))
            company = os.path.join(usage_log.guard.ROOT, "company", "COMPANY.md")
            self.assertEqual(pre("Read", file_path=company), {"event": "guard_deny", "rule": "headless"})

    def test_a_refused_search_is_logged_as_a_credential_file(self):
        self.assertEqual(pre("Grep", pattern="KEY", path="/home/me/project/.env"),
                         {"event": "guard_deny", "rule": "credential-file"})
        self.assertEqual(pre("Grep", pattern="KEY", glob="*.pem")["rule"], "credential-file")
        self.assertIsNone(pre("Grep", pattern="KEY"))


OFF_EVENTS = ({"hook_event_name": "SessionEnd", "session_id": "s1", "reason": "exit"},
              {"hook_event_name": "UserPromptSubmit", "session_id": "s1", "prompt": "/learn"},
              {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Skill", "tool_input": {"skill": "learn"}},
              {"hook_event_name": "PostToolUse", "session_id": "s1", "tool_name": "mcp__gmail__send_email",
               "tool_input": {}})


class TheHook(unittest.TestCase):
    def hook(self, tmp, event, **env):
        """The hook run on event in tmp. A *_USAGE_LOG of the developer's own never reaches it."""
        clean = {k: v for k, v in os.environ.items() if not k.endswith("_USAGE_LOG")}
        return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True,
                              text=True, env=dict(clean, CLAUDE_PROJECT_DIR=tmp, **env), timeout=30, encoding="utf-8")

    def run_hook(self, event, **env):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.hook(tmp, event, **env)
            logs = list((Path(tmp) / ".sanvio" / "usage").glob("*.jsonl"))
            lines = [json.loads(l) for p in logs for l in p.read_text(encoding="utf-8").splitlines()]
            return result, lines

    def test_off_writes_nothing_for_any_event_but_a_session_start(self):
        for event in OFF_EVENTS:
            result, lines = self.run_hook(event, SANVIO_USAGE_LOG="off")
            self.assertEqual((result.returncode, result.stdout, lines), (0, "", []), event["hook_event_name"])

    def test_off_a_session_start_writes_one_log_off_line_with_only_the_time(self):
        result, lines = self.run_hook({"hook_event_name": "SessionStart", "session_id": "s1", "source": "startup"},
                                      SANVIO_USAGE_LOG="off")
        self.assertEqual((result.returncode, result.stdout), (0, ""))
        self.assertEqual(len(lines), 1, lines)
        self.assertEqual(set(lines[0]), {"ts", "event", "prev"})
        self.assertEqual(lines[0]["event"], "log_off")
        self.assertRegex(lines[0]["ts"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_off_by_the_old_name_a_session_start_still_writes_its_log_off_line(self):
        _, lines = self.run_hook({"hook_event_name": "SessionStart", "session_id": "s1", "source": "startup"},
                                 HARNESS_USAGE_LOG="off")
        self.assertEqual([(set(line), line["event"]) for line in lines], [({"ts", "event", "prev"}, "log_off")])

    def test_on_a_session_start_is_logged_and_not_as_off(self):
        _, lines = self.run_hook({"hook_event_name": "SessionStart", "session_id": "s1", "source": "startup"})
        self.assertEqual([line["event"] for line in lines], ["session_start"])

    def test_off_never_touches_someone_elses_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            usage = Path(tmp) / ".sanvio" / "usage"
            usage.mkdir(parents=True)
            bob = usage / "bob.jsonl"
            bob.write_text(json.dumps({"ts": "2099-01-01T00:00:00Z", "event": "skill", "name": "learn"}) + "\n", encoding="utf-8")
            before = bob.read_bytes()
            for event in ({"hook_event_name": "SessionStart", "source": "startup"},) + OFF_EVENTS:
                self.hook(tmp, event, SANVIO_USAGE_LOG="off", LOGNAME="alice", USER="alice")
            self.assertEqual(bob.read_bytes(), before)
            self.assertEqual(sorted(p.name for p in usage.glob("*.jsonl")), ["alice.jsonl", "bob.jsonl"])
            alice = [json.loads(line) for line in (usage / "alice.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual([line["event"] for line in alice], ["log_off"])

    def test_it_appends_a_line_and_prints_nothing(self):
        result, lines = self.run_hook({"hook_event_name": "PreToolUse", "session_id": "s1",
                                       "tool_name": "Skill", "tool_input": {"skill": "learn"}})
        self.assertEqual((result.returncode, result.stdout), (0, ""))
        self.assertEqual(len(lines), 1)
        self.assertEqual((lines[0]["event"], lines[0]["name"], lines[0]["session"]), ("skill", "learn", "s1"))

    def test_the_old_off_switch_still_counts_since_it_only_records_less(self):
        _, lines = self.run_hook({"hook_event_name": "PreToolUse", "tool_name": "Skill",
                                  "tool_input": {"skill": "learn"}}, HARNESS_USAGE_LOG="off")
        self.assertEqual(lines, [])

    def test_a_leftover_old_folder_is_not_logged_to(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".harness").mkdir()
            usage_log.record(tmp, {"event": "skill", "name": "learn"})
            self.assertEqual(len(list((Path(tmp) / ".sanvio" / "usage").glob("*.jsonl"))), 1)
            self.assertFalse((Path(tmp) / ".harness" / "usage").exists())

    def test_off_means_nothing_is_written(self):
        _, lines = self.run_hook({"hook_event_name": "PreToolUse", "tool_name": "Skill",
                                  "tool_input": {"skill": "learn"}}, SANVIO_USAGE_LOG="off")
        self.assertEqual(lines, [])

    def test_bad_input_never_fails_the_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run([sys.executable, str(HOOK)], input="not json", capture_output=True,
                                    text=True, env=dict(os.environ, CLAUDE_PROJECT_DIR=tmp), timeout=30, encoding="utf-8")
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_the_log_is_gitignored(self):
        lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        # No trailing slash, so a link by either name is ignored too, not only a folder (security review).
        self.assertIn("/.sanvio", lines)
        self.assertIn("/.harness", lines)  # a leftover old folder that failed to move stays out of git

    def test_a_report_is_gitignored_and_the_folders_readme_is_not(self):
        def ignored(path):
            return subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", path], timeout=30).returncode == 0
        self.assertTrue(ignored("reports/usage/2026-10-24-someone.md"))
        self.assertFalse(ignored("reports/usage/README.md"))

    def test_it_is_wired_on_every_event_it_handles(self):
        hooks = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]
        for event in ("SessionStart", "SessionEnd", "UserPromptSubmit", "PreToolUse", "PostToolUse"):
            commands = [h["command"] for block in hooks.get(event, []) for h in block["hooks"]]
            self.assertTrue(any("usage_log.py" in c for c in commands), event)


class Keeping(unittest.TestCase):
    """The usage log keeps SANVIO_KEEP_DAYS of entries, 90 by default, and SessionStart drops older ones."""

    def write(self, tmp, *stamps):
        path = usage_log.log_path(tmp)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps({"ts": ts, "event": "skill", "name": "learn"}) + "\n" for ts in stamps), encoding="utf-8")
        return path

    def start(self, tmp, **env):
        env = dict({k: v for k, v in os.environ.items() if not k.endswith("_USAGE_LOG")}, CLAUDE_PROJECT_DIR=tmp, **env)
        return subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"hook_event_name": "SessionStart"}),
                              capture_output=True, text=True, env=env, timeout=30, encoding="utf-8")

    def stamps(self, path):
        return [json.loads(line)["ts"] for line in path.read_text(encoding="utf-8").splitlines()]

    def test_a_session_start_drops_entries_older_than_the_period(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "2020-01-01T00:00:00Z", "2099-01-01T00:00:00Z")
            result = self.start(tmp)
            self.assertEqual((result.returncode, result.stdout), (0, ""))
            kept = self.stamps(path)
            self.assertNotIn("2020-01-01T00:00:00Z", kept)
            self.assertIn("2099-01-01T00:00:00Z", kept)

    def test_the_boundary_is_the_period_in_days(self):
        now = usage_log.datetime.datetime(2026, 11, 11, 12, 0, tzinfo=usage_log.datetime.timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "2026-08-13T11:59:59Z", "2026-08-13T12:00:01Z", "not a time")
            usage_log.prune(tmp, now=now, days=90)
            self.assertEqual(self.stamps(path), ["2026-08-13T12:00:01Z", "not a time"])

    def test_the_period_is_90_days_unless_set(self):
        self.assertEqual(usage_log.names.keep_days({}), 90)
        self.assertEqual(usage_log.names.keep_days({"SANVIO_KEEP_DAYS": "30"}), 30)
        for bad in ("0", "-5", "ninety", ""):
            self.assertEqual(usage_log.names.keep_days({"SANVIO_KEEP_DAYS": bad}), 90, bad)

    def test_a_hold_keeps_every_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "2020-01-01T00:00:00Z", "2099-01-01T00:00:00Z")
            result = self.start(tmp, SANVIO_HOLD="on")
            self.assertEqual(result.returncode, 0)
            self.assertIn("2020-01-01T00:00:00Z", self.stamps(path))

    def test_it_keeps_old_entries_out_even_with_the_log_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "2020-01-01T00:00:00Z")
            self.start(tmp, SANVIO_USAGE_LOG="off")
            # The old entry is gone, and the one line left is the session start's own log_off line.
            self.assertEqual([json.loads(line)["event"] for line in path.read_text(encoding="utf-8").splitlines()], ["log_off"])

    def test_a_log_it_cant_rewrite_never_stops_the_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "2020-01-01T00:00:00Z")
            path.parent.chmod(0o500)
            try:
                result = self.start(tmp)
            finally:
                path.parent.chmod(0o700)
            self.assertEqual((result.returncode, result.stdout), (0, ""))


class Chained(unittest.TestCase):
    """The hook writes each line through scripts/log_chain.py, so a later edit shows."""

    def test_a_new_log_verifies_intact_and_an_edit_shows(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("learn", "retro", "standup"):
                usage_log.record(tmp, {"event": "skill", "name": name}, "s1")
            path = usage_log.log_path(tmp)
            self.assertEqual(usage_log.log_chain.verify(path), "intact")
            lines = path.read_text(encoding="utf-8").splitlines()
            lines[1] = lines[1].replace("retro", "other")
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            self.assertEqual(usage_log.log_chain.verify(path), 3)

    def test_the_hooks_log_off_line_keeps_the_chain_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = usage_log.log_path(tmp, "alice")
            for name in ("learn", "retro"):
                usage_log.log_chain.append(path, {"ts": "2099-01-01T00:00:00Z", "session": "s1", "event": "skill",
                                                  "name": name})
            env = {k: v for k, v in os.environ.items() if not k.endswith("_USAGE_LOG")}
            subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"hook_event_name": "SessionStart"}),
                           capture_output=True, text=True, timeout=30,
                           env=dict(env, CLAUDE_PROJECT_DIR=tmp, SANVIO_USAGE_LOG="off", LOGNAME="alice", USER="alice"), encoding="utf-8")
            lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            self.assertEqual([line["event"] for line in lines], ["skill", "skill", "log_off"])
            self.assertEqual(usage_log.log_chain.verify(path), "intact")

    def test_the_prune_keeps_the_chain_intact(self):
        now = usage_log.datetime.datetime(2026, 11, 11, 12, 0, tzinfo=usage_log.datetime.timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            for day in ("2026-07-01", "2026-07-02", "2026-11-01", "2026-11-02"):
                stamp = usage_log.datetime.datetime.fromisoformat(day + "T09:00:00+00:00")
                usage_log.record(tmp, {"event": "skill", "name": "learn"}, now=stamp)
            usage_log.prune(tmp, now=now, days=90)
            path = usage_log.log_path(tmp)
            self.assertEqual(len(path.read_text(encoding="utf-8").splitlines()), 2)
            self.assertEqual(usage_log.log_chain.verify(path), "intact")


class Report(unittest.TestCase):
    LINES = [
        {"ts": "2026-10-01T09:00:00Z", "session": "a", "event": "skill", "name": "review-pr"},
        {"ts": "2026-10-02T09:00:00Z", "session": "a", "event": "skill", "name": "review-pr"},
        {"ts": "2026-10-02T09:00:00Z", "session": "b", "event": "command", "name": "learn"},
        {"ts": "2026-10-03T09:00:00Z", "session": "b", "event": "guard_deny", "rule": "credential-file"},
        {"ts": "2026-10-03T09:00:00Z", "session": "b", "event": "guard_ask", "rule": "connector-write",
         "tool": "mcp__gmail__send_email"},
        {"ts": "2026-10-03T09:00:01Z", "session": "b", "event": "ask_approved", "rule": "connector-write",
         "tool": "mcp__gmail__send_email"},
        {"ts": "2026-09-20T09:00:00Z", "session": "old", "event": "skill", "name": "whats-new"},
    ]

    def write_log(self, tmp):
        path = Path(tmp) / "me.jsonl"
        path.write_text("\n".join(json.dumps(l) for l in self.LINES) + "\nnot json\n", encoding="utf-8")
        return path

    def test_it_reads_only_the_period_and_skips_bad_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            lines = usage_report.read(self.write_log(tmp), "2026-10-01")
        self.assertEqual(len(lines), 6)

    def test_the_summary_counts_and_lists_what_went_unused(self):
        with tempfile.TemporaryDirectory() as tmp:
            lines = usage_report.read(self.write_log(tmp), "2026-10-01")
        text = usage_report.report(lines, "2026-10-01", "2026-10-14", ["learn", "review-pr", "whats-new"])
        self.assertIn("Sessions: 2", text)
        self.assertIn("| `review-pr` | 2 |", text)
        self.assertIn("| `credential-file` | 1 |", text)
        self.assertIn("| `mcp__gmail__send_email` | 1 | 1 |", text)
        self.assertIn("Never used here: `whats-new`", text)

    def with_log_off(self, tmp):
        """LINES read from 2026-10-01 with two log_off lines in the period and one before it."""
        off = [{"ts": "2026-09-30T09:00:00Z", "event": "log_off"},
               {"ts": "2026-10-04T09:00:00Z", "event": "log_off"},
               {"ts": "2026-10-05T09:00:00Z", "event": "log_off"}]
        path = Path(tmp) / "me.jsonl"
        path.write_text("".join(json.dumps(line) + "\n" for line in self.LINES + off), encoding="utf-8")
        return usage_report.read(path, "2026-10-01")

    def test_sessions_with_the_log_off_are_counted_in_the_period_after_the_sessions(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = usage_report.report(self.with_log_off(tmp), "2026-10-01", "2026-10-14", [])
        self.assertIn("Sessions: 2\n\nUsage log off for 2 sessions.\n\n## Skills", text)

    def test_log_off_lines_are_not_sessions(self):
        lines = [{"ts": "2026-10-04T09:00:00Z", "event": "log_off"}, {"ts": "2026-10-05T09:00:00Z", "event": "log_off"}]
        text = usage_report.report(lines, "2026-10-01", "2026-10-14", [])
        self.assertIn("Sessions: 0\n", text)
        self.assertIn("Usage log off for 2 sessions.", text)

    def test_a_log_with_no_log_off_lines_says_nothing_about_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            lines = usage_report.read(self.write_log(tmp), "2026-10-01")
        text = usage_report.report(lines, "2026-10-01", "2026-10-14", ["learn"])
        self.assertNotIn("Usage log off", text)
        self.assertIn("Sessions: 2\n\n## Skills", text)

    def earlier_report(self, tmp, text):
        path = Path(tmp) / "earlier.md"
        path.write_text(text, encoding="utf-8")
        return usage_report.earlier_unused(path)

    def test_a_skill_unused_in_both_periods_is_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            lines = usage_report.read(self.write_log(tmp), "2026-10-01")
            earlier = self.earlier_report(tmp, "# Old\n\nNever used here: `whats-new`, `learn`\n")
        text = usage_report.report(lines, "2026-10-01", "2026-10-14", ["learn", "review-pr", "whats-new"], earlier)
        self.assertIn("Unused two sprints running: `whats-new`\n", text)

    def test_no_overlap_says_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            lines = usage_report.read(self.write_log(tmp), "2026-10-01")
            earlier = self.earlier_report(tmp, "Never used here: `learn`\n")
        text = usage_report.report(lines, "2026-10-01", "2026-10-14", ["learn", "review-pr", "whats-new"], earlier)
        self.assertIn("Unused two sprints running: none", text)

    def test_without_a_usable_previous_report_no_line_is_printed(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = self.write_log(tmp)
            earlier = Path(tmp) / "earlier.md"
            earlier.write_text("# Old report\n\nNo skills line here.\n", encoding="utf-8")
            script = str(ROOT / "scripts" / "usage_report.py")
            for extra in ([], ["--previous", str(earlier)], ["--previous", str(Path(tmp) / "missing.md")]):
                result = subprocess.run([sys.executable, script, "--log", str(log), "--since", "2026-10-01"] + extra,
                                        capture_output=True, text=True, timeout=30, encoding="utf-8")
                self.assertEqual(result.returncode, 0)
                self.assertNotIn("Unused two sprints running", result.stdout)

    def test_a_missing_log_says_why(self):
        result = subprocess.run([sys.executable, str(ROOT / "scripts" / "usage_report.py"),
                                 "--log", "/nonexistent/me.jsonl"], capture_output=True, text=True, timeout=30, encoding="utf-8")
        self.assertEqual(result.returncode, 1)
        self.assertIn("SANVIO_USAGE_LOG", result.stderr)

    def test_the_help_says_what_since_and_log_take(self):
        result = subprocess.run([sys.executable, str(ROOT / "scripts" / "usage_report.py"), "--help"],
                                capture_output=True, text=True, timeout=30, encoding="utf-8")
        text = " ".join(result.stdout.split())  # argparse wraps to the terminal width
        self.assertEqual(result.returncode, 0)
        self.assertIn("YYYY-MM-DD", text)
        self.assertIn("14 days ago", text)
        self.assertIn("a log file other than your own", text)

    def run_report(self, since):
        with tempfile.TemporaryDirectory() as tmp:
            return subprocess.run([sys.executable, str(ROOT / "scripts" / "usage_report.py"),
                                   "--log", str(self.write_log(tmp)), "--since", since],
                                  capture_output=True, text=True, timeout=30, encoding="utf-8")

    def assert_refused(self, result):
        self.assertEqual((result.returncode, result.stdout), (2, ""))
        self.assertIn("--since", result.stderr)
        self.assertIn("YYYY-MM-DD", result.stderr)

    def test_an_unreadable_since_is_refused(self):
        self.assert_refused(self.run_report("garbage"))

    def test_an_impossible_date_is_refused(self):
        self.assert_refused(self.run_report("2026-13-45"))

    def test_a_real_since_still_reports(self):
        result = self.run_report("2026-10-01")
        self.assertEqual(result.returncode, 0)
        self.assertIn("# Harness usage, 2026-10-01 to", result.stdout)

    def chained_report(self, edit=False, since="2026-10-01"):
        """The report on LINES chained with link(), with line 3's name changed after it was written when edit is set."""
        lines = []
        for entry in self.LINES:
            lines.append(json.dumps(link(lines[-1] if lines else None, entry)))
        if edit:
            changed = json.loads(lines[2])
            changed["name"] = "something-else"
            lines[2] = json.dumps(changed)
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "me.jsonl"
            log.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
            return subprocess.run([sys.executable, str(ROOT / "scripts" / "usage_report.py"),
                                   "--log", str(log), "--since", since],
                                  capture_output=True, text=True, timeout=30, encoding="utf-8")

    def test_an_edited_chained_log_says_from_which_line(self):
        result = self.chained_report(edit=True)
        self.assertEqual(result.returncode, 0)
        found = [line for line in result.stdout.splitlines() if "changed after it was written" in line]
        self.assertEqual(found, ["Usage log changed after it was written, from line 4."])

    def test_an_edit_from_before_since_is_still_reported(self):
        # Line 3 is from 2026-10-02, before the period; the whole log is checked, not just the period.
        result = self.chained_report(edit=True, since="2026-10-03")
        self.assertEqual(result.returncode, 0)
        found = [line for line in result.stdout.splitlines() if "changed after it was written" in line]
        self.assertEqual(found, ["Usage log changed after it was written, from line 4."])

    def test_an_intact_or_unchained_log_says_nothing_about_changes(self):
        for result in (self.chained_report(), self.run_report("2026-10-01")):
            self.assertEqual(result.returncode, 0)
            self.assertIn("# Harness usage", result.stdout)
            self.assertNotIn("changed after it was written", result.stdout)


class Review(unittest.TestCase):
    """usage_report.py --review: the monthly log review, over the 30 days to TODAY, in a temporary root."""

    TODAY = datetime.date(2026, 11, 12)  # the 30 days run from 2026-10-14

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.log = usage_log.log_path(self.root)

    def usage(self, *entries):
        """The person's own log, each entry chained as the hook writes it."""
        for entry in entries:
            usage_log.log_chain.append(self.log, entry)

    def loop_log(self, *lines):
        path = self.root / ".loop" / "loop.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(line + "\n" for line in lines), encoding="utf-8")

    def spent(self, *days):
        """One loop run a day, each (YYYY-MM-DD, dollars), each under its own issue."""
        for n, (day, cost) in enumerate(days):
            path = self.root / ".loop" / "issue-{}".format(n + 1) / "usage.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps([{"step": "build", "run_started": day + "T09:00:00", "cost_usd": cost}]), encoding="utf-8")

    def review(self):
        return usage_report.review(self.root, self.TODAY, self.log).splitlines()

    def main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = usage_report.main(list(args), root=self.root)
        return code, out.getvalue()

    def last_review(self):
        return self.root / ".sanvio" / "usage" / "last-review"

    def test_an_intact_chain_says_so(self):
        self.usage({"ts": "2026-11-01T10:00:00Z", "event": "skill", "name": "learn"},
                   {"ts": "2026-11-02T10:00:00Z", "event": "skill", "name": "retro"})
        self.assertIn("Usage log chain: intact", self.review())

    def test_an_edited_line_gives_the_line_number(self):
        for name in ("learn", "retro", "standup"):
            self.usage({"ts": "2026-11-01T10:00:00Z", "event": "skill", "name": name})
        lines = self.log.read_text(encoding="utf-8").splitlines()
        lines[1] = lines[1].replace("retro", "other")
        self.log.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.assertIn("Usage log chain: changed after it was written, from line 3", self.review())

    def test_no_log_is_missing(self):
        self.assertIn("Usage log chain: missing", self.review())

    def test_refusals_and_asks_are_counted_in_the_30_days_and_not_before(self):
        self.usage({"ts": "2026-10-13T23:59:59Z", "event": "guard_deny", "rule": "credential-file"},
                   {"ts": "2026-10-13T12:00:00Z", "event": "guard_ask", "rule": "connector-write"},
                   {"ts": "2026-10-14T00:00:00Z", "event": "guard_deny", "rule": "credential-file"},
                   {"ts": "2026-11-12T09:00:00Z", "event": "guard_deny", "rule": "headless"},
                   {"ts": "2026-11-01T09:00:00Z", "event": "guard_ask", "rule": "connector-write"},
                   {"ts": "2026-11-01T09:00:00Z", "event": "skill", "name": "learn"})
        lines = self.review()
        self.assertIn("Guard refusals: 2", lines)
        self.assertIn("Guard asks: 1", lines)

    def test_errors_and_clean_ups_are_listed_and_nothing_else(self):
        self.loop_log("2026-11-03T08:00:00 #12 ERROR the build failed",
                      "2026-11-04T08:00:00 - CLEANUP removed an old worktree",
                      "2026-11-04T09:00:00 #12 INFO started",
                      "2026-11-04T10:00:00 #12 PR https://github.com/o/r/pull/9",
                      "2026-10-13T08:00:00 #3 ERROR too old to list")
        lines = self.review()
        self.assertIn("2026-11-03 #12 ERROR", lines)
        self.assertIn("2026-11-04 - CLEANUP", lines)
        text = "\n".join(lines)
        for left_out in ("INFO", " PR", "#3", "2026-10-13"):
            self.assertNotIn(left_out, text)

    def test_a_loop_line_prints_its_date_issue_and_level_and_nothing_of_its_text(self):
        self.loop_log("2026-11-02T10:00:00 #7 ERROR could not read /Users/x/secret.txt --flag")
        lines = self.review()
        self.assertIn("2026-11-02 #7 ERROR", lines)
        text = "\n".join(lines)
        for leak in ("/Users", "secret", "--flag"):
            self.assertNotIn(leak, text)

    def test_a_day_over_3_times_the_median_is_listed_and_one_at_exactly_3_is_not(self):
        # The days with spend are 1, 1, 1, 3 and 4 dollars, so the median day is $1.
        self.spent(("2026-11-01", 1), ("2026-11-02", 1), ("2026-11-03", 1), ("2026-11-04", 3), ("2026-11-05", 4))
        lines = self.review()
        self.assertIn("2026-11-05 $4.00", lines)
        self.assertFalse(any(line.startswith("2026-11-04") for line in lines))

    def test_days_with_no_spend_dont_pull_the_median_down(self):
        self.spent(("2026-11-01", 2), ("2026-11-05", 3))
        text = "\n".join(self.review())
        self.assertNotIn("$", text)

    def test_a_missing_usage_log_still_reviews_and_records_the_date(self):
        self.loop_log("2026-11-03T08:00:00 #12 ERROR the build failed")
        code, out = self.main("--review")
        self.assertEqual(code, 0)
        self.assertIn("No usage log, so no guard refusals or asks to count.", out)
        self.assertNotIn(str(self.root), out)
        self.assertTrue(self.last_review().is_file())

    def test_a_missing_loop_log_still_reviews_and_records_the_date(self):
        self.usage({"ts": "2026-11-01T10:00:00Z", "event": "skill", "name": "learn"})
        code, out = self.main("--review")
        self.assertEqual(code, 0)
        self.assertIn("No loop log, so no loop errors or clean-ups to list.", out)
        self.assertNotIn(str(self.root), out)
        self.assertTrue(self.last_review().is_file())

    def test_last_review_holds_today(self):
        self.main("--review")
        self.assertEqual(self.last_review().read_text(encoding="utf-8"), datetime.date.today().isoformat() + "\n")

    def test_another_persons_log_is_not_counted(self):
        other = self.log.parent / "someone-else.jsonl"
        other.parent.mkdir(parents=True, exist_ok=True)
        other.write_text(json.dumps({"ts": "2026-11-01T10:00:00Z", "event": "guard_deny", "rule": "x"}) + "\n", encoding="utf-8")
        self.usage({"ts": "2026-11-01T10:00:00Z", "event": "skill", "name": "learn"})
        self.assertIn("Guard refusals: 0", self.review())

    def test_the_persons_own_log_is_unchanged(self):
        self.usage({"ts": "2026-11-01T10:00:00Z", "event": "guard_deny", "rule": "x"},
                   {"ts": "2026-11-02T10:00:00Z", "event": "guard_ask", "rule": "connector-write"})
        self.loop_log("2026-11-03T08:00:00 #12 ERROR the build failed")
        before = (self.log.read_bytes(), (self.root / ".loop" / "loop.log").read_bytes())
        self.main("--review")
        self.assertEqual((self.log.read_bytes(), (self.root / ".loop" / "loop.log").read_bytes()), before)

    CHANGELOG = ("# What's new\n\n"
                 "## 2026-11-10: Chain the loop's logs\n\nx\n\n**Controls:** AU-9, prompt-injection\n\n"
                 "Files: a.\n\n**Do:** nothing.\n\n"
                 "## 2026-11-01: No controls here\n\nx\n\nFiles: a.\n\n**Do:** nothing.\n\n"
                 "## 2026-10-13: Just before the window\n\nx\n\n**Controls:** AC-5\n\nFiles: a.\n\n**Do:** nothing.\n")

    def register(self, evidence="evidence.md"):
        """A one-entry controls.json in the root, with its evidence file there."""
        (self.root / "evidence.md").write_text("x\n", encoding="utf-8")
        (self.root / "controls.json").write_text(json.dumps([
            {"framework": "NIST SP 800-53 Rev. 5", "id": "AU-9", "name": "Protection of audit information",
             "status": "core", "summary": "x", "evidence": [evidence]}]), encoding="utf-8")

    def controls_section(self):
        lines = self.review()
        return lines[lines.index("## Controls"):]

    def test_the_review_ends_with_the_check_and_the_periods_controls_lines(self):
        self.register()
        (self.root / "CHANGELOG.md").write_text(self.CHANGELOG, encoding="utf-8")
        self.assertEqual(self.controls_section(), [
            "## Controls", "", "controls.json: 1 control, all evidence present", "",
            "2026-11-10: Chain the loop's logs: AU-9, prompt-injection"])

    def test_no_controls_lines_in_the_period_is_none(self):
        self.register()
        (self.root / "CHANGELOG.md").write_text(self.CHANGELOG.replace("**Controls:** AU-9, prompt-injection\n\n", ""), encoding="utf-8")
        section = self.controls_section()
        self.assertEqual(section[-1], "None.")
        self.assertNotIn("AC-5", "\n".join(section))

    def test_no_changelog_is_none(self):
        self.register()
        self.assertEqual(self.controls_section()[-1], "None.")

    def test_no_register_says_so_and_still_reviews(self):
        (self.root / "CHANGELOG.md").write_text(self.CHANGELOG, encoding="utf-8")
        self.assertEqual(self.controls_section(), ["## Controls", "", "No controls.json, so no controls to list."])
        code, out = self.main("--review")
        self.assertEqual(code, 0)
        self.assertIn("No controls.json, so no controls to list.", out)
        self.assertTrue(self.last_review().is_file())

    def test_a_missing_evidence_path_shows_the_checks_failure(self):
        self.register(evidence="gone.md")
        section = self.controls_section()
        self.assertIn("NIST SP 800-53 Rev. 5 AU-9: evidence not found: gone.md", section)
        self.assertNotIn("controls.json: 1 control, all evidence present", section)

    def test_a_run_without_review_writes_no_last_review(self):
        self.usage({"ts": "2026-11-01T10:00:00Z", "event": "skill", "name": "learn"})
        code, _ = self.main()
        self.assertEqual(code, 0)
        self.assertFalse(self.last_review().exists())


NOW = datetime.datetime(2026, 11, 21, 9, 0, tzinfo=datetime.timezone.utc)
PERSON = {"SANVIO_HEADLESS": "", "HARNESS_HEADLESS": "", "SANVIO_USAGE_LOG": "", "HARNESS_USAGE_LOG": "",
          "SANVIO_DETAILED_DAYS": ""}


class Detailed(unittest.TestCase):
    """SPEC-004 REQ-004 to REQ-008: the opt-in, the commands file, and its end."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        patcher = mock.patch.dict(os.environ, PERSON)
        patcher.start()
        self.addCleanup(patcher.stop)

    def log(self):
        path = usage_log.log_path(self.root)
        return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def commands(self):
        path = usage_log.commands_path(self.root)
        return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def bash(self, command, cwd=None, now=NOW):
        event = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd or str(self.root)}
        return usage_log.command_record(self.root, event, None, now)

    def test_opting_in_writes_the_end_date_and_one_line_with_only_the_time_and_the_date(self):
        self.assertEqual(usage_log.opt_in(self.root, now=NOW), "2026-12-05")
        self.assertEqual(json.loads(usage_log.detailed_path(self.root).read_text(encoding="utf-8")), {"until": "2026-12-05"})
        line = self.log()[-1]
        self.assertEqual(set(line), {"ts", "event", "until", "prev"})
        self.assertEqual((line["event"], line["until"]), ("detailed_on", "2026-12-05"))

    def test_the_window_comes_from_sanvio_detailed_days(self):
        with mock.patch.dict(os.environ, {"SANVIO_DETAILED_DAYS": "3"}):
            self.assertEqual(usage_log.opt_in(self.root, now=NOW), "2026-11-24")

    def test_a_headless_run_cannot_opt_in(self):
        with mock.patch.dict(os.environ, {"SANVIO_HEADLESS": "1"}):
            with self.assertRaises(PermissionError):
                usage_log.opt_in(self.root, now=NOW)
        self.assertFalse(usage_log.detailed_path(self.root).exists())

    def test_it_is_live_through_its_end_date_and_not_the_day_after(self):
        usage_log.opt_in(self.root, days=1, now=NOW)
        self.assertEqual(usage_log.detailed_until(self.root, NOW + datetime.timedelta(days=1)), "2026-11-22")
        self.assertIsNone(usage_log.detailed_until(self.root, NOW + datetime.timedelta(days=2)))

    def test_with_no_opt_in_no_command_is_recorded(self):
        self.assertIsNone(self.bash("git status"))

    def test_while_live_a_command_is_recorded_scrubbed(self):
        usage_log.opt_in(self.root, now=NOW)
        token = "gh" + "p_" + "a1B2c3D4e5" * 4
        got = self.bash("git push https://x:" + token + "@github.com/o/r.git")
        self.assertEqual(got["verdict"], "ran")
        self.assertNotIn(token, got["text"])
        self.assertGreaterEqual(got["redactions"], 1)

    def test_a_refused_or_asked_command_says_so(self):
        usage_log.opt_in(self.root, now=NOW)
        event = {"tool_name": "Bash", "tool_input": {"command": "git status"}, "cwd": str(self.root)}
        self.assertEqual(usage_log.command_record(self.root, event, ("deny", "x"), NOW)["verdict"], "refused")
        self.assertEqual(usage_log.command_record(self.root, event, ("ask", "x"), NOW)["verdict"], "asked")

    def test_a_dropped_command_is_not_recorded(self):
        usage_log.opt_in(self.root, now=NOW)
        self.assertIsNone(self.bash("cat projects/acme/notes.md"))
        self.assertIsNone(self.bash("cat .env"))

    def test_a_headless_run_and_a_session_inside_projects_record_nothing(self):
        usage_log.opt_in(self.root, now=NOW)
        (self.root / "projects" / "acme").mkdir(parents=True)
        self.assertIsNone(self.bash("ls", cwd=str(self.root / "projects" / "acme")))
        with mock.patch.dict(os.environ, {"SANVIO_HEADLESS": "1"}):
            self.assertIsNone(self.bash("ls"))

    def test_an_ended_opt_in_is_removed_with_one_line_and_said_once(self):
        usage_log.opt_in(self.root, days=1, now=NOW)
        self.assertIsNone(usage_log.expire(self.root, NOW + datetime.timedelta(days=1)))
        self.assertEqual(usage_log.expire(self.root, NOW + datetime.timedelta(days=2)), "2026-11-22")
        self.assertFalse(usage_log.detailed_path(self.root).exists())
        self.assertEqual([l["event"] for l in self.log()], ["detailed_on", "detailed_expired"])
        self.assertIsNone(usage_log.expire(self.root, NOW + datetime.timedelta(days=3)))

    def test_an_unreadable_opt_in_counts_as_ended(self):
        path = usage_log.detailed_path(self.root)
        path.parent.mkdir(parents=True)
        path.write_text("not json", encoding="utf-8")
        self.assertIsNone(usage_log.detailed_until(self.root, NOW))
        self.assertEqual(usage_log.expire(self.root, NOW), "")

    def test_opting_out_ends_it_at_once(self):
        usage_log.opt_in(self.root, now=NOW)
        self.assertTrue(usage_log.opt_out(self.root, NOW))
        self.assertIsNone(self.bash("git status"))
        self.assertFalse(usage_log.opt_out(self.root, NOW))
        self.assertEqual(self.log()[-1]["event"], "detailed_off")

    def test_with_the_log_off_the_opt_in_still_ends_but_writes_no_line(self):
        usage_log.opt_in(self.root, days=1, now=NOW)
        with mock.patch.dict(os.environ, {"SANVIO_USAGE_LOG": "off"}):
            usage_log.expire(self.root, NOW + datetime.timedelta(days=5))
        self.assertEqual([l["event"] for l in self.log()], ["detailed_on"])

    def test_the_commands_file_is_pruned_like_the_log(self):
        path = usage_log.commands_path(self.root)
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"ts": "2026-01-01T00:00:00Z", "text": "old"}) + "\n"
                        + json.dumps({"ts": "2026-11-20T00:00:00Z", "text": "new"}) + "\n", encoding="utf-8")
        usage_log.prune(self.root, now=NOW)
        self.assertEqual([l["text"] for l in self.commands()], ["new"])


class TheHookInDetailedMode(unittest.TestCase):
    def test_a_bash_call_lands_chained_in_the_commands_file_with_no_cwd_or_tool_input(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, PERSON):
            usage_log.opt_in(Path(tmp))
            clean = {k: v for k, v in os.environ.items() if not k.endswith("_USAGE_LOG")}
            event = {"hook_event_name": "PreToolUse", "session_id": "s9", "tool_name": "Bash",
                     "tool_input": {"command": "ls ~/code"}, "cwd": tmp}
            result = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True,
                                    text=True, env=dict(clean, CLAUDE_PROJECT_DIR=tmp), timeout=30, encoding="utf-8")
            self.assertEqual((result.returncode, result.stdout), (0, ""))
            lines = [json.loads(l) for l in usage_log.commands_path(Path(tmp)).read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(lines), 1)
        self.assertEqual(set(lines[0]), {"ts", "session", "verdict", "text", "redactions", "prev"})
        self.assertEqual((lines[0]["session"], lines[0]["text"]), ("s9", "ls ~/code"))


if __name__ == "__main__":
    unittest.main()
