"""Run the whole test suite in pieces, each with a timeout of its own, and say what failed and why (#1051).

CI's Windows job runs this. One `unittest discover` over every module stopped at the first test that hung, and
printed no traceback for anything, since unittest prints them only when the run ends. Here each module runs as a
process of its own, a large one split by class into shards, a few at a time, so a hang costs only its own piece,
and every other piece still prints its tracebacks. Each piece runs as `unittest discover -s tests` runs it, so
the tests import as they do on the other platforms.

    python scripts/windows_suite.py --out windows-suite >> "$GITHUB_STEP_SUMMARY"

writes each piece's output to windows-suite/<piece>.txt and the summary to stdout: a row per piece, the failures
grouped by the last line of their traceback (the cause, as near as a line says it), then the failing tests by
piece. It exits 1 when anything failed or timed out, else 0.
"""
import argparse
import ast
import collections
import concurrent.futures
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"
# A module with more test classes than this is split by class, SHARDS pieces at most.
SPLIT_OVER = 20
SHARDS = 8
# A class with more tests than this, all its own, runs in pieces of its own, by test name: on Windows test_loop's
# TestAPass alone runs past a piece's timeout (#1052).
TESTS_PER_PIECE = 150

# A result, on the test's own line or, where the test has a docstring, on the line after it.
RESULT = re.compile(r"^(\S+) \(([\w.]+)\)(?: \.\.\. |\n[^\n]*? \.\.\. )"
                    r"(ok|FAIL|ERROR|skipped|expected failure|unexpected success)", re.M)
# A failure's traceback, after its header and, where the test has a docstring, that line.
BLOCK = re.compile(r"^(FAIL|ERROR): (\S+) \(([^)\n]*)\)[^\n]*\n(?:[^\n]*\n)??-{20,}\n(.*?)(?=^={20,}$|^-{20,}\nRan |\Z)",
                   re.M | re.S)
RAN = re.compile(r"^Ran (\d+) tests? in", re.M)
# Runs unittest as `python -m unittest` would, after asking faulthandler to dump every thread's stack and exit
# once the piece has run that many seconds.
BOOT = ("import faulthandler, sys, unittest\n"
        "faulthandler.dump_traceback_later(float(sys.argv.pop(1)), exit=True)\n"
        "sys.argv[0] = 'python -m unittest'\n"
        "unittest.main(module=None)\n")


def big_classes(text):
    """{class: [its test methods]} for each class in a module's text with more than TESTS_PER_PIECE tests, all
    defined in its own body on a plain TestCase, so its names say every test it runs."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return {}
    found = {}
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        plain = all(ast.unparse(base) in ("unittest.TestCase", "TestCase") for base in node.bases)
        names = [item.name for item in node.body
                 if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test")]
        if plain and len(names) > TESTS_PER_PIECE:
            found[node.name] = names
    return found


def pieces(tests=TESTS):
    """(name, [discover args]) for each piece of the suite: a module whole, or a large one by class, with a class
    of more than TESTS_PER_PIECE tests in pieces of its own by test name."""
    out = []
    for path in sorted(tests.glob("test_*.py")):
        module = path.stem
        args = ["-p", path.name]
        text = path.read_text(encoding="utf-8", errors="replace")
        classes = re.findall(r"^class (\w+)\(", text, re.M)
        if len(classes) <= SPLIT_OVER:
            out.append((module, args))
            continue
        big = big_classes(text)
        rest = [cls for cls in classes if cls not in big]
        for n in range(SHARDS):
            chosen = rest[n::SHARDS]
            if chosen:
                keys = [word for cls in chosen for word in ("-k", "{}.{}.".format(module, cls))]
                out.append(("{}[{}]".format(module, n + 1), args + keys))
        for cls, names in big.items():
            count = -(-len(names) // TESTS_PER_PIECE)
            for n in range(count):
                # With a *, unittest matches the pattern against the whole test id, so each names one test.
                keys = [word for name in names[n::count] for word in ("-k", "*.{}.{}".format(cls, name))]
                out.append(("{}[{} {}/{}]".format(module, cls, n + 1, count), args + keys))
    return out


def cause(traceback):
    """The last non-empty line of a traceback, with paths, addresses and long numbers taken out, so the same
    failure in two tests reads the same."""
    lines = [line.strip() for line in traceback.strip().splitlines() if line.strip()]
    last = lines[-1] if lines else "(no traceback)"
    last = re.sub(r"[A-Za-z]:\\[^\s'\"]*|/(?:[\w.-]+/)+[\w.-]*", "<path>", last)
    last = re.sub(r"0x[0-9a-fA-F]+|\b\d{3,}\b", "<n>", last)
    return last[:200]


def read(text):
    """What one piece's output says: results by kind, failures as (kind, test id, cause), and whether it ran to
    its Ran line."""
    counts = collections.Counter(result.split()[0] for _, _, result in RESULT.findall(text))
    failures = [(kind, "{} ({})".format(name, where), cause(body)) for kind, name, where, body in BLOCK.findall(text)]
    started = re.findall(r"^(\S+ \([\w.]+\)) \.\.\.", text, re.M)
    return {"counts": counts, "failures": failures, "finished": bool(RAN.search(text)),
            "last": started[-1] if started else None, "dump": text if "Timeout (" in text else ""}


def run(piece, out_dir, timeout):
    """Run one piece, its output to out_dir/<name>.txt. (name, exit code or 'timeout')."""
    name, args = piece
    path = Path(out_dir) / (re.sub(r"[^\w.-]", "_", name) + ".txt")
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    with open(path, "w", encoding="utf-8") as handle:
        try:
            # A minute before the timeout, faulthandler writes every thread's stack to the output and ends the
            # piece, so a hang says where it hung.
            done = subprocess.run([sys.executable, "-c", BOOT, str(max(timeout - 60, 1)), "discover", "-s", "tests",
                                   "-v"] + args,
                                  cwd=str(ROOT), stdout=handle, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                  env=env, timeout=timeout)
            return name, path, done.returncode
        except subprocess.TimeoutExpired:
            return name, path, "timeout"


def summary(results):
    """Markdown for [(name, outcome, read())], and whether anything failed or timed out."""
    lines = ["## The whole suite on Windows (#1051)", ""]
    total = collections.Counter()
    causes = collections.defaultdict(list)
    bad = False
    rows = ["| Piece | Outcome | ok | FAIL | ERROR | skipped |", "|---|---|---|---|---|---|"]
    for name, outcome, seen in results:
        total.update(seen["counts"])
        for kind, test, why in seen["failures"]:
            causes[why].append("{} {}: {}".format(kind, name, test))
        if outcome == "timeout" or (not seen["finished"] and "most recent call first" in seen.get("dump", "")):
            state = "timed out in {}".format(seen["last"] or "its first test")
        elif not seen["finished"]:
            state = "ended without a result, exit {}".format(outcome)
        else:
            state = "passed" if outcome == 0 else "failed"
        bad = bad or state != "passed"
        counts = seen["counts"]
        rows.append("| {} | {} | {} | {} | {} | {} |".format(name, state, counts["ok"], counts["FAIL"],
                                                              counts["ERROR"], counts["skipped"]))
    lines.append("{} ok, {} failed, {} errors, {} skipped, in {} pieces.".format(
        total["ok"], total["FAIL"], total["ERROR"], total["skipped"], len(results)))
    lines += ["", "### By piece", ""] + rows
    lines += ["", "### By cause", "", "The last line of each traceback, most tests first.", ""]
    for why, tests in sorted(causes.items(), key=lambda item: (-len(item[1]), item[0])):
        lines.append("<details><summary>{} tests: <code>{}</code></summary>\n".format(
            len(tests), why.replace("<", "&lt;").replace(">", "&gt;")))
        lines += ["```"] + tests + ["```", "</details>", ""]
    return "\n".join(lines), bad


def emit(text, stream=None):
    """Write the summary to stream as UTF-8, whatever its encoding: a Windows console's is cp1252, which can't
    encode every character a test prints, and the run summary GitHub reads it into is UTF-8."""
    stream = stream or sys.stdout
    stream.flush()
    stream.buffer.write((text + "\n").encode("utf-8"))
    stream.buffer.flush()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, help="the folder each piece's output goes in")
    parser.add_argument("--timeout", type=int, default=1500, help="seconds each piece may run")
    parser.add_argument("--jobs", type=int, default=4, help="pieces run at once")
    args = parser.parse_args(argv)
    Path(args.out).mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        done = list(pool.map(lambda piece: run(piece, args.out, args.timeout), pieces()))
    results = [(name, outcome, read(path.read_text(encoding="utf-8", errors="replace")))
               for name, path, outcome in done]
    text, bad = summary(results)
    emit(text)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
