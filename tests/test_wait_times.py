"""Tests for scripts/wait_times.py: where an issue's time went between ready and merged (SPEC-005)."""
import datetime
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import wait_times  # noqa: E402 (needs scripts/ on the path first)

UTC = datetime.timezone.utc
EAST = datetime.timezone(datetime.timedelta(hours=-5))


def line(issue=7, project=None, **fields):
    """A v2 history line: ready at 09:00, held 10 minutes for a worker, picked at 09:20, two rounds, ended at the
    pull request at 10:30, all on 2 November 2026 in the time zone the test gives."""
    found = {"v": 2, "run": "{}-2026-11-02T09:20:00".format(issue), "issue": issue, "project": project,
             "started": "2026-11-02T09:20:00", "ended": "2026-11-02T10:30:00", "outcome": "pr", "rounds": 2,
             "tests": ["passed", "passed"], "verdicts": ["FIX", "PASS"], "ready_at": "2026-11-02T09:00:00",
             "first_seen": "2026-11-02T09:01:00", "held_seconds": {"workers_busy": 600},
             "round_ends": ["2026-11-02T09:50:00", "2026-11-02T10:20:00"], "pr_opened_at": "2026-11-02T10:30:00"}
    found.update(fields)
    return found


def suite(created, *runs):
    return {"createdAt": created, "checkRuns": {"nodes": [
        {"name": name, "startedAt": start, "completedAt": end, "conclusion": conclusion}
        for name, start, end, conclusion in runs]}}


def commit(oid, committed, *suites):
    return {"commit": {"oid": oid, "committedDate": committed, "checkSuites": {"nodes": list(suites)}}}


def review(who, state, at):
    return {"author": {"login": who}, "state": state, "submittedAt": at}


def raw_pr(number=40, merged="2026-11-02T14:00:00Z", closed=None, **fields):
    """A pull request as the GraphQL query returns it: opened as a draft at 10:29 and marked ready at 10:50; three
    heads, pushed at 10:28, 11:00 (while a review waits) and 13:00, each with its required "tests" run; the author's
    own comment, a review asking for changes at 11:30 and an approval at 13:10; merged at 14:00."""
    found = {
        "number": number, "createdAt": "2026-11-02T10:29:00Z", "mergedAt": merged,
        "closedAt": closed or merged, "author": {"login": "loop-bot"},
        "timelineItems": {"nodes": [{"__typename": "ReadyForReviewEvent", "createdAt": "2026-11-02T10:50:00Z"}]},
        "reviews": {"nodes": [review("loop-bot", "COMMENTED", "2026-11-02T10:35:00Z"),
                              review("reviewer", "CHANGES_REQUESTED", "2026-11-02T11:30:00Z"),
                              review("reviewer", "APPROVED", "2026-11-02T13:10:00Z")]},
        "commits": {"nodes": [
            commit("a1", "2026-11-02T10:27:00Z", suite("2026-11-02T10:28:00Z",
                                                       ("tests", "2026-11-02T10:28:30Z", "2026-11-02T10:40:00Z", "SUCCESS"),
                                                       ("lint", "2026-11-02T10:28:30Z", "2026-11-02T12:00:00Z", "SUCCESS"))),
            commit("a2", "2026-11-02T10:58:00Z"),  # pushed with b1, never a head of its own
            commit("b1", "2026-11-02T10:59:00Z", suite("2026-11-02T11:00:00Z",
                                                       ("tests", "2026-11-02T11:00:30Z", "2026-11-02T11:15:00Z", "SUCCESS"))),
            commit("c1", "2026-11-02T12:59:00Z", suite("2026-11-02T13:00:00Z",
                                                       ("tests", "2026-11-02T13:00:30Z", "2026-11-02T13:20:00Z", "SUCCESS")))]}}
    found.update(fields)
    return found


def timeline(pr=None, required=("tests",)):
    return wait_times.normalize(pr or raw_pr(), required)


def seconds(found):
    return {name: span["seconds"] for name, span in found["spans"].items()}


def hours(found):
    return {name: span["ended_hour"] for name, span in found["spans"].items()}


class Spans(unittest.TestCase):
    """AC-003, AC-008 and REQ-005: the spans of one issue, worked by hand.

    The loop: ready 09:00, picked 09:20 (pickup 20 min, 10 of them held), first round ended 09:50 (first pass
    30 min), the run ended 10:30 (rework 40 min). Then from 10:30 to the merge at 14:00:
      10:30-10:40 ci (head a1's tests)      10:40-10:50 other (a draft, nothing running)
      10:50-11:00 review_wait               11:00-11:15 ci (head b1, while the review waits)
      11:15-11:30 review_wait               11:30-13:00 changes (until c1 is pushed)
      13:00-13:20 ci (head c1)              13:20-14:00 merge_wait (approved 13:10, checks passed 13:20)
    """

    def test_every_span_matches_the_hand_worked_answer(self):
        found = wait_times.spans(line(), timeline(), UTC)
        self.assertEqual(seconds(found), {"pickup": 1200, "first_pass": 1800, "rework": 2400, "ci": 2700,
                                          "review_wait": 1500, "changes": 5400, "merge_wait": 2400, "other": 600})
        self.assertEqual(found["held"], {"workers_busy": 600})

    def test_the_spans_add_up_to_ready_to_merged_to_the_second(self):
        found = seconds(wait_times.spans(line(), timeline(), UTC))
        self.assertEqual(sum(found.values()), 5 * 3600)  # 09:00 to 14:00

    def test_each_span_carries_the_hour_it_ended(self):
        self.assertEqual(hours(wait_times.spans(line(), timeline(), UTC)), {
            "pickup": 9, "first_pass": 9, "rework": 10, "ci": 13, "review_wait": 11, "changes": 13,
            "merge_wait": 14, "other": None})

    def test_a_span_ending_at_18_30_local_says_18(self):
        # The same pull request merged at 23:30 UTC, which is 18:30 five hours west.
        found = wait_times.spans(line(), timeline(raw_pr(merged="2026-11-02T23:30:00Z")), EAST)
        self.assertEqual(found["spans"]["merge_wait"]["ended_hour"], 18)

    def test_a_span_that_never_ended_is_null_with_a_null_hour_and_the_rest_still_add_up(self):
        pr = raw_pr(merged=None, closed="2026-11-02T14:00:00Z", reviews={"nodes": []}, timelineItems={"nodes": []})
        found = wait_times.spans(line(), timeline(pr), UTC)
        for name in ("review_wait", "changes", "merge_wait"):
            self.assertEqual(found["spans"][name], {"seconds": None, "ended_hour": None}, name)
        self.assertEqual(sum(v or 0 for v in seconds(found).values()), 5 * 3600)

    def test_no_required_checks_means_no_ci(self):
        found = wait_times.spans(line(), timeline(required=()), UTC)
        self.assertEqual(found["spans"]["ci"], {"seconds": None, "ended_hour": None})
        self.assertEqual(sum(v or 0 for v in seconds(found).values()), 5 * 3600)

    def test_a_line_with_no_ready_time_has_no_pickup(self):
        found = wait_times.spans(line(ready_at=None), timeline(), UTC)
        self.assertEqual(found["spans"]["pickup"], {"seconds": None, "ended_hour": None})
        self.assertEqual(found["spans"]["first_pass"]["seconds"], 1800)

    def test_unknown_github_spans_keep_the_loops(self):
        found = wait_times.spans(line(), None, UTC)
        self.assertEqual(seconds(found)["rework"], 2400)
        for name in wait_times.GITHUB_SPANS:
            self.assertIsNone(found["spans"][name]["seconds"], name)


class Normalize(unittest.TestCase):
    def test_it_keeps_times_and_states_and_no_login(self):
        found = timeline()
        text = json.dumps(found)
        for who in ("loop-bot", "reviewer"):
            self.assertNotIn(who, text)
        self.assertEqual([r["own"] for r in found["reviews"]], [True, False, False])
        self.assertEqual([h["pushed"] for h in found["heads"]],
                         ["2026-11-02T10:28:00Z", "2026-11-02T11:00:00Z", "2026-11-02T13:00:00Z"])
        self.assertEqual(found["drafts"], [["2026-11-02T10:29:00Z", "2026-11-02T10:50:00Z"]])
        self.assertEqual(found["required"], ["tests"])

    def test_a_pull_request_marked_draft_after_opening_is_a_draft_from_then(self):
        pr = raw_pr(timelineItems={"nodes": [{"__typename": "ConvertToDraftEvent", "createdAt": "2026-11-02T12:00:00Z"},
                                             {"__typename": "ReadyForReviewEvent", "createdAt": "2026-11-02T12:30:00Z"}]})
        self.assertEqual(timeline(pr)["drafts"], [["2026-11-02T12:00:00Z", "2026-11-02T12:30:00Z"]])


class Waits(unittest.TestCase):
    """REQ-004, REQ-006, REQ-007, AC-004, AC-009 and NFR-002: from history files and gh to each issue's spans."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.calls = []
        self.prs = {}  # (repo, head) -> list of pull requests the graphql query returns
        self.merged = {}  # repo -> the merged pull requests gh pr list returns
        self.failing = set()
        self.required = {("acme/factory", "main"): {"tests"}, ("acme/app", "staging"): {"build"}}
        for patch in (mock.patch.object(wait_times, "gh_json", self.fake_gh),
                      mock.patch.object(wait_times, "repo_of", self.fake_repo),
                      mock.patch.object(wait_times, "base_of", self.fake_base),
                      mock.patch.object(wait_times, "required_for",
                                        lambda repo, base: self.required.get((repo, base)))):
            patch.start()
            self.addCleanup(patch.stop)

    def fake_repo(self, root, project):
        return "acme/app" if project else "acme/factory"

    def fake_base(self, root, project):
        return "staging" if project else "main"

    def fake_gh(self, cwd, args):
        self.calls.append(list(args))
        if args[:2] == ["api", "graphql"]:
            fields = dict(a.split("=", 1) for a in args if "=" in a and not a.startswith("query="))
            repo = "{}/{}".format(fields["owner"], fields["name"])
            if repo in self.failing:
                return None
            return {"data": {"repository": {"pullRequests": {"nodes": self.prs.get((repo, fields["head"]), [])}}}}
        if args[:2] == ["pr", "list"]:
            repo = args[args.index("--repo") + 1]
            return None if repo in self.failing else self.merged.get(repo, [])
        raise AssertionError(args)

    def history(self, lines, project=None):
        folder = self.root / ".loop" / ("projects/" + project if project else "")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "history.jsonl").write_text("".join(json.dumps(l) + "\n" for l in lines), encoding="utf-8")

    def waits(self, **kwargs):
        return wait_times.waits(self.root, "2026-11-01", UTC, **kwargs)

    def test_an_issue_gets_its_spans_from_its_pull_request(self):
        self.history([line()])
        self.prs[("acme/factory", "loop/issue-7")] = [raw_pr()]
        found = self.waits()
        self.assertEqual([i["issue"] for i in found["issues"]], ["issue-7"])
        self.assertEqual(seconds(found["issues"][0])["changes"], 5400)
        self.assertEqual((found["unread"], found["left_out"], found["open"]), (0, 0, 0))

    def test_a_project_reads_its_own_repo_and_its_own_bases_required_checks(self):
        self.history([line(project="app")], project="app")
        pr = raw_pr()
        for c in pr["commits"]["nodes"]:  # the project's required check is build, not tests
            for s in c["commit"]["checkSuites"]["nodes"]:
                for run in s["checkRuns"]["nodes"]:
                    run["name"] = "build" if run["name"] == "tests" else run["name"]
        self.prs[("acme/app", "loop/issue-7")] = [pr]
        found = self.waits()
        self.assertEqual([(i["issue"], i["project"]) for i in found["issues"]], [("app/issue-7", "app")])
        self.assertEqual(seconds(found["issues"][0])["ci"], 2700)
        graphql = [c for c in self.calls if c[:2] == ["api", "graphql"]]
        self.assertIn("owner=acme", graphql[0])
        self.assertIn("name=app", graphql[0])

    def test_only_the_projects_asked_for(self):
        self.history([line()])
        self.history([line(issue=8, project="app")], project="app")
        self.prs[("acme/factory", "loop/issue-7")] = [raw_pr()]
        self.prs[("acme/app", "loop/issue-8")] = [raw_pr()]
        self.assertEqual([i["issue"] for i in self.waits(project="app")["issues"]], ["app/issue-8"])

    def test_a_failed_read_keeps_the_loop_spans_and_counts_it_unread(self):
        self.history([line()])
        self.failing.add("acme/factory")
        found = self.waits()
        self.assertEqual(found["unread"], 1)
        spans = seconds(found["issues"][0])
        self.assertEqual(spans["rework"], 2400)
        self.assertIsNone(spans["ci"])
        self.assertTrue(found["issues"][0]["unread"])

    def test_a_merged_pull_request_no_loop_run_opened_is_left_out(self):
        self.history([line()])
        self.prs[("acme/factory", "loop/issue-7")] = [raw_pr()]
        self.merged["acme/factory"] = [{"number": 40, "mergedAt": "2026-11-02T14:00:00Z"},
                                       {"number": 41, "mergedAt": "2026-11-03T09:00:00Z"},
                                       {"number": 2, "mergedAt": "2026-10-01T09:00:00Z"}]  # before since
        self.assertEqual(self.waits()["left_out"], 1)

    def test_a_version_1_line_is_left_out(self):
        self.history([{"v": 1, "issue": 3, "project": None, "started": "2026-11-02T08:00:00",
                       "ended": "2026-11-02T08:30:00", "outcome": "pr"}, line()])
        self.prs[("acme/factory", "loop/issue-7")] = [raw_pr()]
        found = self.waits()
        self.assertEqual(([i["issue"] for i in found["issues"]], found["left_out"]), (["issue-7"], 1))

    def test_a_run_that_opened_no_pull_request_of_its_own_adds_nothing(self):
        # A second run on the same branch: its pull request was opened by the first.
        self.history([line(), line(started="2026-11-02T15:00:00", ended="2026-11-02T15:30:00",
                                   round_ends=["2026-11-02T15:20:00"], ready_at="2026-11-02T14:50:00")])
        self.prs[("acme/factory", "loop/issue-7")] = [raw_pr()]
        self.assertEqual(len(self.waits()["issues"]), 1)

    def test_an_open_pull_request_is_counted_open_and_not_cached(self):
        self.history([line()])
        self.prs[("acme/factory", "loop/issue-7")] = [raw_pr(merged=None, closed=None)]
        found = self.waits()
        self.assertEqual((found["issues"], found["open"]), ([], 1))
        self.waits()
        self.assertEqual(len([c for c in self.calls if c[:2] == ["api", "graphql"]]), 2)

    def test_a_merged_pull_request_is_read_from_gh_once(self):
        self.history([line()])
        self.prs[("acme/factory", "loop/issue-7")] = [raw_pr()]
        first = self.waits()
        self.prs.clear()
        self.assertEqual(self.waits()["issues"], first["issues"])
        self.assertEqual(len([c for c in self.calls if c[:2] == ["api", "graphql"]]), 1)
        cache = (wait_times.names.state_dir(self.root) / wait_times.CACHE).read_text(encoding="utf-8")
        self.assertNotIn("reviewer", cache)

    def test_lines_that_ended_before_since_are_not_read(self):
        self.history([line(started="2026-10-20T09:20:00", ended="2026-10-20T10:30:00")])
        self.assertEqual(self.waits()["issues"], [])
        self.assertEqual(self.calls, [c for c in self.calls if c[:2] == ["pr", "list"]])

    def test_a_history_that_cant_be_read_is_skipped(self):
        folder = self.root / ".loop"
        folder.mkdir()
        (folder / "history.jsonl").write_bytes(b"\xff\xfe not utf-8\n")
        self.assertEqual(self.waits()["issues"], [])
        (folder / "history.jsonl").write_text("[" * 100_000 + "\n" + json.dumps(line()) + "\n", encoding="utf-8")
        self.prs[("acme/factory", "loop/issue-7")] = [raw_pr()]
        self.assertEqual(len(self.waits()["issues"]), 1)

    def test_no_history_reads_nothing_from_gh(self):
        found = self.waits()
        self.assertEqual((found["issues"], found["unread"], found["left_out"]), ([], 0, 0))
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
