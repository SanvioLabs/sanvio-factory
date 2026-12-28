"""Run with: python3 -m unittest tests.test_extensions_manifest

extensions/workflows/extension.json is what a smaller factory, one that turns capabilities on as extensions with
its scripts/extensions.py, reads to turn workflows on. These check it from this repo's side, so a change here
can't break it unseen: every file it names is here, every link those files make lands in what it places or in
that factory's core, and the tests it places pass in a tree shaped like it with only this extension on.
"""
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXTENSION = ROOT / "extensions" / "workflows" / "extension.json"
# The smaller factory's own files. A link into one of these resolves there.
CORE = {
    "AGENTS.md", "CHANGELOG.md", "CLAUDE.md", "LICENSE", "README.md", "factory.json",
    "agents/README.md", "agents/reviewer.md", "company/README.md", "docs/README.md", "extensions/README.md",
    "extensions/known.json", "gates/README.md", "projects/README.md", "scripts/README.md",
    "scripts/check_setup.py", "scripts/extensions.py", "scripts/gateway.py", "scripts/hooks.py", "scripts/loop.py",
    "skills/README.md",
    "skills/learn/SKILL.md", "skills/loop-control/SKILL.md", "steering/README.md", "steering/operating.md",
    "tests/README.md"}
# Its files the workflow tests run, which go in the tree as this repo has them. The rest only have to be there.
RUN = ("scripts/gateway.py", "scripts/hooks.py")
# Where its extensions.py lets an extension write.
ALLOWED = ("agents", "docs", "examples", "gates", "scripts", "skills", "steering", "tests")
LINK = re.compile(r"\]\(([^)\s]+)\)")


def tracked():
    out = subprocess.run(["git", "ls-files"], cwd=str(ROOT), capture_output=True, text=True, check=True).stdout
    return out.split()


def placed(extension, files):
    """{to: from} for every file the extension and its default pack place, as extensions.py expands them."""
    out = {}
    for item in extension["files"]:
        if item["from"].endswith("/"):
            for path in files:
                if path.startswith(item["from"]):
                    out[item["to"] + path[len(item["from"]):]] = path
        else:
            out[item["to"]] = item["from"]
    packs = extension.get("packs") or {}
    source = packs["default"]["path"].rstrip("/") + "/"
    for path in files:
        if not path.startswith(source):
            continue
        item, _, rest = path[len(source):].partition("/")
        if "/" in rest or rest:
            out["{}/{}/{}".format(packs["into"], item, rest)] = path
        if rest == packs["item"]:
            found = json.loads((ROOT / path).read_text(encoding="utf-8"))
            for key, folder in packs.get("follow", {}).items():
                if key in found:
                    to = posixpath.normpath(posixpath.join(packs["into"], item, found[key]))
                    out[to] = posixpath.normpath(posixpath.join(source, item, found[key]))
    return out


class TheWorkflowsExtension(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.extension = json.loads(EXTENSION.read_text(encoding="utf-8"))
        cls.files = tracked()
        cls.placed = placed(cls.extension, cls.files)

    def test_every_from_is_tracked_here(self):
        for to, source in self.placed.items():
            self.assertIn(source, self.files, "{} comes from {}, which isn't tracked here".format(to, source))

    def test_every_to_is_somewhere_an_extension_may_write_and_never_core(self):
        packs = self.extension["packs"]
        folders = ALLOWED + (packs["into"],) + tuple(packs["follow"].values())
        for to in self.placed:
            self.assertIn(to.split("/")[0], folders, to)
            self.assertNotIn(to, CORE, to)

    def test_every_row_goes_to_a_table_in_core(self):
        for target, rows in self.extension["rows"].items():
            self.assertIn(target.split("#")[0], CORE, target)
            for row in rows:
                self.assertTrue(row.startswith("|") and row.endswith("|") and "\n" not in row, row)

    def test_every_link_a_placed_file_makes_lands_in_what_it_places_or_in_the_core(self):
        there = set(self.placed) | CORE
        folders = {posixpath.dirname(path) for path in there}
        folders |= {"/".join(path.split("/")[:n]) for path in folders for n in range(1, path.count("/") + 1)}
        broken = []
        for to, source in sorted(self.placed.items()):
            if not to.endswith(".md"):
                continue
            for ref in LINK.findall((ROOT / source).read_text(encoding="utf-8")):
                ref = ref.split("#")[0]
                if not ref or re.match(r"^[a-z]+:", ref):
                    continue
                target = posixpath.normpath(posixpath.join(posixpath.dirname(to), ref)).rstrip("/")
                if target not in there and target not in folders:
                    broken.append("{} -> {}".format(to, ref))
        self.assertEqual(broken, [])

    def test_the_pack_places_supplier_setup(self):
        self.assertEqual(self.placed.get("workflows/supplier-setup/workflow.json"),
                         "examples/workflows/supplier-setup/workflow.json")
        self.assertEqual(self.placed.get("blueprints/supplier-setup.md"), "examples/blueprints/supplier-setup.md")

    def test_the_tests_it_places_pass_in_a_tree_with_only_core_and_it(self):
        tests = sorted(to for to in self.placed if re.match(r"^tests/test_[^/]+\.py$", to))
        self.assertTrue(tests)
        with tempfile.TemporaryDirectory() as tmp:
            for to, source in self.placed.items():
                (Path(tmp) / to).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(str(ROOT / source), str(Path(tmp) / to))
            for path in RUN:
                shutil.copyfile(str(ROOT / path), str(Path(tmp) / path))
            (Path(tmp) / ".gitignore").write_text(".loop/\n.sanvio/\n__pycache__/\n", encoding="utf-8")  # the core's
            for path in CORE:
                target = Path(tmp) / path
                if not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text("# {}\n".format(path), encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
            subprocess.run(["git", "add", "-A"], cwd=tmp, check=True)
            env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.test",
                       GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.test")
            subprocess.run(["git", "commit", "-q", "-m", "core with workflows"], cwd=tmp, check=True, env=env)
            modules = [posixpath.splitext(path)[0].replace("/", ".") for path in tests]
            done = subprocess.run([sys.executable, "-m", "unittest", "-v"] + modules, cwd=tmp, capture_output=True,
                                  text=True, env=env, timeout=900)
            self.assertEqual(done.returncode, 0, done.stderr[-4000:])
            # -v names each skip's reason: tests/test_workflows_script.py skips with this one when there's no gateway.
            self.assertNotIn("isn't in this factory's core", done.stderr)


if __name__ == "__main__":
    unittest.main()
