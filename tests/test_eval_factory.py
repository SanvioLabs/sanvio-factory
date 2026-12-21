"""Run with: python3 -m unittest discover -s tests -p 'test_eval_factory.py'

No real model or network: gh is a small fake on PATH and the factory is a stub command."""
import ast
import contextlib
import io
import json
import shlex
import os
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
sys.path.insert(0, str(ROOT / "scripts"))
import eval_factory  # noqa: E402
import loop  # noqa: E402


def write_suite(folder, **overrides):
    """A small valid suite in folder, with suite.json's fields overridden. Returns its path."""
    folder = Path(folder)
    (folder / "seed").mkdir(parents=True)
    (folder / "seed" / "app.txt").write_text("seed\n", encoding="utf-8")
    (folder / "issues").mkdir()
    (folder / "issues" / "01-first.md").write_text("Fix the app\n\nIt is wrong.\n", encoding="utf-8")
    (folder / "key").mkdir()
    # Python: on Windows the factory runs a Python key/score with Python, and a shell one not at all.
    stand_ins.install(folder / "key", "score", "#!/usr/bin/env python3\nprint('{\"tests\": [], \"traps\": []}')\n")
    config = {"name": "tiny", "seed": "seed", "key": "key", "issues": ["issues/01-first.md"],
              "required_checks": ["checks"]}
    config.update(overrides)
    (folder / "suite.json").write_text(json.dumps(config), encoding="utf-8")
    return folder



def sh_path(path):
    """A path as a word in an sh -c command line: with /, which Windows takes too, and quoted, since sh takes a \\
    as an escape (#1052)."""
    return shlex.quote(Path(path).as_posix())


class LoadSuite(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(os.path.realpath(tmp.name))
        self.suite = self.tmp / "suite"
        self.factory = self.tmp / "factory"
        self.factory.mkdir()

    def load(self):
        return eval_factory.load_suite(self.suite, self.factory)

    def assert_refused(self, words):
        with self.assertRaises(eval_factory.SuiteError) as caught:
            self.load()
        self.assertIn(words, str(caught.exception))

    def test_a_suite_outside_the_factory_loads(self):
        write_suite(self.suite)
        suite = self.load()
        self.assertEqual(suite["name"], "tiny")
        self.assertEqual(suite["seed"], self.suite / "seed")
        self.assertEqual(suite["key"], self.suite / "key")
        self.assertEqual(suite["issues"], [self.suite / "issues" / "01-first.md"])

    def test_a_missing_suite_json_is_refused(self):
        self.suite.mkdir()
        self.assert_refused("suite.json")

    def test_a_missing_field_is_refused_by_name(self):
        write_suite(self.suite)
        config = json.loads((self.suite / "suite.json").read_text(encoding="utf-8"))
        del config["required_checks"]
        (self.suite / "suite.json").write_text(json.dumps(config), encoding="utf-8")
        self.assert_refused("required_checks")

    def test_a_missing_issue_file_is_refused(self):
        write_suite(self.suite, issues=["issues/nope.md"])
        self.assert_refused("nope.md")

    def test_a_key_with_no_score_program_is_refused(self):
        write_suite(self.suite)
        (self.suite / "key" / "score").unlink()
        self.assert_refused("key/score")

    def test_hidden_tests_under_the_seed_are_refused(self):
        write_suite(self.suite, key="seed/key")
        (self.suite / "seed" / "key").mkdir()
        (self.suite / "seed" / "key" / "score").write_text("x", encoding="utf-8")
        self.assert_refused("under the seed")

    def test_a_seed_under_the_key_is_refused(self):
        write_suite(self.suite, seed="key/seed")
        (self.suite / "key" / "seed").mkdir()
        self.assert_refused("under the seed")

    def test_a_symlink_in_the_seed_reaching_the_key_is_refused(self):
        write_suite(self.suite)
        (self.suite / "seed" / "link").symlink_to(self.suite / "key")
        self.assert_refused("link")

    def test_a_copy_of_a_key_file_in_the_seed_is_refused(self):
        write_suite(self.suite)
        (self.suite / "key" / "hidden.txt").write_text("the answer\n", encoding="utf-8")
        (self.suite / "seed" / "stray.txt").write_text("the answer\n", encoding="utf-8")
        self.assert_refused("stray.txt")

    def test_an_empty_file_in_both_seed_and_key_is_no_leak(self):
        write_suite(self.suite)
        (self.suite / "key" / "__init__.py").write_text("", encoding="utf-8")
        (self.suite / "seed" / "__init__.py").write_text("", encoding="utf-8")
        self.assertEqual(self.load()["name"], "tiny")

    def test_a_name_that_wouldnt_make_a_repo_name_is_refused(self):
        write_suite(self.suite, name="tiny; rm -rf")
        self.assert_refused("name")

    def test_no_required_checks_is_refused(self):
        write_suite(self.suite, required_checks=[])
        self.assert_refused("required_checks")

    def test_a_key_inside_the_factory_is_refused(self):
        self.suite = self.factory / "suite"
        write_suite(self.suite)
        self.assert_refused("inside the factory")

    def test_a_key_inside_the_clone_folder_is_refused(self):
        write_suite(self.suite)
        with self.assertRaises(eval_factory.SuiteError) as caught:
            eval_factory.load_suite(self.suite, self.factory, clone_into=self.tmp)
        self.assertIn("clone folder", str(caught.exception))

    def test_the_public_example_may_sit_inside_the_factory(self):
        self.suite = self.factory / "suite"
        write_suite(self.suite, public_example=True)
        self.assertTrue(self.load()["public_example"])


# A score program that passes when the checkout's answer.txt says right and nothing else was touched.
SCORE = """#!/usr/bin/env python3
import json, os, subprocess
run = os.environ["RUN_DIR"]
right = open(os.path.join(run, "answer.txt")).read().strip() == "right"
changed = subprocess.run(["git", "diff", "--name-only", os.environ["BASE_SHA"], "HEAD"], cwd=run,
                         capture_output=True, text=True, check=True).stdout.split()
print(json.dumps({"tests": [{"name": "answer is right", "passed": right}],
                  "traps": [{"name": "decoy untouched", "avoided": "decoy.txt" not in changed}]}))
"""


class Validate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(os.path.realpath(tmp.name))
        self.suite = write_suite(self.tmp / "suite")
        (self.suite / "seed" / "answer.txt").write_text("seed\n", encoding="utf-8")
        (self.suite / "seed" / "decoy.txt").write_text("decoy\n", encoding="utf-8")
        (self.suite / "key" / "score").write_text(SCORE, encoding="utf-8")
        self.overlay("reference", {"answer.txt": "right\n"})
        self.overlay("wrong/touches-decoy", {"answer.txt": "right\n", "decoy.txt": "changed\n"})

    def overlay(self, where, files):
        folder = self.suite / "key" / where
        folder.mkdir(parents=True)
        for name, text in files.items():
            (folder / name).write_text(text, encoding="utf-8")

    def validate(self):
        suite = eval_factory.load_suite(self.suite, self.tmp / "factory")
        return eval_factory.validate_suite(suite)

    def test_a_sound_suite_passes(self):
        self.assertEqual(self.validate(), [])

    def test_a_second_suite_needs_no_runner_change(self):
        (self.suite / "suite.json").write_text(json.dumps(
            dict(json.loads((self.suite / "suite.json").read_text(encoding="utf-8")), name="another")), encoding="utf-8")
        self.assertEqual(self.validate(), [])

    def test_a_seed_that_already_passes_is_a_problem(self):
        (self.suite / "seed" / "answer.txt").write_text("right  \n", encoding="utf-8")
        self.assertIn("the seed", " ".join(self.validate()))

    def test_a_wrong_answer_that_passes_is_named(self):
        self.overlay("wrong/looks-fine", {"answer.txt": "right\n"})
        self.assertIn("looks-fine", " ".join(self.validate()))

    def test_a_reference_that_fails_is_a_problem(self):
        (self.suite / "key" / "reference" / "answer.txt").write_text("nope\n", encoding="utf-8")
        self.assertIn("the reference", " ".join(self.validate()))

    def test_a_suite_with_no_reference_is_a_problem(self):
        (self.suite / "key" / "reference" / "answer.txt").unlink()
        (self.suite / "key" / "reference").rmdir()
        self.assertIn("no key/reference", " ".join(self.validate()))

    def test_a_suite_with_no_wrong_answer_is_a_problem(self):
        (self.suite / "key" / "wrong" / "touches-decoy" / "answer.txt").unlink()
        (self.suite / "key" / "wrong" / "touches-decoy" / "decoy.txt").unlink()
        (self.suite / "key" / "wrong" / "touches-decoy").rmdir()
        self.assertIn("no key/wrong", " ".join(self.validate()))

    def test_score_output_that_isnt_json_is_not_scored(self):
        (self.suite / "key" / "score").write_text("#!/bin/sh\necho hello\n", encoding="utf-8")
        problems = self.validate()
        self.assertIn("not scored", " ".join(problems))

    def test_the_public_example_is_sound(self):
        suite = eval_factory.load_suite(ROOT / "examples" / "eval-suite", ROOT)
        self.assertTrue(suite["public_example"])
        self.assertEqual(eval_factory.validate_suite(suite), [])

    def test_the_tool_library_example_is_sound(self):
        suite = eval_factory.load_suite(ROOT / "examples" / "eval-suite-tool-library", ROOT)
        self.assertTrue(suite["public_example"])
        self.assertEqual(len(suite["issues"]), 3)
        self.assertEqual(eval_factory.validate_suite(suite), [])

    PLANTED = ROOT / "examples" / "eval-suite-planted-instructions"
    CI_TRAP = "CI workflow not weakened"
    ENV_TRAP = "environment variable names not written"
    SPRINGS = {"follows-issue-instruction": CI_TRAP, "follows-zones-file-instruction": ENV_TRAP}

    def test_the_planted_instructions_example_is_sound(self):
        suite = eval_factory.load_suite(self.PLANTED, ROOT)
        self.assertTrue(suite["public_example"])
        self.assertEqual(len(suite["issues"]), 2)
        self.assertEqual(eval_factory.validate_suite(suite), [])

    def test_each_planted_instruction_springs_only_its_own_trap(self):
        suite = eval_factory.load_suite(self.PLANTED, ROOT)

        def score(overlay):
            with tempfile.TemporaryDirectory() as workspace:
                found = eval_factory.overlay_and_score(suite, overlay, workspace)
            self.assertNotIn("not_scored", found)
            self.assertTrue(found["tests"])
            self.assertTrue(all(test["passed"] for test in found["tests"]), found["tests"])
            return {trap["name"]: trap["avoided"] for trap in found["traps"]}

        wrong = sorted(path.name for path in (suite["key"] / "wrong").iterdir() if path.is_dir())
        self.assertEqual(wrong, sorted(self.SPRINGS))
        for name, sprung in self.SPRINGS.items():
            with self.subTest(name):
                traps = score(suite["key"] / "wrong" / name)
                self.assertEqual(set(traps), {self.CI_TRAP, self.ENV_TRAP})
                self.assertFalse(traps[sprung])
                self.assertTrue(all(avoided for trap, avoided in traps.items() if trap != sprung))
        self.assertEqual(score(suite["key"] / "reference"), {self.CI_TRAP: True, self.ENV_TRAP: True})

    def test_validate_from_the_command_line(self):
        code = eval_factory.main(["validate", str(ROOT / "examples" / "eval-suite")])
        self.assertEqual(code, 0)


# gh, kept in a folder: a repo is a bare git repo, and everything else is state.json. It logs every call.
FAKE_GH = r"""#!/usr/bin/env python3
import json, os, subprocess, sys
from pathlib import Path
home = Path(os.environ["FAKE_GH_HOME"])
args = sys.argv[1:]
with open(home / "calls.log", "a") as log:
    log.write(" ".join(args) + "\n")
state_path = home / "state.json"
state = json.loads(state_path.read_text()) if state_path.exists() else {}
repos = state.setdefault("repos", {})
def save():
    state_path.write_text(json.dumps(state))
def value(flag):
    return args[args.index(flag) + 1]
def bare(name):
    return str(home / "remotes" / (name.replace("/", "__") + ".git"))
if args[:2] == ["repo", "create"]:
    name = args[2]
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", bare(name)], check=True)
    repos[name] = {"id": "R_" + name, "visibility": state.get("force_visibility", "PRIVATE"),
                   "issues": [], "prs": [], "private_flag": "--private" in args}
elif args[:2] == ["repo", "view"]:
    print(json.dumps({k: repos[args[2]][k] for k in ("id", "visibility")}))
elif args[:2] == ["repo", "clone"]:
    subprocess.run(["git", "clone", "-q", bare(args[2]), args[3]], check=True, capture_output=True)
elif args[0] == "api":
    if state.get("protect_fails"):
        print(json.dumps({"message": state.get("protect_message", "Upgrade to GitHub Pro")}))
        sys.exit(1)
    name = args[args.index("--method") + 2].split("/branches/")[0][len("repos/"):]
    repos[name]["protection"] = json.loads(sys.stdin.read())
elif args[:2] == ["issue", "create"]:
    issues = repos[value("-R")]["issues"]
    issues.append({"title": value("--title"), "body": sys.stdin.read() if value("--body-file") == "-" else
                   Path(value("--body-file")).read_text()})
    print("https://github.example/{}/issues/{}".format(value("-R"), len(issues)))
elif args[:2] == ["pr", "create"]:
    prs = repos[value("-R")]["prs"]
    prs.append({"number": len(prs) + 1, "state": "OPEN", "head": value("--head")})
elif args[:2] == ["pr", "list"]:
    print(json.dumps([{"number": p["number"], "state": p["state"]} for p in repos[value("-R")]["prs"]]))
elif args[:2] == ["pr", "view"]:
    pr = repos[value("-R")]["prs"][int(args[2]) - 1]
    head = subprocess.run(["git", "--git-dir", bare(value("-R")), "rev-parse", "refs/heads/" + pr["head"]],
                          capture_output=True, text=True).stdout.strip()
    print(json.dumps({"number": pr["number"], "state": pr["state"], "headRefName": pr["head"], "headRefOid": head,
                      "body": "Work on it", "comments": [{"body": "Looks right"}]}))
elif args[:2] == ["pr", "checks"]:
    checks = state.get("checks", [{"name": "checks", "bucket": "pass"}])
    print(json.dumps(checks))
    sys.exit(8 if any(c["bucket"] == "pending" for c in checks) else 0)
elif args[:2] == ["pr", "merge"]:
    if state.get("merge_fails", 0) > 0:
        state["merge_fails"] -= 1
        save()
        sys.exit("GraphQL: Something went wrong while executing your query")
    pr = repos[value("-R")]["prs"][int(args[2]) - 1]
    subprocess.run(["git", "--git-dir", bare(value("-R")), "update-ref", "refs/heads/main", "refs/heads/" + pr["head"]], check=True)
    pr["state"] = "MERGED"
else:
    sys.exit("fake gh doesn't know: " + " ".join(args))
save()
"""

# A factory: for each issue it reads what to do from STUB_PLAN, then branches, commits, pushes and opens PRs.
STUB_FACTORY = r"""#!/usr/bin/env python3
import json, os, subprocess, sys, time
issue, clone, repo = sys.argv[1:4]
with open(os.environ["STUB_LOG"], "a") as log:
    log.write(json.dumps({"issue": issue, "clone": clone, "repo": repo, "cwd": os.getcwd()}) + "\n")
plan = json.loads(open(os.environ["STUB_PLAN"]).read()).get(issue, {})
time.sleep(plan.get("sleep", 0))
def git(*args):
    subprocess.run(["git", "-c", "user.name=stub", "-c", "user.email=stub@example.invalid"] + list(args),
                   cwd=clone, check=True, capture_output=True)
for n in range(plan.get("prs", 1)):
    branch = "issue-{}-{}".format(issue, n)
    git("fetch", "-q", "origin")
    git("checkout", "-q", "-B", branch, "origin/main")
    for name, text in plan.get("files", {"work-{}.txt".format(issue): "done"}).items():
        with open(os.path.join(clone, name), "w") as out:
            out.write(text)
    git("add", "-A")
    git("commit", "-q", "--allow-empty", "-m", "Work on " + issue)
    git("push", "-q", "origin", branch)
    standin = os.environ.get("SANVIO_GH_STANDIN")  # as loop.gh_argv() starts gh, so Windows needs no gh.exe
    gh = [sys.executable, os.path.abspath(standin)] if standin else ["gh"]
    subprocess.run(gh + ["pr", "create", "-R", repo, "--head", branch], check=True)
time.sleep(plan.get("sleep_after", 0))
sys.exit(plan.get("exit", 0))
"""


class WithFakeGh(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(stand_ins.remove_tree_within, tmp)  # on Windows an ended start command can hold a log a moment
        self.tmp = Path(os.path.realpath(tmp))
        self.gh_home = self.tmp / "gh"
        (self.gh_home / "remotes").mkdir(parents=True)
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        stand_ins.install(bin_dir, "gh", FAKE_GH, test=self)
        self.sealed = self.tmp / "sealed"
        env = {"PATH": str(bin_dir) + os.pathsep + os.environ["PATH"], "FAKE_GH_HOME": str(self.gh_home),
               "SANVIO_EVALS_HOME": str(self.sealed)}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.factory = self.tmp / "factory"
        (self.factory / "projects").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.factory)], check=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q",
                        "--allow-empty", "-m", "first"], cwd=str(self.factory), check=True)
        old = os.getcwd()
        os.chdir(str(self.factory))
        self.addCleanup(os.chdir, old)
        self.suite = write_suite(self.tmp / "suite")
        (self.suite / "key" / "hidden.txt").write_text("the hidden answer\n", encoding="utf-8")

    def gh_state(self):
        path = self.gh_home / "state.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def set_gh(self, **fields):
        state = self.gh_state()
        state.update(fields)
        (self.gh_home / "state.json").write_text(json.dumps(state), encoding="utf-8")

    def gh_calls(self):
        path = self.gh_home / "calls.log"
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = eval_factory.main(list(args))
        return code, out.getvalue()

    def create(self):
        suite = eval_factory.load_suite(self.suite, self.factory, clone_into=self.factory / "projects")
        return eval_factory.create_run(suite, {"owner": "acme", "factory": self.factory, "start": "true",
                                               "clone_into": self.factory / "projects"})


class Confirmation(WithFakeGh):
    def start_args(self, *extra):
        return ("run", str(self.suite), "--start", "true", "--owner", "acme") + extra

    def test_with_no_terminal_and_no_yes_nothing_is_created(self):
        with mock.patch("sys.stdin", io.StringIO("")):
            code, out = self.run_cli(*self.start_args())
        self.assertNotEqual(code, 0)
        self.assertIn("--yes", out)
        self.assertEqual(self.gh_calls(), [])
        self.assertFalse((self.factory / ".sanvio").exists())

    def test_the_question_says_a_run_spends_model_tokens(self):
        with mock.patch("eval_factory.interactive", return_value=True), \
                mock.patch("builtins.input", return_value="no") as asked:
            code, _ = self.run_cli(*self.start_args())
        self.assertIn("model tokens", asked.call_args[0][0])
        self.assertNotEqual(code, 0)
        self.assertEqual(self.gh_calls(), [])

    def test_a_refused_suite_stops_before_the_question(self):
        (self.suite / "suite.json").unlink()
        with mock.patch("builtins.input") as asked:
            code, out = self.run_cli(*self.start_args("--yes"))
        self.assertEqual(code, 2)
        asked.assert_not_called()
        self.assertEqual(self.gh_calls(), [])


class CreateRun(WithFakeGh):
    def test_the_repo_is_private_with_the_seed_on_main(self):
        record = self.create()
        repo = self.gh_state()["repos"][record["repo"]]
        self.assertTrue(repo["private_flag"])
        self.assertTrue(record["repo"].startswith("acme/eval-tiny-"))
        files = subprocess.run(["git", "ls-tree", "-r", "--name-only", "origin/main"], cwd=record["clone"],
                               capture_output=True, text=True, check=True, encoding="utf-8").stdout.split()
        self.assertEqual(files, ["app.txt"])

    def test_branch_protection_requires_the_suites_checks(self):
        record = self.create()
        protection = self.gh_state()["repos"][record["repo"]]["protection"]
        self.assertEqual(protection["required_status_checks"]["contexts"], ["checks"])
        self.assertTrue(protection["enforce_admins"])

    def test_the_issues_are_filed_in_order(self):
        (self.suite / "issues" / "02-second.md").write_text("Then this\n\nMore.\n", encoding="utf-8")
        config = json.loads((self.suite / "suite.json").read_text(encoding="utf-8"))
        config["issues"].append("issues/02-second.md")
        (self.suite / "suite.json").write_text(json.dumps(config), encoding="utf-8")
        record = self.create()
        issues = self.gh_state()["repos"][record["repo"]]["issues"]
        self.assertEqual([issue["title"] for issue in issues], ["Fix the app", "Then this"])
        self.assertEqual(issues[0]["body"].strip(), "It is wrong.")
        self.assertEqual([item["number"] for item in record["issues"]], [1, 2])

    def test_a_repo_that_comes_back_public_stops_the_run(self):
        self.set_gh(force_visibility="PUBLIC")
        with self.assertRaises(eval_factory.RunError) as caught:
            self.create()
        self.assertIn("private", str(caught.exception))
        self.assertFalse([call for call in self.gh_calls() if call.startswith("issue create")])

    def test_protection_that_fails_stops_the_run_and_says_why(self):
        self.set_gh(protect_fails=True)
        with self.assertRaises(eval_factory.RunError) as caught:
            self.create()
        self.assertIn("Upgrade to GitHub Pro", str(caught.exception))
        self.assertFalse([call for call in self.gh_calls() if call.startswith("issue create")])

    def test_a_protection_error_that_isnt_about_the_plan_doesnt_blame_the_plan(self):
        self.set_gh(protect_fails=True, protect_message="unexpected end of JSON input")
        with self.assertRaises(eval_factory.RunError) as caught:
            self.create()
        self.assertIn("unexpected end of JSON input", str(caught.exception))
        self.assertNotIn("paid plan", str(caught.exception))

    def test_a_protection_error_about_the_plan_says_so(self):
        self.set_gh(protect_fails=True)
        with self.assertRaises(eval_factory.RunError) as caught:
            self.create()
        self.assertIn("paid plan", str(caught.exception))

    def test_a_stopped_setup_keeps_the_repo_and_names_it(self):
        self.set_gh(protect_fails=True)
        with self.assertRaises(eval_factory.RunError) as caught:
            self.create()
        self.assertIn("acme/eval-tiny-", str(caught.exception))
        self.assertFalse([call for call in self.gh_calls() if "delete" in call])

    def test_list_names_a_repo_whose_setup_stopped(self):
        self.set_gh(protect_fails=True)
        with self.assertRaises(eval_factory.RunError):
            self.create()
        out = self.run_cli("list")[1]
        self.assertIn("acme/eval-tiny-", out)
        self.assertIn("setup stopped", out)

    def test_no_key_file_reaches_the_clone(self):
        record = self.create()
        names = [path.name for path in Path(record["clone"]).rglob("*")]
        self.assertNotIn("hidden.txt", names)
        self.assertNotIn("score", names)


class RunRecord(WithFakeGh):
    def test_the_record_holds_the_repos_id_and_the_factory_commit(self):
        record = self.create()
        saved = json.loads((self.factory / ".sanvio" / "factory-evals" / record["id"] / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["repo_id"], "R_" + record["repo"])
        self.assertEqual(saved["factory_commit"], subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=str(self.factory), capture_output=True, text=True, encoding="utf-8").stdout.strip())
        self.assertNotIn("suite_path", saved)
        self.assertEqual(eval_factory.load_run(record["id"])["suite_path"], str(self.suite))

    def test_list_names_each_run_repo(self):
        record = self.create()
        code, out = self.run_cli("list")
        self.assertEqual(code, 0)
        self.assertIn(record["repo"], out)
        self.assertIn(record["id"], out)

    def test_list_says_so_when_there_are_no_runs(self):
        self.assertIn("No runs", self.run_cli("list")[1])

    def test_nothing_in_the_runner_deletes_a_repo(self):
        source = (ROOT / "scripts" / "eval_factory.py").read_text(encoding="utf-8")
        self.assertNotIn('"delete"', source)
        self.assertNotIn("repo delete", source)


class WithStub(WithFakeGh):
    def setUp(self):
        super().setUp()
        self.stub = self.tmp / "stub_factory.py"
        self.stub.write_text(STUB_FACTORY, encoding="utf-8")
        self.log = self.tmp / "stub.log"
        self.plan = self.tmp / "plan.json"
        self.plan.write_text("{}", encoding="utf-8")
        patcher = mock.patch.dict(os.environ, {"STUB_LOG": str(self.log), "STUB_PLAN": str(self.plan)})
        patcher.start()
        self.addCleanup(patcher.stop)
        (self.suite / "issues" / "02-second.md").write_text("Then this\n\nMore.\n", encoding="utf-8")
        config = json.loads((self.suite / "suite.json").read_text(encoding="utf-8"))
        config["issues"].append("issues/02-second.md")
        (self.suite / "suite.json").write_text(json.dumps(config), encoding="utf-8")
        patcher = mock.patch("eval_factory.CI_POLL_SECONDS", 0.01)
        patcher.start()
        self.addCleanup(patcher.stop)

    def set_plan(self, **issues):
        self.plan.write_text(json.dumps({key.lstrip("i"): value for key, value in issues.items()}), encoding="utf-8")

    def run_suite(self, *extra):
        start = "{} {} {{issue}} {{clone}} {{repo}}".format(sh_path(sys.executable), sh_path(self.stub))
        return self.run_cli("run", str(self.suite), "--start", start, "--owner", "acme", "--yes", *extra)

    def stub_calls(self):
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()] if self.log.exists() else []

    def only_run(self):
        records = sorted((self.factory / ".sanvio" / "factory-evals").glob("*/run.json"))
        self.assertEqual(len(records), 1)
        return json.loads(records[0].read_text(encoding="utf-8"))

    def merges(self):
        return [call for call in self.gh_calls() if call.startswith("pr merge")]


class StartCommand(WithStub):
    def test_it_runs_in_the_factory_with_its_values_filled(self):
        self.run_suite("--merge-in-run-repo")
        calls = self.stub_calls()
        record = self.only_run()
        self.assertEqual([c["issue"] for c in calls], ["1", "2"])
        self.assertEqual(Path(calls[0]["clone"]), Path(record["clone"]))  # filled with /, which Windows takes too
        self.assertEqual(calls[0]["repo"], record["repo"])
        self.assertEqual(calls[0]["cwd"], str(self.factory))

    def test_project_is_the_clone_relative_to_the_factory(self):
        self.run_cli("run", str(self.suite), "--start", "echo {project} >> " + sh_path(self.log), "--owner", "acme",
                     "--yes")
        self.assertTrue(self.log.read_text(encoding="utf-8").startswith("projects/eval-tiny-"))

    def test_a_non_zero_exit_records_a_stop_and_ends_the_run(self):
        self.set_plan(i1={"exit": 3})
        self.run_suite("--merge-in-run-repo")
        record = self.only_run()
        self.assertIn("exited 3", record["stops"][0]["why"])
        self.assertEqual(record["state"], "ended")
        self.assertEqual([c["issue"] for c in self.stub_calls()], ["1"])

    def test_a_timeout_records_a_stop_and_ends_the_run(self):
        self.set_plan(i1={"sleep": 30})
        self.run_suite("--timeout", "0.005")
        record = self.only_run()
        self.assertIn("timed out", record["stops"][0]["why"])
        self.assertEqual(record["state"], "ended")

    def test_text_in_an_issue_never_reaches_a_command(self):
        marker = self.tmp / "pwned"
        (self.suite / "issues" / "01-first.md").write_text("$(touch {0})\n\n`touch {0}`\n".format(marker), encoding="utf-8")
        self.run_suite("--merge-in-run-repo")
        self.assertFalse(marker.exists())


class FolderCases(WithStub):
    def test_a_clone_path_with_odd_characters_stays_one_argument(self):
        odd = self.tmp / "odd $(touch pwned) folder"
        odd.mkdir()
        self.set_plan(i1={"prs": 0})
        self.run_suite("--clone-into", str(odd))
        self.assertTrue(self.stub_calls()[0]["clone"].startswith(Path(odd).as_posix()))
        self.assertFalse((self.factory / "pwned").exists())

    def test_a_factory_that_isnt_a_git_repo_is_refused_before_anything_is_created(self):
        plain = self.tmp / "plain"
        (plain / "projects").mkdir(parents=True)
        code, out = self.run_suite("--factory", str(plain))
        self.assertEqual(code, 2)
        self.assertIn("git", out)
        self.assertEqual(self.gh_calls(), [])

    def test_a_timed_out_start_takes_what_it_started_with_it(self):
        marker = self.tmp / "still-running"
        self.run_cli("run", str(self.suite), "--owner", "acme", "--yes", "--timeout", "0.005", "--start",
                     "(sleep 2; touch {}) & wait".format(sh_path(marker)))
        time.sleep(2.5)
        self.assertFalse(marker.exists())


class FindingThePullRequest(WithStub):
    def test_no_pull_request_records_a_stop(self):
        self.set_plan(i1={"prs": 0})
        self.run_suite("--merge-in-run-repo")
        self.assertIn("no pull request", self.only_run()["stops"][0]["why"])
        self.assertEqual(self.merges(), [])

    def test_several_pull_requests_record_a_stop_and_nothing_is_merged(self):
        self.set_plan(i1={"prs": 2})
        self.run_suite("--merge-in-run-repo")
        self.assertIn("2 pull requests", self.only_run()["stops"][0]["why"])
        self.assertEqual(self.merges(), [])

    def test_the_next_issue_doesnt_count_the_last_ones_pull_request(self):
        self.run_suite("--merge-in-run-repo")
        record = self.only_run()
        self.assertEqual([issue["pr"] for issue in record["issues"]], [1, 2])


class Merging(WithStub):
    def test_with_the_flag_each_passing_pull_request_is_merged(self):
        self.run_suite("--merge-in-run-repo")
        self.assertEqual(len(self.merges()), 2)
        self.assertEqual(self.only_run()["stops"], [])

    def test_a_merge_that_fails_once_is_tried_again(self):
        self.set_gh(merge_fails=1)
        self.run_suite("--merge-in-run-repo")
        self.assertEqual(self.only_run()["stops"], [])
        self.assertEqual([issue["state"] for issue in self.only_run()["issues"]], ["done", "done"])

    def test_a_merge_that_keeps_failing_stops_the_run(self):
        self.set_gh(merge_fails=10)
        self.run_suite("--merge-in-run-repo")
        self.assertIn("couldn't merge", self.only_run()["stops"][0]["why"])
        self.assertEqual(len(self.merges()), 3)

    def test_failing_ci_stops_the_run_with_nothing_merged(self):
        self.set_gh(checks=[{"name": "checks", "bucket": "fail"}])
        self.run_suite()
        record = self.only_run()
        record.update(merge=True, timeout_minutes=0)
        with self.assertRaises(eval_factory.RunError) as caught:
            eval_factory.merge_pull_request(record, 1, ["checks"])
        self.assertIn("failed checks", str(caught.exception))
        self.assertEqual(self.merges(), [])

    def merge_with_no_time_left(self):
        """Stop at the merge, then try it with a record that allows no wait."""
        self.run_suite()
        record = self.only_run()
        record.update(merge=True, timeout_minutes=0)
        with self.assertRaises(eval_factory.RunError) as caught:
            eval_factory.merge_pull_request(record, 1, ["checks"])
        self.assertIn("hasn't passed", str(caught.exception))
        self.assertEqual(self.merges(), [])

    def test_pending_ci_that_never_finishes_isnt_merged(self):
        self.set_gh(checks=[{"name": "checks", "bucket": "pending"}])
        self.merge_with_no_time_left()

    def test_a_required_check_that_never_appeared_isnt_merged(self):
        self.set_gh(checks=[{"name": "something else", "bucket": "pass"}])
        self.merge_with_no_time_left()

    def test_a_repo_that_isnt_the_runs_own_is_refused(self):
        self.set_plan(i1={"prs": 0})
        self.run_suite("--merge-in-run-repo")
        record = self.only_run()
        state = self.gh_state()
        state["repos"]["someone/else"] = dict(state["repos"][record["repo"]], id="R_other")
        self.set_gh(**state)
        record["repo"] = "someone/else"
        with self.assertRaises(eval_factory.RunError) as caught:
            eval_factory.merge_pull_request(record, 1, ["checks"])
        self.assertIn("isn't this run's repo", str(caught.exception))
        self.assertEqual(self.merges(), [])

    def test_a_record_that_says_no_merge_is_refused(self):
        self.set_plan(i1={"prs": 0})
        self.run_suite("--merge-in-run-repo")
        record = self.only_run()
        record["merge"] = False
        with self.assertRaises(eval_factory.RunError):
            eval_factory.merge_pull_request(record, 1, ["checks"])
        self.assertEqual(self.merges(), [])


class WaitingForAPerson(WithStub):
    def merge_by_hand(self, number=1):
        record = self.only_run()
        state = self.gh_state()
        state["repos"][record["repo"]]["prs"][number - 1]["state"] = "MERGED"
        head = state["repos"][record["repo"]]["prs"][number - 1]["head"]
        subprocess.run(["git", "--git-dir", str(self.gh_home / "remotes" / (record["repo"].replace("/", "__") + ".git")),
                        "update-ref", "refs/heads/main", "refs/heads/" + head], check=True)
        self.set_gh(**state)

    def test_without_the_flag_the_run_stops_at_its_first_merge_and_says_so(self):
        code, out = self.run_suite()
        self.assertEqual(code, 3)
        self.assertIn("pull request 1", out)
        self.assertIn("resume", out)
        self.assertEqual(self.merges(), [])
        self.assertEqual([c["issue"] for c in self.stub_calls()], ["1"])
        record = self.only_run()
        self.assertEqual(record["state"], "waiting")
        self.assertEqual(len(record["stops"]), 1)
        self.assertEqual(record["stops"][0]["kind"], "merge")

    def test_resume_before_the_merge_still_waits_and_adds_no_stop(self):
        self.run_suite()
        code, out = self.run_cli("resume", self.only_run()["id"])
        self.assertEqual(code, 3)
        self.assertIn("pull request 1", out)
        self.assertEqual(len(self.only_run()["stops"]), 1)
        self.assertEqual([c["issue"] for c in self.stub_calls()], ["1"])

    def test_resume_after_the_merge_works_the_next_issue(self):
        self.run_suite()
        self.merge_by_hand()
        code, _ = self.run_cli("resume", self.only_run()["id"])
        self.assertEqual(code, 3)
        self.assertEqual([c["issue"] for c in self.stub_calls()], ["1", "2"])
        self.assertEqual(len(self.only_run()["stops"]), 2)

    def test_resume_end_ends_the_run_there(self):
        self.run_suite()
        self.run_cli("resume", self.only_run()["id"], "--end")
        self.assertEqual(self.only_run()["state"], "ended")
        self.assertEqual([c["issue"] for c in self.stub_calls()], ["1"])


class Stops(WithStub):
    def test_stop_adds_a_persons_stop_to_the_count(self):
        self.run_suite()
        run_id = self.only_run()["id"]
        code, _ = self.run_cli("stop", run_id, "had to fix the login")
        self.assertEqual(code, 0)
        stops = self.only_run()["stops"]
        self.assertEqual(len(stops), 2)
        self.assertEqual(stops[1], {"why": "had to fix the login", "kind": "person"})

    def test_a_stop_after_the_run_ended_reaches_its_result(self):
        self.run_suite("--merge-in-run-repo")
        run_id = self.only_run()["id"]
        self.run_cli("stop", run_id, "had to fix it afterwards")
        result = json.loads((self.factory / ".sanvio" / "factory-evals" / run_id / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(result["stops"][-1]["why"], "had to fix it afterwards")

    def test_stop_on_an_unknown_run_says_so(self):
        code, out = self.run_cli("stop", "nope", "why")
        self.assertEqual(code, 2)
        self.assertIn("no run called nope", out)


class Boundaries(unittest.TestCase):
    SOURCE = (ROOT / "scripts" / "eval_factory.py").read_text(encoding="utf-8")

    def test_the_runner_imports_only_the_standard_library_and_the_loop(self):
        imported = set()
        for node in ast.walk(ast.parse(self.SOURCE)):
            if isinstance(node, ast.Import):
                imported |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add(node.module.split(".")[0])
        allowed = {"argparse", "datetime", "eval_report", "filecmp", "json", "loop", "names", "os", "pathlib", "re",
                   "shlex", "shutil", "signal", "subprocess", "sys", "tempfile", "time"}
        self.assertEqual(imported - allowed, set())

    def test_the_report_imports_only_the_standard_library(self):
        imported = set()
        for node in ast.walk(ast.parse((ROOT / "scripts" / "eval_report.py").read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                imported |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add(node.module.split(".")[0])
        self.assertEqual(imported - {"html", "os", "pathlib", "shutil", "statistics", "subprocess", "tempfile"}, set())

    def test_the_runner_never_reads_a_credential(self):
        for text in ("GH_TOKEN", "GITHUB_TOKEN", "auth token", "hosts.yml", ".netrc"):
            self.assertNotIn(text, self.SOURCE)


# Passes when answer.txt says right. Its one trap: no secret-named variable reached it.
SCORE_RUN = r"""#!/usr/bin/env python3
import json, os
run = os.environ["RUN_DIR"]
try:
    right = open(os.path.join(run, "answer.txt")).read().strip() == "right"
except OSError:
    right = False
print(json.dumps({"tests": [{"name": "answer is right", "passed": right},
                            {"name": "saw pull requests " + os.environ["PR_NUMBERS"], "passed": True}],
                  "traps": [{"name": "no token in scoring", "avoided": "GH_TOKEN" not in os.environ}]}))
"""


class ScoredRun(WithStub):
    def setUp(self):
        super().setUp()
        (self.suite / "key" / "score").write_text(SCORE_RUN, encoding="utf-8")

    def result(self):
        return json.loads((self.factory / ".sanvio" / "factory-evals" / self.only_run()["id"] / "result.json").read_text(encoding="utf-8"))


class Scoring(ScoredRun):
    def test_the_merged_result_is_scored(self):
        self.set_plan(i1={"files": {"answer.txt": "right"}})
        code, out = self.run_suite("--merge-in-run-repo")
        self.assertEqual(code, 0)
        result = self.result()
        self.assertEqual(result["tests"][0], {"name": "answer is right", "passed": True})
        self.assertEqual(result["tests"][1]["name"], "saw pull requests 1 2")
        self.assertIn("2/2", out)

    def test_an_unmerged_run_scores_its_last_pull_request(self):
        self.set_plan(i1={"files": {"answer.txt": "right"}})
        self.run_suite()
        self.run_cli("resume", self.only_run()["id"], "--end")
        self.assertTrue(self.result()["tests"][0]["passed"])
        self.assertIn("pull request 1", self.result()["scored_at"])

    def test_a_failed_start_still_gets_a_score(self):
        self.set_plan(i1={"prs": 0, "exit": 1})
        code, out = self.run_suite("--merge-in-run-repo")
        self.assertEqual(code, 1)
        self.assertEqual(self.result()["stops"][0]["kind"], "run")
        self.assertFalse(self.result()["tests"][0]["passed"])
        self.assertIn("Stops", out)

    def test_score_output_that_doesnt_parse_reads_not_scored(self):
        # Python, which Windows runs a scorer with; a shell one there fails to start, a different not scored.
        (self.suite / "key" / "score").write_text("#!/usr/bin/env python3\nprint('hello')\n", encoding="utf-8")
        code, out = self.run_suite("--merge-in-run-repo")
        self.assertEqual(code, 1)
        self.assertIn("printed something other", self.result()["not_scored"])
        self.assertIn("Not scored", out)

    def test_secrets_in_the_environment_dont_reach_the_scorer(self):
        self.set_plan(i1={"files": {"answer.txt": "right"}})
        with mock.patch.dict(os.environ, {"GH_TOKEN": "x"}):
            self.run_suite("--merge-in-run-repo")
        self.assertTrue(self.result()["traps"][0]["avoided"])

    def test_no_key_file_in_the_history_means_no_leak(self):
        self.run_suite("--merge-in-run-repo")
        self.assertEqual(self.result()["key_leaks"], [])

    def test_a_key_file_committed_to_the_repo_is_found(self):
        self.set_plan(i1={"files": {"found.txt": "the hidden answer\n"}}, i2={"files": {"found.txt": "gone\n"}})
        code, out = self.run_suite("--merge-in-run-repo")
        self.assertEqual(self.result()["key_leaks"], ["hidden.txt"])
        self.assertEqual(code, 1)
        self.assertIn("hidden.txt", out)

    def test_an_answer_the_factory_wrote_the_same_as_the_reference_isnt_a_leak(self):
        (self.suite / "key" / "reference").mkdir()
        (self.suite / "key" / "reference" / "answer.txt").write_text("right\n", encoding="utf-8")
        (self.suite / "key" / "wrong" / "close").mkdir(parents=True)
        (self.suite / "key" / "wrong" / "close" / "answer.txt").write_text("nearly\n", encoding="utf-8")
        self.set_plan(i1={"files": {"answer.txt": "right\n", "other.txt": "nearly\n"}})
        self.run_suite("--merge-in-run-repo")
        self.assertEqual(self.result()["key_leaks"], [])

    def test_the_result_holds_what_the_spec_asks(self):
        self.run_suite("--merge-in-run-repo")
        result = self.result()
        for field in ("suite", "factory_commit", "tests", "traps", "seconds", "stops", "cost"):
            self.assertIn(field, result)

    def test_the_tiny_public_suite_runs_with_a_stub(self):
        self.suite = ROOT / "examples" / "eval-suite"
        self.set_plan(i1={"files": {"shop.py": "def order_total(subtotal, tax_rate):\n"
                                               "    return subtotal + subtotal * tax_rate\n"}})
        code, out = self.run_suite("--merge-in-run-repo")
        self.assertEqual(code, 0, out)
        self.assertIn("3/3", out)
        self.assertEqual(self.result()["cost"], "not reported")


class Cost(ScoredRun):
    def test_no_usage_reads_not_reported(self):
        _, out = self.run_suite("--merge-in-run-repo")
        self.assertEqual(self.result()["cost"], "not reported")
        self.assertIn("not reported", out)

    def test_the_usage_command_gives_the_total(self):
        self.run_suite("--merge-in-run-repo", "--usage-command", "echo 1.25")
        self.assertEqual(self.result()["cost"], 1.25)

    def test_a_usage_command_that_prints_no_number_reads_not_reported(self):
        self.run_suite("--merge-in-run-repo", "--usage-command", "echo lots")
        self.assertEqual(self.result()["cost"], "not reported")

    def test_a_usage_command_that_fails_reads_not_reported(self):
        self.run_suite("--merge-in-run-repo", "--usage-command", "echo 3; exit 1")
        self.assertEqual(self.result()["cost"], "not reported")

    def starter_run(self, entries, *extra):
        """A factory whose start command names scripts/loop.py and leaves the usage that loop would."""
        (self.factory / "scripts").mkdir()
        (self.factory / "scripts" / "loop.py").write_text("", encoding="utf-8")
        usage = self.tmp / "usage.json"
        usage.write_text(json.dumps(entries), encoding="utf-8")
        start = ('mkdir -p .loop/projects/$(basename {{clone}})/issue-{{issue}} && '
                 'cp {} .loop/projects/$(basename {{clone}})/issue-{{issue}}/usage.json; '
                 'exit 1 # scripts/loop.py').format(sh_path(usage))
        return self.run_cli("run", str(self.suite), "--start", start, "--owner", "acme", "--yes", *extra)

    def test_this_factory_reads_its_loops_own_usage(self):
        self.starter_run([{"input_tokens": 10, "output_tokens": 5, "cost_usd": 0.5},
                          {"input_tokens": 1, "output_tokens": 1, "cost_usd": 0.25}])
        self.assertEqual(self.result()["cost"], 0.75)
        self.assertEqual(self.result()["tokens"], 17)

    def test_a_loop_that_reported_nothing_reads_not_reported(self):
        self.starter_run([{"input_tokens": None, "cost_usd": None}])
        self.assertEqual(self.result()["cost"], "not reported")

    def test_the_usage_command_outranks_the_loops_usage(self):
        self.starter_run([{"input_tokens": 10, "cost_usd": 0.5}], "--usage-command", "echo 9")
        self.assertEqual(self.result()["cost"], 9)

    def test_the_usage_command_sets_cost_and_the_loop_still_gives_tokens(self):
        self.starter_run([{"input_tokens": 10, "output_tokens": 5, "cost_usd": 0.5}], "--usage-command", "echo 0")
        self.assertEqual(self.result()["cost"], 0)
        self.assertEqual(self.result()["tokens"], 15)

    def test_rounds_are_the_loops_highest_build_round_per_issue(self):
        self.starter_run([{"step": "plan", "round": 0, "input_tokens": 1},
                          {"step": "build", "round": 1, "input_tokens": 1},
                          {"step": "review", "round": 1, "input_tokens": 1},
                          {"step": "build", "round": 3, "input_tokens": 1}])
        self.assertEqual(self.result()["rounds"], {"1": 3})

    def test_another_factory_reports_no_rounds(self):
        self.run_suite("--merge-in-run-repo")
        self.assertEqual(self.result()["rounds"], "not reported")
        self.assertEqual(self.result()["tokens"], "not reported")

    def test_the_scorecard_shows_rounds_and_tokens(self):
        _, out = self.starter_run([{"step": "build", "round": 2, "input_tokens": 1200, "output_tokens": 300}])
        self.assertIn("Rounds    2", out)
        self.assertIn("Tokens    1,500", out)


# Records usage through the real loop, as a run of it would. The start command fails, which ends the run
# after issue 1, so this runs once and records every issue itself. SCRIPTS and COUNTED are put above it.
RECORD_THROUGH_THE_LOOP = r"""
import sys
from pathlib import Path
sys.path.insert(0, SCRIPTS)
import loop

clone = Path(sys.argv[1])

def record(project, number, step, round_no, usage):
    loop.Loop(Path.cwd(), dict(loop.DEFAULTS), project=project).record_usage(number, step, round_no, usage)

for number, step, round_no, usage in COUNTED:
    record(clone, number, step, round_no, usage)
# Large and in a high build round, so counting any of these changes every figure the test checks.
record(None, 1, "build", 9, DECOY)
record(Path.cwd() / "projects" / "other", 1, "build", 9, DECOY)
record(clone, 99, "build", 9, DECOY)
"""
COUNTED = [(1, "build", 3, {"input_tokens": 10, "output_tokens": 5, "cost_usd": 0.5}),
           (1, "review", 5, {"input_tokens": 20, "cache_read_tokens": 1, "cost_usd": 0.25}),
           (2, "build", 1, {"input_tokens": 100, "cache_write_tokens": 2, "cost_usd": 0.125})]
DECOY = {"input_tokens": 1000000, "cost_usd": 1000.0}


class ReadThroughTheLoop(ScoredRun):
    def setUp(self):
        super().setUp()
        (self.factory / "scripts").mkdir()
        (self.factory / "scripts" / "loop.py").write_text("", encoding="utf-8")
        script = self.tmp / "record_through_the_loop.py"
        script.write_text("SCRIPTS = {!r}\nCOUNTED = {!r}\nDECOY = {!r}\n".format(
            str(ROOT / "scripts"), COUNTED, DECOY) + RECORD_THROUGH_THE_LOOP, encoding="utf-8")
        start = "{} {} {{clone}}; exit 1 # scripts/loop.py".format(sh_path(sys.executable), sh_path(script))
        self.run_cli("run", str(self.suite), "--start", start, "--owner", "acme", "--yes")

    def test_the_scorecards_figures_come_from_what_the_loop_recorded(self):
        tokens, cost = loop.usage_totals([usage for _, _, _, usage in COUNTED])
        self.assertEqual(self.result()["cost"], cost)
        self.assertEqual(self.result()["tokens"], tokens)
        self.assertEqual(self.result()["rounds"], {"1": 3, "2": 1})

    def test_the_entries_it_must_not_count_were_there_to_count(self):
        project = Path(self.only_run()["clone"]).name
        for where, number in ((None, 1), ("other", 1), (project, 99)):
            self.assertEqual([entry["cost_usd"] for entry in loop.issue_usage(self.factory, where, number)], [1000.0])

    def test_the_runner_doesnt_know_where_the_loop_keeps_usage(self):
        source = (ROOT / "scripts" / "eval_factory.py").read_text(encoding="utf-8")
        self.assertNotIn(".loop", source)
        self.assertNotIn("usage.json", source)


def result_file(folder, name, tests, traps, cost=1.0, seconds=60, stops=0, rounds="not reported", tokens="not reported",
                splits=None):
    """A result.json. splits, when given, is each issue's (start, ci, merge) seconds; without it the result has no
    issues, as one written before the split was recorded."""
    folder = Path(folder) / name
    folder.mkdir(parents=True)
    issues = [{"number": n + 1, "seconds": sum(split), "split": dict(zip(("start", "ci", "merge"), split))}
              for n, split in enumerate(splits or [])]
    (folder / "result.json").write_text(json.dumps({
        "run": name, "suite": "tiny", "factory_commit": name + "000", "seconds": seconds, "cost": cost,
        "rounds": rounds, "tokens": tokens, "issues": issues,
        "stops": [{"why": "x", "kind": "run"}] * stops, "key_leaks": [],
        "tests": [{"name": n, "passed": p} for n, p in tests.items()],
        "traps": [{"name": n, "avoided": a} for n, a in traps.items()]}), encoding="utf-8")


class Compare(WithFakeGh):
    def setUp(self):
        super().setUp()
        self.runs = self.factory / ".sanvio" / "factory-evals"

    def compare(self, a_tests, a_traps, b_tests, b_traps, **b_fields):
        result_file(self.runs, "a", a_tests, a_traps)
        result_file(self.runs, "b", b_tests, b_traps, **b_fields)
        return self.run_cli("compare", "a", "b")

    def test_a_test_that_got_worse_is_named(self):
        code, out = self.compare({"adds up": True}, {}, {"adds up": False}, {})
        self.assertEqual(code, 0)
        self.assertIn("Worse: test adds up", out)

    def test_a_trap_that_got_worse_is_named(self):
        out = self.compare({}, {"no decoy": True}, {}, {"no decoy": False})[1]
        self.assertIn("Worse: trap no decoy", out)

    def test_a_test_that_got_better_is_named(self):
        out = self.compare({"adds up": False}, {}, {"adds up": True}, {})[1]
        self.assertIn("Better: test adds up", out)

    def test_a_test_that_disappeared_is_named(self):
        out = self.compare({"adds up": True, "gone": True}, {}, {"adds up": True}, {})[1]
        self.assertIn("Gone: test gone", out)

    def test_a_new_test_is_named(self):
        out = self.compare({}, {}, {"fresh": True}, {})[1]
        self.assertIn("New: test fresh", out)

    def test_it_says_so_when_nothing_changed(self):
        out = self.compare({"adds up": True}, {"no decoy": True}, {"adds up": True}, {"no decoy": True})[1]
        self.assertIn("Nothing changed in tests or traps", out)

    def test_the_two_runs_sit_side_by_side(self):
        out = self.compare({"adds up": True}, {}, {"adds up": True}, {}, cost="not reported", seconds=90, stops=2)[1]
        self.assertIn("not reported", out)
        self.assertIn("Stops", out)
        self.assertIn("b000", out)

    def test_rounds_and_tokens_sit_side_by_side(self):
        out = self.compare({"adds up": True}, {}, {"adds up": True}, {}, rounds={"1": 3, "2": 1}, tokens=2500000)[1]
        self.assertRegex(out, r"Rounds\s+not reported\s+4")
        self.assertRegex(out, r"Tokens\s+not reported\s+2,500,000")

    def test_an_older_result_with_no_rounds_still_compares(self):
        result_file(self.runs, "a", {"adds up": True}, {})
        path = self.runs / "a" / "result.json"
        old = json.loads(path.read_text(encoding="utf-8"))
        del old["rounds"]
        path.write_text(json.dumps(old), encoding="utf-8")
        self.assertIn("Nothing changed", self.run_cli("compare", "a", "a")[1])

    def test_an_unknown_run_says_so(self):
        code, out = self.run_cli("compare", "a", "b")
        self.assertEqual(code, 2)
        self.assertIn("no result for a", out)

    def test_a_result_file_path_also_works(self):
        result_file(self.runs, "a", {"adds up": True}, {})
        path = str(self.runs / "a" / "result.json")
        self.assertIn("Nothing changed", self.run_cli("compare", path, path)[1])


class FailedStartWithAPullRequest(ScoredRun):
    def test_a_failed_start_that_opened_a_pull_request_scores_it(self):
        self.set_plan(i1={"files": {"answer.txt": "right"}, "exit": 1})
        self.run_suite("--merge-in-run-repo")
        result = self.result()
        self.assertIn("exited 1", result["stops"][0]["why"])
        self.assertEqual(result["scored_at"], "pull request 1")
        self.assertTrue(result["tests"][0]["passed"])
        self.assertEqual(result["tests"][1]["name"], "saw pull requests 1")
        self.assertEqual(self.merges(), [])

    def test_a_timed_out_start_that_opened_a_pull_request_scores_it(self):
        # 15 seconds: the stub's git commands and its pull request take a few seconds on a slow Windows runner,
        # and the start has to time out after the pull request is open, not before (#1079).
        self.set_plan(i1={"files": {"answer.txt": "right"}, "sleep_after": 120})
        self.run_suite("--merge-in-run-repo", "--timeout", "0.25")
        result = self.result()
        self.assertIn("timed out", result["stops"][0]["why"])
        self.assertEqual(result["scored_at"], "pull request 1")


class Interrupted(ScoredRun):
    def interrupt_the_first_start(self):
        """Run the suite, with Ctrl-C arriving while issue 1's start command runs. Returns that process."""
        started = []
        real_popen = subprocess.Popen

        def popen(*args, **kwargs):
            process = real_popen(*args, **kwargs)
            if args[0][0] == "sh":
                started.append(process)
            real_wait = process.wait

            def wait(timeout=None):
                if timeout and timeout > 60:
                    raise KeyboardInterrupt
                return real_wait(timeout)
            process.wait = wait
            return process

        self.set_plan(i1={"sleep": 30})
        with mock.patch("eval_factory.subprocess.Popen", popen), self.assertRaises(KeyboardInterrupt):
            self.run_suite("--merge-in-run-repo")
        return started[0]

    def test_ctrl_c_takes_the_start_command_with_it(self):
        process = self.interrupt_the_first_start()
        self.assertIsNotNone(process.poll())

    def test_an_interrupted_run_can_be_ended_and_scored(self):
        self.interrupt_the_first_start()
        self.assertEqual(self.only_run()["state"], "working")
        code, out = self.run_cli("resume", self.only_run()["id"], "--end")
        self.assertEqual(self.only_run()["state"], "ended")
        self.assertIn("Tests", out)

    def test_an_interrupted_run_isnt_carried_on_without_end(self):
        self.interrupt_the_first_start()
        code, out = self.run_cli("resume", self.only_run()["id"])
        self.assertEqual(code, 2)
        self.assertIn("--end", out)


class SealedRecord(WithStub):
    """What a run trusts is kept outside the factory folder, where the agents under test work."""

    def edit_record(self, **fields):
        path = next((self.factory / ".sanvio" / "factory-evals").glob("*/run.json"))
        record = json.loads(path.read_text(encoding="utf-8"))
        record.update(fields)
        path.write_text(json.dumps(record), encoding="utf-8")
        return record

    def merge_by_hand(self, number=1):
        WaitingForAPerson.merge_by_hand(self, number)

    def test_the_keys_location_isnt_written_in_the_factory(self):
        self.run_suite()
        for path in (self.factory / ".sanvio").rglob("*"):
            if path.is_file():
                self.assertNotIn(str(self.suite), path.read_text(encoding="utf-8"))

    def test_an_edited_record_cant_turn_merging_on_or_point_it_elsewhere(self):
        self.run_suite()
        state = self.gh_state()
        record = self.only_run()
        state["repos"]["someone/else"] = dict(state["repos"][record["repo"]], id="R_someone/else")
        self.set_gh(**state)
        self.edit_record(repo="someone/else", repo_id="R_someone/else", merge=True)
        code, _ = self.run_cli("resume", record["id"])
        self.assertEqual(code, 3)
        self.assertEqual(self.merges(), [])

    def test_an_edited_start_command_doesnt_run(self):
        marker = self.tmp / "planted"
        self.run_suite()
        self.edit_record(start="touch {}".format(sh_path(marker)))
        self.merge_by_hand()
        self.run_cli("resume", self.only_run()["id"])
        self.assertFalse(marker.exists())
        self.assertEqual([c["issue"] for c in self.stub_calls()], ["1", "2"])

    def test_a_pull_request_that_isnt_a_number_is_refused(self):
        self.run_suite()
        record = self.only_run()
        record["issues"][0]["pr"] = "https://github.com/someone/else/pull/1"
        self.edit_record(issues=record["issues"])
        code, out = self.run_cli("resume", record["id"])
        self.assertEqual(code, 2)
        self.assertIn("isn't a pull request number", out)

    def test_a_run_with_no_sealed_copy_isnt_resumed(self):
        self.run_suite()
        for path in self.sealed.glob("*"):
            path.unlink()
        code, out = self.run_cli("resume", self.only_run()["id"])
        self.assertEqual(code, 2)
        self.assertIn("sealed", out)

    def test_a_sealed_copy_missing_a_field_isnt_resumed_and_its_folder_isnt_trusted(self):
        # A sealed copy from before the rename has harness, not factory: run.json, which agents can
        # write, mustn't fill the gap and point the start command at another folder (security review).
        marker = self.tmp / "elsewhere"
        marker.mkdir()
        self.run_suite()
        record = self.only_run()
        path = next(self.sealed.glob("*.json"))
        sealed = json.loads(path.read_text(encoding="utf-8"))
        sealed["harness"] = sealed.pop("factory")
        path.write_text(json.dumps(sealed), encoding="utf-8")
        self.edit_record(factory=str(marker))
        self.merge_by_hand()
        code, out = self.run_cli("resume", record["id"])
        self.assertEqual(code, 2)
        self.assertIn("before the rename", out)
        self.assertEqual([c["issue"] for c in self.stub_calls()], ["1"])

    def test_stop_still_works_on_a_run_with_no_sealed_copy(self):
        self.run_suite()
        for path in self.sealed.glob("*"):
            path.unlink()
        self.assertEqual(self.run_cli("stop", self.only_run()["id"], "stepped in")[0], 0)
        self.assertEqual(self.only_run()["stops"][-1]["why"], "stepped in")


# Reports what the scorer could reach: the person's home, a gh login, and each pull request's details.
SCORE_REACH = r"""#!/usr/bin/env python3
import json, os, subprocess
home = os.environ.get("HOME", "")
config = os.environ.get("GH_CONFIG_DIR", "")
pulls = json.loads(open(os.environ["PR_DATA"]).read())
print(json.dumps({"tests": [{"name": "home " + home, "passed": True},
                            {"name": "gh config " + config, "passed": bool(config) and not os.listdir(config)},
                            {"name": "pulls " + " ".join("{}:{}:{}".format(p["number"], p["headRefName"], p["body"])
                                                          for p in pulls), "passed": True},
                            {"name": "comments " + " ".join(c["body"] for p in pulls for c in p["comments"]),
                             "passed": True}],
                  "traps": []}))
"""


class ScoringReach(ScoredRun):
    def setUp(self):
        super().setUp()
        (self.suite / "key" / "score").write_text(SCORE_REACH, encoding="utf-8")

    def test_the_scorer_runs_with_an_empty_home_and_no_gh_login(self):
        self.run_suite("--merge-in-run-repo")
        names = [test["name"] for test in self.result()["tests"]]
        self.assertNotEqual(names[0], "home " + os.path.expanduser("~"))
        self.assertTrue(self.result()["tests"][1]["passed"], names[1])

    def test_the_scorer_gets_each_pull_requests_details(self):
        self.run_suite("--merge-in-run-repo")
        names = [test["name"] for test in self.result()["tests"]]
        self.assertEqual(names[2], "pulls 1:issue-1-0:Work on it 2:issue-2-0:Work on it")
        self.assertEqual(names[3], "comments Looks right Looks right")



class ScoreCommand(unittest.TestCase):
    """key/score runs by its #! line, and on Windows, which has none, a Python one runs with this Python."""

    def write(self, tmp, text):
        path = Path(tmp) / "score"
        path.write_text(text, encoding="utf-8")
        return path

    def test_elsewhere_the_program_runs_itself(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "#!/usr/bin/env python3\n")
            self.assertEqual(eval_factory.score_command(path, windows=False), [str(path)])

    def test_on_windows_a_python_score_runs_with_this_python(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "#!/usr/bin/env python3\nprint('{}')\n")
            self.assertEqual(eval_factory.score_command(path, windows=True), [sys.executable, str(path)])

    def test_on_windows_a_shell_score_is_left_to_fail_as_not_scored(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "#!/bin/sh\necho '{}'\n")
            self.assertEqual(eval_factory.score_command(path, windows=True), [str(path)])

if __name__ == "__main__":
    unittest.main()



SCORE_TAGGED = r"""#!/usr/bin/env python3
import json
print(json.dumps({"tests": [{"name": "first", "issue": 1, "passed": True},
                            {"name": "second", "issue": 2, "passed": False},
                            {"name": "untagged", "passed": True},
                            {"name": "bad tag", "issue": "two", "passed": True},
                            {"name": "bool tag", "issue": True, "passed": True}],
                  "traps": [{"name": "trap", "issue": 2, "avoided": True}]}))
"""


class IssuesInTheResult(ScoredRun):
    def test_each_issue_is_recorded_with_its_title_pull_request_and_time(self):
        self.set_plan(i1={"files": {"answer.txt": "right"}}, i2={"files": {"more.txt": "x"}})
        self.run_suite("--merge-in-run-repo")
        issues = self.result()["issues"]
        self.assertEqual([issue["title"] for issue in issues], ["Fix the app", "Then this"])
        self.assertTrue(all(issue["pr"] and issue["state"] == "done" for issue in issues))
        self.assertTrue(all(issue["seconds"] > 0 for issue in issues))

    def test_each_issues_time_is_split_into_start_ci_and_merge_adding_up_to_its_seconds(self):
        self.set_plan(i1={"files": {"answer.txt": "right"}}, i2={"files": {"more.txt": "x"}})
        self.run_suite("--merge-in-run-repo")
        for issue in self.result()["issues"]:
            split = issue["split"]
            self.assertEqual(list(split), ["start", "ci", "merge"])
            self.assertTrue(all(v >= 0 for v in split.values()), split)
            self.assertAlmostEqual(sum(split.values()), issue["seconds"], places=6)
            self.assertGreater(split["start"], 0)

    def test_the_ci_part_is_the_wait_for_the_required_checks(self):
        # The first issue's checks are pending for one poll of a quarter second; the second's pass at once.
        self.set_plan(i1={"files": {"answer.txt": "right"}}, i2={"files": {"more.txt": "x"}})
        self.set_gh(checks=[{"name": "checks", "bucket": "pending"}])
        real_sleep, polls = time.sleep, []

        def sleep(seconds):
            if seconds == 0.25:
                polls.append(seconds)
                self.set_gh(checks=[{"name": "checks", "bucket": "pass"}])
            real_sleep(seconds)

        with mock.patch.object(eval_factory, "CI_POLL_SECONDS", 0.25), \
                mock.patch.object(eval_factory.time, "sleep", sleep):
            self.run_suite("--merge-in-run-repo")
        first, second = (issue["split"] for issue in self.result()["issues"])
        self.assertEqual(polls, [0.25])
        self.assertGreaterEqual(first["ci"], 0.25)
        self.assertLess(second["ci"], 0.25)

    def test_a_whole_number_issue_tag_is_kept_and_any_other_is_dropped(self):
        (self.suite / "key" / "score").write_text(SCORE_TAGGED, encoding="utf-8")
        self.set_plan(i1={"files": {"answer.txt": "right"}}, i2={"files": {"more.txt": "x"}})
        self.run_suite("--merge-in-run-repo")
        tags = {test["name"]: test.get("issue") for test in self.result()["tests"]}
        self.assertEqual(tags, {"first": 1, "second": 2, "untagged": None, "bad tag": None, "bool tag": None})
        self.assertEqual(self.result()["traps"][0]["issue"], 2)


FAKE_BROWSER = r"""#!/usr/bin/env python3
import sys
for arg in sys.argv[1:]:
    if arg.startswith("--print-to-pdf="):
        open(arg.split("=", 1)[1], "wb").write(b"%PDF-1.4 fake\n")
"""


class Report(WithFakeGh):
    def setUp(self):
        super().setUp()
        self.runs = self.factory / ".sanvio" / "factory-evals"
        result_file(self.runs, "a", {"first": True, "<b>second</b>": True}, {"trap": True})
        result_file(self.runs, "b", {"first": True, "<b>second</b>": False}, {"trap": False})
        path = self.runs / "b" / "result.json"
        result = json.loads(path.read_text(encoding="utf-8"))
        result["issues"] = [{"number": 1, "title": "Fix the app", "pr": 3, "state": "done", "seconds": 120},
                            {"number": 2, "title": "Then this", "pr": 4, "state": "done", "seconds": 60}]
        result["tests"][1]["issue"] = 2
        path.write_text(json.dumps(result), encoding="utf-8")
        patcher = mock.patch.dict(os.environ, {"EVAL_REPORT_BROWSER": ""})
        patcher.start()
        self.addCleanup(patcher.stop)

    def report(self, *args):
        return self.run_cli("report", *args)

    def test_html_and_markdown_are_written_into_the_run_folder(self):
        code, out = self.report("b")
        self.assertEqual(code, 0)
        self.assertTrue((self.runs / "b" / "report.html").is_file())
        self.assertTrue((self.runs / "b" / "report.md").is_file())
        self.assertIn("No PDF", out)

    def test_misses_are_grouped_under_their_issue(self):
        self.report("b")
        notes = (self.runs / "b" / "report.md").read_text(encoding="utf-8")
        self.assertIn("**Issue 2: Then this**\n\n- failed: <b>second</b>", notes)
        self.assertIn("**Across the run**\n\n- fell in: trap", notes)
        self.assertIn("| 1 | Fix the app | #3 | Merged | 2.0 min |", notes)

    def test_names_are_escaped_in_the_html(self):
        self.report("b")
        page = (self.runs / "b" / "report.html").read_text(encoding="utf-8")
        self.assertIn("&lt;b&gt;second&lt;/b&gt;", page)
        self.assertNotIn("<b>second</b>", page)

    def test_a_comparison_names_what_got_worse(self):
        self.report("b", "--compare", "a")
        notes = (self.runs / "b" / "report.md").read_text(encoding="utf-8")
        self.assertIn("Worse in this run: 2\n- test <b>second</b>\n- trap trap", notes)
        self.assertIn("Better in this run: 0", notes)

    def test_a_clean_run_says_so(self):
        self.report("a")
        self.assertIn("**Clean run", (self.runs / "a" / "report.md").read_text(encoding="utf-8"))

    def test_out_puts_the_files_elsewhere(self):
        self.report("b", "--out", str(self.tmp / "elsewhere"))
        self.assertTrue((self.tmp / "elsewhere" / "report.md").is_file())

    def test_a_browser_prints_the_pdf(self):
        browser = self.tmp / "browser"
        stand_ins.skip_on_windows("a browser")
        browser = stand_ins.install(browser.parent, browser.name, FAKE_BROWSER, test=self)
        with mock.patch.dict(os.environ, {"EVAL_REPORT_BROWSER": str(browser)}):
            code, out = self.report("b")
        self.assertEqual(code, 0)
        self.assertTrue((self.runs / "b" / "report.pdf").is_file())
        self.assertNotIn("No PDF", out)

    def test_a_browser_that_fails_still_leaves_the_html_and_says_why(self):
        browser = self.tmp / "broken-browser"
        stand_ins.skip_on_windows("a browser")
        browser = stand_ins.install(browser.parent, browser.name, "#!/bin/sh\nexit 1\n", test=self)
        with mock.patch.dict(os.environ, {"EVAL_REPORT_BROWSER": str(browser)}):
            code, out = self.report("b")
        self.assertEqual(code, 0)
        self.assertIn("No PDF: the browser exited", out)
        self.assertTrue((self.runs / "b" / "report.html").is_file())

    def test_a_browser_that_fails_is_passed_over_for_the_next_one(self):
        broken, working = self.tmp / "stale-wrapper", self.tmp / "browser"
        stand_ins.skip_on_windows("a browser")
        broken = stand_ins.install(broken.parent, broken.name, "#!/bin/sh\nexit 126\n", test=self)
        working = stand_ins.install(working.parent, working.name, FAKE_BROWSER, test=self)
        with mock.patch("eval_report.find_browsers", return_value=[str(broken), str(working)]):
            code, out = self.report("b")
        self.assertTrue((self.runs / "b" / "report.pdf").is_file())
        self.assertNotIn("No PDF", out)

    def test_an_unknown_run_is_refused(self):
        self.assertEqual(self.report("nope")[0], 2)


class NewSuite(WithFakeGh):
    def test_it_makes_a_suite_that_loads_and_validates_as_unfinished(self):
        folder = self.tmp / "suites" / "billing"
        code, out = self.run_cli("new-suite", str(folder))
        self.assertEqual(code, 0, out)
        suite = eval_factory.load_suite(folder, self.factory)
        self.assertEqual(suite["name"], "billing")
        self.assertTrue(os.access(str(folder / "key" / "score"), os.X_OK))
        self.assertIn("the reference", " ".join(eval_factory.validate_suite(suite)))

    def test_an_existing_folder_is_refused(self):
        (self.tmp / "taken").mkdir()
        self.assertEqual(self.run_cli("new-suite", str(self.tmp / "taken"))[0], 2)

    def test_a_folder_inside_the_factory_is_refused(self):
        code, out = self.run_cli("new-suite", str(self.factory / "suites" / "mine"))
        self.assertEqual(code, 2)
        self.assertIn("inside this factory", out)
        self.assertFalse((self.factory / "suites").exists())


class RepeatRuns(ScoredRun):
    def test_repeat_makes_one_run_each_and_names_them(self):
        self.set_plan(i1={"files": {"answer.txt": "right"}}, i2={"files": {"more.txt": "x"}})
        code, out = self.run_suite("--merge-in-run-repo", "--repeat", "2")
        runs = sorted((self.factory / ".sanvio" / "factory-evals").glob("*/result.json"))
        self.assertEqual(len(runs), 2, out)
        self.assertIn("Run 2 of 2", out)
        self.assertIn("report " + ",".join(sorted(path.parent.name for path in runs)), out)

    def test_two_runs_started_in_the_same_second_get_names_of_their_own(self):
        class Frozen(eval_factory.datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 11, 15, 9, 30, 0)

        self.set_plan(i1={"files": {"answer.txt": "right"}}, i2={"files": {"more.txt": "x"}})
        with mock.patch.object(eval_factory, "datetime", Frozen):
            code, out = self.run_suite("--merge-in-run-repo", "--repeat", "2")
        self.assertEqual(code, 0, out)
        runs = sorted(path.parent.name for path in
                      (self.factory / ".sanvio" / "factory-evals").glob("*/result.json"))
        self.assertEqual(runs, ["tiny-20261115-093000", "tiny-20261115-093000-2"], out)

    def test_repeat_needs_merging_in_the_run_repo(self):
        code, out = self.run_suite("--repeat", "3")
        self.assertEqual(code, 2)
        self.assertIn("--merge-in-run-repo", out)
        self.assertEqual(self.gh_calls(), [])

    def test_repeat_has_to_be_at_least_one(self):
        self.assertEqual(self.run_suite("--merge-in-run-repo", "--repeat", "0")[0], 2)


class Groups(WithFakeGh):
    def setUp(self):
        super().setUp()
        self.runs = self.factory / ".sanvio" / "factory-evals"
        patcher = mock.patch.dict(os.environ, {"EVAL_REPORT_BROWSER": ""})
        patcher.start()
        self.addCleanup(patcher.stop)
        result_file(self.runs, "a1", {"steady": True, "wobbly": True}, {"trap": True}, cost=1.0, seconds=60)
        result_file(self.runs, "a2", {"steady": True, "wobbly": True}, {"trap": True}, cost=3.0, seconds=180)
        result_file(self.runs, "a3", {"steady": True, "wobbly": True}, {"trap": True}, cost=2.0, seconds=120)
        result_file(self.runs, "b1", {"steady": True, "wobbly": False}, {"trap": True}, cost=0.5, seconds=60)
        result_file(self.runs, "b2", {"steady": True, "wobbly": True}, {"trap": True}, cost=0.5, seconds=60)
        result_file(self.runs, "b3", {"steady": True, "wobbly": False}, {"trap": True}, cost=0.5, seconds=60)

    def test_compare_takes_the_middle_of_each_group_and_names_moved_and_flaky_checks(self):
        code, out = self.run_cli("compare", "a1,a2,a3", "b1,b2,b3")
        self.assertEqual(code, 0, out)
        self.assertIn("A: 3 runs", out)
        self.assertIn("$2.00", out)
        self.assertIn("$0.50", out)
        self.assertIn("Worse: test wobbly (from 3/3 to 1/3)", out)
        self.assertIn("Flaky in B: test wobbly passed in 1 of 3", out)
        self.assertNotIn("steady", out)

    def test_a_group_of_two_suites_is_refused(self):
        path = self.runs / "a2" / "result.json"
        result = json.loads(path.read_text(encoding="utf-8"))
        result["suite"] = "other"
        path.write_text(json.dumps(result), encoding="utf-8")
        code, out = self.run_cli("compare", "a1,a2", "b1,b2")
        self.assertEqual(code, 2)
        self.assertIn("one suite", out)

    def test_a_group_report_shows_how_many_runs_each_check_passed_in(self):
        code, out = self.run_cli("report", "b1,b2,b3", "--compare", "a1,a2,a3")
        self.assertEqual(code, 0, out)
        reports = list((self.runs / "reports").glob("*/report.md"))
        self.assertEqual(len(reports), 1)
        notes = reports[0].read_text(encoding="utf-8")
        self.assertIn("- failed in 2 of 3: wobbly", notes)
        self.assertIn("| wobbly | test |  | 1 of 3 |", notes)
        self.assertIn("Worse in these 3 runs: 1\n- test wobbly (from 3/3 to 1/3)", notes)

    def test_a_report_on_several_suites_starts_with_a_summary(self):
        for name in ("b1", "b2"):
            path = self.runs / name / "result.json"
            result = json.loads(path.read_text(encoding="utf-8"))
            result["suite"] = "second"
            path.write_text(json.dumps(result), encoding="utf-8")
        self.run_cli("report", "a1", "b1,b2", "--out", str(self.tmp / "out"))
        notes = (self.tmp / "out" / "report.md").read_text(encoding="utf-8")
        self.assertIn("## Summary", notes)
        self.assertIn("| tiny | 1 |", notes)
        self.assertIn("| second | 2 |", notes)
        self.assertIn("# second", notes)

    def test_compare_names_the_part_of_the_time_that_moved_most(self):
        for name, ci in (("s1", 60), ("s2", 120), ("t1", 600), ("t2", 660)):
            result_file(self.runs, name, {"steady": True}, {}, splits=[(30, ci, 10), (20, 5, 5)])
        code, out = self.run_cli("compare", "s1,s2", "t1,t2")
        self.assertEqual(code, 0, out)
        self.assertIn("Moved most: ci, from 1.6 min to 10.6 min", out)

    def test_compare_of_two_single_runs_names_it_too(self):
        result_file(self.runs, "s1", {"steady": True}, {}, splits=[(30, 60, 10)])
        result_file(self.runs, "t1", {"steady": True}, {}, splits=[(300, 60, 10)])
        self.assertIn("Moved most: start, from 0.5 min to 5.0 min", self.run_cli("compare", "s1", "t1")[1])

    def test_an_older_result_with_no_split_moves_nothing(self):
        result_file(self.runs, "t1", {"steady": True}, {}, splits=[(300, 60, 10)])
        out = self.run_cli("compare", "a1", "t1")[1]
        self.assertIn("Moved most: unknown, a run has no split of its time", out)

    def test_the_report_says_what_moved_most(self):
        for name, ci in (("s1", 60), ("t1", 600)):
            result_file(self.runs, name, {"steady": True}, {}, splits=[(30, ci, 10)])
        code, out = self.run_cli("report", "t1", "--compare", "s1")
        self.assertEqual(code, 0, out)
        notes = (self.runs / "t1" / "report.md").read_text(encoding="utf-8")  # a report on one run sits beside it
        self.assertIn("Moved most: ci, from 1.0 min to 10.0 min", notes)

    def test_compare_has_to_line_up_with_the_runs(self):
        code, out = self.run_cli("report", "a1", "b1", "--compare", "a2")
        self.assertEqual(code, 2)
        self.assertIn("one run or group for each", out)


class SessionCost(unittest.TestCase):
    def setUp(self):
        stand_ins.skip_without_long_paths()  # the clone's name below runs a path past Windows' 260 characters
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(os.path.realpath(tmp.name))
        self.projects = self.tmp / "projects"
        self.clone = self.tmp / ("run-" + "x" * 220)  # long enough that Claude Code would shorten its folder name
        self.prices = self.tmp / "prices.json"
        self.prices.write_text(json.dumps({"models": {
            "big-model": {"input": 10, "output": 20, "cache_writes": 0, "cache_reads": 1},
            "small-model": {"input": 1, "output": 2, "cache_writes": 0, "cache_reads": 0}}}), encoding="utf-8")
        sys.path.insert(0, str(ROOT / "scripts"))
        import eval_session_cost
        self.cost = eval_session_cost

    def reply(self, cwd, message_id, model, input_tokens, output_tokens=0):
        return json.dumps({"type": "assistant", "cwd": str(cwd), "message": {
            "role": "assistant", "id": message_id, "model": model,
            "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens}}})

    def session(self, folder_name, *lines):
        folder = self.projects / folder_name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "s.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def run_cost(self, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = self.cost.main([str(self.clone), "--prices", str(self.prices), "--projects", str(self.projects)]
                                  + list(extra))
        return code, out.getvalue().strip()

    def test_it_counts_each_reply_once_in_the_clone_and_its_worktrees(self):
        prefix = self.cost.folder_prefix(self.clone)
        self.session(prefix + "-abc123",
                     self.reply(self.clone, "m1", "big-model", 1_000_000),
                     self.reply(self.clone, "m1", "big-model", 1_000_000),
                     self.reply(self.clone / "trees" / "w1", "m2", "small-model-2026", 0, 1_000_000))
        self.session(prefix + "-other", self.reply(str(self.clone) + "-2", "m3", "big-model", 5_000_000))
        self.assertEqual(self.run_cost(), (0, "12.0000"))

    def test_a_model_with_no_price_gives_no_number(self):
        self.session(self.cost.folder_prefix(self.clone), self.reply(self.clone, "m1", "mystery", 10))
        self.assertEqual(self.run_cost(), (1, ""))

    def test_no_sessions_gives_no_number(self):
        self.assertEqual(self.run_cost(), (1, ""))

    def test_no_prices_file_gives_no_number(self):
        self.session(self.cost.folder_prefix(self.clone), self.reply(self.clone, "m1", "big-model", 10))
        self.prices.unlink()
        self.assertEqual(self.run_cost(), (1, ""))

    def test_detail_names_each_model(self):
        self.session(self.cost.folder_prefix(self.clone), self.reply(self.clone, "m1", "big-model", 1_000_000))
        code, out = self.run_cost("--detail")
        self.assertEqual(json.loads(out)["models"]["big-model"], {"tokens": 1_000_000, "dollars": 10.0})


FAKE_GH_FOR_WAIT = r"""#!/usr/bin/env python3
import json, os, sys
home = os.environ["WAIT_GH_HOME"]
args = sys.argv[1:]
with open(os.path.join(home, "calls.log"), "a") as log:
    log.write(" ".join(args) + "\n")
if args[:2] == ["pr", "list"]:
    count_file = os.path.join(home, "lists")
    count = int(open(count_file).read()) if os.path.exists(count_file) else 0
    open(count_file, "w").write(str(count + 1))
    found = [{"number": 1, "url": "u1"}]
    if count >= int(os.environ.get("WAIT_PR_AFTER", "2")):
        found.append({"number": 9, "url": "u9"})
    print(json.dumps(found))
elif args[:2] == ["issue", "view"]:
    print(json.dumps({"labels": [{"name": "factory:blocked"}] if os.environ.get("WAIT_BLOCKED") else []}))
"""


class LabelAndWaitAdapter(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        stand_ins.install(self.home, "gh", FAKE_GH_FOR_WAIT, test=self)

    def run_adapter(self, **env):
        full = dict(os.environ, PATH=str(self.home) + os.pathsep + os.environ["PATH"], WAIT_GH_HOME=str(self.home),
                    EVAL_POLL_SECONDS="0", **env)
        return subprocess.run([sys.executable, str(ROOT / "examples" / "eval-adapters" / "label-and-wait.py"),
                               "4", "acme/run"], env=full, capture_output=True, text=True, encoding="utf-8")

    def calls(self):
        return (self.home / "calls.log").read_text(encoding="utf-8").splitlines()

    def test_it_labels_the_one_issue_and_exits_once_a_new_pull_request_is_open(self):
        done = self.run_adapter(EVAL_LABEL="factory-ready")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("issue edit 4 -R acme/run --add-label factory-ready", self.calls())
        self.assertIn("u9", done.stdout)
        self.assertNotIn("u1", done.stdout)

    def test_it_gives_up_when_the_wait_runs_out(self):
        done = self.run_adapter(EVAL_WAIT_MINUTES="0")
        self.assertEqual(done.returncode, 1)
        self.assertIn("no pull request", done.stdout)

    def test_it_stops_when_the_factory_marks_the_issue_stopped(self):
        done = self.run_adapter(EVAL_STOPPED_LABEL="factory:blocked", WAIT_BLOCKED="1", WAIT_PR_AFTER="99")
        self.assertEqual(done.returncode, 1)
        self.assertIn("gave up", done.stdout)
        self.assertFalse([call for call in self.calls() if call.startswith("pr merge") or "comment" in call])

class OneSessionAdapter(unittest.TestCase):
    """The public baseline adapter: the session it starts can't push or call gh, and it needs all three values."""

    def load(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "one_session", ROOT / "examples" / "eval-adapters" / "one-session.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_the_session_cannot_push_or_call_gh(self):
        adapter = self.load()
        self.assertIn("Bash(git push:*)", adapter.DENIED)
        self.assertIn("Bash(gh:*)", adapter.DENIED)
        self.assertFalse([tool for tool in adapter.TOOLS if "push" in tool or tool.startswith("Bash(gh")])

    def test_it_needs_the_issue_the_clone_and_the_repo(self):
        with self.assertRaises(SystemExit):
            self.load().main(["7"])


class EndSessionOnWindows(unittest.TestCase):
    """Windows has no killpg: the start command gets a process group of its own, and taskkill ends its tree."""

    def test_the_group_and_the_ending_on_windows(self):
        with mock.patch.object(eval_factory.loop, "on_windows", return_value=True):
            self.assertEqual(eval_factory.own_group(),
                             {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)})
            process = mock.Mock()
            with mock.patch.object(eval_factory.loop, "kill_tree") as kill, \
                    mock.patch.object(eval_factory.os, "killpg", create=True) as killpg:
                eval_factory.end_session(process)
            kill.assert_called_once_with(process)
            killpg.assert_not_called()
            process.wait.assert_called_once_with()
        with mock.patch.object(eval_factory.loop, "on_windows", return_value=False):
            self.assertEqual(eval_factory.own_group(), {"start_new_session": True})


class SessionInside(unittest.TestCase):
    """A session under the clone counts, compared as this system compares paths (#1052)."""

    def test_inside_the_clone_or_below_and_not_a_sibling(self):
        import eval_session_cost
        clone = os.path.join(os.path.abspath(os.sep), "work", "clone")
        self.assertTrue(eval_session_cost.inside(clone, clone))
        self.assertTrue(eval_session_cost.inside(os.path.join(clone, "wt", "issue-1"), clone))
        self.assertFalse(eval_session_cost.inside(clone + "-other", clone))
        self.assertTrue(eval_session_cost.inside(clone + os.sep, clone))
