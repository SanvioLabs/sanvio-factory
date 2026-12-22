#!/usr/bin/env python3
"""Hold review-rules.json to its shape, file a finding the team won't fix as an exception, and list
the exceptions due for another look.

    python3 scripts/review_rules.py except --finding "<text>" --reason "<why>" [--path <glob>] [--public-ok]
        [--dry-run]
    python3 scripts/review_rules.py due
    python3 scripts/review_rules.py aws-security --project <clone> [--check]
    python3 scripts/review_rules.py aws-pack --out <dir>
    python3 scripts/review_rules.py aws-devops --project <clone> [--out <dir>] [--check]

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

aws-security writes <clone>/.awssecurityagent/filtering.md, the one file the AWS Security Agent's pull
request review reads, from the ignore rules: each rule's skip globs as IgnorePatterns, and each rule as one
ContextHint ending with its reason and date. A rule past its review_by date is still written. A rule with a
projects list goes only to the clones those folder names name. Over AWS's limits (20 hints, 500 characters a
hint, 1,000 patterns) it writes nothing and names the rule. --check writes nothing, prints the difference
and exits 1 where the clone's file differs from what it would write, and exits 0 where it's the same.

aws-pack writes one JSON file per look-for rule into <dir>, each a requirement for the Security Agent's
requirement pack: its name (the rule's id, at most 80 characters), its description (the rule's text, at most
500) and the id, for a team's pipeline to apply one at a time. aws-devops writes <clone>/.aws-code-review.yaml,
asking the DevOps agent for verification testing on pull requests into the project's base and static
analysis on the rest, and with --out, <dir>/instructions.md: the boundary rules and the definition of done
from AGENTS.md, at most 25 KB, for the Agent Space's instructions. --check works as aws-security's does.
None of them calls AWS: a team's own pipeline applies what they write, with its own credentials.

Each takes --rules <file>, default review-rules.json at the factory's root. docs/review-rubric.md's
"Filing an exception instead of a fix" says when to file one.
"""
import argparse
import datetime
import difflib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))  # so gh() finds loop.py when this file is loaded by its path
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
HINT_LIMIT = 500  # AWS: a ContextHint is one line of at most 500 characters
HINTS_MOST = 20  # AWS: at most 20 ContextHints
PATTERNS_MOST = 1000  # AWS: at most 1,000 IgnorePatterns
FILTERING = Path(".awssecurityagent") / "filtering.md"
NAME_LIMIT = 80  # AWS: a security requirement's name is at most 80 characters
DESCRIPTION_LIMIT = 500  # AWS: its description at most 500
INSTRUCTIONS_LIMIT = 25 * 1024  # AWS: an Agent Space's instructions are at most 25 KB
AGENTS = ROOT / "AGENTS.md"
DONE_HEADING = "## Done means the gate passes"
LOOP_JSON = ROOT / "loop.json"
CODE_REVIEW = ".aws-code-review.yaml"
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
        elif "skip" in rule:
            problems.append(where + ": only an ignore rule can carry skip")
        if "projects" in rule:
            projects = rule["projects"]
            if not (isinstance(projects, list) and projects
                    and all(isinstance(name, str) and name.strip() and "/" not in name and "\\" not in name
                            for name in projects)):
                problems.append(where + ": projects, when present, is a list of project folder names")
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
    if "skip" in rule:
        skip = rule["skip"]
        if not (isinstance(skip, list) and skip
                and all(isinstance(glob, str) and glob.strip() and "\n" not in glob and "\r" not in glob
                        for glob in skip)):
            problems.append("an ignore rule's skip, when it has one, is a list of one-line globs")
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
    import loop  # here, not at the top: examples/ci/aws-review-drift.yml checks this file out without loop.py
    try:
        done = subprocess.run(loop.gh_argv(args), capture_output=True, text=True, stdin=subprocess.DEVNULL,
                              timeout=GH_TIMEOUT, encoding="utf-8")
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
        print("Would check: gh " + " ".join(shlex.quote(part) for part in VISIBILITY_CALL)
              + (" (and go ahead on a public repo, with --public-ok)" if args.public_ok else
                 " (and stop on a public repo)"))
        print("Would run: gh " + " ".join(shlex.quote(part) for part in call))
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


def one_line(text):
    return " ".join(text.split())


def hint(rule):
    """The rule as one ContextHint line: the finding, where it applies, then its reason and date."""
    where = " Applies to {}.".format(one_line(rule["path"])) if "path" in rule else ""
    return "- {}{} Reason: {} ({})".format(one_line(rule["text"]), where, one_line(rule["reason"]), rule["date"])


def filtering(rules, project):
    """(filtering.md's text, None), or (None, why) where AWS's limits would be broken, naming the rule."""
    chosen = [rule for rule in rules if rule["kind"] == "ignore"
              and ("projects" not in rule or project in rule["projects"])]
    patterns, hints = [], []
    for rule in chosen:
        for glob in rule.get("skip", []):
            if glob not in patterns:
                patterns.append(glob)
                if len(patterns) > PATTERNS_MOST:
                    return None, "{}: it takes the IgnorePatterns over AWS's limit of 1,000".format(rule["id"])
        line = hint(rule)
        if len(line) > HINT_LIMIT:
            return None, "{}: its ContextHint is {} characters, over AWS's limit of {}".format(
                rule["id"], len(line), HINT_LIMIT)
        hints.append(line)
        if len(hints) > HINTS_MOST:
            return None, "{}: it takes the ContextHints over AWS's limit of {}".format(rule["id"], HINTS_MOST)
    lines = ["# filtering.md", "",
             "<!-- Written by scripts/review_rules.py aws-security from review-rules.json. Change the rules,",
             "not this file. -->", "", "## Code Review", "", "### IgnorePatterns", ""]
    for glob in patterns:
        lines += [glob, ""]
    lines += ["### ContextHints", ""] + hints
    return "\n".join(lines).rstrip("\n") + "\n", None


def aws_security(path, project, check):
    rules = checked_rules(path)
    if rules is None:
        return 1
    clone = Path(project)
    if not clone.is_dir():
        print("review_rules.py: {} isn't a folder".format(clone), file=sys.stderr)
        return 1
    text, why = filtering(rules, clone.resolve().name)
    if why:
        print("review_rules.py: nothing was written: " + why, file=sys.stderr)
        return 1
    return settle(clone / FILTERING, text, check)


def settle(target, text, check):
    """Write text to target, or with check, say whether target holds it: 0 when written or the same, 1 with
    the difference when it isn't, or when it can't be read or written."""
    if check:
        try:
            current = target.read_text(encoding="utf-8")
        except FileNotFoundError:
            print("{} is missing; it would be written".format(target))
            return 1
        except OSError as err:
            print("review_rules.py: can't read {}: {}".format(target, err), file=sys.stderr)
            return 1
        if current == text:
            print("{} matches the rules".format(target))
            return 0
        sys.stdout.writelines(difflib.unified_diff(current.splitlines(True), text.splitlines(True),
                                                   str(target), "from the rules"))
        return 1
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        write(target, text)
    except OSError as err:
        print("review_rules.py: can't write {}: {}".format(target, err), file=sys.stderr)
        return 1
    print("Wrote {}".format(target))
    return 0


def checked_rules(path):
    """The rules, or None after saying why they can't be used."""
    try:
        rules, _ = load(path)
    except ValueError as err:
        print("review_rules.py: {}".format(err), file=sys.stderr)
        return None
    problems = validate(rules)
    if problems:
        print("review_rules.py: the rules don't hold their shape, so nothing was written:", file=sys.stderr)
        for problem in problems:
            print("  " + problem, file=sys.stderr)
        return None
    return rules


def aws_pack(path, out):
    rules = checked_rules(path)
    if rules is None:
        return 1
    files = []
    for rule in rules:
        if rule["kind"] != "look-for":
            continue
        if len(rule["id"]) > NAME_LIMIT:
            why = "its id is {} characters, over AWS's limit of {} for a name".format(len(rule["id"]), NAME_LIMIT)
        elif len(rule["text"]) > DESCRIPTION_LIMIT:
            why = "its text is {} characters, over AWS's limit of {} for a description".format(
                len(rule["text"]), DESCRIPTION_LIMIT)
        else:
            requirement = {"name": rule["id"], "description": rule["text"], "id": rule["id"]}
            files.append((rule["id"] + ".json", json.dumps(requirement, indent=2, ensure_ascii=False) + "\n"))
            continue
        print("review_rules.py: nothing was written: {}: {}".format(rule["id"], why), file=sys.stderr)
        return 1
    folder = Path(out)
    for name, text in files:
        if settle(folder / name, text, False):
            return 1
    return 0


def done_text():
    """The first paragraph under AGENTS.md's definition of done, or None."""
    try:
        lines = AGENTS.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    if DONE_HEADING not in lines:
        return None
    paragraph = []
    for line in lines[lines.index(DONE_HEADING) + 1:]:
        if line.strip():
            if line.startswith("#"):
                break
            paragraph.append(line)
        elif paragraph:
            break
    return "\n".join(paragraph) or None


def project_base(clone):
    """The project's base branch as the loop reads it: its own loop.json, then its entry in the factory's,
    then main."""
    for path, keys in ((clone / "loop.json", ()), (LOOP_JSON, ("projects", clone.resolve().name))):
        try:
            found = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for key in keys:
            found = found.get(key) if isinstance(found, dict) else None
        if isinstance(found, dict) and isinstance(found.get("base"), str) and found["base"].strip():
            return found["base"].strip()
    return "main"


def aws_devops(path, project, out, check):
    rules = checked_rules(path)
    if rules is None:
        return 1
    clone = Path(project)
    if not clone.is_dir():
        print("review_rules.py: {} isn't a folder".format(clone), file=sys.stderr)
        return 1
    instructions = None
    if out is not None:
        done = done_text()
        if done is None:
            print("review_rules.py: nothing was written: {} has no {!r} paragraph".format(AGENTS, DONE_HEADING),
                  file=sys.stderr)
            return 1
        boundaries = ["- " + one_line(rule["text"]) for rule in rules if rule["kind"] == "boundary"]
        instructions = "\n".join(["# Instructions", "", "## Boundaries", ""] + (boundaries or ["- None set."])
                                 + ["", "## Done", "", done, ""])
        size = len(instructions.encode("utf-8"))
        if size > INSTRUCTIONS_LIMIT:
            print("review_rules.py: nothing was written: the instructions are {:,} bytes, over AWS's limit of "
                  "25 KB".format(size), file=sys.stderr)
            return 1
    review = "\n".join([
        "# Written by scripts/review_rules.py aws-devops. Change the project's base, not this file.",
        "version: 1",
        "reviews:",
        "  default:",
        "    review_depth: static-analysis",
        "  overrides:",
        "    - when:",
        "        target_branch: " + json.dumps(project_base(clone)),
        "      review_depth: verification-testing",
        ""])
    code = settle(clone / CODE_REVIEW, review, check)
    if instructions is not None:
        code = settle(Path(out) / "instructions.md", instructions, check) or code
    return code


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
    pack = sub.add_parser("aws-pack", parents=[common], help="write a requirement file per look-for rule")
    pack.add_argument("--out", required=True, help="the folder to write them in")
    devops = sub.add_parser("aws-devops", parents=[common],
                            help="write a clone's .aws-code-review.yaml, and the DevOps agent's instructions")
    devops.add_argument("--project", required=True, help="the clone to write .aws-code-review.yaml in")
    devops.add_argument("--out", default=None, help="the folder to write instructions.md in")
    devops.add_argument("--check", action="store_true", help="say whether the copies match, change nothing")
    aws = sub.add_parser("aws-security", parents=[common],
                         help="write a clone's .awssecurityagent/filtering.md from the ignore rules")
    aws.add_argument("--project", required=True, help="the clone to write it in")
    aws.add_argument("--check", action="store_true", help="say whether the clone's copy matches, change nothing")
    args = parser.parse_args(argv)
    path = Path(args.rules) if args.rules else RULES
    today = today or datetime.date.today()
    if args.command == "except":
        return file_exception(args, path, today)
    if args.command == "aws-security":
        return aws_security(path, args.project, args.check)
    if args.command == "aws-pack":
        return aws_pack(path, args.out)
    if args.command == "aws-devops":
        return aws_devops(path, args.project, args.out, args.check)
    return due(path, today)


if __name__ == "__main__":
    sys.exit(main())
