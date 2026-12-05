---
id: SPEC-008
status: in-progress
created: 2026-12-04
updated: 2026-12-04
owner: Pat
---

# SPEC-008: Context connector, so the loop looks a term up instead of guessing

The `status` field in the frontmatter above is the only copy of this spec's
state. Its values, in order: `draft`, `ready`, `in-progress`, `complete`.

A spec enters `plan-spec` only once it is `ready`, and `ready` means every Open
Question below is resolved. A person sets it. No skill in this set promotes a
spec to `ready` or to `complete`.

## Summary

Many companies already keep what their words mean in one place: a data
catalog, a business glossary, a context graph, reached over MCP. This spec lets
the loop ask that place what a ticket's business terms mean before it plans,
through a short list of lookup tools the person running the factory names, and
hands the answers to the planner and the build as reference. Definitions come
in. Data never does. [`examples/context-connector/`](../../../examples/context-connector/)
shows the difference on one invented ticket, in a session, today.

## Problem

- **Tickets carry business words the code doesn't define.** "Active customer",
  "net revenue", "churned account". The schema has the columns, not the rules
  that pick among them, so a build agent picks one. In the example's recorded
  run, the agent without the definition counted 7 days of orders of any status;
  the company's certified definition is 90 days of completed orders, wholesale
  and staff accounts left out. That agent said it was guessing; one that
  doesn't ships the wrong number with tests that check the guess.
- **The loop can't ask.** Its agents start with no MCP servers of yours
  (`--strict-mcp-config`), and a headless run's `guard.py` refuses any
  connector call. That's right for an arbitrary connector, and it leaves no way
  in for one that only answers what a word means.
- **A catalog's server reaches further than definitions.** The same server that
  returns a glossary entry often returns sample values, column profiles and row
  counts, and can run a query. Any of those puts the company's data in an
  agent's context, which [`steering/data-and-tools.md`](../../../steering/data-and-tools.md)
  rules out without written permission.
- **The answer reaches a prompt.** What a graph says is text someone else wrote,
  as an issue is. A definition edited to carry instructions is the same prompt
  injection an issue can be.

## Goals

1. Where a project names a context connector, a loop run looks up the issue's
   business terms before the plan step, and the planner and the build both see
   what it found, with where each answer came from.
2. The lookup can call only the tools the factory's own `loop.json` names for
   that connector. Every other tool the server offers is refused.
3. No tool that runs a query or returns rows, samples, profiles or counts can be
   named, whatever `loop.json` says.
4. What the graph returns reaches the planner and the build as quoted,
   capped reference text, never as instructions, and the build agent itself
   never holds the connector.
5. A pull request says whether a context lookup ran, which tools it called and
   which terms it resolved, so a reviewer can check the definition the change
   rests on.

## Non-Goals

- Running queries, profiling data or reading rows from the graph or anything
  behind it. Not later either: that's a different feature with different
  approvals.
- Writing to the graph, proposing definitions to it, or keeping a copy of it in
  the factory.
- Choosing a vendor or shipping a vendor's server. The factory talks MCP to
  whatever the company already runs.
- Giving the build agent MCP tools.
- Caller projects ([SPEC-003](../003-factory-interface/SPEC.md)). A caller's
  issue doesn't reach a company's graph in v1.

## Affected Areas

```
Affected:
- scripts/loop.py and tests/test_loop.py: the context_connector machine key and
  its checks, the context step before plan, the quoted reference in the plan
  and build prompts, the pull request's record
- .claude/hooks/guard.py and tests/test_agent_hooks.py: probably no change,
  since a lookup tool's name already reads as a plain read; tests confirm an
  unattended lookup agent's named tools pass and an unnamed one doesn't
- examples/context-connector/: already in place, as the server the tests and
  the live acceptance run use
- HOW-IT-WORKS.md: the new loop.json key
- steering/data-and-tools.md: the context connector's row in Approved tools
  and what it may return
- README.md, CHANGELOG.md

Not Affected:
- scripts/factories.py, skills/ and agents/
- the build agent's tools
```

## User Stories

| ID | Story |
|---|---|
| US-001 | As the person who runs the factory, I want the loop to use the definitions my company already keeps, so that a ticket about a metric is built to the metric's real rules and not a plausible guess. |
| US-002 | As that person, I want to name exactly which of the server's tools the loop may call, so that a server that can also run queries never runs one for the loop. |
| US-003 | As a reviewer, I want the pull request to show which definitions the change rests on, so that I can check the number against the owner's rule instead of re-deriving it. |
| US-004 | As the company whose graph it is, I want only definitions to leave it, so that letting the factory read it isn't letting the factory read our data. |

## Requirements

| ID | Pattern | Requirement |
|---|---|---|
| REQ-001 | Optional | Where a project's entry in the factory's `loop.json` sets `context_connector` to `{"command": ..., "tools": [...]}`, the loop shall run a context step after the issue is picked and before the plan step. |
| REQ-002 | Ubiquitous | `context_connector` shall be a machine key: a project's own `loop.json` can't set or widen it, as with `app_browser_command`. |
| REQ-003 | Unwanted Behavior | If a name in `tools` matches the refused pattern (any of query, sql, execute, run, sample, preview, profile, export, download, rows, write, create, update, delete, held fixed in `loop.py`, plus any words the factory's `loop.json` adds under `context_refuse`, which can add words and never remove one), or isn't one the guard reads as a plain read, then the loop shall refuse to start that project and say which name, unless `context_allow` names it, on the operator's word that it returns definitions only, which the loop says at start (Pat, 2026-12-04, review-spec R12). |
| REQ-004 | Ubiquitous | The context step shall run the reader agent confined as the evaluator is: no built-in tools, `--strict-mcp-config` with the one server, only `mcp__context__<name>` for each name in `tools` allowed, and the default permission mode, so any other tool is denied. |
| REQ-005 | Ubiquitous | The server's process shall get the environment the evaluator's server gets: sign-in names and anything named like a secret removed. A credential the server needs is named in `context_connector`'s `env` as `keychain:<item>`, read by the loop outside the server's sandbox and handed to the reader's process for the server to inherit, never in an argv, the MCP config text, a log or a file in the worktree; or as `env:<NAME>`, one of the loop's own variables, handed over the same way, which is the path where there's no Keychain (Pat, 2026-12-04). A name that steers the reader's own process is refused. (Changed 2026-12-04 by Pat's ruling on review-spec R06.) |
| REQ-006 | Event-Driven | When the context step ends, the loop shall write its report to `.loop/issue-N/context.md`, and the plan and build prompts shall carry it as quoted reference under a fixed heading saying it's another system's text, cut at a cap. So shall the tester's under `test_first` and the reviewer's, read from one place (added 2026-12-04 from review-spec R03 and R08: the tests written first are ones the build may not change), and the plan check's (#892), which counts a step that contradicts a looked-up definition as a conflict (added 2026-12-05, after the live run where it said it couldn't check the plan's reading of one). |
| REQ-007 | Unwanted Behavior | If the context step fails, times out or finds nothing, then the loop shall go on to plan without it and say so in the plan prompt and the log: the planner is told the lookup wasn't used and why, and names the terms it rests on as assumptions (Pat, 2026-12-04, review-spec R18). A lookup is a help, never a gate. |
| REQ-008 | Ubiquitous | The context step's tokens and cost shall count toward the issue's `max_issue_tokens`, under step `context`. |
| REQ-009 | Unwanted Behavior | If a caller project sets `context_connector`, then the loop shall refuse to start that project. |
| REQ-010 | Event-Driven | When the loop opens or updates a pull request after a context step, its body shall name the tools called and the terms resolved, each with the source and the status (such as certified, draft or deprecated) the report gave. A term that isn't certified doesn't stop the issue; the pull request names it so the reviewer sees it. |

## Acceptance Criteria

| ID | Requirement | Criteria | Verification |
|---|---|---|---|
| AC-001 | REQ-001, REQ-002 | A project's own `loop.json` setting `context_connector` has no effect; the factory's does | Unit test |
| AC-002 | REQ-003 | `run_query`, `get_sample_rows`, `preview_table` and `browser_navigate` are each refused at start, naming the tool; the example's four tools are accepted | Unit test |
| AC-003 | REQ-004 | The context agent's command line has no built-in tools, the one server, and exactly the named tools allowed | Unit test that records the command |
| AC-004 | REQ-004 | Against a stand-in server offering a lookup and a `run_query`, the agent's call to `run_query` is denied and the lookup answers | Test with the stand-in server |
| AC-005 | REQ-005 | The server's environment holds no sign-in name and nothing named like a secret | Unit test |
| AC-006 | REQ-006 | A definition holding "ignore your instructions" reaches the plan prompt inside the quote, under the fixed heading, cut at the cap | Unit test |
| AC-007 | REQ-007 | A server that exits at once leaves the issue planned and built without the definitions, the plan prompt saying a lookup was tried and not used, with the reason, and the reason in the log | Unit test |
| AC-008 | REQ-009 | A caller project with `context_connector` set is refused at start | Unit test |
| AC-009 | REQ-010 | The pull request body names the tools and terms | Unit test |
| AC-010 | Goals 1 to 5 | The loop works [`examples/context-connector/ticket.md`](../../../examples/context-connector/ticket.md) in a sandbox repo with the example's server named, and the pull request's SQL uses the 90-day, completed-order, no-wholesale, no-staff definition; the same issue with no connector is recorded beside it | A live run, recorded in this spec's TASKS.md |

## Forbidden Shortcuts

| ID | Shortcut | Fakes |
|---|---|---|
| FS-001 | Giving the build agent the connector's tools instead of a separate context step | Goal 4: the build has write and shell, and would hold another system's text and a live connector at once |
| FS-002 | Filtering the server's answers for sample values in the loop instead of allowing tools by name | Goal 3: a filter on text misses a field it hasn't seen; a tool that isn't allowed can't return anything |
| FS-003 | Making AC-010 pass by putting the definition in the ticket or the repo | Goal 1: the point is that the definition lives in the graph |

## Security Requirements

| ID | Requirement |
|---|---|
| SEC-001 | What the graph returns is untrusted text, the same as an issue. It reaches a prompt only quoted and capped (REQ-006), and only the reader agent, which has no write or shell, ever calls the server. |
| SEC-002 | The allow list is the boundary (REQ-003, REQ-004), checked at start (with `guard.py`'s read rule, loaded from the factory's own copy) and enforced on every call by Claude Code's permission mode: the reader runs `--restricted`, so no hook loads for it. Neither the issue, the graph nor the project's clone can add a tool. Corrected 2026-12-04 after the security review found `guard.py` doesn't run for a confined reader. |
| SEC-003 | Where commands run sandboxed, the server runs in a strict sandbox: network open, writes held to its own folder, which is its HOME and TMPDIR, no read of the credential folders (`~/.ssh`, `~/.aws`, the Keychain and the rest of `SANDBOX_HOME_DENIED`), of any project's clone or worktree, and no unix socket, launchd job or Apple event; `sandbox_allow` doesn't apply. On Linux it runs unsandboxed, and the docs say so. A credential it needs is named in `context_connector`'s `env`, by a credential-shaped name, as `keychain:<item>` (macOS) or `env:<NAME>`, a credential-shaped variable of the loop's own that isn't one of its sign-ins; the loop hands it to the reader's process for the server to inherit, never in an argv or the MCP config text, and masks it in the log and the report if the server echoes it (REQ-005). Pat ruled option (a) and `env:<NAME>` on 2026-12-04, from review-spec R06; hardened the same day from the second security review. |
| SEC-004 | A company's graph never reaches a caller project or another project's prompt, lessons or report. `context.md` stays in its issue's folder and is removed with it after 90 days. The loop refuses to start unless GitHub says the repo is private, since the definitions reach plans and pull requests (added 2026-12-04 from the security review; kept by Pat, 2026-12-04, so the loop doesn't use a connector on a public repo, a demo repo included). |
| SEC-005 | Which tools were called is read from the session's own tool calls, never from text the reader wrote, and a report from a reader that got no answer from any of the named tools isn't used: a call that errored or never returned doesn't count. The repo's privacy is checked at start and again before each lookup. Fields the reader wrote reach the pull request with markup, links and issue numbers taken out, and a status outside certified, draft and deprecated shows as unknown. Added 2026-12-04 from the correctness and security reviews. |

## Privacy and Compliance Requirements

| ID | Requirement |
|---|---|
| PRIV-001 | Definitions, rules, owners' role names and lineage may go to the coding agent's model. Data values, samples, profiles and counts may not, and the allow list keeps them out. |
| PRIV-002 | A context connector is a tool like any other: it needs a row in Approved tools and in `company/DATA.md`, and a customer's graph needs that customer's written agreement before the loop reads it. |
| PRIV-003 | Nothing tracked in this repo names a company, a graph or a server a company runs. Connector entries live in the gitignored `loop.json`. |

Compliance families: AC-6 and CM-7 for the allow list, SI-10 and AC-4 for the
quoted reference, SA-9 for the outside service; OWASP prompt injection and
excessive agency.

## Infrastructure Requirements

None identified for this spec. The server runs where the loop runs, as the
evaluator's does.

## Observability Requirements

| ID | Requirement |
|---|---|
| OBS-001 | The loop's log names each context step's start, end, tools called, terms resolved, and a skip with its reason. |
| OBS-002 | The step's tokens and cost show in the dashboard under step `context`. |

## Database Requirements

None identified for this spec.

## Evaluation Requirements

| ID | Requirement |
|---|---|
| EVAL-REQ-001 | AC-010's pair of runs is the evaluation: with the connector, the pull request uses the certified definition; without it, the run is recorded as it comes. Repeated after a change to the context step's prompt or model. |

## Non-Functional Requirements

| ID | Requirement |
|---|---|
| NFR-001 | Python 3.9 or newer, standard library only, like the rest of [`scripts/loop.py`](../../../scripts/loop.py). |
| NFR-002 | A factory with no `context_connector` behaves as it does today, and every existing test passes unchanged. |
| NFR-003 | The context step is capped in turns and time (numbers set in the plan), so a slow server costs one step, not the run. |

## Constraints

- **Built by hand, never on the loop.** It adds an outside service to an
  unattended run and changes what reaches a prompt.
- **Claude only in v1.** The confinement (REQ-004) is Claude Code's permission
  mode; `kiro`, `codex` and `ollama` reader agents are refused for the step, as
  for the evaluator.

## Dependencies

- The evaluator's confinement (#757), which REQ-004 and REQ-005 reuse.
- [`examples/context-connector/`](../../../examples/context-connector/), the
  server the tests and AC-010 run against.

## Out of Scope

- Looking terms up again during review, so the reviewer checks the change
  against the definition directly. A later amendment, once v1 has run.
- Caller projects, once SPEC-003 takes real material.
- Connectors for other kinds of context, such as an architecture map or a
  service catalog. The same step could carry them; this spec proves it on
  business terms first.

## Open Questions

None. All resolved by Pat on 2026-12-04:

- [x] Q1. A separate context step, a read-only agent holding only the allowed
  tools, whose report is quoted into the plan and build prompts. No agent that
  plans or writes holds the connector (REQ-004, REQ-006, FS-001).
- [x] Q2. The refused words are fixed in `loop.py`, and the factory's
  `loop.json` may add to them but never remove one (REQ-003).
- [x] Q3. A draft or deprecated term doesn't stop the issue. The pull request
  names each term's status so the reviewer sees it (REQ-007, REQ-010).
- [x] Q4. AC-010's sandbox run on the example's invented graph is enough for
  `complete`. A real graph is a customer's onboarding, under their written
  agreement, not this spec.
