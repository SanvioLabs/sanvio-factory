---
spec: SPEC-011
status: in-progress
created: 2026-12-07
updated: 2026-12-10
---

# Tasks: SPEC-011

Execution state for this spec. A fresh session resumes work by reading this
file's checkbox state and the Requirement Traceability table below, nothing
else. Task IDs (`T001`, `T002`, ...) are sequential across the whole spec, not
reset per phase, so a task is never ambiguous when cited elsewhere.

Every task carries the same three lines: the spec IDs it serves (any prefix),
the task IDs it depends on, and the command that proves it.

On Python 3.9 a `-k` that matches no test prints `Ran 0 tests` and exits 0, so every `-k`
command below passes today. A task is proved only when its command runs the tests it
names: read the count, and check the test fails before the change.

Phase 1 is Goal 4, the read-only session connector, which shipped first (Q6).
Phase 2 is Goal 1, the loop on Azure Repos, planned in plan-spec's second pass
on 2026-12-10 (PLAN.md, *Second pass*). Reviews (Goal 2), and standup and
work-report (Goal 3), get their tasks in a third pass.

## Phase 1: The read-only session connector (Goal 4)

- [x] T001 The guard holds a server named `azure-devops` to `ADO_LOOKUPS`: a listed tool runs, and any other tool of that server is refused, never asked
  - Requirements: REQ-008, AC-006, US-004
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_agent_hooks -k AzureDevOpsTools`
- [x] T002 The guard refuses every `azure-devops` call while no cleared `company/DATA.md` row names the organisation `.mcp.json` gives the server, refuses a call naming a project no cleared row names, and refuses any call naming no project, a search included
  - Requirements: SEC-005, PRIV-002
  - Depends on: T001
  - Verification: `python3 -m unittest tests.test_agent_hooks -k AzureDevOpsScope`
- [x] T003 The guard refuses the `az` commands that print an access token or a personal access token, as it refuses `gh`'s
  - Requirements: SEC-001
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_agent_hooks -k AzureToken`
  - Evidence: `-k AzureToken` ran 2 tests, OK; before the change it failed (failures=1). Azure CLI's token command (any case, inside `$()` too) and `azd`'s are refused; `az account show`, `az login`, `az devops project list` and `az version` run. Taking either new alternative out of `SECRET_COMMANDS` fails the test. The `az devops` extension keeps a personal access token in the keyring and has no command that prints it, so nothing else is listed (2026-12-10)
- [x] T004 `check_setup.py` checks an `@azure-devops/mcp` server's config without reading its `env`: named `azure-devops`, an exact version, `-a azcli`, and `-d` naming only core, work-items, repositories, wiki and search. It warns with the fix for each one that isn't
  - Requirements: SEC-001, SEC-004, NFR-002
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_check_setup -k AzureDevOpsConfig`
  - Evidence: `check_azure_devops()` finds a server by its name or by `@azure-devops/mcp` in its args, from the three files `check_mcp` reads, and reads only the name and args. `AzureDevOpsConfig` ran 12 tests and the run-with-the-others test 1, OK; they failed before the change. A server under another name, an unpinned version (`latest`, `^2.2.0`, `2`, `2.x`, none), a sign-in other than `azcli` (`pat`, `envvar`, `interactive`, none), no `-d`, and a domain beyond the five each warn with their fix, and no `env`, header or argument value is printed. Ten mutations, one per check, each fail the tests. `guard.py`'s `ADO_SERVER` and `ADO_PACKAGE` are imported, not copied (2026-12-10)
- [x] T005 `check_setup.py` warns when no cleared `company/DATA.md` row names the server's organisation, and when `az` is missing or not signed in, read from `az account show`'s exit code alone, its output never kept
  - Requirements: PRIV-002, REQ-010, AC-008, NFR-002
  - Depends on: T004
  - Verification: `python3 -m unittest tests.test_check_setup -k AzureDevOpsSignIn`
  - Evidence: `AzureDevOpsSignIn` ran 12 tests, OK; they failed before the change. For a server named `azure-devops` only, the check reads its organisation and cleared projects through `guard.py`'s own `ado_organisation()` and `ado_cleared()`, which now take a root, so it sees what the guard sees. It warns on no organisation, an organisation no `yes` row clears (or no `company/DATA.md`), no `az`, `az account show` exiting non-zero, and `az` not answering in 30 seconds. `az` runs once, with stdout and stderr to DEVNULL, and with no server it doesn't run. Ten mutations, one per check, each fail the tests (2026-12-10)
- [x] T006 [`examples/azure-devops/`](../../../examples/azure-devops/): a README covering `az login` as an identity that sees only the cleared projects (SEC-005), the pinned config, the domains, the `company/DATA.md` rows, what it can't do and the hosted server; and an `mcp-config.json` for an invented organisation, pinned to the latest release with `TOOLSET.md` re-read against `ADO_LOOKUPS`. A test checks the config passes `check_azure_devops()`, and that every tool the README names is in `ADO_LOOKUPS`
  - Requirements: US-004, REQ-008, PRIV-001
  - Depends on: T002, T004
  - Verification: `python3 -m unittest tests.test_azure_devops_example`
  - Evidence: `python3 -m unittest tests.test_azure_devops_example` ran 9 tests, OK. The config, copied to a root's `.mcp.json` with the README's `company/DATA.md` row and a signed-in `az`, passes `check_azure_devops()`; the row clears `Website` through `guard.ado_cleared()`; the tools *What it can read* lists are exactly `ADO_LOOKUPS`; each tool *What it can't do* names gets the guard's not-a-lookup refusal; any other tool name in the README fails the test. Pinned to 2.11.1, the latest on npm on 2026-12-10: its `TOOLSET.md` and the sources of the five domains were read, and every lookup only reads, in every action, and takes `project`. Eight mutations to the config, the README and `ADO_LOOKUPS` each fail the tests. The example's CHANGELOG entry is in this change, as the repo's rule asks; T008 keeps the [`AGENTS.md`](../../../AGENTS.md) row (2026-12-10)
- [x] T007 [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) says what the Azure DevOps connector may do: lookups only, held to `ADO_LOOKUPS` and the cleared projects, with a row in Approved tools and one in `company/DATA.md` per project. Its restricted-data rule names work items, wiki pages and pull requests
  - Requirements: PRIV-003, REQ-008, PRIV-002
  - Depends on: T006
  - Verification: `python3 -m unittest tests.test_steering -k azure_devops`
  - Evidence: `python3 -m unittest tests.test_steering -k azure_devops` ran 3 tests, OK; they failed before the change. The paragraph sits under *Approved tools*, names the server `azure-devops`, `ADO_LOOKUPS`, the refusals (any other tool, no project, an uncleared project), the Approved tools row and the `company/DATA.md` row per project, and an identity that sees only those projects. *Restricted data* now names issues, work items, wiki pages and pull requests a connector reads. Four mutations, one per claim, each fail the tests (2026-12-10)
- [x] T008 The example's row in [`AGENTS.md`](../../../AGENTS.md) and the [`CHANGELOG.md`](../../../CHANGELOG.md) entry, and the full suite passes with no GitHub test's expected result changed
  - Requirements: REQ-011, AC-009
  - Depends on: T007
  - Verification: `python3 -m unittest tests.test_azure_devops_example -k listed && python3 -m unittest discover -s tests`
  - Evidence: `-k listed` failed before the [`AGENTS.md`](../../../AGENTS.md) row and passes after. `python3 -m unittest discover -s tests` on this branch, stacked on T009: 4254 tests in 1716 s, OK (skipped=31). Since the commit before T001, [`tests/`](../../../tests/) gained 586 lines and lost 3, each of the 3 a list T009 extended with every entry kept, so no existing test's expected result changed. The example's CHANGELOG entry went in with T006, as the repo's rule asks (2026-12-10)
- [x] T009 The gaps the example's review found: the guard refuses `~/.azure/`, where `az` keeps its tokens, as it refuses `~/.aws/`; a wiki url's project is read as Azure DevOps writes it, `%20` for a space; and `check_setup.py` warns when `npx` is missing
  - Requirements: SEC-001, PRIV-002, NFR-002
  - Depends on: T005, T006
  - Verification: `python3 -m unittest tests.test_agent_hooks -k AzureCredentials -k wiki_url && python3 -m unittest tests.test_check_setup -k npx`
  - Evidence: added after the reviewer agent read T006's README against the code on 2026-12-10. `AzureCredentials` (3 tests), the `%20` wiki test and `test_no_npx_warns` failed before the change and pass after. `~/.azure/` files are refused to Read, Edit, Grep and `cat`, any case, and the folder to a search and a `.azure/*` glob; `azure-pipelines.yml`, `.azure-pipelines/`, `.azuredevops/` and `docs/azure.md` stay readable. Five mutations, one per change, each fail the tests. [`.claude/settings.json`](../../../.claude/settings.json)'s `permissions.deny` refuses `**/.azure/**` and `~/.azure/**` to Read and Edit as well (Pat, 2026-12-10); the deny-list tests fail without those rules (2026-12-10)
- [x] T010 The independent review's findings: the guard reads a wiki url, the Azure token commands and the files under `.azure/` as what consumes them does; an agent's change to `company/DATA.md` or `.mcp.json` asks the person and refuses the loop; the example's test reads only tracked configs
  - Requirements: SEC-001, SEC-005, PRIV-001, PRIV-002
  - Depends on: T009
  - Verification: `python3 -m unittest tests.test_agent_hooks -k a_wiki_url -k options_anywhere -k any_depth_and_by_glob -k AzureDevOpsScopeFiles && python3 -m unittest tests.test_azure_devops_example`
  - Evidence: the 7 new tests failed before the change (failures=8, errors=1) and pass after. Ten mutations, one per change, each fail them. The reviewer's re-check found the token-command and scope-file fixes partial and the cache's name unmatched; the second round's tests failed before it (failures=4, errors=1) and pass after, and eight more mutations each fail them. The full hooks suite passes. The example's test passes with an untracked `.mcp.json` naming the server, and fails, naming the file without printing it, when one is tracked. test_agent_hooks, test_kiro_guard, test_usage_scrub, test_usage, test_check_setup, test_azure_devops_example, test_context_connector, test_steering, test_skills, test_devcontainer: OK. SEC-004's sign-in half deferred by Pat (2026-12-10)

## Phase 2: The loop on Azure Repos (Goal 1)

T011 to T020's commands name test files that don't exist yet, so each fails today. T021 and T022 name
`-k` filters that match nothing today, so they run 0 tests and pass: read the count, as the note above says. T011 and T012 move code and nothing else: each also runs the
loop's existing suites, which must pass with no test edited.

- [x] T011 The host seam, issue side: `discover`, `read_issue`, `dependencies`, `comment`, `block`, `retry_blocks`, `clear_blocked`, `run_one`'s checks, `scale`'s issue edits, `missing_labels`, `whoami` and `private_repo_problem` call named operations on a `GitHubHost`, which makes the same `gh` calls with the same argv. No behaviour changes
  - Requirements: FS-003, REQ-011, US-005
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_loop_host -k IssueSide && python3 -m unittest tests.test_loop tests.test_loop_windows`
  - Evidence: `-k IssueSide` ran 3 tests: failures=12, errors=2 before the change, OK after. The issue side's 21 `gh` calls are 15 `GitHubHost` operations, each returning gh's (exit code, output) in the shape its docstring names, and the loop reaches the host through `Loop.host`, made on first use. `Loop.gh()` stays the transport, so tests that patch it still see every call. `scale`'s pull request calls are T012's. `python3 -m unittest tests.test_loop tests.test_loop_windows`: 1503 tests in 1075 s, OK (skipped=3), with no test edited. Six mutations (an operation's argv, a call put back in a step, the host not kept, a label edit's flag) each fail the new test. No CHANGELOG entry: nothing behaves differently (2026-12-10)
- [x] T012 The host seam, everything else: the pull request calls on `run`'s path (`open_pr`, `pr_review`, `scale`, `label_pr`, `tidy`, `close_tidied`, `update_pr`, `comment_on_pr`, `check_fork`), and `review`, `grade` and `auto_merge`'s calls, move into `GitHubHost` the same way. A test reads `loop.py`'s syntax tree and fails on any `self.gh(` outside `GitHubHost`
  - Requirements: FS-003, REQ-011
  - Depends on: T011
  - Verification: `python3 -m unittest tests.test_loop_host -k NoGhOutsideTheHost && python3 -m unittest tests.test_loop tests.test_loop_windows`
  - Evidence: `-k NoGhOutsideTheHost` ran 2 tests: failures=1, errors=22 before the change, OK after. The other 24 `gh` calls are 22 more `GitHubHost` operations, moved by a script that reads `loop.py`'s syntax tree and refuses a call it has no rule for, so each call's arguments are the ones it had. No call to `gh` is left outside `GitHubHost`, and `merge` is the host's only merge, which only `auto_merge`'s `merge_held` calls. `python3 -m unittest tests.test_loop tests.test_loop_windows`: 1503 tests in 1128 s, OK (skipped=3), with no test edited. Six mutations (merge's head check, the order of a list's arguments, a comment's stdin, a call put back in a step, a draft flag, the fork's path) each fail the new tests. No CHANGELOG entry: nothing behaves differently (2026-12-10)
- [x] T013 [`scripts/azure_devops.py`](../../../scripts/azure_devops.py) reads an Azure Repos origin as organisation, project and repository: `https://dev.azure.com/...`, with or without a user, the SSH form, the older `<organisation>.visualstudio.com`, and a project or repository name with spaces percent-encoded. Anything else, github.com included, is not Azure Repos
  - Requirements: REQ-001, AC-001
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_loop_azure -k AzureOrigin`
  - Evidence: `-k AzureOrigin` ran 4 tests: an error before the change (no module), OK after. `repo_of()` reads the HTTPS form with or without a user, the SSH form with or without `ssh://`, both `visualstudio.com` forms, `DefaultCollection` included, and a repository named as its project under the organisation alone. A name is decoded once, so `%20` reads as a space. github.com, other hosts, lookalike hosts, `http`, a query or fragment, an extra path segment, and a name that decodes to a slash, a backslash, a control character, a dot segment or another `%` are not Azure Repos. A password in the URL is never kept. Seven mutations each fail the tests; an eighth, the `.`/`..` check, survived because a leading dot is already refused, so that check came out. Nothing calls it yet, so no behaviour changes and no CHANGELOG entry (2026-12-11)
- [x] T014 The client and the fake backend. The client calls only its fixed list of method, path template and api-version, refusing any other unsent. Its base address is `https://dev.azure.com/<organisation>`, settable by no config or variable. It takes the token from `az` for Azure DevOps' resource in a subprocess of its own, keeps only its exit code when that fails, and sends it in a header only. It honours `Retry-After` and `X-RateLimit-Delay`, retries a 429 once, and logs one line per failed call naming the operation and status. [`tests/fake_azure_devops.py`](../../../tests/fake_azure_devops.py) serves exactly the list, records each call, and fails the test on a 405. Confirm the resource ID against `az`'s own documentation and record its source here
  - Requirements: FS-002, SEC-001, NFR-001, NFR-002, OBS-002, REQ-009, AC-007
  - Depends on: T013
  - Verification: `python3 -m unittest tests.test_loop_azure -k AzureClient`
  - Evidence: `-k AzureClient` ran 20 tests: errors=19 before the change, OK after. `azure_devops.CALLS` holds 15 calls; [`tests/fake_azure_devops.py`](../../../tests/fake_azure_devops.py) serves exactly those, at their api-version and content type, and every test fails on a call it refused. A call off the list, a missing path name, or a caller setting the project, repository or api-version is refused before `az` runs or anything is sent. No call on the list is a PATCH, PUT or DELETE on a pull request, a `reviewers` path or a merge (AC-007's list half). A redirect is never followed: urllib would carry the Authorization header to whatever host it named. The resource ID is Microsoft Learn's, *Use Microsoft Entra tokens with the Azure CLI* (read 2026-12-11), and a token is fetched again after 50 minutes or on a 401, once. A 429 waits `Retry-After` and retries once; a wait over 300 seconds fails at once; `Retry-After` on a success, or `X-RateLimit-Remaining` at 0 with a delay, puts off the next call. A failure is one line, `azure-devops <operation>: HTTP <status>`, and `az`'s failure keeps only its exit code. A sentinel token never reaches a log line or an error. 16 mutations each fail the tests (one by hanging the run, a 429 retried for ever). Nothing calls the client yet, so no CHANGELOG entry (2026-12-11)
- [x] T015 A work item's description and comments become the text the loop reads: Markdown as it comes, HTML through a reader on `html.parser` that keeps headings, lists, links and code, so `## Scope`, `Depends on` and a caller's sections parse. Hidden content (HTML comments, `display:none`, `<script>`, `<style>`) is flagged as `<!--` is. Confirm from the REST reference how a response says a field's format
  - Requirements: SEC-003, REQ-002
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_loop_azure -k WorkItemText`
  - Evidence: `-k WorkItemText` ran 11 tests: errors before the change, OK after. `azure_devops.markdown_of()` passes Markdown through as it is, and reads text carrying one of the tags Azure Boards' editor writes as HTML. A ticket written in the editor gives the same `work_order_missing()`, `scope_paths()` and `depends_on()` answers a GitHub issue does. Hidden text (an HTML comment, `display:none`, `visibility:hidden`, a zero font size or opacity, the `hidden` attribute, `<script>`, `<style>`, `<template>`, `<noscript>`) becomes one HTML comment, with any `--` in it broken, so it can't close early or open another. The loop's existing `unread()` then holds it back as it does an issue's `<!--`. The format question: Microsoft documents `multilineFieldsFormat`, which says a field's format, only in the 7.2-preview GET (read 2026-12-11), so the reader reads the text itself rather than pin a second preview api-version. 19 mutations each fail the tests. Nothing calls it yet, so no CHANGELOG entry (2026-12-11)
- [x] T016 `AzureHost`'s issue side, against the fake. It finds ready work items by WIQL and matches the tag exactly itself. It reads open and done from each type's state categories, and skips one assigned to someone else. It reads a work item with its links and comments. Dependencies come from `Depends on` lines and Predecessor links: met when Completed and a linked pull request was completed into `base`. It comments in Markdown, and changes tags with a `test` on `/rev`. Each project needs both tags, or the identity's right to create them. Visibility comes from the project. Confirm `System.Tags`' patch format and the tag permission, and record both here
  - Requirements: REQ-002, REQ-004, FS-004, US-001
  - Depends on: T011, T014, T015
  - Verification: `python3 -m unittest tests.test_loop_azure -k AzureIssues`
  - Evidence: `-k AzureIssues` ran 15 tests: errors=15 before the change, OK after. `AzureHost` in [`scripts/loop.py`](../../../scripts/loop.py) answers GitHubHost's issue operations in their shapes, so `discover`, `fresh`, `dependencies` and `block` run unchanged against the fake's stateful Boards. In detail:
    - WIQL in the repo's project, then the tag matched whole on the loop's side, and the open and closed states read from each type's categories, once per type: Completed is closed as completed, Removed as not planned.
    - Batch reads of up to 200 ids (Microsoft Learn, *Work Items - List*), and a tag's quote can't leave the query.
    - An assignee and the signed-in account compared casefolded. The account is the token's `upn` or `unique_name` claim, read in the client with no call, since Microsoft documents no connection-data call.
    - Dependencies: Predecessor links are `System.LinkTypes.Dependency-Reverse` (Microsoft Learn, *Link type reference*), and a merged change closed a work item when a linked pull request was completed into `base`. A missing work item or pull request is an answer, not a logged error (`missing_ok`).
    - Tags: a change is a JSON Patch on `/fields/System.Tags`, `"; "`-separated, as the update page's samples show, behind a `test` on `/rev`. A person's edit in between fails the change with a 412 rather than being overwritten, and a change that holds already sends nothing. Creating a tag needs the project's *Create tag definition*, which Contributors have by default (Microsoft Learn, *Add tags to work items*); T020 checks the identity holds it.
    - The loop reads only a work item's body, as with a GitHub issue, so the comment-reading call left `CALLS`.
    - `azure_devops` is imported when an `AzureHost` is made, not with `loop.py`: the reusable review workflows copy `loop.py` with the modules it imports at the top alone, and a top-level import failed 20 of `tests.test_review_pr_reusable`.
  - Tests: 19 mutations each fail the tests. `python3 -m unittest tests.test_loop tests.test_loop_windows`: 1503 tests in 1193 s, OK (skipped=3), with no test edited. Nothing makes an `AzureHost` yet (T018 does), so no CHANGELOG entry (2026-12-11)
- [x] T017 `AzureHost`'s pull request side, against the fake. It finds an open pull request by source branch and opens one into `base` with `workItemRefs`. It comments on a pull request as a new thread, and reads a pull request's state for `tidy` and `update_prs`. Once one is open, it reads the policy evaluations and logs one `POLICY` line per required policy that's rejected or running, doing nothing about them. The push stays `git push`
  - Requirements: REQ-003, REQ-009, AC-007
  - Depends on: T012, T014
  - Verification: `python3 -m unittest tests.test_loop_azure -k AzurePulls`
  - Evidence: `-k AzurePulls` ran 19 tests: failures=1, errors=18 before the change, OK after. `AzureHost` in [`scripts/loop.py`](../../../scripts/loop.py) now answers every operation `GitHubHost` has (a test holds the two lists equal), in gh's shapes, so `open_pr`, `publish`, `tidy`, `close_tidied` and `update_prs` run unchanged. In detail:
    - A pull request is named by its web url (`repository.webUrl` + `/pullrequest/` + id) or its id. Anything else answers 1 with no call.
    - Found by `searchCriteria.sourceRefName` and `searchCriteria.status=active` (Microsoft Learn, *Pull Requests - Get Pull Requests*). One with `forkSource` reads as cross-repository, so `from_us()` passes it by.
    - Opened from `refs/heads/<branch>` into `refs/heads/<base>` with `workItemRefs` naming the work item. `create_pr` takes `issue=`, which `GitHubHost` ignores and gh's arguments don't change. Status: active is OPEN, abandoned CLOSED, completed MERGED, and `closedDate` is trimmed to the second, the format `record_closed()` keeps.
    - The description is cut to 4000 characters, the most Azure Repos' own form takes, with a closing line saying the whole text is in `.loop/issue-N/`. Microsoft's REST reference gives no limit (the create page was read in full on 2026-12-11), so the cut costs some text at worst. A refused description would cost the pull request.
    - Then the policy evaluations, once (`artifactId` `vstfs:///CodeReview/CodeReviewId/{projectId}/{prId}`, `7.1-preview.1`). The loop writes one `POLICY` line for each blocking (`configuration.isBlocking`) policy that's rejected, queued or running, naming it by `configuration.type.displayName` cut to one line, and does nothing else. Queued is counted with running, because it holds completion back the same way. If the evaluations can't be read, one `POLICY` line says so and the pull request stands.
    - A comment is a new thread whose status is `closed`, since the loop's comments are a record, not a review point. Microsoft documents a *Check for comment resolution* policy but doesn't say whether a closed thread counts as resolved. If it doesn't, a person resolves the thread. The request uses the enum names (`text`, `closed`), which the reference's tables list. Its one sample uses numbers.
    - No review is read from an Azure Repos pull request (Goal 2): `review_comments` answers empty. Forks, pull request labels, the reviewer, grading and merging answer 1 with no call. T018 refuses the settings that reach them.
  - Tests: 20 mutations each fail the tests. The one thing left to T019 is dropping `issue=number` at `publish`'s call: that only shows in a whole run. `python3 -m unittest tests.test_loop tests.test_loop_windows`: 1503 tests in 1178 s, OK (skipped=3), with no test edited. Nothing makes an `AzureHost` yet (T018 does), so no CHANGELOG entry (2026-12-11)
- [x] T018 Wiring. `project_root()` accepts an Azure Repos origin and still refuses every other host with today's line. A project gets its host from origin, and the factory's own loop stays on GitHub. An Azure DevOps project is refused at start, with one `ERROR` line each, for: no cleared `company/DATA.md` row for its organisation and project (through `guard.ado_cleared()`), `fork`, `auto_merge`, `review_label` or `label_own_prs`, or caller mode. `review` and `grade` refuse it too (Goal 2)
  - Requirements: REQ-001, AC-001, PRIV-002, US-005, FS-001
  - Depends on: T013, T016, T017
  - Verification: `python3 -m unittest tests.test_loop_azure -k AzureProject`
  - Evidence: `-k AzureProject` ran 11 tests: failures=19, errors=4 before the change, OK after. In detail:
    - `azure_origin()` in [`scripts/loop.py`](../../../scripts/loop.py) names the Azure Repos repository a clone's origin is on. As `origin()` does for GitHub, the configured URL and the one git fetches from, after `insteadOf` rules, both have to name it. `project_root()` accepts such a clone. Every other host still gets today's line, a look-alike host included.
    - `Loop.host` is an `AzureHost` for a project on Azure Repos, signed in through `azure_devops.Client`, whose failures log as `ERROR`. Every other project, and the factory's own loop, keeps `GitHubHost`. The property reads origin in the clone through the Loop's own `sh()`, so a caller project's reads run with hooks and fsmonitor off, as `TestCallerCommands` requires: the first full run caught a plain `git` there. It's `sh()` and not `git()` because the read is the clone's, not a worktree's, and the second full run showed `TestSandboxStrict` counting it as a worktree's.
    - `run` and `run-one` refuse it in `main()` before a `Loop` is made, one `ERROR --project` line per problem, through `azure_problems()`:
      - no `company/DATA.md` row clearing its organisation and project, which the guard's own `ado_cleared()` decides, or a guard that can't be loaded
      - `fork` set
      - `auto_merge` enabled, or not an object
      - `review_label` set
      - `label_own_prs` true
      - caller mode
    - `review` and `grade` refuse it (Goal 2). `stop` still works for a refused project, so a loop already running can always be stopped.
    - `guard_reads()` now loads the guard through `factory_guard()`, which `azure_problems()` shares.
  - Tests: 18 mutations, of which 16 failed the tests. Of the two that survived, one was a redundant condition: `azure_origin()` answers only for a clone `origin()` already reads as off github.com, so the condition went. The other was `auto_merge` set to something other than an object, which now has a case. `python3 -m unittest tests.test_loop tests.test_loop_windows`: 1503 tests in 1244 s, OK (skipped=3), with no test edited. CHANGELOG entry: *The loop works a project on Azure Repos* (2026-12-11)
- [x] T019 One run end to end against the fake. A work item tagged ready ends with one pull request into `base` linked to it, and the ready tag is off. A work item whose rounds run out ends tagged `loop:blocked`, with one comment saying why, and no pull request. `loop.log` names work items `#N` and pull requests `!N`, and `START` names the host. Confirm `!N` is Azure DevOps' pull request mention
  - Requirements: AC-002, AC-003, REQ-002, REQ-003, REQ-004, OBS-001, US-001
  - Depends on: T018
  - Verification: `python3 -m unittest tests.test_loop_azure -k AzureRun`
  - Evidence: `-k AzureRun` ran 3 tests: one whole `run --once`, one `run-one`, and one run whose rounds ran out. Each runs with the real `loop.py`, test_loop's stand-in agent, a project whose origin is a local bare repository (so git really pushes), and the fake backend. `azure_origin()` is patched to name the Azure Repos repository the clone stands for, which `AzureProject` already tests. The run itself needed no change after T016 to T018. Before `log_host()`, the whole run failed only on the missing `START` line and the blocked run passed. The `run-one` test came with `log_host()`:
    - **AC-002:** work item 3, tagged `loop-ready`, ends with one pull request from `refs/heads/loop/issue-3` into `refs/heads/main`, `workItemRefs` naming 3. The tag is off, one comment on the work item names the pull request, and the branch is on origin. No call completes, approves or votes, and `gh` is never run.
    - **AC-003:** with every review `FIX`, the work item ends tagged `loop:blocked`, with one comment saying why, and no pull request.
    - **OBS-001:** `run` and `run-one` log `START on Azure DevOps: <organisation>/<project>/<repository>` (`log_host()`), so the log says which host its `#N` and pull request urls are on. Work items are `#N`, as issues are. Pull requests are named by their web url (`#3 SCALE PR opened https://dev.azure.com/.../pullrequest/101`), as GitHub's are. Where a block names one, it says "pull request #N" in words, as on GitHub, which the words keep apart from a work item's `#N`. The plan's `!N` isn't used: Microsoft's documentation that we read didn't confirm it as Azure DevOps' pull request mention. A url can't be mistaken for a work item.
  - Tests: 7 mutations each fail the tests, among them dropping `issue=number` at `publish`'s `create_pr` call, which T017 left to this task. `python3 -m unittest tests.test_loop tests.test_loop_windows`: 1504 tests in 1360 s, one failure, with no test edited. The failure was `TestHeldCommands.test_a_forker_in_a_group_of_its_own_is_gone_when_it_returns`, which gives a forking child 5 s to die and touches no host code. It passed 3 times out of 3 on its own, so it reads as load timing; CI's full run is the check. The `START` line is part of the Azure Repos work *The loop works a project on Azure Repos* announced, and logs nothing on GitHub, so no entry of its own (2026-12-11)
- [x] T020 Sign-in and secrets. Each of these stops `run` with one line before anything is taken, and the fake records no write: no `az`, a signed-out `az`, a 401, a 403, and an identity lacking a permission in the plan's table (read through Azure DevOps' permission-evaluation call; confirm it). A fake `az` prints a sentinel token, and the sentinel never shows in `.loop/`, `loop.log` or a prompt. `AZURE_DEVOPS_EXT_PAT` is stripped from agents' environment, and `AZURE_CONFIG_DIR`'s folder is denied in the sandbox. Every command, run against a fake that refuses completing, approving and voting, never asks for one
  - Requirements: REQ-010, AC-008, SEC-001, SEC-002, REQ-009, AC-007
  - Depends on: T019
  - Verification: `python3 -m unittest tests.test_loop_azure -k AzureSignIn -k AzureSecrets -k NeverCompletes`
  - Evidence: `-k AzureSignIn -k AzureSecrets -k NeverCompletes` ran 12 tests: failures=13 before the change, OK after. In detail:
    - **REQ-010, AC-008:** `preflight()`, which `run` and `run-one` both pass through before taking anything, calls `AzureHost.ready_to_run()`. That reads the project, then the repository (a new read-only `repository` call on the list), then the identity's permissions through `POST _apis/security/permissionevaluationbatch` (7.1). The evaluations are on the Git Repositories namespace `2e9eb7ed-3c0a-47d4-87c1-0ffdd275fd87`, token `repoV2/{projectId}/{repoId}`: Contribute 4, Create branch 16, Contribute to pull requests 16384. These are the API and bits our notes took from Microsoft Learn's security namespace reference, and the fake answers in that shape. `alwaysAllowAdministrators` is false, and an evaluation the answer leaves out counts as lacking. Each case stops the run with one `ERROR` line naming why and what the identity needs, with no write recorded and no agent started: no `az`, a signed-out `az` (its own output stays out of the line), a 401 (retried once with a fresh token), a 403, and each missing permission by name. The client's own line is held back during the check, so a stop is one line.
    - The work item permissions show in the reads every run makes. A refused tag change blocks that one item with its HTTP status, as any failed call does.
    - **Tags:** a missing ready or blocked tag is one `WARN` on Azure DevOps, not a stop, because a tag exists in Azure Boards once a work item carries it. The loop's first tag change makes it, given *Create tag definition*. This is the Azure DevOps labels message T018's notes left open.
    - **SEC-001:** a whole run, with `az` printing a sentinel token, leaves neither the token nor its claims part in any file under `.loop/` (the log included) or in anything the stand-in agent received: its prompts, argv and environment.
    - **SEC-002:** `AZURE_DEVOPS_EXT_PAT` joins `names.SECRET_ENV`, so it's taken out of every agent's environment, and `usage_scrub.py` redacts it. `sandbox_denials()` denies `AZURE_CONFIG_DIR`'s folder when it's an absolute path, as it does `GH_CONFIG_DIR`. `~/.azure` was already denied.
    - **REQ-009, AC-007:** no call on the list is a PATCH, PUT or DELETE on a pull request or names reviewers, votes, completion, approval or merging. Every loop command (`run --once`, `run-one`, `review`, `grade`, `stop`), run through `main()` against the fake, which refuses anything off the list, made no such request and ran no `gh`.
  - Tests: 12 mutations, 11 failing the tests. The survivor was an explicit sign-in call before the first read, which fetches the token itself and fails the same way, so it went. `python3 -m unittest tests.test_loop tests.test_loop_windows`: 1504 tests in 1145 s, OK (skipped=3), with no test edited. CHANGELOG entry: *The loop checks its Azure DevOps sign-in before it takes anything* (2026-12-11)
- [x] T021 `check_setup.py`, for a project with an Azure Repos origin, checks that its `company/DATA.md` row is cleared, that `az` is signed in, and that `git` can reach origin (exit codes only). It warns when the sign-in sees projects no row clears, giving the count and never the names. That is SEC-004's sign-in half, deferred from Phase 1
  - Requirements: SEC-004, REQ-010, PRIV-002, NFR-002
  - Depends on: T018
  - Verification: `python3 -m unittest tests.test_check_setup -k AzureDevOpsLoop`
  - Evidence: `-k AzureDevOpsLoop` ran 11 tests: errors=11 before the change, OK after. `check_azure_devops_loop()` in [`scripts/check_setup.py`](../../../scripts/check_setup.py), part of every setup check, finds each project under [`projects/`](../../../projects/) whose origin is on Azure Repos through `loop.py`'s own `azure_origin()`, then:
    - says what `run` would refuse at start, from `loop.py`'s own `azure_problems()`, so the check and the loop never disagree: no cleared `company/DATA.md` row (PRIV-002), or a setting Goal 1 leaves out
    - checks `az` is installed and signed in, by `az account show`'s exit code alone, once
    - checks `git` reaches origin by `git ls-remote origin HEAD`'s exit code alone, with `GIT_TERMINAL_PROMPT=0` and `GCM_INTERACTIVE=never` so a missing credential fails rather than waits. A caller's repo isn't asked: the loop refuses it, and its git runs nothing here.
    - only when signed in, lists the projects the sign-in sees in each organisation (a new read-only `projects` call on the client's list) and warns with how many no row clears, never their names (SEC-004's sign-in half). A list it can't read is said.
  - No project on Azure Repos is a PASS that asks nothing. Every problem is a WARN, as the session connector's check is. The fix says Git Credential Manager for git and `az login` for the sign-in.
  - Tests: 12 mutations, 11 failing the tests. The survivor, listing projects with `az` signed out, now has an assertion and fails them. `python3 -m unittest tests.test_check_setup tests.test_loop_azure`: 212 tests, OK. CHANGELOG entry: *The setup check covers a loop on Azure Repos* (2026-12-11)
- [x] T022 The docs: [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md) gets the loop on Azure Repos (tags, the host per project, what's refused, the request rate); [`skills/loop-control/SKILL.md`](../../../skills/loop-control/SKILL.md) gets tagging a work item in place of `gh issue edit`; [`steering/tickets.md`](../../../steering/tickets.md) gets a work item's description; [`examples/azure-devops/README.md`](../../../examples/azure-devops/README.md) gets the loop's setup, the permissions table and Git Credential Manager; [`CHANGELOG.md`](../../../CHANGELOG.md) gets an entry with its `**Controls:**` line
  - Requirements: US-001, SEC-004, PRIV-002
  - Depends on: T019, T020, T021
  - Verification: `python3 -m unittest tests.test_azure_devops_example -k loop && python3 -m unittest tests.test_steering tests.test_skills`
  - Evidence: `-k loop` ran 5 tests (`LoopDocs`), which fail on the docs before this change and pass after; `test_steering` and `test_skills` ran 202, OK. Each test holds a doc to the code:
    - [`examples/azure-devops/README.md`](../../../examples/azure-devops/README.md) (*The loop on Azure Repos*) names each permission `AzureHost.GIT_NEEDED` checks before a run, and the ones never needed. It also names Git Credential Manager and the setup check's `azure-devops loop` line, and gives the loop an `az` sign-in of its own through `AZURE_CONFIG_DIR`, a folder the sandbox denies.
    - [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md) (*On a project on Azure Repos*) names everything `run` refuses at start, the request rate's `Retry-After`, and the `POLICY` lines.
    - [`steering/tickets.md`](../../../steering/tickets.md) (*On Azure Boards*) says the loop reads the Description alone, so a process with a separate Acceptance Criteria field needs the criteria there.
    - [`skills/loop-control/SKILL.md`](../../../skills/loop-control/SKILL.md) step 6 says how to put a work item on the loop: read through the connector, tagged by the person in Azure Boards, since a session can't change a work item.
  - The loop's own sign-in: the session connector's README asks for a Reader, and the loop needs Contribute, so the README has the loop sign in through its own `AZURE_CONFIG_DIR`. One identity for both would give the session's sign-in write access within the cleared projects, and the guard would be its only barrier against writes. That's the owner's call, raised with this change. Ruled 2026-12-12: two identities, the loop on its own (SPEC.md Q10).
  - The CHANGELOG entry, *The docs cover the loop on Azure Repos*, has no `**Controls:**` line: `controls.py touched` finds no control whose evidence these files are (2026-12-11)
- [x] T023 The full suite and bandit pass, and no GitHub test's expected result changed since T011's parent commit
  - Requirements: REQ-011, AC-009
  - Depends on: T022
  - Verification: `python3 -m unittest discover -s tests && uvx bandit==1.9.4 -q -r scripts .claude/hooks tools examples -x '*/tests/*,*/node_modules/*' --severity-level medium --confidence-level medium`
  - Evidence: `python3 -m unittest discover -s tests`: 4461 tests in 2129 s, OK (skipped=35). The bandit command as given exits 0; its only output is `nosec` notes on lines that already carry one. Run on the T022 branch, which holds T011 to T022 on main as of #972.
  - No GitHub test changed: since T011's parent commit, no SPEC-011 commit touches [`tests/test_loop.py`](../../../tests/test_loop.py) or [`tests/test_loop_windows.py`](../../../tests/test_loop_windows.py). The only test lines SPEC-011 removed are in [`tests/test_loop_azure.py`](../../../tests/test_loop_azure.py) and [`tests/fake_azure_devops.py`](../../../tests/fake_azure_devops.py), which this spec created, where fixtures moved into shared mixins. Its other test changes add classes and leave the existing ones as they were (2026-12-11)


### Phase 2b: what the Goal 1 review found

- [x] T024 A Markdown description stays Markdown (Review Findings, HIGH, REQ-002). A tag name inside a code span or a fenced block, a `<!--`, or an inline tag in running text doesn't make the text HTML: only a block element Azure Boards' editor writes (`div`, `p`, `br`, a list or a heading) outside code does. Whichever reading is taken, every `Depends on #N` line the raw text holds is still a dependency, so a misread waits rather than builds early
  - Requirements: REQ-002, SEC-003
  - Depends on: T023
  - Verification: `python3 -m unittest tests.test_loop_azure -k WorkItemText -k AzureIssues`
  - Evidence: the verification command with `-k MarkdownStaysMarkdown` added: 31 tests, OK. `MarkdownStaysMarkdown` failed 6 subtests before the change. [`scripts/azure_devops.py`](../../../scripts/azure_devops.py)'s `is_html()` takes the HTML path for a block element or a `script`, `style`, `template` or `noscript` tag outside code, and for an inline tag outside code that hides its text (`display:none` and the like, or `hidden`), so hidden markup is still found and held back; a `<!--` alone stays Markdown, as the task says. `AzureHost.blocked_by` adds the raw description's `Depends on` numbers to the Predecessor links: `test_a_depends_on_line_the_html_reading_runs_together_still_waits` shows the HTML reading losing the line and the loop waiting anyway. 5 of 5 mutations caught in a full scratch copy after a passing baseline (the raw-text union, `is_html` always true, no code stripping, no hidden attribute, no hiding tag). A loop-suite run on T024's own branch was stopped before it finished; the whole suite's run on 7fcdefa, which holds T024 to T027, is under Verification Evidence (2026-12-11)
- [x] T025 No agent starts on a work item the identity can't edit (Review Findings, HIGH, REQ-010, AC-008). Before a work item is taken, Azure DevOps is asked to validate, without saving, its tag change, and a refusal passes that item over with one `ERROR` line naming *Edit work items in this node*. Revised 2026-12-11 from "`run` stops before taking anything", asked of the first ready work item at start, which let one item stop every other. On Azure DevOps, a ready tag `publish` couldn't take off is an `ERROR` line naming the work item, not silence; GitHub's path is unchanged
  - Requirements: REQ-010, AC-008
  - Depends on: T024
  - Verification: `python3 -m unittest tests.test_loop_azure -k AzureSignIn -k AzureRun`
  - Evidence: the command with `-k AzureTake` added: OK. Revised 2026-12-11 after a second read found that asking about the first ready work item at start let one item, in an area the identity can't edit, stop every other, and called a 503 a missing permission. Now `AzureHost.can_take()` asks about each work item in `held()`, before any agent starts: the item's tag change goes as `validate_work_item`, a fixed call with `validateOnly=true` that can't save, which the fake routes apart from `update_work_item`. A 401 or 403 passes that one item over with one `ERROR` line naming *Edit work items in this node*, any other failure with a line that says it couldn't ask, and discover takes the next. A yes is kept for the run. `ready_to_run()` checks the repository alone again. Tests (`AzureTake`): a refused item starts no agent and writes nothing, in `run` and `run-one`; a refused item doesn't stop an editable one; a 503 isn't called a permission; the check saves nothing; the start doesn't ask. `Loop.take_ready_off()` replaces publish's two bare `remove_label()` calls and, on Azure DevOps only, logs an `ERROR` naming the work item when the tag stays on. Mutations: see T026's evidence, which ran them together. **Assumption:** that `validateOnly` checks the area's edit permission as a save would. Microsoft's reference says it validates without saving and doesn't say what it checks; if it doesn't, the item is built and the publish `ERROR` line is what's left (2026-12-11)
- [x] T026 Hidden text in a work item is held back on the run path (Review Findings, MEDIUM, SEC-003). `read_issue()` no longer answers as a member in a way that skips `unread()`, so a `display:none` or `<!--` passage never reaches an agent, as the docs say
  - Requirements: SEC-003
  - Depends on: T025
  - Verification: `python3 -m unittest tests.test_loop_azure -k AzureHidden`
  - Evidence: the command with `-k HidesText` added: 6 tests, OK. In `fresh()`, after `vouch()`, a work item on Azure DevOps whose raw Description hides text is blocked before any agent starts. Revised 2026-12-11 after a second read: deciding it from the body the loop reads missed hidden markup that `is_html()` doesn't recognise (an entity-encoded style, a `hidden` attribute after `/`, a backtick or a `>` inside an attribute), since that text stayed as it was and held no `<!--`. Now `azure_devops.hides_text()` runs the reader on the raw Description, whatever `is_html()` says, and `read_issue()` carries the answer as `hidesText`; `unread()` still counts too. Like GitHub's rule, it doesn't look inside code, so a `<!--` shown in a code span blocks, which costs a person a retag. A GitHub member's issue with a comment is still taken, pinned by a test. [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md) and [`steering/tickets.md`](../../../steering/tickets.md) say blocked, not held back. Mutations of T025 and T026 together, in a full scratch copy after a passing baseline: 10 of 10 caught. The first run had two survivors, both fixed: the run's cache of a yes got a test, and a raw `<!--` check that the reader already covers was removed. Not covered: a hiding style outside `HIDDEN_STYLE` (white text, a 1px font), which neither reading catches; recorded below (2026-12-11)
- [x] T027 The rest of the review: `check_setup.py` checks the `az` sign-in the loop will use (the README runs it with the loop's `AZURE_CONFIG_DIR`, and the check says which profile it read), an Azure project's broken `loop.json` is a WARN rather than a crash, AC-007's test pins the keys of the pull request body, `fork` and `auto_merge` are refused as out of scope rather than as Goal 2, and the traceability rows and Final Verification boxes are brought up to date. NFR-001's count (16 requests for one work item) is recorded against its limit
  - Requirements: SEC-004, NFR-001, AC-007, REQ-011
  - Depends on: T026
  - Verification: `python3 -m unittest tests.test_check_setup -k AzureDevOpsLoop && python3 -m unittest tests.test_loop_azure`
  - Evidence: both commands: 13 and 114 tests, OK. `check_setup.az_profile()` names the profile `AZURE_CONFIG_DIR` points at, home as `~`, in the PASS line and the signed-out and too-many-projects lines; the README's step 5 runs the check with the loop's `AZURE_CONFIG_DIR`. A `loop.json` that isn't JSON, or a factory one that isn't an object, is one WARN for that project, and its git isn't asked. `AzureRun` pins `create_pull_request`'s body to its five keys. `fork` and `auto_merge` now say SPEC-011 leaves them out of scope; `review_label`, `label_own_prs` and `caller` still say Goal 2. 6 of 6 mutations caught. NFR-001: one `run --once` with one ready work item now makes 18 requests on the fake (the review's 16, plus T025's `work_item` read and `validate_work_item` for the item taken), one burst, against a limit of 200 TSTUs per identity in five minutes. Microsoft publishes no TSTU cost per request, so the count is recorded rather than converted; the client still honours `Retry-After` and a 429. Traceability, Final Verification and the Review Findings statuses updated below (2026-12-11)
## Final Verification

Run each applicable check fresh, read the exit code and the full output, and
record passing-with-evidence or failing-with-evidence under Verification
Evidence, never "probably passes". The `verify-done` skill does exactly this.

Phase 2 (Goal 1):

- [ ] Acceptance criteria pass (AC-001, AC-002, AC-003, AC-007, AC-008's `run` half, AC-009)
- [x] Unit tests pass: `python3 -m unittest discover -s tests`
- [ ] Security requirements verified (SEC-001 to SEC-004): SEC-003's hold rests on T026, and REQ-010's stop on T025's `validateOnly` assumption, which only a real organisation can confirm
- [x] Linting passes: the bandit line below
- [x] Documentation updated
- [ ] Independent review completed (`review-spec`), from a session that didn't build Phase 2: done 2026-12-11 for T011 to T023 (below); T024 to T027 had a second read, recorded below, from a fresh agent of the session that built them, so not independent in the skill's sense

Phase 1 (Goal 4):

- [x] Acceptance criteria pass (AC-006, AC-008's sign-in part, AC-009)
- [x] Unit tests pass: `python3 -m unittest discover -s tests`
- [x] Security requirements verified (SEC-001, SEC-004, SEC-005)
- [x] Linting passes: `uvx bandit==1.9.4 -q -r scripts .claude/hooks tools examples -x '*/tests/*,*/node_modules/*' --severity-level medium --confidence-level medium`
- [x] Documentation updated
- [x] Independent review completed (`review-spec`): 2026-12-10, Not Complete on three HIGH rows, all fixed in T010; see Review Findings

## Verification Evidence

2026-12-10, on the T008 branch (Goal 4, T001 to T009):

- `python3 -m unittest discover -s tests`: Ran 4254 tests in 1715.730s, OK (skipped=31).
- `uvx bandit==1.9.4 -q -r scripts .claude/hooks tools examples -x '*/tests/*,*/node_modules/*' --severity-level medium --confidence-level medium`: exit 0, no findings.
- AC-006: `-k AzureDevOpsTools` and the example's refusal test. AC-008's sign-in part: `-k AzureDevOpsSignIn`. AC-009: the full suite above, with no existing test's expected result changed.
- SEC-001: `-k AzureToken`, `-k AzureCredentials`, the settings deny-list tests, and `-k AzureDevOpsConfig` (`-a azcli`). SEC-004: `-k AzureDevOpsConfig` (`-d`). SEC-005: `-k AzureDevOpsScope`, plus the README's ask for a scoped identity, tested by the example.
- Documentation: [`examples/azure-devops/`](../../../examples/azure-devops/), [`steering/data-and-tools.md`](../../../steering/data-and-tools.md), the [`AGENTS.md`](../../../AGENTS.md) row, a CHANGELOG entry per part.
- Not yet: the independent `review-spec`, which needs a session that didn't build this.

2026-12-11, on 7fcdefa (Goal 1, T011 to T027):

- `python3 -m unittest discover -s tests`, locally: Ran 4481 tests, OK but for 45 failures (skipped=35), all in two modules this branch doesn't touch: 44 in `tests.test_workflow_runs`, whose branch names carry the date and which ran either side of midnight in a run the loaded machine stretched to 28061 s, and 1 in `tests.test_mods`. Run again alone on the same head, both pass: 117 and 29 tests, OK. CI's `checks` on Python 3.9 and 3.13, which run the suite, passed on this head, as did the other three checks.
- `uvx bandit==1.9.4 -q -r scripts .claude/hooks tools examples -x '*/tests/*,*/node_modules/*' --severity-level medium --confidence-level medium`: exit 0.
- AC-001 `-k AzureOrigin`, `-k AzureProject`; AC-002 and AC-003 `-k AzureRun`; AC-007 `-k AzureClient`, `-k NeverCompletes` and the body-key pin in `AzureRun`; AC-008's `run` half `-k AzureSignIn`, `-k AzureTake` and `tests.test_check_setup -k AzureDevOpsLoop`; AC-009 the run above, with no GitHub test's expected result changed.
- Documentation: [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md), [`examples/azure-devops/README.md`](../../../examples/azure-devops/README.md), [`steering/tickets.md`](../../../steering/tickets.md), [`skills/loop-control/SKILL.md`](../../../skills/loop-control/SKILL.md), a CHANGELOG entry per change.
- Not yet: a run against a real Azure DevOps organisation, which is where `validateOnly`'s permission check and the other assumptions in T017 and T025 get confirmed.

Never fabricate a result. A check with no fresh output behind it is not
checked.

### T001

Command:

```
python3 -m unittest tests.test_agent_hooks -k AzureDevOpsTools
```

Result, 2026-12-10, after the change (before it: 2 of 3 failing, `guard.ADO_LOOKUPS` missing and a write asked
rather than refused):

```
Ran 3 tests in 0.001s

OK
```

Each guard was removed in turn and a test failed: the lookups' pass, the refusal, the exact server name, and
the exact tool name. The real hook, fed `mcp__azure-devops__wit_work_item` and `..._write` on stdin, allowed
the first and printed a deny for the second.

### T002

Command:

```
python3 -m unittest tests.test_agent_hooks -k AzureDevOps
```

Result, 2026-12-10, after the change (before it: 5 of the 6 new tests failing):

```
Ran 9 tests in 0.008s

OK
```

Each guard was removed in turn and a test failed: no project, an uncleared project, the wiki url, the
organisation match, the Cleared cell, the no-cleared-row message and the organisation read from the server's
arguments. `core_list_projects`, `core_get_identity_ids` and `repo_pull_request_org` left `ADO_LOOKUPS`: they take
no project. The real hook, with no `.mcp.json`, refused a lookup naming the organisation it couldn't read.

## Requirement Traceability

`PLANNED` means a Phase 2 task covers it and hasn't run yet. `DEFERRED` means planned in the third pass of
plan-spec (Goals 2 and 3), not dropped.

| Requirement | Task | Implementation | Verification | Status |
|---|---|---|---|---|
| REQ-001 | T013, T018 | [`scripts/azure_devops.py`](../../../scripts/azure_devops.py), [`scripts/loop.py`](../../../scripts/loop.py) | `-k AzureOrigin`, `-k AzureProject` | PASS |
| REQ-002 | T015, T016, T019, T024 | [`scripts/loop.py`](../../../scripts/loop.py) | `-k AzureIssues`, `-k AzureRun` | PASS |
| REQ-003 | T017, T019 | [`scripts/loop.py`](../../../scripts/loop.py) | `-k AzurePulls`, `-k AzureRun` | PASS |
| REQ-004 | T016, T019 | [`scripts/loop.py`](../../../scripts/loop.py) | `-k AzureRun` | PASS |
| REQ-005 | third pass | [`scripts/loop.py`](../../../scripts/loop.py) review | AC-004 | DEFERRED |
| REQ-006 | third pass | [`skills/standup`](../../../skills/standup) | AC-005 | DEFERRED |
| REQ-007 | third pass | [`scripts/work_report.py`](../../../scripts/work_report.py) | AC-005 | DEFERRED |
| REQ-008 | T001, T006, T007 | [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) | `-k AzureDevOpsTools` | PASS |
| REQ-009 | T014, T017, T020 | [`scripts/azure_devops.py`](../../../scripts/azure_devops.py)'s call list | `-k AzureClient`, `-k NeverCompletes` | PASS |
| REQ-010 | T005; `run`'s half T020, T021; review, standup and work-report's in the third pass | [`scripts/check_setup.py`](../../../scripts/check_setup.py) | `-k AzureDevOpsSignIn`; `-k AzureSignIn`, `-k AzureDevOpsLoop` | IN PROGRESS |
| REQ-011 | T008; Phase 2 T011, T012, T023 | the whole suite | `python3 -m unittest discover -s tests` | IN PROGRESS |
| AC-001 | T013, T018 | [`scripts/azure_devops.py`](../../../scripts/azure_devops.py), [`scripts/loop.py`](../../../scripts/loop.py) | `-k AzureOrigin`, `-k AzureProject` | PASS |
| AC-002 | T019 | [`scripts/loop.py`](../../../scripts/loop.py) | `-k AzureRun` | PASS |
| AC-003 | T019 | [`scripts/loop.py`](../../../scripts/loop.py) | `-k AzureRun` | PASS |
| AC-004 | third pass | | | DEFERRED |
| AC-005 | third pass | | | DEFERRED |
| AC-006 | T001 | [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) | `-k AzureDevOpsTools` | PASS |
| AC-007 | T014, T017, T020, T027 | [`scripts/azure_devops.py`](../../../scripts/azure_devops.py)'s call list | `-k AzureClient`, `-k NeverCompletes` | PASS |
| AC-008 | T005; `run`'s half T020; review, standup and work-report's in the third pass | [`scripts/check_setup.py`](../../../scripts/check_setup.py) | `-k AzureDevOpsSignIn`; `-k AzureSignIn`, `-k AzureDevOpsLoop` | IN PROGRESS |
| AC-009 | T008; Phase 2 T023 | the whole suite | `python3 -m unittest discover -s tests` | IN PROGRESS |
| FS-001 | T018 | [`scripts/loop.py`](../../../scripts/loop.py) | `-k AzureProject` | PASS |
| FS-002 | T014 | [`tests/fake_azure_devops.py`](../../../tests/fake_azure_devops.py) | `-k AzureClient` | PASS |
| FS-003 | T011, T012 | [`scripts/loop.py`](../../../scripts/loop.py) `GitHubHost` | `tests.test_loop_host` | PASS |
| FS-004 | T016 | [`scripts/loop.py`](../../../scripts/loop.py) `AzureHost` | `-k AzureIssues` | PASS |
| SEC-001 | T003, T004, T009, T010; the loop's token T014, T020 | `guard.py`, `check_setup.py`, [`scripts/azure_devops.py`](../../../scripts/azure_devops.py) | `-k AzureToken`, `-k AzureDevOpsConfig`, `-k AzureCredentials`; `-k AzureSecrets` | IN PROGRESS |
| SEC-002 | T020 | [`scripts/loop.py`](../../../scripts/loop.py) | `-k AzureSecrets` | PASS |
| SEC-003 | T015, T024, T026 | [`scripts/azure_devops.py`](../../../scripts/azure_devops.py), [`scripts/loop.py`](../../../scripts/loop.py) | `-k WorkItemText`, `-k MarkdownStaysMarkdown`, `-k AzureHidden` | PASS |
| SEC-004 | T004; the sign-in's half T021 | [`scripts/check_setup.py`](../../../scripts/check_setup.py) | `-k AzureDevOpsConfig`, `-k AzureDevOpsLoop` | IN PROGRESS |
| SEC-005 | T002, T010 | [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) | `-k AzureDevOpsScope` | PASS |
| PRIV-001 | T006 | [`examples/azure-devops/`](../../../examples/azure-devops/) | `tests.test_azure_devops_example` | PASS |
| PRIV-002 | T002, T005, T007; the loop's refusal T018, T021 | `guard.py`, `check_setup.py`, [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) | `-k AzureDevOpsScope`, `-k AzureDevOpsSignIn`, `-k AzureProject`, `-k AzureDevOpsLoop` | IN PROGRESS |
| PRIV-003 | T007 | [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) | `tests.test_steering -k azure_devops` | PASS |
| OBS-001 | T019 | [`scripts/loop.py`](../../../scripts/loop.py) | `-k AzureRun` | PASS |
| OBS-002 | T014 | [`scripts/azure_devops.py`](../../../scripts/azure_devops.py) | `-k AzureClient` | PASS |
| NFR-001 | T014, T027 | [`scripts/azure_devops.py`](../../../scripts/azure_devops.py) | `-k AzureClient`; 18 requests a run, recorded in T027 | MEASURED, no TSTU cost published |
| NFR-002 | T004, T005; Phase 2 T014, T021 | [`scripts/check_setup.py`](../../../scripts/check_setup.py), [`scripts/azure_devops.py`](../../../scripts/azure_devops.py) | `-k AzureDevOps`, `-k AzureClient` | IN PROGRESS |
| US-001 | T016, T019, T022 | [`scripts/loop.py`](../../../scripts/loop.py) | `-k AzureRun` | PASS |
| US-002 | third pass | | | DEFERRED |
| US-003 | third pass | | | DEFERRED |
| US-004 | T001, T006 | `guard.py`, [`examples/azure-devops/`](../../../examples/azure-devops/) | `tests.test_azure_devops_example` | PASS |
| US-005 | T011, T018 | [`scripts/loop.py`](../../../scripts/loop.py) | `-k AzureProject` | PASS |

## Review Findings

Independent review, 2026-12-10, Goal 4 only (T001 to T009), from a fresh session given the spec ID and the diff
from 372eaad~1 to f0ac14c over the files SPEC-011's commits touched. DEFERRED rows weren't reviewed as missing.
Recommendation: **Not Complete**, blocked by the three HIGH rows. All three, and the MEDIUM and LOW rows but the deferred one, are fixed in T010 (2026-12-10).

| Severity | Finding | File | Source | Status |
|---|---|---|---|---|
| HIGH | Systemic: the guard's Azure DevOps checks matched the raw text an agent sent, while what consumes it (the server's url parser, `az`'s argument parser, the filesystem) rewrites it first, so a differently spelled input reached what the check refused. The next three rows and the LOW row are instances | [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) | Security: `decide()` probes | FIXED in T010: each check now reads its input as its consumer does, or refuses what it can't read that way |
| HIGH | SEC-005's second layer: a wiki `url` whose path the server's url parser resolves to another project (dot segments, encoded dots, backslashes, dropped whitespace) passed the guard's project check, and the server reads the url's project over `project` | [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) `ado_refusal()`; [`examples/azure-devops/README.md`](../../../examples/azure-devops/README.md) | Security: `decide()` probe and the server 2.11.1's url parsing, run under node | FIXED in T010: `ado_wiki_url()` refuses a url carrying anything a url parser rewrites, and any `.` or `..` path segment; tested with each spelling |
| HIGH | SEC-001: the token commands were refused only with their words adjacent, while `az` and `azd` take global options before the command too | [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) `SECRET_COMMANDS` | Security: `decide()` probe; knack 0.14.0's parser | FIXED in T010, after a re-check found the first fix partial: the token command's own word is refused anywhere in a command, and `azd`'s words anywhere in order, so options, quoted values, line continuations and running the CLI as a Python module are all covered. Not run against a real `az`. A word the shell rebuilds is the INFO row's class |
| MEDIUM | The guard read its scope from two files an agent could change unchecked: `company/DATA.md` (which projects are cleared) and `.mcp.json` (which organisation) | [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) | Security: `decide()` probe | FIXED in T010, after a re-check found the first fix partial: an agent's change to either asks the person and the loop is refused (Pat, 2026-12-10), through the file tools (links resolved), shell writes, an interpreter's inline code naming either file, and a move, link or copy over the `company` folder or `.mcp.json`. A name the shell rebuilds is the INFO row's class |
| MEDIUM | `test_the_organisation_is_invented_and_no_tracked_config_names_one` read the person's own `.mcp.json`, so on a clone set up as the README says it failed and printed that file | [`tests/test_azure_devops_example.py`](../../../tests/test_azure_devops_example.py) | Test run with the example copied to `.mcp.json` | FIXED in T010: it reads only what git tracks, and its failure names the file without printing it |
| MEDIUM | SEC-004 was marked PASS, but the check covers the server's `-d` domains, not what the `az` sign-in can see | `docs/specs/011-azure-devops-connector/TASKS.md`; [`scripts/check_setup.py`](../../../scripts/check_setup.py) | Requirement walk | DEFERRED (Pat, 2026-12-10): the sign-in half goes to the next pass, as REQ-010's commands half does; the README asks the person to confirm the account |
| LOW | Files more than one level under `~/.azure/`, or named by a glob, weren't refused to the shell, though the README says the files under it are | [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) `CREDENTIAL` | Security: `decide()` probe | FIXED in T010: any path under `.azure/`, globs included, and the token cache's file name on its own, wherever it's copied |
| INFO | Pre-existing, outside this spec: shell globs and quoting pass the guard for the other credential folders and token commands alike | [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) | Security: `decide()` probe | OPEN, outside SPEC-011. T010 closes it for `.azure/` and the Azure token commands only |
| INFO | [Unverified] The guard reads the organisation from `.mcp.json` and the two settings files. A server of the same name configured in the person's home folder may be the one Claude Code starts | [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) `ado_organisation()`; [`examples/azure-devops/README.md`](../../../examples/azure-devops/README.md) | Code read | DOCUMENTED in T010: the README says to configure it in `.mcp.json` and nowhere else, and why. The guard doesn't read the home folder's config, which holds other servers' settings |
| INFO | Traceability: SEC-005 was IN PROGRESS with nothing named as left, while Final Verification ticked it | `docs/specs/011-azure-devops-connector/TASKS.md` | Requirement walk | FIXED in T010: SEC-005 is PASS, with the wiki url gap closed |

Lenses. Correctness and security: a line-by-line read of the diff and adversarial probes of `decide()`, not `/code-review` or `/security-review`, which take pending changes and `main` is clean. Secret scan: a pattern scan of the diff's added lines, clean; Stelliad's `secret-scan` not run. Test coverage: five mutations to `ado_refusal()` and `decide()` in a scratch copy each failed `tests.test_agent_hooks` and `tests.test_azure_devops_example`; `coverage-gaps` not run. Structure (`review-principles`) skipped: 13 files, mostly docs and tests, and the plan's architecture impact is one server. Dead code skipped: the diff removes nothing. UI surface skipped: no screen. Fresh verification: `python3 -m unittest tests.test_agent_hooks tests.test_check_setup tests.test_steering tests.test_azure_devops_example` ran 305 tests, OK. The full suite wasn't re-run, since the HIGH rows already decide the recommendation.

Independent review, 2026-12-11, Goal 1 only (T011 to T023), from a fresh session given the spec ID and the
diff from 3642069~1 to 09bfea3 over the files SPEC-011's commits touched (other teams' commits in that range
not reviewed). Goals 2 and 3's DEFERRED rows weren't reviewed as missing, and Goal 4's rows above stand as
they were. Every task is checked; Phase 2's Final Verification boxes are not.
Recommendation: **Not Complete**, blocked by the two HIGH rows.

| Severity | Finding | File | Source | Status |
|---|---|---|---|---|
| HIGH | REQ-002: a Markdown description is read as HTML whenever it holds one of the tag names the reader sniffs for, even inside backticks (a `<div>`, a `<br>` in a table) or a `<!--`. Its line breaks collapse, so `Depends on #N` lines and the Scope section vanish and the dependency check is skipped without a word. Probe: a Markdown ticket mentioning `` `<div>` `` gave `depends_on` [12] before and [] after, `scope_paths` the same. T015 chose to sniff the text rather than read `multilineFieldsFormat` (7.2-preview), and where that guess is wrong the result isn't safe: a work item can be built before the one it depends on. Predecessor links still count | [`scripts/azure_devops.py`](../../../scripts/azure_devops.py) l. 76 (`HTML_TAG`), l. 255 (`markdown_of()`) | Correctness: probe of `markdown_of()` with `loop.depends_on()` and `loop.scope_paths()` | FIXED in T024 |
| HIGH | REQ-010, AC-008's `run` half: `ready_to_run()` checks the three repository permissions in the plan's permissions table and not *Edit work items in this node*, though T020's task stops `run` for "an identity lacking a permission in the plan's table". Probe, with every tag change and comment refused 403: `run --once` exits 0 after the plan, build and review agents ran, opens the pull request, leaves `loop-ready` on and the comment unposted, because `publish` ignores `remove_label()`'s exit code. That contradicts T020's evidence that "a refused tag change blocks that one item" | [`scripts/loop.py`](../../../scripts/loop.py) l. 5683 (`ready_to_run()`), l. 10002 | Requirement walk; probe on the fake with `update_work_item` and `add_comment` failing | FIXED in T025, on the assumption that `validateOnly` checks the area's edit permission as a save would (T025's evidence). If it doesn't, the item is built and the publish `ERROR` line is what's left |
| MEDIUM | Hidden text in a work item is never held back on the run path, while [`steering/tickets.md`](../../../steering/tickets.md) l. 119 and [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md) l. 1121 say it is, as do T015's evidence and `WorkItemText`'s docstring. `AzureHost.read_issue()` gives every work item `authorAssociation` MEMBER, so `vouch()` returns before `unread()`, and the `<!--` T015 writes reaches the agents. Probe: a `display:none` instruction came back from `fresh()` in the body, the work item unblocked. Quoting the text as data (SEC-003) is met, as for a GitHub member's issue; the defect is the documented hold that doesn't exist. SEC-003's "whoever can edit the work item" is the premise the hard-coded MEMBER erases, and with no tag events read, the changed-after-tagging check is gone too. [Unverified] whether anyone outside the project's members (a Stakeholder, an integration that files work items from outside text) can write a Description | [`scripts/loop.py`](../../../scripts/loop.py) l. 5590 (`read_issue()`), l. 2047 (`vouch()`) | Security at the seams: code read and a probe of `fresh()` on the fake | FIXED in T026 |
| MEDIUM | SEC-004's sign-in half checks whichever `az` profile the shell running `check_setup.py` has. The README's step 2 gives the loop its own profile through `AZURE_CONFIG_DIR` and says to start the loop with it, but step 5 runs the check without it, so the check signs in as the session connector's Reader and counts what that identity sees, never the loop's Contributor identity. Whether one identity serves both is the owner's open call, raised in T022 | [`scripts/check_setup.py`](../../../scripts/check_setup.py) l. 535, l. 500 (`projects_seen()`); [`examples/azure-devops/README.md`](../../../examples/azure-devops/README.md) l. 203, l. 213 | Requirement walk; docs against code | FIXED in T027 |
| LOW | An Azure Repos project whose `loop.json` isn't JSON makes `check_azure_devops_loop()` raise `JSONDecodeError` through `azure_problems()` and `load_project_config()`, so the whole setup check ends in a traceback and prints none of its other lines. `loop.py run` refuses the same file with one line | [`scripts/check_setup.py`](../../../scripts/check_setup.py) l. 525 | Probe of `check_azure_devops_loop()` on a scratch harness | FIXED in T027 |
| LOW | NFR-001 has no measurement against its threshold (200 TSTUs in five minutes per identity). The evidence is the client's reaction to `Retry-After` and a 429, not a count. Measured here: one `run --once` with one ready work item made 16 requests. Microsoft publishes no TSTU cost per request, so the requirement can't be measured as written; addressed to the spec's owner | [`scripts/azure_devops.py`](../../../scripts/azure_devops.py) l. 474 (`_note_limits()`) | Requirement walk; probe counting the fake's recorded calls | FIXED in T027, recorded: 18 requests a run |
| LOW | AC-007's test bars paths and methods only. Nothing pins the keys of `create_pull_request`'s body, so a field such as auto-complete added there later would complete pull requests with every test green. Safe as the code stands | [`scripts/loop.py`](../../../scripts/loop.py) l. 5775; [`tests/test_loop_azure.py`](../../../tests/test_loop_azure.py) `NeverCompletes` | Test coverage: code read | FIXED in T027 |
| INFO | [Unverified] `tags` and `type_states` are pinned at api-version 7.1, not a preview. If either is preview-only, every call gets HTTP 400. For `tags` that's one WARN and the run goes on; for `type_states` every ready list fails and nothing is taken, with an ERROR line each poll. Both fail safe. A person checks the REST reference | [`scripts/azure_devops.py`](../../../scripts/azure_devops.py) l. 300, l. 301 | Code read; no network to check | OPEN |
| INFO | [Unverified] `closing_commits()` reads a linked pull request by id in this repository and doesn't compare the link's repository id, so its docstring's "a linked pull request in another repo doesn't count" rests on Azure Repos answering 404 for another repository's id. The fake has one repository, so no test covers it | [`scripts/loop.py`](../../../scripts/loop.py) l. 5614 | Code read | OPEN |
| INFO | The other assumptions the evidence names as unconfirmed, by what happens if each is wrong. The `"; "` tag separator, and the enum names in a thread's body: a refused write, logged, and the item blocked or retried. The `upn` claim: a service principal reads as `''`, so only unassigned work items are taken. The 4000-character cut: some text lost. A closed thread under a comment-resolution policy: a person resolves it. `!N` dropped for urls: nothing. All safe. The security namespace id and permission bits: the fake answers whatever bits are asked, so no test would catch a wrong one, and a wrong bit could pass the check and fail later at the push or the pull request | [`scripts/loop.py`](../../../scripts/loop.py) l. 5499 (`GIT_NEEDED`); [`tests/fake_azure_devops.py`](../../../tests/fake_azure_devops.py) l. 257 | Code read | OPEN |
| INFO | [Unverified] The README makes Git Credential Manager the push credential. Outside the sandbox (no `sandbox-exec`, or `sandbox_commands` off), nothing stops an agent's shell running `git credential fill` for dev.azure.com, and guard.py has no rule for it. The same holds for GitHub's credential helper today, so it's the pre-existing class, widened by the README's advice. Inside the sandbox, `~/.gitconfig` and `Library/Keychains` are denied | [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py); [`scripts/loop.py`](../../../scripts/loop.py) `SANDBOX_HOME_DENIED` | Security: code read | OPEN |
| INFO | `azure_problems()` says "SPEC-011 Goal 2" for every refused setting, though `fork` and `auto_merge` are out of scope for this spec, not Goal 2's | [`scripts/loop.py`](../../../scripts/loop.py) l. 1457 | Code read | FIXED in T027 |
| INFO | Traceability: every Goal 1 row in the table above still reads PLANNED or IN PROGRESS with all thirteen tasks checked, Phase 2's Final Verification boxes are unchecked, and Verification Evidence has no Phase 2 entry | `docs/specs/011-azure-devops-connector/TASKS.md` | Requirement walk | FIXED in T027 |

Requirements walked to code and a test: REQ-001, AC-001 (`AzureOrigin`, `AzureProject`); REQ-003, REQ-004,
AC-002, AC-003, OBS-001 (`AzurePulls`, `AzureRun`); REQ-009, AC-007 (`AzureClient`, `NeverCompletes`, with the
LOW row above); FS-001 to FS-004 (no mirror; the fake refuses anything off `CALLS`; `NoGhOutsideTheHost` and the
operation-parity test; WIQL then a whole-tag match); SEC-001, SEC-002 (`AzureSecrets`); PRIV-002
(`AzureProject`, `AzureDevOpsLoop`); OBS-002, NFR-002 (`AzureClient`; standard library only); US-001, US-005.
Met with a finding: REQ-002 (HIGH), REQ-010 and AC-008 (HIGH), SEC-003 (MEDIUM, its docs), SEC-004 (MEDIUM),
NFR-001 (LOW). REQ-011 and AC-009: no SPEC-011 commit in the range removes a line from any test file but
`test_loop_azure.py` and `fake_azure_devops.py`, which it created; the full suite's fresh run is below.

Second read, 2026-12-11, of T024 to T027 as first built (6e20e10..5c82a99), by a fresh agent of the session
that built them, so not independent in `review-spec`'s sense. It ran the Azure suites (110 and 13 tests, OK)
and probes on a copy, and found T026's fix incomplete.

| Severity | Finding | File | Source | Status |
|---|---|---|---|---|
| HIGH | SEC-003: hidden markup `is_html()` doesn't recognise stayed as written, held no `<!--`, and reached the agents; T026 judged the body the loop reads, not the raw Description | [`scripts/azure_devops.py`](../../../scripts/azure_devops.py) `is_html()`; [`scripts/loop.py`](../../../scripts/loop.py) `fresh()` | Probe of six markup classes, three end to end on the fake | FIXED in T026, revised: `hides_text()` |
| MEDIUM | REQ-010: asking about the lowest-id ready work item at start let one item the identity can't edit stop every other, and any failure read as a missing permission | [`scripts/loop.py`](../../../scripts/loop.py) `can_edit()` | Probe on the fake: #2 refused, #3 editable, no pull request; a 503 worded as a permission | FIXED in T025, revised: `can_take()` in `held()` |
| LOW | With the ready tag left on, `run` still exits 0 and the agents' cost is spent; a refused `add_comment` is silent | [`scripts/loop.py`](../../../scripts/loop.py) `take_ready_off()` | Code read | OPEN: the per-item check now runs before any agent, so this is reached only if `validateOnly` answers yes and the save says no |
| LOW | The traceability finding was marked fixed with Final Verification unticked and no Phase 2 evidence entry | this file | Requirement walk | FIXED: both filled in from the run below |
| INFO | `check_azure_devops_loop()`'s `environ` only labels the profile; `az account show` inherits the process's environment. Consistent from `main()` | [`scripts/check_setup.py`](../../../scripts/check_setup.py) | Code read | OPEN |
| INFO | Catching `TypeError` around `azure_problems()` would report a code bug as an unreadable `loop.json` | [`scripts/check_setup.py`](../../../scripts/check_setup.py) | Code read | FIXED: `TypeError` dropped |
| INFO | A hiding style outside `HIDDEN_STYLE` (white text, a 1px font) and `<?...?>` forms pass both readings. Unchanged by these tasks | [`scripts/azure_devops.py`](../../../scripts/azure_devops.py) | Code read | OPEN |

Lenses. Correctness and security: a line-by-line read of the Goal 1 diff and three probes against the fake and
the reader (in a scratch folder, nothing in the worktree changed), not `/code-review` or `/security-review`,
which take pending changes, and `main` is clean. Secret scan: a pattern scan of the diff's added lines, clean;
Stelliad's `secret-scan` not run. Structure: `review-principles` not run, though its trigger applies (a new
module, about 600 lines in `loop.py`, and the host seam), so it isn't clean, it's unrun; the code read found the
GraphQL-shaped answer `read_issue()` fabricates to be where the MEDIUM hidden-text row comes from. Dead code:
not run as a skill; the AST test and a grep showing only `Loop.gh()` (l. 7532) runs `gh` cover the move. Test
coverage: the probes above and the existing tests, not `coverage-gaps`. UI surface skipped: no screen. Fresh
verification: `python3 -m unittest tests.test_loop_azure tests.test_loop_host` ran 101 tests, OK;
`tests.test_check_setup -k AzureDevOpsLoop` 11, OK; `tests.test_azure_devops_example -k loop` 5, OK; bandit
1.9.4 from uv's cache (`uvx --offline`, the task's command otherwise) exit 0; `python3 -m unittest discover -s tests`
ran 4461 tests in 1882 s, OK (skipped=35), on Python 3.9.6.
