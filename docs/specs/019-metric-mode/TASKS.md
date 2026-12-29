---
spec: SPEC-019
status: draft
created: 2026-12-29
updated: 2026-12-29
---

# Tasks: SPEC-019

Execution state for this spec. A fresh session resumes work by reading this
file's checkbox state and the Requirement Traceability table below, nothing
else. Task IDs are sequential across the whole spec.

Every task carries the same three lines: the spec IDs it serves, the task IDs
it depends on, and the command that proves it. Test first in every task. Each
command names its test in full, because a `-k` filter that matches nothing
passes.

## Phase 1: Declaring a metric

- [ ] T001 `DEFAULTS` gains `metrics: {}` and `max_tries: 30`; `metrics` joins `PROJECT_KEYS` and `CALLER_KEYS`, so a project's own `loop.json` declares its metrics and a caller project takes them from the factory's, as `test_command` does. In the same task, [`projects/README.md`](../../../projects/README.md), [`skills/loop-control/SKILL.md`](../../../skills/loop-control/SKILL.md) and [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md) name `metrics` in their project-keys sentence, or `TestProjectKeysInDocs` goes red for every later task
  - Requirements: REQ-001, REQ-010, REQ-012, SEC-001, US-001
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_loop.TestMetricParts.test_metrics_come_from_where_test_command_comes_from tests.test_loop.TestProjectKeysInDocs`
- [ ] T002 `metrics_problem(cfg)` in `start_problem()`'s chain: a metric missing `command`, `direction` or `pattern`, a `direction` other than `lower` or `higher`, a `pattern` that doesn't compile or has no capturing group, a non-positive `timeout_seconds`, a negative `min_change`, a `protect` that isn't a list of relative paths, or a `max_tries` that isn't a whole number above 0, stops `run` with one `ERROR` line naming the metric and the field
  - Requirements: REQ-010, AC-009, REQ-012
  - Depends on: T001
  - Verification: `python3 -m unittest tests.test_loop.TestMetricParts.test_a_metric_missing_a_field_stops_run_naming_it`
- [ ] T003 `own_command(command, tree, ..., timeout=None)`: a given timeout replaces `test_timeout` for that call, and a command past it returns the timeout code the test command's timeout returns
  - Requirements: NFR-001
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_loop.TestMetricParts.test_own_command_takes_a_timeout_of_its_own`

## Phase 2: The pure parts

- [ ] T004 `metric_section(body)`: the metric name from an issue's `## Metric` section (its first backticked word, else its first word), or None when the section is missing or empty
  - Requirements: REQ-009
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_loop.TestMetricParts.test_the_metric_section_names_one_metric`
- [ ] T005 `read_value(output, pattern)`: the number the pattern's group captures from the command's output (the last match), or None when nothing matches or the capture isn't a number
  - Requirements: REQ-003, REQ-010
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_loop.TestMetricParts.test_read_value_takes_the_last_number_the_pattern_captures`
- [ ] T006 `median()` of the three base values, and `improves(value, best, direction, min_change)`: true only when the value beats the best by more than `min_change` in the direction; with base 10, 12, 11 and `min_change` 0.5 on `lower`, 10.6 is false and 10.4 true
  - Requirements: REQ-011, AC-010, REQ-002
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_loop.TestMetricParts.test_lower_metric_keeps_only_a_change_past_min_change`
- [ ] T007 `results_row()` and the record's header: try, value, kept, why not, cost in dollars, summary, tab-separated, one line each, a tab or newline in a summary flattened
  - Requirements: REQ-004
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_loop.TestMetricParts.test_a_results_row_is_one_line_with_every_field`
- [ ] T008 `metric_prompt()`: the metric, its direction and best value, Scope's **In:** paths as the files it may change, the protected paths as never to touch, the record so far as each try's value, kept or not, and summary, with no diff, and the ask to change one thing and end with a `SUMMARY:` line; the third try's prompt holds the first two tries' values and summaries and neither diff
  - Requirements: REQ-014, AC-013, US-002
  - Depends on: T007
  - Verification: `python3 -m unittest tests.test_loop.TestMetricParts.test_the_third_try_sees_two_summaries_and_no_diff`

## Phase 3: The try loop

- [ ] T009 `TestMetricMode`, a class of its own that builds the same fixture `TestAPass.setUp()` builds (a shared helper, not a subclass, so `TestAPass`'s tests don't run twice), with a stand-in measurement command whose output, exit code and delay each call takes from a list the test writes. `process()` reads `metric_section()` at its top, before `worktree()`, and an issue with the section goes to `metric_run()` after `setup()`; one without it runs through the issue loop unchanged
  - Requirements: REQ-009, AC-008
  - Depends on: T001, T004
  - Verification: `python3 -m unittest tests.test_loop.TestMetricMode.test_only_the_metric_section_switches_the_mode`
- [ ] T010 An issue naming a metric no `loop.json` declares is blocked at the top of `process()`, before `worktree()` and before any agent (`ticket_check()` and `look_up()` both start one), its comment naming the declared metrics
  - Requirements: REQ-008, AC-006
  - Depends on: T009
  - Verification: `python3 -m unittest tests.test_loop.TestMetricMode.test_an_undeclared_metric_blocks_naming_the_declared_ones`
- [ ] T011 Every run starts from `origin/<base>`: a `loop/issue-N` branch with commits beyond it (an open pull request, or a killed run's kept tries) blocks the issue, asking a person to close the pull request or delete the branch, so no base is measured on top of earlier gains. Then the base is measured three times in this run, before any try, through `own_command()` with the metric's timeout, and its median is the first best; a base that can't be measured (non-zero exit, timeout, no value) blocks the issue, naming which
  - Requirements: REQ-007, REQ-011, FS-002, SEC-001
  - Depends on: T003, T006, T009
  - Verification: `python3 -m unittest tests.test_loop.TestMetricMode.test_the_base_is_measured_three_times_in_this_run tests.test_loop.TestMetricMode.test_a_base_that_cannot_be_measured_blocks tests.test_loop.TestMetricMode.test_a_branch_ahead_of_base_blocks_before_measuring`
- [ ] T012 Each try: one build agent call with `metric_prompt()`, `add_all()`, a commit `Loop: issue #N, round K (try).`, so the lockfile check's and the loop-commit matchers' `--grep=Loop: issue #N, round` (lines 11451, 11581, 12299) find it, the lockfile check, the test command, one measurement. Kept only when the tests exit 0 and `improves()`; otherwise reset to the last kept commit and cleaned, its reason one of: tests failed, measurement failed, timed out, unreadable, not better. An issue body carrying its own command for the metric never runs it
  - Requirements: REQ-001, REQ-002, REQ-003, AC-001, AC-002, AC-003, FS-003, SEC-001, NFR-001
  - Depends on: T005, T008, T011
  - Verification: `python3 -m unittest tests.test_loop.TestMetricMode.test_only_a_better_try_is_kept_and_the_tree_is_clean_after_the_rest tests.test_loop.TestMetricMode.test_the_body_command_never_runs tests.test_loop.TestMetricMode.test_a_better_try_whose_tests_fail_is_undone tests.test_loop.TestMetricMode.test_a_failed_or_timed_out_measurement_is_undone`
- [ ] T013 A try's agent is started with the argv, guard settings and sandbox a round's build gets, apart from the `--protect` arguments T017 adds; a build agent the guard can't hold (one `held_to()` returns None for in a project where its tools aren't confined, such as codex) is refused in metric mode with one line on the issue, until the owner rules otherwise (PLAN, Open Implementation Questions 1)
  - Requirements: SEC-003, SEC-002
  - Depends on: T012
  - Verification: `python3 -m unittest tests.test_loop.TestMetricMode.test_a_try_starts_its_agent_as_a_round_build_does tests.test_loop.TestMetricMode.test_an_unguarded_build_agent_is_refused`
- [ ] T014 After each try, the loop diffs it against the last kept commit for the metric's `protect` paths, the measurement's own script in the worktree, and Scope's **Out:** paths, and undoes a try that changed one, with `protected` as its reason
  - Requirements: SEC-002, FS-001
  - Depends on: T012
  - Verification: `python3 -m unittest tests.test_loop.TestMetricMode.test_a_try_that_changes_a_protected_path_is_undone`
- [ ] T015 Every try and the base are rows in `.loop/issue-N/results.tsv`, the base first, and each writes one `TRY` line in `loop.log` with the issue, the try, the value, kept or why not, and its cost
  - Requirements: REQ-004, AC-004, OBS-001
  - Depends on: T007, T012
  - Verification: `python3 -m unittest tests.test_loop.TestMetricMode.test_every_try_is_a_row_and_a_try_line_the_base_first`
- [ ] T016 The run stops at the first of `max_tries`, `max_issue_cost_usd` counted over every try of the run, `--for` (`expired()`, checked between tries, since today it only stops new issues), or a `STOP` file: with no other limit it stops at 30 tries, and earlier when the budget or `--for` is reached first
  - Requirements: REQ-012, AC-011
  - Depends on: T012
  - Verification: `python3 -m unittest tests.test_loop.TestMetricMode.test_a_run_stops_at_the_first_of_its_limits`

## Phase 4: The guard

- [ ] T017 guard.py's `hook_args()` takes `--protect <path>`, repeatable, and refuses a file-tool write to a protected path or anything under it; kiro, opencode, copilot and goose guards take `--protect` and refuse the same; `metric_run()` puts each protected path on the build agent's guard command
  - Requirements: SEC-002, FS-001
  - Depends on: T014
  - Verification: `python3 -m unittest tests.test_agent_hooks.Guard.test_protect_refuses_a_write_to_a_protected_path tests.test_kiro_guard.Held.test_protect_refuses_a_write_to_a_protected_path tests.test_opencode_guard.Held.test_protect_refuses_a_write_to_a_protected_path tests.test_copilot_guard.Held.test_protect_refuses_a_write_to_a_protected_path tests.test_goose_guard.Held.test_protect_refuses_a_write_to_a_protected_path`

## Phase 5: Ending a run

- [ ] T018 With at least one kept try, the reviewer reads the final diff once, after the last try, through `review_once()` with `review_prompt()` given the `## Metric` section and the record where it is given a plan; the run opens one pull request whose commits are the kept tries and whose `pr_body()` has the metric, the base, the best and the record as a table in place of the plan, and `merges=None`, so the body promises no merge; a FIX verdict and its findings are on the pull request and every kept commit is still on the branch
  - Requirements: REQ-005, REQ-013, REQ-006, AC-005, AC-012, US-003, FS-003
  - Depends on: T015, T016
  - Verification: `python3 -m unittest tests.test_loop.TestMetricMode.test_a_fix_review_goes_on_the_pull_request_and_undoes_nothing`
- [ ] T019 With no kept try, no pull request: a comment on the issue holds the record, the ready label comes off, and the row is `no-gain`. A pull request a metric run opened carries a `metric_label` (default `loop-metric`) put on it by `scale()`; `pull()` (line 7023) reads `labels` too, and `merge_held()` holds a pull request carrying it, with auto_merge on. The marker is on the pull request, not in `status.json`, since `merge_held()` reads the review's row
  - Requirements: REQ-005, REQ-006, AC-005
  - Depends on: T018
  - Verification: `python3 -m unittest tests.test_loop.TestMetricMode.test_two_kept_tries_open_one_pull_request_that_auto_merge_holds tests.test_loop.TestMetricMode.test_no_kept_try_comments_the_record_and_opens_nothing`

## Phase 6: Seeing it

- [ ] T020 The status row's `metric` object (name, base, best, tries, kept, max_tries) updates after each try; `dashboard_data.py`'s throughput reports a metric row's tries and best; factory-floor's List and Crew views show `try K of N, best V` in place of the round
  - Requirements: OBS-002
  - Depends on: T015
  - Verification: `python3 -m unittest tests.test_dashboard_data.Throughput.test_a_metric_row_reports_its_tries_and_best && (cd examples/mods && claude plugin test factory-floor)`

## Phase 7: Docs and the live trial

- [ ] T021 [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md) (metric mode, and rows for `metrics` and `max_tries`), [`README.md`](../../../README.md), [`steering/tickets.md`](../../../steering/tickets.md) (the `## Metric` section, and Scope's **Out:** as protected paths), and a top [`CHANGELOG.md`](../../../CHANGELOG.md) entry with a `**Controls:**` line from `python3 scripts/controls.py touched origin/main` and a **Do:** line. A test reads the docs for those names
  - Requirements: US-001, US-002
  - Depends on: T001, T020
  - Verification: `python3 -m unittest tests.test_loop.TestMetricParts.test_the_docs_describe_metric_mode`
- [ ] T022 Live: declare a metric for `sanvio-vr-room` on `sanvio-factory-04` (its test suite's runtime, say), file one issue with a `## Metric` section, and let one run finish; it keeps at least one try and opens a pull request. Record the run and attach `results.tsv` on the planning issue. A person sets the metric on the node and labels the issue
  - Requirements: AC-007, REQ-002, US-003
  - Depends on: T019, T021
  - Verification: `gh pr list --repo SanvioLabs/sanvio-vr-room --head loop/issue-<N> --state all --json url -q '.[0].url' | command grep .` prints the run's pull request, and fails when there is none; `<N>` is the trial issue's number, known once it's filed. The record attached to the planning issue is the evidence AC-007 names

## Final Verification

- [ ] Acceptance criteria pass
- [ ] Unit tests pass
- [ ] Integration tests pass
- [ ] Security requirements verified
- [ ] Documentation updated
- [ ] Independent review completed (`review-spec`)

## Verification Evidence

Never fabricate a result. A check with no fresh output behind it is not
checked.

### [T001 or check name]

Command:

```
[actual command]
```

Result:

```
[actual output, or a PASS/FAIL summary with the count, e.g. "PASS, 12/12"]
```

## Requirement Traceability

| Requirement | Task | Implementation | Verification | Status |
|---|---|---|---|---|
| US-001 | T001, T021 | `PROJECT_KEYS`, docs | `TestMetricParts.test_metrics_come_from_where_test_command_comes_from` | NOT STARTED |
| US-002 | T008, T021 | `metric_prompt()`, [`steering/tickets.md`](../../../steering/tickets.md) | `TestMetricParts.test_the_third_try_sees_two_summaries_and_no_diff` | NOT STARTED |
| US-003 | T018, T022 | `pr_body()` metric section | `TestMetricMode.test_a_fix_review_goes_on_the_pull_request_and_undoes_nothing` | NOT STARTED |
| REQ-001 | T001, T012 | `PROJECT_KEYS`, `CALLER_KEYS`, `metric_run()` | `TestMetricMode.test_the_body_command_never_runs` | NOT STARTED |
| REQ-002 | T006, T012 | `improves()`, `metric_run()` | `TestMetricMode.test_only_a_better_try_is_kept_and_the_tree_is_clean_after_the_rest` | NOT STARTED |
| REQ-003 | T005, T012 | `read_value()`, `metric_run()` | `TestMetricMode.test_a_failed_or_timed_out_measurement_is_undone` | NOT STARTED |
| REQ-004 | T007, T015 | `results_row()`, `metric_run()` | `TestMetricMode.test_every_try_is_a_row_and_a_try_line_the_base_first` | NOT STARTED |
| REQ-005 | T018, T019 | `metric_run()`, `scale()` | `TestMetricMode.test_no_kept_try_comments_the_record_and_opens_nothing` | NOT STARTED |
| REQ-006 | T018, T019 | `metric_label`, `pull()`, `merge_held()`, `pr_body(merges=None)` | `TestMetricMode.test_two_kept_tries_open_one_pull_request_that_auto_merge_holds` | NOT STARTED |
| REQ-007 | T011 | `metric_run()` | `TestMetricMode.test_the_base_is_measured_three_times_in_this_run` | NOT STARTED |
| REQ-008 | T010 | `metric_run()` | `TestMetricMode.test_an_undeclared_metric_blocks_naming_the_declared_ones` | NOT STARTED |
| REQ-009 | T004, T009 | `metric_section()`, `process()` | `TestMetricMode.test_only_the_metric_section_switches_the_mode` | NOT STARTED |
| REQ-010 | T001, T002, T005 | `DEFAULTS`, `metrics_problem()` | `TestMetricParts.test_a_metric_missing_a_field_stops_run_naming_it` | NOT STARTED |
| REQ-011 | T006, T011 | `median()`, `improves()` | `TestMetricParts.test_lower_metric_keeps_only_a_change_past_min_change` | NOT STARTED |
| REQ-012 | T001, T002, T016 | `max_tries`, `metric_run()` | `TestMetricMode.test_a_run_stops_at_the_first_of_its_limits` | NOT STARTED |
| REQ-013 | T018 | `metric_run()`, `review_once()` | `TestMetricMode.test_a_fix_review_goes_on_the_pull_request_and_undoes_nothing` | NOT STARTED |
| REQ-014 | T008 | `metric_prompt()` | `TestMetricParts.test_the_third_try_sees_two_summaries_and_no_diff` | NOT STARTED |
| AC-001 | T012 | `metric_run()` | `TestMetricMode.test_the_body_command_never_runs` | NOT STARTED |
| AC-002 | T012 | `metric_run()` | `TestMetricMode.test_only_a_better_try_is_kept_and_the_tree_is_clean_after_the_rest` | NOT STARTED |
| AC-003 | T012 | `metric_run()` | `TestMetricMode.test_a_better_try_whose_tests_fail_is_undone` | NOT STARTED |
| AC-004 | T015 | `metric_run()` | `TestMetricMode.test_every_try_is_a_row_and_a_try_line_the_base_first` | NOT STARTED |
| AC-005 | T018, T019 | `scale()`, `merge_held()` | `TestMetricMode.test_two_kept_tries_open_one_pull_request_that_auto_merge_holds` | NOT STARTED |
| AC-006 | T010 | `metric_run()` | `TestMetricMode.test_an_undeclared_metric_blocks_naming_the_declared_ones` | NOT STARTED |
| AC-007 | T022 | live run on `sanvio-factory-04` | the record on the planning issue | NOT STARTED |
| AC-008 | T009 | `process()` | `TestMetricMode.test_only_the_metric_section_switches_the_mode` | NOT STARTED |
| AC-009 | T002 | `metrics_problem()` | `TestMetricParts.test_a_metric_missing_a_field_stops_run_naming_it` | NOT STARTED |
| AC-010 | T006 | `improves()` | `TestMetricParts.test_lower_metric_keeps_only_a_change_past_min_change` | NOT STARTED |
| AC-011 | T016 | `metric_run()` | `TestMetricMode.test_a_run_stops_at_the_first_of_its_limits` | NOT STARTED |
| AC-012 | T018 | `metric_run()` | `TestMetricMode.test_a_fix_review_goes_on_the_pull_request_and_undoes_nothing` | NOT STARTED |
| AC-013 | T008 | `metric_prompt()` | `TestMetricParts.test_the_third_try_sees_two_summaries_and_no_diff` | NOT STARTED |
| FS-001 | T014, T017 | the diff check, `--protect` | `TestMetricMode.test_a_try_that_changes_a_protected_path_is_undone` | NOT STARTED |
| FS-002 | T011 | `metric_run()` | `TestMetricMode.test_a_branch_ahead_of_base_blocks_before_measuring` | NOT STARTED |
| FS-003 | T012, T018 | `metric_run()` | `TestMetricMode.test_only_a_better_try_is_kept_and_the_tree_is_clean_after_the_rest` | NOT STARTED |
| SEC-001 | T001, T011, T012 | `PROJECT_KEYS`, `own_command()` | `TestMetricParts.test_metrics_come_from_where_test_command_comes_from` | NOT STARTED |
| SEC-002 | T013, T014, T017 | guards, the diff check | `Guard.test_protect_refuses_a_write_to_a_protected_path` | NOT STARTED |
| SEC-003 | T013 | `metric_run()` | `TestMetricMode.test_a_try_starts_its_agent_as_a_round_build_does` | NOT STARTED |
| OBS-001 | T015 | `metric_run()` | `TestMetricMode.test_every_try_is_a_row_and_a_try_line_the_base_first` | NOT STARTED |
| OBS-002 | T020 | status row, `dashboard_data.py`, factory-floor | `Throughput.test_a_metric_row_reports_its_tries_and_best` | NOT STARTED |
| NFR-001 | T003, T012 | `own_command(timeout=)` | `TestMetricParts.test_own_command_takes_a_timeout_of_its_own` | NOT STARTED |

## Review Findings

| Severity | Finding | File | Source | Status |
|---|---|---|---|---|
