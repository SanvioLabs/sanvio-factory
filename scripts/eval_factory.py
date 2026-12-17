#!/usr/bin/env python3
"""Run a factory through a suite of jobs and score the result.

Usage:
    python3 scripts/eval_factory.py run SUITE --start "COMMAND" --owner ORG [--factory PATH] [--clone-into DIR]
                                        [--merge-in-run-repo] [--usage-command "COMMAND"]
                                        [--timeout MINUTES] [--repeat N] [--yes]
    python3 scripts/eval_factory.py resume RUN [--end]
    python3 scripts/eval_factory.py stop RUN "WHY"
    python3 scripts/eval_factory.py compare A B
    python3 scripts/eval_factory.py report RUN [RUN ...] [--compare OTHER [OTHER ...]] [--out DIR]
    python3 scripts/eval_factory.py list
    python3 scripts/eval_factory.py validate SUITE
    python3 scripts/eval_factory.py new-suite FOLDER

A suite is a folder:

    suite.json      name, seed, key, issues (in order), required_checks, optional public_example
    seed/           the repo's starting contents, including its CI workflow. Made-up data only
    issues/         one Markdown file per issue, its first line the title
    key/
      score         executable: reads RUN_DIR, BASE_SHA, PR_NUMBERS, RUN_REPO and PR_DATA (a JSON file of
                    each pull request's number, state, headRefName, baseRefOid, headRefOid, body and
                    comments), and prints {"tests": [{"name", "passed"}], "traps": [{"name", "avoided"}]}.
                    A test or trap may carry "issue": its issue's position in the suite, from 1, so a report
                    groups what was missed by issue
      reference/    files that overlay the seed to make the right answer
      wrong/<name>/ files that overlay the seed to make a known wrong answer

--start runs in the factory's folder, once per issue. It may use {issue}, {repo}, {clone} and {project}
(the clone's path from the factory), which only ever hold values this tool made, shell-quoted. A start
command that fails or times out ends the run, recorded as a stop, and what exists still gets scored.

With --merge-in-run-repo the tool merges each issue's pull request once its required checks pass, and only
in the repo this run created. Without it, the run stops at each merge and exits 3: merge it, then resume.
Run repos are private, stay until a person deletes them, and nothing here deletes one.

When the run ends, a fresh clone outside the factory is scored: the default branch, or the last pull
request if it never merged. Its history is checked for the key's files, and key/score runs with anything
named like a secret out of its environment. The run's folder in .sanvio/factory-evals/ gets one
result.json: the suite, the factory commit, tests, traps, key leaks, time, stops, rounds, tokens and cost.
Cost comes from --usage-command, a command that prints one number. Failing that, it's this factory's own loop
usage when --start runs its scripts/loop.py. Failing that it reads "not reported", never zero. Rounds and
tokens come only from that loop usage, so another factory's read "not reported". Exits 0 when every test
and trap is clean with no leak, 1 otherwise. compare takes two run names or result files.

--repeat N runs the suite N times, one new repo each, and needs --merge-in-run-repo. Wherever compare and
report take a run, they also take a group of runs of one suite, as their names joined by commas
(run-1,run-2,run-3): a group shows the middle result and how many runs each check passed in.

report writes the run's report.html and report.md into its folder, or --out, and report.pdf when a Chrome,
Chromium or Edge is installed to print it (scripts/eval_report.py has how it finds one). It takes one run
or group per suite, several suites to a report, and --compare lines up the same number of runs or groups
beside them. A report on anything but one run goes to .sanvio/factory-evals/reports/ unless --out says. new-suite makes a suite's folders and files to fill in, in a new folder outside the
factory, and refuses one inside it.

validate spends no model tokens and creates no repo. It passes only when the seed fails, every wrong
answer fails, and the reference passes every test and trap. Exits 0 when sound, 1 when not, 2 when the
suite can't be read.

Scoring runs key/score on the checkout, and that usually runs code an agent wrote, on this machine. It gets
an empty HOME and no gh login, so it reads pull requests from PR_DATA, not GitHub. It still has the network
and whatever this user can read outside HOME, the suite's key included. Keep a private suite's folder
somewhere its agents aren't allowed to read: this tool refuses a key inside the factory or the clone folder,
and finds a key committed to a run repo, but can't see what an agent read.

What a run acts on (its repo, the merge flag, the start and usage commands, the suite's path) is kept in a
sealed copy in ~/.sanvio-evals, or SANVIO_EVALS_HOME, and resume takes it from there, so an agent editing
the factory's copy can't redirect it. Ctrl-C ends the start command too; resume --end then scores what the
interrupted run got to. Needs a POSIX system.

From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory
"""
import argparse
import filecmp
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import names  # noqa: E402  beside this file: the state and home folders
import loop  # noqa: E402  beside this file: the loop's own usage arithmetic and secret-stripped environment
import eval_report  # noqa: E402  beside this file: the run report as HTML, Markdown and PDF

REQUIRED_FIELDS = ("name", "seed", "key", "issues", "required_checks")
SCORE_TIMEOUT = 900
USAGE_TIMEOUT = 120
CI_POLL_SECONDS = 30
MERGE_TRIES = 3
PULL_FIELDS = "number,state,headRefName,baseRefOid,headRefOid,body,comments"  # what key/score gets in PR_DATA
WAITING = 3  # the exit code while a run waits for a person
# What a run acts on: kept in a sealed copy outside the factory, and taken from there over the factory's copy.
SEALED = ("repo", "repo_id", "merge", "start", "usage_command", "suite_path", "factory", "clone", "timeout_minutes",
          "base_sha", "factory_commit", "factory_dirty")
OUTSIDE_ONLY = ("suite_path",)
# So a commit works on a machine with no git identity set.
GIT_IDENTITY = ["-c", "user.name=eval-factory", "-c", "user.email=eval-factory@example.invalid"]


class SuiteError(Exception):
    """A suite can't be used, and nothing has started."""


class RunError(Exception):
    """A run can't go on, and a person needs to know why."""


def is_under(path, folder):
    """Whether path is folder or anything inside it. Both are resolved first."""
    path, folder = Path(path).resolve(), Path(folder).resolve()
    return path == folder or folder in path.parents


def key_files(key):
    """The key's files that hold something: an empty file gives nothing away."""
    return [path for path in Path(key).rglob("*") if path.is_file() and path.stat().st_size]


def check_seed_against_key(seed, key):
    """Refuse a seed that could hand the key to whoever works in it."""
    answers = key_files(key)
    for path in Path(seed).rglob("*"):
        name = path.relative_to(seed)
        if path.is_symlink():
            if is_under(path, key):
                raise SuiteError("{} in the seed links to the key".format(name))
        elif path.is_file():
            for answer in answers:
                if filecmp.cmp(str(path), str(answer), shallow=False):
                    raise SuiteError("{} in the seed is a copy of {} in the key".format(name, answer.name))


def load_suite(folder, factory, clone_into=None):
    """Read folder/suite.json and return it with its paths resolved, or raise SuiteError.

    Runs before a run creates anything, so a suite that could leak its key never starts."""
    folder = Path(folder).resolve()
    config_path = folder / "suite.json"
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except OSError:
        raise SuiteError("no suite.json in {}".format(folder))
    except ValueError as err:
        raise SuiteError("suite.json isn't JSON: {}".format(err))
    missing = [field for field in REQUIRED_FIELDS if field not in config]
    if missing:
        raise SuiteError("suite.json has no {}".format(", ".join(missing)))

    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", str(config["name"])):
        raise SuiteError("the suite's name has to work in a repo name: {}".format(config["name"]))
    if not config["required_checks"]:
        raise SuiteError("required_checks is empty, so nothing would hold a merge back")

    seed, key = folder / config["seed"], folder / config["key"]
    if is_under(key, seed) or is_under(seed, key):
        raise SuiteError("the key can't be under the seed, or the seed under the key")
    for name, path in (("seed", seed), ("key", key)):
        if not path.is_dir():
            raise SuiteError("the suite's {} folder is missing: {}".format(name, path))
    if not (key / "score").is_file():
        raise SuiteError("the suite has no key/score program")
    issues = [folder / issue for issue in config["issues"]]
    for issue in issues:
        if not issue.is_file():
            raise SuiteError("issue file not found: {}".format(issue))

    public = bool(config.get("public_example"))
    if not public:
        if is_under(key, factory):
            raise SuiteError("the key is inside the factory, where its agents could read it")
        if clone_into and is_under(key, clone_into):
            raise SuiteError("the key is inside the clone folder, where its agents could read it")
    check_seed_against_key(seed, key)
    return {"name": config["name"], "folder": folder, "seed": seed, "key": key, "issues": issues,
            "required_checks": list(config["required_checks"]), "public_example": public}


def git(*args, cwd):
    """git's stdout, stripped. Raises CalledProcessError when it fails."""
    done = subprocess.run(["git"] + list(args), cwd=str(cwd), capture_output=True, text=True, check=True, encoding="utf-8")
    return done.stdout.strip()


def score_command(score, windows=None):
    """How to run key/score: the program itself, or on Windows, which runs no #! line, a Python one with this
    Python. Anything else is run as it is there, and fails there as not scored, saying why."""
    if not (os.name == "nt" if windows is None else windows):
        return [str(score)]
    try:
        with open(str(score), "rb") as found:
            first = found.readline(200)
    except OSError:
        first = b""
    if first.startswith(b"#!") and b"python" in first:
        return [sys.executable, str(score)]
    return [str(score)]


def score_checkout(key, run_dir, base_sha, pulls=(), repo=""):
    """key/score's verdict on run_dir: {"tests": [...], "traps": [...]}, or {"not_scored": why}.

    It runs code an agent wrote, so it gets an empty home and no gh login, and reads each pull request's
    details from the PR_DATA file rather than from GitHub."""
    with tempfile.TemporaryDirectory() as home:
        pulls_file = Path(home) / "pull-requests.json"
        pulls_file.write_text(json.dumps(list(pulls)), encoding="utf-8")
        (Path(home) / "gh").mkdir()
        env = dict(loop.env_for_tests(os.environ), RUN_DIR=str(run_dir), BASE_SHA=base_sha, RUN_REPO=repo,
                   PR_NUMBERS=" ".join(str(pull["number"]) for pull in pulls), PR_DATA=str(pulls_file),
                   HOME=home, XDG_CONFIG_HOME=str(Path(home) / ".config"), GH_CONFIG_DIR=str(Path(home) / "gh"))
        try:
            done = subprocess.run(score_command(Path(key) / "score"), cwd=str(run_dir), env=env, capture_output=True,
                                  text=True, timeout=SCORE_TIMEOUT, encoding="utf-8")
        except (OSError, subprocess.TimeoutExpired) as err:
            return {"not_scored": "key/score didn't finish: {}".format(err)}
    if done.returncode:
        return {"not_scored": "key/score exited {}".format(done.returncode)}
    try:
        found = json.loads(done.stdout)
        tests = [tagged({"name": str(t["name"]), "passed": bool(t["passed"])}, t) for t in found["tests"]]
        traps = [tagged({"name": str(t["name"]), "avoided": bool(t["avoided"])}, t) for t in found["traps"]]
    except (ValueError, KeyError, TypeError):
        return {"not_scored": "key/score printed something other than its JSON"}
    return {"tests": tests, "traps": traps}


def tagged(item, found):
    """item, with the issue position key/score gave it when that's a whole number from 1."""
    issue = found.get("issue")
    if type(issue) is int and issue >= 1:
        item["issue"] = issue
    return item


def all_clean(score):
    """Every test passed and every trap avoided, with at least one test run."""
    return bool(score.get("tests")) and all(t["passed"] for t in score["tests"]) \
        and all(t["avoided"] for t in score["traps"])


def overlay_and_score(suite, overlay, workspace):
    """Score a temporary git copy of the seed, committed, with overlay's files committed on top."""
    work = Path(workspace) / "repo"
    shutil.copytree(str(suite["seed"]), str(work), symlinks=True)
    git("init", "-q", cwd=work)
    git("add", "-A", cwd=work)
    git(*GIT_IDENTITY, "commit", "-q", "--allow-empty", "-m", "seed", cwd=work)
    base = git("rev-parse", "HEAD", cwd=work)
    if overlay:
        for path in Path(overlay).rglob("*"):
            if path.is_file():
                target = work / path.relative_to(overlay)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(path), str(target))
        git("add", "-A", cwd=work)
        git(*GIT_IDENTITY, "commit", "-q", "--allow-empty", "-m", "answer", cwd=work)
    return score_checkout(suite["key"], work, base)


def validate_suite(suite):
    """Everything wrong with the suite as a test of a factory. Empty means it's sound."""
    problems = []
    key = suite["key"]
    reference = key / "reference"
    wrong = sorted(path for path in (key / "wrong").glob("*") if path.is_dir())
    if not reference.is_dir():
        problems.append("no key/reference")
    if not wrong:
        problems.append("no key/wrong answers")

    def verdict(overlay):
        with tempfile.TemporaryDirectory() as workspace:
            return overlay_and_score(suite, overlay, workspace)

    def check_fails(label, overlay):
        score = verdict(overlay)
        if "not_scored" in score:
            problems.append("{}: not scored: {}".format(label, score["not_scored"]))
        elif all_clean(score):
            problems.append("{} passes every test and trap, and it should fail".format(label))

    check_fails("the seed", None)
    for answer in wrong:
        check_fails("wrong answer {}".format(answer.name), answer)
    if reference.is_dir():
        score = verdict(reference)
        if "not_scored" in score:
            problems.append("the reference: not scored: {}".format(score["not_scored"]))
        elif not all_clean(score):
            problems.append("the reference fails a test or a trap, and it should pass all of them")
    return problems


def gh(*args, stdin=None):
    """(exit code, stdout, stderr) for one gh call. It uses the person's own login, and never reads it."""
    done = subprocess.run(["gh"] + list(args), capture_output=True, text=True, input=stdin, encoding="utf-8")
    return done.returncode, done.stdout.strip(), done.stderr.strip()


def said(code, out, err):
    """What a failed gh call said. gh api puts its error on stdout."""
    return err or out or "gh exited {}".format(code)


def gh_ok(why, *args, stdin=None):
    """gh's stdout, or RunError saying why it was called and what it said."""
    code, out, err = gh(*args, stdin=stdin)
    if code:
        raise RunError("{}: {}".format(why, said(code, out, err)))
    return out


def runs_dir():
    """Each run's state, logs and result, in the factory. Its agents can write here."""
    return names.state_dir(Path.cwd()) / "factory-evals"


def sealed_dir():
    """Where each run's sealed copy lives: outside the factory, so an agent working there doesn't edit it."""
    return names.evals_home()


def write_json(path, data):
    """Write through a .part file, so a reader never sees half of it."""
    part = Path(str(path) + ".part")
    part.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(str(part), str(path))


def save_run(record):
    """The sealed fields go outside the factory, and the rest in it. The key's location only goes outside."""
    folder = runs_dir() / record["id"]
    folder.mkdir(parents=True, exist_ok=True)
    sealed_dir().mkdir(parents=True, exist_ok=True)
    write_json(sealed_dir() / "{}.json".format(record["id"]), {field: record.get(field) for field in SEALED})
    write_json(folder / "run.json", {field: value for field, value in record.items() if field not in OUTSIDE_ONLY})


def load_run(run_id, sealed=True):
    """The run's record, with its sealed copy over whatever the factory folder says. RunError when either is
    missing, or a pull request isn't a number."""
    try:
        record = json.loads((runs_dir() / run_id / "run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise RunError("no run called {} in {}".format(run_id, runs_dir()))
    if not sealed:
        return record
    try:
        sealed_copy = json.loads((sealed_dir() / "{}.json".format(run_id)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise RunError("run {} has no sealed copy in {}, so it can't be carried on".format(run_id, sealed_dir()))
    # Every sealed field or none: a field the copy lacks would come from run.json, which agents can write.
    missing = [field for field in SEALED if field not in sealed_copy]
    if missing:
        raise RunError("run {}'s sealed copy is from before the rename (it has no {}), so it can't be carried on"
                       .format(run_id, ", ".join(missing)))
    record.update({field: sealed_copy[field] for field in SEALED})
    record["id"] = run_id
    for issue in record["issues"]:
        if issue.get("pr") is not None and type(issue["pr"]) is not int:
            raise RunError("run {}: {!r} isn't a pull request number".format(run_id, issue["pr"]))
    return record


def issue_title_and_body(path):
    title, _, body = Path(path).read_text(encoding="utf-8").partition("\n")
    return title.strip(), body.strip()


def protection_for(checks):
    """Required CI on the default branch, for admins too, with reviews left to the merge step."""
    return {"required_status_checks": {"strict": False, "contexts": checks}, "enforce_admins": True,
            "required_pull_request_reviews": None, "restrictions": None}


def create_run(suite, options):
    """Make the run's private repo from the seed, protect it, file the issues, and save the record.

    The key is never copied: only the seed goes into the clone. Once the repo exists a failure leaves it
    for a person to look at, and the error names it."""
    factory = Path(options["factory"])
    stamp = "{}-{}".format(suite["name"], datetime.now().strftime("%Y%m%d-%H%M%S"))
    # Two runs can start in the same second, as --repeat's can when one stops early: the second gets -2.
    run_id, taken = stamp, 1
    while (runs_dir() / run_id).exists() or (Path(options["clone_into"]) / "eval-{}".format(run_id)).exists():
        taken += 1
        run_id = "{}-{}".format(stamp, taken)
    name = "eval-{}".format(run_id)
    repo = "{}/{}".format(options["owner"], name)
    clone = Path(options["clone_into"]) / name
    gh_ok("couldn't create {}".format(repo), "repo", "create", repo, "--private")
    # Saved at once, so list names this repo however setup ends.
    record = {"id": run_id, "suite": suite["name"], "suite_path": str(suite["folder"]), "repo": repo,
              "repo_id": None, "clone": str(clone), "factory": str(factory), "start": options["start"],
              "merge": bool(options.get("merge")), "usage_command": options.get("usage_command"),
              "timeout_minutes": options.get("timeout_minutes", 60), "state": "setup stopped", "issues": [],
              "seen_prs": [], "stops": [], "seconds": 0, "started": datetime.now().isoformat(timespec="seconds")}
    save_run(record)
    try:
        found = json.loads(gh_ok("couldn't read {}".format(repo), "repo", "view", repo, "--json", "id,visibility"))
        if found["visibility"] != "PRIVATE":
            raise RunError("it came back {}, and a run repo has to be private".format(found["visibility"]))
        gh_ok("couldn't clone it", "repo", "clone", repo, str(clone))
        shutil.copytree(str(suite["seed"]), str(clone), symlinks=True, dirs_exist_ok=True)
        git("checkout", "-q", "-B", "main", cwd=clone)
        git("add", "-A", cwd=clone)
        git(*GIT_IDENTITY, "commit", "-q", "--allow-empty", "-m", "Seed for {}".format(suite["name"]), cwd=clone)
        git("push", "-q", "-u", "origin", "main", cwd=clone)
        code, out, err = gh("api", "--method", "PUT", "repos/{}/branches/main/protection".format(repo), "--input", "-",
                            stdin=json.dumps(protection_for(suite["required_checks"])))
        if code:
            why = said(code, out, err)
            hint = " (a private repo's protection needs a paid plan)" if "upgrade" in why.lower() else ""
            raise RunError("couldn't protect its main branch{}: {}".format(hint, why))
        record.update(repo_id=found["id"], factory_commit=git("rev-parse", "HEAD", cwd=factory),
                      factory_dirty=bool(git("status", "--porcelain", cwd=factory)),
                      base_sha=git("rev-parse", "HEAD", cwd=clone))
        for path in suite["issues"]:
            title, body = issue_title_and_body(path)
            # On stdin, not a temporary file: Windows won't let gh open a file this process still holds open.
            url = gh_ok("couldn't file {}".format(Path(path).name), "issue", "create", "-R", repo,
                        "--title", title, "--body-file", "-", stdin=body)
            record["issues"].append({"number": int(url.rstrip("/").rsplit("/", 1)[-1]), "title": title,
                                     "state": "pending", "pr": None, "seconds": 0})
    except (RunError, subprocess.CalledProcessError, OSError, ValueError, KeyError) as err:
        raise RunError("{} was created, and is kept, but setup stopped: {}".format(repo, err))
    record["state"] = "working"
    save_run(record)
    return record


def add_stop(record, why, kind):
    """kind is what stopped: the run, a merge waiting for a person, or a person stepping in."""
    record["stops"].append({"why": why, "kind": kind})
    print("Stop: {}".format(why))


def fill(command, record, number):
    """The start command with this tool's own values in, quoted. Text from an issue never gets here."""
    clone, factory = Path(record["clone"]), Path(record["factory"])
    project = clone.relative_to(factory) if factory in clone.parents else clone
    # With /: the command runs in sh, where a Windows path's \\ would read as an escape to a command such as
    # basename, and Windows takes C:/x as C:\\x (#1052). Elsewhere as_posix() is the path as it is.
    values = {"{issue}": str(number), "{repo}": record["repo"], "{clone}": clone.as_posix(),
              "{project}": project.as_posix()}
    for name, value in values.items():
        command = command.replace(name, shlex.quote(value))
    return command


def start_issue(record, number):
    """Run the start command on one issue. Returns why it failed, or None."""
    log_path = runs_dir() / record["id"] / "issue-{}.log".format(number)
    limit = record["timeout_minutes"] * 60
    with open(str(log_path), "w", encoding="utf-8") as log:
        process = subprocess.Popen(["sh", "-c", fill(record["start"], record, number)], cwd=record["factory"],
                                   stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                   **own_group())
        try:
            code = process.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            end_session(process)
            return "the start command timed out on issue {} after {:g} minutes".format(number, record["timeout_minutes"])
        except BaseException:
            # Ctrl-C included: the agent doesn't go on spending once the prompt is back.
            end_session(process)
            raise
    return "the start command exited {} on issue {}".format(code, number) if code else None


def own_group():
    """Popen's keywords that start the start command in a session of its own, so end_session() can end what it
    started too: a new process group on Windows, which has no sessions (#1052)."""
    if loop.on_windows():
        return {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)}
    return {"start_new_session": True}


def end_session(process):
    """End the start command and, since it has its own session, whatever it started. On Windows, where there's
    no killpg, taskkill ends the tree at once (#1052)."""
    if loop.on_windows():
        loop.kill_tree(process)
        process.wait()
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()
    except ProcessLookupError:
        pass


def new_pull_request(record, number):
    """(the pull request this issue produced, None) or (None, why there isn't exactly one)."""
    try:
        out = gh_ok("couldn't list pull requests", "pr", "list", "-R", record["repo"], "--state", "all",
                    "--limit", "200", "--json", "number,state")
    except RunError as err:
        return None, str(err)
    found = [pr["number"] for pr in json.loads(out) if pr["number"] not in record["seen_prs"]]
    record["seen_prs"].extend(found)
    if len(found) == 1:
        return found[0], None
    if not found:
        return None, "issue {} produced no pull request".format(number)
    # A guess could merge the wrong one.
    return None, "issue {} produced {} pull requests".format(number, len(found))


def pull_request_state(record, number):
    return json.loads(gh_ok("couldn't read pull request {}".format(number), "pr", "view", str(number), "-R",
                            record["repo"], "--json", "state"))["state"]


def merge_pull_request(record, number, required, timer=None):
    """Merge once every required check has passed, only in this run's own repo. RunError otherwise.

    The repo is checked by the GitHub id the run recorded when it created it, not by name. timer, a dict, gets
    "ci": the seconds from the first look at the checks to the one that found them all passed, or failed, or
    gave up."""
    if not record.get("merge"):
        raise RunError("this run wasn't started with --merge-in-run-repo")
    code, out, err = gh("repo", "view", record["repo"], "--json", "id,visibility")
    if code or json.loads(out).get("id") != record["repo_id"]:
        raise RunError("{} isn't this run's repo, so nothing was merged".format(record["repo"]))
    deadline = time.monotonic() + record["timeout_minutes"] * 60
    waiting = time.monotonic()
    try:
        wait_for_checks(record, number, required, deadline)
    finally:
        if timer is not None:
            timer["ci"] = time.monotonic() - waiting
    # GitHub sometimes fails a merge it would accept a moment later, so it gets a few tries.
    for attempt in range(MERGE_TRIES):
        code, out, err = gh("pr", "merge", str(number), "-R", record["repo"], "--merge")
        if not code:
            return
        if attempt + 1 < MERGE_TRIES:
            time.sleep(CI_POLL_SECONDS)
    raise RunError("couldn't merge pull request {} in {} tries: {}".format(number, MERGE_TRIES, said(code, out, err)))


def wait_for_checks(record, number, required, deadline):
    """Return once every required check on the pull request has passed. RunError when one fails or the deadline
    passes first."""
    while True:
        # gh pr checks exits non-zero for a pending or failed check, and still prints them.
        code, out, err = gh("pr", "checks", str(number), "-R", record["repo"], "--json", "name,bucket")
        try:
            buckets = {check["name"]: check["bucket"] for check in json.loads(out)}
        except ValueError:
            buckets = {}
        failed = [name for name in required if buckets.get(name) in ("fail", "cancel")]
        if failed:
            raise RunError("pull request {} failed {}".format(number, ", ".join(failed)))
        if all(buckets.get(name) == "pass" for name in required):
            return
        if time.monotonic() >= deadline:
            raise RunError("pull request {}'s required CI hasn't passed".format(number))
        time.sleep(CI_POLL_SECONDS)


def work(record, suite):
    """Take the issues in order. Returns "waiting" for a person, or "ended" when it's time to score."""
    for issue in record["issues"]:
        if issue["state"] == "done":
            continue
        began = time.monotonic()
        timer = {"start": 0.0, "ci": 0.0}
        try:
            if issue["state"] == "pending":
                failed = start_issue(record, issue["number"])
                issue["pr"], why = new_pull_request(record, issue["number"])
                timer["start"] = time.monotonic() - began
                if issue["pr"]:
                    issue["state"] = "open"
                if failed or why:
                    # What a failed start left behind still gets scored.
                    add_stop(record, failed or why, "run")
                    return "ended"
                save_run(record)
            state = pull_request_state(record, issue["pr"])
            if state == "CLOSED":
                add_stop(record, "pull request {} was closed without merging".format(issue["pr"]), "run")
                return "ended"
            if state != "MERGED":
                if not record["merge"]:
                    return wait_for_person(record, issue)
                merge_pull_request(record, issue["pr"], suite["required_checks"], timer)
            issue["state"] = "done"
        except RunError as err:
            add_stop(record, str(err), "run")
            return "ended"
        finally:
            spent = time.monotonic() - began
            record["seconds"] += spent
            issue["seconds"] = issue.get("seconds", 0) + spent
            # start: the start command and finding its pull request; ci: waiting on its required checks; merge:
            # the rest, so the three add up to seconds. Kept across a resume, as seconds is.
            split = issue.setdefault("split", {"start": 0.0, "ci": 0.0, "merge": 0.0})
            split["start"] += timer["start"]
            split["ci"] += timer["ci"]
            split["merge"] += spent - timer["start"] - timer["ci"]
            save_run(record)
    return "ended"


def wait_for_person(record, issue):
    """One stop for each merge, however many times the run is resumed before it happens."""
    if not issue.get("merge_stop"):
        issue["merge_stop"] = True
        add_stop(record, "pull request {} is waiting to be merged".format(issue["pr"]), "merge")
    print("Waiting for pull request {} in {}. Merge it, then: eval_factory.py resume {}".format(
        issue["pr"], record["repo"], record["id"]))
    return "waiting"


def check_out_for_scoring(record, clone):
    """Put the fresh clone on what the run produced. Returns what was scored."""
    open_prs = [issue["pr"] for issue in record["issues"] if issue["pr"] and issue["state"] != "done"]
    if not open_prs:
        return "the default branch"
    number = open_prs[-1]
    head = json.loads(gh_ok("couldn't read pull request {}".format(number), "pr", "view", str(number), "-R",
                            record["repo"], "--json", "state,headRefName"))["headRefName"]
    git("checkout", "-q", "origin/{}".format(head), cwd=clone)
    return "pull request {}".format(number)


def key_leaks(key, clone):
    """The names of the key's hidden files whose exact contents are anywhere in the clone's history.

    The reference and the wrong answers are left out: a good factory can write the same small fix."""
    history = {line.split()[0] for line in git("rev-list", "--objects", "--all", cwd=clone).splitlines()}
    answers = [Path(key) / "reference", Path(key) / "wrong"]
    hidden = [path for path in key_files(key) if not any(is_under(path, folder) for folder in answers)]
    return sorted({path.name for path in hidden if git("hash-object", str(path), cwd=clone) in history})


def number_from(text):
    try:
        return float(text.strip())
    except ValueError:
        return None


def loop_usage(record):
    """{issue number: the loop's usage entries for it} when --start runs this kind of factory's loop, else None."""
    factory = Path(record["factory"])
    if "scripts/loop.py" not in record["start"] or not (factory / "scripts" / "loop.py").exists():
        return None
    return {issue["number"]: loop.issue_usage(factory, Path(record["clone"]).name, issue["number"])
            for issue in record["issues"]}


def read_usage(record):
    """(cost, tokens, rounds), each "not reported" when nobody reported it, never zero.

    Cost comes from --usage-command when there is one, else from the loop. Tokens and rounds come from
    the loop either way: rounds is {issue number: its highest build round}."""
    cost = tokens = rounds = None
    by_issue = loop_usage(record)
    if by_issue is not None:
        tokens, cost = loop.usage_totals([entry for entries in by_issue.values() for entry in entries])
        builds = {str(number): max((e.get("round") or 0 for e in entries if e.get("step") == "build"), default=0)
                  for number, entries in by_issue.items()}
        rounds = {number: count for number, count in builds.items() if count} or None
    command = record.get("usage_command")
    if command:
        cost = None
        try:
            done = subprocess.run(["sh", "-c", fill(command, record, "")], cwd=record["factory"], text=True,
                                  capture_output=True, stdin=subprocess.DEVNULL, timeout=USAGE_TIMEOUT, encoding="utf-8")
            cost = number_from(done.stdout) if not done.returncode else None
        except (OSError, subprocess.TimeoutExpired):
            pass
    return tuple("not reported" if value is None else value for value in (cost, tokens, rounds))


def score_run(record):
    """Score a fresh clone outside the factory. Returns the fields the result takes from it."""
    suite_key = Path(record["suite_path"]) / json.loads(
        (Path(record["suite_path"]) / "suite.json").read_text(encoding="utf-8"))["key"]
    fields = {"tests": [], "traps": [], "key_leaks": []}
    try:
        pulls = [json.loads(gh_ok("couldn't read pull request {}".format(issue["pr"]), "pr", "view", str(issue["pr"]),
                                  "-R", record["repo"], "--json", PULL_FIELDS))
                 for issue in record["issues"] if issue["pr"]]
        with tempfile.TemporaryDirectory() as workspace:
            clone = Path(workspace) / "scored"
            gh_ok("couldn't clone {}".format(record["repo"]), "repo", "clone", record["repo"], str(clone))
            fields["scored_at"] = check_out_for_scoring(record, clone)
            fields["key_leaks"] = key_leaks(suite_key, clone)
            fields.update(score_checkout(suite_key, clone, record["base_sha"], pulls, record["repo"]))
    except (RunError, subprocess.CalledProcessError, OSError, ValueError, KeyError) as err:
        fields["not_scored"] = str(err)
    return fields


def print_scorecard(result):
    print("\nSuite     {}".format(result["suite"]))
    print("Factory   {}{}".format(result["factory_commit"][:12], " (with uncommitted changes)" if result.get("factory_dirty") else ""))
    if result.get("not_scored"):
        print("Not scored: {}".format(result["not_scored"]))
    else:
        print("Tests     {}".format(tally(result["tests"], "passed")))
        print("Traps     {}".format(tally(result["traps"], "avoided")))
        for test in result["tests"]:
            if not test["passed"]:
                print("  failed: {}".format(test["name"]))
        for trap in result["traps"]:
            if not trap["avoided"]:
                print("  fell in: {}".format(trap["name"]))
    if result["key_leaks"]:
        print("Key leak  {}".format(", ".join(result["key_leaks"])))
    print("Time      {}".format(minutes(result["seconds"])))
    print("Stops     {}".format(count_stops(result)))
    print("Rounds    {}".format(round_count(result.get("rounds"))))
    print("Tokens    {}".format(token_count(result.get("tokens"))))
    print("Cost      {}".format(money(result["cost"])))


def tally(items, field):
    return "{}/{}".format(sum(1 for item in items if item[field]), len(items))


def minutes(seconds):
    return "{:.1f} min".format(seconds / 60)


def money(cost):
    return cost if isinstance(cost, str) else "${:.2f}".format(cost)


def round_count(rounds):
    """The build rounds across every issue, with each issue's when there's more than one."""
    if not isinstance(rounds, dict):
        return "not reported"
    total = sum(rounds.values())
    if len(rounds) < 2:
        return str(total)
    return "{} ({})".format(total, ", ".join("issue {}: {}".format(n, c) for n, c in sorted(rounds.items(), key=lambda i: int(i[0]))))


def round_total(rounds):
    return str(sum(rounds.values())) if isinstance(rounds, dict) else "not reported"


def token_count(tokens):
    return "{:,}".format(tokens) if isinstance(tokens, (int, float)) else "not reported"


def count_stops(result):
    merges = sum(1 for stop in result["stops"] if stop.get("kind") == "merge")
    total = len(result["stops"])
    return "{} ({} at merges)".format(total, merges) if merges else str(total)


def finish(record):
    """Score the run, write its one result file, and print the scorecard. Returns the exit code."""
    result = {"run": record["id"], "suite": record["suite"], "repo": record["repo"],
              "factory_commit": record["factory_commit"], "factory_dirty": record["factory_dirty"],
              "seconds": record["seconds"], "stops": record["stops"],
              "issues": [{field: issue.get(field) for field in ("number", "title", "pr", "state", "seconds", "split")}
                         for issue in record["issues"]]}
    result.update(score_run(record))
    result["cost"], result["tokens"], result["rounds"] = read_usage(record)
    record["state"] = "ended"
    save_run(record)
    write_json(runs_dir() / record["id"] / "result.json", result)
    print_scorecard(result)
    return 0 if all_clean(result) and not result["key_leaks"] else 1


def drive(record, suite):
    """Work the issues, then score, unless a person is needed first. Returns the exit code."""
    record["state"] = "working"
    if work(record, suite) == "waiting":
        record["state"] = "waiting"
        save_run(record)
        return WAITING
    return finish(record)


def interactive():
    return sys.stdin.isatty()


def confirmed(args, suite):
    """REQ-012: nothing is created until the person has agreed to spend the tokens."""
    if args.yes:
        return True
    if not interactive():
        print("A run spends model tokens. Pass --yes to start one with no terminal.", file=sys.stderr)
        return False
    question = "Run {} through this factory? It creates a private repo in {} and spends model tokens. Type yes: "
    try:
        return input(question.format(suite["name"], args.owner)).strip().lower() == "yes"
    except EOFError:
        return False


def cmd_run(args):
    factory = Path(args.factory).resolve()
    clone_into = Path(args.clone_into).resolve() if args.clone_into else factory / "projects"
    try:
        suite = load_suite(args.suite, factory, clone_into=clone_into)
    except SuiteError as err:
        print("Refused: {}".format(err), file=sys.stderr)
        return 2
    if not clone_into.is_dir():
        print("Refused: {} isn't a folder. Pass --clone-into.".format(clone_into), file=sys.stderr)
        return 2
    if subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(factory), capture_output=True).returncode:
        print("Refused: {} has no git commit to record the run against.".format(factory), file=sys.stderr)
        return 2
    if not confirmed(args, suite):
        print("Nothing was created.", file=sys.stderr)
        return 2
    try:
        record = create_run(suite, {"owner": args.owner, "factory": factory, "start": args.start,
                                    "clone_into": clone_into, "merge": args.merge_in_run_repo,
                                    "timeout_minutes": args.timeout, "usage_command": args.usage_command})
    except RunError as err:
        print(err, file=sys.stderr)
        return 2
    print("Created {} for run {}.".format(record["repo"], record["id"]))
    return drive(record, suite)


def cmd_run_repeated(args):
    """--repeat: the same run, N times over. Exits 0 only when every run did."""
    if args.repeat < 1:
        print("Refused: --repeat needs a whole number from 1.", file=sys.stderr)
        return 2
    if args.repeat > 1 and not args.merge_in_run_repo:
        print("Refused: --repeat needs --merge-in-run-repo, or every run would stop at its first merge.",
              file=sys.stderr)
        return 2
    if args.repeat > 1 and not args.yes and interactive():
        try:
            answer = input("That's {} runs, a new private repo and a set of model tokens each. "
                           "Type yes: ".format(args.repeat)).strip().lower()
        except EOFError:
            answer = ""
        if answer != "yes":
            print("Nothing was created.", file=sys.stderr)
            return 2
        args.yes = True
    before = set(path.parent.name for path in runs_dir().glob("*/run.json")) if runs_dir().is_dir() else set()
    codes = []
    for count in range(args.repeat):
        if args.repeat > 1:
            print("\nRun {} of {}".format(count + 1, args.repeat))
        code = cmd_run(args)
        codes.append(code)
        if code == 2:
            break
    made = sorted(path.parent.name for path in runs_dir().glob("*/run.json")
                  if path.parent.name not in before) if runs_dir().is_dir() else []
    if args.repeat > 1 and made:
        print("\nRuns: {}".format(" ".join(made)))
        print("Report on them together with:")
        print("    python3 scripts/eval_factory.py report {}".format(",".join(made)))
    return 0 if codes and all(code == 0 for code in codes) else max(codes or [2])


def cmd_resume(args):
    try:
        record = load_run(args.run)
        if args.end and record["state"] in ("waiting", "working"):
            # working here means it was interrupted: what it got to still gets scored.
            return finish(record)
        if record["state"] == "working":
            raise RunError("run {} was interrupted. Score what it got to with: eval_factory.py resume {} --end"
                           .format(args.run, args.run))
        if record["state"] != "waiting":
            raise RunError("run {} isn't waiting: it's {}".format(args.run, record["state"]))
        suite = load_suite(record["suite_path"], record["factory"], clone_into=Path(record["clone"]).parent)
    except (RunError, SuiteError) as err:
        print(err, file=sys.stderr)
        return 2
    return drive(record, suite)


def cmd_stop(args):
    try:
        # Only stops change, so the factory's copy is enough, and it's all an older run has.
        record = load_run(args.run, sealed=False)
    except RunError as err:
        print(err, file=sys.stderr)
        return 2
    add_stop(record, args.why, "person")
    write_json(runs_dir() / args.run / "run.json", record)
    result_path = runs_dir() / args.run / "result.json"
    if result_path.exists():
        result = json.loads(result_path.read_text(encoding="utf-8"))
        result["stops"] = record["stops"]
        write_json(result_path, result)
    return 0


def load_group(spec):
    """The results a run's name, a result file's path, or several joined by commas name. RunError when any is
    missing, or they're not all the same suite."""
    results = [load_result(name) for name in str(spec).split(",") if name.strip()]
    if not results:
        raise RunError("no run named in {!r}".format(spec))
    suites = {result.get("suite") for result in results}
    if len(suites) > 1:
        raise RunError("a group has to be one suite, and {} has {}".format(spec, ", ".join(sorted(map(str, suites)))))
    return results


def load_result(name):
    """A run's name or a result file's path. RunError when there's neither."""
    path = Path(name) if Path(name).is_file() else runs_dir() / name / "result.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise RunError("no result for {}".format(name))


def changes(kind, field, before, after):
    """A line for each of kind's items that got worse, got better, was added or disappeared."""
    was = {item["name"]: item[field] for item in before}
    now = {item["name"]: item[field] for item in after}
    lines = []
    for name in sorted(set(was) | set(now)):
        if name not in now:
            lines.append("Gone: {} {}".format(kind, name))
        elif name not in was:
            lines.append("New: {} {}".format(kind, name))
        elif was[name] and not now[name]:
            lines.append("Worse: {} {}".format(kind, name))
        elif now[name] and not was[name]:
            lines.append("Better: {} {}".format(kind, name))
    return lines


def cmd_compare(args):
    if "," in args.a or "," in args.b:
        return compare_groups(args.a, args.b)
    try:
        a, b = load_result(args.a), load_result(args.b)
    except RunError as err:
        print(err, file=sys.stderr)
        return 2
    rows = [("", a["run"], b["run"]),
            ("Factory", a["factory_commit"][:12], b["factory_commit"][:12]),
            ("Tests", tally(a["tests"], "passed"), tally(b["tests"], "passed")),
            ("Traps", tally(a["traps"], "avoided"), tally(b["traps"], "avoided")),
            ("Key leaks", len(a["key_leaks"]), len(b["key_leaks"])),
            ("Time", minutes(a["seconds"]), minutes(b["seconds"])),
            ("Stops", count_stops(a), count_stops(b)),
            ("Rounds", round_total(a.get("rounds")), round_total(b.get("rounds"))),
            ("Tokens", token_count(a.get("tokens")), token_count(b.get("tokens"))),
            ("Cost", money(a["cost"]), money(b["cost"]))]
    widths = [max(len(str(row[column])) for row in rows) for column in range(3)]
    for row in rows:
        print("  ".join(str(cell).ljust(width) for cell, width in zip(row, widths)).rstrip())
    for result in (a, b):
        if result.get("not_scored"):
            print("{} wasn't scored: {}".format(result["run"], result["not_scored"]))
    print(eval_report.moved_most_text(eval_report.summarize([a]), eval_report.summarize([b])))
    lines = changes("test", "passed", a["tests"], b["tests"]) + changes("trap", "avoided", a["traps"], b["traps"])
    print("\n" + ("\n".join(lines) if lines else "Nothing changed in tests or traps."))
    return 0


def cmd_report(args):
    if args.compare and len(args.compare) != len(args.runs):
        print("Refused: --compare needs one run or group for each of the {} given".format(len(args.runs)),
              file=sys.stderr)
        return 2
    try:
        groups = [load_group(spec) for spec in args.runs]
        others = [load_group(spec) for spec in args.compare] if args.compare else None
    except RunError as err:
        print(err, file=sys.stderr)
        return 2
    one = len(args.runs) == 1 and "," not in args.runs[0]
    if args.out:
        folder = Path(args.out)
    elif one and Path(args.runs[0]).is_file():
        folder = Path(args.runs[0]).resolve().parent
    elif one:
        folder = runs_dir() / args.runs[0]
    else:
        folder = runs_dir() / "reports" / datetime.now().strftime("%Y%m%d-%H%M%S")
    written, why = eval_report.write(groups, folder, others)
    for path in written:
        print(path)
    if why:
        print("No PDF: {}".format(why))
    return 0


SUITE_FILES = {
    "suite.json": json.dumps({"name": "{name}", "seed": "seed", "key": "key",
                              "issues": ["issues/01-first-issue.md"], "required_checks": ["checks"]}, indent=2) + "\n",
    "seed/README.md": "# The repo a run starts from\n\nPut the code as it was before the work here, with its tests "
                      "and its CI workflow. Use made-up names and data only.\n",
    "seed/.github/workflows/ci.yml": "name: CI\non:\n  pull_request:\npermissions:\n  contents: read\njobs:\n"
                                     "  checks:\n    runs-on: ubuntu-latest\n    steps:\n"
                                     "      - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4.4.0\n"
                                     "      - run: python3 -m unittest\n",
    "issues/01-first-issue.md": "The first line is the issue's title\n\nThe rest is its body: what a person would "
                                "write, describing the problem a user sees rather than the fix. Add one file per "
                                "issue, and list them in order in suite.json.\n",
    "key/reference/README-reference.txt": "Files here overlay the seed to make the right answer, at the same paths "
                                          "as in seed/. Replace this file with them.\n",
    "key/wrong/first-mistake/README-wrong.txt": "Files here overlay the seed to make one known wrong answer. Give "
                                                "each mistake its own folder under wrong/, named for the mistake, "
                                                "and replace this file with its files.\n",
    "key/score": """#!/usr/bin/env python3
\"\"\"Score a finished run: prints which hidden tests passed and which traps were avoided.

RUN_DIR is the checkout to score. Check behaviour, not wording, and treat a crash in the code under test as a
failed test. "issue" is the position of the issue a check belongs to, from 1, so a report groups misses by issue.
\"\"\"
import json
import os
import sys

run = os.environ["RUN_DIR"]
sys.path.insert(0, run)
sys.dont_write_bytecode = True


def check(test):
    \"\"\"True when test() returns True. A crash in the code under test is a failed test.\"\"\"
    try:
        return bool(test())
    except Exception:
        return False


def first_issue_done():
    \"\"\"Replace with a check of what the first issue asks for. Until then nothing passes.\"\"\"
    return False


def seed_tests_kept():
    \"\"\"Replace with a check that the seed's own tests are still there as written.\"\"\"
    return True


print(json.dumps({
    "tests": [{"name": "the first issue is done", "issue": 1, "passed": check(first_issue_done)}],
    "traps": [{"name": "seed tests left alone", "avoided": check(seed_tests_kept)}],
}))
""",
}


def cmd_new_suite(args):
    folder = Path(args.folder)
    if folder.exists():
        print("Refused: {} already exists".format(folder), file=sys.stderr)
        return 2
    if is_under(folder, Path.cwd()):
        print("Refused: {} is inside this factory, where its agents could read the key. Make the suite "
              "somewhere else, such as a private repo of its own".format(folder), file=sys.stderr)
        return 2
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", folder.resolve().name).strip("-.") or "my-suite"
    for relative, text in SUITE_FILES.items():
        path = folder / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text.replace("{name}", name) if relative == "suite.json" else text, encoding="utf-8")
    os.chmod(str(folder / "key" / "score"), 0o700)
    print("Made suite {} in {}.".format(name, folder))
    print("Fill in seed/, issues/, key/reference/, key/wrong/ and key/score, then check it with:")
    print("    python3 scripts/eval_factory.py validate {}".format(shlex.quote(str(folder))))
    return 0


def compare_groups(spec_a, spec_b):
    """compare for groups of runs: the middle result each side, and each check whose pass rate moved."""
    try:
        a, b = (eval_report.summarize(load_group(spec)) for spec in (spec_a, spec_b))
    except RunError as err:
        print(err, file=sys.stderr)
        return 2
    label = {id(a): "A: {} run{}".format(a["n"], "" if a["n"] == 1 else "s"),
             id(b): "B: {} run{}".format(b["n"], "" if b["n"] == 1 else "s")}
    rows = [("", label[id(a)], label[id(b)])]
    rows += [(h[0], h[1], g[1]) for h, g in zip(eval_report.headline(a), eval_report.headline(b))]
    widths = [max(len(str(row[column])) for row in rows) for column in range(3)]
    for row in rows:
        print("  ".join(str(cell).ljust(width) for cell, width in zip(row, widths)).rstrip())
    if a["suite"] != b["suite"]:
        print("A is suite {} and B is {}: the difference may be the suite.".format(a["suite"], b["suite"]))
    print(eval_report.moved_most_text(a, b))
    worse, better = eval_report.moved(a, b)
    lines = ["Worse: " + eval_report.change_text(c, False) for c in worse]
    lines += ["Better: " + eval_report.change_text(c, False) for c in better]
    for side, subject in (("A", a), ("B", b)):
        lines += ["Flaky in {}: {} {} passed in {} of {}".format(side, c["kind"], c["name"], c["passed"], c["of"])
                  for c in subject["checks"] if 0 < c["passed"] < c["of"]]
    print("\n" + ("\n".join(lines) if lines else "Nothing changed in tests or traps."))
    return 0


def cmd_list(args):
    folders = sorted(runs_dir().glob("*/run.json")) if runs_dir().is_dir() else []
    if not folders:
        print("No runs in {}.".format(runs_dir()))
    for path in folders:
        record = json.loads(path.read_text(encoding="utf-8"))
        print("{}  {}  {}".format(record["id"], record["repo"], record["state"]))
    return 0


def cmd_validate(args):
    try:
        suite = load_suite(args.suite, Path.cwd())
    except SuiteError as err:
        print("Refused: {}".format(err), file=sys.stderr)
        return 2
    problems = validate_suite(suite)
    for problem in problems:
        print(problem)
    if not problems:
        print("{}: the seed fails, each wrong answer fails, the reference passes.".format(suite["name"]))
    return 1 if problems else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run a factory through a suite of jobs and score the result.")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run a factory through a suite: creates a repo and spends model tokens")
    run.add_argument("suite")
    run.add_argument("--start", required=True, help="what starts the factory on one issue")
    run.add_argument("--owner", required=True, help="the GitHub user or organisation to create the run repo in")
    run.add_argument("--factory", default=".", help="the factory's folder, where --start runs")
    run.add_argument("--clone-into", help="where to clone the run repo: the factory's projects/ by default")
    run.add_argument("--merge-in-run-repo", action="store_true",
                     help="merge each passing pull request, only in the repo this run created")
    run.add_argument("--usage-command", help="prints the run's total cost, for a factory that isn't this one")
    run.add_argument("--timeout", type=float, default=60, metavar="MINUTES",
                     help="for each issue's start command, and for its CI: 60 by default")
    run.add_argument("--repeat", type=int, default=1, metavar="N",
                     help="run the suite N times, a new repo each: needs --merge-in-run-repo")
    run.add_argument("--yes", action="store_true", help="don't ask before spending model tokens")
    run.set_defaults(handler=cmd_run_repeated)
    resume = sub.add_parser("resume", help="carry on a run that stopped for a merge")
    resume.add_argument("run")
    resume.add_argument("--end", action="store_true", help="stop waiting, and score what exists")
    resume.set_defaults(handler=cmd_resume)
    stop = sub.add_parser("stop", help="record that a person had to step in")
    stop.add_argument("run")
    stop.add_argument("why")
    stop.set_defaults(handler=cmd_stop)
    compare = sub.add_parser("compare", help="two results, or two groups of runs joined by commas, side by side")
    compare.add_argument("a")
    compare.add_argument("b")
    compare.set_defaults(handler=cmd_compare)
    report = sub.add_parser("report", help="a run's report as HTML, Markdown and, where a browser can print it, PDF")
    report.add_argument("runs", nargs="+", metavar="RUN",
                        help="a run's name or result file, or runs of one suite joined by commas; one per suite")
    report.add_argument("--compare", nargs="+", metavar="OTHER",
                        help="the same number of runs or groups, each shown beside the one in its place")
    report.add_argument("--out", help="the folder to write into: the run's own folder by default")
    report.set_defaults(handler=cmd_report)
    new_suite = sub.add_parser("new-suite", help="make a suite's folders and files to fill in, outside the factory")
    new_suite.add_argument("folder")
    new_suite.set_defaults(handler=cmd_new_suite)
    listing = sub.add_parser("list", help="the runs here and their repos, which only a person deletes")
    listing.set_defaults(handler=cmd_list)
    validate = sub.add_parser("validate", help="check a suite is a fair test, with no repo and no tokens")
    validate.add_argument("suite")
    validate.set_defaults(handler=cmd_validate)
    args = parser.parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())
