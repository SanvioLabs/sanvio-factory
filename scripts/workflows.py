#!/usr/bin/env python3
"""List the workflows in workflows/, show one that may run in a given mode, start the runs that are due, and open
and close a run through the gateway.

    python3 scripts/workflows.py list [--dir D] [--facet NAME=VALUE ...]
    python3 scripts/workflows.py show <name> [--dir D] [--as chat|loop|schedule]
    python3 scripts/workflows.py chain <name> [--dir D]
    python3 scripts/workflows.py due [--dir D] [--dry-run]
    python3 scripts/workflows.py invoke <name> --as chat|loop|schedule [--request ID] [--parent RUN] [--dir D]
    python3 scripts/workflows.py at <run> pre:<step>|post:<step>
    python3 scripts/workflows.py finish <run> [--outcome done|failed]

`list` prints one tab-separated line per D/*/workflow.json: name, owner, status,
runs and its facets, as name=value pairs joined by commas (empty when it has
none). A workflow with `triggers` gets a sixth field: each trigger and, to the
minute, when it last fired, joined by "; ", as in `schedule daily 07:00 (last
fired 2026-12-21 07:00); inbox *.pdf (last fired never)`. The times are what
`due` recorded in local-data/workflow-triggers/<name>.json under the workflow's
folder name, whatever D is. A schedule `due` has seen and not fired yet shows
`not fired since` and when it was first seen, and a trigger whose last firing
was refused shows `last refused`. When the file can't be read, `list` says so on
stderr, shows `last fired unknown` and still exits 0. It leaves out a malformed
trigger, which check_workflow.py names.
Each `--facet NAME=VALUE` keeps only the workflows with that value, so
repeating it keeps those that match every pair. It reads the facets file, D's
own facets.json or else the factory's workflows/facets.json, and exits 1 with
one line on stderr when the file can't be used, an argument has no `=`, or it
names a facet or a value the file doesn't declare. Without `--facet`, `list`
never reads the facets file. `show` prints the workflow's manifest as JSON, with its paths
relative to the harness root, or exits 1 with the reason on stderr when the
workflow isn't there or may not run that way: the mode isn't in its `runs`, it's
`retired`, or it's run `--as schedule` and its `restricted_data` isn't `none`.
It also exits 1 when the manifest has a `source` (where the workflow was
installed from, which the workflow-updates skill reads) that isn't sound: an
https:// repo with no credentials in it, a branch `ref`, a `path` inside the
repo and a full 40-character `commit`. The run-workflow skill runs `show` before anything else.

`chain` prints the chain through the workflow, one tab-separated line per step:
name, owner, approves and runs. The steps are every workflow in D whose `next`
leads to it, the workflow itself, and every workflow its `next` leads to, in
the order the work passes, ties by name, and the steps that order can't place,
a loop and what follows it, last by name.
A `next` name that isn't a workflow in D is left out, and the check names it.
`chain` exits 1 as `show` does when there's no workflow by that name.

`due` is for one cron or launchd entry. It starts one run for each entry of a
workflow's `triggers` that's due, one at a time, and prints a line for each. A
`schedule` is due when its most recent time, in this machine's local time, is
after it last fired; the first `due` to see one records now and starts nothing.
An `inbox` glob is due when a file in the workflow's `inputs` matches it, no
earlier `due` took that file, by name, size and modified time, and nothing has
changed it for a minute; one run takes every such file, and `show` names them to
that run as `new_inputs`. A file a person ran by hand still counts as new. `due`
starts at most 24 inbox runs of a workflow in any 24 hours, and the rest wait.
A file named as a hand-off from a workflow that has this one in its `next` counts
only if a hand-off on record made it as it is now; any other is left out, said on
stderr, and `due` exits 1. When `inputs` holds a link, it says so on stderr, starts nothing for that
workflow and exits 1. Each run is first opened through the gateway, as `invoke` below does,
by the door `schedule` with the request id `<name>:<trigger>@<firing time>`, so one
firing is never run twice. A firing whose earlier run never started its agent
gets `#2`, `#3` and so on after that id. A refusal prints `refused <name>: <reason>`, starts no
agent, and the firing is recorded as fired, with its inbox files as taken. When
the refusal is that another run of the workflow is open, it prints
`waiting <name>: <reason>` instead and records nothing, so the next `due` tries
the firing again. A run is the program in SANVIO_WORKFLOW_AGENT (default claude), given
`-p "/run-workflow <name> --as schedule --run <id>"` from the harness root, stopped
after 30 minutes with everything it started, its output discarded. SANVIO_WORKFLOW_RUN
holds the run's id in the agent's environment, and there this script and
workflow_runs.py refuse whatever only a person may do. It counts as a run only if it leaves a
record of that id in local-data/workflow-runs/, as run-workflow does: an agent
that was refused a tool exits 0 too. A run its agent left open is finished as
`failed`. A run that fails isn't tried again. While one is in progress for a
workflow, `due` starts no other for it and says so. It skips a workflow whose
manifest check_workflow.py refuses, or whose state it can't read, with a line on
stderr, and still exits 0. It exits 1 when an agent couldn't start, the gateway
failed, an inbox couldn't be listed, or a lock or state file couldn't be opened
or written. When the agent can't be found, or the gateway fails before the run is
open, the firing isn't recorded and the next `due` tries it again. `--dry-run`
prints what it would start, or that it would wait for an open run or be refused,
and changes nothing here or in the gateway.

`due` saves a firing in progress before it opens the run, and again, with the run's
id, just before it starts the agent. When a kill or a power cut stops it, the next
`due` settles that firing first. If no run id was saved, the agent never started:
it closes the run that was opened, if any, and fires the trigger again. Otherwise
it never starts that firing again. It prints `finished <name>: ...` when the run
was recorded. While the run is open and its agent started less than 30 minutes ago,
it prints `waiting <name>: ...`, starts nothing for that workflow and looks again
next time. Otherwise it closes the run as `failed` if it's open and prints
`unfinished <name>: ...`, naming the run and its files, for a person to run by hand.
When the gateway is missing or fails at this, it says so on stderr, starts nothing
for that workflow and exits 1, and the next `due` tries again.

`invoke`, `at` and `finish` take one run through scripts/gateway.py, which gives
it a run id, takes each request once, allows one open run of a workflow at a
time and keeps the call log. A run left open is closed as abandoned when another
starts, once it's 12 hours old for a chat run and 30 minutes for any other.
`invoke` prints `run <id>`. It refuses for the reasons `show` gives for a mode,
a loop or schedule call with no --request, a request that's open or finished,
another open run, or a `pre:` hook that blocks. `at` runs the hooks before or
after a step: draft, gate, review or approve. `finish` closes the run, `done`
unless --outcome says `failed`, and writes its call-log line, which
`workflow_runs.py record --run <id>` needs. The hooks are loop.json's for
`workflows` or `workflows/<name>`, then the manifest's own `hooks` list. In a
linked checkout, as the loop's are, both come from the main folder's copies.
`invoke` and `due` start runs only from the factory's own workflows/ folder.
`at` and `finish` print nothing when they work. A refusal is one line on stderr
and exit 1, and an error one line and exit 2, each after a WARN line for every
hook that failed. Without scripts/gateway.py beside this file, these three say
so and exit 1, `due` refuses each run with that reason, and the other commands
work.

`due` writes each workflow's lock, what its triggers last fired for and any firing
in progress, in local-data/workflow-triggers/. It, `invoke`, `at` and `finish` write what the
gateway keeps, in .loop/calls/. The other commands write nothing. Standard
library, scripts/check_workflow.py and scripts/gateway.py only, Python 3.9+.

From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory
"""
import argparse
import fnmatch
import hashlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
from contextlib import contextmanager
from datetime import datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TRIGGER_STATE = ROOT / "local-data" / "workflow-triggers"
RUN_TIMEOUT = 1800  # seconds a run `due` starts may take, as long as the drafting agent gets
RUN_MARK = "SANVIO_WORKFLOW_RUN"  # set by `due` for the agent it starts, to its run's id: nobody is watching that run
INBOX_RUNS = 24  # inbox runs `due` starts for one workflow in any 24 hours, so dropped files can't spend without limit
CHAT_TIMEOUT = 12 * 3600  # seconds a chat run may stay open before another run takes it as forgotten: its approver may
# be slow to answer, and a second run would draft the same work again. The other doors keep the gateway's 30 minutes.
STILL = 60  # seconds an inbox file must have been left alone, so one still being saved isn't drafted half written
HANDOFF_BYTES = 100 * 2**20  # a file bigger than this isn't taken as a hand-off: `due` reads each one whole to check it
CLOCK_BACK = timedelta(hours=2)  # a last firing further ahead than this is a wrong clock's: autumn's hour is one
WEEK = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
MODES = ("chat", "loop", "schedule")
STEPS = ("draft", "gate", "review", "approve")  # a run's steps, which the gateway runs hooks around
SHA = re.compile(r"^[0-9a-f]{40}$")
PATH_KEYS = ["inputs", "output", "standard", "skill", "gate", "reviewer", "template", "blueprint"]


def read_manifest(path):
    """(manifest, None), or (None, why it can't be read)."""
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as err:
        return None, "{} can't be read: {}".format(path, err)
    if not isinstance(manifest, dict):
        return None, "{} isn't a JSON object".format(path)
    return manifest, None


def facets_file(folder):
    """The facets file for the workflows in folder: its own facets.json, else the factory's."""
    own = Path(folder) / "facets.json"
    return own if own.is_file() else ROOT / "workflows" / "facets.json"


def read_facets(path):
    """(facets, None), or (None, why the facets file can't be used), in one line.

    facets maps each facet's name to {"description", "required", "values": {value: description}}. A missing
    required means optional."""
    try:
        facets = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as err:
        return None, "{} can't be read: {}".format(path, err)
    if not isinstance(facets, dict):
        return None, "{} isn't a JSON object".format(path)
    if not facets:
        return None, "{} declares no facets".format(path)
    for name, facet in facets.items():
        if not name.strip():
            return None, "{} has a facet with no name".format(path)
        if not isinstance(facet, dict):
            return None, '{}: facet "{}" isn\'t an object'.format(path, name)
        description = facet.get("description")
        if not isinstance(description, str) or not description.strip():
            return None, '{}: facet "{}" has no description'.format(path, name)
        if "required" in facet and not isinstance(facet["required"], bool):
            return None, '{}: facet "{}" has a required that isn\'t true or false'.format(path, name)
        values = facet.get("values")
        if not isinstance(values, dict) or not values:
            return None, '{}: facet "{}" has no values'.format(path, name)
        for value, said in values.items():
            if not value.strip():
                return None, '{}: facet "{}" has a value with no name'.format(path, name)
            if not isinstance(said, str) or not said.strip():
                return None, '{}: value "{}" of facet "{}" has no description'.format(path, value, name)
    return facets, None


def facets_of(manifest):
    """The manifest's facets as {name: value}, keeping only string values, in the manifest's order."""
    facets = manifest.get("facets")
    if not isinstance(facets, dict):
        return {}
    return {name: value for name, value in facets.items() if isinstance(value, str)}


def source_problem(manifest):
    """Why the manifest's `source` can't be trusted to update from, or None when it's absent or sound."""
    if "source" not in manifest:
        return None
    source = manifest["source"]
    if not isinstance(source, dict):
        return "its source isn't an object"
    repo = source.get("repo")
    if not isinstance(repo, str) or not repo.startswith("https://"):
        return "its source repo isn't an https:// URL"
    if "@" in repo:
        return "its source repo has an @ in it, and a source never carries credentials"
    if any(ch.isspace() for ch in repo) or len(repo) <= len("https://"):
        return "its source repo isn't an https:// URL"
    ref = source.get("ref")
    if not isinstance(ref, str) or not ref.strip() or ref.startswith("-"):
        return "its source ref isn't a branch name"
    where = source.get("path")
    if not isinstance(where, str) or not where.strip("/") or where.startswith("/") or "\\" in where:
        return "its source path isn't a folder inside the repo"
    if any(part in ("", ".", "..") for part in where.strip("/").split("/")):
        return "its source path isn't a folder inside the repo"
    commit = source.get("commit")
    if not isinstance(commit, str) or not SHA.match(commit):
        return "its source commit isn't a full 40-character lowercase sha"
    return None


def runs_of(manifest):
    runs = manifest.get("runs")
    return [r for r in runs if isinstance(r, str)] if isinstance(runs, list) else []


def bad_name(name):
    """True when name can't be one workflow folder's name in a folder of workflows: not a string, empty, ".", or
    holding /, \\, .. or :, so joining it to the folder could reach anywhere else (on Windows, C:x is a path on
    drive C)."""
    return (not isinstance(name, str) or name in ("", ".") or "/" in name or "\\" in name or ".." in name
            or ":" in name)


def next_of(manifest):
    """The names in the manifest's `next`, each once, in its order: empty when it has none, and None when it isn't
    a list of one or more workflow names. check_workflow.py names a None, and a chain is never walked through
    it."""
    if "next" not in manifest:
        return []
    names = manifest["next"]
    if not isinstance(names, list) or not names or any(bad_name(name) for name in names):
        return None
    return [name for number, name in enumerate(names) if name not in names[:number]]


def categories(value):
    """restricted_data as a set of categories: split on commas, spaces stripped, none the empty set. Only an
    exact match is the same category. None when it isn't a string, so each caller says what a missing one means."""
    if not isinstance(value, str):
        return None
    return {part.strip() for part in value.split(",") if part.strip() and part.strip() != "none"}


def sibling(where, name):
    """(manifest, None) for the workflow named name in the folder where, or (None, why there isn't one)."""
    if bad_name(name):
        return None, "{} isn't a workflow's name".format(name)
    path = Path(where) / name / "workflow.json"
    if not path.is_file():
        return None, "no workflow named {} in {}".format(name, where)
    return read_manifest(path)


def downstream(where, name, manifest):
    """Walk the chain down from the workflow name, whose manifest is given, through the `next` of each workflow
    beside it in where. Returns (manifests, steps, missing, retired, loops):

    manifests maps each name reached to its manifest, or None when it isn't a workflow that can be read. steps
    are the (sender, receiver) pairs where the receiver is a workflow that isn't retired, a loop's closing step
    included. missing and retired are the paths, lists of names from name, that end at a step that isn't a
    workflow or is retired; the walk stops there. loops are the paths that loop back, each from the step it
    returns to and ending on it again, each loop once. A step whose `next` has the wrong shape is walked no
    further: its own check names it."""
    manifests, steps, missing, retired, loops = {name: manifest}, [], [], [], []
    done, seen = set(), set()

    def visit(sender, path):
        for receiver in next_of(manifests[sender] or {}) or []:
            if receiver in path:
                loop = path[path.index(receiver):]
                start = loop.index(min(loop))
                key = tuple(loop[start:] + loop[:start])
                if key not in seen:
                    seen.add(key)
                    loops.append(loop + [receiver])
                steps.append((sender, receiver))
                continue
            if receiver not in manifests:
                manifests[receiver] = sibling(where, receiver)[0]
            if manifests[receiver] is None:
                missing.append(path + [receiver])
            elif manifests[receiver].get("status") == "retired":
                retired.append(path + [receiver])
            else:
                steps.append((sender, receiver))
                if receiver not in done:
                    visit(receiver, path + [receiver])
        done.add(sender)

    visit(name, [name])
    return manifests, steps, missing, retired, loops


def refusal(manifest, mode):
    """Why the workflow may not run in this mode, or None if it may."""
    if manifest.get("status") == "retired":
        return "it's retired"
    if mode not in runs_of(manifest):
        return "its runs don't list {}".format(mode)
    if mode == "schedule" and manifest.get("restricted_data") != "none":
        return "it touches restricted data ({}), so it never runs on a schedule".format(
            manifest.get("restricted_data", "not stated"))
    return None


def from_root(folder, value):
    """A manifest path, resolved against the workflow folder and written relative to ROOT."""
    target = os.path.normpath(os.path.join(str(folder), value))
    try:
        relative = Path(os.path.relpath(target, str(ROOT))).as_posix()
    except ValueError:
        # On Windows a folder on another drive has no path relative to ROOT, so it is written in full.
        relative = Path(target).as_posix()
    return relative + "/" if value.endswith("/") and not relative.endswith("/") else relative


def facet_filter(where, pairs):
    """([(name, value), ...] to keep, None), or (None, why the pairs can't be used) once they're checked against
    the facets file. Only the first = splits a pair, so a value may hold a space or an =."""
    wanted = []
    for pair in pairs:
        name, sep, value = pair.partition("=")
        if not sep or not name:
            return None, "--facet {} isn't NAME=VALUE".format(pair)
        wanted.append((name, value))
    facets, problem = read_facets(facets_file(where))
    if problem:
        return None, "--facet can't be used: {}".format(problem)
    for name, value in wanted:
        if name not in facets:
            return None, '--facet: "{}" isn\'t a declared facet; the facets are {}'.format(name, ", ".join(facets))
        allowed = facets[name]["values"]
        if value not in allowed:
            return None, '--facet: "{}" isn\'t a value of {}; its values are {}'.format(value, name, ", ".join(allowed))
    return wanted, None


def matches(manifest, wanted):
    """True when the manifest's facets hold every wanted pair."""
    facets = facets_of(manifest)
    return all(facets.get(name) == value for name, value in wanted)


def triggers_shown(name, manifest, state_folder):
    """The workflow's triggers, each with when it last fired, as one field for `list`: empty when it has none
    that are well formed. Read without the lock `due` holds, since save_state replaces the file in one step."""
    triggers = manifest.get("triggers")
    if not isinstance(triggers, list) or not triggers:
        return ""
    import check_workflow  # here, because check_workflow.py imports this file
    triggers = [entry for entry in triggers if not check_workflow.trigger_problem(entry)]
    if not triggers:
        return ""
    state, problem = read_state(state_folder / (name + ".json"))
    if problem:
        say("{}: when its triggers last fired is unknown: {}".format(name, problem), sys.stderr)
    shown = []
    for trigger in triggers:
        (kind, value), = trigger.items()
        label = "{} {}".format(kind, value)  # the key due_for records it under
        when = "last fired " + ("unknown" if problem else "never")
        if not problem and label in state["fired"]:
            why = state["unstarted"].get(label)
            said = {"seen": "not fired since", "refused": "last refused"}.get(why, "last fired")
            when = "{} {}".format(said, state["fired"][label].isoformat(" ", "minutes"))
        shown.append("{} ({})".format(" ".join(label.split()), when))
    return "; ".join(shown)


def list_workflows(where, pairs=None, state_folder=TRIGGER_STATE):
    wanted = []
    if pairs:
        wanted, problem = facet_filter(where, pairs)
        if problem:
            print(problem, file=sys.stderr)
            return 1
    manifests = sorted(p for p in where.glob("*/workflow.json") if p.is_file())
    if not manifests:
        print("no workflows in {}".format(where))
        return 0
    for path in manifests:
        manifest, problem = read_manifest(path)
        if problem:
            print(problem, file=sys.stderr)
            continue
        if not matches(manifest, wanted):
            continue
        facets = ",".join("{}={}".format(name, value) for name, value in facets_of(manifest).items())
        fields = [str(manifest.get("name", path.parent.name)), str(manifest.get("owner", "")),
                  str(manifest.get("status", "")), ",".join(runs_of(manifest)), facets]
        triggers = triggers_shown(path.parent.name, manifest, state_folder)
        print("\t".join(fields + [triggers] if triggers else fields))
    return 0


def show(where, name, mode):
    path = where / name / "workflow.json"
    if bad_name(name) or not path.is_file():
        print("no workflow named {} in {}".format(name, where), file=sys.stderr)
        return 1
    manifest, problem = read_manifest(path)
    if problem:
        print(problem, file=sys.stderr)
        return 1
    bad_source = source_problem(manifest)
    if bad_source:
        print("{} can't be shown: {}".format(name, bad_source), file=sys.stderr)
        return 1
    why = refusal(manifest, mode)
    if why:
        print("{} can't run --as {}: {}".format(name, mode, why), file=sys.stderr)
        return 1
    for key in PATH_KEYS:
        if isinstance(manifest.get(key), str) and manifest[key]:
            manifest[key] = from_root(path.parent, manifest[key])
    new = files_of_run(name, os.environ.get(RUN_MARK))
    if new:
        manifest["new_inputs"] = [manifest["inputs"].rstrip("/") + "/" + file for file in new]
    text = json.dumps(manifest, indent=2, ensure_ascii=False)
    try:
        text.encode(sys.stdout.encoding or "utf-8")
    except UnicodeEncodeError:  # such as a file's name on a Windows console: JSON's own escapes say the same
        text = json.dumps(manifest, indent=2)
    print(text)
    return 0


def files_of_run(name, run):
    """The names of the inbox files `due` started this run for, or [] when it wasn't started by one."""
    state, _ = read_state(TRIGGER_STATE / (name + ".json")) if run else (None, None)
    firing = state and state["firing"]
    return sorted(file for file, _, _ in firing["files"]) if firing and firing["run"] == run else []


def not_its_run(args):
    """Why the agent `due` started may not do this, or None. It has one run, already open: it opens no other, and
    steps through and closes only its own. Anyone else may."""
    run = os.environ.get(RUN_MARK)
    if not run or args.command not in ("due", "invoke", "at", "finish"):
        return None
    if args.command in ("due", "invoke"):
        return "an unattended run can't start another run"
    return None if args.run == run else "an unattended run can only step through and finish its own run"


def reach(start, edges):
    """Every name reached from start over edges ({name: [names]}), start left out unless a loop returns to it."""
    reached, waiting = set(), list(edges.get(start, []))
    while waiting:
        name = waiting.pop()
        if name not in reached:
            reached.add(name)
            waiting.extend(edges.get(name, []))
    return reached


def in_order(names, edges):
    """names in the order the work passes along edges, ties by name, and any it can't place (a loop and what
    follows it) last by name."""
    into = {name: 0 for name in names}
    for name in names:
        for receiver in edges.get(name, []):
            if receiver in into:
                into[receiver] += 1
    order, ready = [], sorted(name for name in names if into[name] == 0)
    while ready:
        name = ready.pop(0)
        order.append(name)
        for receiver in edges.get(name, []):
            if receiver in into:
                into[receiver] -= 1
                if into[receiver] == 0:
                    ready = sorted(ready + [receiver])
    return order + sorted(name for name in names if name not in order)


def chain(where, name):
    """Print the chain through the workflow name: what leads to it, it, and what it leads to."""
    if bad_name(name) or not (where / name / "workflow.json").is_file():
        print("no workflow named {} in {}".format(name, where), file=sys.stderr)
        return 1
    manifests = {}
    for path in sorted(p for p in where.glob("*/workflow.json") if p.is_file()):
        manifest, problem = read_manifest(path)
        if problem:
            if path.parent.name == name:
                print(problem, file=sys.stderr)
                return 1
            continue  # a workflow that can't be read is on no chain this can show; its check names it
        manifests[path.parent.name] = manifest
    edges = {sender: [r for r in next_of(manifest) or [] if r in manifests]
             for sender, manifest in manifests.items()}
    back = {receiver: [] for receiver in manifests}
    for sender, receivers in edges.items():
        for receiver in receivers:
            back[receiver].append(sender)
    for step in in_order(reach(name, back) | {name} | reach(name, edges), edges):
        manifest = manifests[step]
        print("\t".join([step, str(manifest.get("owner", "")), str(manifest.get("approves", "")),
                         ",".join(runs_of(manifest))]))
    return 0


class InProgress(Exception):
    """A live process holds the workflow's lock."""


def lock_file(path):
    """The open file at path, locked for this process until it's closed, or InProgress, at once, while another
    process holds it. The OS lets the lock go when its process ends, however it ends, so there's no pid to read
    and nothing stale to clear; the file itself stays. As FileLock in scripts/loop.py, which an install of the
    workflows alone doesn't have."""
    try:
        import fcntl
    except ImportError:  # Windows
        fcntl = None
        import msvcrt
    handle = open(path, "a", encoding="utf-8")
    try:
        if fcntl is not None:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            handle.seek(0)  # the lock covers one byte from here
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    except (BlockingIOError, PermissionError):  # held: flock raises the first, msvcrt the second
        handle.close()
        raise InProgress()
    except OSError:
        handle.close()
        raise
    return handle


def latest_time(schedule, now):
    """The schedule's most recent time at or before now, for one of the forms check_workflow.py allows."""
    days, clock = schedule.split(" ")
    hour, minute = clock.split(":")
    if days == "hourly":
        latest = now.replace(minute=int(minute), second=0, microsecond=0)
        return latest if latest <= now else latest - timedelta(hours=1)
    on = {"daily": WEEK, "weekdays": WEEK[:5]}.get(days) or days.split(",")
    # Seven days back, not six: on a Monday before its time, a mon schedule's latest is last Monday's.
    times = (datetime.combine(now.date() - timedelta(days=back), time(int(hour), int(minute))) for back in range(8))
    return next(at for at in times if at <= now and WEEK[at.weekday()] in on)


def link_in(folder):
    """The first link anywhere in the inputs folder, by its path there, or None. An agent reads everything in inputs,
    so a link put there could lead it to a file nobody meant it to have. Inputs itself may be one: its owner made it."""
    def stop(err):
        raise err

    def is_junction(path):  # Windows' other link: islink says no to it, and os.path.isjunction needs Python 3.12
        try:
            tag = getattr(os.lstat(path), "st_reparse_tag", None)
        except FileNotFoundError:
            return False  # gone since the folder was listed, as a sync tool's temporary file goes
        return tag is not None and tag == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0)

    for base, folders, files in os.walk(str(folder), onerror=stop) if folder.is_dir() else ():
        for name in sorted(folders + files):
            path = os.path.join(base, name)
            if os.path.islink(path) or is_junction(path):
                return os.path.relpath(path, str(folder))
    return None


def new_files(inputs, glob, taken, now):
    """The files in the inputs folder that match the glob and aren't in taken, as a set of (name, size, modified
    time in nanoseconds). As in a shell, case counts, and a dot-file matches only a glob that starts with a dot. One
    changed in the last STILL seconds is left for a later look."""
    found = set()
    for path in inputs.iterdir():
        if not fnmatch.fnmatchcase(path.name, glob) or (path.name.startswith(".") and not glob.startswith(".")):
            continue
        try:
            if path.is_file():
                info = path.stat()
                # Either side of now, since a file share's clock can be a little ahead. One dated further on isn't held.
                if abs(now.timestamp() - info.st_mtime) >= STILL:
                    found.add((path.name, info.st_size, info.st_mtime_ns))
        except FileNotFoundError:
            pass  # gone since the folder was listed
    return found - taken


def checked(value, kind):
    """value when it's a kind, and a string isn't empty, else ValueError."""
    if not isinstance(value, kind) or value == "":
        raise ValueError(kind.__name__)
    return value


def local_time(value):
    """The local time a state file holds as text, with no time zone, else TypeError or ValueError."""
    when = datetime.fromisoformat(value)
    if when.tzinfo is not None:
        raise ValueError("a time zone")
    return when


def not_handed_on(where, name, inputs, files, records):
    """Those of files that are named as a hand-off, whatever the case, and that no hand-off on record made as they are
    now. The name alone proves nothing: whoever can write to the inbox picks it, and a hand-off is taken as approved.
    A sender is a workflow in where that has this one in its `next`, one whose `next` can't be read, so a mistake there
    lets nothing in, or one that has handed something on to this one before."""
    made, senders = {}, set()
    try:
        lines = (records / (name + ".jsonl")).read_bytes().splitlines()
    except FileNotFoundError:
        lines = []
    for raw in lines:
        try:
            entry = json.loads(raw)
        except ValueError:
            continue
        if isinstance(entry, dict) and entry.get("kind") == "handoff" and entry.get("to") == name:
            made.setdefault(Path(str(entry.get("path"))).name, set()).add(str(entry.get("sha256")))
            senders.add(str(entry.get("from")))
    for path in where.glob("*/workflow.json"):
        manifest, _ = read_manifest(path)
        names = next_of(manifest) if manifest is not None else None
        if names is None or name in names:
            senders.add(path.parent.name)
    starts = tuple("from-{}-".format(sender).lower() for sender in senders)
    # Only a file with a recorded name is read at all, so what anyone else drops here costs nothing to refuse.
    return {file for file in files if file[0].lower().startswith(starts) and (
        file[0] not in made or digest_of(inputs / file[0]) not in made[file[0]])}


def digest_of(path):
    """The file's SHA-256, or None when it can't be read or is too big to have been handed on."""
    found = hashlib.sha256()
    try:
        with open(path, "rb") as data:
            if os.fstat(data.fileno()).st_size > HANDOFF_BYTES:
                return None
            for chunk in iter(lambda: data.read(1 << 20), b""):
                found.update(chunk)
    except OSError:
        return None
    return found.hexdigest()


def file_set(value):
    """The set of (name, size, modified time) a state file holds as a list, else TypeError or ValueError."""
    return {(checked(name, str), checked(size, int), checked(modified, int))
            for name, size, modified in checked(value, list)}


def firing_from(data):
    """The firing in progress a state file holds, else KeyError, TypeError or ValueError. Its run and the time its
    agent was about to start are saved together, so one without the other is malformed."""
    firing = {"trigger": checked(data["trigger"], str), "request": checked(data["request"], str),
              "files": file_set(data["files"]), "at": local_time(data["at"]), "run": None, "started": None}
    if "run" in data or "started" in data:
        firing.update(run=checked(data["run"], str), started=local_time(data["started"]))
    return firing


def read_state(path):
    """(state, None), or (None, why it can't be used). state is {"fired": {trigger: when it last fired}, "taken":
    {(name, size, modified time)}, "firing": the firing in progress or None, as firing_from gives it, "spent":
    {trigger: [the request ids of its firings that never started an agent]}, "inbox_runs": [when each inbox run of
    the last day started], "unstarted": {trigger: "seen" or "refused", when no run came of its time in fired}}, empty
    only when there's no file: reading a bad one as empty would run every old input again."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"fired": {}, "taken": set(), "firing": None, "spent": {}, "inbox_runs": [], "unstarted": {}}, None
    except (OSError, ValueError) as err:
        return None, "{} can't be read: {}".format(path, err)
    try:
        return {"fired": {trigger: local_time(when) for trigger, when in data["fired"].items()},
                "taken": file_set(data["taken"]),
                "firing": firing_from(data["firing"]) if "firing" in data else None,
                "spent": {trigger: [checked(request, str) for request in checked(requests, list)]
                          for trigger, requests in data.get("spent", {}).items()},
                "inbox_runs": [local_time(when) for when in checked(data.get("inbox_runs", []), list)],
                "unstarted": {trigger: checked(why, str) for trigger, why in data.get("unstarted", {}).items()}}, None
    except (AttributeError, KeyError, TypeError, ValueError):
        return None, "{} isn't a record of what its triggers last fired for".format(path)


def save_state(path, state):
    """Replace the workflow's state in one step, so a reader never sees half a file, or remove the file when there's
    nothing to keep. Only under its lock."""
    if not any(state.values()):
        path.unlink(missing_ok=True)
        return
    data = {"fired": {trigger: when.isoformat() for trigger, when in state["fired"].items()},
            "taken": sorted(state["taken"])}
    firing = state["firing"]
    if firing:
        data["firing"] = {"trigger": firing["trigger"], "request": firing["request"],
                          "files": sorted(firing["files"]), "at": firing["at"].isoformat()}
        if firing["run"]:
            data["firing"].update(run=firing["run"], started=firing["started"].isoformat())
    if state["spent"]:
        data["spent"] = state["spent"]
    if state["inbox_runs"]:
        data["inbox_runs"] = [when.isoformat() for when in state["inbox_runs"]]
    if state["unstarted"]:
        data["unstarted"] = state["unstarted"]
    temporary = path.with_name(path.name + ".tmp")
    with open(temporary, "w", encoding="utf-8") as out:
        out.write(json.dumps(data, indent=2) + "\n")
        out.flush()
        os.fsync(out.fileno())  # or a power cut could keep the new name and lose what's in it
    os.replace(temporary, path)
    if os.name != "nt":  # and the name itself, or the state before this one could come back. Windows can't do this
        folder = os.open(str(path.parent), os.O_RDONLY)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)


def say(text, out=None):
    """Print text as one line, at once: a cron log is read while a later run is still going. A character the output
    has no code for, as a log on Windows may not, is escaped: an error here would stop every later workflow too."""
    out = out or sys.stdout
    line = " ".join(text.split())
    if getattr(out, "encoding", None):
        line = line.encode(out.encoding, "backslashreplace").decode(out.encoding)
    print(line, file=out, flush=True)


def files_named(firing):
    """" Its files: ..." for a line about a firing that had some, else nothing. Quoted, since whoever put a file in the
    inbox chose its name, and the line names a command to run."""
    return " Its files: {}.".format(", ".join(json.dumps(entry[0]) for entry in sorted(firing["files"]))
                                    ) if firing["files"] else ""


def due(where, state_folder, agent, clock, timeout=RUN_TIMEOUT, dry_run=False):
    """Start one run for each due trigger of each workflow in where, one at a time, and return the exit code.
    agent is the command that takes -p and a prompt, and clock() gives the local time, with no time zone. One
    workflow's problem never stops the next."""
    import check_workflow  # here, because check_workflow.py imports this file
    ok = True
    for path in sorted(p for p in where.glob("*/workflow.json") if p.is_file()):
        folder = path.parent
        try:
            manifest, problem = read_manifest(path)
            problems = [problem] if problem else check_workflow.check_manifest(folder, manifest)
            if problems:
                if stopped_firing(state_folder, folder.name):
                    problems.append("a run an earlier `due` was stopped partway through waits for that to be fixed")
                say("skipped {}: {}".format(folder.name, "; ".join(problems)), sys.stderr)
            elif manifest.get("triggers") or stopped_firing(state_folder, folder.name):
                ok = due_for(folder, manifest, state_folder, agent, clock, timeout, dry_run) and ok
        except InProgress:
            say("{}: a run is in progress, so nothing was started".format(folder.name))
        except OSError as err:
            say("stopped at {}: {}".format(folder.name, err), sys.stderr)
            ok = False
    return 0 if ok else 1


def stopped_firing(state_folder, name):
    """Whether a `due` was stopped partway through a firing of the workflow. It's still settled, and so said, once the
    workflow has no triggers left."""
    state, _ = read_state(state_folder / (name + ".json"))
    return bool(state and state["firing"])


def due_for(folder, manifest, state_folder, agent, clock, timeout, dry_run):
    """due for one workflow, holding its lock throughout: False when an agent couldn't be started or the gateway
    failed. The state is read only under the lock, so what another `due` has just fired isn't fired again."""
    name = folder.name
    lock, state_path = state_folder / (name + ".lock"), state_folder / (name + ".json")
    if not dry_run:
        state_folder.mkdir(parents=True, exist_ok=True)
    handle = None if dry_run and not lock.exists() else lock_file(lock)  # a dry run creates no lock
    try:
        state, problem = read_state(state_path)
        if problem:
            say("skipped {}: {}".format(name, problem), sys.stderr)
            return True
        now, ok = clock(), True  # recorded as the firing's time, so a time that passes during a run still fires
        records = state_folder.with_name("workflow-runs")

        def save(firing=None):
            """Save the state with this firing in progress, or with none. One with a run is about to start its agent."""
            state["firing"] = firing
            if firing and firing["run"] and firing["trigger"].startswith("inbox "):
                state["inbox_runs"].append(firing["started"])
            if not dry_run:
                save_state(state_path, state)

        stopped = state["firing"]
        if stopped:
            settled, ok = settle(name, manifest, state, save, records, now, dry_run)
            if not settled:
                return ok
        inputs = folder / manifest["inputs"]
        for trigger in manifest.get("triggers") or []:
            # Looked at for each trigger: the one before it may have taken half an hour.
            link, moment = link_in(inputs), clock()
            if link:
                # Quoted, since whoever put it there chose its name.
                say("skipped {}: its inputs hold a link, {}, which could lead the agent to a file nobody meant it to "
                    "have. Take it out, or put the file itself there".format(name, json.dumps(link)), sys.stderr)
                return False
            (kind, value), = trigger.items()
            label = "{} {}".format(kind, value)
            files = set()
            if kind == "inbox":
                # Listed before the run starts, so a file that lands during it is still new to the next one.
                files = new_files(inputs, value, state["taken"], moment)
                forged = not_handed_on(folder.parent, name, inputs, files, records)
                if forged:
                    # Quoted, for the same reason as a link. The others still run.
                    say("skipped a file in {}: {}: {}{} is named as a hand-off, and no hand-off on record made it as it "
                        "is now. If you've checked it's approved, save it under a name that doesn't start with from-, "
                        "and run the workflow on it by hand".format(name, label, json.dumps(min(forged)[0]), (
                            " (and {} more)".format(len(forged) - 1) if len(forged) > 1 else "")), sys.stderr)
                    files, ok = files - forged, False
                if not files:
                    continue
                # A time ahead of now is from a clock since set back, and holds nothing up.
                state["inbox_runs"] = [at for at in state["inbox_runs"] if moment - timedelta(days=1) < at <= moment]
                if len(state["inbox_runs"]) >= INBOX_RUNS:
                    say("waiting {}: {}: {} inbox runs started in the last day, the most `due` starts. Its new files "
                        "wait until {}".format(name, label, INBOX_RUNS, (
                            min(state["inbox_runs"]) + timedelta(days=1)).isoformat(" ", "minutes")))
                    continue
            elif label in state["fired"] and state["fired"][label] - now > CLOCK_BACK:
                say("counting {}: {} from now: it last fired at {}, which is still to come, so this computer's clock "
                    "was ahead then".format(name, label, state["fired"][label].isoformat(" ", "minutes")))
                del state["fired"][label]  # a first sighting again
            elif label in state["fired"] and latest_time(value, now) <= state["fired"][label]:
                continue
            unstarted = "seen"  # a schedule's first sighting, only recorded
            if kind == "inbox" or label in state["fired"]:
                unstarted = None
                if dry_run:
                    line, used = would_start(name, manifest, label, stopped)
                    ok = ok and line is not None
                    if line:
                        say(line)
                    if not used:
                        continue
                else:
                    # A schedule's own slot, so the gateway refuses a repeat even if this state is lost. An inbox has
                    # no slot, and a file's time could be one an earlier run used, which would refuse a new file.
                    when = now if kind == "inbox" else latest_time(value, now)
                    request = request_id(name, label, when, state["spent"].get(label, []))
                    line, used, worked = fire(folder, manifest, {
                        "trigger": label, "request": request, "files": files, "at": now, "run": None,
                        "started": None}, save, agent, clock, timeout, records)
                    ok = ok and worked
                    if line:
                        say(line)  # before the save that uses the firing up, so a stop between them can't hide it
                    if not used:
                        if state["firing"]:
                            if state["firing"]["run"]:  # opened, but its agent couldn't start: not a run that counts
                                state["spent"].setdefault(label, []).append(request)
                                if kind == "inbox":
                                    state["inbox_runs"].pop()
                            save()
                        continue
                    if not state["firing"]["run"]:  # used up with no run opened
                        unstarted = "refused"
            use_up(state, label, now, files, unstarted)
            save()
        return ok
    finally:
        if handle is not None:
            handle.close()


def use_up(state, label, when, files, unstarted=None):
    """Count the trigger as fired at this time, and these files as taken. unstarted says why no run came of it, for
    `list`: "seen", a schedule's first sighting, or "refused"."""
    state["fired"][label] = when
    state["taken"] |= files
    state["spent"].pop(label, None)
    state["unstarted"].pop(label, None)
    if unstarted:
        state["unstarted"][label] = unstarted


def would_start(name, manifest, label, stopped):
    """(the line for what `due` would do with this firing, whether it would be used up), for a dry run. The line is
    None when the open runs can't be read, which is said on stderr. stopped is a firing settle has dealt with: its run
    would be closed by now. A hook that would block the run isn't run, so it isn't known."""
    why = refusal(manifest, "schedule")
    if why:
        return "would refuse {}: {}: {}".format(name, label, why), True
    if no_gateway() is None:
        import gateway  # here, as in through_gateway
        try:
            now, runs = gateway.clock(), gateway.read_state(name)["open"].items()  # without its lock, as in settle
            left = next((run for run, entry in runs
                         if now - datetime.fromisoformat(entry["started"]) <= timedelta(seconds=entry["timeout"])
                         and not (stopped and entry["request"] == stopped["request"])), None)
        except Exception as err:
            say(gateway_error("reading the open runs", name, err), sys.stderr)
            return None, False
        if left:
            return "would wait to start {}: {}: {} is already open: {}".format(name, label, name, left), False
    return "would start {}: {}".format(name, label), True


def request_id(name, label, when, spent):
    """The request id of the trigger's firing at this time: a numbered one while the plain one is spent, since the
    gateway takes each id once."""
    plain = request = "{}:{}@{}".format(name, label, when.isoformat())
    number = 1
    while request in spent:
        number += 1
        request = "{}#{}".format(plain, number)
    return request


def settle(name, manifest, state, save, records, now, dry_run):
    """Deal with the firing an earlier `due` was stopped partway through, before anything else is fired. Returns
    (whether that's done, whether nothing went wrong). With no run saved its agent never started, so the trigger may
    fire again. With one it's never fired again: the agent finished it, may still be on it, which leaves it for the
    next `due`, or was lost, which a person is told. A dry run changes only the state it's given, and closes no run."""
    firing = state["firing"]
    label, run = firing["trigger"], firing["run"]
    left = None
    if run and recorded(records, name, run):  # so this needs no gateway
        line = "finished {}: {}: run {} was recorded, though the `due` that started it was stopped".format(
            name, label, run)
    else:
        missing = no_gateway()
        if missing:
            say("couldn't settle {}: {}: {}".format(name, label, missing), sys.stderr)
            return False, False
        import gateway  # here, as in through_gateway
        try:
            # Read without its lock, which would make a file on a dry run: the gateway replaces its state in one step.
            left = next((other for other, entry in gateway.read_state(name)["open"].items()
                         if (other == run if run else entry["request"] == firing["request"])), None)
        except Exception as err:
            say(gateway_error("reading the open runs", name, err), sys.stderr)
            return False, False
        if run and left and now - firing["started"] < timedelta(seconds=RUN_TIMEOUT):
            say("waiting {}: {}: run {} was started at {} by a `due` that was stopped, and its agent may still be "
                "working".format(name, label, run, firing["started"].isoformat(" ", "minutes")))
            return False, True
        if left and not dry_run and not close_run(left):
            return False, False
        line = None
        if run:
            line = ("unfinished {}: {}: `due` was stopped once run {} was ready for its agent, and the run was never "
                    "recorded, so it is not tried again.{} Look in the workflow's output for a draft, then run it by "
                    "hand: {}".format(name, label, run, files_named(firing), by_hand(name)))
    if run:
        would = "would {}mark the firing used and print: ".format("close its run, " if left else "")
        say((would if dry_run else "") + line)  # before the save that uses the firing up, as in due_for
        use_up(state, label, firing["at"], firing["files"])
    else:
        state["spent"].setdefault(label, []).append(firing["request"])
        if label not in ["{} {}".format(*item) for trigger in manifest.get("triggers") or []
                         for item in trigger.items()]:
            say("{} {}: {}: `due` was stopped before its agent started, and the workflow no longer has that "
                "trigger".format("would drop" if dry_run else "dropped", name, label))
        elif dry_run:
            say("would {}fire {} again if it's still due: {}: `due` was stopped before its agent started".format(
                "close run {} and ".format(left) if left else "", name, label))
    save()
    return True, True


def close_run(run):
    """Finish the run as failed if it's still open. False when the gateway couldn't, which is said on stderr."""
    import gateway
    try:
        gateway.finish(run, "failed")
    except gateway.Refused:
        pass  # already closed, as run-workflow does before it records a run
    except Exception as err:
        say(gateway_error("finish", run, err), sys.stderr)
        return False
    return True


def fire(folder, manifest, firing, save, agent, clock, timeout, records):
    """Open one firing's run through the gateway, run the agent on it, and close it if the agent left it open.
    Returns (the line for stdout or None, whether the firing is used up, whether nothing went wrong). It isn't
    used up when the agent never started, or when another run of the workflow is open, so the next `due` tries it
    again. save(firing) records the firing in progress, before the run is opened and again just
    before the agent starts, for settle to read after a stop. An OSError from either is raised with no agent
    started. After that no gateway error is raised from here, so the caller always gets to record the firing."""
    name, label = folder.name, firing["trigger"]

    def cant_start(why):
        say("couldn't start {}: {}: {}. Set SANVIO_WORKFLOW_AGENT to the agent's full path".format(
            name, label, why), sys.stderr)

    # The agent runs from ROOT, so a relative path to it is taken from there.
    program = shutil.which(str(ROOT / agent[0])) if os.path.dirname(agent[0]) else on_path(agent[0])
    if program is None:
        cant_start("there's no program {}".format(agent[0]))
        return None, False, False
    missing = no_gateway()
    if missing:
        say("couldn't start {}: {}: {}".format(name, label, missing), sys.stderr)
        return None, False, False
    import gateway  # here, as in through_gateway
    save(firing)
    try:
        run = open_run(folder, manifest, "schedule", firing["request"])
    except gateway.Refused as why:
        if str(why).startswith(name + " is already open: "):  # it ends, so the firing waits for it (Pat, 2026-12-26)
            return "waiting {}: {}".format(name, why), False, True
        return "refused {}: {}".format(name, why), True, True
    except Exception as err:
        say(gateway_error("invoke", name, err), sys.stderr)
        return None, False, False
    try:
        save(dict(firing, run=run, started=clock()))
    except OSError:
        close_run(run)  # no agent starts, and the state still says so, so the next `due` fires this again
        raise
    line, used, worked = None, True, True
    try:
        with gateway.during(run):  # its during: hooks, beside the agent
            ended = run_agent([os.path.abspath(program)] + agent[1:], name, run, timeout, records)
        line = "started {}: {}: {}{}".format(
            name, label, ended, "." + files_named(firing) if ended.startswith("FAILED") and firing["files"] else "")
    except NotStarted as err:
        cant_start(err)
        used, worked = False, False
    except Exception as err:  # from the hooks beside the agent
        say(gateway_error("during", run, err), sys.stderr)
        worked = False
    closed = close_run(run)  # or it would hold the workflow until its timeout
    return line, used, worked and closed


def on_path(name):
    """The program's path from PATH, or None. shutil.which looks in the current folder first on Windows before Python
    3.12, whatever PATH says, so there each folder is looked in here."""
    if os.name != "nt":
        return shutil.which(name)
    endings = os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(";")
    if name.lower().endswith(tuple(ending.lower() for ending in endings if ending)):
        endings = [""]
    paths = (os.path.join(folder, name + ending) for folder in os.environ.get("PATH", "").split(";")
             if os.path.isabs(folder) for ending in endings)
    return next((path for path in paths if os.path.isfile(path)), None)


@contextmanager
def term_as_exit():
    """While the agent runs, a SIGTERM (launchd, or a shutdown) or a SIGHUP (a closed terminal) ends `due` the way
    Ctrl-C does, so the agent, in a process group of its own, is ended first. A second signal, or a second Ctrl-C,
    doesn't cut that short."""
    before = {}

    def stop(signum, frame):
        for each in before:
            signal.signal(each, signal.SIG_IGN)
        if signum == signal.SIGINT:
            raise KeyboardInterrupt()
        raise SystemExit(128 + signum)

    try:
        for each in (signal.SIGINT, signal.SIGTERM, getattr(signal, "SIGHUP", None)):
            if each is not None and signal.getsignal(each) != signal.SIG_IGN:  # nohup asks for it to be ignored
                before[each] = signal.signal(each, stop)
    except ValueError:  # not the main thread: leave signals as they are
        pass
    try:
        yield
    finally:
        for each, handler in before.items():
            signal.signal(each, handler)


class NotStarted(Exception):
    """The system couldn't start the agent, so it did nothing."""


def run_agent(agent, name, run, timeout, records):
    """Run the workflow as run-workflow does on a schedule, on the run `due` opened, and return how it ended: a run
    whose id isn't in its records failed, whatever the agent's exit code. NotStarted when the agent can't be
    started. What it prints is discarded: it could put an input's text in cron's log. RUN_MARK tells the scripts it
    calls that nobody is watching. Stopping it stops everything it started."""
    import hooks  # here, as gateway is: only a factory with both gets this far
    with term_as_exit():
        try:
            done = subprocess.Popen(
                agent + ["-p", "/run-workflow {} --as schedule --run {}".format(name, run)], cwd=str(ROOT),
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                env=dict(os.environ, **{RUN_MARK: run}), **hooks.own_group())
        except OSError as err:
            raise NotStarted(err)
        try:
            if hasattr(hooks, "finish"):  # on Windows it lets a Ctrl-C through, and an older core lacks it
                hooks.finish(done, timeout=timeout)
            else:
                done.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            hooks.end_group(done.pid)
            done.wait()
            return "FAILED, the agent was stopped after {} seconds, and this run is not tried again".format(timeout)
        except BaseException:
            hooks.end_group(done.pid)
            done.wait()
            raise
    if done.returncode:
        return "FAILED, the agent exited {}, and this run is not tried again".format(done.returncode)
    if not recorded(records, name, run):
        return ("FAILED, the agent exited 0 but recorded no run, most often because it was refused a tool it needs, "
                "and this run is not tried again. To see why, run it by hand and see what it "
                "asks for: " + by_hand(name))
    return "the agent exited 0 and recorded the run"


def by_hand(name):
    """The command a person runs after a failed run. No -p, so the agent asks them for a tool that isn't allowed, where
    an unattended run is refused it. No --run: that one is closed by the time anyone reads this."""
    return "claude \"/run-workflow {} --as schedule\"".format(name)


def recorded(records, name, run):
    """Whether workflow_runs.py has recorded this run of the workflow. As its read_records, which can't be used
    here because it imports this file: a line that isn't JSON is left out, and so is a hand-off's, which names a
    run and isn't one's record. False when the file isn't there or can't be read."""
    try:
        lines = (records / (name + ".jsonl")).read_bytes().splitlines()
    except OSError:
        return False
    for raw in lines:
        try:
            entry = json.loads(raw)
        except ValueError:
            continue
        if isinstance(entry, dict) and entry.get("run") == run and entry.get("kind") != "handoff":
            return True
    return False


def no_gateway():
    """Why this factory can't take a run through the gateway, or None when its files are beside this one."""
    for name in ("gateway.py", "hooks.py"):  # the second is the gateway's own import
        if not Path(__file__).resolve().with_name(name).is_file():
            return "the factory's core needs the skeleton's scripts/{} (its release of 2026-12-21 or later)".format(name)
    return None


def open_run(folder, manifest, mode, request, parent=None):
    """Open a run of the workflow in folder through the gateway and return its id, or raise what the gateway does.
    Called only when no_gateway() is None."""
    import gateway
    return gateway.invoke("workflows", folder.name, mode, request, parent,
                          timeout=CHAT_TIMEOUT if mode == "chat" else gateway.TIMEOUT,
                          policy=lambda job, door: refusal(manifest, door), steps=STEPS,
                          job_hooks=own_hooks(folder, manifest), folder=str(folder))


def own_hooks(folder, manifest):
    """The workflow's own hooks. In a checkout linked to another folder, as the loop's are, they're the ones in that
    main folder's copy of the workflow, with a WARN line when this checkout's differ."""
    import gateway
    here = manifest.get("hooks")
    if not hasattr(gateway, "MAIN"):
        if (ROOT / ".git").is_file():
            raise gateway.Refused("a linked checkout needs the skeleton's newer scripts/gateway.py, which finds the "
                                  "main folder's hooks")
        return here
    main = gateway.MAIN
    if main is None or main == ROOT or ROOT not in folder.parents:
        return here  # with no main folder to be found, the gateway refuses the run itself
    where, reviewed = main / folder.relative_to(ROOT).parent, {}
    if (where / folder.name / "workflow.json").exists():  # one that's new on this branch has no reviewed hooks
        reviewed, problem = sibling(where, folder.name)
        if problem:
            raise gateway.Refused("the main folder's copy of {}: {}".format(folder.name, problem))
    hooks = reviewed.get("hooks")
    if hooks != here:
        say("WARN {}: its hooks differ from the main folder's, so the main folder's are used".format(folder.name),
            sys.stderr)
    return hooks


def gateway_error(command, subject, err):
    """The line for an error from the gateway: its own line when it named the step, else the error's kind and never
    its text, as the gateway names its own."""
    import gateway
    if isinstance(err, gateway.Failed):
        return str(err)
    # Such as a state file that can't be read, which the gateway lets through.
    return "the gateway failed at {} for {}: {}".format(command, subject, type(err).__name__)


def not_ours(where):
    """Why a run can't start from the folder of workflows where, or None when it's the factory's own. Its manifests
    are the ones a person reviewed, and a manifest's hooks are commands."""
    if where != (ROOT / "workflows").resolve():
        return "a run starts only from the factory's own workflows/ folder, not {}".format(where)
    return None


def through_gateway(args):
    """Run `invoke`, `at` or `finish` through scripts/gateway.py, and return the exit code: 1 when it's refused, 2
    on an error."""
    missing = no_gateway()
    if missing:
        say("{} can't run: {}".format(args.command, missing), sys.stderr)
        return 1
    import gateway  # here, because a smaller factory's core may not have it, and the other commands don't need it
    try:
        if args.command == "invoke":
            where = Path(args.dir).resolve()
            if not_ours(where):
                raise gateway.Refused(not_ours(where))
            manifest, problem = sibling(where, args.name)
            if problem:
                raise gateway.Refused(problem)
            say("run " + open_run(where / args.name, manifest, args.mode, args.request, args.parent))
        elif args.command == "at":
            gateway.at(args.run, args.point)
        else:
            gateway.finish(args.run, args.outcome)
    except gateway.Refused as why:
        say(str(why), sys.stderr)
        return 1
    except Exception as err:
        say(gateway_error(args.command, args.name if args.command == "invoke" else args.run, err), sys.stderr)
        return 2
    return 0


def main(argv):
    parser = argparse.ArgumentParser(description="List the workflows, show one that may run in a given mode, start "
                                                 "the runs that are due, or open and close a run through the gateway.")
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="one line per workflow: name, owner, status, runs, facets, and any "
                                                "triggers with when each last fired")
    listing.add_argument("--dir", default=str(ROOT / "workflows"), help="the folder of workflows")
    listing.add_argument("--facet", action="append", default=[], metavar="NAME=VALUE",
                         help="only the workflows with this facet value; repeat it to match every pair")
    showing = commands.add_parser("show", help="print a workflow's manifest, or why it may not run")
    showing.add_argument("name")
    showing.add_argument("--dir", default=str(ROOT / "workflows"), help="the folder of workflows")
    showing.add_argument("--as", dest="mode", choices=MODES, default="chat", help="how it was started")
    chaining = commands.add_parser("chain", help="the chain through a workflow: name, owner, approves, runs")
    chaining.add_argument("name")
    chaining.add_argument("--dir", default=str(ROOT / "workflows"), help="the folder of workflows")
    starting = commands.add_parser("due", help="start every run a workflow's triggers make due, from cron or launchd")
    starting.add_argument("--dir", default=str(ROOT / "workflows"),
                          help="the folder of workflows; another one than the factory's own only with --dry-run")
    starting.add_argument("--dry-run", action="store_true", help="print what would start, and start and record nothing")
    opening = commands.add_parser("invoke", help="open a run through the gateway and print its id, or refuse")
    opening.add_argument("name")
    opening.add_argument("--as", dest="mode", choices=MODES, required=True, help="how it was started")
    opening.add_argument("--request", help="what asked for it, taken once; a loop or schedule run needs one")
    opening.add_argument("--parent", help="the run that handed this one its input")
    opening.add_argument("--dir", default=str(ROOT / "workflows"), help="the folder of workflows, which has to be "
                                                                        "the factory's own")
    stepping = commands.add_parser("at", help="run the hooks before or after one of an open run's steps")
    stepping.add_argument("run")
    stepping.add_argument("point", help="pre: or post: one of " + ", ".join(STEPS))
    closing = commands.add_parser("finish", help="close an open run and write its call-log line")
    closing.add_argument("run")
    closing.add_argument("--outcome", choices=("done", "failed"), default="done")
    args = parser.parse_args(argv)
    why = not_its_run(args)
    if why:
        say("{} is refused: {}".format(args.command, why), sys.stderr)
        return 1
    if args.command in ("invoke", "at", "finish"):
        return through_gateway(args)
    where = Path(args.dir).resolve()
    if args.command == "due":
        if not args.dry_run and not_ours(where):
            say(not_ours(where), sys.stderr)
            return 1
        return due(where, TRIGGER_STATE, [os.environ.get("SANVIO_WORKFLOW_AGENT", "claude")], datetime.now,
                   dry_run=args.dry_run)
    if args.command == "list":
        return list_workflows(where, args.facet)
    if args.command == "chain":
        return chain(where, args.name)
    return show(where, args.name, args.mode)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
