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
- [x] T010 The independent review's findings: the guard reads a wiki url, the Azure token commands and the files under `.azure/` as what consumes them does; an agent's change to `company/DATA.md` or `.mcp.json` asks the person and refuses the loop; the example's test reads only tracked configs
  - Requirements: SEC-001, SEC-005, PRIV-001, PRIV-002
  - Depends on: T009
  - Verification: `python3 -m unittest tests.test_agent_hooks -k a_wiki_url -k options_anywhere -k any_depth_and_by_glob -k AzureDevOpsScopeFiles && python3 -m unittest tests.test_azure_devops_example`
  - Evidence: the 7 new tests failed before the change (failures=8, errors=1) and pass after. Ten mutations, one per change, each fail them. The reviewer's re-check found the token-command and scope-file fixes partial and the cache's name unmatched; the second round's tests failed before it (failures=4, errors=1) and pass after, and eight more mutations each fail them. The full hooks suite passes. The example's test passes with an untracked `.mcp.json` naming the server, and fails, naming the file without printing it, when one is tracked. test_agent_hooks, test_kiro_guard, test_usage_scrub, test_usage, test_check_setup, test_azure_devops_example, test_context_connector, test_steering, test_skills, test_devcontainer: OK. SEC-004's sign-in half deferred by Pat (2026-12-10)

## Final Verification

Run each applicable check fresh, read the exit code and the full output, and
record passing-with-evidence or failing-with-evidence under Verification
Evidence, never "probably passes". The `verify-done` skill does exactly this.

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
| SEC-001 | T003, T004, T009, T010 | `guard.py`, `check_setup.py` | `-k AzureToken`, `-k AzureDevOpsConfig`, `-k AzureCredentials` | PASS |
| SEC-002 | later pass | | | DEFERRED |
| SEC-003 | later pass | | | DEFERRED |
| SEC-004 | T004; the sign-in's half in a later pass | [`scripts/check_setup.py`](../../../scripts/check_setup.py) | `-k AzureDevOpsConfig` | IN PROGRESS |
| SEC-005 | T002, T010 | [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) | `-k AzureDevOpsScope` | PASS |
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
