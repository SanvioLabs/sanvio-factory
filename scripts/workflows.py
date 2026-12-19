#!/usr/bin/env python3
"""List the workflows in workflows/, and show one that may run in a given mode.

    python3 scripts/workflows.py list [--dir D] [--facet NAME=VALUE ...]
    python3 scripts/workflows.py show <name> [--dir D] [--as chat|loop|schedule]

`list` prints one tab-separated line per D/*/workflow.json: name, owner, status,
runs and its facets, as name=value pairs joined by commas (empty when it has
none). Each `--facet NAME=VALUE` keeps only the workflows with that value, so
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
repo and a full 40-character `commit`. The run-workflow skill runs `show` before anything else. Neither command writes
a file. Standard library only, Python 3.9+.

From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODES = ("chat", "loop", "schedule")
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


def list_workflows(where, pairs=None):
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
        print("\t".join([str(manifest.get("name", path.parent.name)), str(manifest.get("owner", "")),
                         str(manifest.get("status", "")), ",".join(runs_of(manifest)), facets]))
    return 0


def show(where, name, mode):
    path = where / name / "workflow.json"
    if name in ("", ".") or "/" in name or "\\" in name or ".." in name or not path.is_file():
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
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    return 0


def main(argv):
    parser = argparse.ArgumentParser(description="List the workflows, or show one that may run in a given mode.")
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="one line per workflow: name, owner, status, runs, facets")
    listing.add_argument("--dir", default=str(ROOT / "workflows"), help="the folder of workflows")
    listing.add_argument("--facet", action="append", default=[], metavar="NAME=VALUE",
                         help="only the workflows with this facet value; repeat it to match every pair")
    showing = commands.add_parser("show", help="print a workflow's manifest, or why it may not run")
    showing.add_argument("name")
    showing.add_argument("--dir", default=str(ROOT / "workflows"), help="the folder of workflows")
    showing.add_argument("--as", dest="mode", choices=MODES, default="chat", help="how it was started")
    args = parser.parse_args(argv)
    where = Path(args.dir).resolve()
    if args.command == "list":
        return list_workflows(where, args.facet)
    return show(where, args.name, args.mode)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
