#!/usr/bin/env python3
"""Say what an installed workflow's source has changed, and take the files that are safe to take.

    python3 scripts/workflow_updates.py plan <workflow> <clone> [--dir D]
    python3 scripts/workflow_updates.py apply <workflow> <clone> --take <file>... [--dir D] [--backup-dir B]

<workflow> is a folder in D (workflows/ by default) whose workflow.json records
a `source`: the https `repo` it was installed from, the `ref` it follows, the
`path` of the workflow in that repo, and the full `commit` it was installed at.
<clone> is a clone of that repo, checked out at the tip of `origin/<ref>`. Only
the `source` in the installed copy's workflow.json counts: a workflow.json in
the clone is never read for it.

`plan` prints JSON with the commit, the tip, and each changed file, relative to
`path`, in one list:

    take     changed upstream, and the local file is still as it was installed
    merge    changed upstream and changed or gone here; a new file whose name
             is already here; workflow.json, always; anything that isn't a
             plain file. Show the diff and merge it by hand
    new      added upstream and not here
    removed  deleted upstream. Listed, never deleted
    never    the workflow's inputs and output folders, every changed file in
             them or with a part starting with ".", and every local file the
             source never had. Never written

When workflow.json is in `merge`, `plan` also prints a line to stderr after the
JSON for each facet whose value in the source's workflow.json isn't on this
factory's list, D/facets.json, naming that value and the installed copy's own,
which is the one to keep. A value on the list gets no line. When the list can't
be read, it prints one `facets can't be checked` line instead. The JSON and the
exit code stay as they are.

`apply` works out the plan again and refuses, writing nothing, unless every
file it's given is in `take` or `new`. Then it saves workflow.json and each
file it replaces under B/<workflow>/<old commit>-<UTC time>/ (B is
.sanvio/workflow-updates/ by default), copies each file from the tip, sets
`source.commit` to the tip and prints the backup folder.

Both refuse with one line and exit 1, changing nothing, when the source isn't
sound, the clone's origin isn't the source's repo, its HEAD isn't the tip of
origin/<ref>, the recorded commit isn't on that ref, or git fails. Git only
reads the clone, with its hooks and fsmonitor off, and nothing in the clone is
run. Standard library only, Python 3.9+.

From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory
"""
import argparse
import json
import os
import posixpath
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workflows import ROOT, facets_of, read_facets, read_manifest, source_problem  # noqa: E402 (needs scripts/ on the path)

SAFE = ["-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false"]
PLAIN_MODES = ("100644", "100755")
MANIFEST = "workflow.json"
BUCKETS = ("take", "merge", "new", "removed", "never")


class Refused(Exception):
    """One line saying why nothing was done."""


def git(clone, *args, text=True, ok=(0,)):
    """(exit code, output) of a git command that only reads the clone."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1", GIT_OPTIONAL_LOCKS="0")
    try:
        done = subprocess.run(["git", "-C", str(clone)] + SAFE + list(args), capture_output=True, env=env,
                              timeout=120)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise Refused("git failed: {}".format(err))
    if done.returncode not in ok:
        lines = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise Refused("git {} failed: {}".format(args[0], lines[0] if lines else "exit {}".format(done.returncode)))
    return done.returncode, done.stdout.decode("utf-8", "replace") if text else done.stdout


def same_repo(one, other):
    """Two repo URLs name the same repo, whatever a trailing / or .git says."""
    def bare(url):
        url = url.strip().rstrip("/")
        return url[:-4] if url.endswith(".git") else url
    return bare(one) == bare(other)


def load(where, name):
    """(the workflow's folder, its manifest), or Refused."""
    path = where / name / MANIFEST
    if name in ("", ".") or "/" in name or "\\" in name or ".." in name or not path.is_file():
        raise Refused("no workflow named {} in {}".format(name, where))
    manifest, problem = read_manifest(path)
    if problem:
        raise Refused(problem)
    if "source" not in manifest:
        raise Refused("{} can't be updated until its source is recorded in its workflow.json".format(name))
    problem = source_problem(manifest)
    if problem:
        raise Refused("{} can't be updated: {}".format(name, problem))
    return path.parent, manifest


def check_clone(clone, source):
    """The tip of origin/<ref> in the clone, once the clone is the source's and holds its commit."""
    if not Path(clone).is_dir():
        raise Refused("{} isn't a folder".format(clone))
    code, origin = git(clone, "config", "--get", "remote.origin.url", ok=(0, 1))
    if code != 0:
        raise Refused("the clone has no origin, so it can't be checked against the source's repo")
    if not same_repo(origin, source["repo"]):
        raise Refused("the clone's origin is {}, not the source's repo {}".format(origin.strip(), source["repo"]))
    ref = source["ref"]
    git(clone, "check-ref-format", "refs/heads/" + ref)
    code, tip = git(clone, "rev-parse", "--verify", "--quiet", "refs/remotes/origin/{}^{{commit}}".format(ref),
                    ok=(0, 1))
    if code != 0:
        raise Refused("the clone has no origin/{}, so it isn't a clone of the source's ref".format(ref))
    code, head = git(clone, "rev-parse", "--verify", "--quiet", "HEAD^{commit}", ok=(0, 1))
    head, tip = head.strip(), tip.strip()
    if code != 0 or head != tip:
        raise Refused("the clone's HEAD isn't the tip of origin/{}, so it can't be planned against".format(ref))
    code, _ = git(clone, "cat-file", "-e", source["commit"] + "^{commit}", ok=(0, 1, 128))
    if code != 0:
        raise Refused("the recorded commit {} isn't in the clone, so it isn't on {}".format(source["commit"], ref))
    code, _ = git(clone, "merge-base", "--is-ancestor", source["commit"], tip, ok=(0, 1))
    if code != 0:
        raise Refused("the recorded commit {} isn't on {}".format(source["commit"], ref))
    return tip


def tree(clone, rev, prefix):
    """{path relative to the prefix: mode} for every entry under the prefix at rev."""
    _, out = git(clone, "ls-tree", "-r", "-z", "--full-tree", rev, "--", prefix)
    found = {}
    for entry in out.split("\0"):
        if not entry:
            continue
        info, _, name = entry.partition("\t")
        if name.startswith(prefix):
            found[name[len(prefix):]] = info.split(" ")[0]
    return found


def changes(clone, commit, tip, prefix):
    """[(status, path relative to the prefix)] for each file that differs between commit and tip."""
    _, out = git(clone, "diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--name-status", "-z",
                 commit, tip, "--", prefix)
    fields = out.split("\0")
    found = []
    for status, name in zip(fields[0::2], fields[1::2]):
        if name.startswith(prefix):
            found.append((status[:1], name[len(prefix):]))
    return found


def guarded(manifest):
    """The inputs and output folders as written, and as normalised paths from the workflow's folder."""
    shown, paths = [], []
    for key in ("inputs", "output"):
        value = manifest.get(key)
        if isinstance(value, str) and value.strip():
            shown.append(value)
            paths.append(posixpath.normpath(value.strip()))
    return shown, paths


def is_guarded(rel, paths):
    if any(part.startswith(".") or part in ("", "..") for part in rel.split("/")):
        return True
    return any(p == "." or rel == p or rel.startswith(p + "/") for p in paths)


def writable(folder, rel):
    """True when writing folder/rel touches no symlink and no file in the way of a folder."""
    current = folder
    for part in rel.split("/")[:-1]:
        current = current / part
        if current.is_symlink() or (os.path.lexists(str(current)) and not current.is_dir()):
            return False
    return not (folder / rel).is_symlink()


def local_files(folder):
    """Every file and symlink under the folder, relative to it, without following a symlink."""
    found = []
    for top, dirs, files in os.walk(str(folder)):
        for name in list(dirs):
            if os.path.islink(os.path.join(top, name)):
                dirs.remove(name)
                files.append(name)
        for name in files:
            found.append(Path(os.path.relpath(os.path.join(top, name), str(folder))).as_posix())
    return found


def blob(clone, rev, name):
    _, data = git(clone, "cat-file", "blob", "{}:{}".format(rev, name), text=False)
    return data


def make_plan(where, name, clone):
    """(folder, manifest, plan) for the workflow against the clone."""
    folder, manifest = load(where, name)
    source = manifest["source"]
    tip = check_clone(clone, source)
    commit = source["commit"]
    prefix = source["path"].strip("/") + "/"
    before = tree(clone, commit, prefix)
    if not before:
        raise Refused("the source path {} isn't in the repo at {}".format(source["path"], commit))
    after = tree(clone, tip, prefix)
    shown, paths = guarded(manifest)
    plan = {"commit": commit, "tip": tip, "take": [], "merge": [], "new": [], "removed": [], "never": []}
    for status, rel in changes(clone, commit, tip, prefix):
        here = folder / rel
        if is_guarded(rel, paths):
            plan["never"].append(rel)
        elif status == "D":
            plan["removed"].append(rel)
        elif rel == MANIFEST or status not in ("A", "M") or after.get(rel) not in PLAIN_MODES \
                or not writable(folder, rel):
            plan["merge"].append(rel)
        elif status == "A":
            plan["new" if not os.path.lexists(str(here)) else "merge"].append(rel)
        elif here.is_file() and here.read_bytes() == blob(clone, commit, prefix + rel):
            plan["take"].append(rel)
        else:
            plan["merge"].append(rel)
    for rel in local_files(folder):
        if rel not in before and rel not in after and not any(
                p == "." or rel == p or rel.startswith(p + "/") for p in paths):
            plan["never"].append(rel)
    for key in BUCKETS:
        plan[key] = sorted(set(plan[key]))
    plan["never"] = shown + [rel for rel in plan["never"] if rel not in shown]
    return folder, manifest, plan


def facet_notes(where, folder_manifest, clone, tip, prefix):
    """One line per facet whose value in the source's workflow.json at the tip isn't on where/facets.json.

    Each names the source's value and the installed copy's own, the one to keep. When the list or the source's
    workflow.json can't be read, the only line says the facets can't be checked."""
    facets, problem = read_facets(where / "facets.json")
    if problem:
        return ["facets can't be checked: {}".format(problem)]
    try:
        source = json.loads(blob(clone, tip, prefix + MANIFEST).decode("utf-8"))
    except Refused as err:
        return ["facets can't be checked: {}".format(err)]
    except (UnicodeDecodeError, ValueError) as err:
        return ["facets can't be checked: the source's {} can't be read: {}".format(MANIFEST, err)]
    if not isinstance(source, dict):
        return ["facets can't be checked: the source's {} isn't a JSON object".format(MANIFEST)]
    local = facets_of(folder_manifest)
    notes = []
    for name, value in facets_of(source).items():
        if name in facets and value in facets[name]["values"]:
            continue
        notes.append('facet {}: the source\'s value "{}" isn\'t on this factory\'s list; this factory\'s is "{}". '
                     "Keep this factory's value when merging {} by hand.".format(
                         name, value, local.get(name, "none"), MANIFEST))
    return notes


def stamp():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def write_bytes(target, data, mode=None):
    """Write the file through a temporary file beside it, so a failure leaves the old one whole."""
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=str(target.parent), prefix=".workflow-updates-")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
        if mode is not None:
            os.chmod(temp, mode)
        elif target.is_file():
            os.chmod(temp, target.stat().st_mode & 0o777)
        else:
            os.chmod(temp, 0o644)
        os.replace(temp, str(target))
    except BaseException:
        if os.path.lexists(temp):
            os.unlink(temp)
        raise


def apply(where, name, clone, wanted, backups):
    folder, manifest, plan = make_plan(where, name, clone)
    wanted = sorted(set(wanted))
    if not wanted:
        raise Refused("name the files to take with --take")
    allowed = set(plan["take"]) | set(plan["new"])
    for rel in wanted:
        if rel not in allowed:
            raise Refused("{} isn't in take or new, so nothing was written".format(rel))
    prefix = manifest["source"]["path"].strip("/") + "/"
    modes = tree(clone, plan["tip"], prefix)
    incoming = {}
    for rel in wanted:
        if modes.get(rel) not in PLAIN_MODES:
            raise Refused("{} isn't a plain file in the clone, so nothing was written".format(rel))
        incoming[rel] = blob(clone, plan["tip"], prefix + rel)
    base = Path(backups) / name
    saved = base / "{}-{}".format(plan["commit"], stamp())
    count = 1
    while os.path.lexists(str(saved)):
        count += 1
        saved = base / "{}-{}-{}".format(plan["commit"], stamp(), count)
    saved.mkdir(parents=True)
    for rel in [MANIFEST] + [r for r in wanted if (folder / r).is_file()]:
        write_bytes(saved / rel, (folder / rel).read_bytes())
    for rel in wanted:
        mode = None
        if not (folder / rel).exists():
            mode = 0o755 if modes[rel] == "100755" else 0o644
        write_bytes(folder / rel, incoming[rel], mode)
    manifest["source"]["commit"] = plan["tip"]
    write_bytes(folder / MANIFEST, (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    print(saved)
    return 0


def arguments():
    """The command line: --dir is workflows/ and --backup-dir the gitignored .sanvio/workflow-updates/ by default."""
    parser = argparse.ArgumentParser(description="Plan or apply a workflow's update from its recorded source.")
    commands = parser.add_subparsers(dest="command", required=True)
    for command, about in (("plan", "print what changed upstream, file by file"),
                           ("apply", "copy the named take and new files, after backing up what they replace")):
        sub = commands.add_parser(command, help=about)
        sub.add_argument("workflow")
        sub.add_argument("clone")
        sub.add_argument("--dir", default=str(ROOT / "workflows"), help="the folder of workflows")
        if command == "apply":
            sub.add_argument("--take", nargs="+", required=True, metavar="FILE", help="files from take or new")
            sub.add_argument("--backup-dir", default=str(ROOT / ".sanvio" / "workflow-updates"),
                             help="where the replaced files are saved")
    return parser


def main(argv):
    args = arguments().parse_args(argv)
    where = Path(args.dir).resolve()
    try:
        if args.command == "plan":
            _, manifest, plan = make_plan(where, args.workflow, args.clone)
            print(json.dumps(plan, indent=2))
            if MANIFEST in plan["merge"]:
                sys.stdout.flush()
                prefix = manifest["source"]["path"].strip("/") + "/"
                for line in facet_notes(where, manifest, args.clone, plan["tip"], prefix):
                    print(line, file=sys.stderr)
            return 0
        return apply(where, args.workflow, args.clone, args.take, args.backup_dir)
    except Refused as err:
        print("{}: {}".format(args.workflow, err), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
