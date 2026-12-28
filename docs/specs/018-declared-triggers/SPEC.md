---
id: SPEC-018
status: complete
created: 2026-12-21
updated: 2026-12-21
owner: Pat
---

# SPEC-018: Declared triggers for workflows

The `status` field in the frontmatter above is the only copy of this spec's
state. Its values, in order: `draft`, `ready`, `in-progress`, `complete`.

A spec enters `plan-spec` only once it is `ready`, and `ready` means every Open
Question below is resolved. A person sets it. No skill in this set promotes a
spec to `ready` or to `complete`.

## Summary

A workflow says what starts it in a form a script can read, not only in a
sentence. `workflow.json` gains `triggers`: a schedule, or new files in its
inbox. One command, `workflows.py due`, reads every workflow's triggers and
starts the runs that are due, so a factory needs one cron or launchd entry
however many workflows it has, rather than one per workflow set up by hand.
Each run started this way is a `schedule` run, with everything that already
means: nobody watching, it stops at the approval lines, and a workflow that
touches restricted data never runs that way.

## Problem

A `workflow.json`'s `trigger` is a sentence for people: "A new or renewed
supplier agreement arrives". Nothing reads it. A workflow whose `runs` lists
`schedule` is started by "cron, launchd or a CI job"
([`skills/run-workflow/SKILL.md`](../../../skills/run-workflow/SKILL.md)), which a person sets up by
hand for each workflow, outside the factory, where `check-workflow` can't see
it and nothing records it. A factory with twenty scheduled workflows has twenty
entries in a crontab nobody reviews, and a workflow whose schedule was never
set up looks the same as one that runs.

The Open Factory Spec has Automations for this, started by events, cron and
filters. We take the declared part, and keep our rule that a script, not an
agent, decides what runs.

## Goals

1. A workflow declares when it runs, and `check-workflow` checks the
   declaration.
2. One command starts every run that's due, and says what it started and why.
3. A run started by a trigger is a `schedule` run, refused for restricted data
   as today.
4. A person can see every workflow's triggers, and when each last fired,
   without reading a crontab.

## Non-Goals

- Webhooks, or anything that needs a server listening.
- Slack, email or GitHub events as triggers. The loop's `loop-ready` label
  already starts loop runs.
- Retrying a failed run, or alerting on one. A run that fails its gate is
  recorded as now.
- Installing the cron or launchd entry. The docs give the one line to add.

## Affected Areas

- [`scripts/check_workflow.py`](../../../scripts/check_workflow.py): `triggers`
- [`scripts/workflows.py`](../../../scripts/workflows.py): `due`, and `list` showing triggers
- [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py): what `due` reads to know a trigger already fired
- [`skills/run-workflow/SKILL.md`](../../../skills/run-workflow/SKILL.md), [`skills/build-workflow/SKILL.md`](../../../skills/build-workflow/SKILL.md)
- [`docs/building-workflows.md`](../../../docs/building-workflows.md), one example
- [`extensions/workflows/extension.json`](../../../extensions/workflows/extension.json), so a smaller factory gets the same

## User Stories

| ID | Story |
|---|---|
| US-001 | As a workflow's owner, I want to say "every weekday at 7" in the workflow itself, so that whoever reviews the workflow sees when it runs. |
| US-002 | As the person who runs the factory, I want one scheduled job to start every due workflow, so that I don't keep a crontab line per workflow. |
| US-003 | As an approver, I want a drafted run waiting for me when a file lands in the inbox, without someone having to start it. |

## Terms

| Term | Means |
|---|---|
| **Trigger** | One entry in `triggers`: a `schedule` or an `inbox` |
| **Due** | A trigger whose time has come, or whose inbox holds a file no earlier `due` has taken, since it last fired |
| **Fired** | `due` started a run for it, recorded with the trigger that started it |

## How it works

```json
"runs": ["chat", "schedule"],
"trigger": "Each weekday morning, and whenever a new agreement lands in the inbox",
"triggers": [
  {"schedule": "weekdays 07:00"},
  {"inbox": "*.pdf"}
]
```

A cron or launchd entry runs `python3 scripts/workflows.py due` every few
minutes. For each workflow whose `runs` lists `schedule`, it reads the
triggers and the run records, and starts a `schedule` run for each trigger
that's due, through the same path `run-workflow --as schedule` takes. It prints
one line per run it started, naming the trigger. `--dry-run` prints them
without starting anything.

## Requirements

| ID | Pattern | Requirement |
|---|---|---|
| REQ-001 | Ubiquitous | A `workflow.json` may carry `triggers`, a list of objects, each with exactly one of `schedule` or `inbox`. `trigger`, the sentence, stays, and says the same thing for people. |
| REQ-002 | Ubiquitous | A `schedule` shall be a day set and a time, in the forms the docs list (`daily HH:MM`, `weekdays HH:MM`, `mon,wed HH:MM`, `hourly :MM`), read in the machine's local time zone. |
| REQ-003 | Ubiquitous | An `inbox` shall be a glob matched against file names in the workflow's `inputs` folder, never a path outside it. |
| REQ-004 | Unwanted | If `triggers` is present and `runs` doesn't list `schedule`, or a trigger is malformed, then `check_workflow.py` shall fail naming the trigger. |
| REQ-005 | Unwanted | If a workflow's `restricted_data` isn't `none`, then `check_workflow.py` shall fail on any `triggers`, since a triggered run is a `schedule` run. |
| REQ-006 | Event-Driven | When `workflows.py due` runs, it shall start one `schedule` run per due trigger, through the same checks and path as `run-workflow --as schedule`, and print one line per run naming the workflow and trigger. |
| REQ-007 | Ubiquitous | A run started by `due` shall be recorded with the trigger that started it, and a trigger shall not fire again for the same scheduled time or the same inbox file. |
| REQ-008 | Event-Driven | When `workflows.py due --dry-run` runs, it shall print what it would start and start nothing. |
| REQ-009 | Ubiquitous | `workflows.py list` shall show each workflow's triggers and when each last fired. |
| REQ-010 | Unwanted | If a run is already in progress for a workflow, then `due` shall not start another for it, and shall say so. |

## Acceptance Criteria

| ID | Requirements | Criterion | Check |
|---|---|---|---|
| AC-001 | REQ-001 to REQ-005 | A well-formed `triggers` passes; each malformed form, a missing `schedule` in `runs`, and restricted data each fail naming the trigger | [`tests/test_check_workflow.py`](../../../tests/test_check_workflow.py) |
| AC-002 | REQ-006, REQ-007, REQ-010 | With the clock and the records answered for it, `due` starts a run at its time, not again for the same time, one run taking every new file for a due inbox trigger, and none while one is in progress | [`tests/test_workflows_script.py`](../../../tests/test_workflows_script.py) |
| AC-003 | REQ-008, REQ-009 | `--dry-run` starts nothing; `list` shows triggers and last-fired times | [`tests/test_workflows_script.py`](../../../tests/test_workflows_script.py) |
| AC-004 | REQ-001 | One example workflow carries `triggers`, and passes `check_workflow.py` | [`tests/test_example_workflows.py`](../../../tests/test_example_workflows.py) |

## Forbidden Shortcuts

- An agent deciding whether a trigger is due. `due` is a script.
- A second run path for triggered runs. `due` goes through what
  `run-workflow --as schedule` already checks.
- Reading `trigger`, the sentence, to infer a schedule.

## Security Requirements

- A triggered run is unattended: the existing `schedule` rules hold, and
  restricted data never runs that way (REQ-005).
- An `inbox` glob can't name a path outside the workflow's `inputs` (REQ-003),
  and `due` starts nothing for a workflow whose `inputs` holds a link.
- An unattended run can't record a person's answer, hand its draft on or start
  another run. The scripts refuse it, whatever the agent was told.
- One workflow starts at most 24 inbox runs in any 24 hours.

## Privacy and Compliance Requirements

No new data. The gateway's call-log line names the trigger that started a run,
in its request id, and the run's record has the same run id.

## Constraints

- Standard library only, Python 3.9+, Linux, macOS and Windows.
- No daemon: `due` runs and exits.

## Dependencies

- SPEC-017: `runs`, the run records, `workflows.py`.

## Out of Scope

- Webhooks, chat or tracker events.
- Time zones other than the machine's.

## Open Questions

Every question is answered. Set `ready` by Pat, 2026-12-21 ("merge when ready").

- [x] Q1. Trigger kinds to ship first: `schedule` and `inbox` (REQ-001 to REQ-003).
- [x] Q2. One cron or launchd entry runs `workflows.py due`, which runs and
  exits (REQ-006); the loop doesn't take on a second job.
- [x] Q3. A file landing in the inbox counts as unattended, like a schedule:
  a workflow that touches restricted data can't declare `triggers` (REQ-005).
- [x] Q4. The `trigger` sentence stays beside `triggers`, for people; the docs
  say the two must say the same thing (REQ-001).
