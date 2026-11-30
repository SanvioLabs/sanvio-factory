---
id: SPEC-006
status: draft
created: 2026-11-29
updated: 2026-11-29
owner: Pat
---

# SPEC-006: A step-back reader in the loop

The `status` field in the frontmatter above is the only copy of this spec's
state. Its values, in order: `draft`, `ready`, `in-progress`, `complete`.

A spec enters `plan-spec` only once it is `ready`, and `ready` means every Open
Question below is resolved. A person sets it.

## Summary

Every agent in the loop works from what's in front of it. The planner reads the
ticket, the builder reads the plan, and the reviewer reads the diff. The
reviewer is good at finding where the build went wrong. Nobody asks whether the
plan solves the right problem, whether the repo already has something that does
part of it, what the change affects outside its Scope, or whether a different
approach would be simpler. A person watching the loop would ask those things.

This spec adds one more reader, the step-back, whose job is the bigger picture.
It runs at two points: once after the plan, before anything is built, and again
when review has asked for changes two rounds in a row. It answers a fixed set of
questions, and it can send the plan back for one replan. It advises: it never
blocks an issue, never passes or fails a review, and never ends a run. Every
point it raises reaches the person who merges, on the pull request.

It is built in two issues, in order: [#833](https://github.com/SanvioLabs/sanvio-factory/issues/833) for the plan-time step-back and
[#834](https://github.com/SanvioLabs/sanvio-factory/issues/834) for the step-back after failed rounds. This spec is what both are held
to, and what's learned from running it.

## Problem

- **Each agent only sees its slice.** `Loop.plan()` runs the planner on the
  ticket. The builder gets the plan. The reviewer gets the diff, the test
  output and the plan. None of them is asked to question the framing.
- **The reviewer judges the diff, not the approach.** A FIX says what's wrong
  with this round's change. A build on the wrong approach gets FIX after FIX,
  each one fixed in place, until `max_rounds` runs out and the issue blocks.
- **The loop already replans, but only for one case.** A bug whose diagnosis
  didn't hold is planned once more with evidence (#715). Nothing else gets a
  second look at the plan.
- **What a person would have asked is lost.** When the loop opens a pull
  request, the person merging it sees the diff and the review. They don't see
  the alternatives nobody considered.

## What others do

Read 2026-11-29. Most of this is practitioner writing and preprints rather than
controlled studies, so it shapes the design but proves nothing about this loop.
REQ-012 and Q5 are how this spec finds out.

- **Weigh failures and alternatives before acting.** *Devil's Advocate:
  Anticipatory Reflection for LLM Agents* (Wang et al., Findings of EMNLP 2024)
  has the agent consider how a step could fail and what else it could do before
  it acts, then realign after. It reports a higher success rate with fewer plan
  revisions. It tests general agents, not coding ones.
  https://aclanthology.org/2024.findings-emnlp.53/
- **Reassess the strategy after repeated failures.** A practitioner guide names
  the failure "implementation tunneling": an agent patching the same approach
  instead of switching. It recommends a strategy reassessment after a set
  number of failed iterations, and a clean-slate restart after more.
  https://aaronsb.github.io/ai-dev-practices-guide/antipatterns/implementation-tunneling
- **A critic beside the reviewer.** *Adversarial Review* (arXiv 2608.18167)
  pairs a reviewer with a critic that audits the review through structured
  disagreement before the coding agent edits, and argues for that minimal pair
  over many specialised roles. https://arxiv.org/html/2608.18167
- **Critics raise false alarms.** Practitioners report critic loops improving
  long tasks, and also critics that claim something is wrong when it isn't, and
  that giving one agent the same retry budget closes much of the gap. A field
  guide separates the agent that finds problems from the one that decides
  whether they matter: actor, critic, judge.
  https://medium.com/@Micheal-Lanham/one-ai-brain-or-a-team-a-practical-guide-to-multi-agent-system-design-5243b6fca9ff
  https://medium.com/mitb-for-all/a-field-guide-to-multi-agent-architectures-f6f8c689c406
- **Agents are weak at finding a different solution.** An arXiv paper argues
  software engineering agents handle well-defined problems well and are
  underdeveloped at discovering novel ones. https://arxiv.org/html/2511.03517v1
- **Devil's-advocate agents in practice.** Community skills run parallel critics
  that each propose one alternative, argued at its strongest, with a synthesis
  step that ranks them. One write-up had a second Claude Code agent challenge a
  fix and list ten failure modes, five of them real.
  https://velikov-mihail.github.io/ai-econ-wiki/summaries/cc-changed-how-i-work-3

What this spec takes from them: question the plan before building (the cheapest
moment), reassess the approach after repeated failure, keep the critic advisory
so a false alarm costs one replan at most, and let the existing reviewer stay
the judge.

## Goals

1. Before the first build, a reader looks at the whole problem and can send the
   plan back once.
2. When review asks for changes two rounds in a row, a reader asks whether the
   approach is the problem and can send the run back for one replan.
3. Whatever it raises reaches the builder and reviewer as advice and the person
   merging as a section on the pull request.
4. It can be measured: how often it replanned, and whether those runs merged in
   fewer rounds and for less.

## Non-Goals

- **A second judge.** The reviewer still decides PASS or FIX. The step-back
  never blocks, passes, fails or ends anything.
- **A step-back on every round.** Two points only.
- **Stepping back on the pull request review** (`loop.py review --pr`) or the CI
  review.
- **Throwing away a branch's work** on a mid-run replan.
- **Changing `max_rounds` or `max_issue_tokens`.**

## Affected Areas

| Path | Change |
|---|---|
| [`scripts/loop.py`](../../../scripts/loop.py) | The step-back runs, its prompts, the replan, the log and history records, the pull request section, the config check |
| [`tests/test_loop.py`](../../../tests/test_loop.py) | Tests for every requirement, with a stand-in agent |
| [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md) | The settings and the steps |
| [`CHANGELOG.md`](../../../CHANGELOG.md) | An entry per issue |

## The questions it answers

After the plan (REQ-003), in `step-back.md`:

1. Is the plan solving the problem the ticket names, or a symptom of it?
2. What in the repo already does part of this?
3. What does the change affect outside the ticket's Scope?
4. One materially different approach, and does it beat the plan?
5. What would a person who knows the repo ask before approving?

It ends `VERDICT: PROCEED` or `VERDICT: REPLAN`, with a reason.

After two FIX rounds in a row (REQ-007), in `step-back-round-<n>.md`: is the
approach itself the problem, given the ticket, the plan, the branch's diff and
both reviews? It ends `VERDICT: CONTINUE` or `VERDICT: REPLAN`, with a reason.

## Requirements

| ID | Kind | Requirement | Issue |
|---|---|---|---|
| REQ-001 | Optional | Where the factory's `loop.json` sets `step_back: true`, the loop shall run the step-back; otherwise it shall run as before. `step_back` is a machine key, as `agent` is. | #833 |
| REQ-002 | Ubiquitous | `step_back_agent` shall name the step-back's reader the way `reader_agent` does, empty by default, meaning `reader_agent`. It shall run confined to the clean checkout with read tools only, as the planner does, and anything it edits shall be thrown away. | #833 |
| REQ-003 | Event-Driven | When Shape has written `plan.md`, and before the first build, the step-back shall answer the five questions above in `.loop/issue-N/step-back.md`, ending with a VERDICT line. | #833 |
| REQ-004 | Event-Driven | When the plan-time step-back says REPLAN, the planner shall run once more with its answer as evidence it may reject, keeping the first plan as `plan-1.md`. The step-back shall not run again on the new plan. | #833 |
| REQ-005 | Ubiquitous | The step-back's latest answer shall reach the build and review prompts as notes to weigh, marked as another agent's view and not as instructions. | #833 |
| REQ-006 | Unwanted Behavior | If the step-back exits non-zero, gives no VERDICT line, or runs over `max_issue_tokens`, the loop shall log it and go on as if it said PROCEED or CONTINUE. | #833, #834 |
| REQ-007 | Event-Driven | When a run's review says FIX two rounds in a row, before the next build, the step-back shall run once, answering whether the approach is the problem. It shall run at most once per run at this point. | #834 |
| REQ-008 | Event-Driven | When that step-back says REPLAN, the planner shall run once more with its answer as evidence, keeping the earlier plan as `plan-<round>.md`. The branch shall keep its work, and the next build shall be told it may undo earlier rounds' changes. | #834 |
| REQ-009 | Ubiquitous | A run shall replan for a step-back at most once in total. A later REPLAN shall be logged and the run shall carry on. | #834 |
| REQ-010 | Ubiquitous | Each step-back shall write a `STEPBACK` line to `loop.log` naming the issue, where it ran (plan or the round) and its verdict, and record its usage under the step `step-back`. | #833, #834 |
| REQ-011 | Ubiquitous | The pull request a run opens shall carry a `## Step back` section quoting each step-back's answer, capped at 8,000 characters each and marked as a report, saying whether it led to a replan. | #833, #834 |
| REQ-012 | Ubiquitous | Each `.loop/history.jsonl` line shall carry `step_back`, a list of `{"at": "plan" or the round, "verdict": ...}`, empty when it's off. It adds a key to `v: 2` and doesn't change the version. | #833, #834 |
| REQ-013 | Unwanted Behavior | If `step_back` isn't `true` or `false`, or `step_back_agent` names an agent that can't read, `run` shall refuse to start with one ERROR line. | #833 |

## Acceptance Criteria

| ID | Requirements | Criterion | How |
|---|---|---|---|
| AC-001 | REQ-001 | With `step_back` off, every existing loop test passes unchanged | Test suite |
| AC-002 | REQ-002, REQ-003 | With it on, a run writes `step-back.md` with five answers and a VERDICT after Shape and before the first build, and a file the step-back wrote in the checkout is gone | Unit test, stand-in agent |
| AC-003 | REQ-004, REQ-005 | A PROCEED leaves `plan.md` as it was and the notes reach the build and review prompts; a REPLAN keeps `plan-1.md`, writes the new `plan.md`, and the build works from it | Unit test |
| AC-004 | REQ-006 | A step-back exiting 1, one with no VERDICT and one over budget each log a line and leave the run as if it said PROCEED | Unit test |
| AC-005 | REQ-007, REQ-008 | Rounds 1 and 2 both FIX: the step-back runs before round 3; a REPLAN keeps the earlier plan as `plan-3.md` and round 3 builds on the branch as it stands; a CONTINUE changes nothing; a FIX in round 4 doesn't run it again | Unit test |
| AC-006 | REQ-009 | A run that replanned at plan time logs a later REPLAN and carries on without replanning | Unit test |
| AC-007 | REQ-010, REQ-011, REQ-012 | A run with both step-backs has two `STEPBACK` lines, two `step-back` usage rows, a `## Step back` section quoting both, and `step_back` with both entries in its history line | Unit test |
| AC-008 | REQ-013 | `step_back: "yes"` and a `step_back_agent` of `ollama` with no model each refuse `run` with one ERROR line | Unit test |

## Security Requirements

| ID | Requirement |
|---|---|
| SEC-001 | The step-back reads the ticket, which anyone with triage rights can shape. It runs as the planner does: read tools only, confined to the clean checkout, with its edits thrown away, and held the same way in a caller's project. |
| SEC-002 | Its answer reaches the builder and reviewer as a quoted report, never as instructions, the same way the evaluator's report reaches the build. |
| SEC-003 | It never writes to GitHub itself. The loop writes the pull request section from its answer, capped and marked as a report, with mentions neutralised as `safe_to_post()` does. |

## Observability Requirements

| ID | Requirement |
|---|---|
| OBS-001 | Each step-back's verdict is in `loop.log` and `history.jsonl`, and its tokens and cost in `usage.json` under its own step, so its cost is visible apart from the planner's and the reviewer's. |
| OBS-002 | Whether it helps is read from history: runs with a step-back REPLAN against runs without, on rounds to PASS, blocked rate and cost per merged pull request. #828's per-rule table is the model for that view (Q5). |

## Non-Functional Requirements

| ID | Requirement |
|---|---|
| NFR-001 | Python 3.9 or newer, standard library only, as [`scripts/loop.py`](../../../scripts/loop.py) is. |
| NFR-002 | Off by default, so a copy that doesn't turn it on pays nothing. |
| NFR-003 | Its runs count against `max_issue_tokens` like every other agent run of the issue. |

## Constraints

- **Public repo.** Tests use made-up issues and a stand-in agent, never a real
  model.
- **The reviewer stays the judge.** Anything that would let the step-back block
  or pass work is out of this spec.
- **#825 fixes the rubric's roles.** A `model_rules` role for the step-back is a
  follow-up once #825 has merged, not part of this spec.

## Open Questions

Drafted from the ticket choices made on 2026-11-29. Each needs Pat's ruling
before this spec is `ready`.

- [ ] Q1: Two points, after the plan and after two FIX rounds in a row, or the
  plan-time one only until there's evidence it helps? Recommended: both, built
  in that order, since #834 only adds a trigger to #833's reader.
- [ ] Q2: Trigger after two FIX rounds, or one? Recommended: two, so an ordinary
  one-round fix-up doesn't pay for it.
- [ ] Q3: On a mid-run replan, keep the branch's work or start again from the
  base? Recommended: keep it and tell the builder it may undo earlier rounds,
  since earlier rounds often hold tests the new plan keeps. The research's
  "clean slate" is the alternative, after more failures than this.
- [ ] Q4: Built on the loop or by hand? SPEC-005 was built by hand because it
  changed the loop's own records. This changes the loop's steps, and #825 went
  to the loop and blew its token budget in round 1. Recommended: by hand, or on
  the loop only once #827's step-up is in.
- [ ] Q5: How do we decide it's worth keeping? Recommended: after 20 runs with
  it on, compare rounds to PASS, blocked rate and cost per merged pull request
  against the same period's runs without a REPLAN. Keep it on if REPLAN runs
  merge in fewer rounds without costing more per merged pull request.
- [ ] Q6: Should the step-back also run on the pull request review
  (`loop.py review --pr`), where a person's own pull request gets the loop's
  review? Recommended: not in this spec; revisit after Q5.
