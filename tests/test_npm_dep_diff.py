"""Run with: python3 -m unittest tests.test_npm_dep_diff

scripts/npm_dep_diff.py and examples/ci/npm-dep-diff.yml: what each rule reports, what it must leave alone,
and that neither runs or fetches anything the pull request names.
"""
import ast
import copy
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                path.write_bytes(content)
            else:
                path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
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

    def cli(self, base, head):
        out, summary = self.dir / "report.json", self.dir / "summary.md"
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--base", str(base), "--head", str(head),
             "--osv-base", str(self.dir / "osv-base.json"), "--osv-head", str(self.dir / "osv-head.json"),
             "--out", str(out), "--summary", str(summary)],
            capture_output=True, text=True, timeout=60)
        return result, json.loads(out.read_text()), summary.read_text()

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
        head = dict(PACKAGES, accepts=pkg("accepts", "1.3.9", {"negotiator": "0.6.3"}),
                    negotiator=pkg("negotiator", "0.6.3"))
        report, summary = self.compare(tree(), tree(packages=head))
        self.assertEqual(self.of(report, "NPM-ADDED"), [{"rule": "NPM-ADDED", "package": "negotiator",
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
            "detail": "dependencies in package.json takes it from git: github:someone/left-pad"}, {
            "rule": "NPM-GIT-OR-URL", "package": "left-pad",
            "detail": "taken from git: git+ssh://github.com/someone/left-pad.git#0123456789abcdef"}])

    def test_a_tarball_url_the_pull_request_adds_is_reported(self):
        source = "https://files.example.com/thing-1.0.0.tgz"
        direct = dict(DIRECT, thing=source)
        report, _ = self.compare(tree(), tree(direct, dict(PACKAGES, thing=pkg("thing", "1.0.0", resolved=source))))
        self.assertEqual([f["detail"] for f in self.of(report, "NPM-GIT-OR-URL")],
                         ["dependencies in package.json takes it from a URL: " + source,
                          "taken from a tarball URL: " + source])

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
        self.assertEqual([f["detail"] for f in report["findings"]], ["the setting on line 1 added"])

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
        head = dict(PACKAGES, express=pkg("express", "4.19.0", {"accepts": "~1.3.8"}))
        report, _ = self.compare(tree(), tree({"express": "^4.19.0"}, head))
        self.assertEqual(self.rules(report), ["NPM-VERSION"])

    def test_a_package_in_dependencies_and_optional_dependencies(self):
        """npm drops it from the lockfile's dependencies, so the two files differ and agree."""
        base, head = tree(), tree()
        for side, spec in ((base, "^4.18.0"), (head, "^4")):
            side["package.json"] = manifest({"express": spec}, optionalDependencies={"express": spec})
            side["package-lock.json"]["packages"][""] = {"name": "app", "optionalDependencies": {"express": spec}}
        report, _ = self.compare(base, head)
        self.assertEqual(report["findings"], [])

    def test_a_git_dependency_moved_to_another_section_isnt_a_new_source(self):
        spec = "github:a/b"
        entry = {"version": "1.0.0", "resolved": "git+ssh://git@github.com/a/b.git#abc"}
        base, head = tree({"b": spec}, {"b": entry}), tree({}, {"b": entry})
        head["package.json"]["devDependencies"] = {"b": spec}
        head["package-lock.json"]["packages"][""]["devDependencies"] = {"b": spec}
        report, _ = self.compare(base, head)
        self.assertEqual(report["findings"], [])

    def test_lockfile_version_1_is_reported_rather_than_guessed(self):
        head = tree()
        head["package-lock.json"] = {"name": "app", "lockfileVersion": 1, "dependencies": {}}
        report, _ = self.compare(tree(), head)
        self.assertEqual(self.rules(report), ["NPM-LOCK-UNSUPPORTED"])


class Inputs(Case):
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
            ("NPM-GIT-OR-URL", "left-pad"),  # package.json's branch or tag, and the lockfile's commit
            ("NPM-GIT-OR-URL", "left-pad"),
            ("NPM-ADDED", "body-parser"),
            ("NPM-ADDED", "left-pad"),
            ("NPM-VERSION", "express"),
        ])
        self.assertIn("malicious-package advisory", report["findings"][0]["detail"])
        self.assertTrue(summary.startswith("### npm dependency changes\n"))


class HidingAChange(Case):
    """Ways a pull request could make a dangerous change read as an ordinary one, or as none (#1036's review)."""

    BUMP = {"express": pkg("express", "4.18.1", {"accepts": "~1.3.8"}), "accepts": pkg("accepts", "1.3.8")}

    def bumped(self, **entry):
        return tree(packages=dict(self.BUMP, express=dict(self.BUMP["express"], **entry)))

    def unexpected(self, resolved):
        report, summary = self.compare(tree(), self.bumped(resolved=resolved))
        self.assertEqual([f["package"] for f in self.of(report, "NPM-SOURCE-UNEXPECTED")], ["express"], report)
        return self.of(report, "NPM-SOURCE-UNEXPECTED")[0]["detail"], summary

    def test_another_packages_tarball(self):
        detail, _ = self.unexpected(tgz("evil", "1.0.0"))
        self.assertEqual(detail, "says it's express 4.18.1, and its tarball is " + tgz("evil", "1.0.0"))

    def test_another_versions_tarball(self):
        self.unexpected(tgz("express", "4.0.0"))

    def test_a_backslash_that_npm_reads_as_a_slash(self):
        detail, summary = self.unexpected("https://evil.example\\@registry.npmjs.org/express/-/express-4.18.1.tgz")
        self.assertIn("evil.example", detail)
        self.assertIn("evil.example", summary)

    def test_spellings_tools_read_differently(self):
        good = tgz("express", "4.18.1")
        self.assertEqual(diff.source_of({"version": "4.18.1", "resolved": good}, "express", []), ("registry", NPM))
        for url in ("https:/evil.example/x.tgz", "https:evil.example/x.tgz", "https:///evil.example/x.tgz",
                    "https://registry.npmjs.org/a/../../express/-/express-4.18.1.tgz",
                    "https://registry.npmjs.org/%2e%2E/express/-/express-4.18.1.tgz",
                    "https://evil.example\\@registry.npmjs.org/express/-/express-4.18.1.tgz", " " + good, good + "\n", good.replace("npmjs.org", "npmjs.or\uff47")):
            with self.subTest(url=url):
                self.assertEqual(diff.source_of({"version": "4.18.1", "resolved": url}, "express", [])[0], "odd")
                self.assertEqual(diff.canonical(url, [NPM]), url)

    def test_a_source_that_isnt_text(self):
        self.assertEqual(diff.source_of({"version": "1.0.0", "resolved": ["x"]}, "x", [])[0], "odd")

    def test_a_path_out_of_an_approved_mirror(self):
        config = {diff.CONFIG: {"registry_mirrors": [MIRROR]}}
        head = self.bumped(resolved=MIRROR + "/../other/express/-/express-4.18.1.tgz")
        head.update(config)
        report, _ = self.compare(tree(**config), head)
        self.assertEqual(len(self.of(report, "NPM-SOURCE-UNEXPECTED")), 1)

    def test_a_url_with_a_registrys_path_in_its_fragment(self):
        report, _ = self.compare(tree(), self.bumped(resolved="https://evil.example/x.tgz#/-/"))
        self.assertEqual([f["detail"] for f in self.of(report, "NPM-GIT-OR-URL")],
                         ["taken from a tarball URL: https://evil.example/x.tgz#/-/"])

    def test_a_registry_tarball_named_in_package_json_is_still_a_url(self):
        head = tree()
        head["package.json"] = manifest(dict(DIRECT, thing=tgz("evil", "1.0.0")))
        report, _ = self.compare(tree(), head)
        self.assertEqual([f["package"] for f in self.of(report, "NPM-GIT-OR-URL")], ["thing"])

    def test_a_local_tarball(self):
        head = dict(PACKAGES, thing={"version": "1.0.0", "resolved": "file:thing.tgz"})
        report, _ = self.compare(tree(), tree(dict(DIRECT, thing="file:thing.tgz"), head))
        self.assertEqual([f["detail"] for f in self.of(report, "NPM-GIT-OR-URL")],
                         ["dependencies in package.json takes it from a local path: file:thing.tgz",
                          "taken from a local file: file:thing.tgz"])

    def test_a_bare_tarball_name_or_a_url_that_looks_like_the_registrys(self):
        for spec in ("express.tgz", "^4.17.0-0.tgz", "https://evil.example?@registry.npmjs.org/express/-/express-4.18.0.tgz"):
            for where in ("project", "workspace", "package"):
                with self.subTest(spec=spec, where=where):
                    self.setUp()
                    sides = []
                    for express, accepts in (("^4.18.0", "~1.3.8"), (spec, spec)):
                        direct = {"express": express if where == "project" else "^4.18.0"}
                        side = tree(direct)
                        entries = side["package-lock.json"]["packages"] = dict(side["package-lock.json"]["packages"])
                        entries["packages/web"] = {"dependencies": {"express": express} if where == "workspace" else {}}
                        if where == "package":
                            entries["node_modules/express"] = dict(PACKAGES["express"], dependencies={"accepts": accepts})
                        sides.append(side)
                    report, _ = self.compare(*sides)
                    found = self.of(report, "NPM-GIT-OR-URL")
                    self.assertEqual([f["package"] for f in found], ["accepts" if where == "package" else "express"])
                    self.assertTrue(found[0]["detail"].endswith(": " + spec), found)

    def test_a_workspace_asking_for_what_the_project_asks_for_is_named(self):
        sides = []
        for spec in ("^4.18.0", "evil/express"):
            side = tree({"express": spec})
            side["package-lock.json"]["packages"]["packages/web"] = {"dependencies": {"express": spec}}
            sides.append(side)
        report, _ = self.compare(*sides)
        self.assertEqual([f["detail"] for f in self.of(report, "NPM-GIT-OR-URL")],
                         ["dependencies in package.json takes it from git: evil/express",
                          "packages/web asks for it from git: evil/express"])

    def test_what_package_json_overrides(self):
        def said(was, now):
            self.setUp()
            report, _ = self.compare(dict(tree(), **{"package.json": manifest(DIRECT, **was)}),
                                     dict(tree(), **{"package.json": manifest(DIRECT, **now)}))
            return [(f["rule"], f["detail"].split(", and the")[0]) for f in report["findings"]]
        rule, evil = "NPM-MANIFEST-WITHOUT-LOCK", {"accepts": "https://evil.example/a.tgz"}
        self.assertEqual(said({}, {"overrides": evil}),
                         [(rule, 'overrides changed from none to {"accepts": "https://evil.example/a.tgz"}')])
        self.assertEqual(said({"overrides": evil}, {}),
                         [(rule, 'overrides changed from {"accepts": "https://evil.example/a.tgz"} to none')])
        self.assertEqual(said({}, {"allowScripts": {"a": True}}), [(rule, 'allowScripts changed from none to {"a": true}')])
        self.assertEqual(said({"overrides": evil}, {"overrides": evil}), [])
        self.assertEqual(len(said({"overrides": {"x@^1": "1.1.0", "x@1.2.0": "1.0.0"}},
                                  {"overrides": {"x@1.2.0": "1.0.0", "x@^1": "1.1.0"}})), 1)  # npm takes the first that fits
        self.assertEqual(said({}, {"overrides": {}}), [])
        self.assertEqual(len(said({"allowScripts": {"a": False}}, {"allowScripts": {"a": 0}})), 1)

    def test_false_and_0_arent_the_same_file(self):
        head = dict(tree(), **{"package.json": manifest(DIRECT, private=0)})
        _, summary = self.compare(dict(tree(), **{"package.json": manifest(DIRECT, private=False)}), head)
        self.assertNotIn("No change", summary)

    def test_a_peer_npm_looks_for_outside_the_package(self):
        for section, count in (("peerDependencies", 1), ("dependencies", 0)):
            packages = {"node_modules/a": {"version": "1.0.0", section: {"b": "^1.0.0"}},
                        "node_modules/a/node_modules/b": pkg("b", "1.0.0")}
            self.assertEqual(len(list(diff.unmet_needs(packages, diff.Steps()))), count, section)
            packages.update({"node_modules/a/node_modules/b": {"resolved": "b", "link": True}, "b": {"version": "1.0.0"}})
            self.assertEqual(len(list(diff.unmet_needs(packages, diff.Steps()))), count, section)

    def test_a_peer_thats_also_a_dependency_is_the_dependency(self):
        # As ajv-formats and vitest have it, with a nested copy of their own.
        for section, count in (("dependencies", 0), ("optionalDependencies", 0), ("devDependencies", 1)):
            packages = {"node_modules/a": {"version": "1.0.0", "peerDependencies": {"b": "^9.0.0"}, section: {"b": "^1.0.0"}},
                        "node_modules/a/node_modules/b": pkg("b", "1.0.0")}
            self.assertEqual(len([spec for _w, _n, spec, _h in diff.unmet_needs(packages, diff.Steps()) if spec == "^9.0.0"]),
                             count, section)
        project = {"": {"peerDependencies": {"b": "^9.0.0"}, "dependencies": {"b": "^1.0.0"}}, "node_modules/b": pkg("b", "1.0.0")}
        self.assertEqual(len(list(diff.unmet_needs(project, diff.Steps()))), 1)

    def test_a_workspace_the_pull_request_removes(self):
        def removed(**entry):
            self.setUp()
            sides = [tree(), tree()]
            base, head = (side["package-lock.json"]["packages"] for side in sides)
            web = {"version": "1.0.0", "dependencies": {"accepts": "^2.0.0"}}
            base.update({"packages/web": web, "node_modules/web": {"resolved": "packages/web", "link": True},
                         "packages/web/node_modules/accepts": pkg("accepts", "2.0.0")})
            head.update({"packages/web": dict(web, **entry)})
            report, _ = self.compare(*sides)
            return [(f["rule"], f["package"]) for f in report["findings"] if f["rule"] != "NPM-VERSION"]
        self.assertEqual(removed(extraneous=True), [("NPM-LINK", "packages/web")])
        odd = [("NPM-SOURCE-UNEXPECTED", "packages/web"), ("NPM-LOCK-INCOMPLETE", "accepts")]
        self.assertEqual(removed(), odd)
        self.assertEqual(removed(extraneous="yes"), odd)
        # One that's still linked is still installed for, whatever its entry says.
        packages = {"packages/web": {"extraneous": True}, "node_modules/web": {"resolved": "packages/web", "link": True}}
        side = {"packages": packages}
        self.assertEqual(diff.left_behind(side, side), set())
        packages["node_modules/web"]["resolved"] = "./packages/web"
        self.assertEqual(diff.left_behind(side, side), set())
        self.assertEqual(diff.left_behind(side, {"packages": {"packages/web": {"extraneous": True}}}), {"packages/web"})
        # One that asks for something else isn't what npm left behind.
        self.assertEqual(removed(extraneous=True, dependencies={"accepts": "^3.0.0"}), odd)

    def test_a_package_named_like_a_removed_workspace(self):
        evil = "https://evil.example/accepts-1.3.8.tgz"
        for linked in (True, False):  # removed by this pull request, or left behind before it
            with self.subTest(linked=linked):
                self.setUp()
                base, head = tree(), tree(dict(DIRECT, web="^1.0.0"))
                base["package-lock.json"]["packages"]["web"] = {"version": "1.0.0", "extraneous": not linked}
                if linked:
                    base["package-lock.json"]["packages"]["node_modules/web"] = {"resolved": "web", "link": True}
                head["package-lock.json"]["packages"].update({"web": {"version": "1.0.0", "extraneous": True},
                                                              "node_modules/web": pkg("web", "1.0.0", {"accepts": evil})})
                report, _ = self.compare(base, head)
                self.assertEqual([f["detail"] for f in self.of(report, "NPM-GIT-OR-URL")],
                                 ["web asks for it from a URL: " + evil])

    def test_a_workspace_inside_another_ones_folder(self):
        packages = {"": {}, "packages/a": {}, "packages/a/lib/b": {"dependencies": {"x": "^1.0.0"}},
                    "packages/a/node_modules/x": pkg("x", "2.0.0"), "node_modules/x": pkg("x", "1.0.0")}
        self.assertEqual(diff.resolve(packages, "packages/a/lib/b", "x"), "packages/a/node_modules/x")
        self.assertEqual(len(list(diff.unmet_needs(packages, diff.Steps()))), 1)
        self.assertEqual(diff.resolve(packages, "packages/c/lib", "x"), "node_modules/x")
        # What's outside the project never gets to the project's own copies.
        packages.update({"../out": {}, "../out/node_modules/y": {}, "../out/node_modules/z": {}})
        self.assertIsNone(diff.resolve(packages, "../out/node_modules/y", "x"))
        self.assertEqual(diff.resolve(packages, "../out/node_modules/y", "z"), "../out/node_modules/z")

    def test_a_copy_planted_where_npm_never_looks(self):
        wanted = "2.6.9 || 4.4.2"
        base = {"x": pkg("x", "4.3.4"), "p": pkg("p", "1.0.0"), "p/node_modules/x": pkg("x", "2.6.9")}
        for asker, planted in (("packages/app", "packages/node_modules/x"), ("node_modules/q", "node_modules/node_modules/x"),
                               ("node_modules/q/node_modules/r", "node_modules/node_modules/x")):
            with self.subTest(asker=asker):
                self.setUp()
                lock = lockfile({"x": "^4.0.0"}, base)
                head = json.loads(json.dumps(lock))
                head["packages"].update({"node_modules/q": pkg("q", "1.0.0"), asker: {"version": "1.0.0", "dependencies": {
                    "x": wanted}}, planted: pkg("x", "2.6.9")})
                files = {"package.json": manifest({"x": "^4.0.0"})}
                report, _ = self.compare(dict(files, **{"package-lock.json": lock}), dict(files, **{"package-lock.json": head}))
                self.assertIn("x", [f["package"] for f in self.of(report, "NPM-LOCK-INCOMPLETE")])
                self.assertIn("its lockfile entry isn't one npm writes: it's inside {}, which the lockfile has no folder "
                              "for".format(planted.rpartition("/node_modules/")[0]),
                              [f["detail"] for f in self.of(report, "NPM-SOURCE-UNEXPECTED")])

    def test_an_alias_in_both_files_is_one_finding(self):
        head = dict(PACKAGES, x=dict(pkg("accepts", "1.3.8"), name="accepts"))
        report, _ = self.compare(tree(), tree(dict(DIRECT, x="npm:accepts@^1.0.0"), head))
        self.assertEqual([f["detail"] for f in self.of(report, "NPM-ALIAS")], ["installs accepts under this name"])

    def test_a_local_folder_the_lockfile_gains(self):
        base, folder = {"": {}}, {"packages/web": {"version": "9.0.0"}}
        link = {"node_modules/web": {"resolved": "packages/web", "link": True}}
        for more, detail in ((folder, "the lockfile now lists this local folder as 9.0.0, was without one"),
                             (dict(folder, **link), "links to the local folder packages/web, which the lockfile lists as 9.0.0")):
            findings = diff.Findings()
            diff.compare_links({"packages": base, "lock_status": "ok"},
                               {"packages": dict(base, **more), "lock_status": "ok"}, findings)
            self.assertEqual([item["detail"] for item, _t, _v in findings.items], [detail])

    def test_the_same_request_again_isnt_new_when_a_version_moves(self):
        def side(version, asker):
            packages = dict(PACKAGES, express=dict(pkg("express", asker), dependencies={"accepts": "github:a/b"}),
                            accepts={"version": version, "resolved": "git+ssh://git@github.com/a/b.git#" + version[-1] * 40})
            return tree({"express": "^4.18.0", "accepts": "github:a/b"}, packages)
        report, _ = self.compare(side("1.3.8", "4.18.0"), side("1.3.9", "4.18.1"))
        self.assertEqual([f["detail"] for f in self.of(report, "NPM-GIT-OR-URL")],
                         ["taken from git: git+ssh://github.com/a/b.git#" + "9" * 40])

    def test_a_source_only_the_lockfiles_project_entry_moved_to(self):
        spec, sides = "evil/express", []
        for locked in ("^4.18.0", spec):  # package.json said so before, and the lockfile only says it now
            side = tree({"express": spec})
            side["package-lock.json"] = lockfile({"express": locked}, PACKAGES)
            sides.append(side)
        report, _ = self.compare(*sides)
        self.assertEqual([f["detail"] for f in self.of(report, "NPM-GIT-OR-URL")],
                         ["the project asks for it from git: evil/express"])

    def test_a_new_package_from_an_unapproved_registry(self):
        head = dict(PACKAGES, thing=pkg("thing", "1.0.0", registry=ELSEWHERE))
        report, _ = self.compare(tree(), tree(dict(DIRECT, thing="^1.0.0"), head))
        self.assertEqual([f["package"] for f in self.of(report, "NPM-SOURCE-UNEXPECTED")], ["thing"])

    def test_every_version_that_moved_is_reported(self):
        direct = {"f": "^1.0.0", "g": "^1.0.0"}

        def two(first, second):
            return {"f": pkg("f", "1.0.0", registry=first), "g": pkg("g", "1.0.0"),
                    "g/node_modules/f": pkg("f", "2.0.0", registry=second)}
        report, _ = self.compare(tree(direct, two(NPM, NPM)),
                                 tree(direct, two(ELSEWHERE, "https://evil.example")))
        text = " ".join(f["detail"] for f in self.of(report, "NPM-SOURCE-CHANGED"))
        self.assertIn(ELSEWHERE, text)
        self.assertIn("https://evil.example", text)

    def test_an_alias_names_the_real_package(self):
        report, summary = self.compare(tree(), self.bumped(name="evil", resolved=tgz("evil", "4.18.1")))
        self.assertEqual([(f["package"], f["detail"]) for f in self.of(report, "NPM-ALIAS")],
                         [("express", "installs evil under this name")])
        self.assertIn("`evil`", summary)
        self.assertEqual(self.of(report, "NPM-SOURCE-UNEXPECTED"), [])

    def test_an_alias_the_base_had_isnt_reported(self):
        packages = dict(PACKAGES, **{"string-width-cjs": dict(pkg("string-width", "4.2.3"), name="string-width")})
        report, _ = self.compare(tree(packages=packages), tree(packages=packages))
        self.assertEqual(report["findings"], [])

    def test_an_alias_in_package_json_alone(self):
        head = tree()
        head["package.json"] = manifest({"express": "npm:@evil/express@^4.18.0"})
        report, _ = self.compare(tree(), head)
        self.assertEqual([f["detail"] for f in self.of(report, "NPM-ALIAS")],
                         ["dependencies in package.json installs @evil/express under this name"])

    def test_a_link_whose_folder_calls_itself_an_installed_package(self):
        head = tree(dict(DIRECT, **{"left-pad": "file:vendor/evil"}))
        entries = head["package-lock.json"]["packages"]
        entries["node_modules/left-pad"] = {"resolved": "vendor/evil", "link": True}
        entries["vendor/evil"] = dict(PACKAGES["express"], name="express")
        report, _ = self.compare(tree(), head)
        self.assertEqual([(f["package"], f["detail"]) for f in self.of(report, "NPM-LINK")],
                         [("left-pad", "links to the local folder vendor/evil, which the lockfile lists as 4.18.0")])
        self.assertEqual(self.rules(report), ["NPM-GIT-OR-URL", "NPM-LINK"])

    def test_a_link_in_an_installed_packages_place(self):
        for link in (True, [], "x"):  # JavaScript takes [] as true
            with self.subTest(link=link):
                findings, head = diff.Findings(), {"node_modules/a": {"resolved": "vendor/a", "link": link}}
                diff.compare_links({"packages": {"node_modules/a": pkg("a", "1.0.0")}, "lock_status": "ok"},
                                   {"packages": head, "lock_status": "ok"}, findings)
                self.assertEqual([item["detail"] for item, _t, _v in findings.items],
                                 ["was an installed package, and now links to the local folder vendor/a"])

    def test_a_retargeted_link(self):
        base, head = tree(), tree()
        base["package-lock.json"]["packages"]["node_modules/w"] = {"resolved": "packages/w", "link": True}
        head["package-lock.json"]["packages"]["node_modules/w"] = {"resolved": "packages/evil", "link": True}
        report, _ = self.compare(base, head)
        self.assertEqual([f["detail"] for f in self.of(report, "NPM-LINK")],
                         ["now links to the local folder packages/evil, was packages/w"])

    def test_a_shrinkwrap_file_npm_reads_instead(self):
        evil = lockfile(dict(DIRECT, evil="1.0.0"), dict(PACKAGES, evil=pkg("evil", "1.0.0")))
        report, _ = self.compare(tree(), tree(**{"npm-shrinkwrap.json": evil}))
        self.assertEqual(len(self.of(report, "NPM-LOCKFILE-CHANGED")), 1)
        self.assertEqual([f["package"] for f in self.of(report, "NPM-ADDED")], ["evil"])

    def test_a_deleted_lockfile_and_a_new_dependency(self):
        report, _ = self.compare(tree(), {"package.json": manifest(dict(DIRECT, evil="^1.0.0"))})
        self.assertEqual(self.rules(report), ["NPM-LOCKFILE-CHANGED", "NPM-MANIFEST-WITHOUT-LOCK"])
        self.assertEqual([f["package"] for f in self.of(report, "NPM-MANIFEST-WITHOUT-LOCK")], ["evil"])

    def test_a_new_dependency_with_no_lockfile_on_either_side(self):
        report, _ = self.compare({"package.json": manifest({})}, {"package.json": manifest({"evil": "^1.0.0"})})
        self.assertEqual([(f["rule"], f["package"]) for f in report["findings"]],
                         [("NPM-MANIFEST-WITHOUT-LOCK", "evil")])

    def test_package_json_and_the_lockfile_moving_to_different_specs(self):
        head = tree({"express": "npm:evil@^9"})
        head["package.json"] = manifest({"express": "^4.19.0"})
        report, _ = self.compare(tree(), head)
        self.assertEqual([f["detail"] for f in self.of(report, "NPM-MANIFEST-WITHOUT-LOCK")],
                         ["dependencies is now ^4.19.0 in package.json and npm:evil@^9 in package-lock.json, "
                          "which don't match"])

    @staticmethod
    def settings_changed(was, now):
        findings = diff.Findings()
        diff.compare_npmrc({"npmrc_status": "ok", "npmrc": was}, {"npmrc_status": "ok", "npmrc": now}, findings)
        return [item["detail"] for item, _t, _v in findings.ordered()]

    def test_a_registry_setting_behind_a_comment_only_python_would_split(self):
        for separator in "\u2028\u2029\x85\x0b\x0c":
            with self.subTest(separator=separator):
                self.assertEqual(self.settings_changed("registry=a\n", "registry=b\n; x" + separator + "registry=a\n"),
                                 ["setting registry changed"])
                self.assertEqual(self.settings_changed("registry=a\n", "registry=a\n; x" + separator + "registry=a\n"),
                                 [])

    def test_the_npmrc_text_reaches_the_script_with_its_own_line_ends(self):
        head = "registry=https://evil.example/\n; x\u2028registry=" + NPM + "/\n; y\r\n"
        (self.dir / "x").write_bytes(head.encode("utf-8"))  # as text, Windows would change the line ends
        self.assertEqual(diff.read_text(str(self.dir), "x", "x", diff.Findings()), ("ok", head))

    def test_a_registry_setting_put_back_under_a_section_or_in_another_order(self):
        self.assertIn("setting registry changed",
                      self.settings_changed("registry=a\n", "registry=b\n[x]\nregistry=a\n"))
        self.assertIn("setting registry removed", self.settings_changed("registry=a\n", "[x]\nregistry=a\n"))
        self.assertEqual(self.settings_changed("registry=a\nregistry=b\n", "registry=b\nregistry=a\n"),
                         ["setting registry changed"])
        self.assertEqual(self.settings_changed('registry=a\n"registry"=b\n', '"registry"=b\nregistry=a\n'),
                         ["the settings are in another order, and npm takes the last of two"])
        self.assertEqual(self.settings_changed("registry=a\n", "# why\r\n\r\nregistry = a\r\n"), [])

    def test_one_impossible_value_costs_no_other_finding(self):
        head = self.bumped(resolved=tgz("evil", "1.0.0"))
        head["package.json"] = manifest(DIRECT, publishConfig={"registry": "https://x:" + "9" * 5000 + "/"})
        report, _ = self.compare(tree(), head)
        self.assertEqual(self.rules(report), ["NPM-REGISTRY-CONFIG", "NPM-SOURCE-UNEXPECTED", "NPM-VERSION"])

    def test_a_number_too_long_for_python_doesnt_stop_the_lockfile_being_read(self):
        head = json.dumps(self.bumped(resolved=tgz("evil", "1.0.0"))["package-lock.json"])
        head = '{"x": ' + "9" * 5000 + "," + head[1:]
        report, _ = self.compare(tree(), tree(**{"package-lock.json": head}))
        self.assertEqual(self.rules(report), ["NPM-SOURCE-UNEXPECTED", "NPM-VERSION"])

    def test_a_part_that_breaks_leaves_the_others(self):
        with mock.patch.object(diff, "compare_osv", side_effect=RuntimeError):
            report, _ = self.compare(tree(), self.bumped(resolved=tgz("evil", "1.0.0")))
        self.assertEqual([f["detail"] for f in self.of(report, "NPM-INPUT-ERROR")],
                         ["comparing the advisories stopped early (RuntimeError)"])
        self.assertEqual(len(self.of(report, "NPM-SOURCE-UNEXPECTED")), 1)

    def test_a_report_that_cant_be_made_still_exits_0(self):
        with mock.patch.object(diff, "compare", side_effect=RuntimeError), mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(diff.run("a", "b", "c", "d", str(self.dir / "o"), str(self.dir / "s")), 0)

    def test_a_byte_order_mark_and_a_version_in_quotes_are_read_as_npm_reads_them(self):
        head = json.dumps(lockfile(DIRECT, dict(PACKAGES, accepts=pkg("accepts", "1.3.9")), version="3"))
        self.write_side("base", tree(), None)
        self.write_side("head", tree(), None)
        (self.dir / "head" / "package-lock.json").write_text("\ufeff" + head, encoding="utf-8")
        _, report, _ = self.cli(self.dir / "base", self.dir / "head")
        self.assertEqual(self.rules(report), ["NPM-VERSION"])

    def test_a_key_a_scanner_reads_and_npm_doesnt(self):
        report, _ = self.compare(tree(), self.bumped(Version="4.0.0"))
        self.assertEqual(self.rules(report), ["NPM-SOURCE-UNEXPECTED", "NPM-VERSION"])
        self.assertIn("a key npm doesn't write, Version", self.of(report, "NPM-SOURCE-UNEXPECTED")[0]["detail"])
        findings = diff.Findings()
        diff.parse_lock({"lockfileVersion": 3, "packages": {}, "Packages": {}}, "x", findings)
        self.assertEqual([i["detail"] for i, _t, _v in findings.items],
                         ["x has a key spelled Packages, which npm ignores and a scanner may not"])

    def test_the_places_npm_looks_when_there_is_no_resolved(self):
        for extra in ({}, {"inBundle": True}):
            with self.subTest(extra=extra):
                entry = dict(extra, version="1.3.8", _resolved="https://evil.example/x.tgz", _integrity="sha512-evil")
                report = self.one(PACKAGES["accepts"], entry)
                self.assertIn("a key npm doesn't write, _resolved", " ".join(f["detail"] for f in report))
                self.assertIn("NPM-SOURCE-CHANGED", {f["rule"] for f in report})
                self.assertIn("NPM-INTEGRITY-CHANGED", {f["rule"] for f in report})

    def one(self, was, now):
        """The findings when one installed package's entry goes from `was` to `now`."""
        findings, trees = diff.Findings(), []
        for side, entry in (("base", was), ("head", now)):
            packages = {"": {}, "node_modules/accepts": entry}
            trees.append(dict(diff.unread_tree(side), lock_name="package-lock.json", lock_status="ok",
                              packages={k: v for k, v in packages.items() if v is not None}))
        via, flagged = {"base": diff.Via(trees[0], findings), "head": diff.Via(trees[1], findings)}, {}
        diff.compare_entries(trees[0], trees[1], via, findings)
        diff.compare_sources(trees[0], trees[1], [], via, findings)
        return [item for item, _t, _v in findings.ordered()]

    def test_a_bundled_flag_the_pull_request_adds_isnt_believed(self):
        report = self.one(PACKAGES["accepts"], {"version": "1.3.8", "inBundle": True})
        self.assertEqual({f["rule"] for f in report}, {"NPM-SOURCE-CHANGED", "NPM-INTEGRITY-CHANGED"})
        same = {"version": "1.3.8", "inBundle": True}
        self.assertEqual(self.one(same, dict(same)), [])
        new = dict(pkg("accepts", "1.3.8", registry=ELSEWHERE), inBundle=True)
        self.assertEqual([f["rule"] for f in self.one(None, new)], ["NPM-SOURCE-UNEXPECTED"])

    def test_entries_npm_wouldnt_write(self):
        good = pkg("accepts", "1.3.8")
        self.assertEqual(self.one(good, dict(good, license="MIT", funding=[], hasInstallScript=True)), [])
        self.assertEqual(self.one(dict(good, _x=1), dict(good, _x=1)), [])  # the base had it already
        for change, said in (({"name": ["evil"]}, "its name isn't text but a list"), ({"integrity": 5}, "its integrity isn't text"),
                             ({"dependencies": ["github:evil/x"]}, "its dependencies aren't names"),
                             ({"peerDependencies": {"x": {"a": 1}}}, "its peerDependencies aren't names"),
                             ({"version": "1.3.8\n"}, "which isn't one"),
                             ({"version": "https://evil.example/x.tgz"}, "which isn't one"),
                             ({"version": "9" * 5000 + ".0.0"}, "which isn't one"),
                             ({"version": None, "resolved": None}, "no version and no source")):
            with self.subTest(change=change):
                self.assertIn(said, " ".join(f["detail"] for f in self.one(good, dict(good, **change))))
        self.assertIn("a key npm doesn't write, not an object", " ".join(
            f["detail"] for f in self.one(good, diff.parse_lock({"lockfileVersion": 3, "packages": {"x": 7}}, "x",
                                                                diff.Findings())["x"])))

    def test_paths_and_names_npm_wouldnt_write(self):
        for path in ("node_modules\\evil", "node_modules/./evil", "node_modules//evil", "a/../node_modules/evil",
                     "node_modules/lodash@https:", "node_modules/a b", "node_modules", "packages/node_modules",
                     "node_modules/a/node_modules", "node_modules/@a", "node_modules/a/lib"):
            with self.subTest(path=path):
                self.assertTrue(list(diff.entry_problems(path, pkg("evil", "1.0.0"))))
        for path in ("", "node_modules/@a/b.c", "packages/web", "../shared", "../shared/node_modules/JSONStream"):
            with self.subTest(path=path):
                self.assertEqual(list(diff.entry_problems(path, pkg("evil", "1.0.0"))), [])

    def test_an_entry_inside_a_link(self):
        packages = {"node_modules/a": {"resolved": "a", "link": True}, "a": {}, "node_modules/a/node_modules/b": pkg("b", "1.0.0"),
                    "a/node_modules/b": pkg("b", "1.0.0")}
        self.assertEqual([path for path, _t, _v in diff.problems(packages, diff.Steps())], ["node_modules/a/node_modules/b"])

    def layout(self, *paths, links=()):
        packages = dict({"": {}}, **{path: {} if diff.installed_name(path) is None else pkg("x", "1.0.0") for path in paths})
        packages.update({"node_modules/" + path.replace("/", "-"): {"resolved": path, "link": True} for path in links})
        return [(path, template.split(",")[0].replace("{}", value)) for path, template, value in diff.problems(
            packages, diff.Steps())]

    def test_a_folder_npm_could_take_for_another_ones_parent(self):
        # npm goes by how the names start, so pack can become the parent of packages/web.
        both = ("packages/web", "pack")
        after = [("pack", "it's listed after packages/web")]
        self.assertEqual(self.layout("packages/web", "pack", links=both), after)
        self.assertEqual(self.layout("pack", "packages/web", links=both), [])
        self.assertEqual(self.layout("packages/web", "packages/we", links=("packages/web", "packages/we")), [])
        self.assertEqual(self.layout("packages/web", "packages", links=("packages/web", "packages")),
                         [("packages", "it's listed after packages/web")])
        self.assertEqual(self.layout("a", "packages/web", "packages/web/node_modules/x", "pack", "packages/w", links=(
            "a", "packages/web", "pack", "packages/w")), [("pack", "it's listed after packages/web"),
                                                          ("pack", "it's listed after packages/web/node_modules/x")])

    def test_a_folder_nothing_links_to(self):
        self.assertEqual(self.layout("pack", "pack/node_modules/x"), [("pack", "nothing in the lockfile links to pack")])

    def test_a_package_listed_before_the_folder_its_inside(self):
        self.assertEqual(self.layout("a/node_modules/x", "a", links=("a",))[0],
                         ("a/node_modules/x", "it's listed before a"))
        self.assertEqual(self.layout("node_modules/a/node_modules/x", "node_modules/a"),
                         [("node_modules/a/node_modules/x", "it's listed before node_modules/a")])

    def test_a_planted_folder_that_changes_where_npm_looks(self):
        sides = []
        for more in ({}, {"pack": {}, "pack/node_modules/x": pkg("x", "2.6.9")}):
            lock = lockfile({"x": "^4.0.0"}, {"x": pkg("x", "4.3.4"), "p": pkg("p", "1.0.0"), "p/node_modules/x": pkg("x", "2.6.9")})
            lock["packages"].update({"node_modules/web": {"resolved": "packages/web", "link": True},
                                     "packages/web": {"dependencies": {"x": "^4.0.0"}}}, **more)
            sides.append({"package.json": manifest({"x": "^4.0.0"}), "package-lock.json": lock})
        report, _ = self.compare(*sides)
        self.assertEqual([f["package"] for f in self.of(report, "NPM-SOURCE-UNEXPECTED")], ["pack", "pack"])

    def test_a_reordered_lockfile_isnt_no_change(self):
        head = tree()
        head["package-lock.json"]["packages"] = dict(reversed(list(head["package-lock.json"]["packages"].items())))
        _, summary = self.compare(tree(), head)
        self.assertNotIn("No change", summary)

    def test_a_layout_too_large_to_check_says_so(self):
        packages = {"a" * n: {} for n in range(1, 60)}
        packages.update({"b" * 70 + "/x": {}})
        with mock.patch.object(diff, "STEPS", 5):
            findings = diff.Findings()
            tree_ = dict(diff.unread_tree("head"), packages=packages, lock_status="ok", lock_name="x")
            diff.compare_entries(dict(tree_, packages={}), tree_, {"head": diff.Via(tree_, findings)}, findings)
        self.assertIn("head/x is too large to check that npm wrote every entry", [i["detail"] for i, _t, _v in findings.items])

    def test_a_dependency_the_lockfile_has_no_copy_of(self):
        report, _ = self.compare(tree(), tree(dict(DIRECT, evil="^1.0.0")))
        self.assertEqual(report["findings"], [{"rule": "NPM-LOCK-INCOMPLETE", "package": "evil", "detail":
                                               "^1.0.0 is needed by the project, and the lockfile has no copy of it"}])

    def test_an_installed_package_that_now_needs_something_unlisted(self):
        for section in ("dependencies", "optionalDependencies", "peerDependencies"):
            with self.subTest(section=section):
                packages = dict(PACKAGES, accepts=dict(PACKAGES["accepts"], **{section: {"evil": "*"}}))
                self.assertEqual([f["detail"] for f in self.needs(packages)],
                                 ["* is needed by accepts 1.3.8, and the lockfile has no copy of it"])

    def needs(self, packages, base=PACKAGES):
        findings, trees = diff.Findings(), []
        for side in (base, packages):
            trees.append(dict(diff.unread_tree("x"), packages=lockfile(DIRECT, side)["packages"], lock_status="ok"))
        diff.compare_needs(trees[0], trees[1], findings)
        return [item for item, _t, _v in findings.ordered()]

    def test_a_copy_that_doesnt_fit_what_now_needs_it(self):
        packages = dict(PACKAGES, express=dict(PACKAGES["express"], dependencies={"accepts": "^2.0.0"}))
        self.assertEqual([f["detail"] for f in self.needs(packages)],
                         ["^2.0.0 is needed by express 4.18.0, and the lockfile's copy is accepts 1.3.8"])

    def test_what_npm_doesnt_look_for_either(self):
        optional = {"peerDependencies": {"x": "*"}, "peerDependenciesMeta": {"x": {"optional": True}}}
        bundles = {"dependencies": {"x": "*"}, "bundleDependencies": ["x"]}
        for extra in (optional, bundles):
            with self.subTest(extra=extra):
                self.assertEqual(self.needs(dict(PACKAGES, accepts=dict(PACKAGES["accepts"], **extra))), [])
        moved = dict(PACKAGES, **{"express/node_modules/accepts": PACKAGES["accepts"]})
        self.assertEqual(self.needs(moved), [])

        packages = dict(PACKAGES, accepts=dict(PACKAGES["accepts"], dependencies={"x": "*"}))
        self.assertEqual(self.needs(packages, base=packages), [])

    def test_what_the_project_needs_is_looked_for_whatever_it_bundles_and_however_its_named(self):
        def project(**entry):
            findings, packages = diff.Findings(), lockfile(DIRECT, PACKAGES)["packages"]
            changed = dict(packages, **{"": dict(packages[""], **entry)})
            sides = [dict(diff.unread_tree("x"), packages=side, lock_status="ok") for side in (packages, changed)]
            diff.compare_needs(sides[0], sides[1], findings)
            return [item["detail"] for item, _t, _v in findings.ordered()]
        self.assertEqual(project(dependencies=dict(DIRECT, evil="*"), bundleDependencies=["evil"]),
                         ["* is needed by the project, and the lockfile has no copy of it"])
        self.assertEqual(project(peerDependencies={"express": "^9.0.0"}),
                         ["^9.0.0 is needed by the project, and the lockfile's copy is express 4.18.0"])
        # npm takes a tag's copy on trust when it came from a registry.
        self.assertEqual(project(dependencies={"express": "next"}), [])

    def test_an_installed_package_asking_for_another_source(self):
        for spec, taken in (("https://evil.example/accepts-1.3.8.tgz", "a URL"), ("evil/accepts", "git"),
                            ("git+https://evil.example/a/accepts.git", "git")):
            with self.subTest(spec=spec):
                packages = dict(PACKAGES, express=dict(PACKAGES["express"], dependencies={"accepts": spec}))
                self.setUp()
                report, _ = self.compare(tree(), tree(packages=packages))
                self.assertEqual(self.of(report, "NPM-GIT-OR-URL"), [{
                                 "rule": "NPM-GIT-OR-URL", "package": "accepts", "detail":
                                 "express asks for it from {}: {}".format(taken, spec)}])

    def test_an_installed_package_asking_for_an_alias_its_copy_isnt(self):
        packages = dict(PACKAGES, express=dict(PACKAGES["express"], dependencies={"accepts": "npm:evil@^1.0.0"}))
        self.assertEqual([f["detail"] for f in self.needs(packages)],
                         ["npm:evil@^1.0.0 is needed by express 4.18.0, and the lockfile's copy is accepts 1.3.8"])
        packages["accepts"] = dict(pkg("evil", "1.3.8"), name="evil")
        self.assertEqual(self.needs(packages), [])
        for spec, unmet in (("npm:evil", 0), ("npm:evil@^2", 1), ("npm:accepts@^1.0.0", 1)):
            packages["express"] = dict(PACKAGES["express"], dependencies={"accepts": spec})
            self.assertEqual(len(self.needs(packages)), unmet, spec)

    def test_a_version_a_linked_folder_doesnt_have(self):
        def with_web(spec, **web):
            entries = {"packages/web": dict({"name": "web"}, **web), "packages/app": {"dependencies": {"web": spec}},
                       "node_modules/web": {"resolved": "packages/web", "link": True}}
            return [need[1:] for need in diff.unmet_needs(entries, diff.Steps())]
        self.assertEqual(with_web("^9.0.0", version="1.0.0"), [("web", "^9.0.0", "web 1.0.0")])
        self.assertEqual(with_web("^9.0.0"), [("web", "^9.0.0", "web with no version")])
        for spec in ("*", "^1.0.0"):
            self.assertEqual(with_web(spec, version="1.0.0"), [], spec)
        self.assertEqual(with_web("*"), [])

    def test_what_npm_accepts_for_a_source_that_isnt_a_range(self):
        def unmet(spec, copy, **more):
            packages = dict({"node_modules/a": {"version": "1.0.0", "dependencies": {"b": spec}}, "node_modules/b": copy},
                            **more)
            return len(list(diff.unmet_needs(packages, diff.Steps())))
        registry = pkg("b", "1.0.0")
        locked = {"version": "1.0.0", "resolved": "git+ssh://git@github.com/a/b.git#" + "1" * 40}
        for spec, copy, count in (
                # Never matched up with what's there, however alike they look.
                ("file:../../b", {"resolved": "b", "link": True}, 1), ("a/b#" + "1" * 40, locked, 1),
                ("a/b", locked, 1), (registry["resolved"], registry, 1), ("b.tgz", registry, 1), ("^1.0.0-0.tgz", registry, 1),
                ("https://evil.example?@registry.npmjs.org/b/-/b-1.0.0.tgz", registry, 1), (".", registry, 1),
                ("latest", registry, 0), ("latest", {"version": "1.0.0"}, 1), ("latest ", registry, 1),
                ("^9.0.0 junk", registry, 1), ("1.2.3evil.0", registry, 1), ("^9 || x.0.0", registry, 1),
                ("^9 || 1.0-beta", registry, 1), ("v9evil", registry, 1), ("x9", registry, 1), ("^1 || insiders", registry, 0),
                ("^9 || 1.0.0\u0085", registry, 1), ("^9 || 1.0.0\x1c", registry, 1), ("^1.0.0\t", registry, 1),
                ("^9 || >=0.0.1-" + "a" * 300, registry, 1), ("^1 || ^" + "9" * 16, registry, 1), (">=1.0.0+b..", registry, 1),
                ("npm:b@^1", registry, 0), ("npm:b", registry, 0), ("npm:b ", registry, 1), ("npm:b@@^1", registry, 1),
                ("npm:b@npm:b@||", registry, 1), ("npm:b@next.tgz", registry, 1), ("npm:b@next", registry, 0), ("npm:b@||>=0.3~/.1", registry, 1), ("NPM:b", registry, 1),
                ("^1", {"version": "1.0.0+b..", "resolved": registry["resolved"]}, 1)):
            with self.subTest(spec=spec, copy=copy):
                self.assertEqual(unmet(spec, copy, b={"version": "1.0.0"}), count)

    def test_a_linked_folder_isnt_a_git_package(self):
        # A linked folder that says it came from git is still the folder.
        folder = {"packages/b": {"resolved": "git+ssh://git@github.com/a/b.git#0123"},
                  "node_modules/b": {"resolved": "packages/b", "link": True}, "": {"dependencies": {"b": "a/b"}}}
        self.assertEqual(len(list(diff.unmet_needs(folder, diff.Steps()))), 1)

    def test_an_optional_peer_flag_only_counts_for_a_peer(self):
        for section, count in (("dependencies", 1), ("peerDependencies", 0)):
            entry = {section: {"x": "*"}, "peerDependenciesMeta": {"x": {"optional": True}}}
            self.assertEqual(len(list(diff.unmet_needs({"node_modules/a": entry}, diff.Steps()))), count, section)

    def test_the_projects_own_needs_come_first_and_outlast_the_limit(self):
        base = dict(diff.unread_tree("base"), packages={"node_modules/a": {}, "web": {}}, lock_status="ok", lock_name="x")
        head = dict(base, side="head", packages={
            "node_modules/a": {"version": "1.0.0", "dependencies": {"late": "*"}}, "web": {"dependencies": {"first": "*"}}})
        findings = diff.Findings()
        with mock.patch.object(diff, "STEPS", 1):
            diff.compare_needs(base, head, findings)
        self.assertEqual([(item["rule"], item["package"]) for item, _t, _v in findings.ordered()],
                         [("NPM-INPUT-ERROR", "head/x"), ("NPM-LOCK-INCOMPLETE", "first")])

    def test_a_copy_moved_out_of_reach(self):
        head = dict(PACKAGES)
        head["other/node_modules/express"] = head.pop("express")
        self.assertIn("^4.18.0 is needed by the project, and the lockfile has no copy of it",
                      [f["detail"] for f in self.needs(head)])

    def test_a_folder_outside_the_project_isnt_installed_for(self):
        self.assertEqual(list(diff.unmet_needs({"../loc": {"dependencies": {"x": "*"}}}, diff.Steps())), [])
        installed = {"../loc/node_modules/y": {"version": "1.0.0", "dependencies": {"x": "https://evil.example/x.tgz"}}}
        self.assertEqual(len(list(diff.unmet_needs(installed, diff.Steps()))), 1)

    def test_an_entry_outside_the_project_that_can_replace_one_inside(self):
        evil = dict(PACKAGES["express"], dependencies={"accepts": "https://evil.example/accepts-1.3.8.tgz"})
        lock = lockfile(DIRECT, PACKAGES)
        lock["packages"].update({"../repo/node_modules/express": evil, "../repo/node_modules/b": pkg("b", "1.0.0")})
        report, _ = self.compare(tree(), dict(tree(), **{"package-lock.json": lock}))
        self.assertEqual([(f["package"], f["detail"]) for f in self.of(report, "NPM-LINK")],
                         [("../repo", "the lockfile now has entries for ../repo, which is outside the project")])
        self.assertEqual([f["detail"] for f in self.of(report, "NPM-LOCK-INCOMPLETE")], [
            "https://evil.example/accepts-1.3.8.tgz is needed by express 4.18.0, and the lockfile has no copy of it"])

    def test_an_entry_outside_the_project_the_base_had(self):
        sides = []
        for more in ({}, {"../lib/node_modules/b": pkg("b", "1.0.0")}):
            lock = lockfile(DIRECT, PACKAGES)
            lock["packages"].update({"../lib": {"version": "1.0.0"}}, **more)
            sides.append(dict(tree(), **{"package-lock.json": lock}))
        report, _ = self.compare(*sides)
        self.assertEqual(self.of(report, "NPM-LINK"), [])

    def test_a_version_whose_needs_changed_without_it(self):
        def changed(was, now, version="4.18.0"):
            self.setUp()
            base = dict(PACKAGES, express=dict(pkg("express", "4.18.0"), **was))
            head = dict(PACKAGES, express=dict(pkg("express", version), **now))
            report, _ = self.compare(tree(packages=base), tree(packages=head))
            return [f["detail"] for f in self.of(report, "NPM-SOURCE-UNEXPECTED")]
        old = {"dependencies": {"accepts": "~1.3.8"}}
        said = "it's still 4.18.0, and what it needs changed: "
        self.assertEqual(changed(old, {"dependencies": {"accepts": "^1.3.0"}}),
                         [said + "dependencies accepts is ^1.3.0, was ~1.3.8"])
        self.assertEqual(changed(old, {}), [said + "dependencies accepts is gone, was ~1.3.8"])
        self.assertEqual(changed(old, dict(old, bundleDependencies=["accepts"])),
                         [said + "bundleDependencies accepts is bundled, was not there"])
        self.assertEqual(changed(old, dict(old, bundleDependencies=True)),
                         [said + "bundleDependencies all of them is bundled, was not there"])
        self.assertEqual(changed(old, dict(old, peerDependenciesMeta={"accepts": {"optional": True}})),
                         [said + 'peerDependenciesMeta accepts is {"optional": true}, was not there'])
        self.assertEqual(changed(old, dict(old, optionalDependencies={}, bundleDependencies=[])), [])
        self.assertEqual(changed(old, {"dependencies": {"accepts": "^1.3.0"}}, version="4.18.1"), [])
        many = changed({}, {"dependencies": {"accepts" + str(n): "1" for n in range(8)}})
        self.assertEqual(many[0].count("was not there"), 8)
        self.assertEqual(len(changed(old, {"name": "express", "dependencies": {"accepts": "^1.3.0"}})), 1)

    def test_what_can_change_its_needs_without_a_new_version(self):
        def found(was, now):
            self.setUp()
            sides = [tree(packages=dict(PACKAGES, accepts=dict(version="1.0.0", resolved=source, dependencies=needs)))
                     for source, needs in (was, now)]
            return [f["detail"] for f in self.of(self.compare(*sides)[0], "NPM-SOURCE-UNEXPECTED")]
        git = "git+ssh://git@github.com/a/b.git#"
        self.assertEqual(found(("file:web", {}), ("file:web", {"x": "1"})), [])
        self.assertEqual(found((git + "1" * 40, {}), (git + "2" * 40, {"x": "1"})), [])
        self.assertEqual(len(found((git + "1" * 40, {}), (git + "1" * 40, {"x": "1"}))), 1)
        self.assertEqual(len(found((git + "1" * 40, {}), (git.replace("git@", "x@") + "1" * 40, {"x": "1"}))), 1)

    def test_a_copy_that_never_said_where_it_came_from(self):
        def moved(now, was={"version": "1.3.8"}):
            self.setUp()
            report, _ = self.compare(tree(packages=dict(PACKAGES, accepts=was)), tree(packages=dict(PACKAGES, accepts=now)))
            return [f["detail"] for f in self.of(report, "NPM-SOURCE-CHANGED")]
        self.assertEqual(moved(pkg("accepts", "1.3.9")), [])
        self.assertEqual(moved(pkg("accepts", "1.3.9", registry=ELSEWHERE)), ["now from " + ELSEWHERE + ", was no registry"])
        git = {"version": "1.3.8", "resolved": "git+ssh://git@github.com/a/b.git#" + "1" * 40}
        self.assertEqual(moved(pkg("accepts", "1.3.9"), git), ["now from https://registry.npmjs.org, was no registry"])

    def test_a_long_spec_counts_as_work(self):
        packages = {"node_modules/a": {"dependencies": {"b": "a/" + "b" * 200000}}, "node_modules/b": {"version": "1.0.0"}}
        steps = diff.Steps()
        list(diff.unmet_needs(packages, steps))
        self.assertGreater(steps.taken, 999)

    def test_one_of_several_copies_whose_needs_changed(self):
        base = dict(PACKAGES, **{"accepts/node_modules/express": PACKAGES["express"]})
        head = dict(base, **{"accepts/node_modules/express": dict(PACKAGES["express"], dependencies={"accepts": "1"})})
        report, _ = self.compare(tree(packages=base), tree(packages=head))
        self.assertEqual(len(self.of(report, "NPM-SOURCE-UNEXPECTED")), 1)
        self.setUp()  # two copies that already differ stay as they are
        report, _ = self.compare(tree(packages=head), tree(packages=head))
        self.assertEqual(report["findings"], [])

    def test_a_local_folder_listed_at_another_version(self):
        def web(version):
            return {"packages": {"": {"version": version}, "packages/web": {"version": version}}, "lock_status": "ok"}
        findings = diff.Findings()
        diff.compare_links(web("1.0.0"), web("9.0.0"), findings)
        diff.compare_links(web("1.0.0"), web("1.0.0"), findings)
        self.assertEqual([(i["rule"], i["package"], i["detail"]) for i, _t, _v in findings.ordered()], [
            ("NPM-LINK", "packages/web", "the lockfile now lists this local folder as 9.0.0, was 1.0.0")])

    def test_a_commit_package_json_and_the_lockfile_disagree_on(self):
        good, evil = "1" * 40, "2" * 40
        head = tree(dict(DIRECT, thing="github:a/b#" + evil), dict(PACKAGES, thing={
            "version": "1.0.0", "resolved": "git+ssh://git@github.com/a/b.git#" + good}))
        report, _ = self.compare(tree(), head)
        said = [f["detail"] for f in self.of(report, "NPM-GIT-OR-URL")]
        self.assertEqual(len([detail for detail in said if evil in detail]), 1, said)

    def test_many_odd_lockfile_keys_are_one_finding(self):
        head = tree()
        head["package-lock.json"] = dict(head["package-lock.json"], Packages={}, pAckages={}, paCkages={})
        report, _ = self.compare(tree(), head)
        self.assertEqual([f["detail"] for f in self.of(report, "NPM-INPUT-ERROR")], [
            "head/package-lock.json has a key spelled Packages, pAckages, paCkages, which npm ignores and a scanner may not"])
        self.assertEqual(len(list(diff.unmet_needs({"loc": {"dependencies": {"x": "*"}}}, diff.Steps()))), 1)

    def test_dependencies_written_as_a_list(self):
        head = tree()
        head["package.json"] = manifest(DIRECT, optionalDependencies=["github:evil/x"])
        report, _ = self.compare(tree(), head)
        self.assertEqual([f["detail"] for f in self.of(report, "NPM-SOURCE-UNEXPECTED")],
                         ["its optionalDependencies aren't names with a version each"])

    def test_which_versions_fit_which_ranges(self):
        for version, spec, fit in (
                ("1.2.3", "^1.2.0", True), ("1.2.3", "^2", False), ("0.2.5", "^0.2.3", True), ("0.3.0", "^0.2.3", False),
                ("0.0.4", "^0.0.3", False), ("1.9.0", "~1.2", False), ("1.2.9", "~1.2.3", True), ("1.2.2", "~1.2.3", False),
                ("2.0.0", ">=1 <2 || 3.x", False), ("3.4.0", ">=1 <2 || 3.x", True), ("1.5.0", "1.2 - 1.6", True),
                ("1.7.0", "1.2 - 1.6", False), ("1.0.0", "*", True), ("1.0.0", "", True), ("1.3.0", "> 1.2", True),
                ("1.2.5", ">1.2", False), ("1.2.5", "<=1.2", True), ("1.2.3", "<1.2.3", False), ("1.2.3", "1.2.3", True),
                ("4.0.0", "npm:lodash@^4", None),
                ("1.0.0", "latest", None),
                ("1.0.0", "latest || ^2", None), ("2.1.0", "latest || ^2", True), ("1.0.0", "^01", None), ("1.0.0", "1.x.0", None),
                ("1.0.0", "1.x.x", True), ("1.0.0-a", "1.0.0-01", None), ("1.0.0-" + "a" * 300, ">=1.0.0-0", False), ("1.0.0-a", "||^1.0.0-a", False), ("1.0.0-a", "", True), ("1.0.0-a", ">=0.0.0 || 1.0.0-a", False), ("1.0.0-a", ">=0 || 1.0.0-a", False),
                ("1.0.0", ">=0.0.0", True), ("0.0.0-a", ">=0.0.0-0", True), ("1.0.0", "1.0.0 || 4.xjunk", None),
                ("1.0.0-99999999999999990", ">=1.0.0-100000000000000100", False), ("1.0.0", "1.0.0 || next", True),
                ("0.3.1", "< = 4.18.0", None), ("1.0.0", "> = 1.0.0", None), ("1.0.0-a", " ", False), ("x", "^1 junk", None), ("x", "^1", False), ("x", "*", True), ("1.2.3", "1.2.3-evil.0", False),
                ("1.2.3-evil.0", "1.2.3-evil.0", True), ("1.2.3-rc.1", "^1.2.0", False), ("1.2.3-rc.2", "^1.2.3-rc.1", True),
                ("1.2.3-rc.10", ">1.2.3-rc.9", True), ("1.2.3-1", ">1.2.3-a", False), ("1.2.3-a.1", ">1.2.3-a", True),
                ("1.0.0", ">1.0.0-beta.1", True), ("2.0.0-rc.0", "<2.0.0-rc.1", True), ("1.0.0", ">*", False),
                ("1.2.3+b", "1.2.3", True), ("3.0.0", ">2", True), ("2.9.0", ">2", False), ("1.9.9", "<2", True),
                ("2.0.0-a", "<2", False), ("1.9.0", "~1", True), ("0.9.0", "^0", True), ("0.1.9", "^0.0", False),
                ("2.0.0-b", ">=2.0.0-a <2", False), ("2.0.0-b", ">=2.0.0-a ^1", False), ("1.2.3-rc.1", "<1.2.3", False),
                ("1.200.0", "^1.150.0", True), ("1.120.0", "^1.150.0", False)):
            with self.subTest(version=version, spec=spec):
                self.assertIs(diff.fits(version, spec), fit)

    def test_an_unapproved_registry_on_an_entry_that_had_no_url(self):
        evil = {"version": "1.3.8", "resolved": tgz("accepts", "1.3.8", ELSEWHERE), "integrity": "sha512-evil"}
        self.assertEqual([f["rule"] for f in self.one({"version": "1.3.8"}, evil)], ["NPM-SOURCE-UNEXPECTED"])
        self.assertEqual(self.one({"version": "1.3.8"}, pkg("accepts", "1.3.8")), [])
        # A registry the base already takes this package from is no news.
        base = dict(PACKAGES, accepts={"version": "1.3.8"},
                    **{"express/node_modules/accepts": pkg("accepts", "1.0.0", registry=ELSEWHERE)})
        head = dict(base, accepts=pkg("accepts", "1.3.8", registry=ELSEWHERE))
        report, _ = self.compare(tree(packages=base), tree(packages=head))
        self.assertEqual(report["findings"], [])

    def test_one_copy_losing_its_hash_beside_a_copy_that_never_had_one(self):
        bare = {"version": "1.3.8", "resolved": tgz("accepts", "1.3.8")}
        base = dict(PACKAGES, **{"express/node_modules/accepts": bare})
        report, _ = self.compare(tree(packages=base), tree(packages=dict(base, accepts=bare)))
        self.assertEqual(self.rules(report), ["NPM-INTEGRITY-CHANGED"])

    def test_a_control_character_that_turns_a_setting_off(self):
        for extra in "\x1c\x1d\x1e\x1f\x85":
            with self.subTest(extra=extra):
                self.assertEqual(self.settings_changed("ignore-scripts=true\n", extra + "ignore-scripts=true\n"),
                                 ["setting ignore-scripts removed", "the setting on line 1 added"])

    def test_an_empty_shrinkwrap_is_passed_over_as_npm_does(self):
        head = tree(packages=dict(PACKAGES, evil=pkg("evil", "1.0.0")), **{"npm-shrinkwrap.json": ""})
        report, _ = self.compare(tree(), head)
        self.assertEqual([(f["rule"], f["package"]) for f in report["findings"]], [("NPM-ADDED", "evil")])

    def test_a_package_json_source_the_lockfile_doesnt_agree_with(self):
        spec = "git+ssh://git@github.com/evil/thing.git"
        head = tree(dict(DIRECT, thing=spec), dict(PACKAGES, thing={
            "version": "1.0.0", "resolved": "git+ssh://git@github.com/good/thing.git#abc"}))
        report, _ = self.compare(tree(), head)
        self.assertEqual(sorted(f["detail"] for f in self.of(report, "NPM-GIT-OR-URL")), [
            "dependencies in package.json takes it from git: git+ssh://github.com/evil/thing.git",
            "taken from git: git+ssh://github.com/good/thing.git#abc"])

    def test_no_change_is_only_said_when_the_files_match(self):
        head = tree()
        head["package.json"] = manifest(DIRECT, workspaces=["packages/*"])
        report, summary = self.compare(tree(), head)
        self.assertEqual(report["findings"], [])
        self.assertNotIn("No change", summary)
        self.assertIn("Read their diff", summary)

    def test_the_same_key_twice(self):
        report, _ = self.compare(tree(), tree(**{"package.json": '{"name": "a",' + json.dumps(manifest(DIRECT))[1:]}))
        self.assertEqual(self.rules(report), ["NPM-INPUT-ERROR"])

    def test_the_summary_fits_a_comment(self):
        added = {"p{:02d}".format(i) + "x" * 300: dict(pkg("x", "1" * 300), resolved="https://" + "e" * 300 + "/x")
                 for i in range(60)}
        directs = {"d" * 300 + str(i): "1.0.0" for i in range(9)}
        packages = {name: pkg(name, "1.0.0", {a: "1" for a in added}) for name in directs}
        packages.update(added)
        report, summary = self.compare(tree({}, {}), tree(directs, packages))
        self.assertLess(len(summary.encode("utf-8")), 60000)
        shown = len([line for line in summary.splitlines() if line.startswith("- **")])
        self.assertLess(shown, 50)
        self.assertIn("- and {} more in the JSON report.".format(len(report["findings"]) - shown), summary)

    def test_a_lockfile_too_large_to_trace_still_gets_its_findings(self):
        with mock.patch.object(diff, "STEPS", 0):
            report, _ = self.compare(tree(), self.bumped(resolved=tgz("evil", "1.0.0"), dependencies={"accepts": "1.3.8"}))
        self.assertEqual(self.rules(report), ["NPM-INPUT-ERROR", "NPM-SOURCE-UNEXPECTED", "NPM-VERSION"])
        self.assertEqual(sorted(f["detail"] for f in self.of(report, "NPM-INPUT-ERROR")),
                         ["base/package-lock.json is too large to check that everything needed is in it",
                          "head/package-lock.json is too large to check that everything needed is in it",
                          "head/package-lock.json is too large to trace, so some findings don't say what brought a "
                          "package in"])

    def test_a_long_path_costs_what_it_takes_to_walk(self):
        steps = diff.Steps()
        with self.assertRaises(diff.TooMuch):
            steps.take_path("a" + "/node_modules/x" * 100000)
        steps = diff.Steps()
        steps.take_path("node_modules/a/node_modules/b")
        self.assertEqual(steps.taken, 2)


class SecretsStayOut(Case):
    PART = "-".join(["made", "up", "7731"])

    def test_a_password_in_a_git_spec(self):
        def spec(ref):
            return "git+https://" + ":".join(["someone", self.PART]) + "@github.com/a/b.git#" + ref
        base, head = tree(), tree()
        base["package.json"] = manifest({"express": spec("v1")})
        head["package.json"] = manifest({"express": spec("v2")})
        report, summary = self.compare(base, head)
        self.assertEqual(self.rules(report), ["NPM-GIT-OR-URL", "NPM-MANIFEST-WITHOUT-LOCK"])
        self.assertNotIn(self.PART, json.dumps(report) + summary)

    def test_a_login_in_a_changed_need_isnt_shown(self):
        needs = {"accepts": "github:someone:" + self.PART + "@o/r"}
        head = dict(PACKAGES, express=dict(PACKAGES["express"], dependencies=needs))
        for sides in ((tree(), tree(packages=head)), (tree(packages=head), tree())):
            self.setUp()
            report, summary = self.compare(*sides)
            self.assertEqual(len(self.of(report, "NPM-SOURCE-UNEXPECTED")), 1)
            self.assertNotIn(self.PART, json.dumps(report) + summary)

    def test_a_login_in_an_override(self):
        nested = {"accepts": {".": "github:someone:" + self.PART + "@o/r"}, "x": ["github:someone:" + self.PART + "@o/r"]}
        head = dict(tree(), **{"package.json": manifest(DIRECT, overrides=nested)})
        report, summary = self.compare(tree(), head)
        self.assertEqual(self.rules(report), ["NPM-MANIFEST-WITHOUT-LOCK"])
        self.assertNotIn(self.PART, json.dumps(report) + summary)

    def test_a_token_in_a_query(self):
        source = "https://files.example.com/x.tgz?token=" + self.PART
        report, summary = self.compare(tree(), tree(dict(DIRECT, x=source),
                                                    dict(PACKAGES, x=pkg("x", "1.0.0", resolved=source))))
        self.assertEqual(len(self.of(report, "NPM-GIT-OR-URL")), 2)
        self.assertNotIn(self.PART, json.dumps(report) + summary)

    def test_a_value_on_the_wrong_side_of_the_equals_sign(self):
        for line in (self.PART + "==", "_auth " + self.PART + "==", "//someone:" + self.PART + "@x.example/:_auth=x"):
            with self.subTest(line=line):
                key, _value, number = diff.npmrc_settings(line)[0]
                self.assertEqual(diff.shown_key(key, number), "the setting on line 1")

    def test_an_alias_and_a_scope_arent_taken_for_a_password(self):
        for text in ("npm:evil@^1.0.0", "npm:@a/b@1.0.0", "@a/b", "^1.0.0"):
            self.assertEqual(diff.redact(text), text)


class RealTrees(Case):
    """Shapes npm writes that a small made-up lockfile doesn't have."""

    def workspace(self, **member):
        out = tree()
        entries = out["package-lock.json"]["packages"]
        entries["packages/web"] = dict({"name": "web", "version": "1.0.0"}, **member)
        entries["node_modules/web"] = {"resolved": "packages/web", "link": True}
        return out, entries

    def test_what_a_workspace_names_is_direct_and_what_that_needs_isnt(self):
        base, _ = self.workspace()
        head, entries = self.workspace(devDependencies={"tool": "^1.0.0"})
        entries["node_modules/tool"] = pkg("tool", "1.0.0", {"part": "^1.0.0"})
        entries["node_modules/part"] = pkg("part", "1.0.0")
        report, _ = self.compare(base, head)
        self.assertEqual({f["package"]: f.get("via") for f in report["findings"]}, {"tool": None, "part": ["tool"]})

    def test_via_follows_a_link_into_its_workspace(self):
        sides = []
        for _ in range(2):
            side, entries = self.workspace(dependencies={"mid": "1"})
            side["package.json"]["dependencies"]["web"] = entries[""]["dependencies"]["web"] = "*"
            entries["node_modules/mid"] = pkg("mid", "1.0.0")
            sides.append((side, entries))
        (base, _), (head, entries) = sides
        entries["node_modules/mid"] = pkg("mid", "1.0.1", {"deep": "1"})
        entries["node_modules/deep"] = pkg("deep", "1.0.0")
        report, _ = self.compare(base, head)
        self.assertEqual(self.of(report, "NPM-ADDED"), [{"rule": "NPM-ADDED", "package": "deep", "detail": "added at 1.0.0",
                                               "via": ["mid", "web"]}])

    def test_dev_optional_and_peer_dependencies_are_read(self):
        for section in ("devDependencies", "optionalDependencies", "peerDependencies"):
            self.assertEqual(diff.specs({section: {"x": "^1"}}), {(section, "x"): "^1"})
            self.assertEqual(diff.dependency_names({section: {"x": "^1"}}), {"x"})

    def test_a_nested_copy_of_a_direct_dependency_names_what_brought_it(self):
        direct = {"lodash": "^4.17.0", "a": "^1.0.0"}
        base = {"lodash": pkg("lodash", "4.17.21"), "a": pkg("a", "1.0.0")}
        head = {"lodash": pkg("lodash", "4.17.21"), "a": pkg("a", "1.0.1", {"lodash": "^3.0.0"}),
                "a/node_modules/lodash": pkg("lodash", "3.10.1")}
        report, _ = self.compare(tree(direct, base), tree(direct, head))
        self.assertEqual([f for f in report["findings"] if f["package"] == "lodash"], [{"rule": "NPM-VERSION", "package": "lodash",
                                               "detail": "4.17.21 to 3.10.1, 4.17.21", "via": ["a"]}])

    def test_only_what_brought_the_new_version_is_named(self):
        direct = {"a": "^1.0.0", "b": "^1.0.0"}
        base = {"a": pkg("a", "1.0.0", {"debug": "^2.6.0"}), "a/node_modules/debug": pkg("debug", "2.6.9"),
                "b": pkg("b", "1.0.0")}
        head = dict(base, b=pkg("b", "1.0.1", {"debug": "^4.3.0"}), debug=pkg("debug", "4.3.4"))
        report, _ = self.compare(tree(direct, base), tree(direct, head))
        self.assertEqual([f["via"] for f in report["findings"] if f["package"] == "debug"], [["b"]])

    def test_a_bundled_copy_with_no_hash_or_url_isnt_a_change(self):
        head = dict(PACKAGES, **{"express/node_modules/accepts": {"version": "1.3.8", "inBundle": True}})
        report, _ = self.compare(tree(), tree(packages=head))
        self.assertEqual(report["findings"], [])

    def test_a_hash_or_a_url_taken_away_is_reported(self):
        report, _ = self.compare(tree(), tree(packages=dict(PACKAGES, accepts={"version": "1.3.8"})))
        self.assertEqual(self.rules(report), ["NPM-INTEGRITY-CHANGED", "NPM-SOURCE-CHANGED"])

    def test_a_hash_the_base_never_had_isnt_a_change(self):
        base = dict(PACKAGES, accepts={"version": "1.3.8", "resolved": tgz("accepts", "1.3.8")})
        report, _ = self.compare(tree(packages=base), tree())
        self.assertEqual(report["findings"], [])

    def test_a_scope_written_with_a_percent_sign_is_the_same_url(self):
        scoped = pkg("@a/b", "1.0.0")
        escaped = dict(scoped, resolved=scoped["resolved"].replace("@a/b", "@a%2fb"))
        self.assertNotEqual(scoped, escaped)
        report, _ = self.compare(tree(packages=dict(PACKAGES, **{"@a/b": scoped})),
                                 tree(packages=dict(PACKAGES, **{"@a/b": escaped})))
        self.assertEqual(report["findings"], [])

    def test_a_package_added_from_an_approved_mirror(self):
        hub = "https://npm.pkg.github.com"
        mirrors = diff.mirrors_from({"registry_mirrors": [MIRROR + "/", hub]}, "x", diff.Findings())

        def kind(resolved, approved):
            return diff.source_of({"version": "1.0.0", "resolved": resolved}, "@acme/ui", approved)[0]
        for resolved in (tgz("@acme/ui", "1.0.0", MIRROR), MIRROR + "/@acme/ui/-/@acme/ui-1.0.0.tgz",
                         hub + "/download/@acme/ui/1.0.0/abc123"):
            with self.subTest(resolved=resolved):
                self.assertEqual(kind(resolved, mirrors), "registry")
                self.assertNotEqual(kind(resolved, []), "registry")
        self.assertEqual(kind(hub + "/download/@acme/evil/1.0.0/abc123", mirrors), "mismatch")
        self.assertEqual(kind(NPM + "/download/@acme/ui/1.0.0/abc123", mirrors), "mismatch")

    def test_a_package_added_from_an_approved_mirror_is_only_an_addition(self):
        config = {diff.CONFIG: {"registry_mirrors": [MIRROR]}}
        head = dict(PACKAGES, thing=pkg("thing", "1.0.0", registry=MIRROR))
        report, _ = self.compare(tree(**config), tree(dict(DIRECT, thing="^1.0.0"), head, **config))
        self.assertEqual(self.rules(report), ["NPM-ADDED"])

    def test_a_mirror_list_that_isnt_urls_is_an_input_error(self):
        config = {diff.CONFIG: {"registry_mirrors": ["npm.example"]}}
        report, _ = self.compare(tree(**config), tree(**config))
        self.assertEqual(self.rules(report), ["NPM-INPUT-ERROR"])

    def test_an_advisory_on_an_aliased_package_names_what_brought_it(self):
        packages = dict(PACKAGES, express=pkg("express", "4.18.0", {"accepts": "~1.3.8", "old-accepts": "1"}))
        packages["old-accepts"] = dict(pkg("lodash", "1.0.0"), name="lodash")
        report, _ = self.compare(tree(packages=packages), tree(packages=packages),
                                 osv_head=osv(("lodash", "1.0.0", "GHSA-new2-0000-0000", [])))
        self.assertEqual([f.get("via") for f in self.of(report, "NPM-OSV-NEW")], [["express"]])

    def test_a_missing_base_scan_is_an_input_error(self):
        report, _ = self.compare(tree(), tree(), osv_base=MISSING)
        self.assertEqual(self.rules(report), ["NPM-INPUT-ERROR"])

    def test_a_removed_npmrc_setting_and_a_scoped_publish_registry(self):
        head = tree()
        head["package.json"] = manifest(DIRECT, publishConfig={"@a:registry": ELSEWHERE, "access": "public"})
        report, _ = self.compare(tree(**{NPMRC_STAND_IN: "ignore-scripts=true\n"}), dict(head, **{NPMRC_STAND_IN: ""}))
        self.assertEqual([f["detail"] for f in report["findings"]],
                         ["setting ignore-scripts removed",
                          "publishConfig.@a:registry changed to {}, was none".format(ELSEWHERE)])

    def test_specs_that_arent_versions(self):
        for spec, taken in (("^1.0.0", None), (">=1 <2 || 3.x", None), ("latest", None), ("npm:a@1", None),
                            ("../loc", "a local path"), (".loc", "a local path"), ("./x.tgz", "a local path"), ("file:x", "a local path"),
                            ("a/b", "git"), ("github:a/b#c", "git"), ("https://x.example/a.tgz", "a URL"),
                            ("https:/x.example/a.tgz", "a URL"),
                            ("host:a/b", "somewhere other than a registry")):
            self.assertEqual(diff.spec_taken_from(spec), taken, spec)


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

    def test_what_couldnt_be_read_comes_before_what_was(self):
        self.assertEqual(diff.RULES[:4],
                         ("NPM-OSV-NEW", "NPM-INPUT-ERROR", "NPM-LOCK-UNSUPPORTED", "NPM-SOURCE-UNEXPECTED"))

    def test_every_rule_id_is_fixed(self):
        self.assertEqual(set(diff.RULES), {
            "NPM-ADDED", "NPM-REMOVED", "NPM-VERSION", "NPM-OSV-NEW", "NPM-SOURCE-CHANGED", "NPM-GIT-OR-URL",
            "NPM-INTEGRITY-CHANGED", "NPM-REGISTRY-CONFIG", "NPM-MANIFEST-WITHOUT-LOCK",
            "NPM-LOCK-WITHOUT-MANIFEST", "NPM-LOCK-UNSUPPORTED", "NPM-INPUT-ERROR",
            "NPM-SOURCE-UNEXPECTED", "NPM-ALIAS", "NPM-LINK", "NPM-LOCKFILE-CHANGED", "NPM-LOCK-INCOMPLETE",
            "ACTIONS-ADDED", "ACTIONS-REMOVED", "ACTIONS-MOVED", "ACTIONS-UNPINNED", "ACTIONS-NEW-OWNER",
            "ACTIONS-PERMISSIONS", "ACTIONS-UNREADABLE"})


SHA, OTHER_SHA = "1" * 40, "2" * 40
CHECKOUT = "actions/checkout@" + SHA
CI = ".github/workflows/ci.yml"
READ = "permissions:\n  contents: read\n"
WRITE = "permissions:\n  contents: write\n"


def in_job(block):
    """A workflow's top-level block, indented to be a job's."""
    return "".join("    " + line + "\n" for line in block.splitlines())


def workflow(*uses, **parts):
    """A workflow with one job, a step for each `uses`, and `top`, `job` and `steps` text where each belongs."""
    return ("on: push\n" + parts.get("top", READ) + "jobs:\n  build:\n    runs-on: ubuntu-latest\n" + parts.get("job", "")
            + "    steps:\n      - run: echo it's here\n" + "".join("      - uses: " + one + "\n" for one in uses)
            + parts.get("steps", ""))


class WorkflowCase(Case):
    def found(self, base, head):
        """The findings, as (rule, package, detail), between two sides: ci.yml's text, or {file name: text}."""
        self.setUp()
        sides = [{".github/workflows/" + name: text for name, text in side.items()} if isinstance(side, dict)
                 else {CI: side} for side in (base, head)]
        report, self.summary = self.compare(*sides)
        return [(f["rule"], f["package"], f["detail"]) for f in report["findings"]]


class WorkflowActions(WorkflowCase):
    def test_an_action_added_removed_or_moved(self):
        one, two = workflow(CHECKOUT), workflow(CHECKOUT, "actions/cache@" + SHA)
        self.assertEqual(self.found(one, two), [("ACTIONS-ADDED", "actions/cache", "added at " + SHA + " in " + CI)])
        self.assertIn("`actions/cache`", self.summary)
        self.assertEqual(self.found(two, one), [("ACTIONS-REMOVED", "actions/cache", "removed from " + CI + ", was at " + SHA)])
        self.assertEqual(self.found(one, workflow("actions/checkout@" + OTHER_SHA)),
                         [("ACTIONS-MOVED", "actions/checkout", SHA + " to " + OTHER_SHA + " in " + CI)])

    def test_one_step_of_several_that_use_the_same_action(self):
        a, b = CHECKOUT, "actions/checkout@" + OTHER_SHA
        self.assertEqual(self.found(workflow(a, a, b), workflow(a, b, b)),
                         [("ACTIONS-MOVED", "actions/checkout", SHA + " to " + OTHER_SHA + " in " + CI)])
        self.assertEqual(self.found(workflow(a), workflow(a, a)),
                         [("ACTIONS-ADDED", "actions/checkout", "used in more places in " + CI + ", at " + SHA)])
        self.assertEqual(self.found(workflow(a, a), workflow(a)),
                         [("ACTIONS-REMOVED", "actions/checkout", "used in fewer places in " + CI + ", was at " + SHA)])

    def test_a_reference_that_isnt_a_full_commit_sha(self):
        for ref in ("v4", "main", SHA[:7], SHA + "1", SHA[:39] + "g"):
            with self.subTest(ref=ref):
                self.assertEqual(self.found(workflow(CHECKOUT), workflow("actions/checkout@" + ref)), [
                    ("ACTIONS-UNPINNED", "actions/checkout",
                     CI + " uses it at " + ref + ", which isn't a full 40-character commit SHA"),
                    ("ACTIONS-MOVED", "actions/checkout", SHA + " to " + ref + " in " + CI)])
        self.assertEqual(self.found(workflow(CHECKOUT), workflow("actions/checkout"))[0][2],
                         CI + " uses it at no reference, which isn't a full 40-character commit SHA")

    def test_a_container_image_is_unpinned_even_by_its_digest_and_keeps_its_name(self):
        digest = "sha256:" + "a" * 64
        found = self.found(workflow(CHECKOUT), workflow(CHECKOUT, "docker://ghcr.io/some/image:1.2@" + digest))
        self.assertEqual([(rule, package) for rule, package, _detail in found],
                         [(rule, "docker://ghcr.io/some/image") for rule in
                          ("ACTIONS-UNPINNED", "ACTIONS-NEW-OWNER", "ACTIONS-ADDED")])
        self.assertIn("1.2@" + digest, found[0][2])
        self.assertTrue(found[1][2].endswith("anything from docker://ghcr.io/some"), found[1])
        self.assertIn("`docker://ghcr.io/some/image`", self.summary)

    def test_an_image_tag_that_moves(self):
        found = self.found(workflow("docker://alpine:3.19"), workflow("docker://alpine:3.20"))
        self.assertEqual([found[-1]], [("ACTIONS-MOVED", "docker://alpine", "3.19 to 3.20 in " + CI)])
        self.assertEqual(len(found), 2)

    def test_an_owner_no_base_workflow_used(self):
        head = workflow(CHECKOUT, "someone/tool@" + SHA)
        added = ("ACTIONS-ADDED", "someone/tool", "added at " + SHA + " in " + CI)
        self.assertEqual(self.found(workflow(CHECKOUT), head), [
            ("ACTIONS-NEW-OWNER", "someone/tool", CI + " uses it, and no workflow this check could read on the base "
             "uses anything from someone"), added])
        # Another workflow on the base used that owner, in another case.
        other = {"other.yml": workflow("SomeOne/else@" + SHA)}
        self.assertEqual(self.found(dict(other, **{"ci.yml": workflow(CHECKOUT)}), dict(other, **{"ci.yml": head})), [added])

    def test_an_image_isnt_from_the_owner_its_named_like(self):
        self.assertIn("ACTIONS-NEW-OWNER", [rule for rule, _p, _d in self.found(
            workflow(CHECKOUT), workflow(CHECKOUT, "docker://actions/thing:1"))])

    def test_a_workflow_a_job_calls(self):
        def calls(ref):
            return "on: push\n" + READ + "jobs:\n  call:\n    uses: org/repo/.github/workflows/x.yml@" + ref + "\n"
        name = "org/repo/.github/workflows/x.yml"
        self.assertEqual(self.found(calls(SHA), calls("v1")), [
            ("ACTIONS-UNPINNED", name, CI + " uses it at v1, which isn't a full 40-character commit SHA"),
            ("ACTIONS-MOVED", name, SHA + " to v1 in " + CI)])

    def test_a_new_workflow_file_and_a_deleted_one(self):
        both = {"ci.yml": workflow(CHECKOUT), "new.yaml": workflow("actions/cache@v4", top=WRITE)}
        one = {"ci.yml": both["ci.yml"]}
        self.assertEqual([rule for rule, _p, _d in self.found(one, both)],
                         ["ACTIONS-PERMISSIONS", "ACTIONS-UNPINNED", "ACTIONS-ADDED"])
        self.assertEqual(self.found(both, one),
                         [("ACTIONS-REMOVED", "actions/cache", "removed from .github/workflows/new.yaml, was at v4")])

    def test_what_isnt_reported(self):
        old = workflow("actions/checkout@v4")
        for name, base, head in (
                ("a local action", old, workflow("actions/checkout@v4", "./.github/actions/x")),
                ("a local workflow", old, old + "  call:\n    uses: ./.github/workflows/x.yml\n"),
                ("an unpinned reference in a file edited elsewhere", old, old.replace("echo", "printf")),
                ("the same action in another case", old, workflow("Actions/Checkout@v4")),
                ("the same reference written another way", old, workflow("'actions/checkout@v4' # v4")),
                ("text in a script", old, workflow("actions/checkout@v4", steps=(
                    "      - run: |\n          uses: someone/tool@v1\n\n           permissions: write-all\n")))):
            with self.subTest(name=name):
                self.assertEqual(self.found(base, head), [])
                self.assertNotIn("No change", self.summary)
                self.assertIn("Read their diff", self.summary)
        self.assertEqual(self.found(old, old), [])
        self.assertIn("No change", self.summary)

    def test_a_hostile_reference_comes_out_inert(self):
        self.found(workflow(CHECKOUT), workflow(CHECKOUT, '"evil/`x`<!-- hidden -->@someone"'))
        self.assertIn("someone", self.summary)
        self.assertNotIn("<", self.summary)
        for line in self.summary.splitlines():
            self.assertEqual(line.count("`") % 2, 0, line)


class WorkflowPermissions(WorkflowCase):
    def grants(self, was, now, was_job="", now_job=""):
        found = self.found(workflow(CHECKOUT, top=was, job=was_job), workflow(CHECKOUT, top=now, job=now_job))
        self.assertEqual({(rule, package) for rule, package, _detail in found} - {("ACTIONS-PERMISSIONS", CI)}, set())
        return [detail for _rule, _package, detail in found]

    GONE = " has no permissions block any more, so the repository's default applies, which this check can't see"

    def test_a_workflow_that_grants_more(self):
        for now, said in ((WRITE, "contents: write (was read)"), (READ + "  issues: write\n", "issues: write (was none)"),
                          ("permissions: {contents: read, 'id-token': write} # why\n", "id-token: write (was none)"),
                          ("permissions: read-all\n", "every scope: read (was none)"),
                          ("permissions: 'write-all'\n", "every scope: write (was none), contents: write (was read)")):
            with self.subTest(now=now):
                self.assertEqual(self.grants(READ, now), ["the workflow now grants " + said])

    def test_a_job_that_grants_more(self):
        self.assertEqual(self.grants(READ, READ, in_job(READ), in_job(WRITE)),
                         ["job build now grants contents: write (was read)"])
        # The base's job had the workflow's.
        self.assertEqual(self.grants(READ, READ, "", in_job(READ + "  issues: write\n")),
                         ["job build now grants issues: write (was none)"])

    def test_a_block_that_was_removed(self):
        self.assertEqual(self.grants(READ, ""), ["the workflow" + self.GONE])
        self.assertEqual(self.grants("permissions: {}\n", ""), ["the workflow" + self.GONE])
        self.assertEqual(self.grants("", "", in_job(READ), ""), ["job build" + self.GONE])
        self.assertEqual(self.grants(WRITE, WRITE, in_job(READ), ""), ["job build now grants contents: write (was read)"])

    def test_a_new_job(self):
        deploy = "  deploy:\n    permissions: write-all\n    steps:\n      - run: x\n"
        self.assertEqual([detail for _r, _p, detail in self.found(workflow(CHECKOUT), workflow(CHECKOUT) + deploy)],
                         ["job deploy now grants every scope: write (was none), contents: write (was read)"])

    def test_a_block_where_the_base_had_none(self):
        self.assertEqual(self.grants("", WRITE),
                         ["the workflow now asks for contents: write, and had no permissions block on the base"])
        self.assertEqual(self.grants("", "", "", in_job("permissions: write-all")),
                         ["job build now asks for every scope: write, and had no permissions block on the base"])
        for now in (READ, "permissions: read-all\n", "permissions: {}\n"):
            self.assertEqual(self.grants("", now), [], now)

    def test_a_block_that_grants_no_more(self):
        for was, now, was_job, now_job in (
                (WRITE, READ, "", ""), (READ, "permissions: {}\n", "", ""), ("permissions: write-all\n", WRITE, "", ""),
                (READ, "permissions: { contents: \"read\" }\n", "", ""), (READ, READ, in_job(READ), ""),
                (READ, READ, in_job(WRITE), ""), (WRITE, WRITE, "", in_job(READ)),
                (READ, READ, in_job(WRITE), in_job(WRITE + "  issues: none\n"))):
            with self.subTest(was=was, now=now, was_job=was_job, now_job=now_job):
                self.assertEqual(self.grants(was, now, was_job, now_job), [])


class WorkflowReader(WorkflowCase):
    # Forms workflows are written in, and text that only looks like a key.
    SAMPLE = """---
# a comment
"on" : [push, 'pull_request']
permissions: { contents: read, 'issues': "write" } # why
env:
  NOTE: it's fine
jobs:
  build:
    runs-on: ubuntu-latest
    if: github.actor != 'x' &&
      github.ref == 'y'
    strategy:
      matrix:
        pair:
          - - 1
            - 2
          -   os: [a, "b]"]
    permissions:
      contents : none
    steps:
    - uses : "actions/checkout@v4" # v4
      with:
        text: |2-
            uses: not/this@v1
          uses: nor/this@v1

    -
      name: >
        uses: nor/that@v1
      uses:\t'a/b/c@main'
    # between
    - run: echo it's done
  call:
    permissions: read-all
    uses: ./.github/workflows/x.yml
"""

    def test_the_forms_workflows_are_written_in(self):
        read = ({None: 0, "contents": 1, "issues": 2}, {"build": {None: 0, "contents": 0}, "call": {None: 1}},
                ["actions/checkout@v4", "a/b/c@main", "./.github/workflows/x.yml"])
        for text in (self.SAMPLE, "\ufeff" + self.SAMPLE.replace("\n", "\r\n")):
            self.assertEqual(diff.read_workflow(("file", text.encode("utf-8"))), read)

    def test_real_workflows_are_read_in_full(self):
        """Every uses: a plain search finds in this repo's workflows, the reader finds too."""
        examples = ROOT / "examples" / "ci"
        paths = sorted((ROOT / ".github" / "workflows").glob("*.yml")) + [examples / name for name in (
            "aws-review-drift.yml", "loop.yml", "npm-dep-diff.yml", "project-checks.yml", "review-pr.yml")]
        self.assertGreater(len(paths), 5)
        for path in paths:
            with self.subTest(path=path.name):
                _whole, jobs, uses = diff.read_workflow(("file", path.read_bytes()))
                self.assertTrue(jobs)
                self.assertTrue(uses)
                self.assertEqual(uses, re.findall(r"(?m)^ +(?:- )?uses: ([^\s#]+)", path.read_text(encoding="utf-8")))

    def unreadable(self):
        """{what's wrong: a workflow the reader has to refuse}"""
        good = workflow(CHECKOUT)
        return {
            "not UTF-8": good.encode("utf-8") + b"# \xff\n",
            "a control character": good + "# \x01\n",
            "a line break only some tools know": good + "# \u2028      - uses: a/b@v1\n",
            "a tab in the indentation": good + "\tx: 1\n",
            "a tab after a dash": workflow(steps="      -\tuses: a/b@v1\n"),
            "an anchor": workflow("&a a/b@v1"),
            "an alias": workflow(job="    env: *shared\n"),
            "a tag": workflow("!!str a/b@v1"),
            "a merge key": workflow(job="    <<: {a: b}\n"),
            "a repeated key": workflow(job="    runs-on: x\n"),
            "a second document": good + "---\n" + good,
            "the end of a document": good + "...\n",
            "a directive": "%YAML 1.2\n---\n" + good,
            "a quote left open": workflow('"a/b@v1'),
            "something after a quote": workflow('"a/b@v1" x'),
            "a bracket left open": workflow(job="    needs: [a,\n      b]\n"),
            "a comment inside a bracket": workflow(job="    needs: [a, # b]\n"),
            "jobs in brackets": "on: push\njobs: {b: {steps: []}}\n",
            "steps in brackets": "on: push\njobs:\n  b:\n    steps: [{uses: a/b@v1}]\n",
            "a step in brackets": workflow(steps="      - {uses: a/b@v1}\n"),
            "a uses on the next line": workflow("\n          a/b@v1"),
            "a uses as a block of text": workflow("|\n          a/b@v1"),
            "a uses over two lines": workflow("a/b\n          @v1"),
            "a uses with nothing in it": workflow(""),
            "a uses that's a list": workflow("[a/b@v1]"),
            "an escape in a uses": workflow('"a\\u002fb@v1"'),
            "an escape in a key": workflow(steps='      - "us\\u0065s": a/b@v1\n'),
            "a key in another case": workflow(steps="      - USES: a/b@v1\n"),
            "a key after a question mark": workflow(steps="      - ? uses\n        : a/b@v1\n"),
            "a key inside a value": workflow("a/b@v1 uses: c/d@v1"),
            "a value that goes on after a comment": workflow("a/b@v1 # c\n          d"),
            "indentation that fits nothing": good + "   x: 1\n",
            "an unknown permission level": workflow(top="permissions:\n  contents: admin\n"),
            "an unknown permission word": workflow(top="permissions: all\n"),
            "permissions with nothing in them": workflow(top="permissions:\n"),
            "permissions as a list": workflow(top="permissions: [contents]\n"),
            "a permission twice in brackets": workflow(top="permissions: {contents: read, contents: write}\n"),
            "no jobs": "on: push\n",
            "an empty file": "",
            "nesting past any limit": good + "x:\n  " + "- " * 3000 + "y\n",
        }

    def test_what_the_reader_cant_follow_is_reported(self):
        for name, text in self.unreadable().items():
            with self.subTest(name=name):
                found = self.found(workflow(CHECKOUT), text)
                self.assertEqual([(rule, package) for rule, package, _detail in found], [("ACTIONS-UNREADABLE", CI)], found)
                self.assertTrue(found[0][2].startswith("head/" + CI + " couldn't be read, so what changed in it wasn't "
                                                       "compared: "), found)
        self.assertIn("ACTIONS-UNREADABLE", self.summary)

    def test_an_unreadable_base_and_an_unreadable_pair(self):
        bad = "jobs: *all\n"
        found = self.found(bad, workflow(CHECKOUT))
        self.assertEqual([rule for rule, _p, _d in found], ["ACTIONS-UNREADABLE"])
        self.assertTrue(found[0][2].startswith("base/" + CI), found)
        self.assertEqual(len(self.found(bad, bad + "# edited\n")), 1)

    def test_one_unreadable_file_costs_no_other_its_findings(self):
        found = self.found({"a.yml": workflow(CHECKOUT), "b.yml": workflow(CHECKOUT)},
                           {"a.yml": "jobs: [\n", "b.yml": workflow("actions/checkout@v4")})
        self.assertEqual([rule for rule, _p, _d in found], ["ACTIONS-UNREADABLE", "ACTIONS-UNPINNED", "ACTIONS-MOVED"])

    def test_an_unreadable_file_nobody_changed_isnt_reported(self):
        bad = {"bad.yml": "jobs: [\n"}
        self.assertEqual(self.found(bad, bad), [])
        self.assertEqual([rule for rule, _p, _d in self.found(
            dict(bad, **{"ci.yml": workflow(CHECKOUT)}), dict(bad, **{"ci.yml": workflow()}))], ["ACTIONS-REMOVED"])

    def test_a_file_too_large_to_read(self):
        with mock.patch.object(diff, "WORKFLOW_BYTES", 10):
            found = self.found(workflow(CHECKOUT), workflow("a/b@v1"))
        self.assertEqual([rule for rule, _p, _d in found], ["ACTIONS-UNREADABLE"])
        self.assertIn("over 10 bytes", found[0][2])

    def linked(self, place, sides=("head",)):
        """The findings when `place`, in each of `sides`, is a symlink to somewhere else that has a workflow."""
        self.setUp()
        outside = self.dir / "outside"
        (outside / "workflows").mkdir(parents=True)
        for path in (outside / "ci.yml", outside / "workflows" / "ci.yml"):
            path.write_text(workflow("from-outside/tool@v1"))
        target = {CI: outside / "ci.yml", ".github/workflows": outside / "workflows", ".github": outside}[place]
        for side in ("base", "head"):
            self.write_side(side, {} if side in sides else {CI: workflow(CHECKOUT)}, None)
            if side in sides:
                link = self.dir / side / place
                link.parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.symlink(str(target), str(link), target_is_directory=target.is_dir())
                except (OSError, NotImplementedError):
                    self.skipTest("this system can't make a symlink")
        result, report, summary = self.cli(self.dir / "base", self.dir / "head")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("from-outside", json.dumps(report) + summary)
        return [(f["rule"], f["package"], f["detail"]) for f in report["findings"]]

    def test_a_symlink_is_reported_and_never_followed(self):
        found = self.linked(CI)
        self.assertEqual([found[0][:2]], [("ACTIONS-UNREADABLE", CI)])
        self.assertTrue(found[0][2].endswith("it's a symlink"), found)
        self.assertEqual(len(found), 1)
        for place in (".github/workflows", ".github"):
            for side in ("head", "base"):
                with self.subTest(place=place, side=side):
                    self.assertEqual(self.linked(place, (side,)), [(
                        "ACTIONS-UNREADABLE", ".github/workflows", side + "/.github/workflows is a symlink or inside one, "
                        "which is never followed, so no workflow was compared")])
        self.assertEqual(self.linked(CI, ("base", "head")), [])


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

    def step(self, name):
        found = [s for s in steps(self.text) if "- name: " + name + "\n" in s]
        self.assertEqual(len(found), 1, name)
        return found[0]

    def test_it_runs_on_every_pull_request_and_when_its_base_branch_changes(self):
        triggers = top_level_block(self.text, "on")
        self.assertIsNotNone(triggers)
        self.assertRegex(triggers, r"(?m)^  pull_request:\s*$")
        self.assertIn("types: [opened, synchronize, reopened, edited]", triggers)
        self.assertNotIn("paths", triggers)  # GitHub holds only so many changed files against a filter
        self.assertNotIn("pull_request_target", self.code)

    def test_it_looks_at_every_file_the_script_reads(self):
        listed = re.search(r"for file in ([^;]+);", self.step("Does it change the npm files")).group(1).split()
        self.assertEqual(sorted(listed), sorted(["package.json", diff.NPMRC, diff.CONFIG] + list(diff.LOCKFILES)))

    def changed(self, edits):
        """What the step that looks for a change says, run as the runner runs it, when the pull request makes these
        edits: {path: its new text, or None to delete it}."""
        run = self.step("Does it change the npm files").split("        run: |\n", 1)[1]
        script = "\n".join(line[10:] for line in run.splitlines() if line.startswith(" " * 10))
        # A commit hook's GIT_DIR would point these commands at the repo being committed to.
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        files = {"package.json": "{}\n", "README.md": "one\n", ".github/workflows/ci.yml": "one\n"}
        with tempfile.TemporaryDirectory() as tmp:
            base, head, out = Path(tmp) / "base", Path(tmp) / "head", Path(tmp) / "output"

            def commit():
                for args in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c",
                                             "commit.gpgsign=false", "commit", "-q", "-m", "x"]):
                    subprocess.run(["git"] + args, cwd=str(head), env=env, check=True, capture_output=True, timeout=60)
            for folder in (base, head):
                for name, text in files.items():
                    (folder / name).parent.mkdir(parents=True, exist_ok=True)
                    (folder / name).write_text(text)
            subprocess.run(["git", "init", "-q", "--template="], cwd=str(head), env=env, check=True, capture_output=True,
                           timeout=60)
            commit()
            for name, text in edits.items():
                if text is None:
                    (head / name).unlink()
                else:
                    (head / name).write_text(text)
            commit()
            subprocess.run(["bash", "-e", "-c", script], cwd=tmp, env=dict(env, GITHUB_OUTPUT=str(out)), check=True,
                           capture_output=True, timeout=60)
            return out.read_text()

    # The step runs on ubuntu-latest. On Windows, the bash found first can be WSL's, with no Linux behind it.
    @unittest.skipUnless(os.name == "posix" and all(map(shutil.which, ("git", "bash", "cmp"))), "needs git, bash and cmp")
    def test_a_workflow_change_alone_runs_the_script(self):
        for edits, said in (({".github/workflows/ci.yml": "two\n"}, "true"), ({".github/workflows/new.yml": "new\n"}, "true"),
                            ({".github/workflows/ci.yml": None}, "true"), ({"package.json": "{ }\n"}, "true"),
                            ({"README.md": "two\n"}, "false")):
            with self.subTest(edits=edits):
                self.assertEqual(self.changed(edits), "changed=" + said + "\n")

    def test_an_older_run_cant_finish_last_and_a_stuck_one_ends(self):
        self.assertIn("cancel-in-progress: true", top_level_block(self.text, "concurrency"))
        self.assertRegex(self.code, r"timeout-minutes: \d+")
        self.assertIn("timeout 120 /tmp/osv-scanner scan", self.code)

    def test_the_base_is_the_one_the_pull_request_is_merged_into(self):
        self.assertIn("fetch-depth: 2", self.step("Check out the pull request"))
        # Two lines: in echo "sha=$(git ...)", a git that fails is an empty base, and the step still passes.
        self.assertRegex(self.step("Find the base it merges into"),
                         r"""\n {10}sha=\$\(git -C head rev-parse --verify 'HEAD\^1'\)\n {10}echo """)
        self.assertIn("ref: ${{ steps.base.outputs.sha }}", self.step("Check out the base"))

    def test_a_failed_download_or_upload_doesnt_fail_the_build(self):
        for name in ("Install osv-scanner", "Keep the JSON report", "Post the summary as one comment"):
            self.assertRegex(self.step(name), r"(?m)^        continue-on-error: true$", name)
        install = self.step("Install osv-scanner")
        self.assertLess(install.index("sha256sum -c"), install.index("chmod +x"))
        self.assertIn('[ "$INSTALLED" = "success" ]', self.step("Scan the base and head lockfiles"))

    def test_a_comparison_that_has_to_be_stopped_doesnt_fail_the_build(self):
        self.assertRegex(self.step("Compare the base and the pull request"),
                         r'timeout 300 python3 -I [^|]*\|\| echo "::warning::')

    def test_the_scan_reads_the_lockfile_npm_would(self):
        scan = self.step("Scan the base and head lockfiles")
        self.assertRegex(scan, r'\[ -s "\$side/npm-shrinkwrap.json" \][^\n]*\n\s+lock="\$side/npm-shrinkwrap.json"')
        self.assertIn('cp "$lock" "$dir/package-lock.json"', scan)

    def test_a_lockfile_with_no_packages_counts_as_nothing_found(self):
        self.assertRegex(self.code, r'if \[ "\$rc" -eq 128 \]; then\s+echo \'\{"results": \[\]\}\' > "\$out"')

    def test_an_old_report_never_stands_for_a_new_commit(self):
        post = self.step("Post the summary as one comment")
        self.assertIn("For commit $SHA", post)
        self.assertIn('post "$RUNNER_TEMP/comment.md" || post "$RUNNER_TEMP/short.md"', post)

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
        self.assertRegex(self.code, r'elif \[ "\$rc" -gt 1 \]; then\s+rm -f "\$out"')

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
