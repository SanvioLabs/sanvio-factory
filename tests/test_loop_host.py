"""The loop's host seam (SPEC-011 FS-003, SPEC-013): the loop's steps call named operations on a tracker and a
code host, and only the GitHub classes run gh, so a second forge is new classes and never a second copy of the
steps."""

import ast
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import loop  # noqa: E402 (needs scripts/ on the path first)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_loop  # noqa: E402 (its run fixture, fake gh and stand-in agent, for TestMixedPair)

SOURCE = Path(loop.__file__).read_text(encoding="utf-8")

# The Loop methods whose GitHub calls T011 moved behind the host: the issue side of run's path.
ISSUE_SIDE = ("discover", "read_issue", "dependencies", "comment", "block", "retry_blocks", "clear_blocked",
              "run_one", "missing_labels", "whoami", "private_repo_problem")
# Methods that also make pull request calls, T012's: only their issue calls moved in T011.
ISSUE_CALLS_ONLY = ("scale",)


def gh_calls(node, first=None):
    """Each self.gh(...) call under node, as its line number; with first, only those whose first argument is
    that string."""
    found = []
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute) and sub.func.attr == "gh" \
                and isinstance(sub.func.value, ast.Name) and sub.func.value.id == "self":
            head = sub.args[0].value if sub.args and isinstance(sub.args[0], ast.Constant) else None
            if first is None or head == first:
                found.append(sub.lineno)
    return found


def either(run):
    """The loop's tracker and code host as one name, for the tests that list every operation's call: each
    operation is looked up on the side SPEC-013 puts it on."""
    class Either:
        def __getattr__(self, name):
            return getattr(run.tracker if name in TRACKER_OPS else run.code_host, name)
    return Either()


def loop_methods():
    """name -> the FunctionDef of each method of class Loop."""
    tree = ast.parse(SOURCE)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Loop")
    return {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}


class IssueSide(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.loop = loop.Loop(Path(self.tmp.name), {"ready_label": "loop-ready", "blocked_label": "loop:blocked",
                                                    "base": "main"})
        self.calls = []

        def gh(*args, stdin=None, timeout=None):
            self.calls.append((list(args), timeout))
            return 0, "out"
        patched = mock.patch.object(self.loop, "gh", side_effect=gh)
        patched.start()
        self.addCleanup(patched.stop)

    def test_the_issue_side_methods_call_no_gh_of_their_own(self):
        methods = loop_methods()
        for name in ISSUE_SIDE:
            with self.subTest(method=name):
                self.assertIn(name, methods)
                self.assertEqual(gh_calls(methods[name]), [], "Loop.{} still calls self.gh".format(name))
        for name in ISSUE_CALLS_ONLY:
            with self.subTest(method=name):
                self.assertEqual(gh_calls(methods[name], "issue"), [], "Loop.{} still calls gh issue".format(name))

    def test_the_loop_has_a_github_host(self):
        # SPEC-013: the one host is a tracker and a code host, each made once.
        self.assertIsInstance(self.loop.tracker, loop.GitHubTracker)
        self.assertIsInstance(self.loop.code_host, loop.GitHubCodeHost)
        self.assertIs(self.loop.tracker, self.loop.tracker)
        self.assertIs(self.loop.code_host, self.loop.code_host)

    def test_each_operation_makes_the_call_the_loop_made(self):
        host = either(self.loop)
        cases = [
            (lambda: host.repo_privacy(),
             ["repo", "view", "--json", "nameWithOwner,isPrivate", "-q",
              '.nameWithOwner + " " + (.isPrivate | tostring)'], None),
            (lambda: host.labels(timeout=7),
             ["api", "--paginate", "repos/{owner}/{repo}/labels?per_page=100", "--jq", ".[].name | @json"], 7),
            (lambda: host.login(), ["api", "user", "-q", ".login"], None),
            (lambda: host.list_ready("loop-ready"),
             ["issue", "list", "--state", "open", "--label", "loop-ready", "--limit", "1000", "--json",
              "number,title,body,labels,assignees"], None),
            (lambda: host.read_issue(5),
             ["api", "graphql", "-F", "owner={owner}", "-F", "name={repo}", "-F", "n=5", "-f",
              "query=" + loop.ISSUE_QUERY], None),
            (lambda: host.issue(5), ["api", "repos/{owner}/{repo}/issues/5"], None),
            (lambda: host.blocked_by(5),
             ["api", "--paginate", "repos/{owner}/{repo}/issues/5/dependencies/blocked_by", "--jq", ".[].number"],
             None),
            (lambda: host.closing_commits(5),
             ["api", "--paginate", "repos/{owner}/{repo}/issues/5/timeline", "--jq",
              '.[] | select(.event=="closed") | .commit_id // ""'], None),
            (lambda: host.closed_by(5),
             ["api", "graphql", "-F", "owner={owner}", "-F", "name={repo}", "-F", "n=5", "-f",
              "query=" + loop.CLOSED_BY_QUERY], None),
            (lambda: host.merged_prs("main"),
             ["pr", "list", "--state", "merged", "--base", "main", "--limit", "200", "--json", "number,body"], None),
            (lambda: host.comment(5, "hi"), ["issue", "comment", "5", "--body", "hi"], None),
            (lambda: host.remove_label(5, "loop-ready"), ["issue", "edit", "5", "--remove-label", "loop-ready"],
             None),
            (lambda: host.add_label(5, "loop:blocked"), ["issue", "edit", "5", "--add-label", "loop:blocked"], None),
            (lambda: host.issue_state(5), ["issue", "view", "5", "--json", "state", "-q", ".state"], None),
            (lambda: host.issue_labels(5), ["issue", "view", "5", "--json", "labels"], None),
        ]
        for call, argv, timeout in cases:
            self.calls.clear()
            with self.subTest(argv=argv[:3]):
                self.assertEqual(call(), (0, "out"))
                self.assertEqual(self.calls, [(argv, timeout)])


class NoGhOutsideTheHost(unittest.TestCase):
    """T012: every gh call the loop makes is the GitHub classes', so the loop's steps can't fork per forge (FS-003)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.loop = loop.Loop(Path(self.tmp.name), {"ready_label": "loop-ready", "blocked_label": "loop:blocked",
                                                    "base": "main"})
        self.calls = []

        def gh(*args, **kwargs):
            self.calls.append((list(args), kwargs))
            return 0, "out"
        patched = mock.patch.object(self.loop, "gh", side_effect=gh)
        patched.start()
        self.addCleanup(patched.stop)

    def test_no_gh_call_outside_the_host(self):
        tree = ast.parse(SOURCE)
        hosts = [n for n in tree.body if isinstance(n, ast.ClassDef)
                 and n.name in ("GitHubSide", "GitHubTracker", "GitHubCodeHost")]
        self.assertEqual(len(hosts), 3)
        inside = {id(n) for host in hosts for n in ast.walk(host)}
        outside = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                   and n.func.attr == "gh" and id(n) not in inside]
        self.assertEqual(outside, [], "gh called outside the GitHub classes at these lines of loop.py")

    def test_each_operation_makes_the_call_the_loop_made(self):
        host = either(self.loop)
        o = "repos/{owner}/{repo}"
        cases = [
            (lambda: host.fork_repo("me/r"), ["api", "repos/me/r"], {}),
            (lambda: host.open_prs("b", "url,number"),
             ["pr", "list", "--head", "b", "--state", "open", "--json", "url,number", "--limit", "20"], {}),
            (lambda: host.review_comments(4),
             ["api", "--paginate", o + "/issues/4/comments", "--jq", loop.REVIEW_COMMENTS_JQ], {}),
            (lambda: host.comment_kinds(4),
             ["api", "--paginate", o + "/issues/4/comments", "--jq", loop.COMMENT_KINDS_JQ], {}),
            (lambda: host.edit_comment(9, "text"),
             ["api", "--method", "PATCH", o + "/issues/comments/9", "-F", "body=@-"], {"stdin": "text"}),
            (lambda: host.post_comment(4, "text"), ["pr", "comment", "4", "--body-file", "-"], {"stdin": "text"}),
            (lambda: host.pr_state(4), ["pr", "view", "4", "--json", "state", "-q", ".state"], {}),
            (lambda: host.pr_comment("u", "hi"), ["pr", "comment", "u", "--body", "hi"], {}),
            (lambda: host.create_pr("main", "b", "T (#5)", "body"),
             ["pr", "create", "--base", "main", "--head", "b", "--title", "T (#5)", "--body", "body"], {}),
            (lambda: host.add_pr_label("u", "l"), ["pr", "edit", "u", "--add-label", "l"], {}),
            (lambda: host.remove_pr_label("u", "l"), ["pr", "edit", "u", "--remove-label", "l"], {}),
            (lambda: host.pr_closed("u"),
             ["pr", "view", "u", "--json", "state,closedAt", "-q", '.state + " " + (.closedAt // "")'], {}),
            (lambda: host.pr_tidy("u"),
             ["pr", "view", "u", "--json", "state,headRefOid,closedAt", "-q",
              '.state + " " + .headRefOid + " " + (.closedAt // "")'], {}),
            (lambda: host.pr_update("u"),
             ["pr", "view", "u", "--json", "state,headRefOid,baseRefName", "-q",
              '.state + " " + .headRefOid + " " + .baseRefName'], {}),
            (lambda: host.open_pulls(["--search", "x"], ["--json", "number"]),
             ["pr", "list", "--state", "open", "--search", "x", "--json", "number"], {}),
            (lambda: host.pull(4),
             ["pr", "view", "4", "--json", "number,title,headRefOid,baseRefName,isDraft,state"], {}),
            (lambda: host.named_runs("abc"),
             ["api", o + "/commits/abc/check-runs", "--paginate", "--jq", loop.NAMED_RUNS_JQ], {}),
            (lambda: host.check_runs("abc"),
             ["api", o + "/commits/abc/check-runs", "--paginate", "--jq", loop.CHECK_RUNS_JQ], {}),
            (lambda: host.statuses("abc"), ["api", o + "/commits/abc/status", "--paginate", "--jq", loop.STATUSES_JQ],
             {}),
            (lambda: host.pr_head(4), ["pr", "view", "4", "--json", "headRefOid"], {}),
            (lambda: host.pr_merge_state(4),
             ["pr", "view", "4", "--json",
              "state,headRefOid,baseRefName,isDraft,isCrossRepository,author,labels,body"], {}),
            (lambda: host.merge(4, "squash", "abc"), ["pr", "merge", "4", "--squash", "--match-head-commit", "abc"],
             {}),
            (lambda: host.changed_files(4),
             ["api", o + "/pulls/4/files", "--paginate", "--jq", loop.CHANGED_FILES_JQ], {}),
        ]
        for call, argv, kwargs in cases:
            self.calls.clear()
            with self.subTest(argv=argv[:3]):
                self.assertEqual(call(), (0, "out"))
                self.assertEqual(self.calls, [(argv, kwargs)])


# SPEC-013: the operations GitHubHost and AzureHost had before the split, each now on exactly one side.
TRACKER_OPS = {"labels", "login", "list_ready", "read_issue", "issue", "blocked_by", "closing_commits",
               "closed_by", "comment", "add_label", "remove_label", "issue_state", "issue_labels"}
CODE_HOST_OPS = {"login", "repo_privacy", "fork_repo", "merged_prs", "merged_naming", "open_prs", "create_pr", "pr_comment",
                 "pr_state", "pr_closed", "pr_tidy", "pr_update", "add_pr_label", "remove_pr_label",
                 "review_comments", "comment_kinds", "edit_comment", "post_comment", "open_pulls", "pull", "pr_head",
                 "pr_merge_state", "merge", "named_runs", "check_runs", "statuses", "changed_files"}
# Azure DevOps' own, checked before a work item is taken and before a run starts.
AZURE_TRACKER_ONLY, AZURE_CODE_HOST_ONLY = {"can_take"}, {"ready_to_run"}


def public_ops(cls):
    """cls's public methods, its own and inherited: its operations and any helpers it names without a _."""
    return {name for base in cls.__mro__ if base is not object for name, value in vars(base).items()
            if not name.startswith("_") and callable(value)}


class TestAdapterOperations(unittest.TestCase):
    """SPEC-013 REQ-002, AC-002: each host operation belongs to one adapter, a tracker or a code host. Each side has
    every operation of its own and none of the other side's, so the two together are exactly the operations the
    loop had before the split. Helpers aren't counted: a class may keep any it needs."""

    PAIRS = (("GitHubTracker", "GitHubCodeHost", set(), set()),
             ("AzureTracker", "AzureCodeHost", AZURE_TRACKER_ONLY, AZURE_CODE_HOST_ONLY))

    def test_the_two_lists_hold_39_operations_and_share_only_login(self):
        self.assertEqual(TRACKER_OPS & CODE_HOST_OPS, {"login"})
        self.assertEqual(len(TRACKER_OPS | CODE_HOST_OPS), 39)

    def test_each_side_has_its_operations_and_none_of_the_others(self):
        for tracker, code_host, tracker_only, code_host_only in self.PAIRS:
            with self.subTest(tracker=tracker):
                found = public_ops(getattr(loop, tracker))
                self.assertEqual((TRACKER_OPS | tracker_only) - found, set())
                self.assertEqual(found & ((CODE_HOST_OPS - {"login"}) | code_host_only), set())
            with self.subTest(code_host=code_host):
                found = public_ops(getattr(loop, code_host))
                self.assertEqual((CODE_HOST_OPS | code_host_only) - found, set())
                self.assertEqual(found & ((TRACKER_OPS - {"login"}) | tracker_only), set())

    def test_jira_has_every_tracker_operation_and_no_code_hosts(self):
        found = public_ops(loop.JiraTracker)  # SPEC-014: a tracker with no code host of its own
        self.assertEqual((TRACKER_OPS | AZURE_TRACKER_ONLY) - found, set())
        self.assertEqual(found & (CODE_HOST_OPS - {"login"}), set())

    def test_the_one_host_classes_are_gone(self):
        self.assertFalse(hasattr(loop, "GitHubHost"))
        self.assertFalse(hasattr(loop, "AzureHost"))


class TestAdapterCalls(unittest.TestCase):
    """SPEC-013 REQ-001, AC-001, FS-001: the loop reaches issues through self.tracker and pull requests through
    self.code_host, never one through the other, and nothing names the one host the split replaced."""

    def attribute_calls(self, owner):
        """(line, operation) for each self.<owner>.<operation> in loop.py."""
        found = []
        for node in ast.walk(ast.parse(SOURCE)):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Attribute) \
                    and node.value.attr == owner and isinstance(node.value.value, ast.Name) \
                    and node.value.value.id == "self":
                found.append((node.lineno, node.attr))
        return found

    def test_nothing_reaches_the_one_host(self):
        self.assertEqual(self.attribute_calls("host"), [])
        self.assertNotIn('__dict__.get("_host")', SOURCE)

    def test_the_tracker_is_asked_only_for_issues_and_the_code_host_only_for_pull_requests(self):
        wrong = [(line, "code_host", op) for line, op in self.attribute_calls("code_host")
                 if op in (TRACKER_OPS - {"login"}) | AZURE_TRACKER_ONLY]
        wrong += [(line, "tracker", op) for line, op in self.attribute_calls("tracker")
                  if op in (CODE_HOST_OPS - {"login"}) | AZURE_CODE_HOST_ONLY]
        self.assertEqual(wrong, [])
        self.assertTrue(self.attribute_calls("tracker"))
        self.assertTrue(self.attribute_calls("code_host"))

    def test_every_class_a_check_names_still_exists(self):
        missing = []
        for node in ast.walk(ast.parse(SOURCE)):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "isinstance" \
                    and len(node.args) == 2 and isinstance(node.args[1], ast.Name) \
                    and node.args[1].id.endswith(("Host", "Tracker", "Side")) and not hasattr(loop, node.args[1].id):
                missing.append((node.lineno, node.args[1].id))
        self.assertEqual(missing, [])

    def test_no_azure_devops_client_call_outside_its_classes(self):
        # AC-001's other half: the Azure DevOps client is reached only from AzureSide and its two sides.
        tree = ast.parse(SOURCE)
        azure = [n for n in tree.body if isinstance(n, ast.ClassDef)
                 and n.name in ("AzureSide", "AzureTracker", "AzureCodeHost")]
        self.assertEqual(len(azure), 3)
        inside = {id(n) for cls in azure for n in ast.walk(cls)}
        outside = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                   and n.func.attr in ("call", "identity") and isinstance(n.func.value, ast.Attribute)
                   and n.func.value.attr == "client" and id(n) not in inside]
        self.assertEqual(outside, [], "the Azure DevOps client called outside its classes at these lines of loop.py")

    def test_the_two_sides_share_only_their_base(self):
        # FS-001's intent: neither side can reach the other's work through a helper the two share.
        def names(cls):
            return {name for base in cls.__mro__ if base is not object for name in vars(base)
                    if not name.startswith("_")}
        for tracker, code_host, base in ((loop.GitHubTracker, loop.GitHubCodeHost, loop.GitHubSide),
                                         (loop.AzureTracker, loop.AzureCodeHost, loop.AzureSide)):
            with self.subTest(base=base.__name__):
                self.assertEqual(names(tracker) & names(code_host), names(base))
                self.assertLessEqual(names(base), {"NAME", "gh", "answer", "login"})

    def test_one_vendors_two_sides_ask_who_you_are_once(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        run = loop.Loop(Path(tmp.name), {"ready_label": "loop-ready", "blocked_label": "loop:blocked"})
        with mock.patch.object(run, "gh", return_value=(0, "pat\n")) as gh:
            self.assertEqual((run.whoami("tracker"), run.whoami(), run.whoami("tracker")), ("pat", "pat", "pat"))
        self.assertEqual(gh.call_count, 1)

    def test_the_tracker_and_the_code_host_are_never_one_object(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        run = loop.Loop(Path(tmp.name), {"ready_label": "loop-ready", "blocked_label": "loop:blocked"})
        self.assertIsNot(run.tracker, run.code_host)
        self.assertIsInstance(run.tracker, loop.GitHubTracker)
        self.assertIsInstance(run.code_host, loop.GitHubCodeHost)



class OwnBackendTracker(loop.GitHubTracker):
    """GitHub's issue calls answered by a backend of their own: the fake gh, run on a second state folder. With the
    code host on the first, a call sent to the wrong side lands in the wrong record, which one shared backend would
    hide (SPEC-013 FS-003)."""

    def __init__(self, run, state):
        super().__init__(run)
        self.state = state

    def gh(self, *args, stdin=None, timeout=None):
        return self.loop.sh(loop.gh_argv(list(args)), cwd=self.loop.repo, stdin=stdin, timeout=timeout,
                            env=dict(os.environ, LOOP_TEST_STATE=str(self.state)))


class ForeignTracker:
    """A tracker that is no GitHub or Azure DevOps class (SPEC-013 AC-004, FS-003): it has the tracker's operations
    and a NAME, nothing else, and signs in as a login of its own. Each other operation is answered by backend, so
    the answers are in the shapes a run reads; asked records each operation the loop asked of it."""

    NAME = "foreign"

    def __init__(self, backend, login):
        self.backend, self.me, self.asked = backend, login, []

    def __getattr__(self, name):
        if name not in TRACKER_OPS:
            raise AttributeError("a tracker has no " + name)

        def op(*args, **kwargs):
            self.asked.append(name)
            return (0, self.me + "\n") if name == "login" else getattr(self.backend, name)(*args, **kwargs)
        return op


class TestMixedPair(unittest.TestCase):
    """SPEC-013 AC-004: a tracker and a code host on two backends run one issue end to end. The issue is read from
    the tracker's, the pull request opened on the code host's, and neither is asked for the other's. The tracker is
    no vendor's class and signs in as someone other than the code host's login, so "assigned to me" is the
    tracker's login."""

    tearDown, lines, raw_lines = test_loop.TestAPass.tearDown, test_loop.TestAPass.lines, test_loop.TestAPass.raw_lines

    def setUp(self):
        test_loop.TestAPass.setUp(self)
        self.tracker_state = Path(self.tmp.name) / "tracker-state"
        self.tracker_state.mkdir()
        (self.tracker_state / "issues.json").write_text(json.dumps([test_loop.issue(12, assignees=["boards-me"])]), encoding="utf-8")
        (self.state / "issues.json").write_text("[]", encoding="utf-8")  # the code host's backend holds no issue

    def calls(self, state):
        path = state / "gh-calls"
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    def go(self):
        run = loop.Loop(self.work, self.cfg)
        self.tracker = ForeignTracker(OwnBackendTracker(run, self.tracker_state), "boards-me")
        run.__dict__["_tracker"] = self.tracker
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            run.run(once=True)

    def test_the_issue_comes_from_the_tracker_and_the_pull_request_goes_to_the_code_host(self):
        self.go()
        on_tracker, on_code_host = self.calls(self.tracker_state), self.calls(self.state)
        self.assertLessEqual(set(self.tracker.asked), TRACKER_OPS)
        self.assertIn("list_ready", self.tracker.asked)
        self.assertTrue(any(c.startswith("issue list") for c in on_tracker), on_tracker)
        self.assertTrue(any(c.startswith("pr create --base main --head loop/issue-12") for c in on_code_host),
                        on_code_host)
        self.assertEqual([c for c in on_code_host if c.startswith("issue ")], [])
        self.assertEqual([c for c in on_tracker if c.startswith("pr ")], [])

    def test_an_issue_assigned_to_the_code_hosts_login_is_someone_elses(self):
        # The code host signs in as pat; on the tracker that's another person, so the loop leaves the issue.
        (self.tracker_state / "issues.json").write_text(json.dumps([test_loop.issue(12, assignees=["pat"])]), encoding="utf-8")
        self.go()
        self.assertFalse(any(c.startswith("pr create") for c in self.calls(self.state)))



class TestStartLine(unittest.TestCase):
    """SPEC-013 OBS-001: run, run-one, review and review --pr each log one line naming the tracker and the code host,
    never an address or a credential, wherever either isn't GitHub's. A GitHub factory's log gains no line (Goal 2)."""

    setUp, tearDown = test_loop.TestAPass.setUp, test_loop.TestAPass.tearDown
    lines, raw_lines = test_loop.TestAPass.lines, test_loop.TestAPass.raw_lines
    starts = (("run", lambda run: run.run(once=True)), ("run-one", lambda run: run.run_one(12)),
              ("review", lambda run: run.review(once=True)), ("review --pr", lambda run: run.review_alone(7)))

    def hosts_lines(self):
        if not (self.work / ".loop" / "loop.log").exists():
            return []
        return [l for l in self.raw_lines() if l.split()[2] == "HOSTS"]

    def start_each(self):
        for name, start in self.starts:
            with self.subTest(command=name):
                before = len(self.hosts_lines())
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    start(loop.Loop(self.work, self.cfg))
                yield self.hosts_lines()[before:]

    def test_each_command_names_a_tracker_that_isnt_githubs_once(self):
        with mock.patch.object(loop.GitHubTracker, "NAME", "elsewhere", create=True):
            for found in self.start_each():
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].endswith(" HOSTS tracker elsewhere, code host github"), found[0])

    def test_github_on_both_sides_logs_no_line(self):
        for found in self.start_each():
            self.assertEqual(found, [])

    def test_azure_devops_names_its_own(self):
        run = loop.Loop(self.work, self.cfg)
        client = mock.Mock()
        repo = mock.Mock()
        run.__dict__.update(_tracker=loop.AzureTracker(run, repo, client), _code_host=loop.AzureCodeHost(run, repo,
                                                                                                             client))
        run.log_hosts()
        self.assertTrue(self.hosts_lines()[-1].endswith(" HOSTS tracker azure-devops, code host azure-devops"))


if __name__ == "__main__":
    unittest.main()
