#!/usr/bin/env python3
"""Keep one local record of each run of a workflow, so a later pass can see what keeps being corrected (SPEC-010).

    python3 scripts/workflow_runs.py prune [--records R]
    python3 scripts/workflow_runs.py waiting <name> [--dir D] [--records R]
    python3 scripts/workflow_runs.py patterns <name> [--json] [--mark] [--dir D] [--records R]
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
person's yes or no and the same change flags. `waiting` lists the runs still waiting, so a chat can find one.
`patterns` reads one workflow's records and reports each tag confirmed in 3 or more runs, matching tags exactly,
or says in one line that nothing recurs. A tag with a change already held for it isn't reported again, and
after the team voted a change down, its tag needs 3 runs newer than that change's to come back. With --mark, as the daily pass runs it, a workflow
with no run since the last marked pass reports nothing new and nothing to draft.
Records older than SANVIO_KEEP_DAYS (90 days by default), and lines with no date it can read, are dropped from
every workflow's file by `record` and `prune`, from the settled workflow's by `approve`, and at each Claude Code
session start by .claude/hooks/usage_log.py; nothing is dropped while SANVIO_HOLD is on. Each write takes the
file's lock, as the usage log does. A workflow with no restricted_data counts as restricted. It refuses a workflow that isn't in D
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
import log_chain  # noqa: E402 (the same lock the usage log takes, so writers to a file take turns)
import names  # noqa: E402 (beside this file: SANVIO_KEEP_DAYS and SANVIO_HOLD, as the usage log reads them)
import workflows  # noqa: E402 (beside this file: read_manifest, the one reading of a workflow.json)
MODES = ("chat", "loop", "schedule")
GATES = ("pass", "fail")
APPROVALS = ("yes", "no", "waiting")
KIND = re.compile(r"^[a-z][a-z0-9-]{0,39}$")  # a reviewer's finding kind, such as blocks or nit
TAG = re.compile(r"^[a-z0-9][a-z0-9 -]{0,39}$")  # a few words naming the kind of correction
RESTRICTED_TAG = re.compile(r"^[a-z][a-z -]{0,39}$")  # no digits: a figure from restricted data stays out
SUMMARY_MAX = 200
HELD = "_held.jsonl"  # the changes drafted from a pattern, by workflow and tag; no workflow's name starts with _
PASSES = "_passes.json"  # each workflow's newest run the last marked pass read, so an unchanged one costs nothing
PATTERN_RUNS = 3  # how many confirmed runs showing the same correction make a pattern (SPEC-010 Q1)
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
VERSION = 1
SETTLED = ("declined", "opened")  # a held change in either state waits for nobody
CHECK = ROOT / "scripts" / "check_workflow.py"  # this checkout's, never the draft branch's copy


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
    # Missing counts as restricted, as scripts/workflows.py reads it: only an explicit none is unrestricted.
    restricted = manifest.get("restricted_data") != "none"
    if restricted and tag is not None and not RESTRICTED_TAG.match(tag):
        raise Refused("this workflow's restricted_data isn't none, so its --tag is words only, no digits")
    if restricted and summary is not None and summary != tag:
        raise Refused("this workflow's restricted_data isn't none, so its --summary is only its --tag")
    if not args.confirmed:  # the person didn't confirm it: only that the draft changed, and it never counts
        return True, None, None, False
    if summary is None:
        raise Refused("--confirmed confirms a --summary and --tag, and none was given")
    return True, summary, tag, True


def records_path(records, name):
    return Path(records) / (name + ".jsonl")


def read_lines(records, name):
    """Each raw line of name's records with its JSON object, or None for a line that isn't one, oldest first."""
    try:
        text = records_path(records, name).read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    found = []
    for raw in text.splitlines():
        try:
            entry = json.loads(raw)
        except ValueError:
            entry = None
        found.append((raw, entry if isinstance(entry, dict) else None))
    return found


def read_records(records, name):
    """Each record of name's runs, oldest first. A line that isn't a JSON object is left out."""
    return [entry for _, entry in read_lines(records, name) if entry is not None]


def rewrite(records, name, lines):
    """Replace name's records with lines, raw strings, in one step, so a reader never sees half a file. Only
    under its lock."""
    path = records_path(records, name)
    temporary = path.with_name(path.name + ".tmp")
    with open(temporary, "w", encoding="utf-8") as out:
        for raw in lines:
            out.write(raw + "\n")
    os.replace(temporary, path)


def expired(entry, oldest):
    """Whether a line is past keeping: a record dated before oldest, or a line with no date it can read, which
    nothing else would ever remove."""
    try:
        return date.fromisoformat(str((entry or {}).get("date"))) < oldest
    except ValueError:
        return True


def prune_locked(records, name):
    """prune()'s rewrite, for a caller already holding name's lock."""
    if names.held():
        return
    oldest = date.today() - timedelta(days=names.keep_days())
    lines = read_lines(records, name)
    kept = [raw for raw, entry in lines if not expired(entry, oldest)]
    if len(kept) != len(lines):
        rewrite(records, name, kept)


def prune(records, name):
    """Drop name's records older than names.keep_days() (SANVIO_KEEP_DAYS, 90 by default), and lines with no
    date it can read, in one step under the file's lock; none while names.held() (SANVIO_HOLD)."""
    if names.held() or not records_path(records, name).is_file():
        return
    with log_chain.locked(records_path(records, name)):
        prune_locked(records, name)


def prune_all(records):
    """prune() every workflow's records in the folder records."""
    folder = Path(records)
    for path in sorted(folder.glob("*.jsonl")) if folder.is_dir() else []:
        if not path.name.startswith("_"):  # a workflow's own records, not the held changes
            prune(folder, path.stem)


def run_prune(args):
    prune_all(args.records)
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
    prune_all(args.records)  # every workflow's, so one that's never run again still loses its old records
    path = records_path(args.records, args.name)
    path.parent.mkdir(parents=True, exist_ok=True)
    with log_chain.locked(path):
        with open(path, "a", encoding="utf-8") as out:
            out.write(json.dumps(entry, sort_keys=True) + "\n")
    print("Recorded {}.".format(entry["run"]))
    return 0


def run_waiting(args):
    """Each run of the workflow still waiting for a person's answer, one tab-separated line: run, date, mode, and
    the pull request's link or -."""
    manifest_of(args.dir, args.name)
    for entry in read_records(args.records, args.name):
        if entry.get("approved") == "waiting":
            print("\t".join([str(entry.get("run")), str(entry.get("date")), str(entry.get("mode")),
                             entry.get("pr") or "-"]))
    return 0


def recurring(entries):
    """Each tag in 3 or more of entries that are confirmed changes, as {"tag", "summary", "runs", "dates"},
    the summary its latest run's. Tags match exactly: two corrections are the same only when the person
    confirmed the same tag (FS-001). An unconfirmed change never counts (REQ-012)."""
    by_tag = {}
    for entry in entries:
        tag = entry.get("tag")
        if entry.get("changed") is True and entry.get("confirmed") is True and isinstance(tag, str) and tag:
            by_tag.setdefault(tag, []).append(entry)
    found = []
    for tag, runs in sorted(by_tag.items()):
        if len(runs) >= PATTERN_RUNS:
            found.append({"tag": tag, "summary": runs[-1].get("summary"), "runs": [r.get("run") for r in runs],
                          "dates": [r.get("date") for r in runs]})
    return found


def read_held(records, name):
    """The held changes for workflow name: each line of R/_held.jsonl that names it."""
    try:
        text = (Path(records) / HELD).read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    held = []
    for raw in text.splitlines():
        try:
            entry = json.loads(raw)
        except ValueError:
            continue
        if isinstance(entry, dict) and entry.get("workflow") == name:
            held.append(entry)
    return held


def countable(entries, held):
    """entries without the ones a held change already accounts for (REQ-010). A tag held in any state but
    declined isn't counted at all, so it isn't drafted twice. After a no, only the runs newer than the newest one
    the declined change came from count, so it needs 3 new runs to come back. Run ids sort by when they ran."""
    blocked, after = set(), {}
    for entry in held:
        tag = entry.get("tag")
        if entry.get("state") != "declined":
            blocked.add(tag)
            continue
        runs = [run for run in entry.get("runs") or [] if isinstance(run, str)]
        if runs:
            after[tag] = max([after.get(tag, "")] + runs)
    return [entry for entry in entries if entry.get("tag") not in blocked
            and str(entry.get("run", "")) > after.get(entry.get("tag"), "")]


def last_pass(records, name):
    """The newest run id the last marked pass over name read, or "" when there was none."""
    try:
        passes = json.loads((Path(records) / PASSES).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    value = passes.get(name, "") if isinstance(passes, dict) else ""
    return value if isinstance(value, str) else ""


def mark_pass(records, name, newest):
    """Record newest as the run the last pass over name read, in one step under the file's lock."""
    path = Path(records) / PASSES
    path.parent.mkdir(parents=True, exist_ok=True)
    with log_chain.locked(path):
        try:
            passes = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            passes = {}
        if not isinstance(passes, dict):
            passes = {}
        passes[name] = newest
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_text(json.dumps(passes, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(temporary, path)


def run_patterns(args):
    """The corrections that recur in one workflow's records, read from its own file alone (REQ-003). With
    --mark, a workflow with no run newer than the last marked pass reports nothing new and no patterns, so the
    pass drafts nothing and spends no tokens on it (NFR-001), and the newest run read is marked."""
    manifest_of(args.dir, args.name)
    entries = read_records(args.records, args.name)
    newest = max([str(entry.get("run", "")) for entry in entries] + [""])
    new = newest > last_pass(args.records, args.name)
    found = recurring(countable(entries, read_held(args.records, args.name))) if new or not args.mark else []
    if args.mark and new:
        mark_pass(args.records, args.name, newest)
    if args.json:
        print(json.dumps({"workflow": args.name, "runs": len(entries), "new": new or not args.mark,
                          "patterns": found}, sort_keys=True))
        return 0
    if args.mark and not new:
        print("{}: nothing new since the last pass".format(args.name))
        return 0
    read = "{} run{} read".format(len(entries), "" if len(entries) == 1 else "s")
    if not found:
        print("{}: {}, nothing recurring".format(args.name, read))
    for pattern in found:
        print("{}: {}, {} in {} runs".format(args.name, read, pattern["tag"], len(pattern["runs"])))
    return 0


def run_approve(args):
    """Settle a waiting run. Everything is checked before anything is written, and the read and the rewrite
    happen under the file's lock, so a run recorded in between isn't lost."""
    manifest = manifest_of(args.dir, args.name)
    if args.approved not in ("yes", "no"):
        raise Refused("--approved is yes or no, the person's answer, not {}".format(args.approved))
    changed, summary, tag, confirmed = change_fields(args, manifest)
    path = records_path(args.records, args.name)
    if not path.is_file():
        raise Refused("no run {} in {}'s records".format(args.run, args.name))
    with log_chain.locked(path):
        lines = read_lines(args.records, args.name)
        places = [n for n, (_, entry) in enumerate(lines) if entry and entry.get("run") == args.run]
        if not places:
            raise Refused("no run {} in {}'s records".format(args.run, args.name))
        entry = lines[places[0]][1]
        if entry.get("approved") != "waiting":
            raise Refused("run {} isn't waiting: it was recorded {}".format(args.run, entry.get("approved")))
        entry.update(approved=args.approved, changed=changed, summary=summary, tag=tag, confirmed=confirmed)
        raws = [raw for raw, _ in lines]
        raws[places[0]] = json.dumps(entry, sort_keys=True)
        rewrite(args.records, args.name, raws)  # the other lines exactly as they were, under a hold too
        prune_locked(args.records, args.name)
    print("Settled {}: {}.".format(args.run, args.approved))
    return 0

def slug(text):
    """text as pulse's question ids take it: lowercase letters, digits and single hyphens."""
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")


def run_due(args):
    """Each workflow a daily run looks at, one name a line: every folder in --dir with a workflow.json whose
    status isn't retired (REQ-008)."""
    folder = Path(args.dir)
    for path in sorted(folder.glob("*/workflow.json")) if folder.is_dir() else []:
        if not NAME.match(path.parent.name):
            continue
        manifest, problem = workflows.read_manifest(path)
        if problem:
            print(problem, file=sys.stderr)
        elif manifest.get("status") != "retired":
            print(path.parent.name)
    return 0


def git(worktree, *args):
    """git's output in worktree, or Refused naming what it said."""
    import subprocess
    try:
        done = subprocess.run(["git", "-C", str(worktree)] + list(args), capture_output=True, text=True,
                              timeout=120)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise Refused("git {} didn't run in {}: {}".format(args[0], worktree, err))
    if done.returncode != 0:
        raise Refused("git {} failed in {}: {}".format(args[0], worktree, done.stderr.strip()))
    return done.stdout


def outside(worktree, name, base, branch):
    """Every path the branch adds, changes or removes since it left base that isn't inside workflows/<name>/.
    Renames are split into a delete and an add, so a file moved in from outside names where it came from."""
    changed = git(worktree, "diff", "--name-only", "--no-renames", "-z", "{}...{}".format(base, branch))
    paths = [path for path in changed.split("\0") if path]
    if not paths:
        raise Refused("{} changes nothing since {}".format(branch, base))
    return [path for path in paths if not path.startswith("workflows/{}/".format(name))]


def run_hold(args):
    """Hold a drafted change for a person's yes (REQ-011). Refused, with nothing written, unless the tag is a
    pattern the workflow's records show now, the draft is committed on --branch in --worktree, everything it
    touches is inside workflows/<name>/ (SEC-002), and check_workflow.py prints PASS on it (REQ-007)."""
    import subprocess
    manifest_of(args.dir, args.name)
    entries = read_records(args.records, args.name)
    found = [p for p in recurring(countable(entries, read_held(args.records, args.name))) if p["tag"] == args.tag]
    if not found:
        raise Refused("{} isn't a correction {}'s records show in {} runs now, or it's already held".format(
            args.tag, args.name, PATTERN_RUNS))
    on = git(args.worktree, "rev-parse", "--abbrev-ref", "HEAD").strip()
    if on != args.branch:
        raise Refused("{} is on {}, not {}".format(args.worktree, on, args.branch))
    if git(args.worktree, "status", "--porcelain", "--untracked-files=all").strip():
        raise Refused("{} has changes that aren't committed: commit the draft on {} first".format(
            args.worktree, args.branch))
    strays = outside(args.worktree, args.name, args.base, args.branch)
    if strays:
        raise Refused("{} touches files outside workflows/{}/: {}".format(args.branch, args.name, ", ".join(strays)))
    folder = Path(args.worktree) / "workflows" / args.name
    try:
        done = subprocess.run([sys.executable, str(CHECK), str(folder)], capture_output=True, text=True,
                              timeout=600)
        said = (done.stdout + done.stderr).strip()
    except subprocess.TimeoutExpired:
        done, said = None, "it didn't finish in 600 seconds"
    if done is None or done.returncode != 0 or said.splitlines()[-1:] != ["PASS"]:
        raise Refused("check_workflow.py doesn't print PASS on the draft, so it isn't held:\n{}".format(said))
    entry = {"v": VERSION, "workflow": args.name, "tag": args.tag, "branch": args.branch,
             "runs": found[0]["runs"], "dates": found[0]["dates"], "state": "propose",
             "since": date.today().isoformat(), "voted": None}
    path = Path(args.records) / HELD
    path.parent.mkdir(parents=True, exist_ok=True)
    with log_chain.locked(path):
        if any(e.get("tag") == args.tag and e.get("state") != "declined" for e in read_held(args.records, args.name)):
            raise Refused("{} is already held for {}".format(args.tag, args.name))
        with open(path, "a", encoding="utf-8") as out:
            out.write(json.dumps(entry, sort_keys=True) + "\n")
    print("Held {} for {}: waiting for a yes at the next standup.".format(args.tag, args.name))
    return 0


def waiting_changes(records):
    """Every held change nobody has settled yet, oldest first."""
    try:
        text = (Path(records) / HELD).read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    found = []
    for raw in text.splitlines():
        try:
            entry = json.loads(raw)
        except ValueError:
            continue
        if isinstance(entry, dict) and entry.get("state") not in SETTLED:
            found.append(entry)
    return found


def run_held(args):
    """Each held change waiting for someone, one tab-separated line: workflow, tag, state, since. It reads only:
    nothing is proposed or opened from here (REQ-011)."""
    prune_all(args.records)
    found = waiting_changes(args.records)
    if args.json:
        print(json.dumps(found, sort_keys=True))
        return 0
    for entry in found:
        print("\t".join(str(entry.get(key)) for key in ("workflow", "tag", "state", "since")))
    return 0


def run_note(args):
    """The held change's question in the pulse bank's format, with no Date: line, for pulse.py propose. It
    names the workflow, the tag and the runs' dates, never a record's summary (PRIV-003), and says where merging
    takes the workflow off workflow-updates (REQ-009)."""
    manifest = manifest_of(args.dir, args.name)
    found = [e for e in read_held(args.records, args.name) if e.get("tag") == args.tag
             and e.get("state") not in SETTLED]
    if not found:
        raise Refused("no change for {} is held for {}".format(args.tag, args.name))
    entry = found[-1]
    runs = entry.get("runs") or []
    dates = sorted({str(day) for day in entry.get("dates") or []})
    yes = "Open the drafted change as a pull request for review"
    if manifest.get("source"):
        yes += ", after which {} differs from its source and workflow-updates leaves it alone".format(args.name)
    print("\n".join([
        "## workflow-{}-{}".format(slug(args.name), slug(args.tag)),
        "Chip: Workflow",
        "Question: Change the {} workflow so its runs stop needing the \"{}\" correction, made in {} runs on {}?"
        .format(args.name, args.tag, len(runs), ", ".join(dates)),
        "- Yes: " + yes,
        "- Not yet: Ask again later",
        "- No: Leave the workflow as it is"]))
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
    waiting = commands.add_parser("waiting", help="list a workflow's runs still waiting for an answer")
    waiting.add_argument("name")
    patterns = commands.add_parser("patterns", help="the corrections that recur in a workflow's runs")
    patterns.add_argument("name")
    patterns.add_argument("--json", action="store_true")
    patterns.add_argument("--mark", action="store_true")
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
    due = commands.add_parser("due", help="the workflows a daily run looks at: every one not retired")
    hold = commands.add_parser("hold", help="hold a drafted change for a person's yes")
    hold.add_argument("name")
    hold.add_argument("tag")
    hold.add_argument("--worktree", required=True)
    hold.add_argument("--branch", required=True)
    hold.add_argument("--base", default="origin/main")
    held = commands.add_parser("held", help="the drafted changes waiting for someone")
    held.add_argument("--json", action="store_true")
    note = commands.add_parser("note", help="a held change's pulse question, for pulse.py propose")
    note.add_argument("name")
    note.add_argument("tag")
    for sub in (record, approve, pruning, waiting, patterns, due, hold, held, note):
        sub.add_argument("--dir", default=str(ROOT / "workflows"))
        sub.add_argument("--records", default=str(ROOT / "local-data" / "workflow-runs"))
    return parser


def main(argv):
    args = build_parser().parse_args(argv)
    try:
        return {"record": run_record, "approve": run_approve, "prune": run_prune, "waiting": run_waiting,
                "patterns": run_patterns, "due": run_due, "hold": run_hold, "held": run_held,
                "note": run_note}[args.command](args)
    except Refused as why:
        print(str(why), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
