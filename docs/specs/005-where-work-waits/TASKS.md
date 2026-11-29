---
spec: SPEC-005
status: ready
created: 2026-11-28
updated: 2026-11-28
---

# Tasks: SPEC-005

Execution state for this spec. A fresh session resumes from this file's
checkboxes and the Requirement Traceability table. Task IDs run across the whole
spec. Built by hand, never on the loop (the spec's Constraints). `TESTS` below
means:

```
python3 -m unittest tests.test_loop tests.test_wait_times tests.test_dashboard_data tests.test_export tests.test_usage_shape tests.test_eval_factory tests.test_link_files tests.test_changelog
```

## Phase 1: The loop's records

- [x] T001 `discover()` merges the last pass's queue into the new one: each row keeps `first_seen` until the issue leaves the queue
  - Requirements: REQ-001
  - Acceptance: AC-001
  - Depends on: None
  - Verification: `TESTS`, a fixed clock across three discovers
- [x] T002 Record hold reasons on the queue row where `discover()` already decides them (`not_accepted`, `dependency`, `scope_overlap`, `workers_busy`), with the running hold's start and the totals by reason
  - Requirements: REQ-002
  - Acceptance: AC-001
  - Depends on: T001
  - Verification: `TESTS`; a scope hold then a busy-workers hold leaves both totals
- [x] T003 At pickup, copy `first_seen` and the hold totals onto the issue's row, and set `ready_at` from the newest ready-label event in the data `fresh()` read
  - Requirements: REQ-003
  - Acceptance: AC-002
  - Depends on: T002
  - Verification: `TESTS`
- [x] T004 Time each round's end into `self.rounds[number]["round_ends"]`, record `pr_opened_at`, and write history `v: 2` with the four new fields. `dashboard_data.history_line()` and `export.loop_runs()` accept v1 and v2
  - Requirements: REQ-003
  - Acceptance: AC-002
  - Security: SEC-002
  - Depends on: T003
  - Verification: `TESTS`; a v1 line still reads in `loop_history` and `stage_times`
- [x] T005 Phase 1's CHANGELOG entry, and open the pull request
  - Depends on: T001 to T004
  - Verification: `python3 -m unittest discover -s tests`

## Phase 2: Spans

- [x] T006 Write AC-003's fixture first: a v2 line and a pull request timeline with two heads, a draft marked ready, CI running during a review wait, a review asking for changes and one loop rework round, with the spans worked by hand. Watch `spans()` fail
  - Requirements: REQ-004, REQ-005
  - Acceptance: AC-003
  - Depends on: T004
  - Verification: `python3 -m unittest tests.test_wait_times` fails for the missing module
- [x] T007 Add [`scripts/wait_times.py`](../../../scripts/wait_times.py) `spans()`: pickup, held inside it, first pass, rework, then each second after opening to one of `ci`, `review_wait`, `changes`, `merge_wait`, `other`; `ended_hour` per span
  - Requirements: REQ-004, REQ-005, REQ-014
  - Acceptance: AC-003, AC-008
  - Depends on: T006
  - Verification: `TESTS`; the spans add up to ready-to-merged to the second
- [x] T008 `read_timeline()` with one GraphQL call in the history line's own repo (a project's from its clone's origin, its base from the project's `loop.json`), required checks from `factory_checks.required_checks(repo, base)`, merged or closed timelines cached in `.sanvio/cache/waits.json`; `waits()` joins history to timelines with `unread` and `left_out`
  - Requirements: REQ-004, REQ-006, REQ-007
  - Acceptance: AC-004, AC-009
  - Security: SEC-001
  - Depends on: T007
  - Verification: `TESTS` with a fake `gh`; a second call reads the cache, not `gh`
- [x] T009 Phase 2's CHANGELOG entry, and open the pull request
  - Depends on: T006 to T008
  - Verification: `python3 -m unittest discover -s tests`; Bandit as CI runs it

## Phase 3: Dashboard

- [x] T010 `dashboard_data.py` adds `waits`: per span median, 90th percentile and count; held by reason; `unread`; `left_out`; `slowest` at 3 or more issues; the same under `by_project`; `--project NAME` for one project. Help text in the module's docstring
  - Requirements: REQ-008, REQ-015
  - Acceptance: AC-005, AC-009
  - Observability: OBS-001
  - Privacy: PRIV-001
  - Depends on: T008
  - Verification: `TESTS`
- [x] T011 The pane: `waits()` in `logic.ts`, one row per span, slowest marked, the same rows empty or full. Raise the mod's version
  - Requirements: REQ-009
  - Acceptance: AC-005
  - Depends on: T010
  - Verification: `claude plugin test factory-dashboard`; `python3 scripts/check_mod_versions.py origin/main`
- [x] T012 Phase 3's CHANGELOG entry, and open the pull request
  - Depends on: T010, T011
  - Verification: `python3 -m unittest discover -s tests`

## Phase 4: Eval runner

- [x] T013 Record `issue["split"]` (`start`, `ci`, `merge`) beside `seconds`; an older result reads as unknown
  - Requirements: REQ-012
  - Acceptance: AC-007
  - Depends on: T004
  - Verification: `TESTS`; on the tiny example `start + ci + merge` equals `seconds`
- [x] T014 `summarize()` gives each split's median; `compare` and `report` print `Moved most:` with the span and the change
  - Requirements: REQ-013
  - Acceptance: AC-007
  - Depends on: T013
  - Verification: `TESTS`; two runs whose CI waits differ name `ci`
- [x] T015 Phase 4's CHANGELOG entry, and open the pull request
  - Depends on: T013, T014
  - Verification: `python3 -m unittest discover -s tests`

## Phase 5: Hand check

Waiting on real runs (Pat, 2026-11-28: keep the gate). On that day no history
file had a version 2 line: the loops last ran before Phase 1 merged. Restart
them on the merged code; once 3 or more of their issues have merged, run T016,
then Phase 6.

- [ ] T016 Once Phase 3 has run on real issues: for 3 or more merged loop issues, work the spans by hand from GitHub and compare with the dashboard. Record each issue, both answers and any difference here
  - Depends on: T012
  - Verification: every span agrees to the minute, or the difference is a finding fixed before Phase 6

## Phase 6: Export and store

- [ ] T017 `usage_shape.py` adds RQ-8 and the `waits` keys with their `SERVES` entries; `export.py` adds `waits` from `.sanvio/cache/waits.json`, listed projects only, no `gh` call
  - Requirements: REQ-010, REQ-014
  - Acceptance: AC-006
  - Privacy: PRIV-001, PRIV-002
  - Depends on: T016
  - Verification: `TESTS`; a key with no RQ fails the shape test
- [ ] T018 `views.sql` gets a `waits` view and [`examples/usage-store/queries/rq-8.sql`](../../../examples/usage-store/queries/rq-8.sql) answers RQ-8 by project and factory version
  - Requirements: REQ-011
  - Acceptance: AC-006
  - Depends on: T017
  - Verification: `uv run --no-project --with duckdb==1.5.6 --with pytz python3 -m unittest tests.test_usage_store`
- [ ] T019 Phase 6's CHANGELOG entry, and open the pull request
  - Depends on: T017, T018
  - Verification: `python3 -m unittest discover -s tests`

## Phase 7: Docs

- [x] T020 HOW-IT-WORKS *Measuring it*, [`docs/factory-evals.md`](../../../docs/factory-evals.md) (the split and `Moved most:`), the dashboard README (the spans, and that `workers_busy` includes time the loop was stopped), [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) (the waits cache in the retention table)
  - Depends on: T019
  - Verification: `python3 scripts/link_files.py --check`; `TESTS`

## Requirement Traceability

| Requirement | Task | Status |
|---|---|---|
| REQ-001 | T001 | PASS: [`scripts/loop.py`](../../../scripts/loop.py) `time_queue()`; `test_a_queued_issue_keeps_when_it_was_first_seen_over_several_discovers` |
| REQ-002 | T002 | PASS: `time_queue()`, `close_hold()`; `test_each_hold_is_timed_by_its_reason_and_the_one_now_running_is_kept`, `test_a_dependency_and_an_unaccepted_issue_are_held_under_their_own_reasons` |
| REQ-003 | T003, T004 | PASS: `record_run()`, `ready_since()`; `test_a_history_line_says_when_the_issue_was_ready_queued_held_and_each_round_ended`, `test_a_version_2_line_reads_with_the_same_fields_as_version_1` |
| REQ-004 | T007, T008 | PASS: [`scripts/wait_times.py`](../../../scripts/wait_times.py) `spans()`, `read_timeline()`; [`tests/test_wait_times.py`](../../../tests/test_wait_times.py) `Spans`, `test_a_project_reads_its_own_repo_and_its_own_bases_required_checks` |
| REQ-005 | T007 | PASS: `github_spans()` gives each second to one span; `test_the_spans_add_up_to_ready_to_merged_to_the_second` |
| REQ-006 | T008 | PASS: `test_a_failed_read_keeps_the_loop_spans_and_counts_it_unread` |
| REQ-007 | T008 | PASS: `test_a_merged_pull_request_no_loop_run_opened_is_left_out` |
| REQ-008 | T010 | PASS: [`scripts/dashboard_data.py`](../../../scripts/dashboard_data.py) `waits()`, `wait_summary()`; [`tests/test_dashboard_data.py`](../../../tests/test_dashboard_data.py) `Waits` |
| REQ-009 | T011 | PASS: `logic.ts` `waits()`; `logic.test.ts` *wait times* |
| REQ-010 | T017 | NOT STARTED |
| REQ-011 | T018 | NOT STARTED |
| REQ-012 | T013 | PASS: [`scripts/eval_factory.py`](../../../scripts/eval_factory.py) `work()`, `merge_pull_request()`; `test_each_issues_time_is_split_into_start_ci_and_merge_adding_up_to_its_seconds`, `test_the_ci_part_is_the_wait_for_the_required_checks` |
| REQ-013 | T014 | PASS: [`scripts/eval_report.py`](../../../scripts/eval_report.py) `moved_most()`; `test_compare_names_the_part_of_the_time_that_moved_most`, `test_compare_of_two_single_runs_names_it_too`, `test_the_report_says_what_moved_most` |
| REQ-014 | T007, T017 | NOT STARTED |
| REQ-015 | T010 | PASS: `test_project_prints_that_projects_waits_alone` |
| AC-001 | T001, T002 | PASS: the REQ-001 and REQ-002 tests |
| AC-002 | T003, T004 | PASS: [`tests/test_loop.py`](../../../tests/test_loop.py) `test_a_history_line_says_when_the_issue_was_ready_queued_held_and_each_round_ended` |
| AC-003 | T006, T007 | PASS: `Spans.test_every_span_matches_the_hand_worked_answer` |
| AC-004 | T008 | PASS: the REQ-006 and REQ-007 tests |
| AC-005 | T010, T011 | PASS: `Waits` and the pane's *the same rows and lines empty or full* |
| AC-006 | T017, T018 | NOT STARTED |
| AC-007 | T013, T014 | PASS: the REQ-012 and REQ-013 tests; an older result reads as unknown (`test_an_older_result_with_no_split_moves_nothing`) |
| AC-008 | T007 | PASS: `test_a_span_ending_at_18_30_local_says_18`, `test_a_span_that_never_ended_is_null_with_a_null_hour_and_the_rest_still_add_up` |
| AC-009 | T008, T010 | PASS: `test_a_project_reads_its_own_repo_and_its_own_bases_required_checks`, `test_project_prints_that_projects_waits_alone` |
| SEC-001 | T008 | PASS: `gh api graphql` and `gh pr list` only, both reads |
| SEC-002 | T004 | PASS: the new fields are times, counts and a fixed set of reasons; `test_no_title_review_or_block_reason_reaches_the_history` still passes |
| PRIV-001 | T010, T017 | PARTIAL: the dashboard and the cache carry no login (`test_it_is_in_the_whole_document_and_carries_no_login`, `test_a_merged_pull_request_is_read_from_gh_once`); the bundle is T017 |
| PRIV-002 | T017 | NOT STARTED |
| OBS-001 | T010 | PASS: `issues`, `unread`, `left_out` and `open` in `waits` and on the pane's line |
| NFR-001 | every task | NOT STARTED |
| NFR-002 | T008 | PASS: `test_a_merged_pull_request_is_read_from_gh_once` |
| NFR-003 | T004, T013 | PASS: every existing test passes unchanged but three that list a document's keys or compare its sections, each now naming `waits` |

## Verification Evidence

- 2026-11-28, T001 to T004: `python3 -m unittest discover -s tests` ran 3447 tests, OK (skipped=23), exit 0, before the fix for finding 1.
- 2026-11-28, after the fix for finding 1: `python3 -m unittest discover -s tests` ran 3448 tests, OK (skipped=23), exit 0.

- 2026-11-28, T006: `python3 -m unittest tests.test_wait_times` failed with `ModuleNotFoundError: No module named 'wait_times'` before the module existed.
- 2026-11-28, T007 and T008: `python3 -m unittest tests.test_wait_times`, 21 tests OK. `uvx bandit==1.9.4 -q -r scripts/wait_times.py --severity-level medium --confidence-level medium`, no findings.
- 2026-11-28, T008 against GitHub: the query read a real merged loop pull request in this repo and its base's three required checks; its spans (`ci` 534 s, `merge_wait` 36 s, `other` 3 s, no review) added up to its 573 s from opened to merged. The first version of the query asked for up to 1,000,000 nodes and GitHub refused it; it's now 75,000.
- 2026-11-28, T010 and T011: `python3 -m unittest tests.test_dashboard_data tests.test_wait_times tests.test_mod_versions` OK; `claude plugin test factory-dashboard` 144 pass, 0 fail; `python3 scripts/check_mod_versions.py origin/main` exit 0 (factory-dashboard 0.10.0 to 0.11.0). The dashboard's corrupt-history tests caught `wait_times.history()` failing on a file that isn't UTF-8 or nests too deep; it now skips both.
- 2026-11-28, T013 and T014: `python3 -m unittest tests.test_eval_factory` OK, exit 0. The CI part is measured against a real quarter-second poll: the issue whose checks were pending for one poll has `ci` of 0.25 s or more, the one that passed at once less.
- 2026-11-28, T020: written before Phase 5 and 6, since every doc it names describes Phases 1 to 4; Phase 6's export and store docs go with T019. `python3 scripts/link_files.py --check`, 0 to link.

## Review Findings

| # | Severity | Finding | State |
|---|---|---|---|
| 1 | HIGH | A run that ended `stopped`, or a killed loop, kept the issue's `queue_times` entry, so its next run would have repeated the first run's holds and an old `first_seen` | Fixed in T001 to T004: pickup takes the entry off, and a pass never gives a running issue a new one. `test_a_second_run_of_the_same_issue_starts_its_times_again` |
| 2 | MEDIUM | Spec drift: REQ-001, REQ-002 and AC-001 put `first_seen` and the holds on the queue row; they're in `status.json` `queue_times`, keyed by issue, because the queue's readers (the factory-floor mod, `send_usage.py`, nine loop tests) compare its rows exactly. And the v2 line adds `first_seen`, which REQ-003's list doesn't name | Resolved, Pat 2026-11-28: keep `queue_times` and `first_seen`; REQ-001, REQ-002, REQ-003 and AC-001 amended to say so |
| 3 | LOW | Time the loop isn't running (stopped, off hours) counts toward whichever hold was running when it stopped, not only `workers_busy` as PLAN.md's Risks and T020 say | Documented, not fixed: the dashboard README says so. Fix only if the hand check (T016) shows it matters |
