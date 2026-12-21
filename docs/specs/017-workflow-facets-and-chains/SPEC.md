---
id: SPEC-017
status: complete
created: 2026-12-19
updated: 2026-12-20
owner: Pat
---

# SPEC-017: Workflow facets and chains

The `status` field in the frontmatter above is the only copy of this spec's
state. Its values, in order: `draft`, `ready`, `in-progress`, `complete`.

A spec enters `plan-spec` only once it is `ready`, and `ready` means every Open
Question below is resolved. A person sets it. No skill in this set promotes a
spec to `ready` or to `complete`.

## Summary

Two things a factory with more than a handful of workflows needs. **Facets**:
each workflow says which team it belongs to and what kind of process it is
(intake, review, scoring, drafting, reporting), from lists the factory
declares, so workflows can be listed and found by either. **Chains**: a
workflow names the workflow that takes its approved output next, so a piece of
work moves through several workflows, each still with its own gate, reviewer
and named approver.

## Problem

[`workflows/`](../../../workflows/) is a flat list. A `workflow.json` has a name, an owner and a
free-text `trigger`, and nothing that groups it: `workflows.py list` prints
every workflow, and a factory with thirty can't show "finance" or "everything
that scores". Pat, 2026-12-19: "i can see business, scoring process, different
processes being used. even chainable".

Work also crosses workflows today by hand. A supplier's terms are reviewed,
then the approved review feeds a payment set-up; an event contact is drafted,
then the approved contact is scored for follow-up. Nothing records that one
follows the other, so a person has to know to start the second, and copy the
first one's output into its inbox.

The Open Factory Spec (read 2026-12-19) has a Blueprint: a graph of stages
with transitions and human gates, routed by a Foreman agent. The factory keeps
its own shape instead (a script decides what's done, and nothing routes by an
agent's judgment), but a chain is the part of that idea that fits: a fixed
hand-off from one approved workflow to the next.

## Goals

1. A factory declares its facets and their allowed values in one file, and
   every workflow carries a value for each required facet.
2. `workflows.py list` filters by any facet, and shows the facets.
3. A workflow names the workflows that take its approved output, and a chain
   is checked whole: each step exists, none loops back, and restricted data
   never flows into a workflow allowed less.
4. When a run in a chain is approved, its output reaches the next workflow's
   inputs, and the next run starts the way that workflow's `runs` allows. Each
   step keeps its own gate, reviewer and approver; nothing skips one.
5. The format stays JSON, as `workflow.json`, `loop.json` and `factory.json`
   are (Pat, 2026-12-19, see *Constraints*).

## Non-Goals

- Declared triggers (schedules, inbox folders, labels, webhooks): the next
  spec, in the order Pat ruled on 2026-12-19.
- Scorers that grade finished runs: after triggers. A workflow whose own job is
  scoring, such as lead scoring, is a `process` facet value here, not a scorer.
- Conditional approvals and conditional branches ("only when over $5,000"):
  after scorers. A chain here hands off on approval only.
- A Foreman agent, or any routing an agent decides.

## Affected Areas

- [`workflows/facets.json`](../../../workflows/facets.json) (new), [`workflows/README.md`](../../../workflows/README.md)
- [`scripts/check_workflow.py`](../../../scripts/check_workflow.py): facets and `next`
- [`scripts/workflows.py`](../../../scripts/workflows.py): `list --facet`, a new `chain` command
- [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py): the hand-off on approval
- [`skills/run-workflow/SKILL.md`](../../../skills/run-workflow/SKILL.md), [`skills/build-workflow/SKILL.md`](../../../skills/build-workflow/SKILL.md), [`skills/blueprint-workflow/SKILL.md`](../../../skills/blueprint-workflow/SKILL.md)
- [`docs/building-workflows.md`](../../../docs/building-workflows.md), the two examples
- [`extensions/workflows/extension.json`](../../../extensions/workflows/extension.json), so a smaller factory gets the same

## User Stories

- As an owner, I list the finance workflows, or every scoring workflow, and see
  who owns each.
- As the person who approves a supplier's terms review, once I approve it the
  payment set-up workflow has it in its inbox, and its owner is told.
- As whoever builds workflows, `check_workflow` tells me my chain loops back,
  or sends a restricted workflow's output into one that isn't.

## Requirements

| ID | Pattern | Requirement |
|---|---|---|
| REQ-001 | Ubiquitous | The factory shall declare its facets in [`workflows/facets.json`](../../../workflows/facets.json): each facet a name, a one-line description, its allowed values each with a one-line description, and whether it is required. |
| REQ-002 | Ubiquitous | The factory shall ship two facets: `function` (the team the work belongs to), required, with the values finance, operations, sales, people, compliance and customer service, and `process` (the kind of work: intake, review, scoring, drafting, reporting), optional. A factory edits the values to its own. |
| REQ-003 | Ubiquitous | A `workflow.json` shall carry `facets`, an object of facet name to one value. |
| REQ-004 | Unwanted | If a workflow lacks a required facet, names a facet the factory doesn't declare, or gives a value not on that facet's list, then `check_workflow.py` shall fail naming the workflow, the facet and the allowed values. |
| REQ-005 | Event-Driven | When `workflows.py list --facet <name>=<value>` is run, the system shall list only the workflows with that value, and `list` shall show each workflow's facets. |
| REQ-006 | Optional | Where a workflow names `next`, a list of one or more workflow names, the system shall treat each as taking this workflow's approved output, and each shall get its own copy. |
| REQ-007 | Unwanted | If a name in `next` isn't a workflow in [`workflows/`](../../../workflows/), is retired, or makes a cycle anywhere in the chain, then `check_workflow.py` shall fail naming the chain. |
| REQ-008 | Unwanted | If a workflow whose `restricted_data` isn't `none` names in `next` a workflow allowed less restricted data, then `check_workflow.py` shall fail naming both. |
| REQ-009 | Event-Driven | When a run of a workflow with `next` is approved, the system shall copy the approved output into each next workflow's `inputs`, under a name that says which workflow and run it came from, and record the hand-off in both workflows' run records. |
| REQ-010 | Event-Driven | When a hand-off lands, the system shall start the next run only as that workflow's `runs` allows: in chat as its `on_handoff` says, for `loop` it opens the issue, for `schedule` it waits for the schedule. |
| REQ-015 | Ubiquitous | The factory shall ship a third, small example workflow that `supplier-terms` names in `next`, with its own facets, gate, reviewer, approver and blueprint, so the chain has a worked example; the workflows extension shall carry it in its default pack. |
| REQ-014 | Optional | Where the receiving workflow sets `on_handoff` to `start`, a hand-off in chat shall start its run at once; where it is `ask` or absent, the system shall ask the person first. Its own approval still comes before anything leaves it. |
| REQ-011 | Unwanted | If a run is not approved, or is approved with `--approved no`, then the system shall hand nothing off. |
| REQ-012 | Event-Driven | When `workflows.py chain <name>` is run, the system shall print the chain through that workflow, each step with its owner, approver and `runs`. |
| REQ-013 | Ubiquitous | `workflow-updates` and the workflows extension shall leave a factory's own [`workflows/facets.json`](../../../workflows/facets.json) as it is, and a workflow updated from its source shall keep the factory's facet values where the source's aren't on the factory's lists, naming each. |

## Acceptance Criteria

| ID | Requirements | Criterion | Check |
|---|---|---|---|
| AC-001 | REQ-001 to REQ-005 | Both examples carry facets; `list --facet function=operations` lists only theirs; a wrong value fails the check naming the allowed ones | [`tests/test_check_workflow.py`](../../../tests/test_check_workflow.py), [`tests/test_workflows_script.py`](../../../tests/test_workflows_script.py) |
| AC-002 | REQ-006 to REQ-008 | A chain with a cycle, a missing step, or a restricted-to-unrestricted step each fails the check | [`tests/test_check_workflow.py`](../../../tests/test_check_workflow.py) |
| AC-003 | REQ-009 to REQ-011, REQ-014 | An approved run's output lands in each next workflow's inputs with its source in the name, and a declined run's doesn't; `on_handoff` absent asks, `start` starts | [`tests/test_workflow_runs.py`](../../../tests/test_workflow_runs.py) |
| AC-004 | REQ-012, REQ-015 | `chain supplier-terms` prints the example chain in order, the third example included, and that example passes `check_workflow.py` | [`tests/test_workflows_script.py`](../../../tests/test_workflows_script.py), [`tests/test_example_workflows.py`](../../../tests/test_example_workflows.py) |
| AC-005 | REQ-013 | An update from a source with other facet values keeps the factory's and names them | [`tests/test_workflow_updates.py`](../../../tests/test_workflow_updates.py) |
| AC-006 | SEC-001, SEC-002, PRIV-001 | A hand-off whose output path leaves the sender's output folder, or whose target leaves the receiver's inputs, is refused and copies nothing; a restricted chain fails the check; the hand-off's record holds names and paths, no content | [`tests/test_workflow_runs.py`](../../../tests/test_workflow_runs.py), [`tests/test_check_workflow.py`](../../../tests/test_check_workflow.py) |

## Forbidden Shortcuts

- A facet value accepted because it's close to one on the list. Exact match only.
- A hand-off on anything but a recorded approval.
- Starting a next run that its own `runs` doesn't list.

## Security Requirements

- SEC-001: A hand-off copies files only from the approved run's output folder into the next workflow's inputs folder, both inside [`workflows/`](../../../workflows/), and refuses a path that leaves them.
- SEC-002: A chain never moves restricted data into a workflow that doesn't declare it (REQ-008), and a `schedule` workflow still refuses restricted data as it does today.

## Privacy and Compliance Requirements

- PRIV-001: The run record of a hand-off names the workflows, the run and the file, never the file's content, as run records do today.

## Constraints

- **JSON, not YAML.** Pat asked on 2026-12-19 whether YAML would be better. It
  stays JSON: the factory's scripts are standard-library Python and read JSON
  with no install, the extensions hash `factory.json` in one canonical form,
  every existing workflow is a `workflow.json` already, and YAML reads some
  bare values as types (`no` as false, `1.10` as a number), which is the kind
  of quiet misread a gate shouldn't rest on. YAML stays at the Open Factory
  Spec import and export edge only, where the skeleton's SPEC-002 already uses
  PyYAML.
- Standard library only.

## Dependencies

- SPEC-010 (workflows that learn): a drafted change to a workflow keeps its
  facets and `next`.
- The skeleton's SPEC-003: the workflows extension picks up `facets.json` and
  the new commands with an `extension.json` update.

## Out of Scope

- Grouping in the factory floor's Workflows view. A follow-up once `list`
  shows facets.
- Chains across factories.

## Open Questions

Answered by Pat, 2026-12-19:

- [x] Q1. Facets to ship: `function`, required, and `process`, optional.
- [x] Q2. `function`'s starting values: finance, operations, sales, people, compliance, customer service.
- [x] Q3. A hand-off in chat asks the person first by default, and each workflow can set that otherwise (`on_handoff`, REQ-014).
- [x] Q4. One workflow can hand off to several, each getting its own copy.
- [x] Q5. The chain's worked example is a third, small example that one of the two existing examples hands off to (REQ-015).

Every question is answered. Set `ready` by Pat, 2026-12-19 ("go").
