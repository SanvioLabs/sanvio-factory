---
id: SPEC-014
status: ready
created: 2026-12-12
updated: 2026-12-29
owner: Pat
---

# SPEC-014: Jira as the loop's tracker

The `status` field in the frontmatter above is the only copy of this spec's
state. Its values, in order: `draft`, `ready`, `in-progress`, `complete`.

A spec enters `plan-spec` only once it is `ready`, and `ready` means every Open
Question below is resolved. A person sets it. No skill in this set promotes a
spec to `ready` or to `complete`.

## Summary

The second phase of the loop's adapters: Jira as a tracker, paired with a code
host that holds the pull requests. A customer runs its work in Jira and
Confluence, and the loop can't take that work today. It builds on
[SPEC-013](../013-loop-adapters/SPEC.md), which splits the loop's forge into a
tracker and a code host.

## Problem

Jira holds issues and nothing else, so a team on Jira keeps its code
somewhere else. Its issues also differ in shape from the ones the loop
assumes:

- An issue's key is `PROJ-123`, not a number.
- Its description is Atlassian's document format, not Markdown.
- Its states come from a workflow each site defines.

## Goals

1. A project whose issues are in Jira, and whose code is on a code host the
   loop supports, runs the loop end to end. It takes an issue marked ready
   there, builds, tests and reviews it, and opens one pull request that names
   the issue. It never merges unless `auto_merge` is on, as today.
2. `loop.py review` and `review --pr` work on that project's pull requests.
3. A factory on GitHub or Azure DevOps behaves exactly as it does today.

## Non-Goals

- Confluence as an adapter. It holds pages, not work. An agent reading it is a
  connector's job (see Out of Scope).
- Writing to Confluence from anything.
- Moving a Jira issue through its workflow, or administering Jira: workflows,
  fields, screens, permissions, users. Ruled by Pat, 2026-12-12 (Q4).
- Moving or mirroring issues between trackers.
- Trackers other than Jira.

## Affected Areas

```
Affected:
- scripts/loop.py: a Jira tracker adapter beside SPEC-013's, the tracker key, and the start checks
- a Jira client beside scripts/azure_devops.py, making only the calls on its list
- scripts/check_setup.py: the Jira credential and the project's row in company/DATA.md
- HOW-IT-WORKS.md: the tracker key and the Jira settings
- steering/data-and-tools.md: a Jira row in Approved tools
- skills/loop-control/SKILL.md: labelling and reading a Jira issue
- tests: a test file for the Jira tracker, against a fake Jira
```

## User Stories

| ID | Story |
|---|---|
| US-001 | As a team whose issues are in Jira and whose code is on a code host the loop supports, I want the loop to take an issue marked ready in Jira and open a pull request for it, so that I don't copy every issue into GitHub first. |

## Requirements

| ID | Pattern | Requirement |
|---|---|---|
| REQ-001 | Optional | Where a project's entry in the factory's `loop.json` sets `"tracker"` to Jira, with that project's Jira project key, the loop shall take the project's issues from that Jira project and open its pull requests on the code host `origin` names. A project's own `loop.json` that sets it is refused, as for any machine key. (Q10, Pat, 2026-12-12) |
| REQ-002 | Ubiquitous | Each loop project shall map to exactly one Jira project, and the loop shall key that project's issues on the number part of their key: `PROJ-123` is issue 123 in branch names, `.loop/`, `status.json` and `Depends on #123`. (Q3, Pat, 2026-12-12) |
| REQ-003 | Unwanted Behavior | If an issue's key names a Jira project other than the one the project maps to, then the loop shall leave the issue untaken and log one line naming its key. |
| REQ-004 | Ubiquitous | The ready and blocked marks shall be Jira labels with the `ready_label` and `blocked_label` names, added and removed as on GitHub. The loop shall never change an issue's status. (Q4, Pat, 2026-12-12) |
| REQ-005 | Event-Driven | When the loop opens a pull request for a Jira issue, the pull request's title shall carry the issue's full key. |
| REQ-006 | Ubiquitous | Every log line, status note and comment that names a Jira issue shall name it by its full key. |
| REQ-007 | Unwanted Behavior | If the Jira tracker is set without the settings it needs, or the code host isn't one the loop supports, then `run`, `review` and `review --pr` shall stop with one `ERROR` line naming what's missing, and take nothing. |
| REQ-008 | Ubiquitous | The Jira client shall make only the calls on its own list, as `azure_devops.Client` does (SPEC-011). |
| REQ-009 | Ubiquitous | An issue's dependencies shall be its Jira "is blocked by" links and the `Depends on` lines in its description, each naming an issue by its full key. (Q5, Pat, 2026-12-29) |
| REQ-010 | Ubiquitous | An issue the loop waits on shall count as done only when its status is in Jira's Done category and a pull request whose title carries its key was merged into `base`. (Q6, Pat, 2026-12-29) |
| REQ-011 | Ubiquitous | An issue's description shall reach the agents as Markdown, with a line in brackets wherever it holds something Markdown can't show. (Q8, Pat, 2026-12-29) |
| REQ-012 | Unwanted Behavior | If two of the factory's projects map to one Jira project with the same ready label, then `run` and `run-one` shall refuse to start and name both, since both would build the issue. |
| REQ-013 | Unwanted Behavior | If an issue's description holds text its Jira page doesn't show a person, then the loop shall block it and say why, as on Azure Boards. |
| REQ-014 | Unwanted Behavior | If an issue is an epic, is in a Jira service project, or the sign-in can't change its labels, then the loop shall leave it untaken and log one line. |
| REQ-016 | Ubiquitous | A Jira project's ready and blocked labels shall come from its entry in the factory's `loop.json`, never the project's own, since someone who can push to the repo may have no access to the Jira project. |
| REQ-015 | Ubiquitous | Nothing the loop writes to the code host for a Jira issue shall name it as `#N`, or close an issue there: `#N` is another item on the code host. |

## Acceptance Criteria

| ID | Requirement | Criteria | Verification |
|---|---|---|---|
| AC-001 | REQ-001, REQ-005 | An issue labelled ready in a fake Jira is taken, built, tested and reviewed, and one pull request with its key in the title opens on a fake code host | An end-to-end test against fakes of both |
| AC-002 | REQ-002, REQ-003 | `PROJ-123` runs on branch and folder 123, and an issue from another project key is left untaken with one log line | A test with issues from two project keys |
| AC-003 | REQ-004 | Labels change on take and on block, and no call changes an issue's status | A test against a fake Jira that records each call |
| AC-004 | REQ-007 | Each missing setting, and an unsupported code host, stops `run`, `review` and `review --pr` with one `ERROR` line and no call to either side | A test per case |
| AC-005 | REQ-008 | A call not on the client's list is refused before it's sent | A test against a fake Jira that refuses anything off the list |
| AC-006 | REQ-001 | A project's own `loop.json` that sets `tracker` is refused | A test |
| AC-007 | REQ-009, REQ-010 | An issue waits on an open blocker named by a link and by a line, is blocked by one that's Done with no merged pull request, and is taken once both hold | A test against a fake Jira |
| AC-008 | REQ-011, REQ-013 | Each kind of content Jira documents comes through as Markdown or as a line saying it isn't shown, and white text blocks the issue | Tests on documents |
| AC-009 | REQ-012 | Two projects on one Jira project with one label are refused by name, and run with a label each | A test |
| AC-010 | REQ-014 | An epic, and an issue the sign-in can't edit, are each left with one line and the next issue is taken | A test |
| AC-011 | REQ-015, REQ-006 | The pull request's title and body, the commits, the log and the comments of an end-to-end run hold the full key and no `#N` or `Closes` | The end-to-end test |
| AC-012 | REQ-001, REQ-004, REQ-005 | One real issue goes from ready to a pull request on a live Jira Cloud project | By hand, recorded in TASKS.md |

## Forbidden Shortcuts

| ID | Shortcut | Fakes |
|---|---|---|
| FS-001 | Copying Jira issues into GitHub issues and running the loop on the copies | Goal 1, REQ-001 |
| FS-002 | Keying on the number part without checking the project key, so `OTHER-123` lands on issue 123's branch and folder | REQ-002, REQ-003 |
| FS-003 | Turning a key into a number any other way, such as a hash | REQ-002 |
| FS-004 | Tests against a fake Jira that accepts any call, so a call off the list, or one that changes a status, passes | REQ-004, REQ-008 |
| FS-005 | Counting a mention of a key in a pull request's body as that issue's work having merged | REQ-010 |

## Security Requirements

| ID | Requirement |
|---|---|
| SEC-001 | The Jira credential is never read, printed, written to a file or put in a command line by the factory. It's referred to by name and resolved at run time, as SPEC-011 SEC-001 does for Azure DevOps. |
| SEC-002 | The loop's agents never hold the Jira credential or the code host's. The script reads and comments on issues and opens the pull request, as it does today. |
| SEC-003 | A Jira issue's summary, description and comments are input from whoever can edit the issue, and they're quoted to the agents as data, as an issue body is today. |
| SEC-004 | The Jira credential carries the narrowest permissions the loop's calls need: read issues, add and remove labels, comment. `check_setup.py` warns about one that carries more, where Jira can report it (Q7). |

## Privacy and Compliance Requirements

| ID | Requirement |
|---|---|
| PRIV-001 | No tracked file names a customer, a Jira site, a project key or a person. Each factory's site and project key live in its `loop.json` or `company/DATA.md`. |
| PRIV-002 | A factory working for a customer uses that customer's Jira, and sends an issue's text to a model, only once the customer has approved it in writing. The loop refuses a Jira project with no `company/DATA.md` row that clears it, as SPEC-011 PRIV-002 does for Azure DevOps. |
| PRIV-003 | Restricted data in a Jira issue is handled as in a GitHub issue: the factory doesn't analyse it without written permission. |

## Infrastructure Requirements

None identified for this spec.

## Observability Requirements

| ID | Requirement |
|---|---|
| OBS-001 | SPEC-013's start line names Jira as the tracker and the code host, never the site's address or the credential. |

## Database Requirements

None identified for this spec. REQ-002 keeps `.loop/status.json` and the folders under `.loop/` keyed on numbers.

## Evaluation Requirements

None identified for this spec. The agents' prompts don't change; only where the issue's text comes from does.

## Non-Functional Requirements

| ID | Requirement |
|---|---|
| NFR-001 | When Jira answers 429, the client waits the `Retry-After` it names before trying again, as SPEC-011's client does for Azure DevOps. |

## Constraints

- The repo is public. No customer, site or project key goes in it (PRIV-001).
- The loop's steps stay as they are (SPEC-011 FS-003).

## Dependencies

- [SPEC-013](../013-loop-adapters/SPEC.md): the split into a tracker and a code host. It ships first.
- The customer's written approval of Jira (PRIV-002), and of whichever code host they use.
- Atlassian's Jira REST API, and whatever authentication Q7 settles on.

## Out of Scope

- A read-only Atlassian connector for sessions, Jira and Confluence lookups
  only, as [`examples/azure-devops/`](../../../examples/azure-devops/) does for Azure DevOps.
- Bitbucket and GitLab as code hosts, unless Q1 makes one the customer's.
- A loop project spanning several Jira projects (Q3 ruled one).
- Jira Data Center and Atlassian Government Cloud (Q7).
- Following a dependency into another Jira project, or into another repo's pull requests: the loop waits, or
  blocks the issue, and says how to clear it.
- Caller mode on a Jira project: who accepted a work order is read from GitHub's label events.
- The container's settings for Jira.

## Open Questions

- [x] Q1. On a code host the loop already supports, GitHub or Azure Repos. No new code host joins this work. (Pat, 2026-12-29)
- [x] Q2. The loop works the Jira queue as it works GitHub's. Whether a customer's queue is worked unattended is that customer's written approval to give (PRIV-002), not this spec's. (Pat, 2026-12-29)
- [x] Q3. One loop project maps to one Jira project, keyed on the number part of the key, refusing other project keys. (Pat, 2026-12-12)
- [x] Q4. Labels only mark ready and blocked; the loop never changes an issue's status. (Pat, 2026-12-12)
- [x] Q5. Both: Jira's "is blocked by" links and `Depends on` lines, as on Azure Boards. (Pat, 2026-12-29)
- [x] Q6. Both: its status is in the Done category, and a pull request carrying its key merged into `base`. (Pat, 2026-12-29)
- [x] Q7. Jira Cloud. An Atlassian API token, best a service account's, given to the loop in its environment. (Pat, 2026-12-29) Changed 2026-12-30: the token is piped in or typed, and one in the environment is refused, since another program running as the same user can read it there. The account's email stays in the environment. (Pat)
- [x] Q8. Into Markdown. What can't be shown leaves a line in brackets saying so. (Pat, 2026-12-29)
- [x] Q9. Each factory records it: a row in its own `company/DATA.md`, Cleared `yes`, which the loop requires (PRIV-002). (Pat, 2026-12-29)
- [x] Q10. A `tracker` key in the factory's `loop.json` project entry, never a project's own. (Pat, 2026-12-12)
