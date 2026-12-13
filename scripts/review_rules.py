#!/usr/bin/env python3
"""Hold review-rules.json to its shape, file a finding the team won't fix as an exception, and list
the exceptions due for another look.

    python3 scripts/review_rules.py except --finding "<text>" --reason "<why>" [--path <glob>] [--public-ok]
        [--dry-run]
    python3 scripts/review_rules.py due

except opens an issue for the finding with gh, in the current repo, then appends an ignore rule to
review-rules.json carrying the finding, the reason, today's date, a review_by date 90 days on and the
issue's number. The issue is opened first, so no rule exists without one, and a failed gh call leaves
the file as it was. Before it, gh reads the repo's visibility: on a public repo the issue would publish
a weakness the team chose not to fix, so except refuses unless --public-ok says to go ahead, and a
visibility it can't read refuses too. --dry-run prints the rule and both gh commands, and writes and
opens nothing.
--path narrows where the accepted finding applies; it never means a path to skip.

due lists each ignore rule whose review_by is before today, and exits 1 when it lists any. A rule past
its date stays in effect: due never writes, and a pull request changes or removes the rule.

Each takes --rules <file>, default review-rules.json at the factory's root. docs/review-rubric.md's
"Filing an exception instead of a fix" says when to file one.
"""
import argparse
import datetime
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "review-rules.json"

KINDS = ("look-for", "ignore", "boundary")
ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
IGNORE_LIMIT = 500
SLUG_LIMIT = 40
REVIEW_DAYS = 90
TITLE_LIMIT = 60
SOURCE = {"file": "docs/review-rubric.md", "heading": "Filing an exception instead of a fix"}
STAND_IN_ISSUE = 1  # proves the rest of the rule's shape before gh opens anything; never written
ISSUE_URL = re.compile(r"https://\S+/issues/(\d+)")
VISIBILITY_CALL = ["repo", "view", "--json", "visibility", "-q", ".visibility"]
VISIBILITIES = ("PUBLIC", "PRIVATE", "INTERNAL")
GH_TIMEOUT = 120  # seconds: a gh call that hangs (the network, a prompt for a login) fails, never waits forever


def validate(rules):
    """The problems with the rules' shape, as a list of strings. Empty when it holds."""
    if not isinstance(rules, list):
        return ["the rules are not a list"]
    problems = []
    seen = set()
    for n, rule in enumerate(rules):
        where = "rule {}".format(n)
        if not isinstance(rule, dict):
            problems.append(where + ": not an object")
            continue
        rid = rule.get("id")
        if not isinstance(rid, str) or not ID.match(rid):
            problems.append(where + ": id missing or not kebab-case")
        else:
            where = rid
            if rid in seen:
                problems.append(where + ": id used twice")
            seen.add(rid)
        kind = rule.get("kind")
        if kind not in KINDS:
            problems.append(where + ": kind {!r} is not one of {}".format(kind, ", ".join(KINDS)))
        text = rule.get("text")
        if not isinstance(text, str) or not text.strip():
            problems.append(where + ": text missing")
        source = rule.get("source")
        if not (isinstance(source, dict)
                and isinstance(source.get("file"), str) and source["file"].strip()
                and isinstance(source.get("heading"), str) and source["heading"].strip()):
            problems.append(where + ": source needs a file and a heading")
        if kind == "ignore":
            problems.extend(where + ": " + problem for problem in ignore_problems(rule, text))
    return problems


def ignore_problems(rule, text):
    """What an ignore rule lacks: a reason, a date, a review_by date, an issue, and a sane path."""
    problems = []
    reason = rule.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        problems.append("an ignore rule needs a reason")
    date = rule.get("date")
    if not valid_date(date):
        problems.append("an ignore rule needs a date as YYYY-MM-DD")
    review_by = rule.get("review_by")
    if not valid_date(review_by):
        problems.append("an ignore rule needs a review_by date as YYYY-MM-DD")
    elif valid_date(date) and review_by < date:
        problems.append("review_by {} is before its date {}".format(review_by, date))
    issue = rule.get("issue")
    if issue == "none":
        issue_reason = rule.get("issue_reason")
        if not isinstance(issue_reason, str) or not issue_reason.strip():
            problems.append('an ignore rule with issue "none" needs an issue_reason')
    elif isinstance(issue, bool) or not isinstance(issue, int) or issue < 1:
        problems.append('an ignore rule needs an issue: an issue number, or "none" with an issue_reason')
    if "path" in rule:
        path = rule["path"]
        if not isinstance(path, str) or not path.strip():
            problems.append("an ignore rule's path, when it has one, can't be empty")
    if isinstance(text, str) and len(text) > IGNORE_LIMIT:
        problems.append("an ignore rule's text is over {} characters".format(IGNORE_LIMIT))
    return problems


def valid_date(value):
    if not isinstance(value, str) or not DATE.match(value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def slug(text):
    """A kebab-case slug of the text, at most SLUG_LIMIT characters, never ending in a hyphen."""
    words = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return words[:SLUG_LIMIT].rstrip("-")


def new_id(finding, rules):
    """ignore-<slug>, with -2, -3 and on when an earlier rule took it."""
    base = "ignore-" + slug(finding)
    taken = {rule.get("id") for rule in rules if isinstance(rule, dict)}
    rid, n = base, 1
    while rid in taken:
        n += 1
        rid = "{}-{}".format(base, n)
    return rid


def render(rule):
    """One rule in the file's own style: a key a line, source on one line."""
    lines = ["    {}: {}".format(json.dumps(key), json.dumps(value, ensure_ascii=False))
             for key, value in rule.items()]
    return "  {\n" + ",\n".join(lines) + "\n  }"


def appended(text, rules, rule):
    """The file's text with the rule added before its closing ]. Every earlier byte stays as it was."""
    body = text.rstrip()
    if not body.endswith("]"):
        raise ValueError("the rules file doesn't end in ]")
    head = body[:-1].rstrip()
    joined = head + ("\n" if head.endswith("[") else ",\n") + render(rule) + "\n]\n"
    if json.loads(joined) != rules + [rule]:
        raise ValueError("appending the rule would change the rules already there")
    return joined


def write(path, text):
    """Replace the file in one step, so a failed write leaves the old one."""
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".review-rules.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, str(path))
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def load(path):
    """(the rules, the file's text), or raises ValueError saying why it can't be read."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as err:
        raise ValueError("can't read {}: {}".format(path, err.strerror or err))
    try:
        return json.loads(text), text
    except ValueError as err:
        raise ValueError("{} isn't JSON: {}".format(path, err))


def gh_args(rule, finding, reason):
    title = "Exception: " + finding[:TITLE_LIMIT]
    body = "\n".join([
        "The team accepted a review finding instead of fixing it.",
        "",
        "Finding: " + finding,
        "Reason: " + reason,
        "Path: " + rule.get("path", "(any)"),
        "Rule: " + rule["id"] + " in review-rules.json",
        "Review by: " + rule["review_by"],
    ])
    return ["issue", "create", "--title=" + title, "--body=" + body]


def gh(args):
    """(exit code, stdout, stderr) for one gh call."""
    try:
        done = subprocess.run(["gh"] + args, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                              timeout=GH_TIMEOUT)
    except FileNotFoundError:
        return 127, "", "gh isn't installed or isn't on PATH"
    except subprocess.TimeoutExpired:
        return 124, "", "gh didn't answer in {} seconds".format(GH_TIMEOUT)
    return done.returncode, done.stdout, done.stderr


def visibility_problem(public_ok):
    """Why the issue mustn't be opened in this repo, or None: a public repo without --public-ok, or a
    visibility gh couldn't give (#996)."""
    code, out, err = gh(VISIBILITY_CALL)
    seen = out.strip() if code == 0 else ""
    if seen not in VISIBILITIES:
        said = (err or out).strip() or "gh exited {}".format(code)
        return "gh couldn't read the repo's visibility, so nothing was written: {}".format(said[:200])
    if seen == "PUBLIC" and not public_ok:
        return ("this repo is public, so the issue would publish a finding the team won't fix. Nothing "
                "was written. Rerun with --public-ok to file it here anyway, or file the issue in a "
                "private repo.")
    return None


def file_exception(args, path, today):
    try:
        rules, text = load(path)
    except ValueError as err:
        print("review_rules.py: {}".format(err), file=sys.stderr)
        return 1
    if not isinstance(rules, list):
        print("review_rules.py: {} doesn't hold a list of rules".format(path), file=sys.stderr)
        return 1
    finding = args.finding.strip()
    reason = args.reason.strip()
    rule = {
        "id": new_id(finding, rules),
        "kind": "ignore",
        "text": finding,
        "source": dict(SOURCE),
        "reason": reason,
        "date": today.isoformat(),
        "review_by": (today + datetime.timedelta(days=REVIEW_DAYS)).isoformat(),
    }
    if args.path is not None:
        rule["path"] = args.path
    rule["issue"] = STAND_IN_ISSUE
    problems = validate(rules + [rule])
    if problems:
        print("review_rules.py: the exception can't be filed:", file=sys.stderr)
        for problem in problems:
            print("  " + problem, file=sys.stderr)
        return 1
    call = gh_args(rule, finding, reason)
    if args.dry_run:
        shown = {key: value for key, value in rule.items() if key != "issue"}
        print(json.dumps(shown, indent=2, ensure_ascii=False))
        print("Would check: " + " ".join(shlex.quote(part) for part in ["gh"] + VISIBILITY_CALL)
              + (" (and go ahead on a public repo, with --public-ok)" if args.public_ok else
                 " (and stop on a public repo)"))
        print("Would run: " + " ".join(shlex.quote(part) for part in ["gh"] + call))
        print("Nothing written, no issue opened.")
        return 0
    refused = visibility_problem(args.public_ok)
    if refused:
        print("review_rules.py: " + refused, file=sys.stderr)
        return 1
    code, out, err = gh(call)
    found = list(ISSUE_URL.finditer(out)) if code == 0 else []
    if not found:
        said = (err or out).strip() or "gh exited {}".format(code)
        print("review_rules.py: gh didn't open the issue, so nothing was written: {}".format(said),
              file=sys.stderr)
        return 1
    url = found[-1]
    rule["issue"] = int(url.group(1))
    problems = validate(rules + [rule])
    try:
        if problems:
            raise ValueError("; ".join(problems))
        write(path, appended(text, rules, rule))
    except (ValueError, OSError) as err:
        print("review_rules.py: issue {} was opened, but the rule wasn't written: {}. Close or reuse "
              "the issue.".format(url.group(0), err), file=sys.stderr)
        return 1
    print(json.dumps(rule, indent=2, ensure_ascii=False))
    print("Filed {} in {}, tracked by {}".format(rule["id"], path.name, url.group(0)))
    return 0


def due(path, today):
    try:
        rules, _ = load(path)
    except ValueError as err:
        print("review_rules.py: {}".format(err), file=sys.stderr)
        return 2
    if not isinstance(rules, list):
        print("review_rules.py: {} doesn't hold a list of rules".format(path), file=sys.stderr)
        return 2
    listed = 0
    for rule in rules:
        if not isinstance(rule, dict) or rule.get("kind") != "ignore":
            continue
        review_by = rule.get("review_by")
        if valid_date(review_by) and review_by < today.isoformat():
            print("{}  {}  {}".format(rule.get("id"), review_by, rule.get("issue")))
            listed += 1
    if not listed:
        print("No exception is past its review_by date.")
    return 1 if listed else 0


def main(argv=None, today=None):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--rules", default=None, help="the rules file, default review-rules.json at the root")
    parser = argparse.ArgumentParser(prog="review_rules.py", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command")
    sub.required = True
    except_ = sub.add_parser("except", parents=[common],
                             help="file a finding the team won't fix, with its reason and an issue")
    except_.add_argument("--finding", required=True, help="the finding, as the review put it")
    except_.add_argument("--reason", required=True, help="why it's accepted rather than fixed")
    except_.add_argument("--path", default=None, help="a glob narrowing where the finding is accepted")
    except_.add_argument("--public-ok", action="store_true",
                         help="open the issue even where the repo is public, which publishes the finding")
    except_.add_argument("--dry-run", action="store_true", help="print the rule and the gh call, change nothing")
    sub.add_parser("due", parents=[common], help="list the exceptions past their review_by date")
    args = parser.parse_args(argv)
    path = Path(args.rules) if args.rules else RULES
    today = today or datetime.date.today()
    if args.command == "except":
        return file_exception(args, path, today)
    return due(path, today)


if __name__ == "__main__":
    sys.exit(main())
