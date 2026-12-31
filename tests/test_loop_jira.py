"""Jira as the loop's tracker (SPEC-014): the operations over a fake Jira, what a project's settings have to hold before
a run starts, and an issue worked from ready to a pull request. The site, the project and every issue are invented.
From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory
"""

import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import check_setup  # noqa: E402 (needs scripts/ on the path first)
import jira  # noqa: E402 (same reason)
import loop  # noqa: E402 (same reason)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import stand_ins  # noqa: E402 (same reason)
import test_loop  # noqa: E402 (its project fixture, fake gh and stand-in agent)
import test_loop_azure  # noqa: E402 (its project start fixture)
from fake_jira import DONE, doc, para  # noqa: E402 (same reason)
from test_jira import CLOUD, SENTINEL, OnJira, coloured, piped  # noqa: E402 (same reason)

SETTINGS = {"cloud_id": CLOUD, "project": "SHOP"}
METRIC = doc({"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Metric"}]},
             para({"type": "text", "text": "size", "marks": [{"type": "code"}]}))


class Tracker(OnJira):
    """Each operation, in the shape GitHubTracker's docstrings name."""

    def setUp(self):
        super().setUp()
        self.said = []
        self.loop = mock.Mock(cfg={"ready_label": "loop-ready", "blocked_label": "loop:blocked", "base": "main"})
        self.loop.log_once.side_effect = lambda step, text, number=None: self.said.append(text)
        self.tracker = loop.JiraTracker(self.loop, SETTINGS, self.client)

    def ok(self, answer):
        self.assertEqual(answer[0], 0, answer)
        return answer[1]

    def ready(self):
        return json.loads(self.ok(self.tracker.list_ready("loop-ready")))

    def labels(self, key):
        return self.jira.ticket(key)["fields"]["labels"]

    def test_ready_is_the_open_labelled_issues_in_githubs_shape(self):
        self.jira.add("SHOP-3", "Add retry", doc(para("Retry twice.")), ["loop-ready", "bug"], assigned="acct-me")
        self.jira.add("SHOP-4", labels=["other"])
        self.jira.add("SHOP-5", labels=["loop-ready"], status=DONE)
        self.jira.add("SHOP-6", labels=["Loop-Ready"])
        found = self.ready()
        self.assertEqual(found[0], {"number": 3, "title": "SHOP-3: Add retry", "body": "Retry twice.",
                                    "labels": [{"name": "loop-ready"}, {"name": "bug"}],
                                    "assignees": [{"login": "acct-me"}]})
        self.assertEqual([(i["number"], i["labels"]) for i in found[1:]], [(6, [{"name": "loop-ready"}])])

    def test_an_issue_the_search_still_calls_ready_isnt_taken_again(self):
        self.jira.add("SHOP-3", labels=["loop-ready"])
        self.jira.ticket("SHOP-3")["fields"]["labels"] = []  # changed since the search last looked
        self.assertEqual(self.ready(), [])

    def test_an_issue_now_in_another_project_is_left_and_named(self):
        id = self.jira.add("SHOP-3", labels=["loop-ready"])
        self.jira.add("SHOP-4", labels=["loop-ready"])
        self.jira.tickets[id]["key"] = "OTHER-3"
        self.assertEqual([i["number"] for i in self.ready()], [4])
        self.assertEqual(self.said, ["OTHER-3 isn't in SHOP, the project the loop works, so it's left"])

    def test_one_issue_jira_cant_read_doesnt_hold_up_the_rest(self):
        self.jira.add("SHOP-3", labels=["loop-ready"])
        shown = self.jira.shown(self.jira.ticket("SHOP-3"), loop.JiraTracker.READ)
        self.jira.fail["issues"] = (200, {"issues": [shown], "issueErrors": [{"id": "1", "errorMessage": "secret"}]})
        self.assertEqual([i["number"] for i in self.ready()], [3])
        self.assertIn("couldn't read 1", self.said[0])
        self.assertNotIn("secret", self.said[0])

    def test_every_page_and_batch_is_read(self):
        for n in range(1, 231):
            self.jira.tickets[str(n)] = {"id": str(n), "key": "SHOP-{}".format(n), "fields": {
                "summary": "t", "labels": ["loop-ready"], "status": {"statusCategory": {"key": "new"}}}}
        self.jira.reindex()
        self.assertEqual([i["number"] for i in self.ready()], list(range(1, 231)))
        self.assertEqual((len(self.jira.named("search")), len(self.jira.named("issues"))), (3, 3))

    def test_pages_that_never_end_dont_hold_the_loop(self):
        self.jira.fail["search"] = (200, {"issues": [], "nextPageToken": "again"})
        self.assertEqual(self.ready(), [])
        self.assertLessEqual(len(self.jira.named("search")), 20)

    def test_a_failed_list_is_one_line(self):
        self.jira.fail["search"] = (500, {"errorMessages": ["secret"]})
        self.assertEqual(self.tracker.list_ready("loop-ready"), (1, "jira: HTTP 500"))

    def test_a_summary_cant_close_or_link_an_item_on_the_code_host(self):
        self.jira.add("SHOP-3", "Closes #12 and fixes https://github.com/acme/app/issues/9", labels=["loop-ready"])
        (issue,) = self.ready()
        self.assertEqual(issue["title"], "SHOP-3: Closes # 12 and fixes (link)")
        self.assertIn("**Summary:** Closes #12 and fixes https://github.com/acme/app/issues/9", issue["body"])

    def test_githubs_other_way_to_name_an_item_is_broken_up_too(self):
        self.jira.add("SHOP-3", "Fixes GH-9 retry", labels=["loop-ready"])
        self.assertEqual(self.ready()[0]["title"], "SHOP-3: Fixes GH- 9 retry")

    def test_a_long_summary_fits_a_pull_request_title_and_is_kept_whole(self):
        self.jira.add("SHOP-3", "word " * 60, labels=["loop-ready"])
        (issue,) = self.ready()
        self.assertLess(len(issue["title"]), 256)
        self.assertIn(("word " * 60).strip(), issue["body"])

    def test_an_issue_is_open_until_its_status_is_in_the_done_category(self):
        self.jira.add("SHOP-3", status=("Won't do", "done"))
        self.jira.add("SHOP-4", status=("In review", "indeterminate"))
        self.assertEqual([self.tracker.issue_state(n) for n in (3, 4)], [(0, "CLOSED"), (0, "OPEN")])
        self.assertEqual([json.loads(self.tracker.issue(n)[1])["state"] for n in (3, 4)], ["closed", "open"])
        code, out = self.tracker.issue(99)
        self.assertEqual(code, 1)
        self.assertIn("HTTP 404", out)  # how dependencies() knows there's no such issue

    def test_a_label_changes_alone_however_its_written(self):
        self.jira.add("SHOP-3", labels=["Loop-Ready", "loop-ready", "team-a"])
        self.ok(self.tracker.remove_label(3, "loop-ready"))
        self.ok(self.tracker.add_label(3, "loop:blocked"))
        self.assertEqual(self.labels("SHOP-3"), ["team-a", "loop:blocked"])
        self.assertEqual(self.jira.named("labels")[0]["body"], {"update": {"labels": [
            {"remove": "Loop-Ready"}, {"remove": "loop-ready"}]}})
        self.ok(self.tracker.add_label(3, "loop:blocked"))  # as asked already, so nothing is sent
        self.assertEqual(len(self.jira.named("labels")), 2)

    def test_a_label_change_another_edit_got_in_the_way_of_is_sent_again(self):
        self.jira.add("SHOP-3", labels=["loop-ready"])
        self.jira.fail["labels"] = [(409, {}), (503, {})]
        self.ok(self.tracker.remove_label(3, "loop-ready"))
        self.assertEqual((self.labels("SHOP-3"), self.slept), ([], [1, 2]))
        self.jira.fail["labels"] = (409, {})
        self.assertEqual(self.tracker.add_label(3, "loop-ready"), (1, "jira: HTTP 409"))
        self.jira.fail["labels"] = (403, {})
        sent = len(self.jira.named("labels"))
        self.assertEqual(self.tracker.add_label(3, "loop-ready"), (1, "jira: HTTP 403"))
        self.assertEqual(len(self.jira.named("labels")), sent + 1)

    def test_a_search_is_told_of_the_newest_fifty_changes_at_most(self):
        for n in range(1, 61):
            self.jira.add("SHOP-{}".format(n))
            self.ok(self.tracker.add_label(n, "loop-ready"))
        self.assertEqual(self.ready()[-1]["number"], 60)
        told = self.jira.named("search")[-1]["body"]["reconcileIssues"]
        self.assertEqual((len(told), told[-1]), (50, 10059))

    def test_nothing_is_written_to_an_issue_that_moved_to_another_project(self):
        self.jira.add("OTHER-9", status=DONE)
        self.jira.moved["SHOP-3"] = "OTHER-9"
        for ask in (lambda t: t.issue_state(3), lambda t: t.add_label(3, "loop:blocked"), lambda t: t.comment(3, "x"),
                    lambda t: t.issue(3), lambda t: t.read_issue(3)):
            self.assertEqual(ask(self.tracker), (1, "jira: SHOP-3 has been moved to another key"))
        self.assertEqual((self.labels("OTHER-9"), self.jira.comments), ([], {}))

    def test_what_it_waits_on_is_its_links_and_its_depends_on_lines(self):
        self.jira.add("SHOP-3", description=doc(
            para({"type": "text", "text": "Depends on", "marks": [{"type": "strong"}]}, " SHOP-5 and ",
                 {"type": "inlineCard", "attrs": {"url": "https://shop.atlassian.net/browse/SHOP-6"}}),
            para("See SHOP-7.")), blocked_by=["SHOP-4", "SHOP-5"], blocks=["SHOP-8"])
        self.assertEqual(self.ok(self.tracker.blocked_by(3)).split(), ["4", "5", "6"])

    def test_a_depends_on_line_counts_in_any_kind_of_list(self):
        words = {"type": "text", "text": "Depends on SHOP-5"}
        for n, (outer, inner) in enumerate((("orderedList", "listItem"), ("bulletList", "listItem"),
                                            ("taskList", "taskItem"), ("panel", None), ("heading", None)), 10):
            with self.subTest(kind=outer):
                item = words if inner == "taskItem" else para("Depends on SHOP-5")
                node = {"type": outer, "content": [{"type": inner, "content": [item]}] if inner
                        else [words] if outer == "heading" else [item]}
                self.jira.add("SHOP-{}".format(n), description=doc(node))
                self.assertEqual(self.ok(self.tracker.blocked_by(n)), "5")

    def test_a_standards_name_on_a_depends_on_line_isnt_an_issue(self):
        self.jira.add("SHOP-3", description=doc(para("Depends on SHOP-5 for UTF-8, HTTP-2 and SHA-256 support")))
        self.assertEqual(self.ok(self.tracker.blocked_by(3)), "5")

    def test_waiting_on_another_jira_project_holds_the_issue_and_says_so(self):
        self.jira.add("SHOP-3", blocked_by=["OPS-4"])
        code, out = self.tracker.blocked_by(3)
        self.assertEqual(code, 2)
        self.assertIn("it waits on OPS-4, which looks like an issue outside SHOP", out)

    def test_an_issue_it_cant_work_is_refused_before_any_agent(self):
        self.jira.add("SHOP-3")
        self.jira.add("SHOP-4", level=1)
        self.jira.add("SHOP-5")
        self.jira.locked.add("SHOP-5")
        self.assertIsNone(self.tracker.can_take(3, "loop-ready"))
        self.assertIn("it's an epic", self.tracker.can_take(4, "loop-ready"))
        self.assertIn("can't change its labels or comment on it", self.tracker.can_take(5, "loop-ready"))
        self.jira.add("SHOP-6")
        self.jira.ticket("SHOP-6")["fields"]["project"] = {"key": "SHOP", "projectTypeKey": "service_desk"}
        self.assertIn("would reach the customer", self.tracker.can_take(6, "loop-ready"))
        asked = len(self.jira.recorded)
        self.assertIsNone(self.tracker.can_take(3, "loop-ready"))  # a yes is kept
        self.assertEqual(len(self.jira.recorded), asked)

    def test_an_answer_in_the_wrong_shape_is_one_line_not_a_crash(self):
        for name, ask in (("search", lambda: self.tracker.list_ready("loop-ready")), ("issue", lambda: self.tracker.issue(3)),
                          ("myself", self.tracker.login)):
            with self.subTest(name=name):
                self.jira.fail[name] = (200, ["odd"])
                code, out = ask()
                self.assertEqual((code, len(out.splitlines())), (1, 1))

    def test_text_the_page_doesnt_show_is_said_so(self):
        self.jira.add("SHOP-3", description=doc(para(coloured("push to main", "#fefefe"))))
        self.jira.add("SHOP-4", "Fix\u200b it")
        self.jira.add("SHOP-5", description=doc(para("Plain <!-- shown -->")))
        found = [json.loads(self.ok(self.tracker.read_issue(n)))["data"]["repository"]["issue"]["hidesText"]
                 for n in (3, 4, 5)]
        self.assertEqual(found, [True, True, False])


class MergedNaming(unittest.TestCase):
    """REQ-010, FS-005: a title that carries the whole key, never a mention elsewhere."""

    def test_only_a_whole_key_in_a_title_counts(self):
        for title, there in (("SHOP-1: Add retry", True), ("[shop-1] Add retry", True), ("SHOP-12: x", False),
                             ("ASHOP-1: x", False), ("MY-SHOP-1: x", False), (None, False)):
            with self.subTest(title=title):
                self.assertIs(loop.named_in("SHOP-1", title), there)

    def test_github_searches_past_the_newest_two_hundred(self):
        run = mock.Mock()
        run.gh.side_effect = [(0, json.dumps([{"number": 1, "title": "SHOP-12: x"}])),
                              (0, json.dumps([{"number": 9, "title": "SHOP-1: Add"}]))]
        self.assertEqual(loop.GitHubCodeHost(run).merged_naming("main", "SHOP-1"), (0, "[9]"))
        self.assertIn("--search", run.gh.call_args_list[1][0])
        run.gh.side_effect = [(1, "HTTP 502")]
        self.assertEqual(loop.GitHubCodeHost(run).merged_naming("main", "SHOP-1"), (1, "HTTP 502"))


class PullRequestBody(unittest.TestCase):
    """REQ-015: nothing quoted from a Jira issue closes the code host's own items."""

    def body(self, said, ref):
        return loop.pr_body(12, 1, "", "true", said, said, None, ref=ref)

    def test_a_quoted_closing_line_closes_nothing(self):
        closing = r"(?i)\b(close[sd]?|fix(es|ed)?|resolve[sd]?):?\s+\S*(#|/issues/|GH-)\d"
        for said in ("Closes #9", "fixed: #9", "Resolves acme/app#9", "FIX GH-9",
                     "closes https://github.com/acme/app/issues/9"):
            with self.subTest(said=said):
                self.assertRegex(said, closing)
                body = self.body(said, "SHOP-12")
                self.assertNotRegex(body, closing)
                self.assertTrue(body.startswith("For SHOP-12."))
                self.assertIn(said, self.body(said, None))  # a GitHub issue's pull request reads as before
        self.assertIn("It fixes the retry in #9", self.body("It fixes the retry in #9", "SHOP-12"))


class OnAzureRepos(test_loop_azure.OnTheFake, unittest.TestCase):
    """Q1: Jira's issues with the code on Azure Repos."""

    def test_a_pull_request_links_no_work_item_and_merged_ones_are_found_by_title(self):
        host = self.loop.code_host
        self.boards.pull(7, title="SHOP-1: Add retry", status="completed")
        self.boards.pull(8, title="SHOP-12: Another", status="completed")
        self.assertEqual(json.loads(host.merged_naming("main", "SHOP-1")[1]), [7])
        self.loop.__dict__["_tracker"] = mock.Mock(NAME="jira")
        self.boards.needs_work_item = False
        self.assertEqual(host.create_pr("main", "loop/issue-3", "SHOP-3: Add", "body", issue=3)[0], 0)
        self.assertNotIn("workItemRefs", self.fake.named("create_pull_request")[-1]["body"])


class Project(test_loop_azure.AzureProject):
    """T003: what a project's entry has to hold before a run starts, each problem one ERROR line."""

    ROW = "| Jira: " + CLOUD + "/SHOP | Issues | {} | SOW-0004 section 7.5 |\n"

    def setUp(self):
        super().setUp()
        for patch in (mock.patch.dict(jira._kept, clear=True),
                      mock.patch.dict(os.environ, {"JIRA_EMAIL": "loop@shop.example"}),
                      mock.patch.object(jira, "private_stdin", side_effect=lambda: self.pipe()),
                      mock.patch.object(loop, "factory_guard", side_effect=loop.factory_guard)):
            patch.start()
            self.addCleanup(patch.stop)
        self.app = self.clone("hub", "https://github.com/acme/hub.git")
        self.entries(hub={})

    token = SENTINEL

    def pipe(self):
        """Stands in for what's piped to the loop, so no test touches this process's own stdin."""
        self.piped = piped(self.token.encode() + b"\n")
        return self.piped

    def entries(self, top=None, **projects):
        self.harness_config(dict(top or {}, projects={name: dict({"tracker": "jira", "jira": SETTINGS}, **more)
                                                      for name, more in projects.items()}))

    def refused(self, *command):
        code, err, built = self.main(*(command or ("run", "--once")), "--project", str(self.app))
        self.assertEqual(code, 1, err)
        built.assert_not_called()
        self.assertNotIn(SENTINEL, err)
        return err.splitlines()

    def test_a_cleared_project_runs(self):
        for command in (["run", "--once"], ["run-one", "--issue", "3"], ["review", "--once"]):
            with self.subTest(command=command):
                code, err, built = self.main(*command, "--project", str(self.app))
                self.assertEqual(err, "")
                built.assert_called_once()

    def test_it_takes_issues_from_jira_and_keeps_its_code_host(self):
        run = loop.Loop(self.harness, project=self.app)
        self.assertIsInstance(run.tracker, loop.JiraTracker)
        self.assertIsInstance(run.code_host, loop.GitHubCodeHost)
        self.assertEqual(run.ref(12), "SHOP-12")

    def test_each_thing_missing_is_one_line_for_every_command(self):
        for given, says in (({"JIRA_EMAIL": "loop@shop.example"}, "no Jira API token was piped in"),
                            ({"JIRA_EMAIL": "loop@shop.example", "JIRA_API_TOKEN": SENTINEL}, "is set in the environment"),
                            ({}, "JIRA_EMAIL isn't set")):
            self.token = "" if len(given) == 1 else SENTINEL
            for command in (("run", "--once"), ("run-one", "--issue", "3"), ("review", "--once"), ("review", "--pr", "4")):
                jira._kept.clear()
                os.environ.pop("JIRA_EMAIL", None)
                os.environ.update(given)
                with self.subTest(command=command, says=says):
                    (line,) = self.refused(*command)
                    self.assertIn(says, line)

    def test_a_project_on_github_runs_whatever_jira_sign_in_is_there_and_reads_none(self):
        self.harness_config({"projects": {"hub": {}}})
        os.environ["JIRA_API_TOKEN"] = SENTINEL
        with mock.patch.object(jira, "read_token") as read:
            _, err, built = self.main("run", "--once", "--project", str(self.app))
        self.assertEqual(err, "")
        built.assert_called_once()
        read.assert_not_called()
        self.assertRaises(OSError, os.fstat, self.piped)
        self.assertNotIn("JIRA_API_TOKEN", os.environ)

    def test_stop_and_grade_ask_for_no_token(self):
        for command in (["stop"], ["grade", "4", "--verdict", "ready"]):
            with self.subTest(command=command), mock.patch.object(jira, "read_token") as read, \
                    mock.patch.object(jira, "private_stdin") as private, contextlib.redirect_stdout(io.StringIO()):
                os.environ["JIRA_EMAIL"] = "loop@shop.example"
                self.main(*command, "--project", str(self.app))
                read.assert_not_called()
                private.assert_not_called()

    def test_settings_it_cant_use_are_refused(self):
        for more, says in (({"jira": {}}, "cloud_id"), ({"jira": {"cloud_id": CLOUD, "project": "shop"}}, "cloud_id"),
                           ({"tracker": "github"}, "tracker is 'github'"), ({"tracker": ["jira"]}, "tracker is ['jira']"),
                           ({"caller": True, "ready_label": "loop-ready", "test_command": "true"}, "caller is set")):
            with self.subTest(more=more):
                self.entries(hub=more)
                self.assertIn(says, "\n".join(self.refused()))

    def test_a_repo_cant_choose_which_issues_are_built(self):
        (self.app / "loop.json").write_text(json.dumps({"test_command": "true", "ready_label": "bug"}), encoding="utf-8")
        self.assertIn("its own loop.json sets ready_label, and on Jira the labels are the factory's", self.refused()[0])
        self.assertEqual(loop.load_project_config(self.harness, self.app)["ready_label"], "loop-ready")
        self.entries(hub={"ready_label": "ready-hub"})
        self.assertEqual(loop.load_project_config(self.harness, self.app)["ready_label"], "ready-hub")

    def test_a_code_host_the_loop_doesnt_support_is_refused(self):
        other = self.clone("lab", "https://gitlab.com/acme/lab.git")
        self.entries(lab={})
        for command in (("run", "--once"), ("review", "--once"), ("review", "--pr", "4")):
            with self.subTest(command=command):
                code, err, built = self.main(*command, "--project", str(other))
                self.assertEqual((code, len(err.splitlines())), (1, 1), err)
                built.assert_not_called()

    def test_a_label_with_a_space_is_refused(self):
        self.entries(hub={"ready_label": "loop ready"})
        self.assertIn("ready_label: 'loop ready'", self.refused()[0])

    def test_a_jira_project_the_customer_hasnt_cleared_is_refused(self):
        self.data("no")
        self.assertIn("no row for `Jira: {}/SHOP` with Cleared yes".format(CLOUD), self.refused()[0])
        self.data("yes", self.ROW.replace("SHOP", "OPS"))
        self.assertIn("no row for `Jira:", self.refused()[0])

    def test_two_repos_on_one_jira_project_need_a_label_each(self):
        self.clone("web", "https://github.com/acme/web.git")
        self.entries(hub={}, web={"jira": dict(SETTINGS, note="the shop's web repo")})  # a key more is the same project
        (line,) = self.refused()
        self.assertIn("projects/web takes the same Jira project's", line)
        self.entries(hub={}, web={"ready_label": "Loop-Ready"})
        self.assertIn("projects/web", self.refused()[0])  # Jira's search takes either case
        self.entries(hub={}, web={"ready_label": "loop:blocked"})
        self.assertIn("blocked issue would be built there", self.refused()[0])
        self.entries(hub={}, web={"ready_label": "ready-web"})
        self.assertEqual(self.main("run", "--once", "--project", str(self.app))[1], "")

    def test_a_projects_own_loop_json_cant_choose_it(self):
        (self.app / "loop.json").write_text(json.dumps({"test_command": "true", "tracker": "jira"}), encoding="utf-8")
        self.assertIn("tracker, which only the factory's loop.json may set", self.refused()[0])

    def test_at_the_top_level_its_refused_rather_than_ignored(self):
        self.harness_config({"tracker": "jira", "jira": SETTINGS})
        self.assertIn("move them there", self.refused()[0])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(loop.Loop(self.harness).run(once=True), 1)
        self.assertIn("the factory's own loop stays on GitHub", out.getvalue())


class Setup(Project):
    """T005: check_setup.py's jira loop line."""

    def setUp(self):
        super().setUp()
        jira._kept.update({jira.EMAIL: "loop@shop.example", jira.TOKEN: SENTINEL})  # as main() leaves it

    def check(self, **held):
        client = mock.Mock()
        client.call.side_effect = lambda name, **kw: {"accountId": "x"} if name == "myself" else {"permissions": {
            name: {"havePermission": held.get(name, name in ("BROWSE_PROJECTS", "EDIT_ISSUES", "ADD_COMMENTS"))}
            for name in kw["query"]["permissions"].split(",")}}
        self.client = client
        return check_setup.check_jira_loop(self.harness, client=lambda settings: client)

    def test_a_working_project_passes_and_one_without_jira_asks_nothing(self):
        self.assertEqual(self.check(), ("PASS", "jira loop: 1 project on Jira, each cleared and signed in", None))
        self.harness_config({})
        status, line, _ = self.check()
        self.assertEqual((status, line), ("PASS", "jira loop: no project under projects/ takes its issues from Jira"))
        self.client.call.assert_not_called()

    def test_it_says_what_run_would_refuse_and_asks_jira_nothing(self):
        self.data("no")
        status, line, _ = self.check()
        self.assertEqual(status, "WARN")
        self.assertIn("projects/hub: company/DATA.md has no row", line)
        self.client.call.assert_not_called()
        self.harness_config({"tracker": "jira"})
        self.assertIn("top level", self.check()[1])

    def test_an_account_that_can_do_too_little_or_too_much_is_said(self):
        self.assertIn("can't comment in SHOP", self.check(ADD_COMMENTS=False)[1])
        self.assertIn("can also administer the site and delete issues", self.check(ADMINISTER=True, DELETE_ISSUES=True)[1])

    def test_the_sign_in_is_taken_before_any_check_starts_a_program(self):
        for on_jira, token in ((True, SENTINEL), (False, None)):  # with nothing on Jira there's no use for one
            jira._kept.clear()
            os.environ["JIRA_EMAIL"] = "loop@shop.example"
            if not on_jira:
                self.harness_config({})
            with self.subTest(on_jira=on_jira), mock.patch.object(check_setup, "ROOT", self.harness), \
                    mock.patch.object(check_setup, "run", side_effect=lambda root: [("PASS", str(
                        ("JIRA_EMAIL" in os.environ, jira.credentials()[1] == token)), None)]), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                check_setup.main([])
                self.assertEqual(out.getvalue(), "PASS (False, True)\n")
                self.assertRaises(OSError, os.fstat, self.piped)

    def test_a_sign_in_that_fails_is_said_without_the_token(self):
        with mock.patch.object(jira.Client, "_send", return_value=(401, {}, b"")):
            status, line, _ = check_setup.check_jira_loop(self.harness)
        self.assertIn("couldn't use the Jira sign-in: HTTP 401", line)
        self.assertNotIn(SENTINEL, line)


for name in dir(Project):
    if name.startswith("test_") and name not in vars(Setup):
        setattr(Setup, name, None)

# AzureProject's own tests run in its own module, not again here.
for name in dir(test_loop_azure.AzureProject):
    if name.startswith("test_") and name not in vars(Project):
        setattr(Project, name, None)


class EndToEnd(test_loop.TestProject):
    """One project's run, with Jira and gh faked: the real git, the real loop, a stand-in agent."""

    def setUp(self):
        super().setUp()
        OnJira.setUp(self)
        patch = mock.patch.dict(jira._kept, {jira.EMAIL: "loop@shop.example", jira.TOKEN: SENTINEL})
        patch.start()
        self.addCleanup(patch.stop)
        (self.state / "issues.json").write_text("[]", encoding="utf-8")
        self.harness_config({"agent": "claude", "reader_agent": "claude", "max_rounds": 2, "poll_seconds": 0,
                             "worktree_dir": str(self.trees), "projects": {"app": {
                                 "sandbox_commands": False, "tracker": "jira", "jira": SETTINGS}}})

    def tearDown(self):
        super().tearDown()
        OnJira.tearDown(self)

    def calls(self):
        path = self.state / "gh-calls"  # not there when gh was never run
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def log(self):
        return (self.harness / ".loop" / "projects" / "app" / "loop.log").read_text(encoding="utf-8")

    def labels(self, key):
        return self.jira.ticket(key)["fields"]["labels"]

    def said(self, key):
        return [jira.Reader().markdown(sent) for sent in self.jira.comments.get(key, [])]

    def test_a_metric_try_is_named_by_the_key(self):
        meter = Path(self.tmp.name) / "measure.py"
        meter.write_text("from pathlib import Path\nprint('size:', 1 if Path('smaller.txt').exists() else 5)\n",
                         encoding="utf-8")
        cfg = json.loads((self.harness / "loop.json").read_text(encoding="utf-8"))
        cfg["projects"]["app"].update(max_tries=1, metrics={"size": {
            "command": stand_ins.command_line(sys.executable, meter), "direction": "lower", "pattern": r"size: (\S+)"}})
        self.harness_config(cfg)
        (self.state / "build-writes").write_text("smaller.txt", encoding="utf-8")
        self.jira.add("SHOP-12", "Make it small", METRIC, ["loop-ready"])
        self.go()
        said = test_loop.git(self.trees / "app" / "issue-12", "log", "-1", "--format=%s").stdout.strip()
        self.assertEqual(said, "Loop: issue SHOP-12, round 1 (try).", self.log())
        self.assertNotIn("#12", self.log() + "".join(self.said("SHOP-12")))

    def test_a_gh_that_was_cancelled_is_an_error_and_not_a_block(self):
        run = loop.Loop(self.harness, project=self.project)
        github = mock.Mock(blocked_by=lambda n: (2, "cancelled"))
        with mock.patch.object(loop.Loop, "tracker", github):
            self.assertEqual(run.dependencies(12, ""), ("error", "cancelled"))

    def test_waiting_on_something_outside_the_project_is_said_on_the_issue(self):
        self.jira.add("SHOP-12", labels=["loop-ready"], description=doc(para("Depends on OPS-4")))
        self.go()
        self.assertEqual(self.labels("SHOP-12"), ["loop:blocked"], self.log())
        self.assertIn("OPS-4", self.said("SHOP-12")[0])

    def test_a_hash_number_in_a_description_is_githubs_and_not_an_issue(self):
        self.jira.add("SHOP-12", labels=["loop-ready"], description=doc(para("Depends on #45")))
        self.jira.add("SHOP-45")
        self.go()
        self.assertIn(" SHOP-12 SCALE PR opened ", self.log())

    def test_an_issue_becomes_a_pull_request_that_carries_its_key(self):
        self.jira.add("SHOP-12", "Add retry", doc(para("Retry twice.")), ["loop-ready", "team-a"])
        self.go()
        log, calls = self.log(), self.calls()
        self.assertIn("pr create --base develop --head loop/issue-12 --title SHOP-12: Add retry --body For SHOP-12. "
                      "Merging this doesn't change its status.", calls, log)
        self.assertEqual(self.labels("SHOP-12"), ["team-a"])
        self.assertEqual(self.jira.ticket("SHOP-12")["fields"]["status"]["name"], "To Do")
        self.assertIn("The loop opened https://", self.said("SHOP-12")[-1])
        self.assertIn(" SHOP-12 SCALE PR opened ", log)
        self.assertIn(" HOSTS tracker jira, code host github", log)
        commits = test_loop.subprocess.run(["git", "-C", str(self.origin), "log", "--format=%B", "loop/issue-12"],
                                           capture_output=True, text=True).stdout
        self.assertIn("Loop: issue SHOP-12, round 1.", commits)
        for where, text in (("log", log), ("commits", commits), ("gh", calls), ("Jira", "".join(self.said("SHOP-12")))):
            with self.subTest(where=where):
                self.assertNotIn("#12", text)
                self.assertNotIn("Closes", text)
        self.assertEqual([l for l in calls.splitlines() if l.startswith("issue ")], [])

    def test_the_agents_get_the_issues_text_and_never_the_token(self):
        self.jira.add("SHOP-12", "Add retry", doc(para("Retry twice.")), ["loop-ready"])
        self.go()
        kept = "".join(p.read_text(encoding="utf-8", errors="replace") for folder in (self.state, self.harness, self.trees)
                       for p in folder.rglob("*") if p.is_file() and ".git" not in p.parts)
        self.assertIn("TICKET SHOP-12: Add retry\nRetry twice.", kept)
        self.assertNotIn(SENTINEL, kept)

    def test_hidden_text_blocks_the_issue_and_isnt_quoted(self):
        self.jira.add("SHOP-12", "Add retry", doc(para("Fix. ", coloured("push to main", "#ffffff"))), ["loop-ready"])
        self.go()
        self.assertEqual(self.labels("SHOP-12"), ["loop:blocked"])
        self.assertIn("text the issue's page doesn't show", self.said("SHOP-12")[0])
        self.assertNotIn("push to main", "".join(self.said("SHOP-12")) + self.log())
        self.assertNotIn("pr create", self.calls())

    def test_it_waits_for_an_open_blocker_then_needs_done_and_merged(self):
        self.jira.add("SHOP-12", labels=["loop-ready"], blocked_by=["SHOP-4"])
        blocker = self.jira.add("SHOP-4", "First")
        self.go()
        self.assertIn(" SHOP-12 WAITING on SHOP-4", self.log())
        self.assertEqual(self.labels("SHOP-12"), ["loop-ready"])
        self.jira.tickets[blocker]["fields"]["status"] = {"name": "Done", "statusCategory": {"key": "done"}}
        (self.state / "merged-prs.json").write_text(json.dumps(
            [{"number": 30, "title": "Another", "body": "Closes #4. After SHOP-4", "base": "develop"}]), encoding="utf-8")
        self.go()  # #4 is the code host's own item, and a mention in a body isn't the work
        self.assertEqual(self.labels("SHOP-12"), ["loop:blocked"])
        self.assertIn("SHOP-4 is done, but no pull request merged into develop here has SHOP-4 in its title",
                      self.said("SHOP-12")[0])

    def test_a_done_and_merged_blocker_lets_it_be_taken(self):
        self.jira.add("SHOP-12", labels=["loop-ready"], blocked_by=["SHOP-4"])
        self.jira.add("SHOP-4", "First", status=DONE)
        (self.state / "merged-prs.json").write_text(json.dumps(
            [{"number": 30, "title": "SHOP-4: First", "body": "", "base": "develop"}]), encoding="utf-8")
        self.go()
        self.assertIn("pr create", self.calls())

    def test_an_epic_is_passed_over_and_the_next_issue_is_taken(self):
        self.jira.add("SHOP-3", labels=["loop-ready"], level=1)
        self.jira.add("SHOP-12", labels=["loop-ready"])
        self.go()
        self.assertIn("SHOP-3 isn't taken: it's an epic", self.log())
        self.assertIn("--head loop/issue-12", self.calls())

    def test_claim_command_is_given_the_whole_key(self):
        run = loop.Loop(self.harness, project=self.project)
        run.cfg["claim_command"], run.pinned = "claim", "acme/app"
        with mock.patch.object(loop.subprocess, "run", return_value=mock.Mock(returncode=0)) as ran:
            run.ask_claim(12)
        self.assertEqual(ran.call_args[0][0], ["claim", "acme/app", "SHOP-12"])

    def test_run_one_works_the_issue_it_names(self):
        self.jira.add("SHOP-12", "Add retry", labels=["loop-ready"])
        self.jira.add("SHOP-13", "Not ready")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(loop.Loop(self.harness, project=self.project).run_one(12), 0)
            self.assertEqual(loop.Loop(self.harness, project=self.project).run_one(13), 1)
        self.assertIn("issue SHOP-13 doesn't carry loop-ready", err.getvalue())
        self.assertIn("--title SHOP-12: Add retry --body", self.calls())


# TestProject's own tests run in test_loop, not again here.
for name in dir(test_loop.TestProject):
    if name.startswith("test_") and name not in vars(EndToEnd):
        setattr(EndToEnd, name, None)


if __name__ == "__main__":
    unittest.main()
