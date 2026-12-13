---
id: SPEC-013
status: draft
created: 2026-12-12
updated: 2026-12-12
owner: Pat
---

# SPEC-013: Loop adapters, a tracker and a code host

The `status` field in the frontmatter above is the only copy of this spec's
state. Its values, in order: `draft`, `ready`, `in-progress`, `complete`.

A spec enters `plan-spec` only once it is `ready`, and `ready` means every Open
Question below is resolved. A person sets it. No skill in this set promotes a
spec to `ready` or to `complete`.

## Summary

The loop splits its one forge into two adapters: a tracker, where issues are,
and a code host, where pull requests are. GitHub and Azure DevOps keep both
halves from one vendor, as today. Jira becomes the first tracker with no code
host of its own, paired with one that has. A customer runs its work in Jira and
Confluence, and the loop can't take that work today.

## Problem

[SPEC-011](../011-azure-devops-connector/SPEC.md) made the loop's steps call a
host's operations rather than `gh`, so a second forge became a second host
class (`GitHubHost`, `AzureHost` in [`scripts/loop.py`](../../../scripts/loop.py)). Each host carries
issues and pull requests together, and `Loop.host` picks one from `origin`'s
URL. That fits GitHub and Azure DevOps, where one vendor holds both.

Jira holds issues and nothing else. A team on Jira keeps its code somewhere
else, and the loop has no way to say "issues from here, pull requests there".
Jira's issues also differ in shape from the ones the loop assumes:

- An issue's key is `PROJ-123`, not a number. The loop keys branches,
  `.loop/issue-N/`, `status.json` and `Depends on #N` on numbers.
- Its description is Atlassian's document format, not Markdown.
- Its states come from a workflow each site defines.

## Goals

1. The loop reaches issues through a tracker adapter, and pull requests, check
   runs and merges through a code-host adapter, and no step calls either
   vendor's tool directly.
2. A project whose issues are in Jira, and whose code is on a code host the
   loop supports, runs the loop end to end. It takes an issue marked ready
   there, builds, tests and reviews it, and opens one pull request that names
   the issue. It never merges unless `auto_merge` is on, as today.
3. `loop.py review` and `review --pr` work on that project's pull requests.
4. A factory on GitHub or Azure DevOps behaves exactly as it does today.

## Non-Goals

- Confluence as an adapter. It holds pages, not work. An agent reading it is a
  connector's job (see Out of Scope).
- Writing to Confluence from anything.
- Administering Jira: workflows, fields, screens, permissions, users.
- Moving or mirroring issues between trackers.
- Trackers other than Jira, such as Linear, in this spec.

## Affected Areas

```
Affected:
- scripts/loop.py: GitHubHost and AzureHost split into tracker and code-host
  halves; Loop.host and the origin checks pick the pair; every place an issue's
  number is assumed (branches, .loop/issue-N/, status.json, Depends on #N)
- a Jira client beside scripts/azure_devops.py, making only the calls on its list
- scripts/check_setup.py: the Jira credential and the pair, checked as SPEC-011 checks Azure DevOps
- HOW-IT-WORKS.md: the tracker and code-host keys in loop.json
- steering/data-and-tools.md: a Jira row in Approved tools
- skills/loop-control/SKILL.md: labelling and reading a Jira issue
- tests/test_loop.py, tests/test_loop_azure.py, and a test file for the Jira tracker
```

## User Stories

| ID | Story |
|---|---|
| US-001 | As a team whose issues are in Jira and whose code is on a code host the loop supports, I want the loop to take an issue marked ready in Jira and open a pull request for it, so that I don't copy every issue into GitHub first. |
| US-002 | As a factory owner on GitHub or Azure DevOps, I want the split to change nothing I see, so that my loop keeps running as it does. |

## Requirements

| ID | Pattern | Requirement |
|---|---|---|
| REQ-001 | Ubiquitous | The loop shall read and change issues only through its tracker adapter, and pull requests, check runs and merges only through its code-host adapter. |
| REQ-002 | Ubiquitous | GitHub and Azure DevOps shall each provide both a tracker and a code host, chosen as `Loop.host` chooses today, so a project on either behaves exactly as it did before this spec. |
| REQ-003 | Optional | Where the factory's `loop.json` names Jira as a project's tracker, the loop shall take that project's issues from Jira and open its pull requests on the project's code host. |
| REQ-004 | Event-Driven | When the loop opens a pull request for a Jira issue, the pull request's title or body shall carry the issue's key, so either side finds the other. |
| REQ-005 | Unwanted Behavior | If a project's tracker and code host aren't a pair the loop supports, or the Jira tracker is named without the settings it needs, then `run`, `review` and `review --pr` shall stop with one `ERROR` line naming what's missing, and take nothing. |
| REQ-006 | Ubiquitous | The Jira client shall make only the calls on its own list, as `azure_devops.Client` does (SPEC-011). |
| REQ-007 | | Open: what marks a Jira issue ready and blocked (Q4) |
| REQ-008 | | Open: which state change, if any, the loop may make on a Jira issue, and what happens to it when the pull request merges (Q4, Q6) |
| REQ-009 | | Open: how a Jira key maps onto what the loop keys on numbers (Q3) |
| REQ-010 | | Open: how the loop reads a Jira issue's dependencies (Q5) |

## Acceptance Criteria

| ID | Requirement | Criteria | Verification |
|---|---|---|---|
| AC-001 | REQ-001 | No step outside an adapter calls `gh`, the Azure DevOps client or the Jira client | A test that reads [`scripts/loop.py`](../../../scripts/loop.py) and fails on such a call outside the adapter classes |
| AC-002 | REQ-002 | The GitHub and Azure DevOps suites pass with no change to what they assert | `python3 -m unittest tests.test_loop tests.test_loop_azure tests.test_loop_host` |
| AC-003 | REQ-003, REQ-004 | An issue marked ready in a fake Jira is taken, built, tested and reviewed, and one pull request carrying its key opens on a fake code host | An end-to-end test against fakes of both, as [`tests/test_loop_azure.py`](../../../tests/test_loop_azure.py) does for Azure DevOps |
| AC-004 | REQ-005 | Each unsupported pair, and a Jira tracker missing each required setting, stops `run`, `review` and `review --pr` with one `ERROR` line and no call to either side | A test per case |
| AC-005 | REQ-006 | Every Jira call the loop makes is on the client's list, and a call not on it is refused before it's sent | A test that runs every loop command against a fake Jira that records each call |
| AC-006 | REQ-007, REQ-008, REQ-009, REQ-010 | Open until those requirements are written | |

## Forbidden Shortcuts

| ID | Shortcut | Fakes |
|---|---|---|
| FS-001 | Copying Jira issues into GitHub issues and running the loop on the copies | Goal 2, REQ-003 |
| FS-002 | A Jira host that subclasses `GitHubHost` and overrides the issue calls, so the code-host operations stay reachable through the tracker | Goal 1, REQ-001 |
| FS-003 | Turning a Jira key into a number by hashing it, or by keeping only its digits, so two keys can land on the same branch or `.loop/` folder | REQ-009 |
| FS-004 | Tests against a fake Jira that accepts any call, so a call off the list passes | REQ-006 |

## Security Requirements

| ID | Requirement |
|---|---|
| SEC-001 | The Jira credential is never read, printed, written to a file or put in a command line by the factory. It's referred to by name and resolved at run time, as SPEC-011 SEC-001 does for Azure DevOps. |
| SEC-002 | The loop's agents never hold the Jira credential or the code host's. The script reads and comments on issues and opens the pull request, as it does today. |
| SEC-003 | A Jira issue's summary, description and comments are input from whoever can edit the issue, and they're quoted to the agents as data, as an issue body is today. |
| SEC-004 | The Jira credential carries the narrowest permissions the loop's calls need, and `check_setup.py` warns about one that carries more, where Jira can report it (Q7). |

## Privacy and Compliance Requirements

| ID | Requirement |
|---|---|
| PRIV-001 | No tracked file names a customer, a Jira site, a project key or a person. Each factory's site and project live in its `loop.json` or `company/DATA.md`. |
| PRIV-002 | A factory working for a customer uses that customer's Jira, and sends an issue's text to a model, only once the customer has approved it in writing. The loop refuses a Jira project with no `company/DATA.md` row that clears it, as SPEC-011 PRIV-002 does for Azure DevOps. |
| PRIV-003 | Restricted data in a Jira issue is handled as in a GitHub issue: the factory doesn't analyse it without written permission. |

## Infrastructure Requirements

None identified for this spec.

## Observability Requirements

| ID | Requirement |
|---|---|
| OBS-001 | When `run`, `review` or `review --pr` starts, the loop logs one line naming the project's tracker and code host, never a credential or a site's address. |
| OBS-002 | Every log line, status note and comment that names an issue names it as the tracker does: `#12` on GitHub, `PROJ-123` on Jira. |

## Database Requirements

| ID | Requirement |
|---|---|
| DATA-001 | Open: `.loop/status.json`'s issue rows, and the folders under `.loop/`, are keyed by number today. How a key like `PROJ-123` is stored, and how an existing `status.json` reads after the change, waits on Q3. |

## Evaluation Requirements

None identified for this spec. The agents' prompts don't change; only where the issue's text comes from does.

## Non-Functional Requirements

| ID | Requirement |
|---|---|
| NFR-001 | When Jira answers 429, the client waits the `Retry-After` it names before trying again, as SPEC-011's client does for Azure DevOps. |

## Constraints

- The repo is public. No customer, site or project key goes in it (PRIV-001).
- The loop's steps stay as they are. SPEC-011 FS-003 holds: an adapter is a new class, never a second copy of the steps.

## Dependencies

- [SPEC-011](../011-azure-devops-connector/SPEC.md): the host seam this spec splits.
- The customer's written approval of Jira (PRIV-002), and of whichever code host they use.
- Atlassian's Jira REST API, and whatever authentication Q7 settles on.

## Out of Scope

- A read-only Atlassian connector for sessions, Jira and Confluence lookups
  only, as [`examples/azure-devops/`](../../../examples/azure-devops/) does for Azure DevOps. It's
  smaller, needs no loop change, and can ship first.
- Bitbucket and GitLab as code hosts, unless Q1 makes one the customer's.
- Moving standup, work-report, the review grade, the dashboard and the
  github-status mod behind the adapters. They stay on GitHub in this spec.

## Open Questions

- [ ] Q1. Where is the customer's code: GitHub, Bitbucket or somewhere else? If it isn't GitHub or Azure Repos, a second code host joins this spec. (ask: Pat, from the customer)
- [ ] Q2. Should the loop work the customer's Jira queue unattended at all, or should their issues be copied to GitHub by a person? The second needs no adapter. (ask: Pat, with the customer)
- [ ] Q3. How does a Jira key map onto what the loop keys on numbers: branch names, `.loop/issue-N/`, `status.json`, `Depends on #N`? Use the key as it stands everywhere, or keep the numbers and add a key column? (ask: Pat)
- [ ] Q4. What marks a Jira issue ready and blocked: a label, a status in their workflow, or both? May the loop move an issue to another status, or only add and remove labels? (ask: Pat, with the customer's Jira admin)
- [ ] Q5. Are Jira's "is blocked by" links the dependencies, in place of `Depends on #N`? (ask: Pat)
- [ ] Q6. When the pull request merges, does the loop leave the Jira issue alone, or does the customer's own Jira-to-code-host integration close it? (ask: Pat, with the customer)
- [ ] Q7. Jira Cloud or Data Center? A service account's API token, or OAuth? (ask: Pat, with the customer's Jira admin)
- [ ] Q8. An issue's description is in Atlassian's document format. Is it turned into Markdown for the agents, and what's lost (tables, mentions, attachments)? (ask: Pat)
- [ ] Q9. Is Atlassian an approved system in [`steering/data-and-tools.md`](../../../steering/data-and-tools.md)'s table on a commercial plan, and where is the customer's approval recorded? (ask: Pat)
- [ ] Q10. How does a project name its tracker: a `tracker` key in the factory's `loop.json` project entry, or something read from the clone? (ask: Pat)
