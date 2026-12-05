#!/usr/bin/env python3
"""Keep one local record of each run of a workflow, so a later pass can see what keeps being corrected (SPEC-010).

    python3 scripts/workflow_runs.py prune [--records R]
    python3 scripts/workflow_runs.py approve <name> <run> --approved yes|no [--changed ...] [--dir D] [--records R]
    python3 scripts/workflow_runs.py record <name> --mode chat|loop|schedule --gate pass|fail
                                            --approved yes|no|waiting [--finding KIND ...] [--pr URL]
                                            [--dir D] [--records R]

`record` appends one JSON line to R/<name>.jsonl (R is local-data/workflow-runs/ unless --records says, and git
ignores it): the run, today's date, the mode, whether the gate passed, the reviewer's findings counted by kind,
whether the draft was approved, and a pull request's link for a loop run. Where the person changed the draft
before approving it, --changed with --summary, one line naming the kind of correction, and --tag, a few words a
later pass matches exactly; --confirmed says the person confirmed both. A loop or schedule run is recorded
--approved waiting, since nobody has approved it yet, and `approve` settles it from a later chat with the
person's yes or no and the same change flags. `record` and `approve` drop that workflow's records older than
SANVIO_KEEP_DAYS (90 days by default) first, and `prune` drops every workflow's; none of them removes anything
while SANVIO_HOLD is on. It refuses a workflow that isn't in D
(workflows/ unless --dir says) and a value it doesn't know, with one line on stderr and exit 1, and writes nothing
then. It never holds a draft's text or an input's. Standard library only, Python 3.9+.

From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory
"""
import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import names  # noqa: E402 (beside this file: SANVIO_KEEP_DAYS and SANVIO_HOLD, as the usage log reads them)
MODES = ("chat", "loop", "schedule")
GATES = ("pass", "fail")
APPROVALS = ("yes", "no", "waiting")
KIND = re.compile(r"^[a-z][a-z0-9-]{0,39}$")  # a reviewer's finding kind, such as blocks or nit
TAG = re.compile(r"^[a-z0-9][a-z0-9 -]{0,39}$")  # a few words naming the kind of correction
SUMMARY_MAX = 200
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
VERSION = 1


class Refused(Exception):
    """One line saying why the command did nothing."""


def manifest_of(workflows, name):
    """The workflow's manifest, or Refused naming why there isn't one."""
    if not NAME.match(name) or name in (".", ".."):
        raise Refused("no workflow named {}".format(name))
    path = Path(workflows) / name / "workflow.json"
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        raise Refused("no workflow named {} in {}".format(name, workflows))
    if not isinstance(manifest, dict):
        raise Refused("{} isn't a JSON object".format(path))
    return manifest


def change_fields(args, manifest):
    """(changed, summary, tag, confirmed) for a record, from --changed, --summary, --tag and --confirmed, or
    Refused. A summary is one line of at most SUMMARY_MAX characters naming the kind of correction, with a tag
    a later pass matches exactly. For a workflow whose restricted_data isn't none, the summary is the tag."""
    if not args.changed:
        if args.summary is not None or args.tag is not None:
            raise Refused("--summary and --tag say what the person changed, so they need --changed")
        return False, None, None, False
    summary, tag = args.summary, args.tag
    if summary is not None:
        if "\n" in summary or "\r" in summary or not summary.strip():
            raise Refused("--summary is one line saying what kind of correction the person made")
        if len(summary) > SUMMARY_MAX:
            raise Refused("--summary is {} characters, and a summary holds at most {}".format(
                len(summary), SUMMARY_MAX))
        if tag is None:
            raise Refused("--summary needs a --tag: a few words naming the kind of correction")
    if tag is not None and not TAG.match(tag):
        raise Refused("--tag is a few lowercase words, letters, digits and hyphens, at most 40 characters")
    if summary is not None and manifest.get("restricted_data", "none") != "none" and summary != tag:
        raise Refused("this workflow's restricted_data isn't none, so its --summary is only its --tag")
    if not args.confirmed:  # the person didn't confirm it: only that the draft changed, and it never counts
        return True, None, None, False
    if summary is None:
        raise Refused("--confirmed confirms a --summary and --tag, and none was given")
    return True, summary, tag, True


def records_path(records, name):
    return Path(records) / (name + ".jsonl")


def read_records(records, name):
    """Each record of name's runs, oldest first. A line that isn't a JSON object is skipped."""
    path = records_path(records, name)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    found = []
    for line in text.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            found.append(entry)
    return found


def append(records, name, entry):
    path = records_path(records, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as out:
        out.write(json.dumps(entry, sort_keys=True) + "\n")


def prune(records, name):
    """Drop name's records older than names.keep_days() (SANVIO_KEEP_DAYS, 90 by default), in one step, and
    none while names.held() (SANVIO_HOLD). A record with no date it can read is kept."""
    if names.held():
        return
    entries = read_records(records, name)
    oldest = date.today() - timedelta(days=names.keep_days())
    kept = []
    for entry in entries:
        try:
            if date.fromisoformat(str(entry.get("date"))) < oldest:
                continue
        except ValueError:
            pass
        kept.append(entry)
    if len(kept) != len(entries):
        rewrite(records, name, kept)


def run_prune(args):
    folder = Path(args.records)
    for path in sorted(folder.glob("*.jsonl")) if folder.is_dir() else []:
        prune(folder, path.stem)
    return 0


def run_record(args):
    manifest = manifest_of(args.dir, args.name)
    if args.mode not in MODES:
        raise Refused("--mode must be one of {}, not {}".format(", ".join(MODES), args.mode))
    if args.gate not in GATES:
        raise Refused("--gate must be pass or fail, not {}".format(args.gate))
    if args.approved not in APPROVALS:
        raise Refused("--approved must be one of {}, not {}".format(", ".join(APPROVALS), args.approved))
    if args.mode != "chat" and args.approved != "waiting":
        # Nobody approved it yet: a loop run's merge is its approval, and a schedule run's draft waits for a
        # person to read it. A later chat settles either with approve (REQ-013).
        raise Refused("a {} run is recorded with --approved waiting, and settled later with approve".format(
            args.mode))
    findings = {}
    for kind in args.finding or []:
        if not KIND.match(kind):
            raise Refused("--finding takes a kind such as blocks or nit, not {}".format(kind))
        findings[kind] = findings.get(kind, 0) + 1
    changed, summary, tag, confirmed = change_fields(args, manifest)
    started = datetime.now().strftime("%Y%m%dT%H%M%S%f")
    entry = {"v": VERSION, "run": "{}-{}".format(args.name, started), "date": date.today().isoformat(),
             "mode": args.mode, "gate": args.gate, "findings": findings, "approved": args.approved,
             "changed": changed, "summary": summary, "tag": tag, "confirmed": confirmed, "pr": args.pr}
    prune(args.records, args.name)
    append(args.records, args.name, entry)
    print("Recorded {}.".format(entry["run"]))
    return 0


def rewrite(records, name, entries):
    """Replace name's records with entries in one step, so a reader never sees half a file."""
    path = records_path(records, name)
    temporary = path.with_name(path.name + ".tmp")
    with open(temporary, "w", encoding="utf-8") as out:
        for entry in entries:
            out.write(json.dumps(entry, sort_keys=True) + "\n")
    os.replace(temporary, path)


def run_approve(args):
    manifest = manifest_of(args.dir, args.name)
    if args.approved not in ("yes", "no"):
        raise Refused("--approved is yes or no, the person's answer, not {}".format(args.approved))
    prune(args.records, args.name)
    entries = read_records(args.records, args.name)
    found = [entry for entry in entries if entry.get("run") == args.run]
    if not found:
        raise Refused("no run {} in {}'s records".format(args.run, args.name))
    entry = found[0]
    if entry.get("approved") != "waiting":
        raise Refused("run {} isn't waiting: it was recorded {}".format(args.run, entry.get("approved")))
    changed, summary, tag, confirmed = change_fields(args, manifest)
    entry.update(approved=args.approved, changed=changed, summary=summary, tag=tag, confirmed=confirmed)
    rewrite(args.records, args.name, entries)
    print("Settled {}: {}.".format(args.run, args.approved))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="Keep a local record of each run of a workflow.")
    commands = parser.add_subparsers(dest="command", required=True)
    record = commands.add_parser("record", help="record one run of a workflow")
    record.add_argument("name")
    record.add_argument("--mode", required=True)
    record.add_argument("--gate", required=True)
    record.add_argument("--approved", required=True)
    record.add_argument("--finding", action="append")
    record.add_argument("--pr")
    approve = commands.add_parser("approve", help="settle a waiting run with the person's answer")
    approve.add_argument("name")
    approve.add_argument("run")
    approve.add_argument("--approved", required=True)
    for sub in (record, approve):
        sub.add_argument("--changed", action="store_true")
        sub.add_argument("--summary")
        sub.add_argument("--tag")
        sub.add_argument("--confirmed", action="store_true")
    pruning = commands.add_parser("prune", help="drop every workflow's records past keep_days")
    for sub in (record, approve, pruning):
        sub.add_argument("--dir", default=str(ROOT / "workflows"))
        sub.add_argument("--records", default=str(ROOT / "local-data" / "workflow-runs"))
    return parser


def main(argv):
    args = build_parser().parse_args(argv)
    try:
        return {"record": run_record, "approve": run_approve, "prune": run_prune}[args.command](args)
    except Refused as why:
        print(str(why), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
