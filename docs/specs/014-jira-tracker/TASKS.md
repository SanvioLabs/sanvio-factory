---
spec: SPEC-014
status: draft
created: 2026-12-29
updated: 2026-12-29
---

# Tasks: SPEC-014

Execution state for this spec. A fresh session resumes from the checkboxes here.

- [x] T001 [`scripts/jira.py`](../../../scripts/jira.py): the client, the sign-in, the document reader and writer, and [`tests/fake_jira.py`](../../../tests/fake_jira.py)
  - Requirements: REQ-008, REQ-011, REQ-013, SEC-001, NFR-001, FS-004
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_jira`
- [x] T002 `JiraTracker` and `merged_naming()`, with the operation lists in [`tests/test_loop_host.py`](../../../tests/test_loop_host.py)
  - Requirements: REQ-002, REQ-003, REQ-004, REQ-009, REQ-010, REQ-014, FS-002, FS-005
  - Depends on: T001
  - Verification: `python3 -m unittest tests.test_loop_jira.Tracker tests.test_loop_host`
- [x] T003 Settings, `pick_hosts()`, `jira_problems()` and the guard's `jira_cleared()`
  - Requirements: REQ-001, REQ-007, REQ-012, PRIV-002, OBS-001
  - Depends on: T002
  - Verification: `python3 -m unittest tests.test_loop_jira.Project`
- [x] T004 `issue_ref()` wherever the loop names an issue, and an end-to-end run
  - Requirements: REQ-005, REQ-006, REQ-015, SEC-002, SEC-003
  - Depends on: T003
  - Verification: `python3 -m unittest tests.test_loop_jira.EndToEnd`
- [x] T005 `check_jira_loop()`, the docs, the skill, the steering row and the changelog
  - Requirements: REQ-007, SEC-004
  - Depends on: T003
  - Verification: `python3 -m unittest tests.test_check_setup tests.test_steering`
- [x] T006 One real issue on a live Jira Cloud project, by a person
  - Requirements: AC-012
  - Depends on: T004, T005
  - Verification: the run's log and the pull request's link, recorded here
  - Result, 2026-12-29: Pat ran it on a Jira project of Sanvio's own, with the code in a private GitHub repo. The
    dry run named the issue, then `run --once` took it to a pull request in one round, 57 seconds and about $1.09.
    The title, branch, commit and log carry the key as they should, and the body closes nothing. Jira's history
    shows one change, the ready label coming off, and one comment. The status didn't change. The site and the key
    aren't named here (PRIV-001).
  - Not tried live: a blocked issue, dependencies, hidden text, and code on Azure Repos
