---
id: SPEC-019
status: ready
created: 2026-12-29
updated: 2026-12-29
owner: Pat
---

# SPEC-019: Metric mode

The `status` field in the frontmatter above is the only copy of this spec's
state. Its values, in order: `draft`, `ready`, `in-progress`, `complete`.

A spec enters `plan-spec` only once it is `ready`, and `ready` means every Open
Question below is resolved. A person sets it. No skill in this set promotes a
spec to `ready` or to `complete`.

## Summary

A second way for the loop to work an issue: instead of building what the
ticket describes until the tests and the reviewer pass, it improves one number.
Each try changes one thing, the loop measures the number with a command the
factory's owner set, keeps the change if the number got better and the tests
still pass, and undoes it otherwise, logging every try. It runs unattended,
overnight if allowed, and ends with one pull request a person reviews.

## Problem

The loop builds issues: a person writes what should exist, and the loop makes
it. Some work isn't shaped like that. "Make the test suite faster", "make the
bundle smaller", "raise this eval's score" have no plan to write up front; the
way to get there is to try many small changes and keep the ones that measure
better. Today that takes a person running the agent try by try, or an issue per
guess. Karpathy's autoresearch (public, `karpathy/autoresearch`) shows the
pattern working: a fixed five-minute measurement, keep or discard, about 100
tries a night, steered by one `program.md`. Pat asked for it in the factory on
2026-12-29.

## Goals

1. An issue can ask the loop to improve one named metric rather than to build a change.
2. Every try is measured by a command the factory's owner set, never one an issue or an agent supplied.
3. A try is kept only when the metric improves and the project's tests still pass; every other try is undone.
4. Every try, kept or not, is recorded with its number, so a person can see what was tried and what moved it.
5. The run stops on its own at a limit the owner set, and ends in one pull request that a person merges or closes.

## Non-Goals

- Merging. Metric mode opens a pull request and stops, like every other run. `auto_merge` doesn't apply to it.
- Choosing the metric or writing the measurement. A person does both.
- Running a measurement that needs a GPU, a paid service or production data. The command runs where the loop runs, on what the loop already has.
- Replacing the issue loop. An issue without the metric marker is built as today.

## Affected Areas

```
Affected:
- scripts/loop.py (picking the issue, the try loop, keep and undo, the record, the stop limits, the pull request)
- loop.json (where the owner declares each metric and its command)
- .claude/hooks/guard.py and the engine guards (kiro_guard.py, opencode_guard.py, copilot_guard.py, goose_guard.py) (keeping a try's agent off the files the metric depends on)
- scripts/dashboard_data.py and examples/mods/factory-floor/ (OBS-002)
- projects/README.md (a project's `metrics` in its own loop.json)
- HOW-IT-WORKS.md, README.md, skills/loop-control/SKILL.md, steering/tickets.md
- tests/test_loop.py
```

## User Stories

| ID | Story |
|---|---|
| US-001 | As the person who runs the factory, I want to name a metric and the command that measures it once, so that any issue can ask the loop to improve it without me trusting a command in an issue body. |
| US-002 | As the person who writes the issue, I want to say which metric to improve and which files may change, so that the loop works on the right thing and nothing else. |
| US-003 | As the person who reviews the result, I want one pull request with only the kept changes and a table of every try, so that I can judge the result without replaying the night. |

## Requirements

Rows REQ-001 to REQ-008 follow from what was asked and from rules the loop
already keeps. REQ-009 to REQ-014 carry Pat's answers to the open questions,
2026-12-29.

| ID | Pattern | Requirement |
|---|---|---|
| REQ-001 | Ubiquitous | The system shall take the measurement command for a metric only from the factory's `loop.json` (or a project's, for a project), never from an issue, a comment or an agent's output. |
| REQ-002 | Event-Driven | When a try's measured value is better than the best kept value by the metric's direction and the project's test command exits 0, the system shall commit the try on the run's branch. |
| REQ-003 | Unwanted Behavior | If a try's measurement fails, times out, prints no value the metric can read, or doesn't improve the best kept value, or the test command fails, then the system shall restore the branch to the last kept commit and leave the worktree with no changes. |
| REQ-004 | Ubiquitous | The system shall record every try, kept or not, with its number, its measured value, whether it was kept, why not, and its cost, in the issue's `.loop/issue-N/` folder. |
| REQ-005 | Event-Driven | When the run reaches the first of its stop limits, the system shall stop trying, and open one pull request with the kept commits if at least one was kept, or comment on the issue with the record if none was. |
| REQ-006 | Ubiquitous | The system shall never merge a metric-mode pull request, whatever `auto_merge` says. |
| REQ-007 | Event-Driven | When metric mode starts, the system shall measure the base before any try and use that value as the first best kept value. |
| REQ-008 | Unwanted Behavior | If an issue names a metric that no `loop.json` declares, then the system shall block the issue with a comment naming the metrics that are declared. |
| REQ-009 | Event-Driven | When an issue labelled with the ready label has a `## Metric` section naming a metric, the system shall work it in metric mode; an issue without that section is built as today. |
| REQ-010 | Ubiquitous | The system shall read each metric from a `metrics` object in `loop.json`, keyed by name, each with `command`, `direction` (`lower` or `higher`), `pattern` (a regular expression with one group that captures the number), `timeout_seconds` (300 when absent), `min_change` (0 when absent) and `protect` (paths a try may never change). |
| REQ-011 | Ubiquitous | The system shall measure the base three times and use the median as the first best kept value, and measure each try once. A try improves the metric only when it beats the best kept value by more than `min_change`. |
| REQ-012 | State-Driven | While a metric-mode run is working, the system shall stop at the first of: `max_tries` tries (30 when absent), the issue's `max_issue_cost_usd` counted across every try, or the loop's `--for` limit. |
| REQ-013 | Event-Driven | When the run stops with at least one kept try, the system shall have the reviewer read the final diff once before the pull request, and put its verdict and findings on the pull request without undoing any try. |
| REQ-014 | Ubiquitous | The system shall give each try's agent the record so far: each earlier try's value, whether it was kept, and a one-line summary of what it changed, but no diffs. |

## Acceptance Criteria

| ID | Requirement | Criteria | Verification |
|---|---|---|---|
| AC-001 | REQ-001 | An issue whose body carries a command for the metric runs the `loop.json` command, and the body's command never runs | a test in [`tests/test_loop.py`](../../../tests/test_loop.py) with a stand-in measurement that records what ran |
| AC-002 | REQ-002, REQ-003 | With a stand-in that returns better, worse, equal and unreadable values in turn, only the better try is a commit on the branch, and the worktree is clean after each of the others | a test in [`tests/test_loop.py`](../../../tests/test_loop.py) |
| AC-003 | REQ-003 | A try that improves the metric but fails the tests is undone | a test in [`tests/test_loop.py`](../../../tests/test_loop.py) |
| AC-004 | REQ-004 | The record holds one row per try, the base measurement first | a test reading the record after a stand-in run |
| AC-005 | REQ-005, REQ-006 | A run that keeps two tries opens one pull request with two commits, and one that keeps none opens none and comments the record; neither merges with `auto_merge` on | a test with the GitHub calls stubbed |
| AC-006 | REQ-008 | An issue naming an undeclared metric is blocked with the declared names in the comment | a test in [`tests/test_loop.py`](../../../tests/test_loop.py) |
| AC-007 | REQ-002 | A live run on `sanvio-factory-04`, on `sanvio-vr-room`, with a metric that project already has (its test suite's runtime, say), keeps at least one try and opens a pull request | recorded on the planning issue, with the record attached |
| AC-008 | REQ-009 | An issue with the ready label and no `## Metric` section runs the issue loop, unchanged | the existing [`tests/test_loop.py`](../../../tests/test_loop.py) suite passes, plus one test that the section switches the mode |
| AC-009 | REQ-010 | A metric missing `command`, `direction` or `pattern`, or with a `pattern` that has no capturing group, makes `run` refuse to start, naming the metric and the field | a test in [`tests/test_loop.py`](../../../tests/test_loop.py) |
| AC-010 | REQ-011 | With base measurements 10, 12, 11 and `min_change` 0.5 on a `lower` metric, a try measuring 10.6 is undone and one measuring 10.4 is kept | a test in [`tests/test_loop.py`](../../../tests/test_loop.py) |
| AC-011 | REQ-012 | A stand-in run stops at 30 tries with no other limit, and earlier when the cost budget or `--for` is reached first | a test in [`tests/test_loop.py`](../../../tests/test_loop.py) |
| AC-012 | REQ-013 | A run with kept tries calls the reviewer once, after the last try, and a FIX verdict appears on the pull request with every kept commit still on the branch | a test with the agents stubbed |
| AC-013 | REQ-014 | The third try's prompt holds the first two tries' values and summaries and neither diff | a test on the prompt the loop builds |

## Forbidden Shortcuts

| ID | Shortcut | Fakes |
|---|---|---|
| FS-001 | A try that edits the measurement command's own files, its inputs or the tests, so the number improves without the code getting better | Goal 3, REQ-002 |
| FS-002 | Measuring only the try and comparing it with a stored number from another machine or an earlier day, rather than the base measured at the start of this run | REQ-007 |
| FS-003 | Squashing undone tries into a kept commit, so the pull request carries changes that didn't measure better | Goal 3, US-003 |

## Security Requirements

| ID | Requirement |
|---|---|
| SEC-001 | The measurement command runs as the test command does: from `loop.json`, in the issue's worktree, with the same timeout handling and the same `network_allow` limits. REQ-001 keeps an issue author from choosing what runs. |
| SEC-002 | While a try is building, the guard refuses writes to the files the metric declares as its own (the measurement script, its inputs, its fixtures) and to the paths the issue marks as never to touch. FS-001 is enforced, not only reviewed. |
| SEC-003 | A try's agent gets the same tools, guard and account checks as a build agent in the issue loop. Metric mode adds no permission. |

## Privacy and Compliance Requirements

None identified for this spec. A measurement reads the project's own code and
test data. [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) already keeps production and customer
data out of the loop, and a metric is no exception.

## Infrastructure Requirements

None identified for this spec. It runs wherever the loop runs.

## Observability Requirements

| ID | Requirement |
|---|---|
| OBS-001 | Each try writes one `loop.log` line: the issue, the try number, the value, kept or why not, and the cost. |
| OBS-002 | The factory dashboard and `factory-floor` show a metric-mode issue's best value and its try count, where they show an issue's round today. |

## Database Requirements

None identified for this spec. The record is a file in `.loop/issue-N/`, kept
and pruned as those folders are today.

## Evaluation Requirements

None identified for this spec beyond AC-007. Whether metric mode finds real
improvements is the run's own record.

## Non-Functional Requirements

| ID | Requirement |
|---|---|
| NFR-001 | Each try's measurement has a timeout, declared with the metric. A measurement that runs past it is a failed try (REQ-003). |

## Constraints

- The loop never merges ([`AGENTS.md`](../../../AGENTS.md)), and metric mode is no exception.
- One copy of the loop: metric mode lives in [`scripts/loop.py`](../../../scripts/loop.py), alongside the issue loop, not as a second runner.
- Customer copies of the factory take it through the monthly release like any other change; it is off until a `loop.json` declares a metric.

## Dependencies

- The existing loop: worktrees, the test command, the guard, budgets, the pull request step.
- Inspiration only, no code taken: `karpathy/autoresearch`, which has no licence file.

## Out of Scope

- Several metrics at once, or trading one off against another.
- Running tries in parallel on several workers or nodes.
- A metric measured outside the loop's machine.

## Open Questions

All seven answered by Pat on 2026-12-29, each as recommended. They are
written into REQ-009 to REQ-014 and AC-007.

- [x] Q1. How an issue asks for metric mode: the usual ready label and a `## Metric` section naming a declared metric. One queue (REQ-009).
- [x] Q2. What `loop.json` declares per metric: `command`, `direction`, `pattern`, `timeout_seconds`, `min_change`, `protect` (REQ-010).
- [x] Q3. Noise: a `min_change` per metric, default 0; the base measured three times and the median used; each try once (REQ-011).
- [x] Q4. Stop limits: the first of 30 tries by default, the issue's cost budget across all tries, or `--for` (REQ-012).
- [x] Q5. Reviewer: once, on the final diff; a FIX goes on the pull request and undoes nothing (REQ-013).
- [x] Q6. History: each try's agent sees earlier values and one-line summaries, no diffs (REQ-014).
- [x] Q7. First trial: `sanvio-factory-04`, on `sanvio-vr-room` (AC-007).

Two more, raised by planning and answered by Pat on 2026-12-29:

- [x] Q8. May an unguarded build agent (Codex) build in metric mode? No. Metric mode refuses a build agent the factory has no guard for, so SEC-002 holds for every try.
- [x] Q9. Does a metric run write and check a plan? No. The ticket check still runs on the issue; there is no `plan.md` and no plan check, since each try is its own small idea.
