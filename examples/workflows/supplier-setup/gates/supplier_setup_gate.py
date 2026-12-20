#!/usr/bin/env python3
"""Supplier set-up gate: refuses a set-up checklist that doesn't trace to its approved review.

Run from the workflow's folder:

    python3 gates/supplier_setup_gate.py <output.md>

Prints PASS and exits 0, or prints each problem and exits 1. Standard library
only, Python 3.9+.

A checklist is Markdown with `sources:` (the approved terms review, a path
inside this folder, such as sample/inputs/... or a hand-off's inbox/...) and
`standard:` in its frontmatter. It cites a line of the review as
`<review>.md, S4`. The review is read as text: its own frontmatter names files
in the supplier-terms folder, and this gate never follows them. The gate checks:

- the sources and the standard exist inside this folder, and every source's
  Approved by: line is filled in: only an approved review is set up
- every rule in the standard has a line, every cited rule is in the standard,
  and every rule line cites a line of the review
- every cited review line exists, in a file the checklist names as a source
- every rule the review marks Not met is cited under Open
- every date and every $ amount appears in a source
- no template text is left in, nothing is written to the supplier, and the
  approval lines are there and blank

From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory
"""
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent
RULE = re.compile(r"^C(\d+)\.", re.M)
RULE_LINE = re.compile(r"^- C(\d+)\b.*$", re.M)
CITED_RULE = re.compile(r"\bC(\d+)\b")
CITED_REVIEW = re.compile(r"([\w./-]+\.md), S(\d+)\b")
REVIEW_RULE = re.compile(r"^- S(\d+), (Met|Not met)\b", re.M)
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
AMOUNT = re.compile(r"\$(\d[\d,]*(?:\.\d+)?)")
TO_SUPPLIER = re.compile(r"^(Dear |To:|Subject:)", re.M)


def split(text):
    """(the frontmatter's key: value pairs, the body). No frontmatter gives ({}, text)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    fields = {}
    for i, line in enumerate(lines[1:], 1):
        if line.strip() == "---":
            return fields, "\n".join(lines[i + 1:])
        key, sep, value = line.partition(":")
        if sep:
            fields[key.strip()] = value.strip()
    return {}, text


def number(text):
    try:
        return Decimal(text.replace(",", ""))
    except InvalidOperation:
        return None


def section(body, title):
    match = re.search(r"^## {}\s*$(.*?)(?=^## |\Z)".format(re.escape(title)), body, re.M | re.S)
    return match.group(1) if match else ""


def review_rules(text):
    """{rule number: Met or Not met} for each rule line of a terms review."""
    return {n: verdict for n, verdict in REVIEW_RULE.findall(split(text)[1])}


def check_approved(texts):
    """Every source review is signed: its Approved by: line names someone."""
    problems = []
    for source, text in texts.items():
        approved = re.search(r"^Approved by:(.*)$", split(text)[1], re.M)
        if not approved or not approved.group(1).strip():
            problems.append("{} isn't approved: its Approved by: line is blank, and only an approved review is "
                            "set up".format(source))
    return problems


def check_rules(body, standard_text):
    rules = RULE.findall(standard_text)
    cited = set(CITED_RULE.findall(body))
    problems = ["cites C{}, which isn't in the standard".format(n) for n in sorted(cited - set(rules), key=int)]
    problems += ["C{} has no line in the checklist".format(n) for n in rules if n not in cited]
    for match in RULE_LINE.finditer(section(body, "Steps")):
        if not CITED_REVIEW.search(match.group(0)):
            problems.append("the line for C{} cites no line of the review".format(match.group(1)))
    return problems


def check_citations(body, texts, reviews):
    problems = []
    for source, rule in CITED_REVIEW.findall(body):
        if source not in texts:
            problems.append("cites {}, which isn't in its sources".format(source))
        elif rule not in reviews[source]:
            problems.append("cites S{} of {}, which has no S{}".format(rule, source, rule))
    return problems


def check_open(body, reviews):
    """Every rule a review marks Not met is cited under Open."""
    problems = []
    listed = section(body, "Open")
    for source, rules in reviews.items():
        for rule in sorted((n for n, verdict in rules.items() if verdict == "Not met"), key=int):
            if not re.search(re.escape("{}, S{}".format(source, rule)) + r"(?!\d)", listed):
                problems.append("S{} is Not met in {}, and the checklist doesn't list it under Open".format(
                    rule, source))
    return problems


def check_values(body, source_text):
    """Every date and every amount is one a source gives."""
    problems = []
    for date in sorted(set(DATE.findall(body))):
        if date not in source_text:
            problems.append("date {} isn't in the review".format(date))
    known = {number(a) for a in AMOUNT.findall(source_text)} - {None}
    for amount in AMOUNT.findall(body):
        if number(amount) not in known:
            problems.append("amount ${} isn't in the review".format(amount))
    return problems


def check_approval(body):
    if TO_SUPPLIER.search(body):
        problems = ["the checklist writes to the supplier, and it never drafts or sends a message to one"]
    else:
        problems = []
    approved = re.search(r"^Approved by:(.*)$", body, re.M)
    dated = re.search(r"^Date:(.*)$", body, re.M)
    if not approved or not dated:
        return problems + ["no approval lines: it ends with Approved by: and Date:"]
    for match in (approved, dated):
        if match.group(1).strip():
            problems.append("approval line filled in: {}".format(match.group(0).strip()))
    return problems


def inside(name):
    """The file name names in this folder, or None when it's missing or outside the folder."""
    path = (FOLDER / name).resolve()
    if FOLDER not in path.parents:
        return None
    return path if path.is_file() else None


def check(path):
    """Every problem with this output. An empty list means it passes."""
    text = Path(path).read_text(encoding="utf-8")
    fields, body = split(text)
    problems = []
    for line_number, line in enumerate(text.splitlines(), 1):
        if "{{" in line:
            problems.append("line {}: template text left in: {}".format(line_number, line.strip()))

    sources = [s.strip() for s in fields.get("sources", "").split(",") if s.strip()]
    if not sources:
        problems.append("no sources: line in the frontmatter")
    texts = {}
    for source in sources:
        found = inside(source)
        if found:
            texts[source] = found.read_text(encoding="utf-8")
        else:
            problems.append("source not found in this folder: " + source)
    reviews = {source: review_rules(text) for source, text in texts.items()}
    problems += check_approved(texts)

    standard = fields.get("standard", "")
    if not standard:
        problems.append("no standard: line in the frontmatter")
    elif not inside(standard):
        problems.append("standard not found in this folder: " + standard)
    else:
        problems += check_rules(body, inside(standard).read_text(encoding="utf-8"))

    problems += check_citations(body, texts, reviews)
    problems += check_open(body, reviews)
    problems += check_values(body, "\n".join(texts.values()))
    problems += check_approval(body)
    return list(dict.fromkeys(problems))


def main(argv):
    if len(argv) != 1:
        print("usage: python3 gates/supplier_setup_gate.py <output.md>")
        return 1
    if not Path(argv[0]).is_file():
        print("no such file: " + argv[0])
        return 1
    problems = check(argv[0])
    for problem in problems:
        print(problem)
    if problems:
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
