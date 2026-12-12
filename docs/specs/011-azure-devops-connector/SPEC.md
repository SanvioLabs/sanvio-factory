---
id: SPEC-011
status: ready
created: 2026-12-07
updated: 2026-12-10
owner: Pat
---

# SPEC-011: Azure DevOps connector

The `status` field in the frontmatter above is the only copy of this spec's
state. Its values, in order: `draft`, `ready`, `in-progress`, `complete`.

A spec enters `plan-spec` only once it is `ready`, and `ready` means every Open
Question below is resolved. A person sets it. No skill in this set promotes a
spec to `ready` or to `complete`.

## Summary

Some teams keep their work in Azure DevOps: work items on Azure Boards, and
code and pull requests in Azure Repos. This spec lets a factory work for them.
The loop takes a ready work item and opens an Azure Repos pull request. The
pull-request reviewer reviews those pull requests, and standup and work-report
read them. Agents in a session can look things up through a read-only
connector. The first user is a customer on Azure DevOps (Pat, 2026-12-07); the
feature is built generically and names no customer.

## Problem

Everything in the factory that reaches a code host reaches GitHub, through
`gh`:

- The loop refuses a project whose `origin` isn't on github.com
  (`GITHUB_REMOTE` and `ORIGIN_OFF_GITHUB` in [`scripts/loop.py`](../../../scripts/loop.py)). Its issues,
  labels, comments, pull requests and check runs are all GitHub's.
- `loop.py review`, the review grade, standup, work-report, the dashboard's
  numbers and the github-status mod read GitHub only.
- [`scripts/forge.py`](../../../scripts/forge.py) carries the `gh` transport for two scripts. Its own
  docstring says a second forge "is a design question of its own": what
  "ready" means there, and what a backend replaces.

So a team on Azure DevOps can't use the loop, its reviews or its reports. The
only Azure DevOps support is a line in `review-pr` telling a person to
`git fetch` and diff the branch by hand. No connector lets an agent read a work
item or a wiki page.

## Goals

1. A project whose code is in Azure Repos runs the loop end to end. It takes a
   work item marked ready, builds, tests and reviews it, and opens one pull
   request linked to that work item. It never completes (merges) the pull
   request.
2. `loop.py review` and the `review-pr` skill read an Azure Repos pull request
   and post their report as one comment thread, edited in place on later
   commits.
3. `standup` lists the Azure Repos pull requests waiting on the person's review
   and the work items assigned to them. `work-report` counts merged Azure Repos
   pull requests over a period.
4. In a session, an agent can read work items, repositories, pull requests and
   wiki pages through an Azure DevOps connector, using lookup tools only. The
   connector has a row in [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) and in
   `company/DATA.md`.
5. A factory on GitHub behaves exactly as it does today.

## Non-Goals

- Running, editing or approving Azure Pipelines, or any change to a build or
  release definition.
- Completing (merging) a pull request, approving one, or voting on one.
- Moving or mirroring work between GitHub and Azure DevOps.
- Writing anything from a session through the connector: no work item, comment
  or pull request is created or changed there.
- Managing an Azure DevOps organisation: users, permissions, policies, service
  connections.

## Affected Areas

```
Affected:
- scripts/loop.py: the issue and pull request steps, the origin check, review, grade
- scripts/forge.py: today the gh transport; the place a second backend would sit (Q2)
- scripts/review_grade.py, scripts/review_threads.py, scripts/wait_times.py
- scripts/work_report.py, scripts/dashboard_data.py
- scripts/check_setup.py: a check that the Azure DevOps sign-in and its scopes are there
- skills/loop-control, skills/review-pr, skills/standup, skills/work-report
- steering/data-and-tools.md, steering/tickets.md, HOW-IT-WORKS.md, docs/
- .claude/hooks/guard.py: the connector's tools, the credential files and commands
- examples/: a worked Azure DevOps project, as examples/context-connector/ is for a catalog
```

## User Stories

| ID | Story |
|---|---|
| US-001 | As a developer on a team that uses Azure DevOps, I want the loop to take a ready work item and open an Azure Repos pull request for it, so that the factory builds our work where our work lives. |
| US-002 | As a reviewer on that team, I want the factory's review on our Azure Repos pull requests, so that I see the same report a GitHub team gets. |
| US-003 | As a lead on that team, I want standup and work-report to read our Azure DevOps project, so that the morning check and the report cover the work we actually track. |
| US-004 | As a developer in a session, I want the agent to look up a work item or a wiki page by itself, so that I don't paste them in. |
| US-005 | As the person who runs the factory, I want a GitHub project and an Azure DevOps project side by side in one factory, so that the factory's own repo stays on GitHub while a customer's project is on Azure DevOps (Q7). |

## Requirements

| ID | Pattern | Requirement |
|---|---|---|
| REQ-001 | Event-Driven | When a project's `origin` is an Azure Repos URL, the loop shall treat the project as an Azure DevOps project rather than refuse it as off github.com. |
| REQ-002 | Event-Driven | When a work item in the project's Azure DevOps project carries the ready marker (Q1), the loop shall take it as it takes a GitHub issue carrying the ready label: same dependency check, claim, plan, build, test and review. |
| REQ-003 | Event-Driven | When a work item's round passes, the loop shall push its branch to Azure Repos and open one pull request into the project's `base`, linked to the work item. |
| REQ-004 | Unwanted Behavior | If the loop gives up on a work item, then it shall mark the work item blocked (Q1) and add a comment saying why, as it does on a GitHub issue. |
| REQ-005 | Event-Driven | When an Azure Repos pull request asks for the person's review, `loop.py review` shall review its head commit once and post the report as one comment thread, editing that thread on a later commit. |
| REQ-006 | Event-Driven | When standup runs for a person with an Azure DevOps project configured, it shall list the pull requests waiting on their review and the work items assigned to them. |
| REQ-007 | Event-Driven | When work-report runs over a period for an Azure DevOps project, it shall count the pull requests completed into `base` in that period, by type, as it does for GitHub. |
| REQ-008 | Where | Where the session connector is configured, the session shall allow its lookup tools by name and no tool that creates, changes or deletes anything. |
| REQ-009 | Ubiquitous | The factory shall never complete, approve or vote on an Azure Repos pull request. |
| REQ-010 | Unwanted Behavior | If the Azure DevOps sign-in is missing, expired, or lacks a permission a command needs, then the command shall stop with one line naming what's missing before it takes, changes or posts anything. |
| REQ-011 | Ubiquitous | A project on GitHub shall behave as it does today: no GitHub test changes its expected result. |

## Acceptance Criteria

| ID | Requirement | Criteria | Verification |
|---|---|---|---|
| AC-001 | REQ-001 | A project whose `origin` is an Azure Repos URL is accepted, and one on any other host that isn't github.com is still refused with today's line | A test of the origin check over GitHub, Azure Repos and other URLs |
| AC-002 | REQ-002, REQ-003 | One work item marked ready, run against a fake Azure DevOps backend, ends with one pull request into `base`, linked to that work item, and the work item no longer marked ready | A test of one loop run against the fake backend, asserting the calls it made |
| AC-003 | REQ-004 | A work item whose rounds run out ends marked blocked, with one comment saying why, and no pull request | A test of a blocked run against the fake backend |
| AC-004 | REQ-005 | `loop.py review --once` on a pull request asking for the person posts one thread; on a new commit it edits that thread; on the same commit it posts nothing | A test against the fake backend over two commits |
| AC-005 | REQ-006, REQ-007 | standup's gather and work-report's count read the fake backend's pull requests and work items and print them as they print GitHub's | A test of each against the fake backend |
| AC-006 | REQ-008 | The connector's allowed tools are listed by name; a session calling a tool not on that list is refused | A test of the settings and of guard.py on a refused tool name |
| AC-007 | REQ-009 | No code path builds a call that completes, approves or votes on a pull request | A test that searches the backend's calls for those operations, and one that runs every command against a fake that refuses them |
| AC-008 | REQ-010 | With no sign-in, and with a sign-in lacking a permission, `run`, `review`, standup and work-report each stop with one line naming what's missing, and the fake backend records no write | A test of each command against both |
| AC-009 | REQ-011 | The full test suite passes with no GitHub test's expected result changed | `python3 -m unittest discover -s tests`, and the diff shows no GitHub assertion changed |

## Forbidden Shortcuts

| ID | Shortcut | Fakes |
|---|---|---|
| FS-001 | Mirroring the Azure Repos repository to GitHub and running the GitHub loop on the mirror | Goal 1, REQ-001, REQ-003 |
| FS-002 | A fake backend that accepts any call and returns success, so the tests pass without asserting which Azure DevOps operation was made with what | AC-002 to AC-008 |
| FS-003 | A second copy of the loop's steps written for Azure DevOps beside the GitHub ones, so the two drift | Goal 5, REQ-011 |
| FS-004 | Reaching the ready marker by reading a work item's title or description for a keyword rather than the marker Q1 settles | REQ-002 |

## Security Requirements

| ID | Requirement |
|---|---|
| SEC-001 | The Azure DevOps credential is never read, printed, written to a file or passed in a command line by the factory. It's referred to by name and the runtime resolves it, as `gh`'s login is today. guard.py refuses the commands and files that would show it (Q3). |
| SEC-002 | The loop's agents never hold the Azure DevOps credential: the script pushes, opens the pull request and comments, as it does on GitHub. |
| SEC-003 | A work item's title, description and comments are input from whoever can edit the work item, quoted to the agents as data, as an issue body is today. |
| SEC-004 | The credential carries the narrowest permissions the commands need, and `check_setup.py` warns about one that carries more (Q3). |
| SEC-005 | The session connector reaches only the organisation and projects `company/DATA.md` names. The sign-in's own Azure DevOps permissions are the hard boundary: the identity it signs in as can see only the cleared projects, which the customer's admin grants, and the example's README asks for it. The guard's check of each call's project is a second layer, since the server reaches some data by an ID alone (ruled by Pat, 2026-12-10). |

## Privacy and Compliance Requirements

| ID | Requirement |
|---|---|
| PRIV-001 | No tracked file names a customer, an Azure DevOps organisation, a project or a person. Each factory's organisation and project live in its `loop.json` or `company/DATA.md`. |
| PRIV-002 | A factory working for a customer uses Azure DevOps, and sends a work item's text to a model, only once that customer has approved it in writing. `check_setup.py` says where that approval is recorded, and the loop refuses an Azure DevOps project with no approval recorded (Q5). |
| PRIV-003 | Restricted data in a work item (health, children's, financial and the rest in [`steering/data-and-tools.md`](../../../steering/data-and-tools.md)) is handled as it is in a GitHub issue: the factory doesn't analyse it without written permission. |

## Infrastructure Requirements

None identified for this spec. It adds no deployed component; the factory runs
on the machine it runs on today.

## Observability Requirements

| ID | Requirement |
|---|---|
| OBS-001 | Each `loop.log` line that names a GitHub issue or pull request names an Azure DevOps work item or pull request the same way, with which host it is on the `START` line. |
| OBS-002 | A refused or failed Azure DevOps call logs one line naming the operation and the HTTP status or exit code, never the credential or a response body. |

## Database Requirements

None identified for this spec.

## Evaluation Requirements

None identified for this spec. The agents' prompts and the review are the ones
the loop already runs; only where the work item and the pull request come from
changes.

## Non-Functional Requirements

| ID | Requirement |
|---|---|
| NFR-001 | The loop stays within Azure DevOps' request limits for the organisation (Q8 names the number). |
| NFR-002 | The scripts stay on Python 3.9's standard library, as the rest of [`scripts/`](../../../scripts/) does (Q2). `az` is needed for the sign-in only (Q3), and `check_setup.py` checks it's there and signed in. |

## Constraints

- This repo is public: nothing customer-specific goes in a tracked file.
- CI runs Python 3.9 and 3.13.
- The loop's guard, sandbox and caller mode hold an Azure DevOps project as
  they hold a GitHub one. A backend that can't is refused, not run unguarded.

## Dependencies

- The customer's written approval of Azure DevOps and of each AI tool the
  factory runs (their SOW's AI-assisted development section, or a written
  confirmation).
- An Azure DevOps organisation and project to test against, with a sign-in
  whose permissions the customer's admin grants.
- `az` on each machine, for the Entra ID sign-in (Q3), and Microsoft's Azure
  DevOps MCP server for sessions (Q2).

## Out of Scope

Deferred to a later spec:

- `auto_merge` for Azure Repos.
- The github-status mod, factory-floor's pull request links and the
  factory-dashboard's wait times for Azure DevOps.
- Azure DevOps Server (on-premises) (Q4).
- `dispatch` to or from a factory on Azure DevOps.

## Open Questions

All answered. Pat ruled the spec ready on 2026-12-07, after the last answer, with Goal 4 planned first (Q6).

- [x] Q1. How does a work item become ready, and how is it marked blocked? **Tags: `loop-ready` and `loop:blocked`, mirroring the GitHub labels, so any process template works and the team keeps its own board columns.** (Pat, 2026-12-07)
- [x] Q2. Which transport? **Scripts call Azure DevOps' REST API from Python's standard library; sessions use Microsoft's Azure DevOps MCP server with its lookup tools only.** (Pat, 2026-12-07)
- [x] Q3. Which sign-in? **Entra ID through `az login`: the scripts take a short-lived token from `az` when they need one, and no long-lived secret is kept. Which permissions each command needs is still to be named with the customer's admin, in planning.** (Pat, 2026-12-07)
- [x] Q4. Azure DevOps Services or Server? **Services, dev.azure.com. Server stays out of scope.** (Pat, 2026-12-07)
- [x] Q5. Where is the customer's approval recorded? **A row in `company/DATA.md` for the Azure DevOps source: its organisation and projects, `Cleared: yes`, and where the written approval is. `check_setup.py` and the loop refuse an Azure DevOps project without it.** Which of the MCP server's tools count as lookups is settled in planning, against the server's actual tool list. (Pat, 2026-12-07)
- [x] Q6. Which goal ships first? **Goal 4, the read-only session connector. Then the loop, reviews, standup and work-report.** (Pat, 2026-12-07)
- [x] Q7. Per project or per factory? **Per project, from its `origin`: github.com or dev.azure.com. One factory holds both.** (Pat, 2026-12-07)
- [x] Q8. What counts as checks passing? **Every required branch policy evaluation on the pull request has succeeded, as Azure Repos itself gates completion.** The request rate is settled in planning against Azure DevOps' published limits. (Pat, 2026-12-07)
- [x] Q9. What do the customer's branch policies require? **Design for any policy: the loop links the work item, never completes the pull request, and reports a policy that blocks completion without trying to satisfy it. A person completes it.** (Pat, 2026-12-07)
- [x] Q10. One `az` identity for the loop and the session connector, or two? **Two. The loop signs in through its own `AZURE_CONFIG_DIR`, as [`examples/azure-devops/README.md`](../../../examples/azure-devops/README.md) sets it up, so the session connector's sign-in stays a Reader and the guard isn't its only barrier against writes. Nothing runs on a customer's project with one shared identity.** (Pat, 2026-12-12)
