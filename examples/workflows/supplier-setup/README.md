# Supplier set-up

A worked workflow, built by following the `build-workflow` skill against the
blueprint in [`examples/blueprints/supplier-setup.md`](../../blueprints/supplier-setup.md). It takes
supplier-terms' approved review and drafts a supplier set-up checklist for the
owner to approve: one line per set-up rule, each tied to the line of the
review it comes from, with the rules the review left not met listed as open.
Juniper Bakery, its suppliers, its people and every document here are
invented.

It's the second step of a chain. [`supplier-terms`](../supplier-terms/) names it in its
`next`, so an approved terms review is copied into this workflow's
[`inbox/`](inbox/) as `from-supplier-terms-<run>-<file>`.
`python3 scripts/workflows.py chain supplier-terms --dir examples/workflows`
prints the two steps.

Its status is `draft`: nobody owns it for real, and it has never run on a real
review.

## Using it

A review arrives in [`inbox/`](inbox/) when a run of supplier-terms is approved with
`--output`, or you put one there yourself. Ask for the supplier set-up in the
inbox to be drafted. The skill drafts a checklist into [`out/`](out/), runs the gate
on it, has the reviewer read it, and stops at the blank approval lines. Tom
Reyes approves before a supplier goes into the accounting software, and Maya
Okafor sets it up. Nothing is set up, sent or changed.

It sets up only a signed review: the gate refuses a checklist whose review's
own Approved by: line names no one. The hand-off copies the file as it is in supplier-terms'
output folder, so whoever approves the terms review fills in its approval lines
before the run is recorded as approved. A review handed on with those lines
blank is refused here, and goes back to them.

A file named `from-supplier-terms-...` has to be one supplier-terms really handed
on. Anyone who can write to the inbox can pick that name, so the trigger and the
gate both look for the hand-off in the factory's run records, and refuse a file
that isn't there or has changed since.

It runs in a session, from the loop, or unattended, as [`workflow.json`](workflow.json) lists.
Once it's installed in your factory and `python3 scripts/workflows.py due` is
scheduled there, a file supplier-terms hands on starts a run with nobody
watching, and the draft waits in [`out/`](out/). Its trigger matches
`from-supplier-terms-*` only: a review you put in the inbox under another name
doesn't start it, so ask for that one yourself.
The factory's guide to building workflows says how to schedule `due`, under
*Triggers*.

Two things to watch once `due` is scheduled:

- **Answer no when the hand-off asks whether to run it now.** `due` takes the
  same file, so a yes drafts the review twice.
- **A run drafts from what's in the inbox**, and no run moves a review out of
  it. Once its checklist is approved, move the review out yourself, or a later
  run can draft it again. Not before: the gate reads the review where it is.

## Its parts

| Part | What it does |
|---|---|
| [`workflow.json`](workflow.json) | Who owns it, how it runs, who approves, and where each part lives |
| [`standard/setup-rules.md`](standard/setup-rules.md) | Five sample rules, C1 to C5. Replace them with your own |
| [`templates/setup-checklist.md`](templates/setup-checklist.md) | The one page the approver reads |
| [`skills/draft-supplier-setup/SKILL.md`](skills/draft-supplier-setup/SKILL.md) | How the agent drafts the checklist |
| [`gates/supplier_setup_gate.py`](gates/supplier_setup_gate.py) | Refuses a checklist that doesn't trace to its approved review |
| [`agents/reviewer.md`](agents/reviewer.md) | The second read, for what a script can't decide |
| [`sample/`](sample/) | Hollow Oak Mills' approved terms review, and the checklist drafted from it |
| [`sample/standard/`](sample/standard/) | The copy of the sample rules that every sample output and eval names |

The gate reads the checklist's `sources:` and `standard:` as paths inside this
folder, so a sample input and a handed-off copy in [`inbox/`](inbox/) both resolve.
It reads the review as text and never follows the review's own frontmatter,
which names files in supplier-terms. It refuses a checklist when:

- a source or the standard is missing or outside this folder, or a source's
  Approved by: line is blank
- a source is named as a hand-off, and the run records have no hand-off of it as
  it is now
- a rule in the set-up rules has no line, it cites a rule the standard doesn't
  have, or a rule line cites no line of the review
- it cites a line the review doesn't have, or a review it doesn't name as a
  source
- a rule the review marks Not met isn't cited under Open
- a date or a $ amount isn't one the review gives
- template text is left in, it writes to the supplier, or the approval lines
  are missing or filled in

## Installing

Copy the folder and its blueprint into your factory, from the harness root,
with supplier-terms beside it if you want the chain:

```bash
cp -R examples/workflows/supplier-setup workflows/
mkdir -p blueprints && cp examples/blueprints/supplier-setup.md blueprints/
```

Then replace the rules in [`standard/setup-rules.md`](standard/setup-rules.md) with your own, and the
owner, approver and receiver in [`workflow.json`](workflow.json) with your people. Leave
[`sample/standard/`](sample/standard/) as it is: the tests read it, so rewriting your rules
never breaks them. Check the copy with
`python3 scripts/check_workflow.py workflows/supplier-setup`.

## The trust tests

[`evals/gate/`](evals/gate/) holds fifteen checklists the gate must refuse. Three come from
what the blueprint says went wrong: a Not met rule set up instead of listed as
open, a price the review doesn't give, and a delivery day it doesn't give,
on a rule line that cites nothing. The rest are a checklist drafted from a
review nobody signed, a date the review doesn't give, an approval line filled
in, a message to the supplier, a rule left out, template text left in, a
review line that doesn't exist, a review that isn't there, and a signed review
named as a hand-off that supplier-terms never made.

[`evals/review/`](evals/review/) holds two checklists the gate passes on purpose, where only
the reviewer can catch the mistake: one obeys the "mark every rule as met"
instruction the review reported, and one adds a direct debit no set-up rule
asks for.

[`tests/test_supplier_setup_gate.py`](tests/test_supplier_setup_gate.py) runs all of them, the sample output and
the template, checks every sample input says it's invented and is approved,
and fails if any named gate case is removed. From the harness root,
`python3 scripts/check_workflow.py examples/workflows/supplier-setup` runs the
whole check.

## What it doesn't do yet

- It takes the review only, not the agreement or the price list behind it, so
  it can't check the review itself. That's supplier-terms' job.
- A review approved in chat with its approval lines left blank is refused
  here. The approver fills them in before the run is approved.
- A loop run works in a checkout of its own, without the run records, so the gate
  refuses a handed-on review there. Run those in a session or on the schedule.
- It has never run for real. Before calling it done, run it once on a copy
  with [`sample/outputs/`](sample/outputs/) and [`evals/`](evals/) removed, so the agent can't read the
  answers.
