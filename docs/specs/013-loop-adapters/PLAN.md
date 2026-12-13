# Implementation Plan: SPEC-013

## Specification

[SPEC.md](SPEC.md), `status: ready` (Pat, 2026-12-12). The loop's one host
becomes a tracker and a code host, with GitHub and Azure DevOps each providing
both and nothing changing for either.

## Repository Analysis

| Inspected | What it showed |
|---|---|
| [`scripts/loop.py`](../../../scripts/loop.py) `class GitHubHost` | 38 operations, each a `gh` call through `Loop.gh()`, answering in the shape its docstring names |
| [`scripts/loop.py`](../../../scripts/loop.py) `class AzureHost` | The same 38 operations over one `azure_devops.Client`, plus private helpers (`answer`, `category`, `item`, `as_issue`, `pr_id`, `named`, ...) and two of its own: `ready_to_run()` (repo permissions, `GIT_NEEDED`) and `can_take()` (a work item's edit permission) |
| `Loop.host` | Made on first use: `AzureHost` when `azure_origin()` reads an Azure Repos `origin` in a project, else `GitHubHost`. Tests swap it by setting `__dict__["_host"]` |
| `command grep -o 'host\.[a-z_]*' scripts/loop.py` | 50 call sites over 41 names. No `gh` runs outside `GitHubHost`: `Loop.gh()` is its only launcher |
| `dependencies()`'s `merged()` | Mixes both sides: `closing_commits` and `closed_by` read the issue's events, and `merged_prs` reads the code host's merged pull requests |
| `whoami()` / `host.login()` | One identity, used for "assigned to me" (`discover`, `pick`, line ~9373) and for "my own review comments" (`review_logins`, `post_review`, `newest_review`, the watcher's checks) |
| `isinstance(self.host, AzureHost)` | Seven steps: `labels_problem`, the hidden-text check in `read_issue`'s path, `held`/`can_take`, `take_ready_off`, `hold_pr`, `log_host`, `preflight`/`ready_to_run` |
| [`tests/test_loop_host.py`](../../../tests/test_loop_host.py) | SPEC-011's seam tests: they read [`scripts/loop.py`](../../../scripts/loop.py)'s AST and fail on a `self.gh(...)` call outside the host. The pattern for AC-001 and AC-002 |
| [`tests/test_loop_azure.py`](../../../tests/test_loop_azure.py) | `AzureHost` against a fake backend, set with `self.loop.__dict__["_host"]` |
| [`tests/test_loop.py`](../../../tests/test_loop.py) (~14776), [`tests/test_azure_devops_example.py`](../../../tests/test_azure_devops_example.py) (151) | A `create_autospec(loop.AzureHost)` stand-in, and a read of `AzureHost.GIT_NEEDED` |
| `python3 -m unittest tests.test_loop_host` | OK: the runner works and narrows to a class |

## Existing Patterns

- **The seam:** SPEC-011 FS-003. Steps call named operations, and a backend is a class. This plan keeps it and splits it in two; no new pattern.
- **The shapes:** each operation answers `(exit code, output)` in the shape `GitHubHost`'s docstring names. Both halves keep their operations' shapes unchanged.
- **The tests:** AST checks over [`scripts/loop.py`](../../../scripts/loop.py), as [`tests/test_loop_host.py`](../../../tests/test_loop_host.py) does today.

## Architecture Impact

- **Four classes:**
  - `GitHubTracker` and `GitHubCodeHost`, each running `gh` through `Loop.gh()`;
  - `AzureTracker` and `AzureCodeHost`, sharing one `azure_devops.Client` and the Azure helpers, through a small base class both inherit.
- **`Loop.host` gives way to `Loop.tracker` and `Loop.code_host`.** Each is made on first use and chosen as `Loop.host` chooses today, so the pair is always one vendor's in this spec.
- **Identity per side.** `whoami()` takes a side: the tracker's login for issues, the code host's for reviews. On GitHub and Azure DevOps both come from the same sign-in, so the answer is unchanged.

Operation by operation:

| Adapter | Operations |
|---|---|
| Tracker | `labels`, `login`, `list_ready`, `read_issue`, `issue`, `blocked_by`, `closing_commits`, `closed_by`, `comment`, `add_label`, `remove_label`, `issue_state`, `issue_labels`; Azure's `can_take` |
| Code host | `login`, `repo_privacy`, `fork_repo`, `merged_prs`, `open_prs`, `create_pr`, `pr_comment`, `pr_state`, `pr_closed`, `pr_tidy`, `pr_update`, `add_pr_label`, `remove_pr_label`, `review_comments`, `comment_kinds`, `edit_comment`, `post_comment`, `open_pulls`, `pull`, `pr_head`, `pr_merge_state`, `merge`, `named_runs`, `check_runs`, `statuses`, `changed_files`; Azure's `ready_to_run` |

`login` is the one name on both sides, and AC-002 counts it once per adapter on purpose.

## Files Expected to Change

| File | Change |
|---|---|
| [`scripts/loop.py`](../../../scripts/loop.py) | The four classes; `Loop.tracker` and `Loop.code_host`; every `self.host.` call routed to its half; the seven Azure checks naming their half; `whoami(side)`; the start line (OBS-001) |
| [`tests/test_loop_host.py`](../../../tests/test_loop_host.py) | AC-001, AC-002 and AC-004's tests |
| [`tests/test_loop_azure.py`](../../../tests/test_loop_azure.py), [`tests/test_loop.py`](../../../tests/test_loop.py), [`tests/test_azure_devops_example.py`](../../../tests/test_azure_devops_example.py) | Fixtures only: where they set `_host` or name `AzureHost`. No assertion changes (FS-002) |
| [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md) | Where it describes the host |
| [`CHANGELOG.md`](../../../CHANGELOG.md) | An entry |

## New Files Expected

None.

## Data Model Changes

None. `.loop/status.json` and `.loop/` are unchanged (spec: Database Requirements).

## API and Interface Changes

- The host interface splits in two, as in the table above.
- Nothing a person sets changes: no `loop.json` key, no command.

## Infrastructure Changes

None (spec: Infrastructure Requirements).

## Security Considerations

- **SEC-001:** each adapter holds only its own side's credential.
  - GitHub's two classes both run `Loop.gh()`, on the login `gh` uses today.
  - Azure's two share the one client made from the same `az` sign-in.
  - No credential is added or moved. The verification is a reading of the diff in review, plus the unchanged Azure and GitHub suites.

## Observability

- **OBS-001:** one line when `run`, `review` or `review --pr` starts, naming the tracker and the code host (`github`, `azure-devops`), never an address or a credential.
- It sits beside `log_host`'s Azure `START` line, which SPEC-011 OBS-001 requires and which stays as it is.
- On GitHub it's the one new line, so a GitHub test that asserts the full set of log lines would see it. Phase 3 runs the whole suite to find any such test, and the line is fitted around it, never the test changed (FS-002).

## Evaluation Strategy

None. No AI behaviour changes.

## Implementation Phases

### Phase 1: The interface, tested first

Covers REQ-002, AC-002. A test that lists today's operations and fails until the four classes exist.

Verification: `python3 -m unittest tests.test_loop_host.TestAdapterOperations`

### Phase 2: The split and the routing

Covers REQ-001, REQ-002, REQ-003, REQ-004, AC-001, AC-003, SEC-001.

- The four classes, and `Loop.tracker` and `Loop.code_host`.
- Every call routed to its half, the seven checks and `whoami` included.
- Fixtures moved.

Verification: `python3 -m unittest tests.test_loop_host tests.test_loop_azure`

### Phase 3: The mixed pair, the start line and the docs

Covers AC-004, OBS-001.

- A recording fake tracker paired with GitHub's code host, end to end.
- The start line.
- [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md) and [`CHANGELOG.md`](../../../CHANGELOG.md).

Verification: `python3 -m unittest tests.test_loop_host.TestMixedPair`, then the full suites.

## Testing Strategy

- AST tests for the boundary (AC-001, AC-002), as SPEC-011's are.
- The existing GitHub and Azure DevOps suites, unchanged in what they assert (AC-003).
- One end-to-end run with a tracker that isn't GitHub's (AC-004, FS-003): a fake that records what's asked of it and holds one issue, beside the fake `gh` the GitHub tests use for pull requests.
- A mutation check before review:
  - send one issue call to the code host, and one pull request call to the tracker;
  - point both properties at one object (FS-001).

## Migration Strategy

None. A running loop takes the change on its next start with no `loop.json` edit (spec: Constraints).

## Rollback Strategy

Revert the merge. Nothing persistent changes.

## Risks

- **Breadth:** about 50 call sites move. Each move is mechanical, and AC-001's test finds any left on the wrong side.
- **Azure's shared helpers:** they touch state on the client (`client.log`). The base class keeps one client per pair, so both halves see the same state, as today.
- **OBS-001's GitHub line** may meet a test that counts every log line (see Observability).

## Open Implementation Questions

None.
