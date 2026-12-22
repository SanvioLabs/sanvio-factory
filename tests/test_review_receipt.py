"""A review receipt (#1031): review-pr leaves one only for a review that finished, on the commit it read, and the CI
check reports whether a pull request's head commit has one.

git is real, in scratch repos. GitHub is GitHub below, a stand-in for gh that keeps commit statuses per repo and
commit, so nothing here reaches the network.
"""
import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "review-pr" / "review_receipt.py"
WORKFLOW = ROOT / "examples" / "ci" / "review-receipt.yml"
SKILL = ROOT / "skills" / "review-pr" / "SKILL.md"
DOCS = ROOT / "docs" / "review-receipt.md"

_spec = importlib.util.spec_from_file_location("review_receipt", SCRIPT)
receipt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(receipt)

REPO = "example/shop"
OTHER = "example/warehouse"
SINCE = "c" * 40


class GitHub:
    """gh's answers: the commits and statuses each repo holds, and the check runs posted to it."""

    def __init__(self):
        self.here, self.commits, self.statuses, self.checks, self.calls = REPO, set(), [], [], []
        self.down, self.can_write, self.can_check, self.can_change, self.garbled = False, True, True, True, False

    def add(self, sha, repo=REPO, login="dana", **changed):
        row = {"id": 100 + len(self.statuses), "context": receipt.CONTEXT, "state": "success", "login": login,
               "description": "review-pr finished: ready, 2 changed files read since " + SINCE,
               "target_url": "https://github.com/{}/commit/{}".format(repo, sha)}
        self.statuses.append((repo, sha, dict(row, **changed)))

    def gh(self, *args, stdin=None):
        self.calls.append(args)
        if args[:2] == ("repo", "view"):
            return 0, json.dumps({"nameWithOwner": self.here, "url": "https://github.com/" + self.here})
        path = next(arg for arg in args if arg.startswith("repos/"))
        repo, _, rest = path[len("repos/"):].partition("/commits/") if "/commits/" in path else (path, "", "")
        if "/statuses?" in path:
            if self.down:
                return 1, ""
            if self.garbled:
                return 0, "<html>\n"
            sha = rest.partition("/")[0]
            return 0, "".join(json.dumps(row) + "\n" for r, s, row in reversed(self.statuses) if (r, s) == (repo, sha))
        if path.endswith("/check-runs?check_name=review%20receipt"):
            sha = rest.partition("/")[0]
            return 0, "".join("{}\n".format(n) for n, (r, body) in enumerate(self.checks, 1)
                              if (r, body["head_sha"]) == (repo, sha))
        if "/commits/" in path:
            return (0, rest + "\n") if (repo, rest) in self.commits else (1, '{"message":"No commit found"}')
        posted = re.fullmatch(r"repos/([^/]+/[^/]+)/(statuses/([0-9a-f]{40})|check-runs(?:/(\d+))?)", path)
        if posted.group(3):
            if not self.can_write:
                return 1, '{"message":"Not Found"}'
            fields = dict(args[n + 1].split("=", 1) for n, arg in enumerate(args) if arg == "-f")
            self.add(posted.group(3), posted.group(1), **fields)
            return 0, ""
        if not self.can_check:
            return 1, '{"message":"Resource not accessible by integration"}'
        self.posted = json.loads(stdin)
        if posted.group(4):
            if not self.can_change:
                return 1, '{"message":"Forbidden"}'
            at = int(posted.group(4)) - 1
            self.checks[at] = (posted.group(1), dict(self.checks[at][1], **self.posted))
        else:
            self.checks.append((posted.group(1), self.posted))
        return 0, ""


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()
        self.repo, self.report = self.dir / "repo", self.dir / "report.md"
        self.github = GitHub()
        for patch in (mock.patch.object(receipt, "gh", self.github.gh),
                      mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})):
            patch.start()
            self.addCleanup(patch.stop)

    def git(self, *args):
        return subprocess.run(("git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c",
                               "core.autocrlf=false") + args, cwd=self.repo, check=True, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, encoding="utf-8").stdout.strip()

    def commit(self, name, text="x\n"):
        (self.repo / name).write_bytes(text.encode("utf-8"))
        self.git("add", "-A")
        self.git("commit", "-q", "-m", name)
        return self.git("rev-parse", "HEAD")

    def branch(self):
        """A repo with main, and a branch off it that changes two files. Returns the branch's commit, on GitHub."""
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.commit("README")
        self.git("checkout", "-q", "-b", "change")
        self.commit("one.py")
        sha = self.commit("two.py")
        self.github.commits.add((REPO, sha))
        here = os.getcwd()
        os.chdir(self.repo)
        self.addCleanup(os.chdir, here)
        return sha

    def cli(self, *args, environ=None):
        """(exit code, everything printed)."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = receipt.main(list(args), environ or {})
        return code, out.getvalue()

    def write_report(self, sha, read=2, of=2, verdict="Verdict: ready.", more=""):
        self.report.write_bytes("Tests passed.\n\n{}Reviewed {}: {} of {} changed files.\n{}\n".format(
            more, sha, read, of, verdict).encode("utf-8"))

    def check(self, sha, *more, repo=REPO, environ=None):
        """The check run posted for sha."""
        code, out = self.cli("check", "--repo", repo, "--sha", sha, *more, environ=environ)
        self.assertEqual(code, 0, out)
        return self.github.posted


class Issuing(Case):
    def refused(self, why, *args):
        code, out = self.cli("issue", "--report", str(self.report), "--yes", *args)
        self.assertEqual(code, 1, out)
        self.assertIn(why, out)
        self.assertEqual(self.github.statuses, [])

    def test_a_finished_review_leaves_a_receipt_the_check_finds(self):
        sha = self.branch()
        code, out = self.cli("start", "--base", "main")
        self.assertEqual(code, 0, out)
        for word in (sha, REPO, "Changed files to read, since", ": 2.", "one.py", "two.py"):
            self.assertIn(word, out)
        self.write_report(sha)
        code, out = self.cli("issue", "--report", str(self.report), "--yes")
        self.assertEqual(code, 0, out)
        self.assertEqual([(repo, at) for repo, at, _ in self.github.statuses], [(REPO, sha)])
        posted = self.check(sha)
        self.assertEqual((posted["head_sha"], posted["conclusion"], posted["name"]), (sha, "success", "review receipt"))
        self.assertIn("ready", posted["output"]["title"])
        self.assertIn("dana", posted["output"]["summary"])

    def test_a_review_with_findings_finished_too_and_the_check_names_its_verdict(self):
        sha = self.branch()
        for verdict in receipt.VERDICTS:
            with self.subTest(verdict=verdict):
                self.cli("start", "--base", "main")
                self.write_report(sha, verdict="Verdict: {}.".format(verdict))
                self.assertEqual(self.cli("issue", "--report", str(self.report), "--yes")[0], 0)
                posted = self.check(sha)
                self.assertEqual(posted["conclusion"], "success")
                self.assertTrue(posted["output"]["title"].endswith(": " + verdict))
                self.assertIn("not that its findings were fixed", posted["output"]["summary"])

    def test_without_yes_it_shows_the_receipt_and_posts_nothing(self):
        sha = self.branch()
        self.cli("start", "--base", "main")
        self.write_report(sha, verdict="Verdict: changes needed.")
        code, out = self.cli("issue", "--report", str(self.report))
        self.assertEqual(code, 0)
        self.assertIn("review-pr finished: changes needed, 2 changed files read since " + self.git("rev-parse", "main"),
                      out)
        self.assertIn("Not posted", out)
        self.assertEqual(self.github.statuses, [])
        self.assertEqual(self.cli("issue", "--report", str(self.report), "--yes")[0], 0)  # still there to post

    def test_an_interrupted_review_gets_none(self):
        sha = self.branch()
        self.cli("start", "--base", "main")
        self.refused("can't be read")  # it never wrote a report
        self.report.write_bytes("Tests passed.\n\nReviewed {}: 2 of 2 changed files.\n".format(sha).encode())
        self.refused("doesn't end in a verdict")
        self.report.write_bytes(b"")
        self.refused("doesn't end in a verdict")
        self.write_report(sha, verdict="Verdict: ready.\nThen I ran out of time")
        self.refused("doesn't end in a verdict")

    def test_a_review_that_says_it_read_less_than_everything_gets_none(self):
        sha = self.branch()
        self.cli("start", "--base", "main")
        self.write_report(sha, read=1)
        self.refused("read 1 of 2 changed files")
        self.write_report(sha, read=1, of=1)  # nor by counting fewer files than the commit changes
        self.refused("counts 1 changed files, and this commit changes 2")
        self.report.write_bytes(b"Tests passed.\nVerdict: ready.\n")
        self.refused("exactly one line")
        self.write_report(sha, more="Reviewed {}: 1 of 2 changed files.\n".format(sha))
        self.refused("exactly one line")
        self.report.write_bytes("Reviewed {}: 2 of 2 changed files, one of them skimmed.\nVerdict: ready.\n".format(
            sha).encode("utf-8"))
        self.refused("exactly one line")

    def test_only_the_branchs_own_changes_are_counted(self):
        sha = self.branch()
        self.git("checkout", "-q", "main")
        self.commit("elsewhere.py", "unlike the others, so git sees no rename\n")  # main moved on
        self.git("checkout", "-q", "change")
        code, out = self.cli("start", "--base", "main")
        self.assertEqual(code, 0)
        self.assertIn(": 2.", out)
        self.assertNotIn("elsewhere.py", out)
        self.write_report(sha)
        self.assertEqual(self.cli("issue", "--report", str(self.report), "--yes")[0], 0)

    def test_a_review_that_was_never_started_gets_none(self):
        self.write_report(self.branch())
        self.refused("no review was started here")

    def test_a_receipt_is_used_up_so_the_next_review_starts_again(self):
        sha = self.branch()
        self.cli("start", "--base", "main")
        self.write_report(sha)
        self.assertEqual(self.cli("issue", "--report", str(self.report), "--yes")[0], 0)
        self.github.statuses.clear()
        self.refused("no review was started here")

    def test_a_commit_made_during_the_review_gets_none(self):
        sha = self.branch()
        self.cli("start", "--base", "main")
        self.write_report(sha)
        self.github.commits.add((REPO, self.commit("three.py")))
        self.refused("moved during the review")

    def test_a_report_about_another_commit_gets_none(self):
        self.branch()
        self.cli("start", "--base", "main")
        self.write_report("0" * 40)
        self.refused("about another commit")

    def test_uncommitted_changes_get_none_before_or_after(self):
        sha = self.branch()
        (self.repo / "one.py").write_bytes(b"changed\n")
        code, out = self.cli("start", "--base", "main")
        self.assertEqual(code, 1)
        self.assertIn("uncommitted changes", out)
        self.git("checkout", "--", "one.py")
        self.cli("start", "--base", "main")
        self.write_report(sha)
        (self.repo / "one.py").write_bytes(b"changed\n")
        self.refused("uncommitted changes")

    def test_an_untracked_file_doesnt_stop_it(self):
        sha = self.branch()
        (self.repo / "notes.txt").write_bytes(b"mine\n")
        self.assertEqual(self.cli("start", "--base", "main")[0], 0)
        self.write_report(sha)
        self.assertEqual(self.cli("issue", "--report", str(self.report), "--yes")[0], 0)

    def test_a_checkout_that_became_another_repo_gets_none(self):
        sha = self.branch()
        self.cli("start", "--base", "main")
        self.write_report(sha)
        self.github.here = OTHER
        self.github.commits.add((OTHER, sha))
        self.refused("the review started in " + REPO)

    def test_a_commit_github_hasnt_got_gets_none(self):
        sha = self.branch()
        self.github.commits.clear()
        self.cli("start", "--base", "main")
        self.write_report(sha)
        self.refused("push the branch")

    def test_someone_who_cant_write_to_the_repo_gets_none(self):
        sha = self.branch()
        self.github.can_write = False
        self.cli("start", "--base", "main")
        self.write_report(sha)
        self.refused("needs write access")

    def test_a_base_that_isnt_there_or_changes_nothing_is_refused(self):
        self.branch()
        for base, why in (("origin/nope", "there's no origin/nope"), ("change", "nothing changed"),
                          ("--output=x", "there's no --output=x")):
            with self.subTest(base=base):
                code, out = self.cli("start", "--base=" + base)
                self.assertEqual(code, 1)
                self.assertIn(why, out)
        self.assertFalse((self.repo / "x").exists())

    def test_yes_has_to_be_written_out(self):
        sha = self.branch()
        self.cli("start", "--base", "main")
        self.write_report(sha)
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            receipt.main(["issue", "--report", str(self.report), "--y"], {})
        self.assertEqual(self.github.statuses, [])

    def test_every_changed_file_counts_from_a_subfolder_too(self):
        self.branch()
        (self.repo / "sub").mkdir()
        self.commit("sub/three.py")
        self.git("config", "diff.relative", "true")
        os.chdir(self.repo / "sub")
        try:
            self.assertIn(": 3.", self.cli("start", "--base", "main")[1])
        finally:
            os.chdir(self.repo)

    def test_a_submodule_the_change_says_to_ignore_still_counts(self):
        self.branch()
        (self.repo / "lib").mkdir()
        self.git("update-index", "--add", "--cacheinfo", "160000,{},lib".format("d" * 40))
        (self.repo / ".gitmodules").write_bytes(b'[submodule "lib"]\n\tpath = lib\n\turl = ./lib\n\tignore = all\n')
        self.git("add", ".gitmodules")
        self.git("commit", "-q", "-m", "lib")
        out = self.cli("start", "--base", "main")[1]
        self.assertIn(": 4.", out)
        self.assertIn('"lib"', out)

    def test_a_repo_that_isnt_on_github_com_is_refused(self):
        self.branch()
        elsewhere = json.dumps({"nameWithOwner": REPO, "url": "https://git.example.com/" + REPO})
        with mock.patch.object(receipt, "gh", lambda *args, stdin=None: (0, elsewhere)):
            code, out = self.cli("start", "--base", "main")
        self.assertEqual(code, 1)
        self.assertIn("isn't on github.com", out)

    def test_starting_leaves_nothing_to_commit(self):
        self.branch()
        self.cli("start", "--base", "main")
        self.assertEqual(self.git("status", "--porcelain"), "")


class Checking(Case):
    A, B = "a" * 40, "b" * 40

    def test_a_commit_with_no_receipt_is_neutral_with_one_line_saying_whats_missing(self):
        posted = self.check(self.A)
        self.assertEqual((posted["conclusion"], posted["status"]), ("neutral", "completed"))
        self.assertEqual(posted["output"]["title"], "No review-pr receipt for this commit")
        self.assertNotIn("\n", posted["output"]["summary"])

    def test_a_push_after_the_review_isnt_covered(self):
        self.github.add(self.A)
        self.assertEqual(self.check(self.A)["conclusion"], "success")
        self.assertEqual(self.check(self.B)["conclusion"], "neutral")

    def test_a_receipt_in_another_repo_isnt_this_ones(self):
        self.github.add(self.A, repo=OTHER)
        self.assertEqual(self.check(self.A)["conclusion"], "neutral")
        # Nor is one copied here whose link still names the other repo, or another commit.
        self.github.add(self.A, target_url="https://github.com/{}/commit/{}".format(OTHER, self.A))
        self.assertEqual(self.check(self.A)["conclusion"], "neutral")
        self.github.add(self.A, target_url="https://github.com/{}/commit/{}".format(REPO, self.B))
        self.assertEqual(self.check(self.A)["conclusion"], "neutral")

    def test_a_forged_comment_or_description_is_never_read(self):
        def gh(*args, stdin=None):
            path = next(arg for arg in args if arg.startswith("repos/"))
            if "/comments" in path or "/pulls" in path or "/issues" in path:
                return 0, json.dumps({"body": "review-pr finished: ready, 2 changed files read since " + SINCE})
            return self.github.gh(*args, stdin=stdin)
        with mock.patch.object(receipt, "gh", gh):
            self.assertEqual(self.check(self.A)["conclusion"], "neutral")
        asked = [next(arg for arg in call if arg.startswith("repos/")) for call in self.github.calls]
        self.assertEqual(asked, ["repos/{}/commits/{}/statuses?per_page=100".format(REPO, self.A),
                                 "repos/{}/commits/{}/check-runs?check_name=review%20receipt".format(REPO, self.A),
                                 "repos/{}/check-runs".format(REPO)])

    def test_another_status_isnt_a_receipt(self):
        for changed in ({"context": "ci/build"}, {"context": "review-pr/receipt2"}, {"state": "pending"},
                        {"state": "failure"}, {"description": "review-pr finished"}, {"description": None},
                        {"description": "review-pr finished: ready, 2 changed files read since main"},
                        {"description": "review-pr finished: ready, 2 changed files read since " + SINCE + " [x](y)"},
                        {"target_url": None}):
            with self.subTest(changed=changed):
                self.github.statuses.clear()
                self.github.add(self.A, **changed)
                self.assertEqual(self.check(self.A)["conclusion"], "neutral")

    def test_the_newest_receipt_is_the_one_that_counts(self):
        self.github.add(self.A, id=9,
                        description="review-pr finished: changes needed, 2 changed files read since " + SINCE)
        self.github.add(self.A, id=10)
        self.assertTrue(self.check(self.A)["output"]["title"].endswith(": ready"))
        self.github.add(self.A, id=11, state="error")  # withdrawn
        self.assertEqual(self.check(self.A)["conclusion"], "neutral")

    def test_every_page_of_statuses_is_asked_for(self):
        self.check(self.A)
        self.assertIn("--paginate", self.github.calls[0])

    def test_no_answer_from_github_is_said_and_is_neither_a_pass_nor_no_receipt(self):
        self.github.add(self.A)
        for broken in ("down", "garbled"):
            with self.subTest(broken=broken):
                setattr(self.github, broken, True)
                posted = self.check(self.A)
                self.assertEqual(posted["conclusion"], "neutral")
                self.assertIn("Couldn't check", posted["output"]["title"])
                self.assertEqual(self.check(self.A, "--require")["conclusion"], "failure")
                setattr(self.github, broken, False)

    def test_only_require_makes_a_missing_receipt_fail(self):
        self.assertEqual(self.check(self.A, "--require")["conclusion"], "failure")
        self.github.add(self.A)
        self.assertEqual(self.check(self.A, "--require")["conclusion"], "success")

    def test_the_check_says_how_much_was_read_and_since_when(self):
        self.github.add(self.A)
        self.assertIn("read 2 changed files, counted from commit " + SINCE, self.check(self.A)["output"]["summary"])

    def test_a_login_is_shown_with_its_company_suffix_or_bot_mark(self):
        for login in ("dana", "dana_example", "github-actions[bot]"):
            with self.subTest(login=login):
                self.github.add(self.A, login=login)
                self.assertTrue(self.check(self.A)["output"]["summary"].startswith("`{}` recorded".format(login)))

    def test_a_login_that_isnt_one_isnt_shown(self):
        self.github.add(self.A, login="x](https://e.example)")
        self.assertNotIn("e.example", self.check(self.A)["output"]["summary"])

    def test_where_the_check_cant_be_posted_the_run_says_it_instead(self):
        self.github.can_check = False
        summary = self.dir / "summary.md"
        code, out = self.cli("check", "--repo", REPO, "--sha", self.A, environ={"GITHUB_STEP_SUMMARY": str(summary)})
        self.assertEqual(code, 0)
        self.assertIn("::notice::No review-pr receipt for this commit", out)
        self.assertIn("No review-pr receipt for this commit", summary.read_text(encoding="utf-8"))
        self.assertEqual(self.cli("check", "--repo", REPO, "--sha", self.A, "--require")[0], 1)

    def test_a_second_look_changes_the_first_ones_check_rather_than_adding_another(self):
        self.assertEqual(self.check(self.A)["conclusion"], "neutral")
        self.github.add(self.A)
        self.check(self.B)
        self.assertEqual(self.check(self.A)["conclusion"], "success")
        self.assertEqual([(body["head_sha"], body["conclusion"]) for _, body in self.github.checks],
                         [(self.A, "success"), (self.B, "neutral")])

    def test_a_check_that_isnt_ours_to_change_gets_a_new_one_beside_it(self):
        self.check(self.A)
        self.github.can_change = False
        self.github.add(self.A)
        self.assertEqual(self.check(self.A)["conclusion"], "success")
        self.assertEqual(len(self.github.checks), 2)

    def test_a_repo_or_commit_that_isnt_one_asks_github_nothing(self):
        for repo, sha in (("example", self.A), (REPO, "main"), (REPO, "a" * 12), ("example/shop/x", self.A)):
            with self.subTest(repo=repo, sha=sha):
                self.assertEqual(self.cli("check", "--repo", repo, "--sha", sha)[0], 1)
        self.assertEqual(self.github.calls, [])


class TheWorkflow(unittest.TestCase):
    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")
        self.code = "\n".join(line for line in self.text.splitlines() if not line.lstrip().startswith("#"))

    def test_it_asks_for_no_more_than_it_needs(self):
        block = re.search(r"^permissions:\n((?:  .+\n)+)", self.code, re.M).group(1)
        self.assertEqual(block, "  contents: read\n  statuses: read\n  checks: write\n")
        self.assertNotIn("pull_request_target", self.text)
        self.assertNotIn("secrets.", self.code)

    def test_every_push_is_looked_at(self):
        self.assertIn("  pull_request:\n    types: [opened, synchronize, reopened]\n", self.code)

    def test_looks_at_one_commit_take_turns_and_another_status_holds_none_up(self):
        self.assertEqual(re.search(r"(?m)^  group: (.+)$", self.code).group(1),
                         "review-receipt-${{ github.event.pull_request.head.sha || github.event.sha }}-"
                         "${{ github.event.context != 'review-pr/receipt' && github.event.context || '' }}")
        # A cancelled job stays on the commit as a check that didn't pass.
        self.assertIn("  cancel-in-progress: false\n", self.code)

    def test_it_looks_at_the_head_commit_and_not_the_merge(self):
        self.assertIn("SHA: ${{ github.event.pull_request.head.sha || github.event.sha }}", self.code)
        self.assertNotIn("github.sha", self.code)

    def test_the_script_comes_from_the_base_branch(self):
        self.assertIn("ref: ${{ github.event.pull_request.base.ref || github.event.repository.default_branch }}",
                      self.code)
        self.assertEqual(self.code.count("uses: actions/checkout@"), 1)
        self.assertIn("persist-credentials: false", self.code)

    def test_it_runs_again_for_a_receipt_and_for_no_other_status(self):
        self.assertRegex(self.code, r"(?m)^  status:$")
        self.assertIn("github.event.context == '{}'".format(receipt.CONTEXT), self.code)

    def test_only_the_projects_switch_makes_it_fail(self):
        self.assertIn("REQUIRED: ${{ vars.REVIEW_RECEIPT_REQUIRED }}", self.code)
        self.assertEqual(self.code.count("--require"), 1)
        self.assertRegex(self.code, r'if \[ "\$\{REQUIRED,,\}" = "true" \]; then\n +python3 -I "\$script" check .+ '
                                    r'--require\n')

    def test_the_job_isnt_named_as_the_check_is(self):
        self.assertNotRegex(self.code, r"(?m)^ +name: {}$".format(receipt.CHECK_NAME))

    def test_no_expression_reaches_the_shell(self):
        for block in re.findall(r"(?m)^        run: \|\n((?:          .*\n|\n)+)", self.code + "\n"):
            self.assertNotIn("${{", block)


class TheSkillAndTheDocs(unittest.TestCase):
    def test_the_skill_asks_for_the_line_the_script_reads(self):
        skill = SKILL.read_text(encoding="utf-8")
        self.assertIn("`Reviewed <the full commit>: <files read> of <files changed> changed files.`", skill)
        line = "Reviewed {}: 3 of 3 changed files.".format("a" * 40)
        self.assertTrue(receipt.REVIEWED.fullmatch(line))
        for command in ("python3 -I <skill>/review_receipt.py start --base",
                        "python3 -I <skill>/review_receipt.py issue --report"):
            self.assertIn(command, skill)

    def test_the_skill_posts_one_only_on_a_yes(self):
        skill = " ".join(SKILL.read_text(encoding="utf-8").split())
        self.assertIn("Post it only when the person says yes to it.", skill)
        self.assertIn("Never post a comment on the PR, or a receipt, unless a human says so", skill)

    def test_a_change_to_the_skill_itself_gets_none(self):
        skill = " ".join(SKILL.read_text(encoding="utf-8").split())
        self.assertIn("is inside the checkout under review and the change touches it", skill)
        self.assertIn("A change can't vouch for itself with its own script.", skill)

    def test_every_report_that_can_get_a_receipt_ends_as_the_script_needs(self):
        skill = " ".join(SKILL.read_text(encoding="utf-8").split())
        self.assertIn("When step 6 or step 7 applies, the report ends with the verdict line, in plain text and with "
                      "nothing after it.", skill)
        self.assertEqual(tuple(re.search(r"Verdict: <(.+?)>\.", skill).group(1).split(" | ")), receipt.VERDICTS)

    def test_a_pull_request_whose_commit_isnt_checked_out_gets_none(self):
        skill = " ".join(SKILL.read_text(encoding="utf-8").split())
        self.assertIn("compare `gh pr view <n> --json headRefOid -q .headRefOid` with `git rev-parse HEAD`", skill)

    def test_the_docs_say_what_it_proves_and_what_it_doesnt(self):
        docs = " ".join(DOCS.read_text(encoding="utf-8").split())
        for words in ("exactly that commit", "**That the findings were fixed.**", "**That nobody faked it.**",
                      "REVIEW_RECEIPT_REQUIRED", "No review-pr receipt for this commit"):
            self.assertIn(words, docs)


if __name__ == "__main__":
    unittest.main()
