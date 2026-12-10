---
spec: SPEC-011
status: ready
created: 2026-12-07
updated: 2026-12-07
---

# Implementation Plan: SPEC-011

## Specification

Link: [`./SPEC.md`](SPEC.md). Its status when this plan was written: `ready` as of
2026-12-07 (Pat), at commit 5cef5ac.

This plan covers **Goal 4, the read-only session connector**, which ships first
(Q6). Goals 1, 2, 3 and 5's loop, review and report work is planned in a later
pass of plan-spec, once Goal 4 has shipped. Its IDs are in the traceability
table as `DEFERRED`, not dropped.

## Repository Analysis

| Inspected | What it showed |
|---|---|
| [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) `WRITE_VERBS`, `READ_VERBS`, `plain_read()` (l. 206-220) and the `mcp__` branch of the decision (l. 1005-1010) | A session's MCP call runs when its tool name reads as a plain read by verb, a human is asked otherwise, and every connector is refused headless. Azure DevOps' tools are named by noun (`wit_work_item`, `repo_pull_request`, `wiki`), so every lookup would be asked about, and the verb test can't tell its reads from its writes |
| [`scripts/check_setup.py`](../../../scripts/check_setup.py) `MCP_SOURCES`, `approved_tools()`, `mcp_server_names()`, `check_mcp()` (l. 273-357) | The pattern for a configured MCP server: read only the keys of `mcpServers` from `.mcp.json` and the two settings files, never `env`, and WARN with the fix. A check for one server's arguments follows the same shape |
| [`tests/test_agent_hooks.py`](../../../tests/test_agent_hooks.py) `Guard` (l. 29-130) | The guard is tested by tool name through its decision, read and write names each in a loop. `python3 -m unittest tests.test_agent_hooks` passes, and `-k` narrows it |
| [`tests/test_check_setup.py`](../../../tests/test_check_setup.py) `SetupCheck` with `fake_gh()` | A check that runs a command is tested with a fake on a `PATH` of its own; the same works for a fake `az` |
| [`examples/context-connector/`](../../../examples/context-connector/) and [`tests/test_context_connector.py`](../../../tests/test_context_connector.py) | The prior art for a lookup-only connector: a README, an `mcp-config.json` for one session, and a test that every tool it names is a lookup |
| [`skills/orientation/SKILL.md`](../../../skills/orientation/SKILL.md) step 4 (l. 230-245) | `company/DATA.md`'s table: Source, What's there, How you reach it, Cleared for this tool, Owner, Quality, Last checked. Q5's approval row goes in this table |
| [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) *Approved tools* and the context-connector paragraph | A connector is a tool like any other: a row in Approved tools and in `company/DATA.md`, lookups only, never data that runs a query |
| Microsoft's [azure-devops-mcp](https://github.com/microsoft/azure-devops-mcp) README, `docs/TOOLSET.md` and `docs/GETTINGSTARTED.md`, read 2026-12-07 | Package `@azure-devops/mcp`, run as `npx -y @azure-devops/mcp <organisation>`. `-a azcli` uses an existing `az login`. `-d` loads only the named domains. Each domain's reads and writes are separate tools, the writes named `..._write` or by a write verb, with three exceptions below. A hosted server at `mcp.dev.azure.com` is recommended there and is in preview |

## Existing Patterns

Two patterns, both in place: the guard's decision on an `mcp__` tool, and
check_setup's reading of configured servers. Nothing new is added beside them.

- **The allowlist is new, and the verb test can't do its job.** For this one
  server, the guard decides by an explicit list of lookup tools, `ADO_LOOKUPS`,
  in `guard.py`. Anything else from the server is refused, never asked, as
  REQ-008 and AC-006 require. Every other server keeps the verb test. Like
  `plain_read()`, the list lives in `guard.py`, and `check_setup.py` imports it,
  so there is one copy.
- **The local server, at a pinned version, not the hosted one.** The local
  server runs on this machine through `npx`, at an exact version. That keeps
  the code reviewable, which is the same reason the factory's plugins are pinned
  to a commit. It signs in through `az` (Q3). The hosted server is in preview,
  and its sign-in runs through the client rather than `az`. It's an open
  implementation question below, not this plan's choice.
- **No dependency is added to the factory.** `npx` and `az` run on the
  person's machine, and `check_setup.py` checks for both (NFR-002).

## Architecture Impact

A session gains one MCP server, named `azure-devops`, configured by the person.
`.mcp.json` names the person's organisation, so the starter never tracks that
file. The guard holds that server to its lookups, and only for the projects
`company/DATA.md` clears. A factory with no such server sees no change
(REQ-011).

The lookups, by tool name, all read-only in every action `TOOLSET.md` lists:

| Domain | Tools in `ADO_LOOKUPS` |
|---|---|
| core | `core_list_project_teams` |
| work-items | `wit_work_item`, `wit_query` |
| repositories | `repo_repository`, `repo_pull_request`, `repo_pull_request_thread`, `repo_branch`, `repo_file`, `repo_search_commits` |
| wiki | `wiki` |
| search | `search_code`, `search_wiki`, `search_workitem` |

Left out on purpose:

- `wit_backlog`: its `reorder` action writes under the same name as its reads.
- `wit_work_item_attachment`: it saves files to a path the call names.
- `core_list_projects`, `core_get_identity_ids` and `repo_pull_request_org`:
  they take no project, so they'd reach the whole organisation (T002, from the
  server's `src/tools/` source, read 2026-12-10).
- The whole `work` domain: iterations and capacity, which Goal 4 doesn't need.
- Every `pipelines`, `test-plans` and `advanced-security` tool: those domains
  aren't loaded.

## Files Expected to Change

| File | Change |
|---|---|
| [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) | `ADO_SERVER`, `ADO_LOOKUPS`, the project scope read from `company/DATA.md`, and the `az` commands that print a token added to the commands it refuses |
| [`scripts/check_setup.py`](../../../scripts/check_setup.py) | `check_azure_devops()`: the server's name, pinned version, sign-in, domains and cleared row, and `az` signed in, by exit code only |
| [`tests/test_agent_hooks.py`](../../../tests/test_agent_hooks.py), [`tests/test_check_setup.py`](../../../tests/test_check_setup.py), [`tests/test_steering.py`](../../../tests/test_steering.py) | The tests each task names |
| [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) | What the Azure DevOps connector may do, and its row in Approved tools and in `company/DATA.md` |
| [`AGENTS.md`](../../../AGENTS.md), [`CHANGELOG.md`](../../../CHANGELOG.md) | The example's row and the entry |

## New Files Expected

| File | Why |
|---|---|
| `examples/azure-devops/README.md` | How to set it up: `az login`, the pinned config, the domains, the `company/DATA.md` rows, and what it can't do |
| `examples/azure-devops/mcp-config.json` | One session's config for an invented organisation, which `check_azure_devops()` passes |
| `tests/test_azure_devops_example.py` | The example's config passes the check and names no tool outside `ADO_LOOKUPS` |

## Data Model Changes

None identified. `company/DATA.md` gains one row per project in the person's
own copy, in the table orientation already writes. The Source cell is
`Azure DevOps: <organisation>/<project>` and the Cleared cell is `yes`.

## API and Interface Changes

- A server named `azure-devops` in `.mcp.json` is held to `ADO_LOOKUPS`.
- `check_setup.py` gains one check line, `azure-devops: ...`.

## Infrastructure Changes

None identified.

## Security Considerations

- **SEC-001:** the server signs in with `-a azcli`, so no token sits in a config
  file. `check_azure_devops()` warns on `pat` or `envvar` and never reads a
  server's `env`. The guard refuses the `az` commands that print a token, as it
  does for `gh`'s. The `az` check keeps only the exit code.
- **SEC-002, SEC-003:** deferred with the loop (Goal 1).
- **SEC-004:** `-d` loads only core, work-items, repositories, wiki and search.
  The check warns when `-d` is missing, which loads everything, or when it
  names another domain.
- **SEC-005:** every call names its projects, and each one must be cleared by a
  `company/DATA.md` row for the organisation the server runs for. A call naming
  no project is refused, since the server otherwise reaches a work item, a pull
  request, a branch or a file by an ID alone, and searches the whole
  organisation. A wiki `url` must point into a cleared project too.
- **PRIV-001:** the example uses an invented organisation, and the starter
  tracks no `.mcp.json`.
- **PRIV-002:** with no cleared row for the organisation, the guard refuses
  every call to the server, and the check warns.
- **PRIV-003:** the steering file's restricted-data rule names work items, wiki
  pages and pull requests as sources it covers.

## Observability

OBS-001 and OBS-002 are the loop's and the scripts' log lines: deferred with
Goal 1. A refused call already shows in the session as the guard's reason.

## Evaluation Strategy

None identified. Goal 4 adds no model behaviour: the guard and the check are
deterministic.

## Implementation Phases

### Phase 1: The read-only session connector (Goal 4)

Covers: REQ-008, REQ-010, REQ-011, AC-006, AC-008 (its sign-in part for
sessions), SEC-001, SEC-004, SEC-005, PRIV-001, PRIV-002, PRIV-003, NFR-002,
US-004.

Expected changes: the guard's allowlist and project scope, the setup check,
the steering text, the example.

Verification:
`python3 -m unittest tests.test_agent_hooks tests.test_check_setup tests.test_steering tests.test_azure_devops_example`

### Later phases

The loop on Azure Boards and Azure Repos, reviews, standup and work-report
(Goals 1-3) are planned after Phase 1 ships.

## Testing Strategy

Unit tests on the standard library's `unittest`, the runner every suite here
uses (`python3 -m unittest discover -s tests`, CI on Python 3.9 and 3.13). The
guard is tested through its decision function, by tool name and input. The
check is tested against fake `npx`-free configs and a fake `az` on a `PATH` of
its own. No test reaches Azure DevOps, and none starts the real server.

## Migration Strategy

None.

## Rollback Strategy

Revert the change. A factory with no `azure-devops` server sees no difference.

## Risks

- **A future server version could add a write action under a lookup's name.**
  The pin holds the version, and raising it means re-reading `TOOLSET.md`
  against `ADO_LOOKUPS`. The README says so.
- **The guard reads `company/DATA.md` on each call.** A hand-edited row that
  doesn't parse refuses the call, failing closed.
- **Customers may mean something else by a project.** A row per project is
  explicit, and the refusal names the missing row.

## Open Implementation Questions

- **The hosted server, `https://mcp.dev.azure.com/<organisation>`.** Microsoft
  recommends it and it's in preview. It needs no install, but its sign-in runs
  through the client, and the guard still holds it by tool name. This plan uses
  the local server. Pat decides whether a later change offers the hosted one.
- **Whether Azure DevOps holds a project-scoped call to that project.**
  `wit_work_item` with an `id`, and the `repo_*` tools with a repository GUID,
  pass the named project through to Azure DevOps' API, and the server's source
  doesn't show whether the API refuses an ID from another project. Where it
  doesn't, the sign-in's own permissions are the only hard boundary. Pat
  decides whether SEC-005 says so and the README asks the customer for an
  identity scoped to the cleared projects.
- **The pinned version** is the latest `@azure-devops/mcp` release on the day
  T006 is built, read from npm, and its `TOOLSET.md` is read again against
  `ADO_LOOKUPS` then.
