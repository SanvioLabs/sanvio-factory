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

This list covers Goal 4, the read-only session connector, which ships first
(Q6). The loop, review and report goals get their tasks, from T009 on, in a
later pass of plan-spec.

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

## Final Verification

Run each applicable check fresh, read the exit code and the full output, and
record passing-with-evidence or failing-with-evidence under Verification
Evidence, never "probably passes". The `verify-done` skill does exactly this.

- [x] Acceptance criteria pass (AC-006, AC-008's sign-in part, AC-009)
- [x] Unit tests pass: `python3 -m unittest discover -s tests`
- [x] Security requirements verified (SEC-001, SEC-004, SEC-005)
- [x] Linting passes: `uvx bandit==1.9.4 -q -r scripts .claude/hooks tools examples -x '*/tests/*,*/node_modules/*' --severity-level medium --confidence-level medium`
- [x] Documentation updated
- [ ] Independent review completed (`review-spec`)

## Verification Evidence

2026-12-10, on the T008 branch (Goal 4, T001 to T009):

- `python3 -m unittest discover -s tests`: Ran 4254 tests in 1715.730s, OK (skipped=31).
- `uvx bandit==1.9.4 -q -r scripts .claude/hooks tools examples -x '*/tests/*,*/node_modules/*' --severity-level medium --confidence-level medium`: exit 0, no findings.
- AC-006: `-k AzureDevOpsTools` and the example's refusal test. AC-008's sign-in part: `-k AzureDevOpsSignIn`. AC-009: the full suite above, with no existing test's expected result changed.
- SEC-001: `-k AzureToken`, `-k AzureCredentials`, the settings deny-list tests, and `-k AzureDevOpsConfig` (`-a azcli`). SEC-004: `-k AzureDevOpsConfig` (`-d`). SEC-005: `-k AzureDevOpsScope`, plus the README's ask for a scoped identity, tested by the example.
- Documentation: [`examples/azure-devops/`](../../../examples/azure-devops/), [`steering/data-and-tools.md`](../../../steering/data-and-tools.md), the [`AGENTS.md`](../../../AGENTS.md) row, a CHANGELOG entry per part.
- Not yet: the independent `review-spec`, which needs a session that didn't build this.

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

`DEFERRED` means planned in the next pass of plan-spec, after Goal 4 ships
(Q6), not dropped.

| Requirement | Task | Implementation | Verification | Status |
|---|---|---|---|---|
| REQ-001 | later pass | [`scripts/loop.py`](../../../scripts/loop.py) | AC-001 | DEFERRED |
| REQ-002 | later pass | [`scripts/loop.py`](../../../scripts/loop.py) | AC-002 | DEFERRED |
| REQ-003 | later pass | [`scripts/loop.py`](../../../scripts/loop.py) | AC-002 | DEFERRED |
| REQ-004 | later pass | [`scripts/loop.py`](../../../scripts/loop.py) | AC-003 | DEFERRED |
| REQ-005 | later pass | [`scripts/loop.py`](../../../scripts/loop.py) review | AC-004 | DEFERRED |
| REQ-006 | later pass | [`skills/standup`](../../../skills/standup) | AC-005 | DEFERRED |
| REQ-007 | later pass | [`scripts/work_report.py`](../../../scripts/work_report.py) | AC-005 | DEFERRED |
| REQ-008 | T001, T006, T007 | [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) | `-k AzureDevOpsTools` | PASS |
| REQ-009 | later pass | the backend's calls | AC-007 | DEFERRED |
| REQ-010 | T005; the commands' half in a later pass | [`scripts/check_setup.py`](../../../scripts/check_setup.py) | `-k AzureDevOpsSignIn` | IN PROGRESS |
| REQ-011 | T008 | the whole suite | `python3 -m unittest discover -s tests` | PASS |
| AC-001 | later pass | | | DEFERRED |
| AC-002 | later pass | | | DEFERRED |
| AC-003 | later pass | | | DEFERRED |
| AC-004 | later pass | | | DEFERRED |
| AC-005 | later pass | | | DEFERRED |
| AC-006 | T001 | [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) | `-k AzureDevOpsTools` | PASS |
| AC-007 | later pass | | | DEFERRED |
| AC-008 | T005; the commands' half in a later pass | [`scripts/check_setup.py`](../../../scripts/check_setup.py) | `-k AzureDevOpsSignIn` | IN PROGRESS |
| AC-009 | T008 | the whole suite | `python3 -m unittest discover -s tests` | PASS |
| FS-001 | later pass | | | DEFERRED |
| FS-002 | later pass | | | DEFERRED |
| FS-003 | later pass | | | DEFERRED |
| FS-004 | later pass | | | DEFERRED |
| SEC-001 | T003, T004, T009 | `guard.py`, `check_setup.py` | `-k AzureToken`, `-k AzureDevOpsConfig`, `-k AzureCredentials` | PASS |
| SEC-002 | later pass | | | DEFERRED |
| SEC-003 | later pass | | | DEFERRED |
| SEC-004 | T004 | [`scripts/check_setup.py`](../../../scripts/check_setup.py) | `-k AzureDevOpsConfig` | PASS |
| SEC-005 | T002 | [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) | `-k AzureDevOpsScope` | IN PROGRESS |
| PRIV-001 | T006 | [`examples/azure-devops/`](../../../examples/azure-devops/) | `tests.test_azure_devops_example` | PASS |
| PRIV-002 | T002, T005, T007 | `guard.py`, `check_setup.py`, [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) | `-k AzureDevOpsScope`, `-k AzureDevOpsSignIn` | PASS |
| PRIV-003 | T007 | [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) | `tests.test_steering -k azure_devops` | PASS |
| OBS-001 | later pass | | | DEFERRED |
| OBS-002 | later pass | | | DEFERRED |
| NFR-001 | later pass | | | DEFERRED |
| NFR-002 | T004, T005 | [`scripts/check_setup.py`](../../../scripts/check_setup.py) | `-k AzureDevOps` | PASS |
| US-001 | later pass | | | DEFERRED |
| US-002 | later pass | | | DEFERRED |
| US-003 | later pass | | | DEFERRED |
| US-004 | T001, T006 | `guard.py`, [`examples/azure-devops/`](../../../examples/azure-devops/) | `tests.test_azure_devops_example` | PASS |
| US-005 | later pass | | | DEFERRED |

## Review Findings

| Severity | Finding | File | Source | Status |
|---|---|---|---|---|
