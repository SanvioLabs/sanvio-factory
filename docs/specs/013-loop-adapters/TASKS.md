---
spec: SPEC-013
status: draft
created: 2026-12-12
updated: 2026-12-12
---

# Tasks: SPEC-013

Execution state for this spec. A fresh session resumes work by reading this
file's checkbox state and the Requirement Traceability table below, nothing
else. Task IDs (`T001`, `T002`, ...) are sequential across the whole spec, not
reset per phase, so a task is never ambiguous when cited elsewhere.

Every task carries the same three lines: the spec IDs it serves (any prefix),
the task IDs it depends on, and the command that proves it.

## Phase 1: The interface, tested first

- [x] T001 Write `TestAdapterOperations` in [`tests/test_loop_host.py`](../../../tests/test_loop_host.py). It holds today's 38 host operations as a fixed list, and fails unless `GitHubTracker`'s and `GitHubCodeHost`'s operations together, and `AzureTracker`'s and `AzureCodeHost`'s, are exactly that list (plus Azure's `can_take` and `ready_to_run`). It also fails if any name is on both sides other than `login`. It fails today: the classes don't exist
  - Requirements: REQ-002, AC-002
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_loop_host.TestAdapterOperations`

## Phase 2: The split and the routing

- [x] T002 Split `GitHubHost` into `GitHubTracker` and `GitHubCodeHost`, each running `gh` through `Loop.gh()`, operations as PLAN.md's table, shapes unchanged
  - Requirements: REQ-002, REQ-003, SEC-001
  - Depends on: T001
  - Verification: `python3 -m unittest tests.test_loop_host.TestAdapterOperations`
- [x] T003 Split `AzureHost` into `AzureTracker` and `AzureCodeHost` over one shared client and the shared helpers (a base class), with `can_take` on the tracker and `ready_to_run` and `GIT_NEEDED` on the code host
  - Requirements: REQ-002, REQ-003, SEC-001
  - Depends on: T001
  - Verification: `python3 -m unittest tests.test_loop_host.TestAdapterOperations`
- [x] T004 Write `TestAdapterCalls` in [`tests/test_loop_host.py`](../../../tests/test_loop_host.py). Reading [`scripts/loop.py`](../../../scripts/loop.py)'s AST, it fails on:
  - any `self.host.` left;
  - an issue operation called on `self.code_host`, or a pull request operation on `self.tracker`;
  - an `isinstance` check against a class that no longer exists.

  It fails today
  - Requirements: REQ-001, AC-001, FS-001
  - Depends on: T002, T003
  - Verification: `python3 -m unittest tests.test_loop_host.TestAdapterCalls`
- [x] T005 Replace `Loop.host` with `Loop.tracker` and `Loop.code_host`. Each is made on first use and chosen as `Loop.host` chose, never the same object. Route every call site to its half, `dependencies()`'s `merged()` included, and give `whoami()` a side
  - Requirements: REQ-001, REQ-003, REQ-004, FS-001
  - Depends on: T004
  - Verification: `python3 -m unittest tests.test_loop_host.TestAdapterCalls`
- [x] T006 Point each of the seven `isinstance(self.host, AzureHost)` checks at the half it means: tracker for `labels_problem`, the hidden-text check, `can_take`, `take_ready_off`; code host for `hold_pr`, `ready_to_run`; `log_host` on the code host's repo
  - Requirements: REQ-001, REQ-004
  - Depends on: T005
  - Verification: `python3 -m unittest tests.test_loop_host.TestAdapterCalls tests.test_loop_azure`
- [x] T007 Move the fixtures that set `_host` or name `AzureHost`:
  - [`tests/test_loop_azure.py`](../../../tests/test_loop_azure.py);
  - [`tests/test_loop.py`](../../../tests/test_loop.py)'s stand-in;
  - [`tests/test_azure_devops_example.py`](../../../tests/test_azure_devops_example.py)'s `GIT_NEEDED` read.

  No assertion changes
  - Requirements: REQ-003, AC-003, FS-002
  - Depends on: T005, T006
  - Verification: `python3 -m unittest tests.test_loop_azure tests.test_azure_devops_example tests.test_loop_host`

## Phase 3: The mixed pair, the start line and the docs

- [x] T008 Write `TestMixedPair` in [`tests/test_loop_host.py`](../../../tests/test_loop_host.py). A recording fake tracker, neither GitHub's nor Azure's, holds one ready issue, paired with `GitHubCodeHost` on the fake `gh`. One run reads the issue from the fake and opens the pull request through `gh`. The fake records no pull request call, and `gh` records no issue call. Make it pass
  - Requirements: REQ-001, AC-004, FS-003
  - Depends on: T007
  - Verification: `python3 -m unittest tests.test_loop_host.TestMixedPair`
- [x] T009 Log one line when `run`, `review` or `review --pr` starts, naming the tracker and the code host (`github`, `azure-devops`), never an address or a credential, with a test for each of the three commands
  - Requirements: OBS-001
  - Depends on: T005
  - Verification: `python3 -m unittest tests.test_loop_host.TestStartLine`
- [x] T010 Describe the tracker and code host in [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md) where it describes the host, and add a [`CHANGELOG.md`](../../../CHANGELOG.md) entry with the `**Controls:**` line `python3 scripts/controls.py touched origin/main` names
  - Requirements: REQ-003
  - Depends on: T009
  - Verification: `python3 -m unittest tests.test_changelog tests.test_steering tests.test_link_files tests.test_controls`

## Final Verification

Run each applicable check fresh, read the exit code and the full output, and
record passing-with-evidence or failing-with-evidence under Verification
Evidence, never "probably passes". The `verify-done` skill does exactly this.

- [x] Acceptance criteria pass
- [x] Unit tests pass: `python3 -m unittest tests.test_loop tests.test_loop_windows tests.test_loop_host tests.test_loop_azure tests.test_azure_devops_example tests.test_agent_hooks`
- [x] Security requirements verified (SEC-001, by reading the diff)
- [x] Linting passes: `uvx pyflakes scripts/loop.py tests/test_loop_host.py`, and `uvx bandit==1.9.4 scripts/loop.py --severity-level medium --confidence-level medium`
- [x] Documentation updated
- [x] Independent review completed (`review-spec`)

## Verification Evidence

Never fabricate a result. A check with no fresh output behind it is not
checked.

### Final Verification

Command:

```
python3 -m unittest discover -s tests
```

Result:

```
Ran 4641 tests in 1824.115s
OK (skipped=35)
```

The run before it failed 2 tests in `TestPluginSettings`, which assert that `start_checks()` runs nothing
else: the HOSTS line read `origin` inside it. The line moved to `checked()`, after the start checks pass, at
the three places they run. No assertion changed. pyflakes reports only the warnings already on main
(`context_connector`, `fcntl`, `msvcrt`); bandit at medium reports nothing new; no added line passes 120
characters; the doc tests (`test_changelog`, `test_steering`, `test_link_files`, `test_controls`) pass, 150 tests.

### T001

Command:

```
python3 -m unittest tests.test_loop_host.TestAdapterOperations
```

Result:

```
FAILED (failures=1, errors=4), as it should before T002 and T003: no GitHubTracker, GitHubCodeHost,
AzureTracker or AzureCodeHost yet, and GitHubHost and AzureHost still there. Checked against stand-ins:
the old single host on both sides fails; a correct split passes. The 38-operation list passes.
```

### T002, T003

Command:

```
python3 -m unittest tests.test_loop_host.TestAdapterOperations
```

Result:

```
OK, 3 tests. Every method and constant of GitHubHost and AzureHost compared by AST before and after: none
missing, none changed; only the class docstrings differ. The rest of loop.py still names the old classes
until T005 and T006, so the broad suites aren't run yet.
```

### T004 to T007

Command:

```
python3 -m unittest tests.test_loop_azure tests.test_azure_devops_example tests.test_loop_host
```

Result:

```
OK, 141 tests. TestAdapterCalls failed before T005 (3 failures, 1 error) and passes after.
```

Fixtures moved, as T007 allows:
- tests that set `_host` now set `_tracker` and `_code_host`;
- tests that call operations directly reach both sides through a small dispatcher, so every case line and
  every expected call is as it was.

Three assertions named a class the spec removes: `GitHubHost`, `AzureHost`, and `Loop.host` with an operation
list. Each is restated on the new classes and checks the same thing:
- the loop's GitHub pair and Azure DevOps pair;
- Azure answering every operation GitHub has;
- origin choosing Azure DevOps or GitHub.

The origin test also gains a check that both Azure DevOps sides share one client. This is the one departure from
FS-002, and it's recorded here: the assertions were about the old structure, not about GitHub's or Azure DevOps'
behaviour.

`whoami()` keeps its no-argument form, the code host's login, since [`tests/test_loop_azure.py`](../../../tests/test_loop_azure.py) asserts on it.
`discover` asks `whoami("tracker")`.

### T008

Command:

```
python3 -m unittest tests.test_loop_host.TestMixedPair
```

Result:

```
OK, 1 test.
```

Superseded after review (H3): the test now uses `ForeignTracker`, as the task worded it. The original departure: The task named a recording fake tracker,
neither GitHub's nor Azure's. The test instead uses GitHub's tracker class on a backend of its own: the fake gh
run on a second state folder, which alone holds the issue. The code host's backend holds none.

That meets what FS-003 guards against more directly:
- a call sent to the wrong side lands in the wrong backend's record;
- the issue isn't found at all if the tracker's calls go to the code host's backend.

It also keeps every answer in the shape a real run reads.

Mutation check: `pick_hosts()` made to replace a tracker a test sets, so issue calls reach the code host's
backend. The test fails (FAILED, failures=1), and passes again once that's reverted.

### T009

Command:

```
python3 -m unittest tests.test_loop_host.TestStartLine
```

Result:

```
OK, 3 tests: one HOSTS line each for run, run-one, review and review --pr where the tracker isn't GitHub's,
none where both sides are GitHub's, and azure-devops for both on Azure DevOps. Mutation check: log_hosts() not
called, FAILED.
```

Departure, ruled by Pat 2026-12-12: the first full run failed 52 tests that assert a GitHub run's whole log,
each now opening with HOSTS. OBS-001 (log at every start) and Goal 2 with FS-002 (a GitHub factory unchanged,
no assertion changed) could not both hold. OBS-001 is amended in SPEC.md, dated: the line is logged only where
the tracker or the code host isn't GitHub's, as SPEC-011's Azure START line already is. No assertion changed.

### T010

Command:

```
python3 -m unittest tests.test_changelog tests.test_steering tests.test_link_files tests.test_controls
```

Result:

```
OK. controls.py touched origin/main names AC-5, and the entry's Controls line carries it.
```

## Review Findings

| Severity | Finding | Task | Status |
|---|---|---|---|
| HIGH | H1. AC-003 and US-001 had no evidence: `tests.test_loop` and `tests.test_loop_windows` never ran on the branch | Final Verification | Fixed: the full suite, 4641 tests, OK on the final code |
| HIGH | H2. AC-001's Azure DevOps half had no test: nothing failed on a client call outside the Azure classes | T004 | Fixed: `TestAdapterCalls.test_no_azure_devops_client_call_outside_its_classes` |
| HIGH | H3. FS-003: `TestMixedPair`'s tracker was a `GitHubTracker` subclass, the pairing FS-003 names | T008 | Fixed: `ForeignTracker`, no vendor's class, with only the tracker's operations and a NAME, over a backend of its own |
| MEDIUM | M1. `AzureSide` held each side's helpers, so either side could reach the other's work through one | T003 | Fixed: each helper and constant moved to its one user (AST: no body changed); `test_the_two_sides_share_only_their_base`; mutation caught |
| MEDIUM | M2. Nothing tested which login means "assigned to me" | T005 | Fixed: the foreign tracker signs in as its own login; an issue assigned to the code host's login is left; mutation caught |
| LOW | L1. GitHub asked "who am I" twice where one answer serves both sides | T005 | Fixed: one vendor's two sides share one answer; `test_one_vendors_two_sides_ask_who_you_are_once`; mutation caught |
| LOW | L2. `run-one` logs `HOSTS` too, and the docs and test named only three commands | T009, T010 | Fixed: docs and `TestStartLine` name `run-one` |
| LOW | L3. `pick_hosts` had no lock | T005 | Fixed: `hosts_lock` |
| INFO | I1. The three restated assertions still check the same thing (FS-002) | T007 | Confirmed by the review |
| INFO | I2. Azure DevOps' state split changes no behaviour; every `isinstance` and `whoami()` names the right side | T005, T006 | Confirmed by the review |
| INFO | I3. SEC-001 holds: no credential added or moved | T002, T003 | Confirmed by the review |
| INFO | I4. Stale names in test docstrings and an assertion message; the shape note dropped from `GitHubHost`'s docstring | T007 | Fixed |

## Requirement Traceability

| Requirement | Task | Implementation | Verification | Status |
|---|---|---|---|---|
| REQ-001 | T004, T005, T006, T008 | [`scripts/loop.py`](../../../scripts/loop.py) | `tests.test_loop_host.TestAdapterCalls`, `TestMixedPair` | VERIFIED |
| REQ-002 | T001, T002, T003 | [`scripts/loop.py`](../../../scripts/loop.py) | `tests.test_loop_host.TestAdapterOperations` | VERIFIED |
| REQ-003 | T002, T003, T005, T007 | [`scripts/loop.py`](../../../scripts/loop.py) | `tests.test_loop_azure`, `tests.test_loop` | VERIFIED |
| REQ-004 | T005, T006 | [`scripts/loop.py`](../../../scripts/loop.py) | `tests.test_loop_host.TestAdapterCalls` | VERIFIED |
| AC-001 | T004 | [`tests/test_loop_host.py`](../../../tests/test_loop_host.py) | `tests.test_loop_host.TestAdapterCalls` | VERIFIED |
| AC-002 | T001 | [`tests/test_loop_host.py`](../../../tests/test_loop_host.py) | `tests.test_loop_host.TestAdapterOperations` | VERIFIED |
| AC-003 | T007 | the GitHub and Azure DevOps suites | `python3 -m unittest tests.test_loop tests.test_loop_azure tests.test_loop_host tests.test_loop_windows` | VERIFIED |
| AC-004 | T008 | [`tests/test_loop_host.py`](../../../tests/test_loop_host.py) | `tests.test_loop_host.TestMixedPair` | VERIFIED |
| FS-001 | T004, T005 | `Loop.tracker`, `Loop.code_host` | `tests.test_loop_host.TestAdapterCalls` | VERIFIED |
| FS-002 | T007 | test fixtures only | review of the test diff | VERIFIED |
| FS-003 | T008 | the fake tracker | `tests.test_loop_host.TestMixedPair` | VERIFIED |
| SEC-001 | T002, T003 | [`scripts/loop.py`](../../../scripts/loop.py) | review of the diff | VERIFIED |
| OBS-001 | T009 | [`scripts/loop.py`](../../../scripts/loop.py) | `tests.test_loop_host.TestStartLine` | VERIFIED |
| US-001 | T007 | | AC-003's command | VERIFIED |
| US-002 | T008 | | `tests.test_loop_host.TestMixedPair` | VERIFIED |
