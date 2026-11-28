---
id: SPEC-005
status: ready
created: 2026-11-28
updated: 2026-11-28
owner: Pat
---

# SPEC-005: Where work waits, from ready to merged

The `status` field in the frontmatter above is the only copy of this spec's
state. Its values, in order: `draft`, `ready`, `in-progress`, `complete`.

A spec enters `plan-spec` only once it is `ready`, and `ready` means every Open
Question below is resolved. A person sets it.

## Summary

The factory measures how long its loop works on an issue. It doesn't measure
how long the issue sits still. Between the label going on and the pull request
merging, an issue waits for the loop to pick it up, waits on CI, waits for a
review and waits for someone to merge it, and none of those waits is recorded
as a wait.

This spec records a timeline for each issue the loop takes, in this repo and in
every project it works, each in that project's own repo and against its own base
branch and required checks, from the moment it was labelled ready to the moment its pull request merged or closed, and splits
that time into the spans that matter: waiting to be picked up, the loop's own
work, rework rounds, CI, waiting for review, changes asked for in review, and
waiting to merge. The dashboard
shows where the time goes, the usage export carries it to the team's store as a
new question, and the eval runner splits each issue's time the same way, so one
change can be tested on a suite before and after.

**Measure first, then change one thing.** This spec adds the measurement and the
way to test a change. It doesn't make the change. Which wait to attack first is
decided from what the numbers show (Open Question Q3).

## Problem

- **Projects stop at the pull request.** `stage_pull_requests()` reads only
  this repo's pull requests. A project the loop works, in another repo and
  often against a base other than `main`, gets step times and nothing after its
  pull request opens.
- **Waiting looks like nothing.** [`scripts/dashboard_data.py`](../../../scripts/dashboard_data.py)'s `stage_times`
  reports the median minutes the loop spends in Shape, Build, Validate and Scale,
  and the median hours from a pull request opening to its first review and to its
  merge. An issue that sat in the queue for a day before the loop took it shows
  nothing for that day.
- **The loop works one issue at a time by default** (`max_workers: 1`), and holds
  an issue whose Scope overlaps a running one. Both are waits by design, and
  neither is counted, so nobody can say what raising `max_workers` would save.
- **CI and review are blurred.** Opened-to-merged hours mix time waiting on
  checks, time waiting on a person, and time spent on rework after a review.
  A slow test suite and a busy reviewer look the same.
- **Rework hides inside the loop's time.** `step_seconds` adds every round's
  Build and Validate together, so a run that took three rounds reads as slow
  work, not as two rounds of rework.
- **An eval can't show a wait moving.** [`scripts/eval_factory.py`](../../../scripts/eval_factory.py) records each
  issue's `seconds` from its start to its merge as one number, so a change that
  makes CI faster and one that makes the factory faster look alike.

## Goals

1. For each issue the loop takes, in this repo or a project, record when it became ready, when the loop
   picked it up, each round, when its pull request opened, when its checks
   finished, when it was first reviewed, approved and merged or closed.
2. Split each issue's elapsed time into named spans that add up to the whole,
   so the biggest one is visible.
3. Show the spans on the dashboard, and the slowest span across issues, for the
   whole factory and for each project, so a tool that drives one project can
   read that project's spans alone.
4. Carry the spans to the team's store as a new question, RQ-8, in the shape the
   usage export already gates.
5. Split an eval run's per-issue time the same way, so `compare` shows which
   span a change moved.

## Non-Goals

- **Making any wait shorter.** Concurrency, more context on the pull request,
  faster CI: each is a change to test after this lands, one at a time.
- **Measuring how long a person spends reviewing.** GitHub records when a review
  was submitted, not how long someone looked at it. This spec measures how long
  a pull request waited for a review, not the reviewer's minutes (Q1).
- **Choosing or testing the first change.** That follows two weeks of spans,
  as its own piece of work (Q3).
- **Changing required checks or approvals.** They stay as they are; this spec
  only reads them.
- **Work the loop didn't do.** An issue handed to another factory, or a pull
  request a person opened, has no loop run to start the timeline from. They're
  left out, and counted as left out.
- **Working hours.** Spans are wall-clock time; REQ-014 keeps the hour so a
  working-hours view can be added later (Q4).

## The question the store answers

Added to SPEC-004's list. Every field this spec adds to the bundle serves it.

| ID | Question |
|---|---|
| RQ-8 | Where does an issue's time go between ready and merged: waiting to be picked up, the loop's work, rework, CI, waiting for review, changes asked for in review, or waiting to merge, by project and factory version? |

## The spans

Each span runs between two recorded moments. Together they cover an issue from
ready to merged or closed, with no gap and no overlap. A span whose ending moment
never happened (no review, say) is `null`, not zero.

| Span | From | To |
|---|---|---|
| `pickup` | the ready label was last added before the run started | the loop's run started (`started`) |
| `held` | part of `pickup`: time the issue was in the queue but held, by reason | the hold ended |
| `first_pass` | the run started | the first round's Validate ended |
| `rework` | the first round's Validate ended | the run ended (the pull request opened, or it was blocked) |
| `ci` | the pull request's head was pushed | the last required check on that head finished; summed over every head |
| `review_wait` | the pull request opened, or was marked ready if it was a draft | the first review by someone other than its author |
| `changes` | a review asked for changes | the next head was pushed; summed over every round of review |
| `merge_wait` | the later of the last approval and the last required check passing on the merged head | merged |

`held` is reported inside `pickup`, never added to it. Its reasons are a fixed
set: `workers_busy`, `scope_overlap`, `not_accepted`, `dependency`. The loop
already writes `waiting_on` and the acceptance note on a queue row; this spec
records which reason held it and for how long, never the note's text.

From the pull request opening to its merge, every second goes to exactly one
span, taken in this order: `ci` while a required check on the current head is
queued or running, then `review_wait`, `changes` and `merge_wait`. A second that
fits none of them (a draft, say) goes to `other`, which is reported rather than
dropped. So CI running while a review waits counts once, in `ci`, and the spans
add up.

## Affected Areas

```
Affected:
- scripts/loop.py and tests/test_loop.py: a queue row keeps first_seen, and
  each hold's reason and start; history.jsonl v2 adds ready_at, the hold
  totals by reason, round_ends (one time per round), and pr_opened_at
- scripts/wait_times.py, new, and tests/test_wait_times.py: joins
  history.jsonl with GitHub's timeline for the run's pull request (label
  events, check runs on each head, reviews, merge) and returns the spans
- scripts/dashboard_data.py and tests/test_dashboard_data.py: a waits
  section beside stage_times: median and 90th percentile of each span,
  how many issues each covers, and the slowest span
- the dashboard mod's pane: one row of spans, slowest highlighted
- scripts/export.py, scripts/usage_shape.py and tests/test_export.py:
  a waits list in the bundle, numbers only, mapped to RQ-8
- examples/usage-store/queries/rq-8.sql, new
- scripts/eval_factory.py and tests/test_eval_factory.py: each issue's
  seconds split into start, ci and merge; compare and report name the
  span that moved
- docs/factory-evals.md, HOW-IT-WORKS.md (Measuring it), CHANGELOG.md

- scripts/dashboard_data.py: by_project in waits, and --project

Not Affected:
- what the loop does, picks or merges; its required checks and approvals
- the PR body
- the usage log and detailed mode
```

## User Stories

| ID | Story |
|---|---|
| US-001 | As the factory's owner, I want to see how long issues wait to be picked up, on CI, for review and to merge, so that I fix the biggest wait rather than the one I notice. |
| US-002 | As the owner, I want rework counted apart from first-pass work, so that a slow issue and a reworked one don't look alike. |
| US-003 | As the owner testing one change, I want an eval to show which span it moved, so that I know the change did what I meant and not something else. |
| US-004 | As someone on the team, I want the same view in the team's store, so that two machines' factories can be compared on the same spans. |

## Requirements

| ID | Pattern | Requirement |
|---|---|---|
| REQ-001 | Event-Driven | When the loop first lists an issue in its queue, it shall record `first_seen` in `status.json` `queue_times`, keyed by issue beside the queue's rows, and keep it across discovers until the issue leaves the queue or is picked. |
| REQ-002 | Event-Driven | When the loop holds a queued issue, it shall record the hold's reason, one of `workers_busy`, `scope_overlap`, `not_accepted` or `dependency`, and when it started; when the hold ends, it shall add its seconds to that reason's total in the issue's `queue_times` entry. |
| REQ-003 | Ubiquitous | The loop's `history.jsonl` line shall be `v: 2`, adding `ready_at` (the time the ready label was last added before `started`, from the label event the loop already reads), `first_seen` (when the loop first queued it), `held_seconds` (seconds by reason), `round_ends` (the time each round's Validate ended) and `pr_opened_at`. A v1 reader's fields are unchanged. |
| REQ-004 | Ubiquitous | [`scripts/wait_times.py`](../../../scripts/wait_times.py) shall compute the spans in *The spans* for each history line with a pull request, in this repo or a project's (the project's own repo, from its clone's origin, and the base its `loop.json` sets), reading that pull request's heads, check runs, reviews, ready-for-review event and merge or close from `gh`, and shall return `null` for a span whose ending moment didn't happen. |
| REQ-005 | Ubiquitous | The spans for an issue shall add up to its time from `ready_at` to merged or closed, to the second: `held` inside `pickup`, and each second after the pull request opened assigned to one span in the order *The spans* gives, with `other` for the rest. |
| REQ-006 | Unwanted Behavior | If a `gh` read for a pull request fails, then `wait_times.py` shall mark that issue's GitHub spans unknown, keep its loop spans, and count it as unread, never as zero. |
| REQ-007 | Unwanted Behavior | If an issue has no loop run (another factory's, or a person's pull request), then it shall be left out and counted under `left_out`. |
| REQ-008 | Ubiquitous | `dashboard_data.py` shall add `waits`: for each span, the median and 90th percentile in hours to 1 decimal and how many issues it covers, the held totals by reason, `unread`, `left_out`, and `slowest`, the span with the largest median among those covering 3 or more issues, for the whole factory and again under `by_project`, keyed by project folder name. |
| REQ-009 | Ubiquitous | The dashboard pane shall show the spans for the period as one row, with the slowest marked, and reserve the row's space whether or not there's data. |
| REQ-010 | Ubiquitous | `export.py` shall add a `waits` list to the bundle: per issue, the project label, factory version, and each span's seconds and the held seconds by reason. No title, login, branch or note. `usage_shape.py` shall map each field to RQ-8. |
| REQ-011 | Ubiquitous | `examples/usage-store/queries/rq-8.sql` shall answer RQ-8 by project and factory version, on both the local and the cloud store. |
| REQ-012 | Ubiquitous | `eval_factory.py` shall record each issue's seconds as `start` (the `--start` command), `ci` (from the pull request's head being pushed to its required checks finishing) and `merge` (the rest), with `seconds` still their sum. |
| REQ-013 | Event-Driven | When `compare` or `report` reads two runs or groups, it shall name the span whose median moved most, and by how much, beside the existing scores. |
| REQ-014 | Ubiquitous | Each span `wait_times.py` returns shall carry `ended_hour`, the local hour (0 to 23) of its ending moment, `null` where the span is. The bundle's `waits` carries it with the span. |
| REQ-015 | Optional | Where `dashboard_data.py` is given `--project NAME`, it shall print `waits` for that project's issues alone, so another tool can read one project's spans without the rest. |

## Acceptance Criteria

| ID | Requirement | Criteria | Verification |
|---|---|---|---|
| AC-001 | REQ-001, REQ-002 | A queued issue keeps its `first_seen` over several discovers; a hold for scope overlap followed by one for busy workers leaves both totals in its `queue_times` entry | Unit test with a fixed clock |
| AC-002 | REQ-003 | A run's v2 line carries the four new fields; a v1 line still reads in `loop_history` and `stage_times` unchanged | Unit test |
| AC-003 | REQ-004, REQ-005 | For a recorded timeline with two heads, a draft marked ready, CI running during a review wait, a review asking for changes and one loop rework round, every span matches a hand-worked answer and the spans add up to ready-to-merged | Unit test against a fixture of `gh` output |
| AC-004 | REQ-006, REQ-007 | A `gh` failure gives unknown GitHub spans and an `unread` count; a pull request from no loop run is `left_out` | Unit test |
| AC-005 | REQ-008, REQ-009 | `dashboard_data.py --since` prints `waits` with medians, 90th percentiles, counts and `slowest`; with fewer than 3 issues `slowest` is null, and the pane's row keeps its height empty or full | Unit test, pane test |
| AC-006 | REQ-010, REQ-011 | A bundle's `waits` passes `usage_shape.py` and carries no text field but the project label; `rq-8.sql` returns the spans for a sample bundle | Unit test, store query test |
| AC-007 | REQ-012, REQ-013 | On the tiny example with a fake `gh`, an issue's `start + ci + merge` equals its `seconds`, and `compare` of two runs whose CI waits differ names `ci` as the span that moved | Unit test |
| AC-008 | REQ-014 | A span ending at 18:30 local carries `ended_hour: 18`; a null span carries a null hour | Unit test with a fixed time zone |
| AC-009 | REQ-004, REQ-015 | An issue in a project whose repo and base differ from this repo's gets its spans from that repo's pull request and that base's required checks; `--project` prints only that project's spans | Unit test with a fake `gh` and two repos |

## Security Requirements

| ID | Requirement |
|---|---|
| SEC-001 | Every new GitHub read goes through the `gh` the loop and dashboard already use, read-only. Nothing in this spec writes to GitHub. |
| SEC-002 | No new field carries text from an issue, a pull request, a review or a commit. Hold reasons are a fixed set; spans are numbers. |

## Privacy and Compliance Requirements

| ID | Requirement |
|---|---|
| PRIV-001 | Reviewer identity never leaves the machine. `review_wait` and `merge_wait` are times, not people, in the dashboard and in the bundle. |
| PRIV-002 | Loop runs reach a bundle only for projects the owner lists, as SPEC-004 REQ-002 already rules. |

## Observability Requirements

| ID | Requirement |
|---|---|
| OBS-001 | The dashboard's `waits` says how many issues it covers, how many were unread and how many were left out, so a short answer reads as short. |

## Non-Functional Requirements

| ID | Requirement |
|---|---|
| NFR-001 | Python 3.9 or newer, standard library only. |
| NFR-002 | A pull request's timeline is read from GitHub once and cached in `.sanvio/cache/`, as `loop_rework` caches commits, so a dashboard refresh doesn't re-read merged pull requests. |
| NFR-003 | A copy with no v2 history lines behaves as today, and every existing test passes unchanged. |

## Constraints

- **Built by hand, never on the loop.** It changes the loop's own records.
- **Public repo.** Fixtures use made-up issues and logins.
- **SPEC-004 is the only way out.** The spans leave the machine only in the
  bundle `export.py` writes and `usage_shape.py` checks.
- **Dashboard before export.** REQ-010 and REQ-011 are the last phase, built
  after the dashboard's spans have been checked by hand on real issues (Q2).

## Open Questions

Resolved by Pat on 2026-11-28, each as recommended:

- [x] Q1: Review is measured as waiting time only: how long a pull request
  waits for its first review, and for changes after one. No reviewer minutes.
- [x] Q2: The dashboard comes first. The spans join the bundle (REQ-010,
  REQ-011) in this spec's last phase, once the dashboard's numbers have been
  checked against a few issues by hand.
- [x] Q3: No change is chosen yet. After two weeks of spans, the change that
  attacks the slowest span is tested alone with `eval_factory.py --repeat 3`,
  comparing time to merge, rework and cost per merged pull request, with the
  required checks and approvals unchanged. That test is its own piece of work,
  not part of this spec.
- [x] Q4: Spans are wall-clock time. Each span also keeps the local hour its
  ending moment fell in (REQ-014), so a working-hours view can come later
  without a new field.
