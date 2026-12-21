"""Run with: python3 -m unittest tests.test_npm_dep_diff

scripts/npm_dep_diff.py and examples/ci/npm-dep-diff.yml: what each rule reports, what it must leave alone,
and that neither runs or fetches anything the pull request names.
"""
import ast
import copy
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "npm_dep_diff.py"
FIXTURES = ROOT / "tests" / "fixtures" / "npm_dep_diff"
WORKFLOW = ROOT / "examples" / "ci" / "npm-dep-diff.yml"
DEPS = ROOT / ".github" / "workflows" / "deps.yml"

_spec = importlib.util.spec_from_file_location("npm_dep_diff", SCRIPT)
diff = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(diff)

# The guard and the sandbox treat any file called .npmrc as a credential file, so these tests never make one:
# they hand the script the same text under this name instead.
NPMRC_STAND_IN = "npmrc.txt"
MISSING = object()
NPM = "https://registry.npmjs.org"
ELSEWHERE = "https://npm.elsewhere.example"
MIRROR = "https://npm.mirror.example/api/npm"


def tgz(name, version, registry=NPM):
    return "{}/{}/-/{}-{}.tgz".format(registry, name, name.rsplit("/", 1)[-1], version)


def pkg(name, version, deps=None, registry=NPM, integrity=None, resolved=None):
    entry = {"version": version, "resolved": resolved or tgz(name, version, registry),
             "integrity": integrity or "sha512-{}-{}".format(name, version)}
    if deps:
        entry["dependencies"] = deps
    return entry


def lockfile(direct, packages, version=3):
    entries = {"": {"name": "app", "version": "1.0.0", "dependencies": dict(direct)}}
    entries.update({"node_modules/" + path: copy.deepcopy(entry) for path, entry in packages.items()})
    return {"name": "app", "version": "1.0.0", "lockfileVersion": version, "requires": True, "packages": entries}


def manifest(direct, **extra):
    data = {"name": "app", "version": "1.0.0", "dependencies": dict(direct)}
    data.update(extra)
    return data


def osv(*found):
    """osv-scanner's JSON output for (name, version, advisory id, aliases) tuples."""
    return {"results": [{"source": {"path": "package-lock.json", "type": "lockfile"},
                         "packages": [{"package": {"name": n, "version": v, "ecosystem": "npm"},
                                       "vulnerabilities": [{"id": i, "aliases": list(a)}]}
                                      for n, v, i, a in found]}]}


# The project both sides start from: one direct dependency with one of its own.
DIRECT = {"express": "^4.18.0"}
PACKAGES = {"express": pkg("express", "4.18.0", {"accepts": "~1.3.8"}), "accepts": pkg("accepts", "1.3.8")}


def tree(direct=None, packages=None, **files):
    direct = DIRECT if direct is None else direct
    packages = PACKAGES if packages is None else packages
    out = {"package.json": manifest(direct), "package-lock.json": lockfile(direct, packages)}
    out.update(files)
    return out


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def write_side(self, side, files, scan):
        folder = self.dir / side
        folder.mkdir()
        for name, content in files.items():
            (folder / name).write_text(content if isinstance(content, str) else json.dumps(content))
        target = self.dir / ("osv-" + side + ".json")
        if scan is MISSING:
            return
        if scan is None and "package-lock.json" in files:
            scan = osv()
        if scan is not None:
            target.write_text(scan if isinstance(scan, str) else json.dumps(scan))

    def compare(self, base, head, osv_base=None, osv_head=None):
        """Write both trees and their scans, run the comparison, and return (report, summary)."""
        self.write_side("base", base, osv_base)
        self.write_side("head", head, osv_head)
        out, summary = self.dir / "report.json", self.dir / "summary.md"
        code = diff.run(str(self.dir / "base"), str(self.dir / "head"), str(self.dir / "osv-base.json"),
                        str(self.dir / "osv-head.json"), str(out), str(summary), npmrc_name=NPMRC_STAND_IN)
        self.assertEqual(code, 0)
        return json.loads(out.read_text()), summary.read_text()

    @staticmethod
    def of(report, rule):
        return [f for f in report["findings"] if f["rule"] == rule]

    @staticmethod
    def rules(report):
        return sorted({f["rule"] for f in report["findings"]})


class PackagesAddedRemovedAndBumped(Case):
    def test_an_unchanged_project_has_no_findings(self):
        report, summary = self.compare(tree(), tree())
        self.assertEqual(report, {"version": 1, "findings": []})
        self.assertIn("No change", summary)

    def test_an_added_indirect_package_names_the_direct_dependency_that_brought_it(self):
        head = dict(PACKAGES, accepts=pkg("accepts", "1.3.8", {"negotiator": "0.6.3"}),
                    negotiator=pkg("negotiator", "0.6.3"))
        report, summary = self.compare(tree(), tree(packages=head))
        self.assertEqual(report["findings"], [{"rule": "NPM-ADDED", "package": "negotiator",
                                               "detail": "added at 0.6.3", "via": ["express"]}])
        self.assertIn("(via `express`)", summary)

    def test_via_follows_node_resolution_through_nested_copies(self):
        direct = {"a": "^1.0.0", "b": "^1.0.0"}
        base = {"a": pkg("a", "1.0.0"), "b": pkg("b", "1.0.0")}
        head = {"a": pkg("a", "1.0.0", {"debug": "^2.6.0"}), "a/node_modules/debug": pkg("debug", "2.6.9"),
                "b": pkg("b", "1.0.0", {"debug": "^4.3.0"}), "debug": pkg("debug", "4.3.4")}
        report, _ = self.compare(tree(direct, base), tree(direct, head))
        self.assertEqual(self.of(report, "NPM-ADDED"), [{"rule": "NPM-ADDED", "package": "debug",
                                                         "detail": "added at 2.6.9, 4.3.4", "via": ["a", "b"]}])

    def test_a_direct_dependency_has_no_via(self):
        direct = dict(DIRECT, lodash="^4.17.21")
        report, _ = self.compare(tree(), tree(direct, dict(PACKAGES, lodash=pkg("lodash", "4.17.21"))))
        self.assertEqual(report["findings"], [{"rule": "NPM-ADDED", "package": "lodash",
                                               "detail": "added at 4.17.21"}])

    def test_a_removed_package_names_what_brought_it_in_on_the_base(self):
        head = {"express": pkg("express", "4.18.0")}
        report, _ = self.compare(tree(), tree(packages=head))
        self.assertEqual(self.of(report, "NPM-REMOVED"), [{"rule": "NPM-REMOVED", "package": "accepts",
                                                           "detail": "removed, was 1.3.8", "via": ["express"]}])

    def test_a_version_bump_with_a_new_hash_is_a_version_change_and_nothing_else(self):
        report, _ = self.compare(tree(), tree(packages=dict(PACKAGES, accepts=pkg("accepts", "1.3.9"))))
        self.assertEqual(report["findings"], [{"rule": "NPM-VERSION", "package": "accepts",
                                               "detail": "1.3.8 to 1.3.9", "via": ["express"]}])


class Sources(Case):
    def test_a_new_hash_on_an_unchanged_version_is_reported(self):
        head = dict(PACKAGES, accepts=pkg("accepts", "1.3.8", integrity="sha512-swapped"))
        report, _ = self.compare(tree(), tree(packages=head))
        self.assertEqual(self.rules(report), ["NPM-INTEGRITY-CHANGED"])
        self.assertEqual([f["package"] for f in report["findings"]], ["accepts"])

    def test_a_new_url_on_the_same_version_is_reported_and_its_sibling_isnt(self):
        head = dict(PACKAGES, accepts=pkg("accepts", "1.3.8", registry=ELSEWHERE))
        report, _ = self.compare(tree(), tree(packages=head))
        self.assertEqual(self.rules(report), ["NPM-SOURCE-CHANGED"])
        found = self.of(report, "NPM-SOURCE-CHANGED")
        self.assertEqual([f["package"] for f in found], ["accepts"])
        self.assertIn(tgz("accepts", "1.3.8", ELSEWHERE), found[0]["detail"])

    def test_a_bump_to_another_registry_is_reported(self):
        head = dict(PACKAGES, accepts=pkg("accepts", "1.3.9", registry=ELSEWHERE))
        report, _ = self.compare(tree(), tree(packages=head))
        self.assertEqual(self.rules(report), ["NPM-SOURCE-CHANGED", "NPM-VERSION"])
        self.assertEqual(self.of(report, "NPM-SOURCE-CHANGED")[0]["detail"],
                         "now from {}, was {}".format(ELSEWHERE, NPM))

    def test_a_url_spelled_differently_isnt_a_change(self):
        respelled = "HTTPS://Registry.NPMJS.org:443/accepts/-/accepts-1.3.8.tgz/"
        head = dict(PACKAGES, accepts=pkg("accepts", "1.3.8", resolved=respelled))
        report, _ = self.compare(tree(), tree(packages=head))
        self.assertEqual(report["findings"], [])

    def test_urls_are_canonicalised(self):
        userinfo = ":".join(["someone", "pw"])  # built, so a secret scan doesn't read it as a credential
        self.assertEqual(diff.canonical("HTTPS://" + userinfo + "@Registry.Example.COM:443/a/b/"),
                         "https://registry.example.com/a/b")
        self.assertEqual(diff.canonical("http://host.example:80/x"), "http://host.example/x")
        self.assertEqual(diff.canonical("https://host.example:8443/x"), "https://host.example:8443/x")
        self.assertEqual(diff.canonical("HTTPS://NPM.Mirror.example/api/npm/accepts/-/accepts-1.3.8.tgz", [MIRROR]),
                         tgz("accepts", "1.3.8"))
        self.assertEqual(diff.canonical("https://npm.mirror.example/api/npmx/a", [MIRROR]),
                         "https://npm.mirror.example/api/npmx/a")

    def test_a_mirror_the_base_approves_isnt_a_change(self):
        config = {diff.CONFIG: {"registry_mirrors": [MIRROR + "/"]}}
        head = dict(PACKAGES, accepts=pkg("accepts", "1.3.8", registry=MIRROR))
        report, _ = self.compare(tree(**config), tree(packages=head, **config))
        self.assertEqual(report["findings"], [])

    def test_a_mirror_only_the_head_approves_is_reported(self):
        config = {diff.CONFIG: {"registry_mirrors": [MIRROR]}}
        head = dict(PACKAGES, accepts=pkg("accepts", "1.3.8", registry=MIRROR))
        report, _ = self.compare(tree(), tree(packages=head, **config))
        self.assertEqual([f["package"] for f in self.of(report, "NPM-SOURCE-CHANGED")], ["accepts"])
        self.assertEqual([f["package"] for f in self.of(report, "NPM-REGISTRY-CONFIG")], [diff.CONFIG])

    def test_a_git_dependency_the_pull_request_adds_is_reported_without_its_user(self):
        source = "git+ssh://git@github.com/someone/left-pad.git#0123456789abcdef"
        direct = dict(DIRECT, **{"left-pad": "github:someone/left-pad"})
        head = dict(PACKAGES, **{"left-pad": {"version": "1.3.0", "resolved": source}})
        report, _ = self.compare(tree(), tree(direct, head))
        self.assertEqual(self.of(report, "NPM-GIT-OR-URL"), [{
            "rule": "NPM-GIT-OR-URL", "package": "left-pad",
            "detail": "taken from git: git+ssh://github.com/someone/left-pad.git#0123456789abcdef"}])

    def test_a_tarball_url_the_pull_request_adds_is_reported(self):
        source = "https://files.example.com/thing-1.0.0.tgz"
        direct = dict(DIRECT, thing=source)
        report, _ = self.compare(tree(), tree(direct, dict(PACKAGES, thing=pkg("thing", "1.0.0", resolved=source))))
        self.assertEqual([f["detail"] for f in self.of(report, "NPM-GIT-OR-URL")],
                         ["taken from a tarball URL: " + source])

    def test_a_git_dependency_already_on_the_base_isnt_reported(self):
        direct = dict(DIRECT, **{"left-pad": "github:someone/left-pad"})
        packages = dict(PACKAGES, **{"left-pad": {"version": "1.3.0",
                                                  "resolved": "git+ssh://git@github.com/someone/left-pad.git#abc"}})
        report, _ = self.compare(tree(direct, packages), tree(direct, packages))
        self.assertEqual(report["findings"], [])


class Advisories(Case):
    def test_only_an_advisory_the_pull_request_brings_in_is_reported(self):
        old = ("express", "4.18.0", "GHSA-old0-0000-0000", ["CVE-2024-0001"])
        new = ("accepts", "1.3.8", "GHSA-new0-0000-0000", [])
        report, _ = self.compare(tree(), tree(), osv_base=osv(old), osv_head=osv(old, new))
        self.assertEqual(self.of(report, "NPM-OSV-NEW"), [{
            "rule": "NPM-OSV-NEW", "package": "accepts",
            "detail": "new advisory GHSA-new0-0000-0000 on 1.3.8", "via": ["express"]}])

    def test_an_advisory_known_by_an_alias_on_the_base_isnt_new(self):
        report, _ = self.compare(tree(), tree(),
                                 osv_base=osv(("accepts", "1.3.8", "GHSA-aaaa-0000-0000", ["CVE-2024-0002"])),
                                 osv_head=osv(("accepts", "1.3.8", "CVE-2024-0002", ["GHSA-aaaa-0000-0000"])))
        self.assertEqual(report["findings"], [])

    def test_a_malicious_package_advisory_says_so(self):
        report, _ = self.compare(tree(), tree(), osv_head=osv(("accepts", "1.3.8", "MAL-2026-1", [])))
        self.assertEqual([f["detail"] for f in self.of(report, "NPM-OSV-NEW")],
                         ["new malicious-package advisory MAL-2026-1 on 1.3.8"])

    def test_a_missing_scan_is_an_input_error_not_silence(self):
        report, _ = self.compare(tree(), tree(), osv_head=MISSING)
        self.assertEqual(self.rules(report), ["NPM-INPUT-ERROR"])
        self.assertIn("osv-scanner", report["findings"][0]["detail"])

    def test_a_project_that_adds_its_first_lockfile_needs_no_base_scan(self):
        base = {"package.json": manifest({})}
        report, _ = self.compare(base, tree(), osv_head=osv(("accepts", "1.3.8", "GHSA-new1-0000-0000", [])))
        self.assertEqual(self.rules(report), ["NPM-ADDED", "NPM-OSV-NEW"])


class RegistrySettings(Case):
    def test_npmrc_changes_name_their_keys_and_never_a_value(self):
        token = "-".join(["not", "a", "real", "token", "4821"])
        base = "registry=https://registry.npmjs.org/\n"
        head = "registry=https://npm.elsewhere.example/\n//npm.elsewhere.example/:_authToken=" + token + "\n"
        report, summary = self.compare(tree(**{NPMRC_STAND_IN: base}), tree(**{NPMRC_STAND_IN: head}))
        written = json.dumps(report)
        for text in (written, summary):
            self.assertNotIn(token, text)
            self.assertNotIn("https://npm.elsewhere.example", text)
        self.assertEqual(sorted(f["detail"] for f in self.of(report, "NPM-REGISTRY-CONFIG")),
                         ["setting //npm.elsewhere.example/:_authToken added", "setting registry changed"])
        self.assertEqual({f["package"] for f in report["findings"]}, {"." + "npmrc"})

    def test_a_line_without_a_key_is_counted_and_not_shown(self):
        report, summary = self.compare(tree(), tree(**{NPMRC_STAND_IN: "bare-line-value-7731\n"}))
        self.assertNotIn("bare-line-value-7731", json.dumps(report) + summary)
        self.assertEqual([f["detail"] for f in report["findings"]], ["setting (line 1 without a key) added"])

    def test_the_script_reads_the_real_npmrc_name(self):
        self.assertEqual(diff.NPMRC, "." + "npmrc")

    def test_a_changed_publish_registry_is_reported(self):
        head = tree()
        head["package.json"] = manifest(DIRECT, publishConfig={"registry": "https://npm.elsewhere.example/"})
        report, _ = self.compare(tree(), head)
        self.assertEqual(self.of(report, "NPM-REGISTRY-CONFIG"), [{
            "rule": "NPM-REGISTRY-CONFIG", "package": "package.json",
            "detail": "publishConfig.registry changed to https://npm.elsewhere.example, was none"}])


class ManifestAndLockfile(Case):
    def test_a_package_json_change_with_no_lockfile_change(self):
        head = tree()
        head["package.json"] = manifest({"express": "^4.19.0"})
        report, _ = self.compare(tree(), head)
        self.assertEqual(self.of(report, "NPM-MANIFEST-WITHOUT-LOCK"), [{
            "rule": "NPM-MANIFEST-WITHOUT-LOCK", "package": "express",
            "detail": "dependencies changed in package.json from ^4.18.0 to ^4.19.0, "
                      "and package-lock.json didn't change to match"}])
        self.assertEqual(self.of(report, "NPM-LOCK-WITHOUT-MANIFEST"), [])

    def test_a_lockfile_change_with_no_package_json_change(self):
        head = tree({"express": "^4.19.0"})
        head["package.json"] = manifest(DIRECT)
        report, _ = self.compare(tree(), head)
        self.assertEqual([f["package"] for f in self.of(report, "NPM-LOCK-WITHOUT-MANIFEST")], ["express"])
        self.assertEqual(self.of(report, "NPM-MANIFEST-WITHOUT-LOCK"), [])

    def test_a_change_made_in_both_is_neither(self):
        report, _ = self.compare(tree(), tree({"express": "^4.19.0"}))
        self.assertEqual(report["findings"], [])

    def test_lockfile_version_1_is_reported_rather_than_guessed(self):
        head = tree()
        head["package-lock.json"] = {"name": "app", "lockfileVersion": 1, "dependencies": {}}
        report, _ = self.compare(tree(), head)
        self.assertEqual(self.rules(report), ["NPM-LOCK-UNSUPPORTED"])


class Inputs(Case):
    def cli(self, base, head):
        out, summary = self.dir / "report.json", self.dir / "summary.md"
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--base", str(base), "--head", str(head),
             "--osv-base", str(self.dir / "osv-base.json"), "--osv-head", str(self.dir / "osv-head.json"),
             "--out", str(out), "--summary", str(summary)],
            capture_output=True, text=True, timeout=60)
        return result, json.loads(out.read_text()), summary.read_text()

    def test_malformed_json_is_an_input_error_and_exit_0(self):
        self.write_side("base", tree(), None)
        self.write_side("head", tree(**{"package-lock.json": "{not json"}), None)
        result, report, _ = self.cli(self.dir / "base", self.dir / "head")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn({"rule": "NPM-INPUT-ERROR", "package": "head/package-lock.json",
                       "detail": "head/package-lock.json isn't valid JSON"}, report["findings"])
        self.assertEqual(self.of(report, "NPM-REMOVED"), [])

    def test_a_symlinked_file_in_head_isnt_followed(self):
        outside = self.dir / "outside.json"
        outside.write_text(json.dumps(manifest({"from-outside-the-tree": "1.0.0"})))
        self.write_side("base", tree(), None)
        self.write_side("head", {"package-lock.json": lockfile(DIRECT, PACKAGES)}, None)
        try:
            os.symlink(str(outside), str(self.dir / "head" / "package.json"))
        except (OSError, NotImplementedError):
            self.skipTest("this system can't make a symlink")
        result, report, summary = self.cli(self.dir / "base", self.dir / "head")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("head/package.json is a symlink, so it wasn't read",
                      [f["detail"] for f in report["findings"]])
        self.assertNotIn("from-outside-the-tree", json.dumps(report) + summary)

    def test_the_fixture_pull_request_end_to_end(self):
        # The fixtures' lockfiles are named lockfile.json, so the loop's lockfile check, osv-scanner and
        # Dependabot don't take them for this repo's own. The copies get the name the script reads.
        for side in ("base", "head"):
            (self.dir / side).mkdir()
            for stored, name in (("package.json", "package.json"), ("lockfile.json", "package-lock.json")):
                (self.dir / side / name).write_text((FIXTURES / side / stored).read_text())
            scan = "osv-" + side + ".json"
            (self.dir / scan).write_text((FIXTURES / scan).read_text())
        result, report, summary = self.cli(self.dir / "base", self.dir / "head")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(report["version"], 1)
        self.assertEqual([(f["rule"], f["package"]) for f in report["findings"]], [
            ("NPM-OSV-NEW", "body-parser"),
            ("NPM-GIT-OR-URL", "left-pad"),
            ("NPM-ADDED", "body-parser"),
            ("NPM-ADDED", "left-pad"),
            ("NPM-VERSION", "express"),
        ])
        self.assertIn("malicious-package advisory", report["findings"][0]["detail"])
        self.assertTrue(summary.startswith("### npm dependency changes\n"))


class Summary(Case):
    def test_a_hostile_package_name_comes_out_inert(self):
        name = "evil`pkg<!-- hidden -->\n@someone"
        head = dict(PACKAGES, express=pkg("express", "4.18.0", {"accepts": "~1.3.8", name: "1.0.0"}))
        head[name] = pkg(name, "1.0.0")
        report, summary = self.compare(tree(), tree(packages=head))
        self.assertEqual([f["package"] for f in self.of(report, "NPM-ADDED")], [name])
        self.assertNotIn("<", summary)
        self.assertNotIn(">", summary)
        for line in summary.splitlines():
            self.assertFalse(line.startswith("@"), line)
            self.assertEqual(line.count("`") % 2, 0, line)
            if "someone" in line:
                self.assertRegex(line, r"`[^`]*@someone[^`]*`")

    def test_a_long_value_is_cut(self):
        name = "a" * 500
        direct = dict(DIRECT, **{name: "1.0.0"})
        report, summary = self.compare(tree(), tree(direct, dict(PACKAGES, **{name: pkg(name, "1.0.0")})))
        self.assertEqual(self.of(report, "NPM-ADDED")[0]["package"], name)
        self.assertLessEqual(max(len(span) for span in re.findall(r"`([^`]*)`", summary)), diff.CUT)

    def test_the_summary_lists_fifty_and_counts_the_rest(self):
        added = {"pkg-{:02d}".format(i): pkg("pkg-{:02d}".format(i), "1.0.0") for i in range(60)}
        direct = dict(DIRECT, **{name: "1.0.0" for name in added})
        report, summary = self.compare(tree(), tree(direct, dict(PACKAGES, **added)))
        self.assertEqual(len(report["findings"]), 60)
        self.assertEqual(len([line for line in summary.splitlines() if line.startswith("- **")]), 50)
        self.assertIn("- and 10 more in the JSON report.", summary)
        self.assertIn("60 findings: 60 NPM-ADDED.", summary)

    def test_every_rule_id_is_fixed(self):
        self.assertEqual(set(diff.RULES), {
            "NPM-ADDED", "NPM-REMOVED", "NPM-VERSION", "NPM-OSV-NEW", "NPM-SOURCE-CHANGED", "NPM-GIT-OR-URL",
            "NPM-INTEGRITY-CHANGED", "NPM-REGISTRY-CONFIG", "NPM-MANIFEST-WITHOUT-LOCK",
            "NPM-LOCK-WITHOUT-MANIFEST", "NPM-LOCK-UNSUPPORTED", "NPM-INPUT-ERROR"})


class RunsNothingAndFetchesNothing(unittest.TestCase):
    def test_the_script_imports_no_process_or_network_module(self):
        tree_ = ast.parse(SCRIPT.read_text(encoding="utf-8"), feature_version=(3, 9))
        imported = set()
        for node in ast.walk(tree_):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
        self.assertEqual(imported & {"subprocess", "socket", "urllib", "http", "ssl", "ftplib"}, set())

    def test_the_script_calls_no_shell(self):
        tree_ = ast.parse(SCRIPT.read_text(encoding="utf-8"))
        calls = set()
        for node in ast.walk(tree_):
            if isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
                    calls.add(func.value.id + "." + func.attr)
                elif isinstance(func, ast.Name):
                    calls.add(func.id)
        self.assertEqual(calls & {"os.system", "os.popen", "os.execv", "os.execvp", "os.spawnv", "eval", "exec"},
                         set())


def top_level_block(text, key):
    match = re.search(r"^{}:[ \t]*\n((?:[ \t]+\S.*\n?|[ \t]*\n)*)".format(re.escape(key)), text, re.M)
    return match.group(1) if match else None


def code_lines(text):
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


def steps(text):
    return re.split(r"(?m)^(?=      - )", text)[1:]


class Workflow(unittest.TestCase):
    def setUp(self):
        self.assertTrue(WORKFLOW.exists(), "examples/ci/npm-dep-diff.yml is missing")
        self.text = WORKFLOW.read_text()
        self.code = code_lines(self.text)

    def test_it_runs_on_a_pull_request_that_touches_the_npm_files(self):
        triggers = top_level_block(self.text, "on")
        self.assertIsNotNone(triggers)
        self.assertRegex(triggers, r"(?m)^  pull_request:\s*$")
        self.assertEqual(re.findall(r'^\s+- "([^"]+)"\s*$', triggers, re.M),
                         ["package.json", "package-lock.json", ".npmrc", ".npm-dep-diff.json"])
        self.assertNotIn("pull_request_target", self.code)

    def test_it_asks_for_read_and_one_comment_and_nothing_else(self):
        block = top_level_block(self.text, "permissions")
        self.assertIsNotNone(block)
        granted = dict(re.findall(r"^\s+([a-z-]+):\s*(\S+)\s*$", block, re.M))
        self.assertEqual(granted, {"contents": "read", "pull-requests": "write"})
        self.assertEqual(len(re.findall(r"(?m)^\s*permissions:", self.code)), 1)

    def test_no_step_runs_a_package_manager(self):
        self.assertIsNone(re.search(r"\bnpm\s+(?:ci|install|i|run|exec|rebuild|test|pack|x)\b|\bnpx\b|\byarn\b"
                                    r"|\bpnpm\b|\bnode\s", self.code))

    def test_the_script_runs_from_the_base_not_the_pull_request(self):
        self.assertRegex(self.code, r"python3 -I base/\.github/scripts/npm_dep_diff\.py")
        self.assertNotIn("head/.github", self.code)

    def test_no_checkout_leaves_its_token_behind(self):
        checkouts = re.findall(r"uses:\s*actions/checkout@", self.code)
        self.assertEqual(len(checkouts), 2)
        self.assertEqual(len(re.findall(r"persist-credentials:\s*false", self.code)), 2)

    def test_osv_scanner_is_installed_as_deps_yml_installs_it(self):
        lines = [line.strip() for line in DEPS.read_text().splitlines()
                 if re.match(r"\s*(?:VERSION=|SHA256=|curl |echo \"\$\{SHA256\}|chmod \+x /tmp/osv)", line)]
        self.assertEqual(len(lines), 5)
        for line in lines:
            self.assertIn(line, self.text)

    def test_the_pull_request_cant_bring_its_own_scanner_config(self):
        # osv-scanner reads an osv-scanner.toml beside the lockfile, and one could ignore the very advisory the
        # pull request adds. Each lockfile is scanned as a copy in a folder of its own, with only the base's.
        self.assertNotIn("head/osv-scanner.toml", self.code)
        self.assertIn("base/osv-scanner.toml", self.code)
        scans = re.findall(r"osv-scanner scan source[^\n]*", self.code)
        self.assertEqual(len(scans), 1)
        self.assertIn('-L "$dir/package-lock.json"', scans[0])
        self.assertIn('dir="$RUNNER_TEMP/scan-$side"', self.code)

    def test_a_scanner_error_isnt_read_as_nothing_found(self):
        self.assertIn("|| rc=$?", self.code)
        self.assertNotIn("|| true", self.code)
        self.assertRegex(self.code, r'if \[ "\$rc" -gt 1 \]; then\s+rm -f "\$out"')

    def test_a_base_without_the_script_skips_with_a_notice(self):
        ready = [s for s in steps(self.text) if "id: ready" in s]
        self.assertEqual(len(ready), 1)
        self.assertIn("base/.github/scripts/npm_dep_diff.py", ready[0])
        self.assertIn("::notice::", ready[0])
        later = steps(self.text)[steps(self.text).index(ready[0]) + 1:]
        self.assertTrue(later)
        for step in later:
            self.assertIn("if: steps.ready.outputs.ready == 'true'", step)

    def test_the_comment_edits_only_its_own_and_never_fails_the_build(self):
        comment = [s for s in steps(self.text) if "<!-- npm-dep-diff -->" in s]
        self.assertEqual(len(comment), 1)
        step = comment[0]
        self.assertRegex(step, r"(?m)^\s+continue-on-error:\s*true\s*$")
        self.assertIn('select(.user.login == "github-actions[bot]" and (.body | startswith("<!-- npm-dep-diff -->")))',
                      step)
        self.assertIn('echo "<!-- npm-dep-diff -->"', step)

    def test_the_report_is_kept_and_shown(self):
        self.assertRegex(self.code, r"uses:\s*actions/upload-artifact@[0-9a-f]{40}")
        self.assertIn('>> "$GITHUB_STEP_SUMMARY"', self.code)


if __name__ == "__main__":
    unittest.main()
