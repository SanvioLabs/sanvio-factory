---
spec: SPEC-018
status: complete
created: 2026-12-21
updated: 2026-12-21
---

# Tasks: SPEC-018

Execution state for this spec. A fresh session resumes work by reading this
file's checkbox state and the Requirement Traceability table below, nothing
else. Task IDs are sequential across the whole spec.

Every task carries the same three lines: the spec IDs it serves, the task IDs
it depends on, and the command that proves it. Test first in every task.

## Phase 1: The check

- [x] T001 `check_workflow` accepts `triggers`: a list of objects, each exactly one of `schedule` or `inbox`; refuses anything else naming the entry
  - Requirements: REQ-001, REQ-004
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_check_workflow -k trigger`
- [x] T002 A `schedule` in the forms REQ-002 lists; an `inbox` glob with no `/`, `\` or `..`
  - Requirements: REQ-002, REQ-003
  - Depends on: T001
  - Verification: `python3 -m unittest tests.test_check_workflow -k trigger`
- [x] T003 `triggers` without `schedule` in `runs`, or with restricted data, fails
  - Requirements: REQ-004, REQ-005
  - Depends on: T001
  - Verification: `python3 -m unittest tests.test_check_workflow -k trigger`

## Phase 2: `due`

- [x] T004 Which triggers are due, given the clock, the state file and the inbox: a schedule's most recent time after its last firing; a first sighting records now and fires nothing; an inbox file not taken
  - Requirements: REQ-002, REQ-003, REQ-007
  - Depends on: T003
  - Verification: `python3 -m unittest tests.test_workflows_script -k due`
- [x] T005 `due` starts one run per due trigger through `SANVIO_WORKFLOW_AGENT` `-p "/run-workflow <name> --as schedule"`, holding the workflow's lock, and records the firing; `--dry-run` starts nothing
  - Requirements: REQ-006, REQ-007, REQ-008, REQ-010
  - Depends on: T004
  - Verification: `python3 -m unittest tests.test_workflows_script -k due`

## Phase 3: Seen and documented

- [x] T006 `list` shows each workflow's triggers and when each last fired
  - Requirements: REQ-009
  - Depends on: T005
  - Verification: `python3 -m unittest tests.test_workflows_script -k list`
- [x] T007 `supplier-setup` carries an `inbox` trigger and passes `check_workflow.py`
  - Requirements: AC-004
  - Depends on: T003
  - Verification: `python3 -m unittest tests.test_example_workflows`
- [x] T008 `run-workflow` and `build-workflow` skills, and [`docs/building-workflows.md`](../../building-workflows.md) with the forms and the one cron and launchd line
  - Requirements: REQ-001, REQ-006
  - Depends on: T005
  - Verification: `python3 -m unittest tests.test_skills tests.test_link_files`

## Final Verification

- [x] Acceptance criteria pass: AC-001 to AC-004 each have the tests SPEC.md's table names, all merged (#1111, #1113, #1115)
- [x] Unit tests pass: in CI on each of the three, Linux 3.9 and 3.13 and Windows
- [x] Security requirements verified: restricted data can't declare `triggers`, and an inbox glob can't leave the workflow's `inputs` (#1111), each with tests; a real unattended run with the shipped settings was refused its first command, and is reported as `FAILED` (#1113)
- [x] Documentation updated: *Triggers* in [`docs/building-workflows.md`](../../building-workflows.md), both skills, a CHANGELOG entry per phase
- [x] Independent review (review-spec): done 2026-12-27, one reviewer for correctness and one for security. Both asked for changes before completion, made in #1165 and checked again by both. The smaller findings are in #1166; REQ-009 and REQ-010 are met apart from two of them: what `list` shows as last fired, and a chat run open for more than 30 minutes

## Requirement Traceability

| Requirement | Tasks |
|---|---|
| REQ-001 | T001, T008 |
| REQ-002, REQ-003 | T002, T004 |
| REQ-004 | T001, T003 |
| REQ-005 | T003 |
| REQ-006 | T005, T008 |
| REQ-007 | T004, T005 |
| REQ-008, REQ-010 | T005 |
| REQ-009 | T006 |
| AC-004 | T007 |
