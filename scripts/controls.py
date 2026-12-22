#!/usr/bin/env python3
"""Check the control register, and say which controls a branch touches.

    python3 scripts/controls.py check                  # exit 1 if an entry is malformed or its evidence is gone
    python3 scripts/controls.py touched origin/main    # the controls whose evidence this branch changes
    python3 scripts/controls.py report                 # the register as a report, Markdown or --format csv

Each takes --file <path>, default controls.json at the git root of the current directory, or in the
current directory when it isn't in a git repo. Evidence paths resolve against the register's own
folder and may not lead out of it. A path ending in / names a folder and matches any file under it;
any other path names a file and matches only that file. docs/controls.md says what each field and
status means.
"""
import argparse
import csv
import datetime
import io
import json
import os
import subprocess
import sys

STATUSES = ("core", "configured", "gap-customer", "gap-limit", "enhancement", "na")
TEXT_FIELDS = ("id", "framework", "name", "status", "summary")

# The report opens and closes with this, whatever the register holds. No flag or field changes it.
NOTICE = ("This report is not a compliance assessment, certification or audit, and it does not say that you "
          "meet any control. It lists what this factory does toward each control in its register, in the "
          "factory's own words. Do your own compliance check, with someone qualified to make it, before you "
          "rely on any of it.")
# What each status means, as docs/controls.md's status table says it.
MEANINGS = {
    "core": "Met as shipped",
    "configured": "Met once a customer does what setup says",
    "gap-customer": "Left to the customer's own process",
    "gap-limit": "A limit by design: the factory can reduce the risk but can't close it",
    "enhancement": "Not built yet",
    "na": "Doesn't apply to the factory",
}
CSV_HEADER = ("framework", "id", "name", "status", "summary", "setup", "evidence")
NO_CONTROLS = "This register lists no controls."


def load(path):
    """The register's entries, or raise ValueError saying why it can't be read."""
    with open(path, encoding="utf-8") as f:
        try:
            data = json.load(f)
        except json.JSONDecodeError as err:
            raise ValueError("not valid JSON: {}".format(err))
    if not isinstance(data, list):
        raise ValueError("not a JSON array of controls")
    return data


def text(entry, field):
    """The field's value when it's a non-empty string, otherwise None."""
    value = entry.get(field) if isinstance(entry, dict) else None
    return value if isinstance(value, str) and value.strip() else None


def label(entry, index):
    """How a line names an entry: its framework and id, or its place in the file counted from 1."""
    framework, ident = text(entry, "framework"), text(entry, "id")
    return "{} {}".format(framework, ident) if framework and ident else "entry {}".format(index + 1)


def evidence(entry):
    """The entry's evidence paths, or None when it has no non-empty list of strings."""
    value = entry.get("evidence") if isinstance(entry, dict) else None
    if not isinstance(value, list) or not value or not all(isinstance(p, str) and p for p in value):
        return None
    return value


def problems(entries, folder):
    """One line per problem, in register order. Empty means the register passes."""
    found, seen = [], set()
    for index, entry in enumerate(entries):
        name = label(entry, index)
        if not isinstance(entry, dict):
            found.append("{}: not a JSON object".format(name))
            continue
        for field in TEXT_FIELDS:
            if not text(entry, field):
                found.append("{}: missing {}".format(name, field))
        paths = evidence(entry)
        if paths is None:
            found.append("{}: missing evidence, a non-empty list of paths".format(name))
        status = text(entry, "status")
        if status and status not in STATUSES:
            found.append("{}: status '{}' is not one of {}".format(name, status, ", ".join(STATUSES)))
        if status == "configured" and not text(entry, "setup"):
            found.append("{}: status configured needs a setup".format(name))
        key = (text(entry, "framework"), text(entry, "id"))
        if all(key):
            if key in seen:
                found.append("{}: id repeats within {}".format(name, key[0]))
            seen.add(key)
        for path in paths or []:
            problem = path_problem(folder, path)
            if problem:
                found.append("{}: {}: {}".format(name, problem, path))
    return found


def path_problem(folder, path):
    """Why an evidence path fails, or None when it names what it says inside the register's folder."""
    root = os.path.realpath(folder)
    full = os.path.join(folder, path)
    if os.path.commonpath([os.path.realpath(full), root]) != root:
        return "evidence leads outside the register's folder"
    if path.endswith("/"):
        if os.path.isdir(full):
            return None
        if os.path.exists(full.rstrip("/")):
            return "evidence ends in / but isn't a folder"
    elif os.path.isdir(full):
        return "evidence is a folder, which needs a trailing /"
    elif os.path.exists(full):
        return None
    return "evidence not found"


def check(path):
    try:
        entries = load(path)
    except FileNotFoundError:
        print("{}: not found".format(path))
        return 1
    except ValueError as err:
        print("{}: {}".format(os.path.basename(path), err))
        return 1
    found = problems(entries, os.path.dirname(path))
    for line in found:
        print(line)
    if found:
        return 1
    count = len(entries)
    print("{}: {} control{}, all evidence present".format(os.path.basename(path), count, "" if count == 1 else "s"))
    return 0


def matches(changed, path):
    """True when a changed file is this evidence path, or sits under it when the path ends in /."""
    return changed.startswith(path) if path.endswith("/") else changed == path


def touched(path, base):
    if not os.path.isfile(path):
        print("no {}".format(os.path.basename(path)))
        return 0
    try:
        entries = load(path)
    except ValueError as err:
        print("{}: {}".format(os.path.basename(path), err))
        return 1
    if base.startswith("-"):
        print("controls.py: the base must be a branch or commit, not an option: {}".format(base))
        return 1
    done = subprocess.run(["git", "diff", "--name-only", "--no-renames", "{}...HEAD".format(base)],
                          cwd=os.path.dirname(path), capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        print("controls.py: git diff against {} failed: {}".format(base, done.stderr.strip()), file=sys.stderr)
        return 1
    changed = [line for line in done.stdout.splitlines() if line]
    hits = []
    for index, entry in enumerate(entries):
        name = label(entry, index)
        if name not in hits and any(matches(c, p) for c in changed for p in evidence(entry) or []):
            hits.append(name)
    print("\n".join(hits) if hits else "none")
    return 0


def clean(value):
    """Entry text on one line: each run of whitespace, newlines included, becomes one space."""
    return " ".join(value.split()) if isinstance(value, str) else ""


def cell(value):
    """A CSV cell of entry text, with a ' before a leading = + - or @ so a spreadsheet doesn't run it."""
    value = clean(value)
    return "'" + value if value[:1] in ("=", "+", "-", "@") else value


def git_out(folder, args):
    """What git prints in folder, stripped, or '' when it fails, prints nothing or isn't installed."""
    try:
        done = subprocess.run(["git", "--literal-pathspecs"] + args, cwd=folder, capture_output=True, text=True, encoding="utf-8")
    except OSError:
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def evidence_date(folder, path):
    """The date of the last commit that changed path, or 'not in git'."""
    return git_out(folder, ["log", "-1", "--format=%cs", "--", path]) or "not in git"


def shown_path(path):
    """path as a report shows it: from the top of its git repo, or its name alone outside one, so a report
    handed to someone never carries the folders of the machine it was made on."""
    folder = os.path.dirname(path)
    top = git_out(folder, ["rev-parse", "--show-toplevel"])
    if top:
        relative = os.path.relpath(os.path.realpath(path), os.path.realpath(top))
        if not relative.startswith(os.pardir):
            return relative
    return os.path.basename(path)


def setup(entry):
    return clean(entry["setup"]) if text(entry, "setup") else ""


def markdown(entries, path):
    """The report's lines in Markdown. Entry text always follows a fixed prefix, so none starts a line."""
    folder = os.path.dirname(path)
    lines = [NOTICE, "",
             "Date: " + datetime.date.today().isoformat(),
             "Register: " + clean(shown_path(path)),
             "Commit: " + (git_out(folder, ["rev-parse", "--verify", "HEAD"]) or "not in git"),
             ""]
    if not entries:
        return lines + [NO_CONTROLS, "", NOTICE]
    todo = ["- {} {} {}: {}".format(clean(e["framework"]), clean(e["id"]), clean(e["name"]), setup(e))
            for e in entries if e["status"] == "configured"]
    todo += ["- {} {} {}: {}".format(clean(e["framework"]), clean(e["id"]), clean(e["name"]), clean(e["summary"]))
             for e in entries if e["status"] in ("gap-customer", "gap-limit")]
    lines += ["## What you have to do", ""] + (todo or ["Nothing listed."]) + [""]
    frameworks = []
    for entry in entries:
        if clean(entry["framework"]) not in frameworks:
            frameworks.append(clean(entry["framework"]))
    for framework in frameworks:
        lines += ["## " + framework, ""]
        mine = [e for e in entries if clean(e["framework"]) == framework]
        for status in STATUSES:
            group = [e for e in mine if e["status"] == status]
            if not group:
                continue
            lines += ["### {}: {} ({})".format(status, MEANINGS[status], len(group)), ""]
            for entry in group:
                lines.append("- {} {}".format(clean(entry["id"]), clean(entry["name"])))
                lines.append("  - Summary: " + clean(entry["summary"]))
                if setup(entry):
                    lines.append("  - Setup: " + setup(entry))
                for item in entry["evidence"]:
                    lines.append("  - Evidence: {} ({})".format(clean(item), evidence_date(folder, item)))
            lines.append("")
    return lines + [NOTICE]


def csv_text(entries):
    """The report as CSV: a NOTICE row, the header, a row per control, then NOTICE again."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow([NOTICE])
    writer.writerow(CSV_HEADER)
    if not entries:
        writer.writerow([NO_CONTROLS])
    for e in entries:
        writer.writerow([cell(e["framework"]), cell(e["id"]), cell(e["name"]), cell(e["status"]),
                         cell(e["summary"]), cell(setup(e)), cell("; ".join(clean(p) for p in e["evidence"]))])
    writer.writerow([NOTICE])
    return out.getvalue()


def report(path, fmt, out):
    """Print the register as a report, or write it to out and print out's path. A register that fails
    prints NOTICE and what check prints, exits 1, and writes nothing to out."""
    name = os.path.basename(path)
    if not os.path.isfile(path):
        print(NOTICE)
        print("no {}".format(name))
        return 1
    try:
        entries = load(path)
    except ValueError as err:
        print(NOTICE)
        print("{}: {}".format(name, err))
        return 1
    found = problems(entries, os.path.dirname(path))
    if found:
        print(NOTICE)
        for line in found:
            print(line)
        return 1
    body = csv_text(entries) if fmt == "csv" else "\n".join(markdown(entries, path)) + "\n"
    if out is None:
        sys.stdout.write(body)
        return 0
    try:
        with open(out, "w", encoding="utf-8", newline="") as f:
            f.write(body)
    except OSError as err:
        print("controls.py: can't write {}: {}".format(out, err.strerror or err), file=sys.stderr)
        return 1
    print(out)
    return 0


def default_register():
    """controls.json at the git root of the current directory, or in it when it isn't in a git repo."""
    try:
        done = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, encoding="utf-8")
        top = done.stdout.strip() if done.returncode == 0 else ""
    except OSError:
        top = ""
    return os.path.join(top or os.getcwd(), "controls.json")


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name, helptext in (("check", "exit 1 if an entry is malformed or its evidence is gone"),
                           ("touched", "list the controls whose evidence changed since <base>"),
                           ("report", "print the register as a report that says it isn't an assessment")):
        sub = commands.add_parser(name, help=helptext)
        if name == "touched":
            sub.add_argument("base", help="the branch the change merges into, such as origin/main")
        if name == "report":
            sub.add_argument("--format", choices=("markdown", "csv"), default="markdown",
                             help="markdown, the default, or csv")
            sub.add_argument("--out", help="write the report to this file and print only its path")
        sub.add_argument("--file", help="the register, default controls.json at the git root of the current directory")
    args = parser.parse_args(argv)
    path = os.path.abspath(args.file or default_register())
    if args.command == "check":
        return check(path)
    if args.command == "touched":
        return touched(path, args.base)
    return report(path, args.format, args.out)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
