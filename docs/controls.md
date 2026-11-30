# The control register

[`controls.json`](../controls.json) lists the security controls this factory helps a company meet, what
it does toward each one, and the files that do it. It's the factory's own
engineering mapping, written in our own words. It isn't a certification, an
assessment or an audit result, and it doesn't say that any company using the
factory meets a control.

Each entry names its evidence: the files and folders that carry the control.
Rename or delete one of them and [`scripts/controls.py`](../scripts/controls.py) `check` fails. The test
suite runs that check on the shipped register, so CI fails too, and the
register can't drift from the code without someone noticing.

## The fields

Each entry is one JSON object.

| Field | Holds |
|---|---|
| `framework` | The framework the control comes from, written the same way in every entry. The factory's own register uses `NIST SP 800-53 Rev. 5` and `OWASP Top 10 for LLM Applications`; a project's uses the framework its company record names, such as `SOC 2`. `check` doesn't validate this name, so copy it from an existing entry |
| `id` | The control's identifier in its framework, such as `AC-5`. For OWASP it's a slug of the risk's name, such as `prompt-injection`, because the numbers differ between editions of the list. An `id` appears once per framework; two frameworks can share one |
| `name` | The control's name, as the framework gives it |
| `status` | One of the six statuses below |
| `summary` | What the factory does toward the control, in a sentence or two |
| `setup` | What a customer does so the control is met. Required when `status` is `configured` |
| `evidence` | A non-empty list of paths, relative to the register's own folder. A folder must end in `/`, a path ending in `/` must be a folder, and no path may resolve outside the register's folder |

## The statuses

| Status | Means |
|---|---|
| `core` | Met as shipped |
| `configured` | Met once a customer does what `setup` says |
| `gap-customer` | Left to the customer's own process |
| `gap-limit` | A limit by design: the factory can reduce the risk but can't close it |
| `enhancement` | Not built yet |
| `na` | Doesn't apply to the factory |

## The commands

```bash
python3 scripts/controls.py check
python3 scripts/controls.py touched origin/main
python3 scripts/controls.py report
python3 scripts/controls.py report --format csv --out report.csv
```

`check` reads the register and prints, for the shipped one:

```text
controls.json: 5 controls, all evidence present
```

It exits 1 and prints one line per problem when a field is missing, a
`status` isn't one of the six, a `configured` entry has no `setup`, or an
`id` repeats within one framework. It does the same for an evidence path that
is missing, names a folder without a trailing `/`, ends in `/` but isn't a
folder, or resolves outside the register's folder. Each line names the entry
by its framework and `id`, or by its place in the file, counted from 1, when
either is missing.

`touched <base>` runs `git diff --name-only --no-renames <base>...HEAD` and
prints the controls whose evidence the branch changed, one `<framework> <id>`
per line in register order, or `none`. A changed file matches an evidence path
that names the same file, or a folder path it sits under. A rename counts as
both names, so the controls of the old path and the new one both show. With no
register it prints `no controls.json` and exits 0. If `git diff` fails, for a
base that doesn't exist, it says why and exits 1.

The review-pr skill runs `touched` in its step 3 and reports what it printed
on a `Controls touched:` line, so a reviewer sees which controls a pull request
moves. See [`skills/review-pr/SKILL.md`](../skills/review-pr/SKILL.md).

`report` prints the register as a report you can hand to whoever checks your
compliance, in Markdown or, with `--format csv`, as CSV. Both formats open and
close with a notice that the report isn't an assessment, a certification or an
audit. The notice is written into the script, and no flag or field changes it.
In Markdown the notice is followed by the date, the register's path from the
top of its repo (its name alone outside one, so no report carries your own
folders), and the commit its folder is at, or `not in git`. Then *What you have to do* lists each
`configured` control with its `setup`, then each `gap-customer` and `gap-limit`
control with its `summary`, in register order, or says `Nothing listed.`. Each
framework then gets a section, in the order it first appears, with its controls
grouped by status in the order of the table above. Each group's heading says
what its status means and how many controls it holds. A group with none is left
out. Each control shows its summary, its setup when it has one, and each
evidence path with the date of the last commit that changed it, or `not in
git`. The CSV has a header row after the notice, then one row per control with
its evidence paths joined by `; `. It has no date, path or commit. In both
formats, each run of whitespace in an entry's text becomes one space, so no
entry can start a line of its own. In the CSV, a cell starting with `=`, `+`,
`-` or `@` gets a `'` in front, so a spreadsheet doesn't run it as a formula. A
register with no controls says `This register lists no controls.` between the
notices and exits 0. A register that `check` fails prints the notice, then what
`check` prints, and exits 1. With no register, `report` prints the notice and
`no controls.json`, and exits 1. A failed run writes no report. `--out <path>`
writes the report to that file and prints only its path. Without it the report
goes to the screen.

For the shipped register, trimmed to two of its five controls, the Markdown
reads:

```markdown
This report is not a compliance assessment, certification or audit, and it does not say that you meet any control. It lists what this factory does toward each control in its register, in the factory's own words. Do your own compliance check, with someone qualified to make it, before you rely on any of it.

Date: 2026-11-29
Register: controls.json
Commit: 2a7787a68fde1edbc56fe576719b7d6634497e61

## What you have to do

- NIST SP 800-53 Rev. 5 AC-5 Separation of duties: Keep auto_merge off, or require approval from someone other than the author in a branch ruleset that applies to admins before turning it on.

## NIST SP 800-53 Rev. 5

### core: Met as shipped (1)

- SA-9 External system services
  - Summary: An approved-tools table records each AI tool's plan and the date it was checked, and the setup check warns about any MCP server it doesn't list.
  - Evidence: steering/data-and-tools.md (2026-11-28)
  - Evidence: scripts/check_setup.py (2026-11-19)

### configured: Met once a customer does what setup says (1)

- AC-5 Separation of duties
  - Summary: The building and reviewing agents are separate, and the loop opens pull requests but doesn't merge while auto_merge is off, its default.
  - Setup: Keep auto_merge off, or require approval from someone other than the author in a branch ruleset that applies to admins before turning it on.
  - Evidence: AGENTS.md (2026-11-25)
  - Evidence: scripts/loop.py (2026-11-29)
  - Evidence: examples/ci/README.md (2026-11-22)
  - Evidence: docs/review-rubric.md (2026-11-16)

This report is not a compliance assessment, certification or audit, and it does not say that you meet any control. It lists what this factory does toward each control in its register, in the factory's own words. Do your own compliance check, with someone qualified to make it, before you rely on any of it.
```

and the CSV reads:

```text
"This report is not a compliance assessment, certification or audit, and it does not say that you meet any control. It lists what this factory does toward each control in its register, in the factory's own words. Do your own compliance check, with someone qualified to make it, before you rely on any of it."
framework,id,name,status,summary,setup,evidence
NIST SP 800-53 Rev. 5,AC-5,Separation of duties,configured,"The building and reviewing agents are separate, and the loop opens pull requests but doesn't merge while auto_merge is off, its default.","Keep auto_merge off, or require approval from someone other than the author in a branch ruleset that applies to admins before turning it on.",AGENTS.md; scripts/loop.py; examples/ci/README.md; docs/review-rubric.md
NIST SP 800-53 Rev. 5,SA-9,External system services,core,"An approved-tools table records each AI tool's plan and the date it was checked, and the setup check warns about any MCP server it doesn't list.",,steering/data-and-tools.md; scripts/check_setup.py
"This report is not a compliance assessment, certification or audit, and it does not say that you meet any control. It lists what this factory does toward each control in its register, in the factory's own words. Do your own compliance check, with someone qualified to make it, before you rely on any of it."
```

Without `--file`, each command finds the git root of the folder you run it
from and reads its own `controls.json` there, or the one in that folder when it
isn't in a git repo, so run from the factory it reads [`controls.json`](../controls.json). Each takes `--file <path>` to
read another register. `touched` runs `git diff` in that register's folder,
and `report` reads the commit and each evidence date there, so a project's
report shows the project's history, not the factory's. For a project cloned under `projects/<name>/`, run from the harness
root:

```bash
python3 scripts/controls.py touched origin/<base> --file projects/<name>/controls.json
```

## A project's register

A project the loop works on can have a register of its own. Copy
[`examples/controls/controls.json`](../examples/controls/controls.json), an empty list, into the root of the
project's repo and commit it there. Choose the `framework` value from
`company/COMPANY.md`, the framework the company is held to. If that file names
none, ask the person whether one applies before you assume there isn't, as
[`steering/compliance.md`](../steering/compliance.md) says. Then add entries as below, with evidence
paths relative to the project's root.

Once the checkout has a register at its root, the loop runs `check` on it after
`test_command` in every build round, using its own copy of
[`scripts/controls.py`](../scripts/controls.py), never the checkout's. The check's output goes after
the tests' output, where the reviewer, the round's `test-output.txt` and the
next build round read it, and a failing check fails the round even when the
tests passed. A register that's a symlink fails unread. The loop also puts `touched`'s output on a `Controls touched:`
line after the diff in the round's review prompt, and in a pull request
review's prompt when that pull request's checkout has a register. A checkout
with no register runs as before: the loop never reads the factory's own
register for it. [`examples/controls/`](../examples/controls/) has the same steps.
## The Controls line and the monthly list

A [`CHANGELOG.md`](../CHANGELOG.md) entry for a change that moves a control carries one more line,
after its description and before `Files:`:

```text
**Controls:** AC-5, prompt-injection
```

It holds the `id` of each control whose evidence the change edits, adds or
removes, or whose status it changes, separated by `, `. Write the bare `id`,
without the framework. The CHANGELOG's own header says the same.

The changelog test, [`tests/test_changelog.py`](../tests/test_changelog.py), fails any id on a
`**Controls:**` line that isn't an `id` in [`controls.json`](../controls.json). The review-pr skill reports a
finding when its `Controls touched:` line isn't `none` and the change's new
entry has no `**Controls:**` line.

`python3 scripts/usage_report.py --review`, the monthly log review, ends with a
`## Controls` section. It prints what `check` prints for the register, then a
blank line, then each entry in the review's 30 days that has a `**Controls:**`
line, as `<date>: <name>: <ids>`, or `None.` when there are none. With no
[`controls.json`](../controls.json) it prints `No controls.json, so no controls to list.` instead,
and the review still counts as done.

## Adding an entry

Add an object to the array with every field the table asks for, point its
`evidence` at the files that actually do the work, and run `check`. Write the
`summary` in your own words. Don't paste a framework's text or a reviewer's
report into it.
