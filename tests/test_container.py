"""The factory's container, container/ (SPEC-016): its start script, its image and its compose file.

Run with: python3 -m unittest tests.test_container

The start script is run as the container runs it, as a process, with stand-ins first on PATH: a git that
"clones" a local repository for an https URL, and, in the repository it clones, a scripts/loop.py that records how
it was started and exits with the code a test asks for. So no test reaches GitHub, Azure or a model. The
container is Linux, and those tests skip on Windows; the checks that read the image's files run everywhere.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "container"
START = FOLDER / "start.py"
REAL_GIT = shutil.which("git")
# Made up, and built from parts, so no scanner reads it as a real token.
TOKEN = "gh" + "p_" + "madeup" + "0" * 30

# Stands in for git: a clone of an https URL in STANDIN_REPOS clones the local folder it maps to with the real
# git, then puts the https URL back as origin's, as a real clone would leave it. Every call, with the git config
# it was handed through GIT_CONFIG_COUNT, goes to STANDIN_GIT_LOG as one JSON line.
GIT_STANDIN = textwrap.dedent('''\
    import json, os, subprocess, sys
    args = sys.argv[1:]
    count = int(os.environ.get("GIT_CONFIG_COUNT") or 0)
    pairs = [[os.environ.get("GIT_CONFIG_KEY_%d" % i), os.environ.get("GIT_CONFIG_VALUE_%d" % i)] for i in range(count)]
    with open(os.environ["STANDIN_GIT_LOG"], "a", encoding="utf-8") as log:
        log.write(json.dumps({"args": args, "config": pairs}) + "\\n")
    real = os.environ["STANDIN_REAL_GIT"]
    if args[:1] == ["clone"]:
        url, dest = [a for a in args[1:] if not a.startswith("-")][:2]
        local = json.loads(os.environ["STANDIN_REPOS"]).get(url)
        if local is None:
            sys.exit("fatal: repository '%s' not found" % url)
        clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_CONFIG_")}
        subprocess.run([real, "clone", "-q", local, dest], check=True, env=clean)
        subprocess.run([real, "-C", dest, "remote", "set-url", "origin", url], check=True, env=clean)
        sys.exit(0)
    sys.exit(subprocess.run([real] + args).returncode)
''')

# Stands in for the factory's scripts/loop.py: records its arguments, its folder and whether the git and Azure
# sign-ins reached it, prints a line, and exits with STANDIN_LOOP_EXIT, or the code in its project's entry.
LOOP_STANDIN = textwrap.dedent('''\
    import json, os, sys, time
    args = sys.argv[1:]
    project = args[args.index("--project") + 1] if "--project" in args else None
    record = {"args": args, "cwd": os.getcwd(), "project": project,
              "gh_token": "GH_TOKEN" in os.environ, "azure_secret": "AZURE_CLIENT_SECRET" in os.environ}
    with open(os.environ["STANDIN_LOOP_LOG"], "a", encoding="utf-8") as log:
        log.write(json.dumps(record) + "\\n")
    if args[:1] == ["stop"]:
        state = os.path.join(".loop", "projects", project.split("/")[-1]) if project else ".loop"
        os.makedirs(state, exist_ok=True)
        open(os.path.join(state, "STOP"), "w").close()
        sys.exit(0)
    print("loop started: " + " ".join(args), flush=True)
    codes = json.loads(os.environ.get("STANDIN_LOOP_CODES") or "{}")
    code = codes.get(project or "factory", int(os.environ.get("STANDIN_LOOP_EXIT") or 0))
    wait = json.loads(os.environ.get("STANDIN_LOOP_WAIT") or "{}").get(project or "factory", 0)
    state = os.path.join(".loop", "projects", project.split("/")[-1]) if project else ".loop"
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline and not os.path.exists(os.path.join(state, "STOP")):
        time.sleep(0.05)
    print("loop ended", flush=True)
    sys.exit(code)
''')

# Stands in for az: logs its arguments and AZURE_CONFIG_DIR to STANDIN_AZ_LOG, then prints a made-up token, or with
# STANDIN_AZ_EXIT set writes words to stderr and exits with that code.
AZ_TOKEN = "eyJ" + "madeup" + "0" * 30
AZ_STANDIN = textwrap.dedent('''\
    import json, os, sys
    with open(os.environ["STANDIN_AZ_LOG"], "a", encoding="utf-8") as log:
        log.write(json.dumps({"args": sys.argv[1:], "config_dir": os.environ.get("AZURE_CONFIG_DIR")}) + "\\n")
    code = int(os.environ.get("STANDIN_AZ_EXIT") or 0)
    if code:
        sys.stderr.write("ERROR: AADSTS7000215 the words az says on a failure\\n")
        sys.exit(code)
    if sys.argv[1:2] == ["account"]:
        print(os.environ["STANDIN_AZ_TOKEN"])
    else:
        print("[]")
''')

CLAUDE_CONFIG = {"agent": "claude -p --permission-mode acceptEdits", "test_command": "true"}


def git(*args, cwd):
    subprocess.run([REAL_GIT] + list(args), cwd=cwd, check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"})


@unittest.skipIf(os.name == "nt", "the container is Linux, and its start script runs there and on macOS alone")
class Harness(unittest.TestCase):
    """A temp folder holding the stand-ins, a factory repository and the container's /factory, /config and /state."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        stand_in = self.bin / "git"
        stand_in.write_text("#!{}\n{}".format(sys.executable, GIT_STANDIN), encoding="utf-8")
        stand_in.chmod(0o755)
        az = self.bin / "az"
        az.write_text("#!{}\n{}".format(sys.executable, AZ_STANDIN), encoding="utf-8")
        az.chmod(0o755)
        self.az_log = self.tmp / "az.jsonl"
        self.repos = {}
        self.factory_url = "https://github.com/acme/factory.git"
        self.add_repo(self.factory_url, factory=True)
        self.home, self.config, self.state = self.tmp / "factory", self.tmp / "config", self.tmp / "state"
        self.config.mkdir()
        self.write_config(CLAUDE_CONFIG)
        self.git_log, self.loop_log = self.tmp / "git.jsonl", self.tmp / "loop.jsonl"

    def add_repo(self, url, factory=False):
        repo = self.tmp / "repos" / str(len(self.repos))
        (repo / "scripts").mkdir(parents=True)
        (repo / "projects").mkdir()
        (repo / "projects" / "README.md").write_text("projects\n", encoding="utf-8")
        if factory:
            (repo / "scripts" / "loop.py").write_text(LOOP_STANDIN, encoding="utf-8")
        (repo / "README.md").write_text("repo\n", encoding="utf-8")
        (repo / ".gitignore").write_text(".loop\nloop.json\ncompany/\nprojects/*\n!projects/README.md\n",
                                         encoding="utf-8")
        git("init", "-q", "-b", "main", cwd=repo)
        git("add", "-A", cwd=repo)
        git("commit", "-q", "-m", "first", cwd=repo)
        self.repos[url] = str(repo)
        return repo

    def write_config(self, cfg):
        (self.config / "loop.json").write_text(json.dumps(cfg), encoding="utf-8")

    def env(self, **values):
        env = {"PATH": "{}{}{}".format(self.bin, os.pathsep, os.environ.get("PATH", "")),
               "HOME": str(self.tmp / "home"), "FACTORY_HOME": str(self.home),
               "FACTORY_CONFIG": str(self.config), "FACTORY_STATE": str(self.state),
               "FACTORY_REPO": self.factory_url, "FACTORY_MODE": "once",
               "ANTHROPIC_API_KEY": "made-up", "GH_TOKEN": TOKEN,
               "STANDIN_REAL_GIT": REAL_GIT, "STANDIN_REPOS": json.dumps(self.repos),
               "STANDIN_GIT_LOG": str(self.git_log), "STANDIN_LOOP_LOG": str(self.loop_log),
               "STANDIN_AZ_LOG": str(self.az_log), "STANDIN_AZ_TOKEN": AZ_TOKEN}
        env.update(values)
        return {k: v for k, v in env.items() if v is not None}

    def start(self, timeout=60, **values):
        done = subprocess.run([sys.executable, str(START)], env=self.env(**values), capture_output=True,
                              text=True, timeout=timeout)
        return done.returncode, done.stdout + done.stderr

    def lines(self, path):
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


class TheInputs(Harness):
    """T001, REQ-007, AC-002, SEC-007: bad input is one line and exit 1, before anything is cloned."""

    def refused(self, why, **values):
        code, out = self.start(**values)
        self.assertEqual(code, 1, out)
        lines = [line for line in out.splitlines() if line.strip()]
        self.assertEqual(len(lines), 1, out)
        self.assertIn(why, lines[0])
        self.assertEqual(self.lines(self.git_log), [], "nothing is cloned")
        self.assertFalse(self.home.exists())
        return lines[0]

    def test_no_mode(self):
        self.refused("FACTORY_MODE", FACTORY_MODE=None)

    def test_an_unknown_mode(self):
        self.refused("FACTORY_MODE", FACTORY_MODE="forever")

    def test_issue_mode_with_no_issue_or_one_that_isnt_a_number(self):
        self.refused("FACTORY_ISSUE", FACTORY_MODE="issue")
        self.refused("FACTORY_ISSUE", FACTORY_MODE="issue", FACTORY_ISSUE="twelve")

    def test_no_factory_repo_or_one_that_isnt_https(self):
        self.refused("FACTORY_REPO", FACTORY_REPO=None)
        self.refused("FACTORY_REPO", FACTORY_REPO="git@github.com:acme/factory.git")

    def test_a_project_that_isnt_a_name_and_an_https_url(self):
        self.refused("FACTORY_PROJECTS", FACTORY_PROJECTS="app")
        self.refused("FACTORY_PROJECTS", FACTORY_PROJECTS="../app=https://github.com/acme/app.git")

    def test_an_issue_project_that_isnt_one_of_the_projects(self):
        self.refused("FACTORY_ISSUE_PROJECT", FACTORY_MODE="issue", FACTORY_ISSUE="12", FACTORY_ISSUE_PROJECT="app")

    def test_no_loop_json_or_one_that_isnt_an_object(self):
        (self.config / "loop.json").unlink()
        self.refused("loop.json")
        (self.config / "loop.json").write_text("[1]", encoding="utf-8")
        self.refused("loop.json")

    def test_no_sign_in_for_claude(self):
        line = self.refused("ANTHROPIC_API_KEY", ANTHROPIC_API_KEY=None)
        self.assertIn("CLAUDE_CODE_OAUTH_TOKEN", line)

    def test_no_sign_in_for_codex_when_a_role_names_it(self):
        self.write_config({**CLAUDE_CONFIG, "review_agent": "codex"})
        self.refused("OPENAI_API_KEY")

    def test_a_claude_token_instead_of_a_key_is_enough(self):
        code, out = self.start(ANTHROPIC_API_KEY=None, CLAUDE_CODE_OAUTH_TOKEN="made-up")
        self.assertNotIn("ANTHROPIC_API_KEY", out)

    def test_an_agent_that_needs_no_sign_in_needs_none(self):
        self.write_config({"agent": "ollama:qwen3:8b", "reader_agent": "ollama:qwen3:8b", "test_command": "true"})
        code, out = self.start(ANTHROPIC_API_KEY=None)
        self.assertNotIn("ANTHROPIC_API_KEY", out)

    def test_no_value_is_printed(self):
        line = self.refused("FACTORY_REPO", FACTORY_REPO="git@github.com:acme/factory.git")
        self.assertNotIn(TOKEN, line)



class TheClone(Harness):
    """T002, REQ-005, REQ-004, AC-003, SEC-005, FS-003: the factory and each project cloned over https, with the
    credential helper handed to git through the environment, so no token or helper reaches a clone's config."""

    def setUp(self):
        super().setUp()
        self.app_url = "https://github.com/acme/app.git"
        self.add_repo(self.app_url)

    def test_the_factory_and_each_project_are_cloned_where_the_loop_looks(self):
        code, out = self.start(FACTORY_PROJECTS="app=" + self.app_url)
        self.assertEqual(code, 0, out)
        self.assertTrue((self.home / "scripts" / "loop.py").is_file())
        self.assertTrue((self.home / "projects" / "app" / "README.md").is_file())
        clones = [call["args"] for call in self.lines(self.git_log) if call["args"][:1] == ["clone"]]
        self.assertEqual([[a for a in c if not a.startswith("-")][1:] for c in clones],
                         [[self.factory_url, str(self.home)], [self.app_url, str(self.home / "projects" / "app")]])

    def test_git_gets_the_helper_from_the_environment_and_no_other(self):
        self.start(FACTORY_PROJECTS="app=" + self.app_url)
        self.assertTrue(self.lines(self.git_log), "git was run")
        for call in self.lines(self.git_log):
            config = [tuple(pair) for pair in call["config"]]
            self.assertIn(("credential.helper", ""), config, "every other helper is cleared first")
            self.assertIn(("credential.https://github.com.helper", "!gh auth git-credential"), config)
            self.assertLess(config.index(("credential.helper", "")),
                            config.index(("credential.https://github.com.helper", "!gh auth git-credential")))

    def test_no_token_helper_or_credential_url_lands_in_a_clone_or_the_output(self):
        code, out = self.start(FACTORY_PROJECTS="app=" + self.app_url)
        self.assertNotIn(TOKEN, out)
        for clone, url in ((self.home, self.factory_url), (self.home / "projects" / "app", self.app_url)):
            listed = subprocess.run([REAL_GIT, "-C", str(clone), "config", "--local", "--list"], capture_output=True,
                                    text=True, check=True).stdout
            self.assertNotIn(TOKEN, listed)
            self.assertNotIn("credential", listed)
            self.assertIn("remote.origin.url={}".format(url), listed)
            self.assertNotIn("@", listed.split("remote.origin.url=")[1].splitlines()[0])

    def test_a_clone_that_fails_is_one_line_naming_the_repository(self):
        code, out = self.start(FACTORY_PROJECTS="app=https://github.com/acme/missing.git")
        self.assertEqual(code, 1, out)
        lines = [line for line in out.splitlines() if line.startswith("factory:")]
        self.assertEqual(len(lines), 1, out)
        self.assertIn("https://github.com/acme/missing.git", lines[0])
        self.assertNotIn(TOKEN, out)

    def test_a_home_that_already_holds_files_is_refused(self):
        self.home.mkdir()
        (self.home / "left.txt").write_text("x", encoding="utf-8")
        code, out = self.start()
        self.assertEqual(code, 1, out)
        self.assertIn(str(self.home), out)
        self.assertIn("a new container", out, "it says how to start clean: a stopped one started again lands here")



class TheIdentity(Harness):
    """The loop and its agents commit, and a new container has no git identity, so start.py gives it one in the
    container's own global git config: FACTORY_GIT_NAME and FACTORY_GIT_EMAIL, or the defaults."""

    def identity(self):
        out = []
        for key in ("user.name", "user.email"):
            done = subprocess.run([REAL_GIT, "config", "--global", key], capture_output=True, text=True,
                                  cwd=self.tmp, env={**os.environ, "HOME": str(self.tmp / "home"),
                                                     "XDG_CONFIG_HOME": ""})
            out.append(done.stdout.strip())
        return out

    def test_the_defaults(self):
        code, out = self.start()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.identity(), ["Sanvio Factory", "factory@sanvio-factory.invalid"])

    def test_given_values(self):
        code, out = self.start(FACTORY_GIT_NAME="Acme Bot", FACTORY_GIT_EMAIL="123+acme-bot@users.noreply.github.com")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.identity(), ["Acme Bot", "123+acme-bot@users.noreply.github.com"])

    def test_a_bad_value_is_refused_before_any_clone(self):
        for values in ({"FACTORY_GIT_EMAIL": "not an email"}, {"FACTORY_GIT_NAME": "two\nlines"}):
            code, out = self.start(**values)
            self.assertEqual(code, 1, values)
            self.assertEqual(out.strip(), "factory: FACTORY_GIT_NAME must be one line and FACTORY_GIT_EMAIL an "
                                          "email address, as git's user.name and user.email", values)
        self.assertEqual([c for c in self.lines(self.git_log) if c["args"][:1] == ["clone"]], [])


class TheStateLock(Harness):
    """/state outlives the container, but process ids start again in each one, so the loop's lock files there
    (a pid each) can name a live process of the next container. start.py takes a lock of its own on /state, held
    for the container's life, and with it held clears the loops' lock files: no other container is using them."""

    def test_stale_loop_locks_are_cleared(self):
        self.add_repo("https://github.com/acme/a.git")
        stale = [self.state / "lock", self.state / "projects" / "a" / "lock"]
        kept = self.state / "review-pr-5.lock"
        for path in stale + [kept]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(str(os.getpid()), encoding="utf-8")  # a live pid, as a repeated one would be
        code, out = self.start(FACTORY_PROJECTS="a=https://github.com/acme/a.git", FACTORY_OWN_LOOP="on")
        self.assertEqual(code, 0, out)
        for path in stale:
            self.assertFalse(path.exists(), path)
        self.assertTrue(kept.exists(), "a pull request's review lock is a real file lock, and stays")

    def test_a_second_container_on_the_same_state_is_refused(self):
        import fcntl
        self.state.mkdir(parents=True)
        with open(self.state / "container.lock", "a") as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            code, out = self.start()
        self.assertEqual(code, 1, out)
        self.assertEqual(out.strip(), "factory: another container is using {}: give each running container a /state "
                                      "volume of its own".format(self.state))
        self.assertEqual([c for c in self.lines(self.git_log) if c["args"][:1] == ["clone"]], [])


class TheConfig(Harness):
    """T003, REQ-009: /config's loop.json and company/ copied into the clone, and .loop/ kept in /state."""

    def test_loop_json_is_copied_into_the_clone(self):
        code, out = self.start()
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads((self.home / "loop.json").read_text(encoding="utf-8")), CLAUDE_CONFIG)

    def test_company_is_copied_when_config_has_it_and_left_out_when_not(self):
        self.start()
        self.assertFalse((self.home / "company").exists())
        shutil.rmtree(self.home)
        (self.config / "company").mkdir()
        (self.config / "company" / "DATA.md").write_text("| Source | Cleared |\n", encoding="utf-8")
        self.start()
        self.assertEqual((self.home / "company" / "DATA.md").read_text(encoding="utf-8"), "| Source | Cleared |\n")

    def test_company_in_config_takes_the_place_of_one_the_factory_commits(self):
        repo = Path(self.repos[self.factory_url])
        (repo / "company").mkdir()
        for name in ("DATA.md", "OLD.md"):
            (repo / "company" / name).write_text("committed\n", encoding="utf-8")
        git("add", "-f", "company", cwd=repo)
        git("commit", "-q", "-m", "company", cwd=repo)
        code, out = self.start()
        self.assertEqual(code, 0, out)
        self.assertEqual((self.home / "company" / "OLD.md").read_text(encoding="utf-8"), "committed\n")
        shutil.rmtree(self.home)
        (self.config / "company").mkdir()
        (self.config / "company" / "DATA.md").write_text("mounted\n", encoding="utf-8")
        code, out = self.start()
        self.assertEqual(code, 0, out)
        self.assertEqual([p.name for p in (self.home / "company").iterdir()], ["DATA.md"])
        self.assertEqual((self.home / "company" / "DATA.md").read_text(encoding="utf-8"), "mounted\n")

    def test_the_loops_records_live_in_state_and_outlast_the_container(self):
        self.state.mkdir()
        (self.state / "status.json").write_text('{"issues": []}', encoding="utf-8")
        code, out = self.start()
        self.assertEqual(code, 0, out)
        self.assertTrue((self.home / ".loop").is_symlink())
        self.assertEqual((self.home / ".loop").resolve(), self.state.resolve())
        self.assertEqual((self.home / ".loop" / "status.json").read_text(encoding="utf-8"), '{"issues": []}')

    def test_state_is_made_when_no_volume_is_mounted(self):
        code, out = self.start()
        self.assertEqual(code, 0, out)
        self.assertTrue(self.state.is_dir())



class TheModes(Harness):
    """T004, REQ-001, REQ-002, REQ-003, REQ-011, AC-001: each mode starts the loop it names, in the clone."""

    def started(self, **values):
        code, out = self.start(**values)
        runs = [call for call in self.lines(self.loop_log) if call["args"][:1] != ["stop"]]
        self.assertEqual(len(runs), 1, out)
        self.assertEqual(Path(runs[0]["cwd"]).resolve(), self.home.resolve())
        return code, runs[0]["args"], out

    def test_watch_runs_the_loop_until_it_stops(self):
        self.assertEqual(self.started(FACTORY_MODE="watch")[1], ["run"])

    def test_watch_for_a_time_passes_it_to_for(self):
        self.assertEqual(self.started(FACTORY_MODE="watch", FACTORY_FOR="8h")[1], ["run", "--for", "8h"])

    def test_once_runs_one_pass(self):
        self.assertEqual(self.started(FACTORY_MODE="once")[1], ["run", "--once"])

    def test_issue_runs_run_one_on_it(self):
        self.assertEqual(self.started(FACTORY_MODE="issue", FACTORY_ISSUE="12")[1], ["run-one", "--issue", "12"])

    def test_issue_in_a_project_names_the_project(self):
        url = "https://github.com/acme/app.git"
        self.add_repo(url)
        code, args, out = self.started(FACTORY_MODE="issue", FACTORY_ISSUE="12", FACTORY_PROJECTS="app=" + url,
                                       FACTORY_ISSUE_PROJECT="app")
        self.assertEqual(args, ["run-one", "--issue", "12", "--project", "projects/app"])

    def test_issue_mode_exits_with_run_ones_code(self):
        for wanted in (0, 1, 2, 3):
            with self.subTest(code=wanted):
                if self.home.exists():
                    shutil.rmtree(self.home)
                code, args, out = self.started(FACTORY_MODE="issue", FACTORY_ISSUE="12",
                                               STANDIN_LOOP_EXIT=str(wanted))
                self.assertEqual(code, wanted, out)
                self.loop_log.unlink()

    def test_the_loops_own_lines_reach_stdout(self):
        code, args, out = self.started(FACTORY_MODE="once")
        self.assertIn("loop started: run --once", out)



class SeveralLoops(Harness):
    """T005, REQ-004, REQ-010, REQ-012, OBS-001, US-005: one loop process per project, the factory's own only when
    asked, each one's lines marked, and in watch mode one exiting stops the rest."""

    def setUp(self):
        super().setUp()
        for name in ("a", "b"):
            self.add_repo("https://github.com/acme/{}.git".format(name))
        self.projects = "a=https://github.com/acme/a.git b=https://github.com/acme/b.git"

    def runs(self):
        return [call for call in self.lines(self.loop_log) if call["args"][:1] != ["stop"]]

    def test_one_loop_per_project_and_not_the_factorys_own(self):
        code, out = self.start(FACTORY_MODE="once", FACTORY_PROJECTS=self.projects)
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(call["args"] for call in self.runs()),
                         [["run", "--once", "--project", "projects/a"], ["run", "--once", "--project", "projects/b"]])

    def test_the_factorys_own_loop_runs_beside_them_when_turned_on(self):
        self.start(FACTORY_MODE="once", FACTORY_PROJECTS=self.projects, FACTORY_OWN_LOOP="on")
        self.assertIn(["run", "--once"], [call["args"] for call in self.runs()])
        self.assertEqual(len(self.runs()), 3)

    def test_each_loops_lines_are_marked_with_its_project(self):
        code, out = self.start(FACTORY_MODE="once", FACTORY_PROJECTS=self.projects)
        self.assertIn("[projects/a] loop started: run --once --project projects/a", out)
        self.assertIn("[projects/b] loop started: run --once --project projects/b", out)

    def test_once_exits_with_the_first_failure_or_0(self):
        code, out = self.start(FACTORY_MODE="once", FACTORY_PROJECTS=self.projects,
                               STANDIN_LOOP_CODES=json.dumps({"projects/b": 2}))
        self.assertEqual(code, 2, out)

    def test_in_watch_mode_one_loop_exiting_stops_the_others(self):
        started = time.monotonic()
        code, out = self.start(FACTORY_MODE="watch", FACTORY_PROJECTS=self.projects,
                               STANDIN_LOOP_CODES=json.dumps({"projects/a": 3}),
                               STANDIN_LOOP_WAIT=json.dumps({"projects/b": 60}))
        self.assertLess(time.monotonic() - started, 30, "b was stopped, not waited out")
        self.assertEqual(code, 3, out)
        stops = [call["args"] for call in self.lines(self.loop_log) if call["args"][:1] == ["stop"]]
        self.assertEqual(stops, [["stop", "--project", "projects/b"]])
        self.assertIn("projects/a", [line for line in out.splitlines() if line.startswith("factory:")][0])

    def test_loops_ending_at_their_time_say_nothing_about_stopping_the_others(self):
        # Found in T017: with FACTORY_FOR, the first loop to reach its time isn't news, and the others reach it too.
        code, out = self.start(FACTORY_MODE="watch", FACTORY_FOR="1m", FACTORY_PROJECTS=self.projects,
                               STANDIN_LOOP_WAIT=json.dumps({"projects/b": 1}))
        self.assertEqual(code, 0, out)
        self.assertNotIn("so the others stop", out)
        self.assertEqual(out.strip().splitlines()[-1],
                         "factory: watch mode: projects/a exited 0, projects/b exited 0; exit 0")

    def test_a_loop_failing_before_its_time_still_stops_the_others_and_says_so(self):
        code, out = self.start(FACTORY_MODE="watch", FACTORY_FOR="1m", FACTORY_PROJECTS=self.projects,
                               STANDIN_LOOP_CODES=json.dumps({"projects/a": 1}),
                               STANDIN_LOOP_WAIT=json.dumps({"projects/b": 60}))
        self.assertEqual(code, 1, out)
        self.assertIn("factory: projects/a's loop exited 1, so the others stop at their next step", out)

    def test_in_watch_mode_a_loop_ending_by_itself_is_an_error_unless_it_had_a_time(self):
        code, out = self.start(FACTORY_MODE="watch", FACTORY_PROJECTS=self.projects)
        self.assertEqual(code, 1, out)
        shutil.rmtree(self.home)
        code, out = self.start(FACTORY_MODE="watch", FACTORY_FOR="1m", FACTORY_PROJECTS=self.projects)
        self.assertEqual(code, 0, out)

    def test_the_loop_keeps_the_hosts_sign_ins_from_its_agents(self):
        # The loop's own part of SEC-002, as the container's environment reaches it. What an agent's shell can
        # still read inside the container is a finding in the spec's TASKS.md, not covered here.
        sys.path.insert(0, str(ROOT / "scripts"))
        try:
            import loop
        finally:
            sys.path.pop(0)
        agents = loop.env_for_agents(self.env(AZURE_CLIENT_SECRET="made-up"))
        self.assertNotIn("GH_TOKEN", agents)
        self.assertNotIn("AZURE_CLIENT_SECRET", agents)
        self.assertIn("ANTHROPIC_API_KEY", agents)



class TheStop(Harness):
    """T006, REQ-008: docker stop sends SIGTERM, and every loop is asked to end at its next step."""

    def test_sigterm_asks_every_loop_to_stop_and_waits_for_them(self):
        for name in ("a", "b"):
            self.add_repo("https://github.com/acme/{}.git".format(name))
        env = self.env(FACTORY_MODE="watch", FACTORY_PROJECTS="a=https://github.com/acme/a.git "
                       "b=https://github.com/acme/b.git", STANDIN_LOOP_WAIT=json.dumps({"projects/a": 60,
                                                                                       "projects/b": 60}))
        process = subprocess.Popen([sys.executable, str(START)], env=env, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True)
        self.addCleanup(lambda: process.poll() is None and process.kill())
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and len(self.lines(self.loop_log)) < 2:
            time.sleep(0.1)
        self.assertEqual(len(self.lines(self.loop_log)), 2, "both loops started")
        started = time.monotonic()
        process.send_signal(signal.SIGTERM)
        out, _ = process.communicate(timeout=30)
        self.assertLess(time.monotonic() - started, 20)
        self.assertEqual(process.returncode, 0, out)
        stops = sorted(call["args"] for call in self.lines(self.loop_log) if call["args"][:1] == ["stop"])
        self.assertEqual(stops, [["stop", "--project", "projects/a"], ["stop", "--project", "projects/b"]])
        self.assertEqual(out.count("loop ended"), 2, out)



class TheLastLine(Harness):
    """T007, OBS-002: the last line names the mode, the issue, each loop's exit code and the container's."""

    def last(self, **values):
        code, out = self.start(**values)
        return code, [line for line in out.splitlines() if line.strip()][-1]

    def test_issue_mode(self):
        code, line = self.last(FACTORY_MODE="issue", FACTORY_ISSUE="12", STANDIN_LOOP_EXIT="2")
        self.assertEqual(line, "factory: issue mode, issue #12: factory exited 2; exit 2")

    def test_several_loops(self):
        for name in ("a", "b"):
            self.add_repo("https://github.com/acme/{}.git".format(name))
        code, line = self.last(FACTORY_MODE="once", FACTORY_PROJECTS="a=https://github.com/acme/a.git "
                               "b=https://github.com/acme/b.git", STANDIN_LOOP_CODES=json.dumps({"projects/b": 1}))
        self.assertEqual(line, "factory: once mode: projects/a exited 0, projects/b exited 1; exit 1")


# Names a sign-in goes by. None may be an ARG or an ENV in the image, where `docker history` would show it (SEC-001).
SIGN_IN_NAMES = ("GH_TOKEN", "GITHUB_TOKEN", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN",
                 "OPENAI_API_KEY", "CODEX_API_KEY", "AZURE_CLIENT_SECRET")
# What the image has to carry, each as the text that installs it at a pinned version.
TOOLS = {
    "git": r"apt-get install[^&]*\bgit\b",
    "python": r"^FROM python:3\.\d+",
    "ps": r"apt-get install[^&]*\bprocps\b",
    "node": r"node-v\$\{NODE_VERSION\}-linux-",
    "gh": r"gh_\$\{GH_VERSION\}_linux_",
    "az": r"azure-cli=\$\{AZ_VERSION\}",
    "claude": r"@anthropic-ai/claude-code@\$\{CLAUDE_VERSION\}",
    "codex": r"@openai/codex@\$\{CODEX_VERSION\}",
}


def instructions(dockerfile):
    """The Dockerfile's instructions, each with its continuation lines joined and its comments left out."""
    out, current = [], ""
    for line in dockerfile.splitlines():
        if not current and (not line.strip() or line.lstrip().startswith("#")):
            continue
        current += line.rstrip().rstrip("\\") + " " if line.rstrip().endswith("\\") else line.strip()
        if not line.rstrip().endswith("\\"):
            out.append(current.strip())
            current = ""
    return out


def image_problems(dockerfile):
    """What's wrong with the image's Dockerfile, one line each: nothing for a sound one."""
    import re
    steps = instructions(dockerfile)
    problems = []
    froms = [step for step in steps if step.upper().startswith("FROM ")]
    if not froms or not all(re.match(r"FROM [^\s:@]+:[^\s@]+@sha256:[0-9a-f]{64}(\s|$)", step) for step in froms):
        problems.append("the base image isn't pinned by tag and digest")
    args = {m.group(1): m.group(2) for step in steps for m in [re.match(r"ARG (\w+)(?:=(\S*))?", step)] if m}
    for step in steps:
        if not step.startswith("RUN "):
            continue
        if re.search(r"\b(curl|wget)\s[^&;|]*https?://", step) and "sha256sum -c" not in step and not (
                "--with-colons" in step and "${MICROSOFT_FINGERPRINT}" in step):
            problems.append("a download isn't checked: " + step[:60])
    for name, pattern in TOOLS.items():
        if not re.search(pattern, dockerfile, re.M):
            problems.append("no pinned " + name)
    for name in ("NODE_VERSION", "GH_VERSION", "AZ_VERSION", "CLAUDE_VERSION", "CODEX_VERSION"):
        if not re.fullmatch(r"[0-9][0-9A-Za-z.~+-]*", args.get(name) or ""):
            problems.append(name + " isn't pinned to a version")
    if not re.fullmatch(r"[0-9A-F]{40}", args.get("MICROSOFT_FINGERPRINT") or ""):
        problems.append("Microsoft's key fingerprint isn't pinned")
    for name in ("NODE_SHA256_AMD64", "NODE_SHA256_ARM64", "GH_SHA256_AMD64", "GH_SHA256_ARM64"):
        if not re.fullmatch(r"[0-9a-f]{64}", args.get(name) or ""):
            problems.append(name + " isn't a SHA-256")
    users = [step.split(None, 1)[1].strip() for step in steps if step.startswith("USER ")]
    if not users or users[-1].split(":")[0] in ("root", "0"):
        problems.append("it runs as root")
    elif users[-1] != "factory":
        problems.append("it runs as " + users[-1] + ", not factory")
    copies = [step for step in steps if step.startswith("COPY ")]
    if not any("git-credential-azure" in step and "/opt/container/" in step for step in copies):
        problems.append("git-credential-azure isn't beside start.py")
    entry = [step for step in steps if step.startswith("ENTRYPOINT ")]
    if not entry or "container/start.py" not in entry[-1]:
        problems.append("container/start.py isn't the entry point")
    for step in steps:
        m = re.match(r"(ARG|ENV) (.*)", step)
        if not m:
            continue
        names = re.findall(r"(?:^|\s)(\w+)(?==|\s|$)", m.group(2)) if m.group(1) == "ENV" else [
            m.group(2).split("=")[0].strip()]
        for name in names:
            if name in SIGN_IN_NAMES or re.search(r"(TOKEN|SECRET|PASSWORD)$", name):
                problems.append("{} {} is named like a sign-in".format(m.group(1), name))
    return problems


class TheImage(unittest.TestCase):
    """T008, REQ-006, SEC-001, SEC-003, AC-005: the image is pinned, checked, non-root and carries no sign-in."""

    def setUp(self):
        self.text = (FOLDER / "Dockerfile").read_text(encoding="utf-8")

    def test_the_image_has_no_problems(self):
        self.assertEqual(image_problems(self.text), [])

    def swap(self, old, new):
        self.assertIn(old, self.text)
        return image_problems(self.text.replace(old, new, 1))

    def test_an_unpinned_base_is_caught(self):
        base = [line for line in self.text.splitlines() if line.startswith("FROM ")][0]
        self.assertIn("the base image isn't pinned by tag and digest", self.swap(base, base.split("@")[0]))

    def test_an_unchecked_download_is_caught(self):
        self.assertTrue(any(p.startswith("a download isn't checked") for p in self.swap("sha256sum -c", "true")))

    def test_an_unchecked_key_is_caught(self):
        self.assertTrue(any(p.startswith("a download isn't checked") for p in self.swap("--with-colons", "")))

    def test_a_missing_tool_is_caught(self):
        self.assertIn("no pinned codex", self.swap("@openai/codex@${CODEX_VERSION}", "@openai/codex"))
        self.assertIn("no pinned az", self.swap("azure-cli=${AZ_VERSION}", "azure-cli"))

    def test_an_unpinned_version_is_caught(self):
        line = [line for line in self.text.splitlines() if line.startswith("ARG CLAUDE_VERSION=")][0]
        self.assertIn("CLAUDE_VERSION isn't pinned to a version", self.swap(line, "ARG CLAUDE_VERSION=latest"))

    def test_root_is_caught(self):
        self.assertIn("it runs as root", self.swap("USER factory", "USER root"))
        self.assertIn("it runs as root", self.swap("USER factory", ""))

    def test_a_sign_in_arg_or_env_is_caught(self):
        self.assertIn("ARG ANTHROPIC_API_KEY is named like a sign-in",
                      self.swap("ARG CLAUDE_VERSION=", "ARG ANTHROPIC_API_KEY\nARG CLAUDE_VERSION="))
        self.assertIn("ENV GH_TOKEN is named like a sign-in",
                      self.swap("USER factory", "ENV GH_TOKEN=x\nUSER factory"))

    def test_a_missing_azure_helper_is_caught(self):
        self.assertIn("git-credential-azure isn't beside start.py", self.swap(" git-credential-azure", ""))

    def test_another_entry_point_is_caught(self):
        entry = [line for line in self.text.splitlines() if line.startswith("ENTRYPOINT ")][0]
        self.assertIn("container/start.py isn't the entry point",
                      self.swap(entry, entry.replace("container/start.py", "scripts/loop.py")))


class TheAzureSignIn(Harness):
    """T010, SEC-006, REQ-005, US-006: a service principal signs in to az before any clone, and git gets the
    Azure helper for Azure Repos alone."""

    AZURE = {"AZURE_CLIENT_ID": "11111111-1111-1111-1111-111111111111",
             "AZURE_TENANT_ID": "22222222-2222-2222-2222-222222222222", "AZURE_CLIENT_SECRET": "made-up-secret"}

    def logins(self):
        return [call for call in self.lines(self.az_log) if call["args"][:1] == ["login"]]

    def helpers(self):
        """Each credential helper git was given for a clone, as {key: value}."""
        clone = [call for call in self.lines(self.git_log) if call["args"][:1] == ["clone"]][0]
        return {key: value for key, value in clone["config"] if key.endswith(".helper")}

    def test_a_secret_signs_in_before_any_clone(self):
        code, out = self.start(**self.AZURE)
        self.assertEqual(code, 0, out)
        [login] = self.logins()
        args = login["args"]
        self.assertIn("--service-principal", args)
        self.assertEqual(args[args.index("--username") + 1], self.AZURE["AZURE_CLIENT_ID"])
        self.assertEqual(args[args.index("--tenant") + 1], self.AZURE["AZURE_TENANT_ID"])
        self.assertEqual(args[args.index("--password") + 1], "made-up-secret")
        self.assertIn("--allow-no-subscriptions", args, "a principal for Azure DevOps alone has no subscription")

    def test_a_certificate_signs_in_with_it(self):
        values = dict(self.AZURE, AZURE_CLIENT_SECRET=None, AZURE_CLIENT_CERTIFICATE_PATH="/run/secrets/sp.pem")
        code, out = self.start(**values)
        self.assertEqual(code, 0, out)
        args = self.logins()[0]["args"]
        self.assertEqual(args[args.index("--certificate") + 1], "/run/secrets/sp.pem")
        self.assertNotIn("--password", args)

    def test_az_keeps_its_sign_in_inside_the_container(self):
        self.start(**self.AZURE)
        folder = Path(self.logins()[0]["config_dir"])
        self.assertEqual(folder, self.tmp / "home" / ".azure")
        for mount in (self.state, self.config, self.home):
            self.assertNotIn(mount, [folder] + list(folder.parents))

    def test_a_failed_sign_in_is_one_line_and_clones_nothing(self):
        code, out = self.start(STANDIN_AZ_EXIT="1", **self.AZURE)
        self.assertEqual(code, 1)
        self.assertEqual(out.strip().splitlines(), ["factory: couldn't sign in to Azure as the service principal in "
                                                    "AZURE_CLIENT_ID (az exited 1)"])
        self.assertNotIn("AADSTS", out)
        self.assertEqual([c for c in self.lines(self.git_log) if c["args"][:1] == ["clone"]], [])

    def test_a_missing_tenant_or_secret_is_refused_before_az(self):
        for missing in ("AZURE_TENANT_ID", "AZURE_CLIENT_SECRET"):
            code, out = self.start(**dict(self.AZURE, **{missing: None}))
            self.assertEqual(code, 1, missing)
            self.assertEqual(out.strip(), "factory: AZURE_CLIENT_ID needs AZURE_TENANT_ID, and AZURE_CLIENT_SECRET or "
                                          "AZURE_CLIENT_CERTIFICATE_PATH", missing)
        self.assertEqual(self.logins(), [])

    def test_git_gets_the_azure_helper_for_azure_repos_alone(self):
        self.start(**self.AZURE)
        helpers = self.helpers()
        for key in ("credential.https://dev.azure.com.helper", "credential.https://*.visualstudio.com.helper"):
            self.assertIn(key, helpers)
            self.assertIn("git-credential-azure", helpers[key])
        self.assertNotIn("git-credential-azure", helpers.get("credential.helper", ""))
        self.assertNotIn("git-credential-azure", helpers["credential.https://github.com.helper"])

    def test_the_secret_doesnt_reach_the_loops(self):
        self.start(**self.AZURE)
        self.assertFalse(any(call["azure_secret"] for call in self.lines(self.loop_log)))

    def test_without_a_client_id_az_isnt_called(self):
        code, out = self.start()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.lines(self.az_log), [])
        self.assertFalse(any("git-credential-azure" in value for value in self.helpers().values()))


# Every sign-in the compose file passes in, each by name alone, so its value comes from the shell that starts it.
COMPOSE_SIGN_INS = ("GH_TOKEN", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN",
                    "OPENAI_API_KEY", "CODEX_API_KEY", "AZURE_CLIENT_ID", "AZURE_TENANT_ID", "AZURE_CLIENT_SECRET",
                    "AZURE_CLIENT_CERTIFICATE_PATH")
# The longest a stop can wait: the loop checks for one before each round, and a round can hold a step-back, the
# build, the tests and the review, each up to its 30-minute limit (agent_timeout and test_timeout in DEFAULTS).
LONGEST_ROUND = 4 * 1800


def seconds(duration):
    """A compose duration such as 35m or 1h30m in seconds, or None."""
    import re
    parts = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", duration.strip().strip("\"'"))
    if not parts or not any(parts.groups()):
        return None
    hours, minutes, secs = (int(part or 0) for part in parts.groups())
    return hours * 3600 + minutes * 60 + secs


def compose_problems(text):
    """What's wrong with the compose file, one line each: nothing for a sound one."""
    import re
    problems = []
    if not re.search(r"^services:\n(?:  .*\n|\n)*?  factory:\n", text, re.M):
        problems.append("no factory service")
    if not re.search(r"^\s+- FACTORY_MODE=\$\{FACTORY_MODE:-watch\}\s*$", text, re.M):
        problems.append("it doesn't start in watch mode")
    state = re.search(r"^\s+- ([A-Za-z0-9_-]+):/state\s*$", text, re.M)
    if not state or not re.search(r"^volumes:\n(?:  .*\n)*?  {}:".format(re.escape(state.group(1))), text, re.M):
        problems.append("no named volume at /state")
    if not re.search(r"^\s+- \S+:/config:ro\s*$", text, re.M):
        problems.append("/config isn't mounted read-only")
    grace = re.search(r"^\s+stop_grace_period:\s*(\S+)\s*$", text, re.M)
    if not grace or (seconds(grace.group(1)) or 0) < LONGEST_ROUND:
        problems.append("stop_grace_period isn't long enough for a round")
    for name in COMPOSE_SIGN_INS:
        if not re.search(r"^\s+- {}\s*$".format(name), text, re.M):
            problems.append(name + " isn't passed in by name")
        if re.search(r"\b{}\s*[:=]\s*\S".format(name), text):
            problems.append(name + " is given a value")
    return problems


class TheCompose(unittest.TestCase):
    """T012, REQ-008, REQ-009, SEC-001: watch mode, the loop's records on a volume, /config read-only, time for
    a round to finish, and the sign-ins by name alone."""

    def setUp(self):
        self.text = (FOLDER / "compose.yaml").read_text(encoding="utf-8")

    def swap(self, old, new):
        self.assertIn(old, self.text)
        return compose_problems(self.text.replace(old, new, 1))

    def test_the_compose_file_has_no_problems(self):
        self.assertEqual(compose_problems(self.text), [])

    def test_a_value_is_caught(self):
        self.assertIn("GH_TOKEN is given a value", self.swap("- GH_TOKEN\n", "- GH_TOKEN=x\n"))
        self.assertIn("OPENAI_API_KEY is given a value",
                      self.swap("- OPENAI_API_KEY\n", "- OPENAI_API_KEY\n      OPENAI_API_KEY: x\n"))

    def test_a_missing_sign_in_is_caught(self):
        self.assertIn("AZURE_CLIENT_SECRET isn't passed in by name", self.swap("- AZURE_CLIENT_SECRET\n", ""))

    def test_a_missing_volume_is_caught(self):
        line = [line for line in self.text.splitlines() if line.rstrip().endswith(":/state")][0]
        self.assertIn("no named volume at /state", self.swap(line + "\n", ""))
        self.assertIn("no named volume at /state", self.swap(line, line.replace(line.split("- ")[1].split(":")[0],
                                                                                "./state")))

    def test_a_writable_config_is_caught(self):
        self.assertIn("/config isn't mounted read-only", self.swap(":/config:ro", ":/config"))

    def test_the_default_grace_period_is_caught(self):
        line = [line for line in self.text.splitlines() if "stop_grace_period:" in line][0]
        self.assertIn("stop_grace_period isn't long enough for a round", self.swap(line + "\n", ""))
        self.assertIn("stop_grace_period isn't long enough for a round",
                      self.swap(line, line.split(":")[0] + ": 10s"))

    def test_the_default_config_folder_is_kept_out_of_git(self):
        self.assertIn("${FACTORY_CONFIG_DIR:-./config}:/config:ro", self.text)
        # In a new repository holding only the tracked .gitignore, so a clone's own .git/info/exclude can't hide it.
        with tempfile.TemporaryDirectory() as tmp:
            git("init", "-q", cwd=tmp)
            shutil.copyfile(ROOT / ".gitignore", Path(tmp) / ".gitignore")
            for name in ("loop.json", "company/COMPANY.md"):
                done = subprocess.run([REAL_GIT, "check-ignore", "-q", "--no-index", "container/config/" + name],
                                      cwd=tmp, capture_output=True)
                self.assertEqual(done.returncode, 0, "git would track container/config/" + name)

    def test_another_mode_is_caught(self):
        self.assertIn("it doesn't start in watch mode", self.swap("FACTORY_MODE:-watch", "FACTORY_MODE:-once"))


# The README's sections, each with what it has to say (T013).
README_SECTIONS = {
    "## Build it": ["docker build -t sanvio-factory container"],
    "## Start it": ["FACTORY_MODE", "watch", "once", "issue", "docker logs", "own `/state` volume"],
    "## Stop it": ["docker compose down", "next round", "2 hours", "a new container"],
    "## Sign-ins": ["fine-grained", "SSO", "service principal", "Entra ID", "claude setup-token", "API key"],
    "## The loop's sandbox": ['"network_allow": null', "the container is the boundary"],
    "## What the container doesn't stop": ["read the sign-ins", "any address"],
    "## The agent's account": ["training", "Approved tools", "steering/data-and-tools.md"],
    "## What leaves the container": ["pull requests", "model", "/state"],
    "## Not yet tried": ["Codex", "Azure DevOps", "has worked real issues end to end"],
}


class TheReadme(unittest.TestCase):
    """T013, SEC-004 to SEC-007, PRIV-001, PRIV-002, US-001, US-002: the README says how to run it, how to sign
    it in, what it doesn't stop, and what leaves it."""

    def setUp(self):
        self.text = (FOLDER / "README.md").read_text(encoding="utf-8")

    def section(self, heading):
        import re
        start = self.text.find("\n" + heading + "\n")
        self.assertNotEqual(start, -1, "no section " + heading)
        rest = self.text[start + len(heading) + 2:]
        end = re.search(r"^## ", rest, re.M)
        return rest[:end.start()] if end else rest

    def test_each_section_says_what_it_has_to(self):
        for heading, needs in README_SECTIONS.items():
            body = self.section(heading)
            for need in needs:
                self.assertIn(need, body, "{} doesn't say {!r}".format(heading, need))

    def test_every_setting_and_sign_in_is_named(self):
        names = ("FACTORY_MODE", "FACTORY_REPO", "FACTORY_PROJECTS", "FACTORY_ISSUE", "FACTORY_ISSUE_PROJECT",
                 "FACTORY_FOR", "FACTORY_OWN_LOOP", "FACTORY_GIT_NAME", "FACTORY_GIT_EMAIL") + COMPOSE_SIGN_INS
        for name in names:
            self.assertIn("`{}`".format(name), self.text, name)

    def test_it_has_a_figure_with_alt_text(self):
        self.assertIn("```mermaid", self.text)
        self.assertIn("Alt text:", self.text)

    def test_no_em_dash(self):
        self.assertNotIn("\u2014", self.text)  # an em dash, written as its escape


def ci_job(workflow, name):
    """The text of the job whose `name:` is name in a workflow, up to the next job, or None."""
    import re
    jobs = re.split(r"^  (?=[a-z0-9_-]+:\s*$)", workflow, flags=re.M)
    found = [job for job in jobs if re.search(r"^    name: {}\s*$".format(re.escape(name)), job, re.M)]
    return found[0] if found else None


class TheCIJob(unittest.TestCase):
    """T014, REQ-006, AC-005: CI builds the image on Linux, checks an empty start exits 1, and runs these tests
    inside it, with a timeout and no secrets."""

    def setUp(self):
        self.job = ci_job((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"),
                          "container on linux")
        self.assertIsNotNone(self.job, "no 'container on linux' job in ci.yml")

    def test_it_builds_the_image(self):
        self.assertIn("docker build -t sanvio-factory container", self.job)

    def test_an_empty_start_must_exit_1(self):
        self.assertRegex(self.job, r"docker run --rm sanvio-factory\b(?! -)")
        self.assertRegex(self.job, r'"\$code" -ne 1')

    def test_the_tests_run_inside_it(self):
        self.assertRegex(self.job, r"--entrypoint python3 sanvio-factory -m unittest tests\.test_container\b")
        self.assertIn(":/src:ro", self.job, "the checkout is mounted read-only")

    def test_it_has_a_timeout_and_no_secrets(self):
        self.assertRegex(self.job, r"timeout-minutes: \d+")
        self.assertNotIn("secrets.", self.job)
        self.assertIn("persist-credentials: false", self.job)

    def test_the_job_finder_finds_only_that_job(self):
        workflow = ("jobs:\n  a:\n    name: other\n    steps: []\n  b:\n    name: container on linux\n"
                    "    steps: []\n")
        self.assertEqual(ci_job(workflow, "container on linux"), "b:\n    name: container on linux\n    steps: []\n")
        self.assertIsNone(ci_job(workflow, "container"))


HELPER = FOLDER / "git-credential-azure"


@unittest.skipIf(os.name == "nt", "the helper runs in the Linux container")
class TheAzureHelper(unittest.TestCase):
    """T009, SEC-006: the helper answers git for Azure Repos alone, with a token from az, and leaks nothing."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / "bin").mkdir()
        az = self.tmp / "bin" / "az"
        az.write_text("#!{}\n{}".format(sys.executable, AZ_STANDIN), encoding="utf-8")
        az.chmod(0o755)
        self.log = self.tmp / "az.jsonl"
        (self.tmp / "home").mkdir()

    def ask(self, request, action="get", **values):
        env = {"PATH": "{}{}{}".format(self.tmp / "bin", os.pathsep, os.environ.get("PATH", "")),
               "HOME": str(self.tmp / "home"), "STANDIN_AZ_LOG": str(self.log), "STANDIN_AZ_TOKEN": AZ_TOKEN}
        env.update(values)
        done = subprocess.run([sys.executable, str(HELPER), action], input=request, env=env, cwd=self.tmp / "home",
                              capture_output=True, text=True, timeout=30)
        return done.returncode, done.stdout, done.stderr

    def calls(self):
        return [json.loads(line)["args"] for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def test_dev_azure_com_gets_a_token(self):
        code, out, err = self.ask("protocol=https\nhost=dev.azure.com\npath=acme/app/_git/app\n\n")
        self.assertEqual((code, err), (0, ""))
        answer = dict(line.split("=", 1) for line in out.splitlines() if line)
        self.assertEqual(answer.get("password"), AZ_TOKEN)
        self.assertTrue(answer.get("username"))
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual(self.calls()[0][0], "account")
        self.assertIn("499b84ac-1321-427f-aa17-267ca6975798", self.calls()[0], "Azure DevOps' resource")

    def test_an_old_visualstudio_com_url_gets_a_token(self):
        code, out, err = self.ask("protocol=https\nhost=acme.visualstudio.com\n\n")
        self.assertIn("password=" + AZ_TOKEN, out.splitlines())

    def test_any_other_host_gets_nothing(self):
        for host in ("github.com", "dev.azure.com.evil.example", "evilvisualstudio.com", "visualstudio.com.example",
                     "dev.azure.com:8443", "a.b.visualstudio.com"):
            code, out, err = self.ask("protocol=https\nhost={}\n\n".format(host))
            self.assertEqual((code, out, err), (0, "", ""), host)
        self.assertEqual(self.calls(), [], "az isn't asked for another host")

    def test_plain_http_gets_nothing(self):
        self.assertEqual(self.ask("protocol=http\nhost=dev.azure.com\n\n"), (0, "", ""))
        self.assertEqual(self.calls(), [])

    def test_store_and_erase_do_nothing(self):
        for action in ("store", "erase"):
            request = "protocol=https\nhost=dev.azure.com\nusername=x\npassword=y\n\n"
            self.assertEqual(self.ask(request, action), (0, "", ""), action)
        self.assertEqual(self.calls(), [])

    def test_a_failed_az_is_quiet(self):
        code, out, err = self.ask("protocol=https\nhost=dev.azure.com\n\n", STANDIN_AZ_EXIT="1")
        self.assertEqual((code, out, err), (0, "", ""))

    def test_no_token_is_written_to_a_file(self):
        self.ask("protocol=https\nhost=dev.azure.com\n\n")
        for path in self.tmp.rglob("*"):
            if path.is_file():
                self.assertNotIn(AZ_TOKEN, path.read_text(encoding="utf-8", errors="replace"), path)


if __name__ == "__main__":
    unittest.main()
