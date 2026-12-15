---
id: SPEC-013
status: complete
created: 2026-12-12
updated: 2026-12-14
owner: Pat
---

# SPEC-013: Loop adapters, a tracker and a code host

The `status` field in the frontmatter above is the only copy of this spec's
state. Its values, in order: `draft`, `ready`, `in-progress`, `complete`.

A spec enters `plan-spec` only once it is `ready`, and `ready` means every Open
Question below is resolved. A person sets it. No skill in this set promotes a
spec to `ready` or to `complete`.

## Summary

The loop's one forge becomes two adapters: a tracker, where issues are, and a
code host, where pull requests are. GitHub and Azure DevOps each provide both,
and nothing changes for a factory on either. This is the first of two phases.
The second, [SPEC-014](../014-jira-tracker/SPEC.md), adds Jira as a tracker with
no code host of its own, which this split makes possible. Pat ruled the two
phases on 2026-12-12.

## Problem

[SPEC-011](../011-azure-devops-connector/SPEC.md) made the loop's steps call a
host's operations rather than `gh`, so a second forge became a second host
class (`GitHubHost`, `AzureHost` in [`scripts/loop.py`](../../../scripts/loop.py)). Each host carries
issues and pull requests together, and `Loop.host` picks one from `origin`'s
URL. That fits GitHub and Azure DevOps, where one vendor holds both.

A tracker that holds issues and nothing else, such as Jira, can't be added:
nothing in the loop can say "issues from here, pull requests there". A team on
one has its code somewhere else.

## Goals

1. The loop reaches issues through a tracker adapter, and pull requests, check
   runs and merges through a code-host adapter, and no step calls either
   vendor's tool directly.
2. A factory on GitHub or Azure DevOps behaves exactly as it does today.

## Non-Goals

- Any new tracker or code host. Jira is SPEC-014.
- Any change to `loop.json`: the pair is chosen as `Loop.host` chooses today.
- Moving standup, work-report, the review grade, the dashboard or the
  github-status mod behind the adapters.

## Affected Areas

```
Affected:
- scripts/loop.py: GitHubHost and AzureHost, Loop.host, and every step that calls a host operation
- tests/test_loop.py, tests/test_loop_azure.py, tests/test_loop_host.py
- HOW-IT-WORKS.md, where it describes the host
```

## User Stories

| ID | Story |
|---|---|
| US-001 | As a factory owner on GitHub or Azure DevOps, I want the split to change nothing I see, so that my loop keeps running as it does. |
| US-002 | As whoever builds SPEC-014, I want a tracker interface separate from the code host's, so that a tracker-only adapter is one new class. |

## Requirements

| ID | Pattern | Requirement |
|---|---|---|
| REQ-001 | Ubiquitous | The loop shall read and change issues only through its tracker adapter, and pull requests, check runs and merges only through its code-host adapter. |
| REQ-002 | Ubiquitous | Each operation `GitHubHost` and `AzureHost` have today shall belong to exactly one of the two adapters. |
| REQ-003 | Ubiquitous | GitHub and Azure DevOps shall each provide both a tracker and a code host, chosen as `Loop.host` chooses today. |
| REQ-004 | Ubiquitous | The loop's steps shall be unchanged apart from which adapter each call goes to (SPEC-011 FS-003). |

## Acceptance Criteria

| ID | Requirement | Criteria | Verification |
|---|---|---|---|
| AC-001 | REQ-001 | No code outside an adapter calls `gh` or the Azure DevOps client, and no step calls an issue operation on the code host or a pull request operation on the tracker | A test that reads [`scripts/loop.py`](../../../scripts/loop.py) and fails on either |
| AC-002 | REQ-002 | The two adapters' operations together are exactly today's host operations, with none in both | A test that compares the sets |
| AC-003 | REQ-003, REQ-004 | The GitHub and Azure DevOps suites pass with no change to what they assert | `python3 -m unittest tests.test_loop tests.test_loop_azure tests.test_loop_host tests.test_loop_windows` |
| AC-004 | REQ-001 | A tracker and a code host from two different fakes run the loop end to end: the issue is read from one, the pull request opened on the other | A test pairing a fake tracker with GitHub's code host |

## Forbidden Shortcuts

| ID | Shortcut | Fakes |
|---|---|---|
| FS-001 | Two names for one object: the tracker and the code host both pointing at the same host instance, so a step can still reach either half through either | Goal 1, REQ-001 |
| FS-002 | Changing a GitHub or Azure DevOps test's assertions to make it pass after the split | Goal 2, REQ-003 |
| FS-003 | AC-004 run only with GitHub's tracker and code host, which share a vendor and hide a call sent to the wrong half | REQ-001 |

## Security Requirements

| ID | Requirement |
|---|---|
| SEC-001 | Each adapter holds only the credential for its own side. On GitHub and Azure DevOps both halves use the login they use today, and the split adds none. |

## Privacy and Compliance Requirements

None identified for this spec. No data reaches a new system.

## Infrastructure Requirements

None identified for this spec.

## Observability Requirements

| ID | Requirement |
|---|---|
| OBS-001 | When `run`, `run-one`, `review` or `review --pr` starts on a project whose tracker or code host isn't GitHub's, the loop logs one line naming the two, never a credential or an address. Amended 2026-12-12 (Pat): a GitHub factory logs no such line, so its log reads as it did (Goal 2, FS-002). |

## Database Requirements

None identified for this spec. `.loop/status.json` and the folders under `.loop/` are unchanged.

## Evaluation Requirements

None identified for this spec.

## Non-Functional Requirements

None identified for this spec.

## Constraints

- The repo is public: no customer is named in it.
- A loop already running on GitHub or Azure DevOps takes the change with no
  edit to its `loop.json`.

## Dependencies

- [SPEC-011](../011-azure-devops-connector/SPEC.md): the host seam this spec splits.

## Out of Scope

- The Jira tracker: [SPEC-014](../014-jira-tracker/SPEC.md).
- A read-only Atlassian connector for sessions, Jira and Confluence lookups
  only, as [`examples/azure-devops/`](../../../examples/azure-devops/) does for Azure DevOps.
- Bitbucket and GitLab as code hosts.

## Open Questions

None. Phasing ruled by Pat, 2026-12-12: this split first, buildable now; the
Jira tracker after it, once the customer answers SPEC-014's questions.
