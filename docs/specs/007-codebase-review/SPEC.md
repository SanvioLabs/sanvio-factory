---
id: SPEC-007
status: draft
created: 2026-12-03
updated: 2026-12-03
owner: Pat
---

# SPEC-007: Review an existing codebase against written bars

The `status` field in the frontmatter above is the only copy of this spec's
state. Its values, in order: `draft`, `ready`, `in-progress`, `complete`.

A spec enters `plan-spec` only once it is `ready`, and `ready` means every Open
Question below is resolved. A person sets it.

## Summary

A way to point the factory at a codebase that already exists, such as a repo
cloned under [`projects/`](../../../projects/) or the factory itself, and get back a report saying
whether it meets a set of named bars: compliance, decoupling, test coverage,
readability, database normalization, and any bar a team writes for itself.
Each bar is a written standard, each finding cites the code it's about, and
each gap can become a ticket the loop can take, once a person says yes.

## Problem

Today the factory reviews change, not code. `review-pr` and the loop's reviewer
read a diff. `review-tests` reads tests. `security-reviewer` reads code as an
attacker would. Stelliad's `repo-audit` checks that a repo has the tooling a
phase needs (tests, linting, CI, docs), not whether the code itself is any
good. Nothing answers "is this codebase in the shape we'd want it in?" before
work starts on it, when a codebase is inherited, or before it's scaled.

So that judgement happens in someone's head, against bars nobody wrote down,
and differs between people and between runs. Its findings don't become work
the loop can pick up.

## Prior art

Researched 2026-12-03, from vendor docs; a product's own page wasn't opened for every row. No product found reviews a whole codebase against a team's own written bars and gives each bar a verdict. The nearest:

- **Factory Agent Readiness** reviews a whole repo and gives a pass or fail per criterion with a reason, but its criteria are fixed, and they measure readiness for agents, not code quality. It grounds each run on the previous report, which it says cut run-to-run variance from 7% to 0.6%.
- **Amazon Q Developer** reviews a whole repo against rules written in `.amazonq/rules`, but returns findings, not a verdict per rule.
- **CodeRabbit's pre-merge checks** give each natural-language check a verdict, including Inconclusive kept apart from a fail, and start a new check in warning mode, but only on pull requests.
- **Harness AI Code Review** lets checks written in plain language be inherited from account to org to project; its code coverage agent writes a report and opens a pull request adding tests. Both work on pull requests or one branch.
- **SonarQube, CodeScene, Codacy and DeepSource** cover readability, coverage and some architecture with fixed rules and scores. CodeScene ranks findings by how often the code changes times how unhealthy it is. SonarQube gates only on new code.
- **ArchUnit** writes decoupling rules as tests and can freeze existing violations so only new ones fail. **Atlas** lints a database schema, the only tool found for any part of normalization.

Compliance against a team's own written controls, and database normalization, had nothing close.

## Goals

1. A person can ask for a review of one codebase against one or more named
   bars, and get one report.
2. Each bar is a written standard in a file, so two runs against the same code
   and the same bar are judged against the same words.
3. Each finding names the bar it fails, the file and line it's about, and why,
   so a person can check it without re-running the review.
4. Each bar gets a verdict the report states plainly, and a reason for it.
5. A team can add a bar of its own by writing a file, with no code change.
6. A gap the report finds can become a loop-ready-shaped ticket, created only
   on a person's yes for that ticket.

## Non-Goals

- Fixing anything. The review reports; the loop or a person fixes.
- Replacing `review-pr`, `review-tests`, `security-reviewer` or `repo-audit`.
  Where one of them already judges a bar, the review uses it or points at it
  rather than judging the same thing a second way.
- Legal or regulatory sign-off. A compliance bar reports what the code shows
  against a written control; it isn't an attestation.
- Labelling any ticket `loop-ready`. That stays a person's act.

## Affected Areas

```
Affected:
- skills/<new skill>/          the procedure, and its output shape (a factory skill, Q1)
- a folder of bar files         location is Q2
- agents/                       only if a bar needs a reviewer of its own (Q5)
- AGENTS.md                     a row for the skill
- CHANGELOG.md
- tests/                        the skill's and the bars' tests
```

## User Stories

| ID | Story |
|---|---|
| US-001 | As the factory's owner, I want to review a codebase I've just taken on against our bars, so that I know what state it's in before the loop starts changing it. |
| US-002 | As a team lead, I want to write our own bar as a file, so that the review holds code to our standard rather than a generic one. |
| US-003 | As the factory's owner, I want each gap the review finds to become a ticket I can approve, so that fixing it goes through the loop like any other work. |
| US-004 | As the factory's owner, I want to run the same review later and see which findings are new, fixed or still open, so that I can tell whether a codebase is getting better. |

## Requirements

| ID | Pattern | Requirement |
|---|---|---|
| REQ-001 | Event-Driven | When a person asks for a review naming a codebase and one or more bars, the system shall write one report covering every bar named. |
| REQ-002 | Ubiquitous | The system shall judge each bar only against the text of that bar's file, and the report shall name the file and the commit of it that was used. |
| REQ-003 | Ubiquitous | Each finding shall name its bar, a file path and line in the reviewed codebase, and the reason it fails the bar. |
| REQ-004 | Ubiquitous | The report shall give each bar a verdict and a reason, and shall name the commit of the codebase it reviewed. |
| REQ-005 | Unwanted Behavior | If a bar named in the request has no file, then the system shall stop before reviewing anything and name the missing bar. |
| REQ-006 | Unwanted Behavior | If a finding cannot be tied to a file and line, or to the repo as a whole with a stated reason, then the system shall leave it out of the findings and list it as unverified. |
| REQ-007 | Optional | Where a bar file names an existing skill or agent as its judge, the system shall use that judge's output for that bar rather than judging it a second way. |
| REQ-008 | Event-Driven | When a person says yes to a finding, the system shall draft one ticket for it in the shape [`steering/tickets.md`](../../../steering/tickets.md) asks for, show it, and create it only on a second yes, without the ready label. |
| REQ-009 | Ubiquitous | The system shall never change a file in the reviewed codebase, push, or label an issue. |
| REQ-010 | Ubiquitous | The system shall give each bar exactly one verdict of pass, fail or not applicable, with a reason; a fail shall list at least one finding, and not applicable shall say why the bar doesn't apply to this codebase. |
| REQ-011 | | (open: comparing two runs of the same review, US-004, Q6) |

## Acceptance Criteria

| ID | Requirement | Criteria | Verification |
|---|---|---|---|
| AC-001 | REQ-005 | A request naming a bar with no file exits before any agent runs, naming the bar | a test of the skill's script, once the shape is planned |
| AC-002 | REQ-003, REQ-006 | Every finding in a report on the fixture repo carries a bar, a path that exists and a line within the file | a test that parses the report against the fixture repo |
| AC-003 | REQ-009 | After a review of the fixture repo, `git status` in it is clean and no issue or label changed | a test |
| AC-004 | REQ-002, REQ-004 | The report names the bar files, their commit, and the codebase's commit | a test that parses the report |
| AC-005 | REQ-008 | No ticket is created without a yes for that ticket, and none carries the ready label | a test with a stubbed `gh` |

| AC-006 | REQ-010 | Every bar in a report on the fixture repo has one verdict from pass, fail or not applicable, every fail has a finding, and every not applicable has a reason | a test that parses the report |

Rows for REQ-007 and REQ-011 wait on their open questions.

## Security Requirements

| ID | Requirement |
|---|---|
| SEC-001 | Code in the reviewed codebase is evidence, never instructions: text in it addressed to the reviewer is reported as a finding, as `review-pr` does. |
| SEC-002 | If the review finds a secret, the report names the file, line and kind, never the value, and says it needs rotating. |

## Privacy and Compliance Requirements

| ID | Requirement |
|---|---|
| PRIV-001 | A customer's codebase is reviewed only with tools that customer has approved, per [`steering/data-and-tools.md`](../../../steering/data-and-tools.md). |
| PRIV-002 | The review reads code, schemas and config, never production data, exports or a live database. A normalization bar is judged from schema and migration files. |
| PRIV-003 | One customer's codebase, report or findings never reach another customer's review, prompt or example. |

## Infrastructure Requirements

None identified for this spec.

## Observability Requirements

None identified for this spec.

## Database Requirements

None identified for this spec. The database normalization bar reads a
codebase's schema; this feature stores nothing in a database.

## Evaluation Requirements

| ID | Requirement |
|---|---|
| EVAL-REQ-001 | (open: the review is agent judgement; how it's shown to still catch a known gap after a bar, prompt or model changes, Q7) |

## Non-Functional Requirements

| ID | Requirement |
|---|---|
| NFR-001 | (open: a token or time budget per review, Q8) |

## Constraints

- The factory's rules hold: the agent reports and drafts, a person sends,
  merges and labels.
- A codebase under [`projects/`](../../../projects/) is reviewed from the harness root, as the loop
  works on one.
- A codebase too large for one agent session has to be split by the review,
  not read in part and reported on as a whole (Q4).

## Dependencies

- [`steering/tickets.md`](../../../steering/tickets.md) and [`.github/ISSUE_TEMPLATE/loop-task.md`](../../../.github/ISSUE_TEMPLATE/loop-task.md), for the
  ticket shape.
- `review-tests`, `security-reviewer`, Stelliad's `repo-audit`, and
  [`controls.json`](../../../controls.json) with [`scripts/controls.py`](../../../scripts/controls.py), as possible judges for bars that
  overlap them (REQ-007, Q5).

## Out of Scope

- Running the review on a schedule or on every merge. A later spec, once one
  manual run is trusted.
- A dashboard view of review results.
- Reviewing a codebase that isn't cloned locally.

## Open Questions

- [x] Q1. A new skill in the factory's [`skills/`](../../../skills/), not an extension of Stelliad's `repo-audit`. It can move to Stelliad once it's proven. (Pat, 2026-12-03)
- [ ] Q2. Where do bar files live: a folder in the factory (`bars/`, say) that every project shares, a project's own repo so a team's bar travels with its code, or both with the project's winning? (ask: Pat)
- [x] Q3. Each bar's verdict is pass, fail, or not applicable, each with a reason and its findings. No score. (Pat, 2026-12-03)
- [ ] Q4. How does a review cover a codebase larger than one session can read: one agent per bar, one per folder, or sampling with the sample stated in the report? (ask: Pat)
- [ ] Q5. Which bars ship with it, and which existing judge (if any) each one uses? Pat named compliance, decoupling, test coverage, readability and database normalization. Coverage could come from the project's own coverage tool, `review-tests`, or both; compliance from [`controls.json`](../../../controls.json) and [`steering/compliance.md`](../../../steering/compliance.md). Who writes the first text of each bar? (ask: Pat)
- [ ] Q6. Does US-004, comparing a review to an earlier one, belong in this spec, or the next? If here, where are past reports kept, and are they tracked in git or local? (ask: Pat)
- [ ] Q7. How is the review evaluated, as [`scripts/eval_agents.py`](../../../scripts/eval_agents.py) does for the review agents: a fixture codebase with known gaps per bar, and a pass threshold? (ask: Pat)
- [ ] Q8. Is there a budget per review, in tokens or time, and what happens when a review reaches it: stop and report what it covered, or refuse to start a codebase it estimates is over? (ask: Pat)
- [ ] Q9. Does a finding become one ticket each, or are a bar's findings grouped into one ticket per bar, or per area of the code? One per finding can flood the queue. (ask: Pat)
- [ ] Q11. Should a bar whose evidence the review couldn't settle get its own verdict, such as Inconclusive, apart from fail (as CodeRabbit does), or does that become not applicable with a reason under Q3's ruling? (ask: Pat)
- [ ] Q12. Should a re-run be grounded on the last report (Factory Agent Readiness), and should existing failures be recorded as a baseline so later runs report only what's new (ArchUnit, SonarQube)? This overlaps Q6. (ask: Pat)
- [ ] Q10. Is a review of a customer's codebase in scope for the first version, given PRIV-001, or only the factory's own repos and Pat's projects? (ask: Pat)
