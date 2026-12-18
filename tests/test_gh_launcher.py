"""loop.py's gh_argv() and gh_installed(): the one place the scripts decide which program a gh call starts, and
SANVIO_GH_STANDIN, the Python file a test names to stand in for gh (#1059).

Each script's own call functions run here, with subprocess.run recorded. The recorder never starts gh: a call that
would have gets the stand-in's answer instead, so no test here reaches GitHub, whatever is on PATH."""
import argparse
import ast
import contextlib
import datetime
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import check_setup  # noqa: E402 (needs scripts/ on the path first)
import dashboard_data  # noqa: E402 (same reason)
import eval_factory  # noqa: E402 (same reason)
import forge  # noqa: E402 (same reason)
import loop  # noqa: E402 (same reason)
import review_grade  # noqa: E402 (same reason)
import review_rules  # noqa: E402 (same reason)
import review_threads  # noqa: E402 (same reason)
import wait_times  # noqa: E402 (same reason)
import workflow_runs  # noqa: E402 (same reason)

VARIABLE = "SANVIO_GH_STANDIN"
PULL = "https://github.com/o/r/pull/9"

# Logs the Python it runs on and its arguments beside itself, then answers as gh would for the calls below.
STANDIN = '''import json
import sys
from pathlib import Path

args = sys.argv[1:]
with Path(__file__).with_name("started.jsonl").open("a", encoding="utf-8") as log:
    log.write(json.dumps([sys.executable, args]) + "\\n")
what = " ".join(args[:2])
if what == "pr create" or (what == "pr list" and "-q" in args):
    print("https://github.com/o/r/pull/9")
else:
    print({"pr view": "MERGED", "repo view": "PRIVATE"}.get(what, "[]"))
'''


@contextlib.contextmanager
def variable(value):
    """SANVIO_GH_STANDIN set to value for the block, or unset for None."""
    with mock.patch.dict(os.environ):
        os.environ.pop(VARIABLE, None)
        if value is not None:
            os.environ[VARIABLE] = str(value)
        yield


def without_variable(env):
    """env less the variable itself, the one difference setting it may make to what a call is given."""
    return None if env is None else {key: value for key, value in env.items() if key != VARIABLE}


class Starts:
    """Stands in for subprocess.run: records each start, then makes it, except that one of gh runs the stand-in."""

    def __init__(self, standin):
        self.standin, self.real, self.seen = str(standin), subprocess.run, []

    def __call__(self, argv, **kwargs):
        given = dict(kwargs)
        if "env" in given:
            given["env"] = without_variable(given["env"])
        self.seen.append((list(argv), given, without_variable(dict(os.environ))))
        if argv[0] == "gh":
            argv = [sys.executable, self.standin, *argv[1:]]
        return self.real(argv, **kwargs)


class Launcher(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        (self.tmp / "bin").mkdir()
        self.standin = self.tmp / "bin" / "standin.py"
        self.standin.write_text(STANDIN, encoding="utf-8")
        self.log = self.tmp / "bin" / "started.jsonl"
        self.missing = self.tmp / "bin" / "not-there.py"
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.cases = self.call_sites()

    def call_sites(self):
        """(script, call) -> (a function making that script's own gh call, whether what it gave is a failure)."""
        def failed_code(result):
            return result[0] != 0

        def raised(result):
            return isinstance(result, Exception)

        plain = loop.Loop(self.repo, dict(loop.DEFAULTS))
        token = loop.Loop(self.repo, dict(loop.DEFAULTS, github_token_command="print-a-token"))
        token.gh_dir = self.tmp / "gh-config"
        token.gh_dir.mkdir()
        (token.gh_dir / "hosts.yml").write_text("made up for this test\n", encoding="utf-8")
        now = datetime.datetime(2026, 12, 17, tzinfo=datetime.timezone.utc)

        def on_a_token():
            with mock.patch.object(token, "github_token", return_value=("made-up", None)):
                return token.gh("api", "user", stdin="in", timeout=60)

        def threads():
            client = review_threads.GitHub("o/r", "7", "headsha",
                                           run=lambda argv, **kwargs: subprocess.run(argv, **kwargs))
            return client.call("graphql", {"query": "q"})

        return {
            ("loop.py", "Loop.gh"): (lambda: plain.gh("api", "user", stdin="in", timeout=60), failed_code),
            ("loop.py", "Loop.gh on a token"): (on_a_token, failed_code),
            ("dashboard_data.py", "pull_requests"): (
                lambda: dashboard_data.pull_requests(self.repo, now), lambda result: result != []),
            ("dashboard_data.py", "gh"): (
                lambda: dashboard_data.gh(self.repo, "api", "user", timeout=60), lambda result: result is None),
            ("eval_factory.py", "gh"): (lambda: eval_factory.gh("api", "user", stdin="in"), failed_code),
            ("forge.py", "gh"): (lambda: forge.gh("api", "user"), failed_code),
            ("review_grade.py", "read_checks"): (
                lambda: review_grade.read_checks("o/r", "headsha", "5", "6", ("success",)),
                lambda result: "gh api exited" in (result[1] or "")),
            ("review_threads.py", "GitHub.call"): (threads, raised),
            ("wait_times.py", "gh_json"): (
                lambda: wait_times.gh_json(self.repo, ["api", "user"]), lambda result: result is None),
            ("workflow_runs.py", "private"): (lambda: workflow_runs.private("o/r"), lambda result: result is False),
            ("workflow_runs.py", "opened_already"): (
                lambda: workflow_runs.opened_already("o/r", "a-branch"), lambda result: result is None),
            ("workflow_runs.py", "run_open"): (self.run_open, raised),
            ("workflow_runs.py", "run_settle"): (self.run_settle, lambda result: result == []),
            ("check_setup.py", "repo_visibility"): (
                lambda: check_setup.repo_visibility("https://github.com/o/r"), lambda result: result == ""),
            ("review_rules.py", "gh"): (lambda: review_rules.gh(["api", "user"]), failed_code),
        }

    def run_open(self):
        """run_open() up to its gh pr create, with the vote, the checks and the push already answered."""
        entry = {"branch": "a-branch", "commit": "a" * 40, "since": "2026-12-01"}
        args = argparse.Namespace(dir=self.repo, records=self.repo, name="w", tag="t", repo=str(self.repo))
        body = self.tmp / "body"  # one folder for every run, so each gives gh the same --body-file
        body.mkdir(exist_ok=True)
        with mock.patch.multiple(
                workflow_runs, manifest_of=lambda *a: {}, held_change=lambda *a: entry,
                tally_vote=lambda *a: ("yes", None), branch_for=lambda *a: "a-branch", github_repo=lambda *a: "o/r",
                git=lambda *a, **k: "a" * 40, changes=lambda *a: [], judged=lambda *a: None,
                opened_already=lambda *a: None, private=lambda *a: True, pr_body=lambda *a: "body\n",
                move=lambda *a, **k: None), \
                mock.patch("tempfile.TemporaryDirectory", lambda *a, **k: contextlib.nullcontext(str(body))):
            return workflow_runs.run_open(args)

    def run_settle(self):
        """run_settle() on one waiting run: the answers it settled, none when gh couldn't say."""
        settled = []
        args = argparse.Namespace(dir=self.repo, records=self.repo, name="w", run=None, changed=False)
        with mock.patch.multiple(
                workflow_runs, manifest_of=lambda *a: {}, change_fields=lambda *a: (False, None, None, False),
                read_records=lambda *a: [{"run": "r1", "approved": "waiting", "pr": PULL}],
                settle_run=lambda records, name, run, answer, **k: settled.append(answer)):
            workflow_runs.run_settle(args)
        return settled

    def made(self, call, value, which="/a/path/to/{}"):
        """(what call gave or raised, the starts it made), with the variable set to value. which is what
        shutil.which finds, or None for nothing on PATH."""
        starts = Starts(self.standin)
        def through_run(cmd, timeout=None, input=None, capture_output=False, **kwargs):
            # On Windows Loop.gh's ran() goes through run_ending_tree(), whose Popen this test's subprocess.run
            # wouldn't see. What that adds is its timeout, which RunEndingTree in test_loop tests.
            return subprocess.run(cmd, timeout=timeout, input=input, capture_output=capture_output, **kwargs)

        with variable(value), mock.patch.object(subprocess, "run", starts), \
                mock.patch.object(loop, "run_ending_tree", through_run), \
                mock.patch.object(shutil, "which", lambda name, *a, **k: which and which.format(name)), \
                contextlib.redirect_stdout(io.StringIO()):
            try:
                result = call()
            except (workflow_runs.Refused, review_threads.GitHubError) as error:
                result = error
        return result, starts.seen

    def test_every_script_that_uses_the_launcher_is_covered_here(self):
        using = {path.name for path in SCRIPTS.rglob("*.py") if "gh_argv(" in path.read_text(encoding="utf-8")}
        self.assertEqual(using, {script for script, _ in self.cases})
        self.assertEqual(len(using), 10)

    def test_each_call_runs_the_stand_in_on_this_python_with_its_own_arguments(self):
        for name, (call, failed) in self.cases.items():
            with self.subTest(call=name):
                _, [(today, _, _)] = self.made(call, None)
                self.log.unlink()
                result, starts = self.made(call, self.standin)
                self.assertFalse(failed(result), result)
                self.assertEqual([argv for argv, _, _ in starts], [[sys.executable, str(self.standin), *today[1:]]])
                [(python, args)] = [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]
                self.assertEqual(os.path.realpath(python), os.path.realpath(sys.executable))
                self.assertEqual(args, today[1:])

    def test_only_the_program_changes(self):
        # Arguments, environment, working folder, stdin, timeout and capture stay as each call site sets them.
        for name, (call, _) in self.cases.items():
            with self.subTest(call=name):
                _, [(unset, unset_given, unset_environ)] = self.made(call, None)
                _, [(empty, empty_given, empty_environ)] = self.made(call, "")
                _, [(stood_in, given, environ)] = self.made(call, self.standin)
                self.assertEqual(unset[0], "gh")
                self.assertEqual(empty, unset)
                self.assertEqual(empty_given, unset_given)
                self.assertEqual(stood_in[:2], [sys.executable, str(self.standin)])
                self.assertEqual(stood_in[2:], unset[1:])
                self.assertEqual(given, unset_given)
                self.assertEqual(environ, unset_environ)
                self.assertEqual(empty_environ, unset_environ)

    def test_a_token_call_keeps_its_environment(self):
        call, _ = self.cases[("loop.py", "Loop.gh on a token")]
        with mock.patch.dict(os.environ, {"GH_TOKEN": "made-up"}):
            _, [(_, given, _)] = self.made(call, self.standin)
        self.assertNotIn("GH_TOKEN", given["env"])
        self.assertEqual(given["env"]["GH_CONFIG_DIR"], str(self.tmp / "gh-config"))

    def test_a_missing_file_fails_the_call_and_never_starts_gh(self):
        for name, (call, failed) in self.cases.items():
            with self.subTest(call=name):
                result, starts = self.made(call, self.missing)
                self.assertTrue(failed(result), result)
                # repo_visibility() asks gh_installed() first, so it starts nothing at all.
                expected = [] if name[0] == "check_setup.py" else [[sys.executable, str(self.missing)]]
                self.assertEqual([argv[:2] for argv, _, _ in starts], expected)
        self.assertFalse(self.log.exists())

    def test_a_relative_path_names_the_same_file_from_another_folder(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(str(self.tmp))
        call, failed = self.cases[("wait_times.py", "gh_json")]
        result, [(argv, given, _)] = self.made(call, os.path.join("bin", "standin.py"))
        self.assertFalse(failed(result), result)
        self.assertEqual(given["cwd"], str(self.repo))
        self.assertTrue(os.path.isabs(argv[1]), argv[1])
        self.assertTrue(os.path.samefile(argv[1], str(self.standin)))

    def test_git_still_starts_git(self):
        run = loop.Loop(self.repo, dict(loop.DEFAULTS))
        for name, call in (("Loop.sh", lambda: run.sh(["git", "--version"])),
                           ("workflow_runs.tool", lambda: workflow_runs.tool(["git", "--version"]))):
            with self.subTest(call=name):
                result, [(argv, _, _)] = self.made(call, self.standin)
                self.assertEqual(argv[0], "git")
                self.assertIn("git version", result[1])
        self.assertFalse(self.log.exists())

    def test_installed_means_the_file_is_there_or_gh_is_on_path(self):
        for value, which, expected in ((self.standin, None, True), (self.missing, "/bin/{}", False),
                                       (self.tmp, "/bin/{}", False), (None, "/bin/{}", True), (None, None, False),
                                       ("", "/bin/{}", True), ("", None, False)):
            with self.subTest(value=value, which=which):
                self.assertIs(self.made(loop.gh_installed, value, which)[0], expected)

    def test_the_setup_check_counts_a_stand_in_as_gh(self):
        def check():
            with mock.patch.object(check_setup, "git", lambda *a: "https://github.com/acme/company"):
                return check_setup.check_company_repo(self.repo)

        (status, line, _), starts = self.made(check, self.standin, which=None)
        self.assertEqual((status, len(starts)), ("PASS", 1), line)
        (status, line, _), starts = self.made(check, self.missing)
        self.assertEqual((status, starts), ("WARN", []), line)
        self.assertIn("without gh", line)

    def test_a_loop_that_wont_load_is_a_failed_github_call(self):
        # A failed GitHub call is a warning in review_threads.py, never its exit code, so this has to be one too.
        call, _ = self.cases[("review_threads.py", "GitHub.call")]
        with mock.patch.dict(sys.modules, {"loop": None}):
            result, starts = self.made(call, None)
        self.assertIsInstance(result, review_threads.GitHubError)
        self.assertEqual(starts, [])


# What starts a program, by the name it's called by: subprocess's, os's, and the scripts' own wrappers.
STARTERS = re.compile(r"run|Popen|call|check_call|check_output|getoutput|getstatusoutput|system|popen|startfile"
                      r"|(posix_)?spawn\w*|exec[lv]\w*|create_subprocess_\w+|sh|ran|ran_held|tool")
COMMAND_LINE = re.compile(r"\s*(\S*[/\\])?gh(\.exe)?\s")  # gh pr list, /usr/bin/gh api
LAUNCHER = ("gh_argv", "gh_installed")


def gh_starts(source, launcher=()):
    """The lines of source that could start gh without the launcher, each with why. launcher names the functions
    left out, which only scripts/loop.py's own may be.

    The name "gh" on its own is refused wherever it's written, so ["gh", ...], which("gh") and GH = "gh" all are,
    except as a folder in a path (home / "gh") and as a name a module exports. A command line starting with gh is
    refused only where it's given to something that starts a program: the scripts print plenty of them for a
    person to run."""
    tree = ast.parse(source)
    fine = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name in launcher:
            fine.update(id(sub) for sub in ast.walk(node))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            fine.add(id(node.right))
        elif isinstance(node, ast.Assign) and [getattr(to, "id", None) for to in node.targets] == ["__all__"]:
            fine.update(id(sub) for sub in ast.walk(node.value))
    found = []
    for node in ast.walk(tree):
        if id(node) in fine:
            continue
        if isinstance(node, ast.Constant) and node.value in ("gh", "gh.exe"):
            found.append((node.lineno, "names gh"))
        if isinstance(node, ast.Call):
            name = getattr(node.func, "attr", None) or getattr(node.func, "id", None) or ""
            if not STARTERS.fullmatch(name):
                continue
            given = node.args[:1] + [word.value for word in node.keywords if word.arg in ("args", "cmd", "argv")]
            found += [(sub.lineno, name + " is given a gh command line") for part in given for sub in ast.walk(part)
                      if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and COMMAND_LINE.match(sub.value)]
    return found


class OneLauncher(unittest.TestCase):
    """No script starts gh but through gh_argv(), so a stand-in reaches every call."""

    def test_no_script_starts_gh_another_way(self):
        files = sorted(SCRIPTS.rglob("*.py"))
        self.assertIn(SCRIPTS / "loop.py", files)
        for path in files:
            with self.subTest(script=path.name):
                allowed = LAUNCHER if path == SCRIPTS / "loop.py" else ()
                self.assertEqual(gh_starts(path.read_text(encoding="utf-8"), allowed), [],
                                 "start gh with loop.gh_argv([...]) instead")

    def test_each_way_round_the_launcher_is_caught(self):
        for planted in ('subprocess.run(["gh"] + args)', 'subprocess.run(["gh", *args])', 'argv = ("gh", "pr", "list")',
                        'self.sh(["gh"] + args, cwd=tree)', 'tool(["gh", "repo", "view"])', 'shutil.which("gh")',
                        'GH = "gh"\nsubprocess.run([GH, "api"])', 'def gh(args, program="gh"):\n    pass',
                        'subprocess.run("gh pr list", shell=True)', 'subprocess.Popen(args="gh pr list", shell=True)',
                        'subprocess.run("gh pr view {}".format(n), shell=True)', 'os.system(f"gh pr view {n}")',
                        'os.popen("gh " + line)', 'self.sh("gh api user", shell=True)',
                        'tool(shlex.split("gh pr list"))', 'subprocess.run(["sh", "-c", "gh pr list"])',
                        'subprocess.check_output("/usr/bin/gh api user", shell=True)',
                        # The launcher's own functions are left out of loop.py and nowhere else.
                        'def gh_argv(args):\n    return ["gh", *args]'):
            with self.subTest(planted=planted):
                self.assertTrue(gh_starts(planted))

    def test_the_launcher_and_gh_s_own_words_pass(self):
        for fine in ('subprocess.run(loop.gh_argv(["pr", "list"]), timeout=5)', 'Path(home) / ".config" / "gh"',
                     '__all__ = ("gh", "gh_json")', 'print("gh pr merge 5")', 'return_line = "gh " + shlex.join(args)',
                     'subprocess.run(["git", "status"])'):
            with self.subTest(fine=fine):
                self.assertEqual(gh_starts(fine), [])
        self.assertEqual(gh_starts('def gh_argv(args):\n    return ["gh", *args]', LAUNCHER), [])


if __name__ == "__main__":
    unittest.main()
