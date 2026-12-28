#!/usr/bin/env python3
"""Check a workflow folder against docs/building-workflows.md.

    python3 scripts/check_workflow.py workflows/<name>

Checks the parts *The workflow folder* lists, the manifest *The manifest*
describes, and everything *The trust tests* asks: it runs the workflow's gate
on every eval case, every sample output and the template, and runs the
workflow's own tests. Prints PASS and exits 0, or prints each problem on its own
line and exits 1.

The shapes the contract allows: an eval case's output is output.md, or else the
one other .md file at the top of its folder. A gate case's case.json expects
"fail" (the gate refuses it and prints its says) or "pass" (a clean case the
gate passes), and at least six expect "fail". workflow.json may name
sample_inputs and sample_outputs, folders inside the workflow that stand in
for sample/inputs/ and sample/outputs/.

workflow.json's `facets` holds one value for each facet the facets file
declares as required, and may hold the others; every name and value must be on
the file's lists, exactly. The facets file is facets.json in the folder that
holds the workflow, else the factory's workflows/facets.json, found and read by
scripts/workflows.py, as `workflows.py list --facet` does.

workflow.json may name `next`, a list of one or more workflow names, and
`on_handoff`, ask or start. Each name in `next` must be a folder beside this
workflow's that holds a workflow.json, and not a retired one, and so must every
step after it. No step may loop back, and no step may move a restricted_data
category, read as a comma-separated set with none the empty set, into a
workflow that doesn't declare it. Each problem names its chain, as a -> b.

workflow.json may carry `triggers`, a list of objects, each with exactly one
key: `schedule`, in one of the forms SCHEDULE_FORMS lists, or `inbox`, a glob
for file names with no path separator and no `..`. A problem in one names its
position, counted from 0. A triggered run is a schedule run with nobody
watching, so `runs` must list schedule and restricted_data must be none, even
when the list is empty. `trigger`, the sentence, is still required.

Every command runs from the workflow's folder, with this Python, a 120-second
limit and no bytecode written, so the folder is left exactly as it was. The gate
runs as a subprocess and is never imported. Standard library and
scripts/workflows.py only, Python 3.9+.

From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workflows import categories, downstream, facets_file, next_of, read_facets  # noqa: E402 (needs scripts/ on the path)

TIMEOUT = 120
KEYS = ["name", "description", "owner", "status", "runs", "trigger", "inputs", "output", "standard",
        "skill", "gate", "reviewer", "template", "approves", "receives", "never", "restricted_data",
        "blueprint"]
PATH_KEYS = ["inputs", "output", "standard", "skill", "gate", "reviewer", "template", "blueprint"]
STATUSES = ("draft", "live", "retired")
RUNS = ("chat", "loop", "schedule")
ON_HANDOFF = ("ask", "start")
MIN_GATE_CASES = 6
MIN_REVIEW_CASES = 2
EXPECTS = ("fail", "pass")
TRIGGER_KINDS = ("schedule", "inbox")
GATEWAY_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")  # the names scripts/gateway.py opens a run for
SCHEDULE_FORMS = ("daily HH:MM", "weekdays HH:MM", "mon,wed HH:MM", "hourly :MM")
SCHEDULE = re.compile("(?:daily|weekdays|{0}(?:,{0})*) (?:[01][0-9]|2[0-3]):[0-5][0-9]|hourly :[0-5][0-9]"
                      .format("(?:mon|tue|wed|thu|fri|sat|sun)"))
# Optional manifest keys, each a folder that stands in for its default.
SAMPLE_FOLDERS = {"sample_inputs": "sample/inputs/", "sample_outputs": "sample/outputs/"}
# standard/ on its own, never the tail of sample/standard/ or of a longer word.
OWN_STANDARD = re.compile(r"(?<![\w/])standard/")
RAN = re.compile(r"^Ran (\d+) tests?\b", re.M)
FAILED_TEST = re.compile(r"^(?:FAIL|ERROR): .+$", re.M)


def run(folder, args):
    """(exit code, stdout and stderr together) for a Python command run from the folder."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    try:
        done = subprocess.run([sys.executable] + args, cwd=str(folder), env=env, capture_output=True,
                              text=True, timeout=TIMEOUT, encoding="utf-8")
    except subprocess.TimeoutExpired:
        return None, "timed out after {} seconds".format(TIMEOUT)
    return done.returncode, done.stdout + done.stderr


def first_line(output):
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    return lines[0] if lines else "(it printed nothing)"


def cases(folder, kind):
    """The case folders under evals/<kind>/, sorted."""
    where = folder / "evals" / kind
    return sorted(p for p in where.iterdir() if p.is_dir()) if where.is_dir() else []


def rel(folder, path):
    return path.relative_to(folder).as_posix()


def output_candidates(case):
    """The .md files at the top of a case folder, dot-files left out."""
    return sorted(p for p in case.glob("*.md") if p.is_file() and not p.name.startswith("."))


def case_output(case):
    """The file the gate runs on for a case: output.md if it's there, then memo.md (the contract's default name
    for an eval's output), else the case's only other .md file. None when there's no candidate, or more than one
    and neither name."""
    for name in ("output.md", "memo.md"):
        if (case / name).is_file():
            return case / name
    # A case may name its output for the workflow's output, as its template is named (the contract).
    templates = case.parent.parent.parent / "templates"
    named = sorted(p for p in case.glob("*.md") if (templates / p.name).is_file())
    if len(named) == 1:
        return named[0]
    found = output_candidates(case)
    return found[0] if len(found) == 1 else None


def sample_folders(folder, manifest):
    """({key: the folder that holds it, or None when the manifest names one that can't be used}, problems).

    A key the manifest doesn't carry keeps its default. One it carries must name a folder inside the workflow,
    and when it doesn't, it's reported here and its checks find nothing: checking the default instead would
    check the wrong place."""
    where, found = {}, []
    for key, default in SAMPLE_FOLDERS.items():
        if not isinstance(manifest, dict) or key not in manifest:
            where[key] = folder / default
            continue
        value = manifest[key]
        path = (folder / value).resolve() if isinstance(value, str) and value else None
        if path is None or path == folder or folder not in path.parents or not path.is_dir():
            found.append('workflow.json: {} "{}" does not exist'.format(key, value))
            where[key] = None
        else:
            where[key] = path
    return where, found


def shown(folder, path):
    """A sample folder as its messages name it, ending in /."""
    return rel(folder, path) + "/"


def check_paths(folder, name, samples):
    """Every part of *The workflow folder* that isn't there."""
    found = []
    for path in ("workflow.json", "README.md", "agents/reviewer.md", "inbox/.gitkeep", "out/.gitkeep",
                 "tests/test_{}_gate.py".format(name.replace("-", "_"))):
        if not (folder / path).is_file():
            found.append("missing: " + path)
    for path in ("standard/", "evals/gate/", "evals/review/", "sample/inputs/", "sample/outputs/",
                 "sample/standard/"):
        key = next((k for k, default in SAMPLE_FOLDERS.items() if default == path), None)
        if key and samples[key] != folder / path:
            continue  # the manifest names another folder, and sample_folders checks it
        if not (folder / path).is_dir():
            found.append("missing: " + path)
    for pattern, what in (("templates/*.md", "a template"), ("skills/*/SKILL.md", "a skill"),
                          ("gates/*_gate.py", "a gate")):
        if not any(p.is_file() for p in folder.glob(pattern)):
            found.append("missing: {} ({})".format(pattern, what))
    for kind in ("gate", "review"):
        for case in cases(folder, kind):
            if not (case / "case.json").is_file():
                found.append("missing: {}/case.json".format(rel(folder, case)))
            if case_output(case) is None:
                count = len(output_candidates(case))
                if count:
                    found.append("{}: {} .md files and none is output.md, memo.md or named like a template, so it can't tell which one the gate "
                                 "runs on".format(rel(folder, case), count))
                else:
                    found.append("missing: {}/output.md".format(rel(folder, case)))
    return found


def read_manifest(folder):
    """(the manifest, or None if it can't be used, and its problems)."""
    path = folder / "workflow.json"
    if not path.is_file():
        return None, []  # check_paths names it
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError) as error:
        return None, ["workflow.json: not valid JSON ({})".format(error)]
    if not isinstance(manifest, dict):
        return None, ["workflow.json: not a JSON object"]
    return manifest, check_manifest(folder, manifest)


def check_manifest(folder, manifest):
    found = []
    for key in KEYS:
        if key not in manifest:
            found.append('workflow.json: no "{}" key'.format(key))
    for key in KEYS:
        if key in manifest and key not in ("runs", "never") and not isinstance(manifest[key], str):
            found.append('workflow.json: "{}" is not a string'.format(key))
    if isinstance(manifest.get("name"), str) and manifest["name"] != folder.name:
        found.append('workflow.json: name "{}" is not the folder\'s name "{}"'.format(manifest["name"], folder.name))
    if "status" in manifest and manifest["status"] not in STATUSES:
        found.append('workflow.json: status "{}" is not one of {}'.format(manifest["status"], ", ".join(STATUSES)))
    runs = manifest.get("runs")
    if "runs" in manifest:
        if not isinstance(runs, list) or not runs:
            found.append("workflow.json: runs is not a list of {}".format(", ".join(RUNS)))
        else:
            for value in runs:
                if value not in RUNS:
                    found.append('workflow.json: runs holds "{}", not one of {}'.format(value, ", ".join(RUNS)))
            restricted = manifest.get("restricted_data")
            if "schedule" in runs and restricted != "none":
                found.append('workflow.json: runs lists schedule while restricted_data is "{}", not "none"'
                             .format(restricted))
    if "triggers" in manifest:
        found += check_triggers(manifest)
    if "never" in manifest and not isinstance(manifest["never"], list):
        found.append("workflow.json: never is not a list")
    if next_of(manifest) is None:
        found.append("workflow.json: next is not a list of workflow names")
    if "on_handoff" in manifest and manifest["on_handoff"] not in ON_HANDOFF:
        found.append("workflow.json: on_handoff is {}, not one of {}".format(
            json.dumps(manifest["on_handoff"], ensure_ascii=False), ", ".join(ON_HANDOFF)))
    for key in PATH_KEYS:
        value = manifest.get(key)
        if isinstance(value, str) and value and not (folder / value).exists():
            found.append('workflow.json: {} "{}" does not exist'.format(key, value))
        elif isinstance(value, str) and not value:
            found.append("workflow.json: {} is empty".format(key))
    return found


def check_triggers(manifest):
    """The problems with the manifest's `triggers`: each malformed entry, named by its position, then what the
    whole workflow must declare before any run can be triggered."""
    triggers, found = manifest["triggers"], []
    if isinstance(triggers, list):
        for position, entry in enumerate(triggers):
            problem = trigger_problem(entry)
            if problem:
                found.append("workflow.json: triggers[{}] {}".format(position, problem))
    else:
        found.append("workflow.json: triggers is not a list")
    runs = manifest.get("runs")
    if not isinstance(runs, list) or "schedule" not in runs:
        found.append("workflow.json: triggers needs schedule in runs: a triggered run is a schedule run")
    if not GATEWAY_NAME.fullmatch(str(manifest.get("name"))):
        found.append("workflow.json: triggers needs a name of lowercase letters, digits, - and _, starting with a letter "
                     "or digit and at most 64 long: no run of any other can be opened")
    if manifest.get("restricted_data") != "none":
        found.append('workflow.json: triggers needs restricted_data "none": a triggered run has nobody watching')
    return found


def trigger_problem(entry):
    """What's wrong with one entry of `triggers`, or None."""
    if not isinstance(entry, dict) or len(entry) != 1 or next(iter(entry)) not in TRIGGER_KINDS:
        return "is {}, not an object with exactly one of {}".format(
            json.dumps(entry, ensure_ascii=False), ", ".join(TRIGGER_KINDS))
    kind, value = next(iter(entry.items()))
    given = json.dumps(value, ensure_ascii=False)
    if kind == "schedule":
        if not isinstance(value, str) or not SCHEDULE.fullmatch(value):
            return "schedule is {}, not one of the forms {}".format(given, "; ".join(SCHEDULE_FORMS))
    elif not isinstance(value, str) or not value or any(part in value for part in ("/", "\\", "..")):
        return 'inbox is {}, not a glob for file names with no "/", "\\" or ".."'.format(given)
    return None


def check_facets(folder, manifest):
    """The manifest's facets against the facets file: a required facet with no value, a facet the file doesn't
    declare, and a value not on its facet's list. Only an exact match passes."""
    facets, problem = read_facets(facets_file(folder.parent))
    if problem:
        return ["workflow.json: facets can't be checked: {}".format(problem)]
    given = manifest.get("facets", {})
    if not isinstance(given, dict):
        return ["workflow.json: facets is not an object of facet name to value"]
    found = []
    for name, facet in facets.items():
        if facet.get("required") is True and name not in given:
            found.append('workflow.json: facets has no "{}", and it is required: one of {}'.format(
                name, ", ".join(facet["values"])))
    for name, value in given.items():
        if name not in facets:
            found.append('workflow.json: facet "{}" is not declared; the facets are {}'.format(
                name, ", ".join(facets)))
        elif not isinstance(value, str) or value not in facets[name]["values"]:
            found.append('workflow.json: facet "{}" is {}, not one of {}'.format(
                name, json.dumps(value, ensure_ascii=False), ", ".join(facets[name]["values"])))
    return found


def check_chain(folder, manifest):
    """The chain down from this workflow through `next`: each step a workflow beside it that isn't retired, no
    loop back, and no restricted_data category moved into a workflow that doesn't declare it. A `next` of the
    wrong shape is check_manifest's, and walked no further. What leads to this workflow is never read."""
    manifests, steps, missing, retired, loops = downstream(folder.parent, folder.name, manifest)
    found = []
    for path in missing:
        found.append("workflow.json: chain {}: {} is not a workflow beside {}".format(
            " -> ".join(path), path[-1], path[-2]))
    for path in retired:
        found.append("workflow.json: chain {}: {} is retired".format(" -> ".join(path), path[-1]))
    for path in loops:
        found.append("workflow.json: chain {} loops back".format(" -> ".join(path)))
    for sender, receiver in steps:
        sent = categories(manifests[sender].get("restricted_data"))
        if sent is None:
            continue  # its own check names a restricted_data that isn't a string
        kept = categories(manifests[receiver].get("restricted_data")) or set()
        if sent - kept:
            found.append("workflow.json: chain step {} -> {} moves restricted data {} doesn't declare: {}".format(
                sender, receiver, receiver, ", ".join(sorted(sent - kept))))
    return found


def usable(folder, manifest, key):
    """The manifest's path for `key` when it names a file that's there, else None."""
    value = (manifest or {}).get(key)
    if isinstance(value, str) and value and (folder / value).is_file():
        return value
    return None


def read_case(case):
    """(case.json as a dict, or None, and its problem, or None). A missing case.json is check_paths's."""
    try:
        spec = json.loads((case / "case.json").read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError) as error:
        return None, "case.json is not valid JSON ({})".format(error)
    except OSError:
        return None, None
    if not isinstance(spec, dict):
        return None, "case.json is not a JSON object"
    return spec, None


def check_gate(folder, gate, template, outputs_folder):
    """The trust tests that run the gate."""
    found = []
    gate_cases = cases(folder, "gate")
    review_cases = cases(folder, "review")
    fails = sum(1 for case in gate_cases if (read_case(case)[0] or {}).get("expect") == "fail")
    if fails < MIN_GATE_CASES:
        found.append("evals/gate: {} fail case{}, and it needs at least {}".format(
            fails, "" if fails == 1 else "s", MIN_GATE_CASES))
    if len(review_cases) < MIN_REVIEW_CASES:
        found.append("evals/review: {} case{}, and it needs at least {}".format(
            len(review_cases), "" if len(review_cases) == 1 else "s", MIN_REVIEW_CASES))
    for case in gate_cases:
        found += check_gate_case(folder, gate, case)
    for case in review_cases:
        output_file = case_output(case)
        if output_file is None:
            continue  # check_paths names it
        code, output = run(folder, [gate, rel(folder, output_file)])
        if code != 0:
            found.append("{}: the gate fails it, so it sits in the wrong folder: a case the gate refuses "
                         "belongs in evals/gate/ ({})".format(rel(folder, case), first_line(output)))
    if outputs_folder is None:
        outputs = []  # sample_folders names it
    else:
        outputs = sorted(p for p in outputs_folder.glob("*") if p.is_file() and not p.name.startswith("."))
        if outputs_folder.is_dir() and not outputs:
            found.append("{}: no sample outputs, so nothing shows the gate passing".format(
                shown(folder, outputs_folder)))
    for output_file in outputs:
        code, output = run(folder, [gate, rel(folder, output_file)])
        if code != 0:
            found.append("{}: fails the gate: {}".format(rel(folder, output_file), first_line(output)))
    if template:
        code, output = run(folder, [gate, template])
        if code == 0:
            found.append("{}: passes the gate unfilled, so the gate can't tell a draft from template text"
                         .format(template))
    return found


def check_gate_case(folder, gate, case):
    name = rel(folder, case)
    output_file = case_output(case)
    if not (case / "case.json").is_file() or output_file is None:
        return []  # check_paths names it
    spec, problem = read_case(case)
    if spec is None:
        return ["{}: {}".format(name, problem)] if problem else []
    expect = spec.get("expect")
    if expect not in EXPECTS:
        return ['{}: expect is "{}", and a gate case expects "fail" or "pass"'.format(name, expect)]
    code, output = run(folder, [gate, rel(folder, output_file)])
    if expect == "pass":
        if code is None:
            return ["{}: the gate {}".format(name, output)]
        if code != 0:
            return ['{}: expect is "pass", and the gate exited {}: a clean case must pass it ({})'.format(
                name, code, first_line(output))]
        return []
    found = []
    says = spec.get("says")
    if not isinstance(says, str) or not says:
        found.append("{}: case.json has no says".format(name))
    if code is None:
        found.append("{}: the gate {}".format(name, output))
    elif code != 1:
        found.append("{}: the gate exited {}, and it must refuse this case with exit 1".format(name, code))
    elif isinstance(says, str) and says and says not in output:
        found.append('{}: the gate refused it without saying "{}" ({})'.format(name, says, first_line(output)))
    return found


def frontmatter_says_invented(text):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return False
    for line in lines[1:]:
        if line.strip() == "---":
            return False
        key, sep, value = line.partition(":")
        if sep and key.strip() == "invented" and value.strip() == "true":
            return True
    return False


def check_inputs(folder, inputs_folder):
    found = []
    if inputs_folder is None:
        return found  # sample_folders names it
    for path in sorted(inputs_folder.glob("*")):
        if not path.is_file() or path.name.startswith("."):
            continue
        name = rel(folder, path)
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            found.append("{}: no invented: true (it can't be read as text)".format(name))
            continue
        if path.suffix == ".json":
            try:
                data = json.loads(text)
            except ValueError:
                data = None
            ok = isinstance(data, dict) and data.get("invented") is True
            where = "at the top level"
        else:
            ok = frontmatter_says_invented(text)
            where = "in the frontmatter"
        if not ok:
            found.append("{}: no invented: true {}".format(name, where))
    return found


def check_standard_refs(folder, outputs_folder):
    """Sample outputs and evals point at sample/standard/, never at standard/."""
    found = []
    files = [p for p in outputs_folder.glob("*") if p.is_file()] if outputs_folder else []
    for kind in ("gate", "review"):
        for case in cases(folder, kind):
            files += [p for p in (case / "case.json", case_output(case)) if p and p.is_file()]
    for path in sorted(files):
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if OWN_STANDARD.search(line):
                found.append("{}: line {} names standard/, and it must name sample/standard/".format(
                    rel(folder, path), number))
    return found


def check_tests(folder):
    if not (folder / "tests").is_dir():
        return []  # check_paths names the test file
    # -I: the folder is not on sys.path when unittest loads, so a unittest.py in it can't stand in for it.
    # -B: -I ignores PYTHONDONTWRITEBYTECODE, so this keeps __pycache__ out of the folder it checks.
    code, output = run(folder, ["-I", "-B", "-m", "unittest", "discover", "-s", "tests"])
    if code is None:
        return ["tests: the workflow's tests {}".format(output)]
    ran = RAN.findall(output)
    if not ran or int(ran[-1]) == 0:
        return ["tests: the workflow's tests ran no tests"]
    if code != 0:
        failed = FAILED_TEST.findall(output)
        if failed:
            return ["tests: the workflow's tests fail: {}".format(line) for line in failed]
        return ["tests: the workflow's tests fail: {}".format(first_line(output))]
    return []


def check(folder):
    """Every problem with the workflow folder. An empty list means it passes."""
    folder = Path(folder).resolve()
    manifest, manifest_problems = read_manifest(folder)
    samples, sample_problems = sample_folders(folder, manifest)
    found = check_paths(folder, folder.name, samples) + manifest_problems + sample_problems
    if manifest is not None:
        found += check_facets(folder, manifest)
        found += check_chain(folder, manifest)
    gate = usable(folder, manifest, "gate")
    template = usable(folder, manifest, "template")
    if gate:
        found += check_gate(folder, gate, template, samples["sample_outputs"])
        if not template:
            found.append("skipped: the template check, because workflow.json names no template that exists")
    else:
        found.append("skipped: the gate's evals, sample outputs and template, because workflow.json "
                     "names no gate that exists")
    found += check_inputs(folder, samples["sample_inputs"])
    found += check_standard_refs(folder, samples["sample_outputs"])
    found += check_tests(folder)
    return found


def main(argv):
    if len(argv) != 1 or argv[0] in ("-h", "--help"):
        print(__doc__.split("\n\n")[1].strip())
        return 0 if argv and argv[0] in ("-h", "--help") else 2
    folder = Path(argv[0])
    if not folder.is_dir():
        print("{}: not a folder".format(argv[0]))
        return 1
    found = check(folder)
    if found:
        for line in found:
            print(line)
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
