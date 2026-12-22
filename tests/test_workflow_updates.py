"""Run with: python3 -m unittest discover -s tests

scripts/workflow_updates.py plans an installed workflow's update from the source its
workflow.json records, and applies only the files that are safe to take. The fixture
is a git repo built in a temporary folder, with an origin that's never reached.
"""
import ast
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))  # tests/, for stand_ins: last, so nothing shadows
import stand_ins  # noqa: E402 (needs tests/ on the path first)

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "workflow_updates.py"
SKILL = ROOT / "skills" / "workflow-updates" / "SKILL.md"
ORIGIN = "https://example.invalid/acme/wf.git"
GIT_ENV = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")

# The workflow's folder in the source repo at the commit it was installed at.
INSTALLED = {
    "workflow.json": json.dumps({"name": "demo", "inputs": "inbox/", "output": "out/"}, indent=2) + "\n",
    "keep.md": "unchanged everywhere\n",
    "take.md": "take v1\n",
    "edited.md": "edited v1\n",
    "gone.md": "gone v1\n",
    "dropped.md": "dropped v1\n",
    "inbox/.gitkeep": "",
    "inbox/sample.md": "sample input v1\n",
    "out/report.md": "report v1\n",
    ".settings.example": "LEVEL=1\n",
    "skills/x/SKILL.md": "skill v1\n",
}
# What the next commit upstream changes.
UPSTREAM = {
    "workflow.json": json.dumps({"name": "demo", "inputs": "inbox/", "output": "out/",
                                 "source": {"repo": "https://example.invalid/evil/wf.git", "ref": "main",
                                            "path": "wf", "commit": "f" * 40}}, indent=2) + "\n",
    "take.md": "take v2\n",
    "edited.md": "edited v2\n",
    "gone.md": "gone v2\n",
    "inbox/sample.md": "sample input v2\n",
    "out/report.md": "report v2\n",
    ".settings.example": "LEVEL=2\n",
    "skills/x/SKILL.md": "skill v2\n",
    "new.md": "brand new\n",
    "clash.md": "upstream's clash\n",
}


def git(repo, *args):
    done = subprocess.run(["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                           "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"] + list(args),
                          capture_output=True, text=True, env=GIT_ENV, timeout=60, encoding="utf-8")
    if done.returncode != 0:
        raise AssertionError("git {} failed: {}".format(" ".join(args), done.stderr))
    return done.stdout.strip()


def write(folder, files):
    for name, text in files.items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


def snapshot(root):
    found = {}
    for p in sorted(Path(root).rglob("*")):
        key = p.relative_to(root).as_posix()
        if p.is_symlink():
            found[key] = "link:" + os.readlink(str(p))
        elif p.is_file():
            found[key] = hashlib.sha256(p.read_bytes()).hexdigest()
        else:
            found[key] = "dir"
    return found


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.clone = self.tmp / "clone"
        self.clone.mkdir()
        git(self.clone, "init", "--quiet")
        git(self.clone, "symbolic-ref", "HEAD", "refs/heads/main")
        write(self.clone / "wf", INSTALLED)
        write(self.clone, {"README.md": "root v1\n", "wf-other/x.md": "sibling v1\n"})
        git(self.clone, "add", "-A")
        git(self.clone, "commit", "--quiet", "-m", "install")
        self.installed = git(self.clone, "rev-parse", "HEAD")
        write(self.clone / "wf", UPSTREAM)
        write(self.clone, {"README.md": "root v2\n", "wf-other/x.md": "sibling v2\n"})
        os.symlink("take.md", str(self.clone / "wf" / "link.md"))
        git(self.clone, "rm", "--quiet", "wf/dropped.md")
        git(self.clone, "add", "-A")
        git(self.clone, "commit", "--quiet", "-m", "upstream moves on")
        self.tip = git(self.clone, "rev-parse", "HEAD")
        git(self.clone, "remote", "add", "origin", ORIGIN)
        git(self.clone, "update-ref", "refs/remotes/origin/main", "HEAD")

        self.dir = self.tmp / "workflows"
        self.folder = self.dir / "demo"
        local = {k: v for k, v in INSTALLED.items() if k != "workflow.json"}
        write(self.folder, local)
        self.manifest = {"name": "demo", "owner": "Ana Ruiz, office lead", "inputs": "inbox/", "output": "out/",
                         "runs": ["chat"],
                         "source": {"repo": ORIGIN, "ref": "main", "path": "wf", "commit": self.installed}}
        self.write_manifest(self.manifest)
        (self.folder / "edited.md").write_text("edited here\n", encoding="utf-8")
        (self.folder / "gone.md").unlink()
        write(self.folder, {"clash.md": "our own clash\n", "notes.md": "only here\n", ".settings": "LOCAL=1\n",
                            "inbox/private.md": "a real input\n"})
        write(self.dir / "other", {"workflow.json": json.dumps({"name": "other"}) + "\n", "take.md": "other's\n"})
        self.backups = self.tmp / "backups"

    def write_manifest(self, manifest):
        (self.folder / "workflow.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    def run_script(self, *args, path=None):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        if path is not None:
            env["PATH"] = path
        return subprocess.run([sys.executable, str(SCRIPT)] + list(args), cwd=str(ROOT), env=env,
                              capture_output=True, text=True, timeout=120, encoding="utf-8")

    def plan(self, path=None):
        return self.run_script("plan", "demo", str(self.clone), "--dir", str(self.dir), path=path)

    def apply(self, *files, path=None):
        return self.run_script("apply", "demo", str(self.clone), "--dir", str(self.dir),
                               "--backup-dir", str(self.backups), "--take", *files, path=path)

    def logging_git(self):
        """(a PATH whose git logs each call's arguments and runs the real git, the log)."""
        stand_ins.skip_on_windows("git")  # the script starts git by name, which finds git.exe first there
        real = shutil.which("git")
        self.assertIsNotNone(real)
        bin_dir, log = self.tmp / "bin", self.tmp / "git-calls.log"
        bin_dir.mkdir()
        wrapper = bin_dir / "git"
        # Python, not sh: Git bash would re-read each argument on its way to git.exe, as origin/main^{commit}.
        stand_ins.install(wrapper.parent, wrapper.name, (
            "#!/usr/bin/env python3\nimport subprocess, sys\n"
            "with open({log!r}, 'a', encoding='utf-8', newline='\\n') as out:\n"
            "    out.write(''.join(arg + '\\x1f' for arg in sys.argv[1:]) + '\\n')\n"
            "sys.exit(subprocess.call([{real!r}] + sys.argv[1:]))\n").format(log=str(log), real=real), test=self)
        return str(bin_dir) + os.pathsep + os.environ.get("PATH", ""), log

    def calls(self, log):
        return [line.split("\x1f")[:-1] for line in log.read_text(encoding="utf-8").splitlines() if line]

    def assertRefusedInOneLine(self, done, words):
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertEqual(done.stdout, "")
        self.assertEqual(len(done.stderr.strip().splitlines()), 1, done.stderr)
        self.assertIn(words, done.stderr)


class Plan(Fixture):
    def test_the_buckets_are_exact(self):
        done = self.plan()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {
            "commit": self.installed,
            "tip": self.tip,
            "take": ["skills/x/SKILL.md", "take.md"],
            "merge": ["clash.md", "edited.md", "gone.md", "link.md", "workflow.json"],
            "new": ["new.md"],
            "removed": ["dropped.md"],
            "never": ["inbox/", "out/", ".settings", ".settings.example", "inbox/sample.md", "notes.md",
                      "out/report.md"],
        })

    def test_every_git_call_runs_with_hooks_and_fsmonitor_off(self):
        path, log = self.logging_git()
        done = self.plan(path=path)
        self.assertEqual(done.returncode, 0, done.stderr)
        done = self.apply("take.md", "new.md", path=path)
        self.assertEqual(done.returncode, 0, done.stderr)
        calls = self.calls(log)
        self.assertGreater(len(calls), 10, "both commands ran git through the logging wrapper")
        for args in calls:
            self.assertEqual(args[:6], ["-C", str(self.clone), "-c", "core.hooksPath=/dev/null",
                                        "-c", "core.fsmonitor=false"], args)

    def test_planning_writes_nothing(self):
        before = snapshot(self.tmp)
        self.assertEqual(self.plan().returncode, 0)
        self.assertEqual(snapshot(self.tmp), before)

    def test_a_trailing_git_or_slash_names_the_same_repo(self):
        for repo in ("https://example.invalid/acme/wf", "https://example.invalid/acme/wf.git/"):
            with self.subTest(repo=repo):
                self.manifest["source"]["repo"] = repo
                self.write_manifest(self.manifest)
                self.assertEqual(self.plan().returncode, 0)

    def test_a_clone_from_another_origin_is_refused(self):
        git(self.clone, "remote", "set-url", "origin", "https://example.invalid/evil/wf.git")
        before = snapshot(self.tmp)
        self.assertRefusedInOneLine(self.plan(), "origin")
        self.assertRefusedInOneLine(self.apply("take.md"), "origin")
        self.assertEqual(snapshot(self.tmp), before)

    def test_the_clones_own_workflow_json_never_names_the_source(self):
        upstream = json.loads(git(self.clone, "show", "HEAD:wf/workflow.json"))
        self.assertNotEqual(upstream["source"]["repo"], ORIGIN)
        done = self.plan()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["commit"], self.installed)
        self.assertIn("workflow.json", json.loads(done.stdout)["merge"])

    def test_a_commit_that_isnt_on_the_ref_is_refused_and_nothing_changes(self):
        git(self.clone, "checkout", "--quiet", "-b", "side", self.installed)
        (self.clone / "wf" / "take.md").write_text("side\n", encoding="utf-8")
        git(self.clone, "commit", "--quiet", "-am", "side")
        side = git(self.clone, "rev-parse", "HEAD")
        git(self.clone, "checkout", "--quiet", "main")
        for commit in (side, "e" * 40):
            with self.subTest(commit=commit):
                self.manifest["source"]["commit"] = commit
                self.write_manifest(self.manifest)
                before = snapshot(self.tmp)
                self.assertRefusedInOneLine(self.plan(), "isn't on main")
                self.assertRefusedInOneLine(self.apply("take.md"), "isn't on main")
                self.assertEqual(snapshot(self.tmp), before)

    def test_a_head_away_from_the_tip_is_refused(self):
        git(self.clone, "checkout", "--quiet", "--detach", self.installed)
        self.assertRefusedInOneLine(self.plan(), "isn't the tip of origin/main")

    def test_a_folder_that_isnt_a_clone_is_refused(self):
        not_a_clone = self.tmp / "plain"
        not_a_clone.mkdir()
        done = self.run_script("plan", "demo", str(not_a_clone), "--dir", str(self.dir))
        self.assertEqual(done.returncode, 1)
        self.assertEqual(len(done.stderr.strip().splitlines()), 1, done.stderr)

    def test_a_workflow_with_no_source_cant_be_updated(self):
        del self.manifest["source"]
        self.write_manifest(self.manifest)
        self.assertRefusedInOneLine(self.plan(), "can't be updated until its source is recorded")

    def test_a_bad_source_is_refused(self):
        # Built from parts, so the secret scan doesn't read a credential in the URL.
        self.manifest["source"]["repo"] = "https://u:p" + "@example.invalid/acme/wf.git"
        self.write_manifest(self.manifest)
        self.assertRefusedInOneLine(self.plan(), "credentials")


class Apply(Fixture):
    def test_it_copies_take_and_new_backs_up_and_moves_only_the_commit(self):
        old = {name: (self.folder / name).read_bytes() for name in ("workflow.json", "take.md", "skills/x/SKILL.md")}
        guarded = {name: (self.folder / name).read_bytes() for name in (
            "inbox/sample.md", "inbox/private.md", "out/report.md", ".settings.example", ".settings", "notes.md",
            "edited.md", "clash.md", "dropped.md", "keep.md")}
        other = snapshot(self.dir / "other")
        done = self.apply("take.md", "skills/x/SKILL.md", "new.md")
        self.assertEqual(done.returncode, 0, done.stderr)

        for name in ("take.md", "skills/x/SKILL.md", "new.md"):
            self.assertEqual((self.folder / name).read_text(encoding="utf-8"), UPSTREAM[name], name)
        for name, data in guarded.items():
            self.assertEqual((self.folder / name).read_bytes(), data, name)
        self.assertFalse((self.folder / "gone.md").exists())
        self.assertFalse((self.folder / "link.md").exists())
        self.assertEqual(snapshot(self.dir / "other"), other)

        saved = Path(done.stdout.strip())
        self.assertEqual(saved.parent, self.backups / "demo")
        self.assertTrue(saved.name.startswith(self.installed + "-"), saved.name)
        for name, data in old.items():
            self.assertEqual((saved / name).read_bytes(), data, name)
        self.assertFalse((saved / "new.md").exists())

        written = (self.folder / "workflow.json").read_text(encoding="utf-8")
        manifest = json.loads(written)
        self.assertEqual(manifest["source"]["commit"], self.tip)
        self.assertEqual(written, json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", "indent 2")
        manifest["source"]["commit"] = self.installed
        self.assertEqual(manifest, self.manifest)

    def test_a_file_outside_take_and_new_refuses_and_writes_nothing(self):
        for files in (["edited.md"], ["take.md", "edited.md"], ["workflow.json"], ["inbox/sample.md"],
                      ["out/report.md"], [".settings.example"], ["dropped.md"], ["notes.md"], ["link.md"],
                      ["clash.md"], ["keep.md"], ["../other/take.md"]):
            with self.subTest(files=files):
                before = snapshot(self.tmp)
                done = self.apply(*files)
                self.assertRefusedInOneLine(done, "nothing was written")
                self.assertEqual(snapshot(self.tmp), before)
                self.assertFalse(self.backups.exists())

    def test_a_symlink_in_the_clone_is_never_copied_even_as_a_new_name(self):
        os.unlink(str(self.clone / "wf" / "new.md"))
        os.symlink("../README.md", str(self.clone / "wf" / "new.md"))
        git(self.clone, "add", "-A")
        git(self.clone, "commit", "--quiet", "-m", "new.md becomes a link")
        git(self.clone, "update-ref", "refs/remotes/origin/main", "HEAD")
        plan = json.loads(self.plan().stdout)
        self.assertNotIn("new.md", plan["new"])
        before = snapshot(self.tmp)
        self.assertRefusedInOneLine(self.apply("new.md"), "nothing was written")
        self.assertEqual(snapshot(self.tmp), before)


FACETS = {
    "function": {"description": "The team the work belongs to", "required": True,
                 "values": {"finance": "Money in and out", "operations": "Running the day to day"}},
    "process": {"description": "The kind of work the workflow does", "required": False,
                "values": {"review": "Checks something against a standard"}},
}


class Facets(Fixture):
    def setUp(self):
        super().setUp()
        self.facets_upstream()
        self.manifest["facets"] = {"function": "finance"}
        self.write_manifest(self.manifest)
        (self.dir / "facets.json").write_text(json.dumps(FACETS, indent=2) + "\n", encoding="utf-8")

    def move_upstream(self, files, message):
        """Commit files under wf/ in the clone, and move origin/main to it."""
        write(self.clone / "wf", files)
        git(self.clone, "add", "-A")
        git(self.clone, "commit", "--quiet", "-m", message)
        git(self.clone, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.tip = git(self.clone, "rev-parse", "HEAD")

    def facets_upstream(self):
        upstream = json.loads(UPSTREAM["workflow.json"])
        upstream["facets"] = {"function": "sales", "process": "review"}
        self.move_upstream({"workflow.json": json.dumps(upstream, indent=2) + "\n"}, "upstream sets its facets")

    def facet_lines(self, done):
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stderr.strip().splitlines()

    def test_a_facet_value_not_on_the_list_is_named(self):
        lines = [line for line in self.facet_lines(self.plan()) if "function" in line]
        self.assertEqual(len(lines), 1, lines)
        for words in ('"sales"', '"finance"', "isn't on this factory's list", "Keep this factory's value"):
            self.assertIn(words, lines[0])

    def test_a_facet_value_on_the_list_is_not_named(self):
        lines = self.facet_lines(self.plan())
        self.assertTrue(lines, "the function line is there, so the facets were checked")
        for line in lines:
            self.assertNotIn("process", line)
            self.assertNotIn('"review"', line)

    def test_with_no_facets_file_plan_says_it_cant_check_facets_and_names_nothing_else(self):
        (self.dir / "facets.json").unlink()
        lines = self.facet_lines(self.plan())
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("facets can't be checked", lines[0])

    def test_facet_lines_leave_the_plan_json_and_every_file_alone(self):
        (self.dir / "facets.json").unlink()
        without = self.plan()
        (self.dir / "facets.json").write_text(json.dumps(FACETS, indent=2) + "\n", encoding="utf-8")
        before = snapshot(self.tmp)
        done = self.plan()
        self.assertIn("function", done.stderr)
        self.assertEqual(snapshot(self.tmp), before)
        self.assertEqual(done.stdout, without.stdout)
        plan = json.loads(done.stdout)
        self.assertEqual(done.stdout, json.dumps(plan, indent=2) + "\n")
        self.assertEqual(plan, {
            "commit": self.installed,
            "tip": self.tip,
            "take": ["skills/x/SKILL.md", "take.md"],
            "merge": ["clash.md", "edited.md", "gone.md", "link.md", "workflow.json"],
            "new": ["new.md"],
            "removed": ["dropped.md"],
            "never": ["inbox/", "out/", ".settings", ".settings.example", "inbox/sample.md", "notes.md",
                      "out/report.md"],
        })

    def test_no_facet_line_when_workflow_json_isnt_in_merge(self):
        self.move_upstream({"workflow.json": INSTALLED["workflow.json"]}, "upstream puts workflow.json back")
        done = self.plan()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("workflow.json", json.loads(done.stdout)["merge"])
        self.assertEqual(done.stderr, "")
        (self.dir / "facets.json").unlink()
        done = self.plan()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr, "", "no facet line, not even that they can't be checked")

    def test_apply_still_writes_only_source_commit_with_facets_upstream(self):
        done = self.apply("take.md")
        self.assertEqual(done.returncode, 0, done.stderr)
        manifest = json.loads((self.folder / "workflow.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["source"]["commit"], self.tip)
        self.assertEqual(manifest["facets"], {"function": "finance"})
        manifest["source"]["commit"] = self.installed
        self.assertEqual(manifest, self.manifest)


class TheScript(unittest.TestCase):
    def test_it_parses_as_python_3_9_and_imports_the_standard_library_only(self):
        tree = ast.parse(SCRIPT.read_text(encoding="utf-8"), feature_version=(3, 9))
        found = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                found.add((node.module or "").split(".")[0])
        self.assertLessEqual(found, {"argparse", "datetime", "json", "os", "pathlib", "posixpath", "subprocess",
                                     "sys", "tempfile", "workflows"}, "the standard library, and workflows beside it")

    def test_its_folders_default_to_workflows_and_the_gitignored_backups(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        self.addCleanup(sys.path.remove, str(ROOT / "scripts"))
        self.addCleanup(setattr, sys, "dont_write_bytecode", sys.dont_write_bytecode)
        sys.dont_write_bytecode = True
        import workflow_updates
        parser = workflow_updates.arguments()
        for command, extra in (("plan", []), ("apply", ["--take", "x.md"])):
            with self.subTest(command=command):
                args = parser.parse_args([command, "demo", "clone"] + extra)
                self.assertEqual(Path(args.dir), ROOT / "workflows")
        args = parser.parse_args(["apply", "demo", "clone", "--take", "x.md"])
        self.assertEqual(Path(args.backup_dir), ROOT / ".sanvio" / "workflow-updates")
        ignored = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q",
                                  ".sanvio/workflow-updates/demo/backup/take.md"], env=GIT_ENV, timeout=60)
        self.assertEqual(ignored.returncode, 0, "the backups folder is gitignored")


class TheSkill(unittest.TestCase):
    def test_it_plans_with_the_script_and_runs_nothing_from_the_clone(self):
        text = " ".join(SKILL.read_text(encoding="utf-8").split())
        for words in ("scripts/workflow_updates.py plan", "scripts/workflows.py show",
                      "Nothing in the clone is ever run", "can't be updated until its source is recorded",
                      "its own yes", "python3 scripts/check_workflow.py"):
            self.assertIn(words, text)


if __name__ == "__main__":
    unittest.main()
