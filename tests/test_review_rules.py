"""Run with: python3 -m unittest discover -s tests

review-rules.json holds the review rules the prose states, each copied word for word
from one section of one file. These tests hold the file to its shape, and fail when
a rule's heading or words drift from the prose it was copied from. An ignore rule is
a finding the team accepted, not prose, so only its heading is held.
scripts/review_rules.py holds the shape, files an exception and lists the due ones.
"""
import ast
import contextlib
import copy
import datetime
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
sys.path.append(str(Path(__file__).resolve().parent))  # tests/, for stand_ins: last, so nothing shadows
import stand_ins  # noqa: E402 (needs tests/ on the path first)

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "review-rules.json"
SCRIPT = ROOT / "scripts" / "review_rules.py"

HEADING = re.compile(r"^(#{1,6}) (.+?)\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")


def _load_script():
    spec = importlib.util.spec_from_file_location("review_rules_script", str(SCRIPT))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


review_rules = _load_script()
validate = review_rules.validate
valid_date = review_rules.valid_date


def _headings_with_lines(path):
    """(line index, level, text) for each heading outside a fenced code block."""
    found = []
    in_fence = False
    for i, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines()):
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = HEADING.match(line)
        if match:
            found.append((i, len(match.group(1)), match.group(2)))
    return found


def headings(path):
    """The heading texts in a markdown file, without their #s, skipping fenced code."""
    return [text for _, _, text in _headings_with_lines(path)]


def section(path, heading):
    """The text from a heading to the next heading of the same or higher level, or None."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    found = _headings_with_lines(path)
    for n, (start, level, text) in enumerate(found):
        if text != heading:
            continue
        end = len(lines)
        for later, later_level, _ in found[n + 1:]:
            if later_level <= level:
                end = later
                break
        return "\n".join(lines[start:end])
    return None


def collapse(text):
    return " ".join(text.split())


def drift(root, rules):
    """The rules whose heading or words no longer match the prose they name. An ignore rule's text is a
    finding, not a copy of prose, so only its heading is checked."""
    problems = []
    for rule in rules:
        path = Path(root) / rule["source"]["file"]
        heading = rule["source"]["heading"]
        if not path.is_file():
            problems.append("{}: {} does not exist".format(rule["id"], rule["source"]["file"]))
            continue
        body = section(path, heading)
        if body is None:
            problems.append("{}: no heading {!r} in {}".format(rule["id"], heading, rule["source"]["file"]))
            continue
        if rule.get("kind") == "ignore":
            continue
        if collapse(rule["text"]) not in collapse(body):
            problems.append("{}: its text is not in {} under {!r}".format(
                rule["id"], rule["source"]["file"], heading))
    return problems


def ignore_rule(**changes):
    rule = {
        "id": "ignore-example",
        "kind": "ignore",
        "text": "An example finding to leave out.",
        "source": {"file": "prose.md", "heading": "Alpha"},
        "reason": "It is an example.",
        "date": "2026-12-11",
        "review_by": "2027-03-11",
        "issue": 12,
    }
    rule.update(changes)
    return rule


def look_for_rule(**changes):
    rule = {
        "id": "look-for-example",
        "kind": "look-for",
        "text": "The first rule says what to check.",
        "source": {"file": "prose.md", "heading": "Alpha"},
    }
    rule.update(changes)
    return rule


PROSE = """# Title

## Alpha

The first rule says what to
check. The second says more.

```bash
# not a heading
```

## Beta

Only in beta.
"""

OTHER = """# Other

## Gamma

Only in the other file.
"""


class RealFile(unittest.TestCase):
    def setUp(self):
        self.rules = json.loads(RULES.read_text(encoding="utf-8"))

    def test_every_rule_has_the_shape(self):
        self.assertEqual(validate(self.rules), [])

    def test_every_heading_is_in_its_file(self):
        for rule in self.rules:
            path = ROOT / rule["source"]["file"]
            self.assertTrue(path.is_file(), rule["id"])
            self.assertIn(rule["source"]["heading"], headings(path), rule["id"])

    def test_every_text_is_in_its_section(self):
        self.assertEqual(drift(ROOT, self.rules), [])

    def test_ids_are_unique(self):
        ids = [rule["id"] for rule in self.rules]
        self.assertEqual(len(ids), len(set(ids)))

    def test_the_seeded_rules_are_there(self):
        by_source = {}
        for rule in self.rules:
            key = (rule["source"]["file"], rule["source"]["heading"])
            by_source[key] = by_source.get(key, 0) + 1
        self.assertGreaterEqual(by_source.get(("agents/security-reviewer.md", "Look for"), 0), 7)
        api = (by_source.get(("steering/api-security.md", "The model"), 0)
               + by_source.get(("steering/api-security.md", "Removing a feature removes its server side"), 0))
        self.assertGreaterEqual(api, 6)
        self.assertGreaterEqual(len(self.rules), 13)

    def test_the_fenced_line_in_api_security_is_not_a_heading(self):
        found = headings(ROOT / "steering" / "api-security.md")
        self.assertIn("Signing", found)
        self.assertNotIn("security/allowed_signers, one line per key:", found)


class Shape(unittest.TestCase):
    def test_the_examples_pass(self):
        self.assertEqual(validate([ignore_rule(), look_for_rule()]), [])

    def test_an_unknown_kind_fails(self):
        self.assertTrue(validate([look_for_rule(kind="watch-for")]))

    def test_a_missing_id_fails(self):
        rule = look_for_rule()
        del rule["id"]
        self.assertTrue(validate([rule]))

    def test_an_id_that_is_not_kebab_case_fails(self):
        for bad in ("Look-For-Access", "look_for_access", "look for access",
                    "-look-for", "look-for-", "look--for", "", 7):
            self.assertTrue(validate([look_for_rule(id=bad)]), bad)

    def test_a_kebab_case_id_passes(self):
        for good in ("look-for-access", "api-identity-from-token", "rule2"):
            self.assertEqual(validate([look_for_rule(id=good)]), [], good)

    def test_a_top_level_that_is_not_a_list_fails(self):
        self.assertTrue(validate({"rules": [look_for_rule()]}))

    def test_a_rule_that_is_not_an_object_fails(self):
        self.assertTrue(validate(["look-for-example"]))

    def test_a_missing_text_fails(self):
        rule = look_for_rule()
        del rule["text"]
        self.assertTrue(validate([rule]))

    def test_a_missing_source_fails(self):
        rule = look_for_rule()
        del rule["source"]
        self.assertTrue(validate([rule]))

    def test_a_source_without_a_heading_fails(self):
        self.assertTrue(validate([look_for_rule(source={"file": "prose.md"})]))

    def test_a_repeated_id_fails(self):
        self.assertTrue(validate([look_for_rule(), look_for_rule()]))

    def test_an_ignore_rule_without_a_reason_fails(self):
        rule = ignore_rule()
        del rule["reason"]
        self.assertTrue(validate([rule]))

    def test_an_ignore_rule_without_a_date_fails(self):
        rule = ignore_rule()
        del rule["date"]
        self.assertTrue(validate([rule]))

    def test_an_ignore_rule_with_a_bad_date_fails(self):
        for bad in ("11/12/2026", "2026-13-01", "2026-02-30", "2026-12-1"):
            self.assertTrue(validate([ignore_rule(date=bad)]), bad)

    def test_an_ignore_rule_of_501_characters_fails_and_500_passes(self):
        self.assertTrue(validate([ignore_rule(text="x" * 501)]))
        self.assertEqual(validate([ignore_rule(text="x" * 500)]), [])

    def test_the_limit_is_for_ignore_rules_only(self):
        self.assertEqual(validate([look_for_rule(text="x" * 600)]), [])
        self.assertEqual(validate([look_for_rule(kind="boundary", text="x" * 600)]), [])

    def test_a_look_for_rule_needs_no_reason_or_date(self):
        rule = look_for_rule()
        self.assertNotIn("reason", rule)
        self.assertNotIn("date", rule)
        self.assertEqual(validate([rule]), [])

    def test_an_ignore_rule_without_an_issue_fails(self):
        rule = ignore_rule()
        del rule["issue"]
        self.assertTrue(validate([rule]))

    def test_an_ignore_rule_without_a_review_by_fails(self):
        rule = ignore_rule()
        del rule["review_by"]
        self.assertTrue(validate([rule]))

    def test_an_ignore_rule_with_a_bad_review_by_fails(self):
        for bad in ("11/03/2027", "2027-02-30", "2027-3-11", "", 20270311):
            self.assertTrue(validate([ignore_rule(review_by=bad)]), bad)

    def test_a_review_by_before_the_date_fails_and_the_same_day_passes(self):
        self.assertTrue(validate([ignore_rule(review_by="2026-12-10")]))
        self.assertEqual(validate([ignore_rule(review_by="2026-12-11")]), [])

    def test_an_issue_that_is_not_a_positive_number_fails(self):
        for bad in (0, -3, True, "12", 1.5, None, "None"):
            self.assertTrue(validate([ignore_rule(issue=bad)]), bad)

    def test_issue_none_needs_an_issue_reason(self):
        self.assertTrue(validate([ignore_rule(issue="none")]))
        self.assertTrue(validate([ignore_rule(issue="none", issue_reason="  ")]))
        self.assertEqual(validate([ignore_rule(issue="none", issue_reason="Nothing is left to do.")]), [])

    def test_a_path_when_present_is_a_non_empty_string(self):
        for bad in ("", "  ", 7, None, ["src/*"]):
            self.assertTrue(validate([ignore_rule(path=bad)]), bad)
        self.assertEqual(validate([ignore_rule(path="scripts/legacy/**")]), [])

    def test_a_look_for_rule_needs_no_issue_or_review_by(self):
        self.assertEqual(validate([look_for_rule()]), [])


class Drift(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "prose.md").write_text(PROSE, encoding="utf-8")
        (self.root / "other.md").write_text(OTHER, encoding="utf-8")

    def test_the_example_holds(self):
        self.assertEqual(drift(self.root, [look_for_rule()]), [])

    def test_wrapped_lines_still_match(self):
        rule = look_for_rule(text="The first rule says what to check. The second says more.")
        self.assertEqual(drift(self.root, [rule]), [])

    def test_a_renamed_heading_fails(self):
        (self.root / "prose.md").write_text(PROSE.replace("## Alpha", "## Alpha renamed"), encoding="utf-8")
        self.assertTrue(drift(self.root, [look_for_rule()]))

    def test_a_text_changed_by_one_word_fails(self):
        rule = look_for_rule(text="The first rule says what to verify.")
        self.assertTrue(drift(self.root, [rule]))

    def test_text_from_another_section_fails(self):
        rule = look_for_rule(text="Only in beta.")
        self.assertTrue(drift(self.root, [rule]))

    def test_a_heading_only_in_the_other_file_fails(self):
        rule = look_for_rule(text="Only in the other file.",
                             source={"file": "prose.md", "heading": "Gamma"})
        self.assertTrue(drift(self.root, [rule]))
        moved = copy.deepcopy(rule)
        moved["source"]["file"] = "other.md"
        self.assertEqual(drift(self.root, [moved]), [])

    def test_a_missing_file_fails(self):
        rule = look_for_rule(source={"file": "gone.md", "heading": "Alpha"})
        self.assertTrue(drift(self.root, [rule]))

    def test_an_ignore_rule_is_held_to_its_heading_not_its_text(self):
        self.assertEqual(drift(self.root, [ignore_rule(text="A finding no prose holds.")]), [])
        moved = ignore_rule(source={"file": "prose.md", "heading": "Gone"})
        self.assertTrue(drift(self.root, [moved]))

    def test_a_line_in_a_code_fence_is_not_a_heading(self):
        found = headings(self.root / "prose.md")
        self.assertEqual(found, ["Title", "Alpha", "Beta"])
        self.assertIsNone(section(self.root / "prose.md", "not a heading"))

    def test_a_section_stops_at_the_next_heading_of_its_level(self):
        body = section(self.root / "prose.md", "Alpha")
        self.assertIn("The second says more.", body)
        self.assertNotIn("Only in beta.", body)


TODAY = datetime.date(2026, 12, 11)
OPENED = 'echo "https://github.com/o/r/issues/4242"'


class Script(unittest.TestCase):
    """A copy of the real rules file in a temp folder, and a fake gh first on PATH. A `gh repo view` logs its
    arguments one a line to visibility.log and prints self.visibility; any other call logs its arguments to
    gh.log and runs the fake's script."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.rules = self.root / "review-rules.json"
        self.rules.write_bytes(RULES.read_bytes())
        self.log = self.root / "gh.log"
        self.visibility_log = self.root / "visibility.log"
        self.fake_visibility("echo PRIVATE")
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.fake_gh(OPENED)
        patcher = mock.patch.dict(os.environ, {"PATH": str(self.bin) + os.pathsep + os.environ.get("PATH", "")})
        patcher.start()
        self.addCleanup(patcher.stop)

    def fake_gh(self, script):
        self.script = script
        self.write_fake()

    def fake_visibility(self, script):
        self.visibility = script
        if hasattr(self, "script"):
            self.write_fake()

    def write_fake(self):
        gh = self.bin / "gh"
        stand_ins.install(gh.parent, gh.name, '#!/bin/sh\nif [ "$1" = repo ]; then\n'
                      'for arg in "$@"; do printf "%s\\n" "$arg"; done >> "{}"\n{}\nexit $?\nfi\n'
                      'for arg in "$@"; do printf "%s\\n" "$arg"; done >> "{}"\n{}\n'.format(
                          self.visibility_log, self.visibility, self.log, self.script), test=self)

    def run_script(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = review_rules.main(list(argv) + ["--rules", str(self.rules)], today=TODAY)
        return code, out.getvalue(), err.getvalue()

    def file_one(self, finding="A check runs only in the browser.", reason="The server check lands in #900.",
                 *extra):
        return self.run_script("except", "--finding", finding, "--reason", reason, *extra)

    def loaded(self):
        return json.loads(self.rules.read_text(encoding="utf-8"))


class Except(Script):
    def test_a_real_run_appends_one_rule_with_its_issue_and_dates(self):
        before = self.loaded()
        code, out, err = self.file_one()
        self.assertEqual(code, 0, err)
        after = self.loaded()
        self.assertEqual(after[:-1], before)
        self.assertEqual(len(after), len(before) + 1)
        rule = after[-1]
        self.assertEqual(rule["kind"], "ignore")
        self.assertEqual(rule["text"], "A check runs only in the browser.")
        self.assertEqual(rule["reason"], "The server check lands in #900.")
        self.assertEqual(rule["issue"], 4242)
        self.assertEqual(rule["date"], "2026-12-11")
        self.assertEqual(rule["review_by"], "2027-03-11")
        self.assertEqual(rule["source"], {"file": "docs/review-rubric.md",
                                          "heading": "Filing an exception instead of a fix"})
        self.assertNotIn("path", rule)
        self.assertEqual(validate(after), [])
        self.assertIn("https://github.com/o/r/issues/4242", out)

    def test_only_the_appended_lines_change(self):
        old = self.rules.read_text(encoding="utf-8")
        self.assertEqual(self.file_one()[0], 0)
        new = self.rules.read_text(encoding="utf-8")
        kept = old.rstrip()[:-1].rstrip()
        self.assertTrue(new.startswith(kept + ",\n"))
        self.assertTrue(new.endswith("\n]\n"))

    def test_the_stand_in_issue_never_reaches_the_file(self):
        self.assertEqual(self.file_one()[0], 0)
        issues = [rule.get("issue") for rule in self.loaded() if rule["kind"] == "ignore"]
        self.assertEqual(issues, [4242])

    def test_a_path_is_stored_and_the_finding_stays_in_text(self):
        code, _, err = self.file_one("SQL built from input in the report export.", "Fixed in the rewrite.",
                                     "--path", "scripts/legacy/**")
        self.assertEqual(code, 0, err)
        rule = self.loaded()[-1]
        self.assertEqual(rule["path"], "scripts/legacy/**")
        self.assertEqual(rule["text"], "SQL built from input in the report export.")

    def test_a_dry_run_writes_nothing_and_calls_no_gh(self):
        old = self.rules.read_bytes()
        code, out, _ = self.file_one("A check runs only in the browser.", "Later.", "--dry-run")
        self.assertEqual(code, 0)
        self.assertEqual(self.rules.read_bytes(), old)
        self.assertFalse(self.log.exists())
        self.assertIn("gh issue create", out)
        self.assertNotIn('"issue"', out)

    def test_a_failed_gh_writes_nothing(self):
        self.fake_gh("echo 'HTTP 401: Bad credentials' >&2; exit 1")
        old = self.rules.read_bytes()
        code, _, err = self.file_one()
        self.assertEqual(code, 1)
        self.assertEqual(self.rules.read_bytes(), old)
        self.assertIn("nothing was written", err)

    def test_a_gh_that_prints_no_url_writes_nothing(self):
        self.fake_gh("echo 'done'")
        old = self.rules.read_bytes()
        self.assertEqual(self.file_one()[0], 1)
        self.assertEqual(self.rules.read_bytes(), old)

    def test_a_repeat_finding_gets_a_suffix_and_the_first_is_untouched(self):
        self.assertEqual(self.file_one()[0], 0)
        first = self.loaded()[-1]
        self.assertEqual(self.file_one()[0], 0)
        rules = self.loaded()
        self.assertEqual(rules[-2], first)
        self.assertEqual(rules[-1]["id"], first["id"] + "-2")
        self.assertEqual(self.file_one()[0], 0)
        self.assertEqual(self.loaded()[-1]["id"], first["id"] + "-3")

    def test_the_id_is_a_kebab_slug_of_at_most_40_characters(self):
        finding = "A route with NO auth check, on /admin/users, and the export, too! " * 2
        self.assertEqual(self.file_one(finding)[0], 0)
        rid = self.loaded()[-1]["id"]
        self.assertTrue(rid.startswith("ignore-a-route-with-no-auth-check"))
        self.assertLessEqual(len(rid), len("ignore-") + 40)
        self.assertFalse(rid.endswith("-"))
        self.assertEqual(validate(self.loaded()), [])

    def test_the_gh_call_names_no_repo(self):
        self.assertEqual(self.file_one()[0], 0)
        args = self.log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(args[:2], ["issue", "create"])
        self.assertIn("--title=Exception: A check runs only in the browser.", args)
        self.assertFalse([arg for arg in args if arg.startswith("--repo") or arg == "-R"])

    def test_a_rule_that_fails_its_shape_writes_nothing_and_calls_no_gh(self):
        old = self.rules.read_bytes()
        for finding, reason in (("A finding.", "   "), ("x" * 501, "Too long."), ("!!!", "No words.")):
            code, _, err = self.file_one(finding, reason)
            self.assertEqual(code, 1, finding)
            self.assertTrue(err, finding)
        self.assertEqual(self.rules.read_bytes(), old)
        self.assertFalse(self.log.exists())


class PublicRepo(Script):
    """#996: on a public repo, except opens no issue unless --public-ok says to."""

    def test_it_reads_the_current_repos_visibility_before_opening_the_issue(self):
        self.assertEqual(self.file_one()[0], 0)
        self.assertEqual(self.visibility_log.read_text(encoding="utf-8").splitlines(),
                         ["repo", "view", "--json", "visibility", "-q", ".visibility"])

    def test_a_public_repo_opens_nothing_and_writes_nothing(self):
        self.fake_visibility("echo PUBLIC")
        old = self.rules.read_bytes()
        code, _, err = self.file_one()
        self.assertEqual(code, 1)
        self.assertEqual(self.rules.read_bytes(), old)
        self.assertFalse(self.log.exists())
        self.assertIn("public", err)
        self.assertIn("--public-ok", err)
        self.assertIn("private repo", err)

    def test_public_ok_files_it_on_a_public_repo(self):
        self.fake_visibility("echo PUBLIC")
        code, _, err = self.file_one("A check runs only in the browser.", "Later.", "--public-ok")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.loaded()[-1]["issue"], 4242)
        self.assertEqual(self.log.read_text(encoding="utf-8").splitlines()[:2], ["issue", "create"])

    def test_a_private_or_internal_repo_files_it_with_no_flag(self):
        for visibility in ("PRIVATE", "INTERNAL"):
            with self.subTest(visibility=visibility):
                self.fake_visibility("echo " + visibility)
                code, _, err = self.file_one()
                self.assertEqual(code, 0, err)
                self.assertEqual(self.loaded()[-1]["issue"], 4242)

    def test_a_visibility_that_cant_be_read_opens_nothing_and_writes_nothing(self):
        for script in ("echo 'HTTP 401: Bad credentials' >&2; exit 1", "echo", "echo SECRET", "sleep 5"):
            with self.subTest(script=script):
                self.fake_visibility(script)
                old = self.rules.read_bytes()
                with mock.patch.object(review_rules, "GH_TIMEOUT", 1):
                    code, _, err = self.file_one()
                self.assertEqual(code, 1)
                self.assertEqual(self.rules.read_bytes(), old)
                self.assertFalse(self.log.exists())
                self.assertIn("nothing was written", err)

    def test_a_dry_run_prints_the_visibility_check_and_calls_no_gh(self):
        self.fake_visibility("echo PUBLIC")
        code, out, _ = self.file_one("A check runs only in the browser.", "Later.", "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("gh repo view --json visibility -q .visibility", out)
        self.assertFalse(self.visibility_log.exists())
        self.assertFalse(self.log.exists())

    def test_a_rule_that_fails_its_shape_asks_nothing(self):
        self.assertEqual(self.file_one("A finding.", "   ")[0], 1)
        self.assertFalse(self.visibility_log.exists())


class AwsSecurity(unittest.TestCase):
    """#964: aws-security writes a clone's .awssecurityagent/filtering.md from the ignore rules, within AWS's
    limits, and --check says whether the clone's copy matches."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.rules = self.root / "review-rules.json"
        self.clone = self.root / "projects" / "app"
        self.clone.mkdir(parents=True)
        self.out = self.clone / ".awssecurityagent" / "filtering.md"

    def write_rules(self, *rules):
        self.rules.write_text(json.dumps([look_for_rule()] + list(rules), indent=2) + "\n", encoding="utf-8")

    def run_script(self, *extra, project=None):
        out, err = io.StringIO(), io.StringIO()
        argv = ["aws-security", "--project", str(project or self.clone), "--rules", str(self.rules)] + list(extra)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = review_rules.main(argv, today=TODAY)
        return code, out.getvalue(), err.getvalue()

    def hint_rule(self, n, **changes):
        return ignore_rule(id="ignore-hint-{}".format(n), text="Finding {}.".format(n), **changes)

    def test_a_valid_set_writes_the_code_review_heading_patterns_and_hints(self):
        self.write_rules(
            ignore_rule(id="ignore-generated", text="Generated code is reviewed where it's generated.",
                        skip=["generated/**", "**/*.snap"], reason="Its generator is reviewed.",
                        date="2026-12-01", review_by="2027-03-01"),
            ignore_rule(path="scripts/legacy/**"))
        code, _, err = self.run_script()
        self.assertEqual(code, 0, err)
        text = self.out.read_text(encoding="utf-8")
        self.assertIn("\n## Code Review\n", text)
        patterns = text.split("### IgnorePatterns\n", 1)[1].split("### ContextHints\n", 1)[0]
        self.assertEqual(patterns, "\ngenerated/**\n\n**/*.snap\n\n")
        hints = text.split("### ContextHints\n", 1)[1].strip().splitlines()
        self.assertEqual(hints, [
            "- Generated code is reviewed where it's generated. Reason: Its generator is reviewed. (2026-12-01)",
            "- An example finding to leave out. Applies to scripts/legacy/**. Reason: It is an example. (2026-12-11)",
        ])
        self.assertNotIn("The first rule says what to check", text)

    def test_a_rule_past_its_review_by_date_is_still_written(self):
        self.write_rules(ignore_rule(date="2026-01-01", review_by="2026-02-01"))
        self.assertEqual(self.run_script()[0], 0)
        self.assertIn("- An example finding to leave out.", self.out.read_text(encoding="utf-8"))

    def test_the_output_is_the_same_each_run(self):
        self.write_rules(ignore_rule())
        self.assertEqual(self.run_script()[0], 0)
        first = self.out.read_bytes()
        self.assertEqual(self.run_script()[0], 0)
        self.assertEqual(self.out.read_bytes(), first)

    def test_twenty_hints_pass_and_twenty_one_write_nothing_and_name_the_rule(self):
        self.write_rules(*[self.hint_rule(n) for n in range(20)])
        self.assertEqual(self.run_script()[0], 0)
        self.out.unlink()
        self.write_rules(*[self.hint_rule(n) for n in range(21)])
        code, _, err = self.run_script()
        self.assertEqual(code, 1)
        self.assertFalse(self.out.exists())
        self.assertIn("ignore-hint-20", err)
        self.assertIn("20", err)

    def test_a_hint_over_500_characters_writes_nothing_and_names_the_rule(self):
        self.write_rules(ignore_rule(id="ignore-long", text="x" * 460, reason="y" * 40))
        code, _, err = self.run_script()
        self.assertEqual(code, 1)
        self.assertFalse(self.out.exists())
        self.assertIn("ignore-long", err)
        self.assertIn("500", err)

    def test_a_hint_of_500_characters_passes(self):
        line = "- " + "x" * 10 + " Reason: " + "y" * 10 + " (2026-12-11)"
        text = "x" * (10 + 500 - len(line))
        self.write_rules(ignore_rule(text=text, reason="y" * 10))
        code, _, err = self.run_script()
        self.assertEqual(code, 0, err)
        hint = [l for l in self.out.read_text(encoding="utf-8").splitlines() if l.startswith("- ")][0]
        self.assertEqual(len(hint), 500)

    def test_over_1000_patterns_write_nothing_and_name_the_rule(self):
        self.write_rules(ignore_rule(id="ignore-many", skip=["p{}/**".format(n) for n in range(1001)]))
        code, _, err = self.run_script()
        self.assertEqual(code, 1)
        self.assertFalse(self.out.exists())
        self.assertIn("ignore-many", err)
        self.assertIn("1,000", err)
        self.write_rules(ignore_rule(skip=["p{}/**".format(n) for n in range(1000)]))
        self.assertEqual(self.run_script()[0], 0)

    def test_a_refusal_leaves_an_existing_file_as_it_was(self):
        self.out.parent.mkdir()
        self.out.write_text("old\n", encoding="utf-8")
        self.write_rules(*[self.hint_rule(n) for n in range(21)])
        self.assertEqual(self.run_script()[0], 1)
        self.assertEqual(self.out.read_text(encoding="utf-8"), "old\n")

    def test_check_exits_0_when_equal_and_writes_nothing(self):
        self.write_rules(ignore_rule())
        self.assertEqual(self.run_script()[0], 0)
        before = self.out.stat().st_mtime_ns
        code, out, err = self.run_script("--check")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.out.stat().st_mtime_ns, before)

    def test_check_exits_1_and_prints_the_difference_when_it_differs(self):
        self.write_rules(ignore_rule())
        self.assertEqual(self.run_script()[0], 0)
        self.out.write_text(self.out.read_text(encoding="utf-8").replace("It is an example.", "Changed by hand."), encoding="utf-8")
        changed = self.out.read_text(encoding="utf-8")
        code, out, _ = self.run_script("--check")
        self.assertEqual(code, 1)
        self.assertIn("-- An example finding to leave out. Reason: Changed by hand. (2026-12-11)", out)
        self.assertIn("+- An example finding to leave out. Reason: It is an example. (2026-12-11)", out)
        self.assertEqual(self.out.read_text(encoding="utf-8"), changed)

    def test_check_on_a_clone_with_no_file_exits_1(self):
        self.write_rules(ignore_rule())
        self.assertEqual(self.run_script("--check")[0], 1)
        self.assertFalse(self.out.exists())

    def test_a_rule_with_projects_goes_only_to_those_projects(self):
        other = self.root / "projects" / "web"
        other.mkdir()
        self.write_rules(ignore_rule(id="ignore-app-only", text="Only the app's.", projects=["app"]),
                         ignore_rule(id="ignore-everywhere", text="Everyone's."))
        self.assertEqual(self.run_script()[0], 0)
        self.assertEqual(self.run_script(project=other)[0], 0)
        app = self.out.read_text(encoding="utf-8")
        web = (other / ".awssecurityagent" / "filtering.md").read_text(encoding="utf-8")
        self.assertIn("Only the app's.", app)
        self.assertNotIn("Only the app's.", web)
        self.assertIn("Everyone's.", app)
        self.assertIn("Everyone's.", web)

    def test_a_project_that_isnt_a_folder_writes_nothing(self):
        self.write_rules(ignore_rule())
        code, _, err = self.run_script(project=self.root / "missing")
        self.assertEqual(code, 1)
        self.assertTrue(err)
        self.assertFalse((self.root / "missing").exists())

    def test_rules_that_fail_their_shape_write_nothing(self):
        self.write_rules(ignore_rule(reason=""))
        self.assertEqual(self.run_script()[0], 1)
        self.assertFalse(self.out.exists())


def boundary_rule(**changes):
    rule = {
        "id": "boundary-example",
        "kind": "boundary",
        "text": "Never merge a pull request.",
        "source": {"file": "prose.md", "heading": "Alpha"},
    }
    rule.update(changes)
    return rule


AGENTS = """# How to work here

## Done means the gate passes

Work that has a gate is done when its gate passes.
Run it and show the output.

The guard also runs before every tool call.

## Next
"""


class AwsOutputs(unittest.TestCase):
    """#965: aws-pack writes one requirement file per look-for rule; aws-devops writes the DevOps agent's
    instructions and a clone's .aws-code-review.yaml."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.rules = self.root / "review-rules.json"
        self.agents = self.root / "AGENTS.md"
        self.agents.write_text(AGENTS, encoding="utf-8")
        self.clone = self.root / "projects" / "app"
        self.clone.mkdir(parents=True)
        self.out = self.root / "out"
        self.yaml = self.clone / ".aws-code-review.yaml"
        for name, value in (("AGENTS", self.agents), ("LOOP_JSON", self.root / "loop.json")):
            patcher = mock.patch.object(review_rules, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def write_rules(self, *rules):
        self.rules.write_text(json.dumps(list(rules), indent=2) + "\n", encoding="utf-8")

    def run_script(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = review_rules.main(list(argv) + ["--rules", str(self.rules)], today=TODAY)
        return code, out.getvalue(), err.getvalue()

    def pack(self):
        return self.run_script("aws-pack", "--out", str(self.out))

    def devops(self, *extra):
        return self.run_script("aws-devops", "--project", str(self.clone), *extra)

    def test_the_pack_is_one_file_per_look_for_rule(self):
        self.write_rules(look_for_rule(), look_for_rule(id="look-for-other", text="Another check."), ignore_rule(),
                         boundary_rule())
        code, _, err = self.pack()
        self.assertEqual(code, 0, err)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["look-for-example.json", "look-for-other.json"])
        self.assertEqual(json.loads((self.out / "look-for-example.json").read_text(encoding="utf-8")), {
            "name": "look-for-example", "description": "The first rule says what to check.",
            "id": "look-for-example"})

    def test_the_real_rules_make_a_pack(self):
        self.rules.write_bytes(RULES.read_bytes())
        code, _, err = self.pack()
        self.assertEqual(code, 0, err)
        looks = [rule for rule in json.loads(RULES.read_text(encoding="utf-8")) if rule["kind"] == "look-for"]
        self.assertEqual(len(list(self.out.iterdir())), len(looks))

    def test_a_description_of_500_passes_and_501_writes_nothing_and_names_the_rule(self):
        self.write_rules(look_for_rule(text="x" * 500))
        self.assertEqual(self.pack()[0], 0)
        self.write_rules(look_for_rule(id="look-for-ok"), look_for_rule(id="look-for-long", text="x" * 501))
        out = self.root / "out2"
        code, _, err = self.run_script("aws-pack", "--out", str(out))
        self.assertEqual(code, 1)
        self.assertFalse(out.exists())
        self.assertIn("look-for-long", err)
        self.assertIn("500", err)

    def test_a_name_over_80_characters_writes_nothing(self):
        self.write_rules(look_for_rule(id="look-for-" + "x" * 72))
        code, _, err = self.pack()
        self.assertEqual(code, 1)
        self.assertFalse(self.out.exists())
        self.assertIn("80", err)

    def test_instructions_hold_the_boundaries_and_the_definition_of_done(self):
        self.write_rules(look_for_rule(), boundary_rule(), boundary_rule(id="boundary-two", text="Never deploy."))
        code, _, err = self.devops("--out", str(self.out))
        self.assertEqual(code, 0, err)
        text = (self.out / "instructions.md").read_text(encoding="utf-8")
        self.assertIn("- Never merge a pull request.\n- Never deploy.\n", text)
        self.assertIn("Work that has a gate is done when its gate passes.\nRun it and show the output.\n", text)
        self.assertNotIn("The guard also runs", text)
        self.assertNotIn("The first rule says what to check", text)
        self.assertNotIn("---", text.splitlines()[0])

    def test_instructions_over_25_kb_write_nothing(self):
        many = [boundary_rule(id="boundary-{}".format(n), text="y" * 499) for n in range(60)]
        self.write_rules(*many)
        code, _, err = self.devops("--out", str(self.out))
        self.assertEqual(code, 1)
        self.assertFalse(self.out.exists())
        self.assertFalse(self.yaml.exists())
        self.assertIn("25 KB", err)

    def test_no_done_section_writes_nothing(self):
        for text in ("# How to work here\n", "## Done means the gate passes\n\n## Next\n\nNot the definition.\n"):
            with self.subTest(text=text):
                self.agents.write_text(text, encoding="utf-8")
                self.write_rules(boundary_rule())
                code, _, err = self.devops("--out", str(self.out))
                self.assertEqual(code, 1)
                self.assertFalse(self.out.exists())
                self.assertIn("Done means the gate passes", err)

    def test_no_done_section_at_all_writes_nothing(self):
        self.agents.write_text("# How to work here\n", encoding="utf-8")
        self.write_rules(boundary_rule())
        code, _, err = self.devops("--out", str(self.out))
        self.assertEqual(code, 1)
        self.assertFalse(self.out.exists())
        self.assertIn("Done means the gate passes", err)

    def test_the_yaml_verifies_pull_requests_into_the_projects_base(self):
        (self.clone / "loop.json").write_text(json.dumps({"test_command": "npm test", "base": "develop"}), encoding="utf-8")
        self.write_rules(look_for_rule())
        code, _, err = self.devops()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.yaml.read_text(encoding="utf-8"), "\n".join([
            "# Written by scripts/review_rules.py aws-devops. Change the project's base, not this file.",
            "version: 1",
            "reviews:",
            "  default:",
            "    review_depth: static-analysis",
            "  overrides:",
            "    - when:",
            '        target_branch: "develop"',
            "      review_depth: verification-testing",
            ""]))
        self.assertFalse(self.out.exists())

    def test_the_factorys_entry_for_the_project_sets_the_base_when_its_own_doesnt(self):
        (self.root / "loop.json").write_text(json.dumps({"projects": {"app": {"base": "trunk"}}}), encoding="utf-8")
        self.write_rules(look_for_rule())
        self.assertEqual(self.devops()[0], 0)
        self.assertIn('target_branch: "trunk"', self.yaml.read_text(encoding="utf-8"))

    def test_with_no_base_set_it_is_main(self):
        self.write_rules(look_for_rule())
        self.assertEqual(self.devops()[0], 0)
        self.assertIn('target_branch: "main"', self.yaml.read_text(encoding="utf-8"))

    def test_check_exits_0_when_equal_and_1_with_the_difference(self):
        self.write_rules(boundary_rule())
        self.assertEqual(self.devops("--out", str(self.out))[0], 0)
        code, _, err = self.devops("--out", str(self.out), "--check")
        self.assertEqual(code, 0, err)
        self.yaml.write_text(self.yaml.read_text(encoding="utf-8").replace("static-analysis", "verification-testing"), encoding="utf-8")
        changed = self.yaml.read_text(encoding="utf-8")
        code, out, _ = self.devops("--check")
        self.assertEqual(code, 1)
        self.assertIn("+    review_depth: static-analysis", out)
        self.assertEqual(self.yaml.read_text(encoding="utf-8"), changed)
        self.assertEqual(self.devops()[0], 0)
        (self.out / "instructions.md").write_text("changed\n", encoding="utf-8")
        code, out, _ = self.devops("--out", str(self.out), "--check")
        self.assertEqual(code, 1)
        self.assertIn("+- Never merge a pull request.", out)

    def test_a_project_that_isnt_a_folder_writes_nothing(self):
        self.write_rules(boundary_rule())
        code, _, _ = self.run_script("aws-devops", "--project", str(self.root / "missing"))
        self.assertEqual(code, 1)
        self.assertFalse((self.root / "missing").exists())


class NoAws(unittest.TestCase):
    """SPEC-012 REQ-009: review_rules.py runs gh and nothing else, imports no network library, and names no AWS
    endpoint."""

    # All the script may use of each module that can start a program, by that module's own name.
    USES = {"loop": ("gh_argv",), "subprocess": ("run", "DEVNULL", "TimeoutExpired")}

    def other_starts(self, source):
        """What in source could start a program other than gh: anything but one subprocess.run(loop.gh_argv(...)),
        loop.py's launcher for gh (#1059)."""
        nodes = list(ast.walk(ast.parse(source)))
        calls = [node for node in nodes if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)]
        found = ["os." + node.func.attr for node in calls if node.func.value.id == "os"
                 and node.func.attr.startswith(("system", "popen", "spawn", "exec", "fork", "posix_spawn"))]
        runs = [node for node in calls if node.func.value.id == "subprocess"]
        if len(runs) != 1:
            found.append("{} subprocess calls, not one".format(len(runs)))
        for node in runs:
            first = node.args[0] if node.args else None
            launched = isinstance(first, ast.Call) and ast.unparse(first.func) == "loop.gh_argv"
            if node.func.attr != "run" or not launched:
                found.append("not subprocess.run(loop.gh_argv(...)): " + ast.dump(node))
            # executable= and shell= change what runs whatever the first argument says, and ** could hold either.
            found += ["given {}=".format(word.arg) for word in node.keywords
                      if word.arg in (None, "executable", "shell", "args")]
        called = {id(node.func) for node in calls}  # run and gh_argv may be called, never handed on under a new name
        allowed = {id(node.value) for node in nodes if isinstance(node, ast.Attribute)
                   and isinstance(node.value, ast.Name) and node.attr in self.USES.get(node.value.id, ())
                   and (id(node) in called or node.attr not in ("run", "gh_argv"))}
        found += ["another use of {}, line {}".format(node.id, node.lineno) for node in nodes
                  if isinstance(node, ast.Name) and node.id in self.USES and id(node) not in allowed]
        for node in nodes:
            if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] in self.USES:
                found.append("from {} import".format(node.module))
            elif isinstance(node, ast.Import):
                found += ["{} as {}".format(alias.name, alias.asname) for alias in node.names
                          if alias.name.split(".")[0] in self.USES and alias.asname]
        return found

    def test_another_program_is_caught(self):
        gh = "import loop\nimport subprocess\nsubprocess.run(loop.gh_argv(args), stdin=subprocess.DEVNULL, timeout=5)\n"
        self.assertEqual(self.other_starts(gh), [])
        for planted in ('subprocess.run(["aws", "s3", "ls"])', 'subprocess.run(["gh"] + args)',
                        'subprocess.run(loop.gh_argv(args))', 'subprocess.Popen(loop.gh_argv(args))',
                        'start = subprocess.run', 'os.system("aws s3 ls")', 'loop.Loop(root).sh(["aws"])',
                        'loop.subprocess.run(["aws"])', 'launcher = loop', 'import loop as launcher',
                        'import subprocess as sub', 'from loop import Loop', 'from subprocess import run'):
            with self.subTest(planted=planted):
                self.assertTrue(self.other_starts(gh + planted + "\n"))
        for changed in (gh.replace("loop.gh_argv(args)", '["aws"]'),
                        gh.replace("loop.gh_argv(args)", '["aws"] + loop.gh_argv(args)'),
                        gh.replace("timeout=5", 'executable="aws"'), gh.replace("timeout=5", "shell=True"),
                        gh.replace("timeout=5", "**options"), gh.replace("subprocess.run(", "subprocess.call(")):
            with self.subTest(changed=changed):
                self.assertTrue(self.other_starts(changed))

    def test_the_only_command_it_runs_is_gh(self):
        self.assertEqual(self.other_starts(SCRIPT.read_text(encoding="utf-8")), [])
        tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
        self.assertFalse(imported & {"urllib", "http", "socket", "ssl", "boto3", "botocore", "requests",
                                      "asyncio", "ftplib", "smtplib"}, imported)
        self.assertNotIn("amazonaws", SCRIPT.read_text(encoding="utf-8"))
        self.assertNotRegex(SCRIPT.read_text(encoding="utf-8"), r"[\"\[]aws[\"\s,]")


class Fields(unittest.TestCase):
    """#964: the projects list any rule may carry, and an ignore rule's skip globs."""

    def test_projects_is_a_list_of_names(self):
        self.assertEqual(validate([look_for_rule(projects=["app", "web"])]), [])
        for bad in ([], "app", [""], ["app", 3], ["a/b"]):
            with self.subTest(projects=bad):
                self.assertTrue(validate([look_for_rule(projects=bad)]))

    def test_skip_is_a_list_of_one_line_globs_on_an_ignore_rule(self):
        self.assertEqual(validate([ignore_rule(skip=["generated/**"])]), [])
        for bad in ([], "generated/**", [""], ["a\nb"], [" "], [3]):
            with self.subTest(skip=bad):
                self.assertTrue(validate([ignore_rule(skip=bad)]))
        self.assertTrue(validate([look_for_rule(skip=["generated/**"])]))


class Due(Script):
    def write_rules(self, *rules):
        self.rules.write_text(json.dumps(list(rules), indent=2) + "\n", encoding="utf-8")

    def test_a_rule_past_its_date_is_listed_and_kept(self):
        self.write_rules(look_for_rule(), ignore_rule(id="ignore-old", review_by="2026-12-10"))
        old = self.rules.read_bytes()
        code, out, _ = self.run_script("due")
        self.assertEqual(code, 1)
        self.assertEqual(out.splitlines(), ["ignore-old  2026-12-10  12"])
        self.assertEqual(self.rules.read_bytes(), old)
        self.assertIn("ignore-old", [rule["id"] for rule in self.loaded()])

    def test_a_rule_due_today_is_not_listed(self):
        self.write_rules(ignore_rule(review_by="2026-12-11"))
        code, out, _ = self.run_script("due")
        self.assertEqual(code, 0)
        self.assertNotIn("ignore-example", out)

    def test_a_look_for_rule_is_never_listed(self):
        self.write_rules(look_for_rule(review_by="2020-01-01"), look_for_rule(id="boundary-x", kind="boundary",
                                                                             review_by="2020-01-01"))
        code, out, _ = self.run_script("due")
        self.assertEqual(code, 0)
        self.assertNotIn("example", out)

    def test_no_overdue_rule_exits_0(self):
        self.assertEqual(self.run_script("due")[0], 0)
        self.assertFalse(self.log.exists())


if __name__ == "__main__":
    unittest.main()
