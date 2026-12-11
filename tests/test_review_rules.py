"""Run with: python3 -m unittest discover -s tests

review-rules.json holds the review rules the prose states, each copied word for word
from one section of one file. These tests hold the file to its shape, and fail when
a rule's heading or words drift from the prose it was copied from.
"""
import copy
import datetime
import json
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "review-rules.json"

KINDS = ("look-for", "ignore", "boundary")
ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
HEADING = re.compile(r"^(#{1,6}) (.+?)\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")
IGNORE_LIMIT = 500


def validate(rules):
    """The problems with the rules' shape, as a list of strings. Empty when it holds."""
    if not isinstance(rules, list):
        return ["the rules are not a list"]
    problems = []
    seen = set()
    for n, rule in enumerate(rules):
        where = "rule {}".format(n)
        if not isinstance(rule, dict):
            problems.append(where + ": not an object")
            continue
        rid = rule.get("id")
        if not isinstance(rid, str) or not ID.match(rid):
            problems.append(where + ": id missing or not kebab-case")
        else:
            where = rid
            if rid in seen:
                problems.append(where + ": id used twice")
            seen.add(rid)
        kind = rule.get("kind")
        if kind not in KINDS:
            problems.append(where + ": kind {!r} is not one of {}".format(kind, ", ".join(KINDS)))
        text = rule.get("text")
        if not isinstance(text, str) or not text.strip():
            problems.append(where + ": text missing")
        source = rule.get("source")
        if not (isinstance(source, dict)
                and isinstance(source.get("file"), str) and source["file"].strip()
                and isinstance(source.get("heading"), str) and source["heading"].strip()):
            problems.append(where + ": source needs a file and a heading")
        if kind == "ignore":
            reason = rule.get("reason")
            if not isinstance(reason, str) or not reason.strip():
                problems.append(where + ": an ignore rule needs a reason")
            date = rule.get("date")
            if not valid_date(date):
                problems.append(where + ": an ignore rule needs a date as YYYY-MM-DD")
            if isinstance(text, str) and len(text) > IGNORE_LIMIT:
                problems.append(where + ": an ignore rule's text is over {} characters".format(IGNORE_LIMIT))
    return problems


def valid_date(value):
    if not isinstance(value, str) or not DATE.match(value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _headings_with_lines(path):
    """(line index, level, text) for each heading outside a fenced code block."""
    found = []
    in_fence = False
    for i, line in enumerate(Path(path).read_text().splitlines()):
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
    lines = Path(path).read_text().splitlines()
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
    """The rules whose heading or words no longer match the prose they name."""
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
        self.rules = json.loads(RULES.read_text())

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


class Drift(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "prose.md").write_text(PROSE)
        (self.root / "other.md").write_text(OTHER)

    def test_the_example_holds(self):
        self.assertEqual(drift(self.root, [look_for_rule()]), [])

    def test_wrapped_lines_still_match(self):
        rule = look_for_rule(text="The first rule says what to check. The second says more.")
        self.assertEqual(drift(self.root, [rule]), [])

    def test_a_renamed_heading_fails(self):
        (self.root / "prose.md").write_text(PROSE.replace("## Alpha", "## Alpha renamed"))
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

    def test_a_line_in_a_code_fence_is_not_a_heading(self):
        found = headings(self.root / "prose.md")
        self.assertEqual(found, ["Title", "Alpha", "Beta"])
        self.assertIsNone(section(self.root / "prose.md", "not a heading"))

    def test_a_section_stops_at_the_next_heading_of_its_level(self):
        body = section(self.root / "prose.md", "Alpha")
        self.assertIn("The second says more.", body)
        self.assertNotIn("Only in beta.", body)


if __name__ == "__main__":
    unittest.main()
