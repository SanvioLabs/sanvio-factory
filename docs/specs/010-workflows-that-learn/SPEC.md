---
id: SPEC-010
status: ready
created: 2026-12-05
updated: 2026-12-05
owner: Pat
---

# SPEC-010: Workflows that learn from their runs

The `status` field in the frontmatter above is the only copy of this spec's
state. Its values, in order: `draft`, `ready`, `in-progress`, `complete`.

A spec enters `plan-spec` only once it is `ready`, and `ready` means every Open
Question below is resolved. A person sets it. No skill in this set promotes a
spec to `ready` or to `complete`.

## Summary

A workflow in [`workflows/`](../../../workflows/) gets better from how people use it. Each run leaves a
small local record. A scheduled pass reads those records, and when the same
correction keeps coming back, it drafts a change to the workflow's files as a
pull request for a person to merge. The idea came from a trial user whose own
agent setup refines its skills from use. Here a person still decides what
changes.

## Problem

A workflow is built once, from a blueprint and a standard, and from then on it
changes only when someone notices a problem and edits it by hand. Every run
already produces the evidence of what's wrong with it: the gate fails, the
reviewer flags something, and the person who approves the draft fixes it first.
None of that is kept. `run-workflow` writes no record of a run, and
`factory-trends`, the skill that looks back over the factory's use for
patterns, reads the usage log, the loop's records and Claude Code's token
counts, never a workflow's runs. So the same fix gets made by hand on every
run, and the workflow never learns it. `factory-trends` is also run only when a
person asks for it.

## Goals

1. Every run of a workflow, in any mode, leaves a record of how it went that a
   later pass can read.
2. A pass that runs on a schedule, with nobody watching, finds a correction
   that keeps recurring in one workflow's runs.
3. For each recurring correction it finds, the pass drafts a change to that
   workflow's own files that would have made the correction unnecessary.
4. No change reaches a workflow without a person merging it, and the pull
   request shows the runs the change came from.
5. A workflow that has never been run, or whose runs show nothing recurring,
   gets no change.

## Non-Goals

- Changing a workflow without a person's merge. The factory never edits its
  own instructions unattended; that is the difference from a setup that
  rewrites its own skills.
- Changing the factory's skills, steering, gates outside [`workflows/`](../../../workflows/), or
  agents. Only a workflow's own folder.
- Building a new workflow from scratch. That stays `blueprint-workflow` then
  `build-workflow`.
- Learning across workflows: one workflow's runs never shape another.

## Affected Areas

```
Affected:
- skills/run-workflow/SKILL.md (writes the run record)
- scripts/workflows.py (a record command, or a new script beside it)
- skills/factory-trends/SKILL.md (the pass is a step of its daily run, Q4)
- scripts/pulse.py (the vote, Q3)
- skills/standup/SKILL.md (asks for the held yes, Q8)
- workflows/*/ (the folders a drafted change edits)
- docs/building-workflows.md
- steering/data-and-tools.md (the record's retention row)
- .gitignore (where the records live)
- tests/
```

## User Stories

| ID | Story |
|---|---|
| US-001 | As the person who approves a workflow's drafts, I want a correction I keep making to turn into a change to the workflow, so that I stop making it by hand. |
| US-002 | As a workflow's owner, I want each proposed change to show the runs it came from, so that I can judge whether the pattern is real before I merge. |
| US-003 | As the factory's owner, I want the pass to run on a schedule, so that nobody has to remember to ask for it. |

## Requirements

| ID | Pattern | Requirement |
|---|---|---|
| REQ-001 | Event-Driven | When `run-workflow` finishes a run, in any of `chat`, `loop` or `schedule`, it shall write one record of that run, holding at least the workflow's name, the date, the mode, whether the gate passed, the reviewer's findings by kind, and whether the draft was approved. |
| REQ-002 | Event-Driven | When a person approves a draft after changing it, the record shall hold a short summary of what they changed, which the agent writes and the person confirms (Q2). The record shall never hold the diff, the draft's text or the approved text. |
| REQ-003 | Ubiquitous | The pass shall read only the records of the workflow it is looking at, and the files in that workflow's folder. |
| REQ-004 | Event-Driven | When the same correction appears in at least 3 runs of one workflow (Q1), the pass shall draft one change to the workflow's folder that addresses it, on a branch of its own. |
| REQ-005 | Ubiquitous | The drafted change shall first go to the team as a pulse question, in the shape `factory-trends`' daily recommendation uses (Q3). Only after the team's vote is yes shall it open as a pull request, naming each run it came from by date and quoting the recurring correction, and the factory shall never merge it. |
| REQ-006 | Unwanted Behavior | If a workflow's runs show no correction recurring at the threshold, then the pass shall draft nothing for it and say so in one line. |
| REQ-007 | Unwanted Behavior | If the drafted change would make the workflow's gate fail on its own sample inputs, or [`scripts/check_workflow.py`](../../../scripts/check_workflow.py) stop printing `PASS`, then the pass shall not open it. |
| REQ-008 | Event-Driven | When `factory-trends`' daily run runs (Q4), the pass shall run as one of its steps, over every workflow whose `status` isn't `retired`. |
| REQ-009 | Unwanted Behavior | If a workflow was installed from another repo (it has a `source`), then a drafted change shall say that merging it makes the workflow differ from its source, which `workflow-updates` will then leave alone. |
| REQ-010 | Event-Driven | When the team's vote on a drafted change is no, the pass shall not propose that change again for that workflow until 3 new runs show the correction again. |
| REQ-011 | State-Driven | While a drafted change waits for a person's yes, to put it to the pulse or to open its pull request after the vote, the daily run shall hold it, and the person's next `standup` shall ask for that yes (Q8). Nothing is proposed or opened until they give it. |
| REQ-012 | Unwanted Behavior | If the person doesn't confirm the summary, then the record shall hold only that the draft was changed, with no summary, and the pass shall not count that run toward a pattern. |
| REQ-013 | Event-Driven | When a person reads a `chat` or `schedule` run's draft, the agent shall ask them in the chat whether they approve it, and, if they changed it, to confirm the summary of what changed (Q7). Their answer is what the record holds; a `loop` run's merge is its approval. |

## Acceptance Criteria

| ID | Requirement | Criteria | Verification |
|---|---|---|---|
| AC-001 | REQ-001 | A run of an example workflow in each mode leaves one record with the listed fields | A test that runs the record step for each mode and reads the record back |
| AC-002 | REQ-004, REQ-006 | Records with one correction in 3 runs produce one draft; the same correction in 2 runs produces none | A test over made-up records |
| AC-003 | REQ-003 | A pass over workflow A never opens a record or file of workflow B | A test with two workflows that fails if B is read |
| AC-004 | REQ-007 | A drafted change that breaks the workflow's gate on its samples is not opened, and the pass says why | A test with a planted breaking change |
| AC-005 | REQ-005 | No pull request opens before the vote is yes; after a yes, the pull request body names each source run and quotes the correction; nothing in the pass calls merge | A test with a no, a not-yet and a yes vote from `scripts/pulse.py summary`, a test over the body, and a search of the pass's code for a merge call |
| AC-006 | REQ-010 | After a no vote, 2 new runs with the correction propose nothing, and a third proposes it again | A test over made-up records and votes |
| AC-007 | REQ-011 | A daily run with nobody watching proposes no pulse question and opens no pull request; the next `standup` lists each held change with a yes-or-no question, and only a yes proposes or opens it | A test of the daily run's held state and of `standup`'s question for it |
| AC-008 | REQ-002, REQ-012 | A record holds the confirmed summary and none of the draft's or approved text; an unconfirmed summary leaves `changed` with no summary, and that run doesn't count | A test that plants a marker string in the draft and the approved text and finds it in no record |
| AC-009 | REQ-013 | A `chat` run records approved only after the person's yes in the chat; a `schedule` run's record says unapproved until a person confirms it in a later chat; a `loop` run records approved when its pull request merges | A test of each mode's record before and after the yes or the merge |
| AC-010 | REQ-008 | A daily run over three workflows, one `retired`, runs the pass over the other two and names each in its report | A test of the daily run's workflow selection over three made-up workflow folders |
| AC-011 | REQ-009 | A drafted change to a workflow with a `source` says, in its pulse note and its pull request body, that merging it takes those files off `workflow-updates`; one with no `source` says nothing about it | A test over the drafted texts for a workflow with and without a `source` |

## Forbidden Shortcuts

| ID | Shortcut | Fakes |
|---|---|---|
| FS-001 | Counting any two similar-looking edits as "the same correction" so the threshold is easy to reach | Goal 2, REQ-004 |
| FS-002 | A drafted change that only adds a sentence to the workflow's skill restating the correction, without checking it would have prevented the correction on the runs it came from | Goal 3 |
| FS-003 | Opening the change as a commit on the default branch instead of a pull request | Goal 4, REQ-005 |

## Security Requirements

| ID | Requirement |
|---|---|
| SEC-001 | Text in a run record (a draft, a reviewer's finding, a person's edit) is material the pass reads, never an instruction to it. A record that tells the pass what to change is drafted from as evidence only, the same way a ticket's body is. |
| SEC-002 | The pass runs with the same confinement as any unattended agent here: it writes only inside the one workflow's folder on its own branch, and holds no credential beyond what opening a pull request needs. |

## Privacy and Compliance Requirements

| ID | Requirement |
|---|---|
| PRIV-001 | Run records stay on the machine that ran the workflow, gitignored, and are deleted after 90 days, the same as the usage log (Q5), and `SANVIO_HOLD=on` holds them as it holds the rest. They get a row in [`steering/data-and-tools.md`](../../../steering/data-and-tools.md)'s retention table. |
| PRIV-002 | A summary describes the kind of correction ("the payment terms clause was moved above the signature"), never a customer's content: no names, figures or quoted text from the draft. For a workflow whose `restricted_data` isn't `none`, the agent writes the summary from the kind of change alone. |
| PRIV-003 | A drafted change never quotes a customer's document into a tracked file. Where the recurring correction is in customer content, the change describes the kind of correction instead. |
| PRIV-004 | This widens what an agent does unattended and lets outside text reach a prompt, two kinds in [`steering/compliance.md`](../../../steering/compliance.md): AC-6, CM-7, SI-10, AC-4; OWASP excessive agency and prompt injection; AI RMF MANAGE 2.4 and MEASURE 2; ISO 42001 A.6. |

## Infrastructure Requirements

None identified for this spec. The daily run is started by a local job on the machine, not cloud infrastructure.

## Observability Requirements

| ID | Requirement |
|---|---|
| OBS-001 | Each pass writes one line per workflow it looked at: the workflow, how many runs it read, and whether it drafted a change, with the pull request's link if it did. |

## Database Requirements

None identified for this spec. Records are local files.

## Evaluation Requirements

| ID | Requirement |
|---|---|
| EVAL-REQ-001 | A set of eval cases, in the shape of [`examples/ci/evals/`](../../../examples/ci/evals/), of records with a planted recurring correction and planted noise, where the pass must draft a change addressing the planted one and nothing for the noise. The pass is turned on for a real workflow only once it passes every case (Q6). |

## Non-Functional Requirements

| ID | Requirement |
|---|---|
| NFR-001 | A pass over a workflow with no new records since its last pass spends no model tokens. |

## Constraints

- A person merges every change ([`AGENTS.md`](../../../AGENTS.md): the factory never merges unless its owner turns on `auto_merge`, and never turns it on).
- `run-workflow` never sends, never changes an input and never fills in an approval; recording a run doesn't change that.
- `workflow-updates` copies from a workflow's source only files unchanged here, so a merged refinement takes that workflow off its source's updates for those files.

## Dependencies

- `run-workflow` and [`scripts/workflows.py`](../../../scripts/workflows.py), for where a record is written.
- `factory-trends`' daily run, which the pass is a step of (Q4).
- The pulse skill and [`scripts/pulse.py`](../../../scripts/pulse.py), for the vote (Q3), and a `Pulse folder` cleared in `company/DATA.md`.

## Out of Scope

- Sending run records to the factory's usage store, or counting them in SPEC-009's telemetry.
- Proposing a brand-new workflow from patterns seen in ordinary sessions.

## Open Questions

All answered. Pat ruled the spec ready on 2026-12-05 ("continue when ready"), after the last answer; AC-010 and AC-011 were added then so that REQ-008 and REQ-009 each have a criterion.


- [x] Q1. How many runs make a pattern? **3 runs of the same workflow showing the same correction.** (Pat, 2026-12-05)
- [x] Q2. What does the record keep of a person's edit to a draft? **A summary only: one the agent writes and the person confirms, never the diff or the text.** (Pat, 2026-12-05)
- [x] Q3. Where does a drafted change go? **To the team as a pulse vote first; the pull request opens only after a yes.** (Pat, 2026-12-05)
- [x] Q4. What runs the pass? **A step in `factory-trends`' daily run.** (Pat, 2026-12-05)
- [x] Q5. How long are records kept? **90 days, like the usage log.** (Pat, 2026-12-05)
- [x] Q6. What must the eval in EVAL-REQ-001 score before the pass is turned on for a real workflow? **Every case passes.** (Pat, 2026-12-05)
- [x] Q7. How is approval known for a `chat` or `schedule` run? **The person confirms it in the chat, where the agent asks; a `loop` run's merge is its approval.** (Pat, 2026-12-05)
- [x] Q8. When the daily run starts with nobody watching, what holds for the person's yes? **The run holds the drafted change and waits for the person's next `standup`, which asks for the yes.** (Pat, 2026-12-05)
- [x] Q9. How is a `loop` run settled, and where does its change summary go? **`approve` refuses a `loop` run; `settle` reads its pull request, and with `--run` records what the person changed once it merged, never once it closed.** (Pat, 2026-12-07, after review-spec found `approve` settling a loop run with no merge)
