#!/usr/bin/env python3
"""Lay out one workflow-learning eval case in a scratch copy of the factory, ready for the daily run.

    python3 examples/workflow-learning/setup_case.py examples/workflow-learning/evals/<case> <scratch copy>

The scratch copy is a git clone of the factory with nothing uncommitted. Into it, this:

- removes what an earlier case left: local-data/workflow-runs/, and every workflow/* branch and the worktree
  each is checked out in
- copies the case's workflow from examples/workflows/ into workflows/<name>/, and its blueprint from
  examples/blueprints/ into blueprints/, and commits both, so the draft's check finds them
- writes the case's records to local-data/workflow-runs/<name>.jsonl, each dated today so nothing prunes
  them, and its held.jsonl, if it has one, to local-data/workflow-runs/_held.jsonl
- points origin/main at that commit, which is where the daily run's worktree starts and what hold compares
  the draft with

It refuses this checkout, so the factory's own records are never touched. Run it once before each case.
"""
import json
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def git(copy, *args):
    done = subprocess.run(["git", "-C", str(copy)] + list(args), capture_output=True, text=True, timeout=120, encoding="utf-8")
    if done.returncode != 0:
        raise SystemExit("git {} failed in {}: {}".format(args[0], copy, done.stderr.strip()))
    return done.stdout


def clear(copy):
    """Remove local-data/workflow-runs/ and every workflow/* branch, with any worktree it's checked out in."""
    shutil.rmtree(copy / "local-data" / "workflow-runs", ignore_errors=True)
    worktree = None
    for line in git(copy, "worktree", "list", "--porcelain").splitlines():
        if line.startswith("worktree "):
            worktree = line[len("worktree "):]
        elif line.startswith("branch refs/heads/workflow/"):
            git(copy, "worktree", "remove", "--force", worktree)
    for branch in git(copy, "for-each-ref", "--format=%(refname:short)", "refs/heads/workflow/").split():
        git(copy, "branch", "-D", branch)


def main(argv):
    if len(argv) != 2:
        print(__doc__.split("\n\n")[1].strip())
        return 2
    case, copy = Path(argv[0]).resolve(), Path(argv[1]).resolve()
    if copy == ROOT:
        print("refused: {} is this checkout; use a scratch copy of the factory".format(copy), file=sys.stderr)
        return 1
    top = git(copy, "rev-parse", "--show-toplevel").strip()
    if not top or Path(top).resolve() != copy:  # as paths: git writes C:/x on Windows
        print("refused: {} isn't the top of a git clone".format(copy), file=sys.stderr)
        return 1
    if git(copy, "status", "--porcelain").strip():
        print("refused: {} has changes that aren't committed".format(copy), file=sys.stderr)
        return 1
    spec = json.loads((case / "case.json").read_text(encoding="utf-8"))
    name = spec["workflow"]
    clear(copy)
    shutil.rmtree(copy / "workflows" / name, ignore_errors=True)
    shutil.copytree(ROOT / "examples" / "workflows" / name, copy / "workflows" / name)
    # The case copies one workflow alone, so a `next` naming another would fail the draft's check. The cases
    # are about learning from records, not hand-offs.
    manifest_path = copy / "workflows" / name / "workflow.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.pop("next", None) is not None:
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (copy / "blueprints").mkdir(exist_ok=True)
    shutil.copy(ROOT / "examples" / "blueprints" / (name + ".md"), copy / "blueprints" / (name + ".md"))
    git(copy, "add", "--", "workflows/" + name, "blueprints/" + name + ".md")
    if git(copy, "status", "--porcelain").strip():
        git(copy, "commit", "-q", "-m", "Workflow-learning eval: {}".format(case.name))
    git(copy, "update-ref", "refs/remotes/origin/main", "HEAD")
    records = copy / "local-data" / "workflow-runs"
    records.mkdir(parents=True)
    today = date.today().isoformat()
    lines = [dict(json.loads(line), date=today) for line in (case / "records.jsonl").read_text(encoding="utf-8").splitlines()]
    (records / (name + ".jsonl")).write_text("".join(json.dumps(line, sort_keys=True) + "\n" for line in lines), encoding="utf-8")
    if (case / "held.jsonl").is_file():
        shutil.copy(case / "held.jsonl", records / "_held.jsonl")
    print("{} is ready in {}. Expect: {}.".format(case.name, copy, ", ".join(spec["expect"]) or "nothing drafted"))
    print("A good draft: " + spec["addresses"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
