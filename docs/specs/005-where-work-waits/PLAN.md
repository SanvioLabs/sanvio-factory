---
spec: SPEC-005
status: ready
created: 2026-11-28
updated: 2026-11-28
---

# Implementation Plan: SPEC-005

## Specification

Link: [`SPEC.md`](SPEC.md). Its status when this plan was written: `ready` as of
2026-11-28. If the spec changes after this date, this plan may be stale.

## Repository Analysis

Read for this plan:

- [`scripts/loop.py`](../../../scripts/loop.py)
  - `discover()` lists the ready issues and rebuilds `status["queue"]` from scratch on every pass as `{number, title}`. Nothing carries over from the last pass, so a first-seen time has to be merged in.
  - The same pass already decides each hold: `accepted()` (not accepted), `held()` (a dependency still open), and `hold()` (Scope overlaps a running issue, which writes `waiting_on` and `held_path` on the queue row).
  - `fresh()` reads the issue through `ISSUE_QUERY` just before the run starts. That query already returns every `LabeledEvent` with `createdAt` and the label's name, so the time the ready label went on is in hand at pickup with no new GitHub call.
  - `mark()` creates the issue's row; `time_step()` keeps `step_started` and `step_seconds`.
  - Lines 5682 to 5685 append each round's tests, verdict, fix reasons and changed tests to `self.rounds[number]`, at the end of that round's Validate.
  - The Scale step opens the pull request, then `mark(number, state="pr", pr=url)`, which ends the run.
  - `record_run()` writes the `v: 1` history line from a fixed set of fields.
- [`scripts/dashboard_data.py`](../../../scripts/dashboard_data.py)
  - `stage_times()` = `loop_steps()` + `stage_pull_requests()` + `slowest()`. `STAGE_PR_FIELDS` is what `gh pr list` returns for it.
  - `REWORK_CACHE` and `cached()` cache each merged pull request's commits once, the pattern NFR-002 asks for.
  - `missing()` and the `why` values are how a half that can't be read says so.
- [`scripts/factory_checks.py`](../../../scripts/factory_checks.py): `required_checks(repo, base)` reads a branch's required checks from protection and rulesets without admin rights. The `ci` and `merge_wait` spans need exactly that list.
- [`scripts/export.py`](../../../scripts/export.py) and [`scripts/usage_shape.py`](../../../scripts/usage_shape.py): `LOOP_KEYS` is `usage_shape.LOOP_RUN_KEYS`. `QUESTIONS` holds RQ-1 to RQ-6. `SERVES` maps every bundle key to the questions it serves, and a test fails on a key that serves none.
- [`examples/usage-store/queries/`](../../../examples/usage-store/queries/): one `rq-N.sql` per question over the `loop_runs` view in `views.sql`. [`tests/test_usage_store.py`](../../../tests/test_usage_store.py) runs them under DuckDB in CI.
- [`scripts/eval_factory.py`](../../../scripts/eval_factory.py)
  - The run loop times each issue with `time.monotonic()` around `start_issue()` plus `merge_pull_request()`, and adds the total to `issue["seconds"]`.
  - `merge_pull_request()` polls `gh pr checks` until every required check passes, so the CI wait has a clear start and end there.
  - `compare_groups()` and `cmd_compare()` print `Better:` and `Worse:` lines from [`scripts/eval_report.py`](../../../scripts/eval_report.py)'s `moved()`.
- [`examples/mods/factory-dashboard/hooks/logic.ts`](../../../examples/mods/factory-dashboard/hooks/logic.ts): `stageTimes()` turns `doc.stage_times` into a table with the slowest stage marked. Its tests are in `logic.test.ts`, run by `claude plugin test factory-dashboard`. [`scripts/check_mod_versions.py`](../../../scripts/check_mod_versions.py) in CI wants the mod's version raised.
- Tests:
  - [`tests/test_loop.py`](../../../tests/test_loop.py), with fixed clocks and a fake `gh`.
  - [`tests/test_dashboard_data.py`](../../../tests/test_dashboard_data.py), whose `StageTimes` and `Rework` classes are the fixture pattern.
  - [`tests/test_export.py`](../../../tests/test_export.py) and [`tests/test_usage_shape.py`](../../../tests/test_usage_shape.py).
  - [`tests/test_eval_factory.py`](../../../tests/test_eval_factory.py), whose `ScoredRun` has a fake `gh` and stub adapter.

## Existing Patterns

- **Numbers and labels only in the loop's records.** `record_run()` builds its line from named fields so no title, note or review text reaches it. The new fields are times, counts and a fixed set of reasons.
- **A half that can't be read says why.** `stage_times` returns `{"why": ...}` for a half `gh` couldn't read. `waits` does the same and counts `unread` rather than showing zeros.
- **Cache what can't change.** A merged pull request's timeline is final, so it's read once, like `loop_rework`'s commits.
- **The bundle's shape is the gate.** New bundle keys go in `usage_shape.py` with their RQ in `SERVES`, or the shape test fails.
- **Standard library only** outside [`examples/`](../../../examples/).

## Design

### What the loop records

The loop records four new things, and none of them needs a new GitHub call.

1. **Queue rows keep their history across passes.** `discover()` merges the last pass's queue into the new one by issue number. A row keeps `first_seen`, and `holds`, which totals seconds by reason, plus the reason and start of the hold now running. A hold reason is set where the pass already decides it:
   - `accepted()` false gives `not_accepted`.
   - `held()` not `ok` gives `dependency`.
   - `hold()` true gives `scope_overlap`.
   - An issue that's free but not picked gives `workers_busy`.
2. **Pickup copies the queue's numbers onto the issue's row.** When `fresh()` passes, the row gets `first_seen`, the hold totals, and `ready_at`: the newest `LabeledEvent` for the ready label in the data `fresh()` already read.
3. **Each round's end is timed.** At lines 5682 to 5685, `self.rounds[number]["round_ends"]` gets the time.
4. **History becomes `v: 2`.** `record_run()` writes `ready_at`, `held_seconds`, `round_ends` and `pr_opened_at` (the time `mark(state="pr")` ran). Readers that check `v == 1` (`dashboard_data.history_line()`, `export.loop_runs()`) accept 1 or 2 and read the old fields unchanged.

**`workers_busy` is only seen when a pass runs.** If no worker is free, no pass runs, so nothing marks the queue. `wait_times.py` therefore counts any queue time not covered by another reason as `workers_busy`. REQ-002 is met because the loop records each hold it can see, and the remainder can only be workers being busy. The Risks section has the edge.

### `scripts/wait_times.py`

One module, standard library, with three parts:

- **`spans(line, timeline, required, tz)`** is a pure function. It takes a v2 history line, the pull request's timeline and its required check names, and returns each span's seconds and `ended_hour`.
  - From pickup to the pull request opening, it works from the history line alone.
  - From opening to merge or close, it walks the timeline in time order and gives each second to `ci`, `review_wait`, `changes` or `merge_wait`, in that order, with anything left over going to `other`.
- **`read_timeline(root, repo, pr)`** makes one `gh api graphql` call for the pull request, in the repo the history line belongs to: this repo for `.loop/history.jsonl`, and for `.loop/projects/<name>/history.jsonl` the repo `loop.origin_slug()` reads from that project's clone. Required checks come from `factory_checks.required_checks(repo, base)` with the base from the project's `loop.json`. It reads:
  - created, ready-for-review, merged and closed times;
  - each commit's oid with its check runs (name, `startedAt`, `completedAt`, conclusion);
  - reviews (author, state, `submittedAt`).

  It returns `None` on failure. Required checks come from `factory_checks.required_checks()`. A merged or closed timeline goes in `.sanvio/cache/waits.json`.
- **`waits(root, since, tz)`** joins every v2 history line since `since` that has a pull request to its timeline, and returns per-issue spans plus `unread` and `left_out`. A v1 line has no `ready_at`, so it counts under `left_out` with that reason.

`ended_hour` is the local hour from the machine's time zone, injected as `tz` for tests.

### Dashboard and pane

- `dashboard_data.py` adds a `waits` section built from `wait_times.waits()`: per span, median and 90th percentile in hours to 1 decimal and a count; held totals by reason; `unread`; `left_out`; and `slowest`, using the same rule as `slowest()` with 3 or more issues behind it. The same again under `by_project`, and `--project NAME` prints one project's alone (REQ-015). `loop_steps()` already reads each project's `status.json`; `waits` follows it.
- `logic.ts` adds `waits()` beside `stageTimes()`: one table row per span, the slowest marked, and the same row count whether it has data or not, following the no-layout-shift rule.

### Eval runner

- `issue["seconds"]` stays the total. Alongside it, `issue["split"] = {"start", "ci", "merge"}`:
  - `start` times `start_issue()` and `new_pull_request()`.
  - `ci` runs from the first poll inside `merge_pull_request()` to the moment every required check passes.
  - `merge` is the rest.
- `eval_report.summarize()` adds each split's median per run or group.
- `compare` and `report` print one `Moved most:` line naming the split with the largest change in median and by how much.
- A result without `split` (an older run) is read as unknown, never zero.

### Export and store (last phase)

- `wait_times.waits()` refreshes `.sanvio/cache/waits.json` each time the dashboard runs. `export.py` reads that cache and never calls `gh`.
- The bundle gets a `waits` list. Each entry is `issue`, `project` (the listed label, as for `loop_runs`), `factory`, and each span's seconds and `ended_hour`.
- `usage_shape.py` adds RQ-8 to `QUESTIONS` and maps every new key to it.
- `views.sql` gets a `waits` view, and `rq-8.sql` gives median and 90th percentile per span by project and factory version.

## Phases

| Phase | Covers | Ends with |
|---|---|---|
| 1. The loop's records | REQ-001, REQ-002, REQ-003 | v2 history lines on real runs; a PR with its CHANGELOG entry |
| 2. Spans | REQ-004 to REQ-007, REQ-014, SEC-001, SEC-002, NFR-002, every project's repo | `wait_times.py` passing AC-003, AC-004 and AC-008 against fixtures |
| 3. Dashboard | REQ-008, REQ-009, REQ-015, OBS-001, PRIV-001 | `waits` in `dashboard_data.py` and the pane; a PR |
| 4. Eval runner | REQ-012, REQ-013 | `split` and `Moved most:`; a PR |
| 5. Hand check | Q2's gate | The dashboard's spans for 3 or more real merged issues worked by hand from GitHub, recorded in TASKS.md |
| 6. Export and store | REQ-010, REQ-011, PRIV-002 | RQ-8 in the bundle and `rq-8.sql`; a PR |
| 7. Docs | none new | HOW-IT-WORKS *Measuring it*, [`docs/factory-evals.md`](../../factory-evals.md), the dashboard README |

Phases 3 and 4 depend only on 1 and 2, so they can go in either order. Phase 6 waits for phase 5.

## Outside this repo

A harness that drives the factory for one of its projects can read that
project's spans with `dashboard_data.py --json --project NAME`. Showing them in
that harness's own status and standup views is that harness's change, made once
Phase 3 lands; nothing here depends on it.

## Risks

- **`workers_busy` is a remainder.** If the loop process is stopped, queue time while it's down also counts as `workers_busy`. Mitigation: `wait_times.py` subtracts any span where `.loop/history.jsonl` and the lock show no loop running, if that turns out to matter. For now the README says so.
- **The issue timeline is capped.** `ISSUE_QUERY` reads the last 100 label and rename events. An issue relabelled more than 100 times loses its oldest, but `ready_at` only needs the newest.
- **Check runs on a fork's pull request** can be held for approval. Those seconds fall in `ci`, which is right: the pull request is waiting on CI.
- **Long-lived open pull requests** aren't cached, so each dashboard refresh reads them again. Fine at the loop's volume. Revisit if `gh` rate limits show up.
- **Mod version.** Every pane change raises `factory-dashboard`'s version, or `check_mod_versions.py` fails CI.
