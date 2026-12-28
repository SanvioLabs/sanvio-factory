#!/usr/bin/env python3
"""A review receipt: a record on GitHub that review-pr finished on one commit, and the CI check that looks for it.

On the machine that reviews, in the checkout of the repo under review:
    python3 -I skills/review-pr/review_receipt.py start --base origin/main
    python3 -I skills/review-pr/review_receipt.py issue --report report.md          # shows what it would post
    python3 -I skills/review-pr/review_receipt.py issue --report report.md --yes    # posts it

In CI, as examples/ci/review-receipt.yml runs it:
    python3 -I .github/scripts/review_receipt.py check --repo owner/name --sha <the pull request's head>

The receipt is a commit status, CONTEXT, on the commit that was reviewed. GitHub keeps it against that commit, so a
later push isn't covered, and takes one only from someone who can write to the repo, whose login it keeps. A pull
request's description and comments are never read, so editing them makes no receipt.

issue refuses unless the review finished: start ran first, the commit is still checked out with no uncommitted
change, and the report names that commit, says it read every changed file and ends in a verdict. The verdict doesn't
matter: a review that found problems finished too. A receipt says a review ran, not that its findings were fixed. It
names the commit the changes were counted from, since the same commit can be a small change to one branch and a large
one to another.

check reports a neutral result when there's no receipt, and a failing one only with --require. An answer it can't
get from GitHub is "couldn't check", never a pass and never "no receipt".

Standard library only, so a project copies this one file. It needs git and gh, and a repo on github.com.
"""
import argparse
import json
import os
import re
import subprocess  # nosec B404
import sys
from pathlib import Path

CONTEXT = "review-pr/receipt"
CHECK_NAME = "review receipt"
SERVER = "https://github.com"
VERDICTS = ("ready", "ready with nits", "changes needed")
# The report's own words, which the skill's step 7 asks for. Each has to be a whole line.
REVIEWED = re.compile(r"Reviewed ([0-9a-f]{40}): (\d{1,6}) of (\d{1,6}) changed files\.?")
VERDICT = re.compile(r"Verdict: ({})\.?".format("|".join(VERDICTS)))
DESCRIPTION = "review-pr finished: {}, {} changed files read since {}"
RECEIPT = re.compile(DESCRIPTION.format("({})".format("|".join(VERDICTS)), r"(\d{1,6})", "([0-9a-f]{40})"))
REPO = re.compile(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}")
SHA = re.compile(r"[0-9a-f]{40}")
LOGIN = re.compile(r"[A-Za-z0-9_-]{1,100}(\[bot\])?")
RUN_IT = "Run review-pr on this commit and record it, or read the change with extra care."


class Refused(Exception):
    """No receipt, or no answer, and the one line that says why."""


def run(*command, stdin=None):
    """(exit code, stdout) of a command. Its stderr goes to ours, so gh's own reason shows."""
    try:
        done = subprocess.run(command, input=stdin, stdout=subprocess.PIPE, encoding="utf-8",  # nosec B603
                              errors="replace", timeout=60)
    except FileNotFoundError:
        raise Refused("{} isn't installed".format(command[0])) from None
    except subprocess.TimeoutExpired:
        raise Refused("{} didn't answer within a minute".format(command[0])) from None
    return done.returncode, done.stdout


def gh(*args, stdin=None):
    return run("gh", *args, stdin=stdin)


def git(*args):
    code, out = run("git", *args)
    if code != 0:
        raise Refused("git {} failed".format(args[0]))
    return out


def head():
    """The commit checked out here, or a refusal when a tracked file has changes no commit holds."""
    if git("status", "--porcelain", "--untracked-files=no").strip():
        raise Refused("there are uncommitted changes, and a receipt covers a commit: commit or stash them first")
    return git("rev-parse", "--verify", "HEAD^{commit}").strip()


def this_repo():
    """owner/name, as gh reads it for this checkout."""
    code, out = gh("repo", "view", "--json", "nameWithOwner,url")
    try:
        found = json.loads(out) if code == 0 else {}
        name, url = found["nameWithOwner"], found["url"]
    except (ValueError, KeyError, TypeError):
        raise Refused("gh can't tell which GitHub repo this checkout belongs to") from None
    if not REPO.fullmatch(str(name)) or not str(url).startswith(SERVER + "/"):
        raise Refused("this checkout's repo isn't on github.com")
    return name


def link(repo, sha):
    """The commit's own page: what a receipt links to, so it names its repo and commit itself."""
    return "{}/{}/commit/{}".format(SERVER, repo, sha)


def started_file():
    """Where start keeps what it saw: in this checkout's own git folder, so it's never committed."""
    return Path(git("rev-parse", "--git-path", "review-receipt.json").strip())


def start(base):
    """Remember the commit, the repo and how many files the review has to read."""
    sha = head()
    repo = this_repo()
    code, _ = run("git", "rev-parse", "--verify", "--quiet", "--end-of-options", base + "^{commit}")
    if code != 0:
        raise Refused("there's no {} here: fetch it, or name the branch this merges into with --base".format(base))
    since = git("merge-base", "--end-of-options", base, sha).strip()
    # Every file, wherever this runs from, and a submodule whatever the change's own .gitmodules says to ignore.
    files = [name for name in git("diff", "--name-only", "-z", "-M", "--no-relative", "--ignore-submodules=none",
                                  since, sha, "--").split("\0") if name]
    if not files:
        raise Refused("nothing changed between {} and this commit".format(base))
    started_file().write_text(json.dumps({"sha": sha, "repo": repo, "since": since, "files": len(files)}),
                              encoding="utf-8")
    print("Reviewing {} in {}. Changed files to read, since {}: {}.".format(sha, repo, since[:12], len(files)))
    for name in files:
        print("  " + json.dumps(name))
    return 0


def finished(report, sha, files):
    """The verdict of a report that finished on sha with every one of its files read. Anything else is refused."""
    lines = [line.strip() for line in report.splitlines() if line.strip()]
    verdict = VERDICT.fullmatch(lines[-1]) if lines else None
    if not verdict:
        raise Refused("the report doesn't end in a verdict, so the review didn't finish")
    said = [match for match in map(REVIEWED.fullmatch, lines) if match]
    if len(said) != 1:
        raise Refused("the report needs exactly one line that says 'Reviewed <commit>: <n> of <n> changed files.'")
    if said[0].group(1) != sha:
        raise Refused("the report is about another commit, {}".format(said[0].group(1)[:12]))
    read, of = int(said[0].group(2)), int(said[0].group(3))
    if of != files:
        raise Refused("the report counts {} changed files, and this commit changes {}".format(of, files))
    if read != of:
        raise Refused("the review read {} of {} changed files, so it isn't complete".format(read, of))
    return verdict.group(1)


def issue(report_path, yes):
    """Post the receipt with yes, else show it."""
    kept = started_file()
    try:
        began = json.loads(kept.read_text(encoding="utf-8"))
        sha, repo, since, files = began["sha"], began["repo"], began["since"], began["files"]
    except (OSError, ValueError, KeyError, TypeError):
        raise Refused("no review was started here: run start before the review") from None
    if head() != sha:
        raise Refused("the commit checked out moved during the review, from {}: review it again".format(str(sha)[:12]))
    now = this_repo()
    if now.lower() != str(repo).lower():
        raise Refused("the review started in {}, and this is {}".format(repo, now))
    try:
        report = Path(report_path).read_text(encoding="utf-8")
    except (OSError, ValueError):
        raise Refused("the report can't be read, so the review didn't finish") from None
    verdict = finished(report, sha, files)
    code, out = gh("api", "repos/{}/commits/{}".format(now, sha), "--jq", ".sha")
    if code != 0 or out.strip() != sha:
        raise Refused("{} doesn't have this commit yet: push the branch, then issue the receipt".format(now))
    description = DESCRIPTION.format(verdict, files, since)
    print("Commit status on {} in {}:\n  {}: {}".format(sha, now, CONTEXT, description))
    if not yes:
        print("Not posted. Run it again with --yes to post it.")
        return 0
    code, _ = gh("api", "--method", "POST", "repos/{}/statuses/{}".format(now, sha), "-f", "state=success",
                 "-f", "context=" + CONTEXT, "-f", "description=" + description,
                 "-f", "target_url=" + link(now, sha), "--silent")
    if code != 0:
        raise Refused("GitHub didn't take the receipt: posting one needs write access to {}".format(now))
    kept.unlink()
    print("Posted.")
    return 0


def newest_receipt(repo, sha):
    """(verdict, files read, the commit they were counted from, login) from the newest status under CONTEXT on this
    commit, or None when it doesn't read as a receipt for this repo and commit. Refused when GitHub can't say."""
    code, out = gh("api", "--paginate", "repos/{}/commits/{}/statuses?per_page=100".format(repo, sha), "--jq",
                   ".[] | {id, context, state, description, target_url, login: .creator.login} | @json")
    if code != 0:
        raise Refused("GitHub didn't answer for this commit's statuses")
    rows = []
    for line in out.splitlines():
        try:
            row = json.loads(line)
            if row["context"] == CONTEXT:
                rows.append((int(row["id"]), row))
        except (ValueError, KeyError, TypeError):
            raise Refused("GitHub's answer for this commit's statuses can't be read") from None
    if not rows:
        return None
    row = max(rows, key=lambda found: found[0])[1]
    said = RECEIPT.fullmatch(str(row.get("description")))
    if row.get("state") != "success" or not said or str(row.get("target_url")).lower() != link(repo, sha).lower():
        return None
    login = str(row.get("login"))
    return said.groups() + ("`{}`".format(login) if LOGIN.fullmatch(login) else "Someone GitHub doesn't name",)


def result(repo, sha, require):
    """(conclusion, title, summary) for the check run."""
    missing = "failure" if require else "neutral"
    try:
        found = newest_receipt(repo, sha)
    except Refused as why:
        return missing, "Couldn't check for a review receipt", "{}. This says nothing about the review.".format(why)
    if found is None:
        return (missing, "No review-pr receipt for this commit",
                "Commit {} has no receipt from review-pr. {}".format(sha, RUN_IT))
    verdict, files, since, login = found
    return ("success", "review-pr finished on this commit: {}".format(verdict),
            "{} recorded it. The verdict was **{}**. The review read {} changed files, counted from commit {}: if this "
            "pull request changes more than that, the rest wasn't in it. This says the review ran on commit {}, not "
            "that its findings were fixed.".format(login, verdict, files, since, sha))


def post_check(repo, sha, body):
    """Whether GitHub took the check run. Any already on the commit are changed, so an earlier answer doesn't stand
    beside a newer one. A new one is made when there's none, or when GitHub lets this token change none of them, and
    then the earlier answer does stay."""
    def send(method, path, fields):
        return gh("api", "--method", method, path, "--input", "-", "--silent", stdin=json.dumps(fields))[0] == 0

    named = "repos/{}/commits/{}/check-runs?check_name={}".format(repo, sha, CHECK_NAME.replace(" ", "%20"))
    code, out = gh("api", named, "--jq", ".check_runs[].id")
    there = [line for line in out.split() if line.isdigit()] if code == 0 else []
    changed = [send("PATCH", "repos/{}/check-runs/{}".format(repo, found), body) for found in there]
    return any(changed) or send("POST", "repos/{}/check-runs".format(repo), dict(body, head_sha=sha))


def check(repo, sha, require, environ):
    """Post the check run. Where the token can't, as on a pull request from a fork, the job itself has the answer."""
    if not REPO.fullmatch(repo) or not SHA.fullmatch(sha):
        raise Refused("--repo is owner/name and --sha is a full commit")
    conclusion, title, summary = result(repo, sha, require)
    try:
        posted = post_check(repo, sha, {"name": CHECK_NAME, "status": "completed", "conclusion": conclusion,
                                        "output": {"title": title, "summary": summary}})
    except Refused:
        posted = False
    print("{}: {}".format(conclusion, title))
    if environ.get("GITHUB_STEP_SUMMARY"):
        with open(environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            out.write("### {}\n\n{}\n".format(title, summary))
    if posted:
        return 0
    print("::notice::{}. The check couldn't be posted on the pull request, so it's only here.".format(title))
    return 1 if conclusion == "failure" else 0


def main(argv=None, environ=None):
    environ = os.environ if environ is None else environ
    parser = argparse.ArgumentParser(description="Record that review-pr finished on a commit, and check for it.",
                                     allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("start", allow_abbrev=False,
                              help="before the review: remember the commit and its changed files")
    one.add_argument("--base", required=True, help="what the branch merges into, such as origin/main")
    one = commands.add_parser("issue", allow_abbrev=False,
                              help="after the review: show the receipt, or post it with --yes")
    one.add_argument("--report", required=True, help="the finished report, as a file")
    one.add_argument("--yes", action="store_true", help="post it")
    one = commands.add_parser("check", allow_abbrev=False, help="in CI: report whether a commit has a receipt")
    one.add_argument("--repo", required=True)
    one.add_argument("--sha", required=True)
    one.add_argument("--require", action="store_true", help="fail, rather than stay neutral, without one")
    args = parser.parse_args(argv)
    try:
        if args.command == "start":
            return start(args.base)
        if args.command == "issue":
            return issue(args.report, args.yes)
        return check(args.repo, args.sha, args.require, environ)
    except Refused as why:
        print("No receipt: {}.".format(why) if args.command != "check" else "::error::{}.".format(why), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
