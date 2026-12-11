---
spec: SPEC-011
status: ready
created: 2026-12-07
updated: 2026-12-10
---

# Implementation Plan: SPEC-011

## Specification

Link: [`./SPEC.md`](SPEC.md). Its status when this plan was written: `ready` as of
2026-12-07 (Pat), at commit 5cef5ac.

This plan covers **Goal 4, the read-only session connector**, which ships first
(Q6). Goals 1, 2, 3 and 5's loop, review and report work is planned in a later
pass of plan-spec, once Goal 4 has shipped. Its IDs are in the traceability
table as `DEFERRED`, not dropped.

**Second pass, 2026-12-10, at commit 57ca456:** Goal 4 shipped (T001 to T010).
*Second pass: the loop on Azure Repos (Goal 1)* at the end of this file plans
Goal 1 and Goal 5's half of it. Goals 2 and 3 stay `DEFERRED` for a third pass.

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
| [`examples/azure-devops/README.md`](../../../examples/azure-devops/README.md) | How to set it up: `az login`, the pinned config, the domains, the `company/DATA.md` rows, and what it can't do |
| [`examples/azure-devops/mcp-config.json`](../../../examples/azure-devops/mcp-config.json) | One session's config for an invented organisation, which `check_azure_devops()` passes |
| [`tests/test_azure_devops_example.py`](../../../tests/test_azure_devops_example.py) | The example's config passes the check and names no tool outside `ADO_LOOKUPS` |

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
  organisation. A wiki `url` must point into a cleared project too. The hard
  boundary is the sign-in's own permissions: an identity that sees only the
  cleared projects (SEC-005, ruled by Pat 2026-12-10), asked for in T006's README.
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

### Phase 2: The loop on Azure Repos (Goal 1)

Covers: REQ-001 to REQ-004, REQ-009, REQ-010 and AC-008 (their `run` half),
REQ-011, AC-001 to AC-003, AC-007, AC-009, FS-001 to FS-004, SEC-001 to SEC-004
(SEC-004's sign-in half, deferred from Phase 1), PRIV-002, OBS-001, OBS-002,
NFR-001, NFR-002, US-001, US-005.

Expected changes: a host layer in `loop.py` that both forges sit behind, a new
[`scripts/azure_devops.py`](../../../scripts/azure_devops.py), a fake Azure DevOps backend for the tests, the
project check, the setup check and the docs. The design is in *Second pass*
below.

Verification: `python3 -m unittest tests.test_loop_host tests.test_loop_azure`
and then the full suite.

### Later phases

Reviews (Goal 2), and standup and work-report (Goal 3), are planned after
Phase 2 ships.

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
- **The pinned version** is 2.11.1, the latest `@azure-devops/mcp` release on
  npm on 2026-12-10, when T006 was built. Its `TOOLSET.md` and tool sources
  were read again against `ADO_LOOKUPS` then: each lookup only reads and takes a
  `project`.

## Second pass: the loop on Azure Repos (Goal 1)

### Repository analysis

| Inspected | What it showed |
|---|---|
| [`scripts/loop.py`](../../../scripts/loop.py) `Loop.gh()` (l. 6732) and its 46 call sites | Every GitHub call goes through `gh()`, but `gh()` is only the transport. Each caller builds GitHub's own REST paths, GraphQL and jq, so a second transport under `gh()` changes nothing. The seam has to sit above it, at operations |
| The call sites, by the method that holds them | `run`'s path reaches 33 of them, in `discover`, `read_issue`, `dependencies` (its inner reads of the issue, its blockers and their merges), `open_pr`, `pr_review`, `comment`, `block`, `scale`, `label_pr`, `tidy`, `close_tidied`, `clear_blocked`, `retry_blocks`, `update_pr`, `comment_on_pr`, `run_one`, `missing_labels`, `whoami`, `private_repo_problem` and `check_fork`. The other 13 belong to `review`, `grade` and `auto_merge`, in `pulls`, `one_pull`, `post_review`, `pr_runs`, `regrade`, `grade_pr`, `merge_held`, `changed_paths` and `commit_checks`: Goal 2, or out of scope |
| `origin()`, `github_name()`, `project_root()` (l. 1313-1440) | One reader of origin, used by the review pin, `--project` and fork checks. An origin off github.com is refused with `ORIGIN_OFF_GITHUB` and today's line, which AC-001 keeps for every other host |
| `DEPENDS_ON`, `needs()`, `merged()` (l. 426, 7685-7770) | A dependency is met when the issue is closed and its work merged into `base`. GitHub's `blocked_by` relation counts as well as `Depends on #N` lines |
| `SANDBOX_HOME_DENIED`, `SANDBOX_DENY_READ` (l. 2307, 2982) | `~/.azure` is already unreadable to the sandboxed commands and agents. `AZURE_CONFIG_DIR`, which moves that folder, isn't followed, as `XDG_CONFIG_HOME` is |
| `names.SECRET_ENV` | Agents get the environment minus anything named like a secret. `AZURE_DEVOPS_EXT_PAT`, the name `az devops` reads a personal access token from, doesn't match, so an agent would keep it |
| [`tests/test_loop.py`](../../../tests/test_loop.py) `GH`, `TestAPass` (l. 1515, 2010) | The loop's tests put a fake `gh` on `PATH` that writes each call to `gh-calls`, and many tests assert on those lines. A move of a call site must keep its argv byte for byte |
| `context_connector.py` and `names.py`, imported from beside `loop.py` (l. 99-110) | The precedent for a module of the loop's own in [`scripts/`](../../../scripts/), on the standard library only |
| Microsoft's REST and rate-limit pages, read 2026-12-10 (cited below) | The calls, their api-versions, the request limit and the headers that signal it |

### Design

**One set of loop steps, two hosts (FS-003).** `Loop` holds a `host` and calls
operations on it, never `gh()` directly. Examples are `list_ready`, `read_item`,
`dependencies`, `comment`, `set_tags`, `find_open_pr`, `open_pr`, `pr_state`,
`whoami`, `tags_problem` and `visibility`. `GitHubHost` holds today's `gh` calls,
moved with their argv unchanged, so every existing test passes as it is
(REQ-011). `AzureHost` makes the same operations over Azure DevOps' REST API. A
test reads `loop.py`'s syntax tree and fails on any `self.gh(` outside
`GitHubHost`, which keeps the steps from forking later.

**Which host, per project (Q7, US-005).** A project's host comes from its
`origin`. github.com gives `GitHubHost` and dev.azure.com gives `AzureHost`.
The older `<organisation>.visualstudio.com` gives `AzureHost` too, read as the
same organisation. Any other host is refused with today's line (AC-001). The
factory's own loop, run without `--project`, stays on GitHub.

**The Boards project is the repo's project.** The work items come from the
Azure DevOps project named in origin's path. A team whose work items live in
another project isn't covered by this pass.

**What an Azure DevOps project refuses in this pass.** Each is one `ERROR`
line before anything is taken:
- `fork`
- `auto_merge`
- `review_label` and `label_own_prs`
- caller mode
- `loop.py review` and `grade` (Goal 2)

Each would otherwise call `gh` against a repo that isn't on GitHub. The
Constraints section asks for exactly this: a feature that can't hold for the
backend is refused, not run unguarded.

**Ready and blocked are tags (Q1, FS-004).** A WIQL query finds the open work
items that carry `loop-ready`, and the loop then matches the tag exactly on its
own side, never trusting `CONTAINS` alone. Open and done can't be state names,
since every process template names its states differently. They're the state
category (Proposed, InProgress, Resolved, Completed, Removed), read once per
work item type. A tag change is a read, then a JSON Patch with a `test` on
`/rev`, so a person's edit made in between isn't overwritten. Assigned to
someone else means `System.AssignedTo` names someone other than the identity
the loop signs in as.

**Dependencies mirror GitHub's.** Two sources count:
- `Depends on #N` lines in the description, after it's read as text (below).
- The work item's Predecessor links.

A dependency is met when its work item is in a Completed-category state and a
pull request linked to it was completed into `base`. One that's Completed with
no such pull request waits, with the reason given, as a closed GitHub issue
with unmerged work does.

**A work item's text is data (SEC-003).** `System.Description` and comments can
be HTML. A response gives each long-text field's format; Markdown is taken as
it is. HTML is turned into Markdown by a reader on `html.parser`:
- Headings, lists, links and code keep their shape, so `## Scope`, `Depends on`
  and a caller's required sections parse as they do on GitHub.
- Hidden content is flagged, as the loop-control skill flags `<!--` today:
  comments, `display:none`, `<script>` and `<style>`.

The result is quoted to the agents as an issue body is.

**The pull request (REQ-003).** The branch goes up through `git push`, as on
GitHub. git uses the person's own credential, which on Azure Repos is usually
Git Credential Manager, and the token is never put on git's command line. One
pull request is opened into `base` with `workItemRefs` naming the work item.
Its body is the one the GitHub loop writes. Once it's open, the loop reads the
pull request's policy evaluations once. It logs one `POLICY` line naming each
required policy that's rejected or still running, and does nothing about any
of them (Q9).

**Comments.** A work item comment is posted in Markdown. A comment on a pull
request is a new thread.

**Names in the log (OBS-001).** Work items and pull requests are numbered
separately in Azure DevOps, so `#N` is a work item and `!N` a pull request,
Azure DevOps' own mention syntax. `START` names the host.

### Requests

The client is a new module beside `loop.py`, on the standard library only
(Q2, NFR-002):

- **One base address.** Every call goes to `https://dev.azure.com/<organisation>`
  from origin. No `loop.json` key or environment variable can change it, so a
  clone can't send the token somewhere else. Tests point it at the fake by
  patching the module, nothing else. The loop's tests run it in-process
  (`loop.Loop`, `loop.main`), so a patch reaches every call, the end-to-end
  run in T019 included.
- **A fixed list of calls.** The client makes only the calls on a list of
  method, path template and api-version. A call off the list is refused before
  anything is sent. The list has no `PATCH` on a pull request and no
  `reviewers` path, so nothing can complete, approve or vote (REQ-009). That
  list is the barrier, not the identity's permissions. Microsoft's repository
  permissions page lists vote among what pull-request contributors can do, and
  a completion that no policy blocks needs nothing more.
- **The token (Q3, SEC-001).** It comes from `az account get-access-token` for
  Azure DevOps' resource. That runs in a subprocess of its own, outside `sh()`,
  whose failure logging would keep the output. Only the exit code is logged.
  The token is held in memory and sent only in an `Authorization` header. It's
  fetched again on a 401 or near expiry. It's never written, logged or put in a
  prompt.
- **A failure (OBS-002)** logs one line naming the operation and the HTTP status,
  never the body or a header.

**The request rate (Q8, NFR-001).** [Microsoft's rate-limit page](https://learn.microsoft.com/en-us/azure/devops/integrate/concepts/rate-limits)
sets a global limit of 200 TSTUs in any sliding five-minute window, per
identity, and publishes no per-request cost. The client does the following:
- honours `Retry-After`, as Microsoft asks
- slows to `X-RateLimit-Delay` while `X-RateLimit-Remaining` is low
- on a 429 (TF400733), waits `Retry-After`, tries once more, and then fails the
  call with one OBS-002 line

The loop keeps its calls per poll small: one WIQL query and one batch read of
the work items it returns. `poll_seconds` stays the knob. The pipelines limit on
the same page doesn't apply: the loop runs no pipeline.

**The calls whose shape matters, from Microsoft's REST reference (7.1), read 2026-12-10.** The full list
also holds plain reads: the signed-in identity, a work item type's states, the project, a batch of work
items, a pull request and a list of them, the project's tags, and the permission evaluation. T014 fixes the
whole list, and it is the one the fake serves.

| Operation | Call |
|---|---|
| Ready work items | `POST {project}/_apis/wit/wiql`, then a batch read of the ids |
| A work item's comments | `GET` and `POST {project}/_apis/wit/workItems/{id}/comments`, `7.1-preview.4`, `format=markdown` |
| Tags | `PATCH {project}/_apis/wit/workitems/{id}`, JSON Patch on `System.Tags`, a `test` on `/rev` first. The field's format is to be confirmed in T016 |
| Pull request | `POST {project}/_apis/git/repositories/{repo}/pullrequests` with `workItemRefs` |
| Pull request comment | `POST .../pullRequests/{id}/threads` |
| Policy evaluations | `GET {project}/_apis/policy/evaluations?artifactId=vstfs:///CodeReview/CodeReviewId/{projectId}/{prId}`, `7.1-preview.1` |

Two of these are preview api-versions. A preview can change under the loop, so
each one is pinned in the list, and a test fails when it's changed without the
list.

### Permissions each command needs (Q3, SEC-004)

The identity's own Azure DevOps permissions, which the customer's admin grants
and confirms. An Entra token from `az` carries everything the identity can do,
so the identity is the narrowing.

| What the loop does | Permission |
|---|---|
| Find and read work items | Work items: *View work items in this node*, on the project's area path |
| Tag and comment on a work item, link it to a pull request | Work items: *Edit work items in this node* |
| The two tags, if the project doesn't have them yet | Project: *Create tag definition*, once. Or a person creates the tags first, and the loop never needs it (to be confirmed in T016) |
| Push a branch | Repository: *Contribute* and *Create branch* |
| Open a pull request and comment on it | Repository: *Contribute to pull requests* |
| Read the project's visibility and its policy evaluations | Project: *View project-level information* |

**Never needed:**
- Repository permissions: *Bypass policies*, *Force push*, *Manage
  permissions*, *Edit policies*, *Delete repository*
- Anything at the organisation level
- Any project other than the cleared ones

T021 makes `check_setup.py` warn when the sign-in sees a project
`company/DATA.md` doesn't clear. That is SEC-004's sign-in half, deferred from
Phase 1.

### Security, for this pass

- **SEC-001:** the token stays in memory and in a header (*Requests*). A test
  signs in with a fake `az` that prints a sentinel token and fails if the
  sentinel shows up in `.loop/`, `loop.log` or any prompt.
- **SEC-002:** the script pushes, opens and comments, and the agents get none of
  it. `AZURE_DEVOPS_EXT_PAT` joins the names stripped from an agent's
  environment. The folder `AZURE_CONFIG_DIR` names is denied in the sandbox, as
  `XDG_CONFIG_HOME`'s folders are.
- **SEC-003:** the description reader above.
- **SEC-004:** the permissions table, and T021's check.
- **PRIV-002 (Q5):** an Azure DevOps project with no cleared `company/DATA.md`
  row for its organisation and project is refused at start. The guard's own
  `ado_cleared()` decides, so the loop and the session agree.
- **REQ-010:** before taking anything, a missing `az`, a signed-out `az`, a 401
  or a 403 on the start-up reads stops `run` with one line. So does the
  identity lacking a permission in the table, read through Azure DevOps'
  permission-evaluation call (to be confirmed in T020).

### Files

| File | Change |
|---|---|
| [`scripts/loop.py`](../../../scripts/loop.py) | `GitHubHost`, `AzureHost`, the host chosen per project, the refusals |
| [`scripts/azure_devops.py`](../../../scripts/azure_devops.py) (new) | Origin parsing, the client, the call list, the description reader |
| [`scripts/names.py`](../../../scripts/names.py) | `AZURE_DEVOPS_EXT_PAT` named as a secret |
| [`scripts/check_setup.py`](../../../scripts/check_setup.py) | The loop's Azure DevOps checks and SEC-004's sign-in half |
| [`tests/test_loop_host.py`](../../../tests/test_loop_host.py) (new) | The host seam |
| [`tests/test_loop_azure.py`](../../../tests/test_loop_azure.py) (new) | The Azure host, against the fake |
| [`tests/fake_azure_devops.py`](../../../tests/fake_azure_devops.py) (new) | The fake backend (FS-002) |
| [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md), [`skills/loop-control/SKILL.md`](../../../skills/loop-control/SKILL.md), [`steering/tickets.md`](../../../steering/tickets.md), [`examples/azure-devops/README.md`](../../../examples/azure-devops/README.md), [`CHANGELOG.md`](../../../CHANGELOG.md) | The loop on Azure Repos, the tags, the permissions |

### The fake backend (FS-002)

[`tests/fake_azure_devops.py`](../../../tests/fake_azure_devops.py) is an `http.server` on `127.0.0.1` that serves
exactly the client's call list. It is stateful: work items with tags, revisions,
states, links and comments, pull requests, and policy evaluations. It records
each call with its method, path, api-version and body. A call off the list gets
a 405 and fails the test that made it. So does a body the route doesn't expect,
such as a pull request with no `workItemRefs`. A fake `az` on `PATH` prints the
sentinel token, or fails when a test signs it out.

### Risks

- **The move in T011 and T012 is the largest change to `loop.py` in this spec.**
  The full loop suite passes before and after with no test edited, which is the
  check. Mixing a fix into the move is the risk, so a task moves calls and
  nothing else.
- **Preview api-versions** (comments, policy evaluations) can change. They're
  pinned, and a change shows as a failing call with its status.
- **Templates with no Completed-category state**, or custom states, are read
  from the type's states, so only a type with no Completed state at all leaves
  its dependents waiting. The reason says so.

### Open implementation questions

- **The customer's admin confirms the permissions table** before the first run
  against a real organisation. No task waits on it: every test runs against the
  fake.
- **Caller mode, `review` and `auto_merge` on Azure DevOps** are refused in this
  pass. Goal 2's pass decides `review`. `auto_merge` stays out of scope, as the
  spec says.
