---
id: SPEC-012
status: ready
created: 2026-12-11
updated: 2026-12-11
owner: Pat
---

# SPEC-012: The factory's review rules, carried to the AWS review agents

The `status` field in the frontmatter above is the only copy of this spec's
state. Its values, in order: `draft`, `ready`, `in-progress`, `complete`.

A spec enters `plan-spec` only once it is `ready`, and `ready` means every Open
Question below is resolved. A person sets it. No skill in this set promotes a
spec to `ready` or to `complete`.

## Summary

Some teams review their pull requests with the AWS Security Agent and the AWS
DevOps agent as well as the factory's own reviewers. Neither AWS agent reads
[`AGENTS.md`](../../../AGENTS.md) or [`CLAUDE.md`](../../../CLAUDE.md), so today they review by rules of their own while
the factory's agents review by the factory's. This spec gives the factory one
set of review rules, tagged by kind, and has it write each AWS agent's settings
from them. A team then changes a rule once, by pull request, and every reviewer
follows it. The factory writes files only. It never holds AWS credentials and
never calls AWS.

## Problem

- **The AWS agents don't read the factory's rules.** The Security Agent's pull
  request review reads one repo file, `.awssecurityagent/filtering.md`, and
  only the copy on the main branch. What it checks for comes from security
  requirement packs managed centrally. The DevOps agent takes instructions from
  an Agent Space setting (one global, one per agent type, up to 25 KB) and
  reads `.aws-code-review.yaml` from the target branch; a repo's [`AGENTS.md`](../../../AGENTS.md) is
  used only to find other repositories.
- **So the two sets of reviewers disagree.** The AWS agents raise findings the
  team already decided to accept, and miss what the factory looks for. A pull
  request can spend hours in rounds of comments on work that is still changing.
- **The pressure goes the wrong way.** To ship, people quiet a reviewer rather
  than record why a finding is accepted, and the check is lost with the noise.
- **The rules are prose.** They live in [`agents/security-reviewer.md`](../../../agents/security-reviewer.md),
  [`steering/api-security.md`](../../../steering/api-security.md) and [`AGENTS.md`](../../../AGENTS.md). Prose works for Claude, but the
  AWS formats have hard limits a script can only meet from structured input.

Sources: the AWS Security Agent user guide (*Review code security findings and
configure filtering*, *Manage security requirements*, *Configure pull request
code review triggers*) and the AWS DevOps Agent user guide (*Agent
instructions*, *Release readiness code review*).

## Goals

1. One file, [`review-rules.json`](../../../review-rules.json), holds the review rules other agents need,
   each tagged by kind.
2. Each project's `.awssecurityagent/filtering.md` and `.aws-code-review.yaml`
   are generated from it, and CI fails when a project's copy drifts.
3. The requirement pack and the DevOps agent's instructions are generated as
   files a team's own pipeline applies to AWS.
4. A finding the team won't fix is recorded with a dated reason and an issue,
   never silenced.
5. Outside review agents stay off a loop pull request until the loop has
   finished with it.

## Non-Goals

- Calling AWS, holding AWS credentials, or configuring a team's Agent Space.
- Replacing the factory's own reviewers, or changing what they check.
- Making the AWS agents enforce anything that has no AWS equivalent (below).

## The three rule kinds

| Kind | Means | Goes to |
|---|---|---|
| `look-for` | Something a reviewer must check | The Security Agent's requirement pack, one requirement per rule |
| `ignore` | A path to skip or a finding the team accepts, with a dated reason | `filtering.md`: `IgnorePatterns` for paths, `ContextHints` for findings |
| `boundary` | What an agent may and may not do, and what done means | The DevOps agent's instructions |

**ContextHints only drop findings.** The Security Agent applies them after its
first analysis to remove findings that don't fit. They never add a check, so a
`look-for` rule is never written as a hint.

**What stays Claude-only.** These have no AWS equivalent and the docs page says
so: [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py), the deny list in [`.claude/settings.json`](../../../.claude/settings.json), the
gates, and review-pr's draft-then-ask steps.

## Limits the generators enforce

| Output | Limit |
|---|---|
| `filtering.md` | A `Code Review` heading holding `IgnorePatterns`, `ContextHints` or both; at most 20 hints of 500 characters each; at most 1,000 patterns |
| Requirement pack | Description at most 500 characters per requirement |
| DevOps instructions | At most 25 KB |

A generator that would go over a limit writes nothing and names the rule.

## Requirements

| ID | Pattern | Requirement |
|---|---|---|
| REQ-001 | Ubiquitous | [`review-rules.json`](../../../review-rules.json) shall hold each rule with an `id`, a `kind` (`look-for`, `ignore`, `boundary`), its `text`, and the prose `source` it comes from. |
| REQ-002 | Unwanted Behavior | If a rule's `source` heading no longer exists, then the tests shall fail. |
| REQ-003 | Ubiquitous | Every `ignore` rule shall carry a `reason`, a `date`, an `issue` (or `none` with a reason) and a `review_by` date. |
| REQ-004 | Ubiquitous | An `ignore` rule shall never expire. Past its `review_by` date it is flagged by `review_rules.py due` and stays in effect, in every generated file, until a pull request changes or removes it (Pat, 2026-12-11). |
| REQ-005 | Event-Driven | When `review_rules.py except` runs, it shall add the `ignore` rule and open the tracking issue, and `--dry-run` shall change nothing. |
| REQ-006 | Event-Driven | When `review_rules.py aws-security --project <clone>` runs, it shall write the clone's `.awssecurityagent/filtering.md` from the `ignore` rules, within the limits above. |
| REQ-007 | Event-Driven | When `review_rules.py aws-pack` and `aws-devops` run, they shall write the requirement pack (one file per `look-for` rule), the DevOps instructions and the clone's `.aws-code-review.yaml`, within the limits above. |
| REQ-008 | Event-Driven | When any generator runs with `--check`, it shall exit 1 and print the difference if the project's copy differs from what it would write, and exit 0 if equal. |
| REQ-009 | Ubiquitous | No command in the factory shall call `aws` or an AWS endpoint, or read AWS credentials. |
| REQ-010 | Where | Where `loop.json` sets `review_hold_label` (default `skip-review`, empty turns it off), the loop shall add it to a pull request it opens, remove it once its own review passes, and keep it on a pull request it blocks. |
| REQ-011 | Ubiquitous | A factory with no `.awssecurityagent/` folder in any project shall behave as it does today. |

## Acceptance Criteria

- [ ] Every requirement above has a test in [`tests/test_review_rules.py`](../../../tests/test_review_rules.py) or [`tests/test_loop.py`](../../../tests/test_loop.py)
- [ ] [`docs/aws-review-agents.md`](../../aws-review-agents.md) covers the rule kinds, the limits, filing an exception, the recommended triggers (ready for review only; a `skip-review` exclude label; a review started by a comment ignores the filters) and what stays Claude-only
- [ ] The example CI runs the `--check` commands, skipped where a project has no `.awssecurityagent/` folder
- [ ] [`controls.json`](../../../controls.json) has an entry for the drift check and `python3 scripts/controls.py` passes

## Forbidden Shortcuts

- Writing a `look-for` rule as a ContextHint.
- Dropping an `ignore` rule because its `review_by` date passed.
- Writing `filtering.md` on a pull request branch to pass that pull request.
- Any AWS call from the factory, including in an example run by default.

## Security Requirements

- The generated files are reviewed like code: they change only by pull request,
  and the Security Agent reads `filtering.md` from the main branch only, so a
  pull request can't loosen its own review.
- An `ignore` rule names what it quiets and why. A rule with no reason is
  refused.

## Dependencies

The tickets, in order:

1. #961 this spec
2. #967 the loop's hold label (independent; may land first)
3. #962 [`review-rules.json`](../../../review-rules.json) and its tests
4. #963 exceptions and `due`
5. #964 the `filtering.md` generator; #965 the pack, DevOps instructions and `.aws-code-review.yaml`
6. #966 the CI drift check, docs page and controls entry

## Out of Scope

- Configuring any team's AWS account, triggers or Agent Space.
- Other review agents. The rule file is shaped so another agent's format could
  be generated from it later.

## Open Questions

None. Ruled 2026-12-11 (Pat): an `ignore` rule is flagged for review past its
date and never expires (REQ-004).

To check while building, against the AWS docs: whether `.aws-code-review.yaml`
has fields beyond those documented (#965 leaves undocumented ones out), and
whether a ready-for-review-only trigger still re-reviews later pushes (the docs
page says what is and isn't documented).
