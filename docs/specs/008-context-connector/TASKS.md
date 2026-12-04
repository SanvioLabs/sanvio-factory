---
spec: SPEC-008
status: in-progress
created: 2026-12-04
updated: 2026-12-04
---

# Tasks: SPEC-008

Execution state for this spec. A fresh session resumes work by reading this
file's checkbox state and the Requirement Traceability table below, nothing
else. Task IDs are sequential across the whole spec.

## Phase 1: What loop.json may say

- [ ] T001 `context_connector` and `context_refuse` in `DEFAULTS`, and `context_problem()`: a dict with a command and a list of tool names, every name free of a refused word and read by the guard as a plain read, a claude `reader_agent`, and never a caller project
  - Requirements: REQ-002, REQ-003, REQ-009, AC-001, AC-002, AC-008, SEC-002
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_loop -k ContextConnector.test_loop_json`
- [ ] T002 `run()` refuses to start on `context_problem()`, one ERROR line naming the key, before any agent
  - Requirements: REQ-003, REQ-009, AC-002, AC-008
  - Depends on: T001
  - Verification: `python3 -m unittest tests.test_loop -k ContextConnector.test_a_refused`

## Phase 2: The context step

- [ ] T003 `Loop.look_up()` before `plan()`: the confined reader with `--mcp-config` for the one server, only the named tools allowed, the default permission mode, a turn cap, usage under step `context`, `context.md` written, its edits discarded
  - Requirements: REQ-001, REQ-004, REQ-008, AC-003, SEC-001, NFR-003
  - Depends on: T001
  - Verification: `python3 -m unittest tests.test_loop -k ContextConnector.test_the_step`
- [ ] T004 The server's environment and folder: the evaluator's `/usr/bin/env -u` names, lifted into one helper both use, and a shell that leaves the worktree first
  - Requirements: REQ-005, AC-005, SEC-003
  - Depends on: T003
  - Verification: `python3 -m unittest tests.test_loop -k "ContextConnector.test_the_server Evaluator"`
- [ ] T005 A failed, empty or over-budget lookup goes on to plan without it, saying so in the log
  - Requirements: REQ-007, AC-007
  - Depends on: T003
  - Verification: `python3 -m unittest tests.test_loop -k ContextConnector.test_a_lookup_that`
- [ ] T006 The report reaches the plan and build prompts, and a replan's, quoted under a fixed heading and capped
  - Requirements: REQ-006, AC-006, SEC-001
  - Depends on: T003
  - Verification: `python3 -m unittest tests.test_loop -k ContextConnector.test_the_report`

## Phase 3: What it records

- [ ] T007 The pull request's Context section: tools called, read from `agent.log`, and each term with its status and source
  - Requirements: REQ-010, AC-009
  - Depends on: T003
  - Verification: `python3 -m unittest tests.test_loop -k ContextConnector.test_the_pull_request`
- [ ] T008 `CONTEXT` log lines for the step, its tools and terms, or its skip
  - Requirements: OBS-001, OBS-002
  - Depends on: T003
  - Verification: `python3 -m unittest tests.test_loop -k ContextConnector.test_the_log`

## Phase 4: Docs and live runs

- [ ] T009 `HOW-IT-WORKS.md` keys, `steering/data-and-tools.md`, the example's README, `CHANGELOG.md`
  - Requirements: PRIV-001, PRIV-002, PRIV-003
  - Depends on: T001 to T008
  - Verification: `python3 -m unittest tests.test_steering tests.test_changelog tests.test_link_files`
- [ ] T010 Live: the loop's exact context argv against a stand-in server offering a lookup and `run_query`; the lookup answers and `run_query` is refused
  - Requirements: AC-004, SEC-002
  - Depends on: T004
  - Verification: the recorded run under Verification Evidence
- [ ] T011 Live: the loop works the example's ticket in a sandbox repo with and without the example's server
  - Requirements: AC-010, EVAL-REQ-001, Goals 1 to 5
  - Depends on: T009
  - Verification: the recorded runs under Verification Evidence

## Final Verification

- [ ] Acceptance criteria pass
- [ ] Unit tests pass
- [ ] Security requirements verified
- [ ] Documentation updated
- [ ] Independent review completed (`review-spec`)

## Verification Evidence

Never fabricate a result. A check with no fresh output behind it is not
checked.

## Requirement Traceability

| Requirement | Task | Implementation | Verification | Status |
|---|---|---|---|---|
| REQ-001 | T003 | `scripts/loop.py` `Loop.look_up()` | T003 | NOT STARTED |
| REQ-002 | T001 | `scripts/loop.py` `DEFAULTS` | T001 | NOT STARTED |
| REQ-003 | T001, T002 | `context_problem()` | T001, T002 | NOT STARTED |
| REQ-004 | T003 | `Loop.look_up()` | T003 | NOT STARTED |
| REQ-005 | T004 | `Loop.server_unset()` | T004 | NOT STARTED |
| REQ-006 | T006 | `shape_prompt()`, `build_prompt()` | T006 | NOT STARTED |
| REQ-007 | T005 | `Loop.look_up()` | T005 | NOT STARTED |
| REQ-008 | T003 | `agent(..., step="context")` | T003 | NOT STARTED |
| REQ-009 | T001 | `context_problem()` | T001 | NOT STARTED |
| REQ-010 | T007 | `pr_body()` | T007 | NOT STARTED |
| AC-001 | T001 | | T001 | NOT STARTED |
| AC-002 | T001, T002 | | T001, T002 | NOT STARTED |
| AC-003 | T003 | | T003 | NOT STARTED |
| AC-004 | T010 | | T010 | NOT STARTED |
| AC-005 | T004 | | T004 | NOT STARTED |
| AC-006 | T006 | | T006 | NOT STARTED |
| AC-007 | T005 | | T005 | NOT STARTED |
| AC-008 | T001, T002 | | T001, T002 | NOT STARTED |
| AC-009 | T007 | | T007 | NOT STARTED |
| AC-010 | T011 | | T011 | NOT STARTED |
| FS-001 | T003 | the build's argv carries no `--mcp-config` | T003 | NOT STARTED |
| FS-002 | T001, T003 | allow list by name, no text filter | T001, T003 | NOT STARTED |
| FS-003 | T011 | the sandbox ticket is the example's, unchanged | T011 | NOT STARTED |
| SEC-001 | T003, T006 | | T003, T006 | NOT STARTED |
| SEC-002 | T001, T010 | | T001, T010 | NOT STARTED |
| SEC-003 | T004 | | T004 | NOT STARTED |
| SEC-004 | T001, T003 | `context.md` in the issue folder; caller refused | T001, T003 | NOT STARTED |
| PRIV-001 | T009 | `steering/data-and-tools.md` | T009 | NOT STARTED |
| PRIV-002 | T009 | `steering/data-and-tools.md` | T009 | NOT STARTED |
| PRIV-003 | T009 | nothing tracked names a server | T009 | NOT STARTED |
| OBS-001 | T008 | `CONTEXT` log lines | T008 | NOT STARTED |
| OBS-002 | T008 | usage step `context` | T008 | NOT STARTED |
| EVAL-REQ-001 | T011 | | T011 | NOT STARTED |
| NFR-001 | all | standard library only | full suite | NOT STARTED |
| NFR-002 | all | nothing changes with the key unset | full suite | NOT STARTED |
| NFR-003 | T003 | `--max-turns` | T003 | NOT STARTED |
