---
spec: SPEC-019
status: draft
created: 2026-12-29
updated: 2026-12-29
---

# Implementation Plan: SPEC-019

## Specification

Link: [`./SPEC.md`](SPEC.md). Its status when this plan was written: `ready` as of
2026-12-29, at commit `291f1874` on `spec/019-metric-mode`. If the spec changes
after this plan is written, this line is how a later reader knows the plan may
be stale.

## Repository Analysis

| Inspected | What it showed |
|---|---|
| [`scripts/loop.py`](../../../scripts/loop.py) (15,193 lines), `Loop.process()` from line 12055 | One issue's run: `fresh()`, `ask_claim()`, `ticket.md`, `mark(step="SHAPE")`, `worktree()`, `open_pr()` for a put-back issue, `setup()`, `left_edits()`, `ticket_check()`, `look_up()`, `plan()`, `plan_check()`, `step_back()`, `tests_first()`, then `for round_no in range(1, max_rounds + 1)`. Each round checks `stopped()` and `over_budget()` first, builds with `self.agent("agent", build_prompt(...))`, resets with `git reset -q --hard <before>` and `git clean -fdq` when a build is thrown away, `add_all()`, commits with hooks off and the message `Loop: issue #N, round R.`, checks lockfiles and the tester's files with `git diff --name-only`, runs the tests with `own_command(test_command, tree, partial=True)`, reviews with `review_once()`, and on a pass calls `scale()` |
| `Loop.own_command()`, line 7968 | Runs `test_command`, `generate_command` and `setup_command` in the worktree, with `env_for_tests()`, the sandbox where `sandboxed()` says so, the caller path for a caller project, and `self.cfg["test_timeout"]` as its only timeout |
| `Loop.scale()`, line 12775 | Pushes the branch's commit by id, then `code_host.create_pr(base, head, title, pr_body(...))`, `take_ready_off()`, `label_pr()`, `mark(state="pr", pr=url)`, `save_runs()`, and a comment on the issue. `pr_body()` is at line 5745 |
| `Loop.over_budget()` line 10821, `cost_budget()` line 1529, `budget_stop()` line 10841 | `max_issue_cost_usd` is checked against `run_cost(number)`, the sum of `.loop/issue-N/usage.json` for this run, before each agent. Every agent call made through `self.agent()` already lands there |
| `Loop.stopped()` and `Loop.expired()`, line 9771 | A `STOP` file stops; `--for` sets `self.deadline` and `expired()` means "start nothing new", so a running issue keeps its rounds today |
| `merge_held()`, line 14885, and `GitHubCodeHost.pull()`, line 7023 | auto_merge holds a pull request for named reasons, `hold("it's a draft")` among them, before it ever calls `code_host.merge()` (line 15008). Its `row` is the review's row (`last_review()`: `grade`, `sha`, `patch_complete`), not the issue's `status.json` row, and `pull()` reads `number,title,headRefOid,baseRefName,isDraft,state`, no labels |
| `--grep=Loop: issue #N, round` at lines 11451, 11581 and 12299 | The lockfile check and the loop's own-commit lookups find the loop's commits by this message prefix |
| `ticket_check()` line 11837, `look_up()` line 8284 | Both start a reader agent |
| `review_once()` line 12710, `review_prompt()` line 4978, `pr_body()` line 5745 | The review prompt and the pull request body each take the plan; `pr_body(merges=)` states auto_merge's grade |
| `load_config()` line 1607, `load_project_config()` line 1641, `PROJECT_KEYS`, `MACHINE_KEYS`, `CALLER_KEYS` lines 1620 to 1632 | A project's own `loop.json` may set only `PROJECT_KEYS`, which hold the commands the loop runs for it (`test_command`, `setup_command`, `generate_command`). A caller project takes `CALLER_KEYS` from the factory instead. Everything else is a machine key, from the factory's `loop.json` |
| `start_problem()` line 4362 and `Loop.start_checks()` line 13835 | Config that can't be acted on is one `ERROR` line and `run` takes nothing |
| `SECTION`, `SCOPE` regexes lines 541 and 546, `acceptance_criteria()` line 4866, `scope_paths()` line 2016 | How the loop reads a ticket's `## Heading` sections and the backticked paths under Scope's **In:** |
| `guard_hook_settings()` line 4030, `Loop.held_to()` line 10064 | The guard's folders reach it on the hook's command line after `--confine`; a codex build has no guard ("another agent that isn't claude, whose tools the guard doesn't see") |
| [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) `hook_args()` line 1035 | Takes only `--confine <folder>` and `--factory <folder>`; anything else refuses every call |
| [`.claude/hooks/kiro_guard.py`](../../../.claude/hooks/kiro_guard.py), [`opencode_guard.py`](../../../.claude/hooks/opencode_guard.py), [`copilot_guard.py`](../../../.claude/hooks/copilot_guard.py), [`goose_guard.py`](../../../.claude/hooks/goose_guard.py) | Each parses its own arguments (`--confine`, `--shell`) and applies guard.py's rules to its engine's calls |
| [`scripts/dashboard_data.py`](../../../scripts/dashboard_data.py) `loop_throughput()` line 427 | Reads each status row's `round` |
| [`examples/mods/factory-floor/hooks/logic.ts`](../../../examples/mods/factory-floor/hooks/logic.ts) line 409, `crew-logic.ts` `roundText()` line 34 | Where the List and Crew views show a row's round |
| [`tests/test_loop.py`](../../../tests/test_loop.py) `TestAPass.setUp()` line 2420, [`tests/stand_ins.py`](../../../tests/stand_ins.py) | Full runs use a bare origin, a clone, stand-in `gh`, `agent` and `tmux` installed with `stand_ins.install()`, `LOOP_TEST_STATE`, and `loop.Loop(work, cfg).run(once=True)` |
| [`tests/test_loop.py`](../../../tests/test_loop.py) `TestProjectKeysInDocs`, line 16219 | Fails unless [`projects/README.md`](../../../projects/README.md), [`skills/loop-control/SKILL.md`](../../../skills/loop-control/SKILL.md) and [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md) each name every project key in one sentence |
| `python3 -m unittest tests.test_loop.TestPureParts -k cost_budget` | Runs, 0 tests, `OK`: a `-k` filter that matches nothing passes, so no task's verification uses `-k` |
| `python3 -m unittest tests.test_loop.TestMetricMode` and `tests.test_loop.TestPureParts.test_does_not_exist` | Both `FAILED (errors=1)`: a test named in full fails until it exists, which is the form every task uses |
| `python3 --version` | Python 3.9.6 on this Mac; the loop supports 3.9 |

## Existing Patterns

- **A round's build, keep or throw away.** `git reset -q --hard <before>` and
  `git clean -fdq` with `NO_HOOKS` (the bug-diagnosis path in `process()`) is
  how a try is undone. A kept try commits the way a round does, hooks off, with
  its own `Loop: issue #N, round K (try).` line.
- **A file the build may not change.** The tester's files check
  (`git diff --name-only <sha> HEAD -- <files>`) is the pattern for the
  protected paths check after each try.
- **Commands the loop runs.** The measurement runs through `own_command()`, so
  it gets the sandbox, the caller rules and the network limits `test_command`
  gets (SEC-001). `own_command()` gains a `timeout` argument, defaulting to
  `test_timeout`, for the metric's own `timeout_seconds` (NFR-001).
- **Where a command comes from.** `metrics` joins `PROJECT_KEYS` and
  `CALLER_KEYS`, exactly as `test_command` is in both: a project declares its own
  metrics, and a caller project takes them from the factory. No issue text is
  ever read for a command (REQ-001).
- **Config refusals.** A `metrics_problem(cfg)` beside `start_problem()`, one
  `ERROR` line, nothing taken.
- **Ticket sections.** `## Metric` is read with the existing `SECTION` regex;
  Scope's **In:** and **Out:** paths with the `scope_paths()` pattern.
- **Guard arguments on the hook command.** `--protect <path>` joins `--confine`
  and `--factory`, on the command line, never the environment, as `hook_args()`
  requires.
- **One log line per event.** `self.log("TRY", ...)`, as `BUILD` and `VALIDATE`
  are logged.
- **auto_merge holds.** A metric pull request is one more named `hold()` in
  `merge_held()`.

No new dependency.

## Architecture Impact

`process()` reads `metric_section()` at its top, before `worktree()`: an
undeclared metric blocks there, before any agent, since `ticket_check()` and
`look_up()` each start one (REQ-008). A declared one branches after `setup()`,
`left_edits()`, `ticket_check()` and `look_up()` into a new
`Loop.metric_run()`, in place of `plan()`, `plan_check()`, `tests_first()` and
the round loop. An issue without the section is untouched (AC-008).

`metric_run()`:

1. Starts from `origin/<base>`: a `loop/issue-N` with commits beyond it (an
   open pull request, or a killed run's kept tries) blocks, so no base is
   measured on top of earlier gains (FS-002).
2. Measures the base three times through `own_command()` with the metric's
   timeout, parses each with `pattern`, and takes the median as the best kept
   value (REQ-007, REQ-011). A base that can't be measured blocks the issue.
3. Loops while none of the stop limits is reached (REQ-012): `stopped()`,
   `max_tries`, `over_budget()`, `expired()`. Each try: one `self.agent("agent",
   metric_prompt(...))` call with the record so far (REQ-014); `add_all()`; the
   protected-paths diff check; a commit; the lockfile check; the test command;
   one measurement. Each try commits as `Loop: issue #N, round K (try).`, so the
   existing `--grep` matchers find it. Kept when the tests exit 0 and the value beats the best by
   more than `min_change` in the metric's direction (REQ-002); otherwise reset to
   the last kept commit and cleaned (REQ-003). Every try, and the base, is a row
   in `.loop/issue-N/results.tsv` and a `TRY` line in `loop.log` (REQ-004,
   OBS-001).
4. At the end: with a kept try, one `review_once()` on the final diff, its
   prompt given the `## Metric` section and the record where a round's is given
   the plan, then `scale()` with the record in the body in place of the plan,
   `merges=None`, the review's verdict and findings shown, nothing undone, and
   a `metric_label` on the pull request (REQ-005, REQ-013); with none, a comment on
   the issue holding the record, the ready label off, and the row marked
   `no-gain` (REQ-005).

The status row gains a `metric` object (name, base, best, tries, kept,
max_tries) that `dashboard_data.py` and factory-floor show where they show a
round (OBS-002). `pull()` reads `labels` as well, and `merge_held()` holds any
pull request carrying `metric_label`, a marker on the pull request itself, since
the row `merge_held()` reads is the review's (REQ-006).

The guard learns `--protect`: guard.py and the four named-engine guards refuse
a file-tool write to a protected path. The post-try diff check undoes a try that
changed one anyway, for every engine, so FS-001 holds where a guard is
best-effort or absent.

## Files Expected to Change

| File | Change |
|---|---|
| [`scripts/loop.py`](../../../scripts/loop.py) | `DEFAULTS` gains `metrics: {}`, `max_tries: 30` and `metric_label: "loop-metric"`; `metrics` in `PROJECT_KEYS` and `CALLER_KEYS`; `metrics_problem()`; `own_command(timeout=)`; `metric_section()`, `read_value()`, `median()`, `improves()`, `metric_prompt()`, `results_row()`; `Loop.metric_run()`; the branch in `process()`; `pr_body()` metric section; `pull()` reads `labels`; `merge_held()` hold; the status row's `metric` |
| [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) | `hook_args()` takes `--protect <path>`; file-tool writes to a protected path are refused |
| [`.claude/hooks/kiro_guard.py`](../../../.claude/hooks/kiro_guard.py), [`opencode_guard.py`](../../../.claude/hooks/opencode_guard.py), [`copilot_guard.py`](../../../.claude/hooks/copilot_guard.py), [`goose_guard.py`](../../../.claude/hooks/goose_guard.py) | Each takes `--protect` and refuses the same writes |
| [`scripts/dashboard_data.py`](../../../scripts/dashboard_data.py) | `loop_throughput()` reports a metric row's tries and best value |
| [`examples/mods/factory-floor/hooks/logic.ts`](../../../examples/mods/factory-floor/hooks/logic.ts), [`crew-logic.ts`](../../../examples/mods/factory-floor/hooks/crew-logic.ts), [`types/index.d.ts`](../../../examples/mods/factory-floor/types/index.d.ts) | A metric row shows `try K of N, best V` where a round shows |
| [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md), [`README.md`](../../../README.md), [`projects/README.md`](../../../projects/README.md), [`skills/loop-control/SKILL.md`](../../../skills/loop-control/SKILL.md), [`steering/tickets.md`](../../../steering/tickets.md) | Metric mode, the `metrics` and `max_tries` keys, the `## Metric` section |
| [`CHANGELOG.md`](../../../CHANGELOG.md) | Top entry with a `**Controls:**` line and a **Do:** line |
| [`tests/test_loop.py`](../../../tests/test_loop.py), [`tests/test_agent_hooks.py`](../../../tests/test_agent_hooks.py), [`tests/test_kiro_guard.py`](../../../tests/test_kiro_guard.py), [`tests/test_opencode_guard.py`](../../../tests/test_opencode_guard.py), [`tests/test_copilot_guard.py`](../../../tests/test_copilot_guard.py), [`tests/test_goose_guard.py`](../../../tests/test_goose_guard.py), [`tests/test_dashboard_data.py`](../../../tests/test_dashboard_data.py), [`examples/mods/factory-floor/hooks/logic.test.ts`](../../../examples/mods/factory-floor/hooks/logic.test.ts) | The tests |

## New Files Expected

| File | Purpose |
|---|---|
| `.loop/issue-N/results.tsv` (written at run time, git-ignored with `.loop/`) | The record: one row per try, the base first |

## Data Model Changes

None identified. The record is a file in `.loop/issue-N/`, kept and pruned as
those folders are; the status row's `metric` object is one more field of a row
in `.loop/status.json`.

## API and Interface Changes

- `loop.json`: `metrics` (project and caller key), `max_tries` and `metric_label` (machine keys).
- Issue body: a `## Metric` section naming one metric.
- guard command lines: `--protect <path>`, repeatable.
- `own_command(..., timeout=None)`.

## Infrastructure Changes

None identified.

## Security Considerations

- **SEC-001.** The measurement runs through `own_command()`, so it is the test
  command's twin: from `loop.json` only (`metrics` is a `PROJECT_KEYS` and
  `CALLER_KEYS` entry, exactly as `test_command`), in the worktree, sandboxed
  where `sandboxed()` says, with a caller's network closed, and its own timeout.
  A test shows a command in the issue body never runs (AC-001).
- **SEC-002.** Each metric's `protect` paths, the measurement command's own
  script where it names one in the worktree, and the paths Scope's **Out:**
  names go on the build agent's guard command after `--protect`. guard.py and
  the four named guards refuse a file-tool write there. After every try, the
  loop diffs the try against the last kept commit for those paths and undoes a
  try that changed one, with `protected` as the reason, for every engine. A
  codex build has no guard to refuse the write, so `metric_run()` refuses a
  codex build agent with one line on the issue until the owner rules otherwise
  (Open Implementation Questions).
- **SEC-003.** A try's agent is `self.agent("agent", ...)`, the same call, argv,
  guard settings, sandbox and account checks a round's build gets. A test
  compares the two argvs, which differ only by T017's `--protect` arguments.
- PRIV: none in the spec.

## Observability

- **OBS-001.** One `TRY` line per try: `try K value V kept` or `try K value V
  undone (<why>)`, and its cost, with the issue number. The base is `TRY base
  value V (median of A, B, C)`.
- **OBS-002.** The status row's `metric` object; `dashboard_data.py`'s
  throughput reports `tries` and `best` for a metric row; factory-floor's List
  and Crew views show `try K of N, best V` in place of the round.

## Evaluation Strategy

None identified. The spec's only evaluation is the live run in AC-007, which is
Phase 7.

## Implementation Phases

### Phase 1: Declaring a metric

Covers: REQ-001, REQ-010, NFR-001, AC-009, SEC-001 (where commands come from), US-001

The project-keys sentence in [`projects/README.md`](../../../projects/README.md), [`skills/loop-control/SKILL.md`](../../../skills/loop-control/SKILL.md)
and [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md) lands here, with the key, or `TestProjectKeysInDocs` stays
red for every later phase.

Expected changes: `DEFAULTS`, `PROJECT_KEYS`, `CALLER_KEYS`, `metrics_problem()`
in `start_problem()`'s chain, `own_command(timeout=)`.

Verification: `python3 -m unittest tests.test_loop.TestMetricParts.test_a_metric_missing_a_field_stops_run_naming_it`

### Phase 2: The pure parts

Covers: REQ-009, REQ-011, REQ-014, REQ-004, AC-010, AC-013

Expected changes: `metric_section()`, `read_value()`, `median()`, `improves()`,
`metric_prompt()`, `results_row()`.

Verification: `python3 -m unittest tests.test_loop.TestMetricParts.test_lower_metric_keeps_only_a_change_past_min_change`

### Phase 3: The try loop

Covers: REQ-001, REQ-002, REQ-003, REQ-004, REQ-007, REQ-008, REQ-009, REQ-012,
AC-001, AC-002, AC-003, AC-004, AC-006, AC-008, AC-011, FS-001, FS-002, FS-003,
SEC-001, SEC-003, OBS-001

Expected changes: `Loop.metric_run()` and its branch in `process()`.

Verification: `python3 -m unittest tests.test_loop.TestMetricMode.test_only_a_better_try_is_kept_and_the_tree_is_clean_after_the_rest`

### Phase 4: The guard

Covers: SEC-002, FS-001

Expected changes: `--protect` in guard.py and the four named guards; the loop
passes it to a metric run's build agent; codex refused in metric mode.

Verification: `python3 -m unittest tests.test_agent_hooks.Guard.test_protect_refuses_a_write_to_a_protected_path`

### Phase 5: Ending a run

Covers: REQ-005, REQ-006, REQ-013, AC-005, AC-012, US-003

Expected changes: the review once, `pr_body()`'s metric section, the no-gain
comment, `merge_held()`'s hold.

Verification: `python3 -m unittest tests.test_loop.TestMetricMode.test_two_kept_tries_open_one_pull_request_that_auto_merge_holds`

### Phase 6: Seeing it

Covers: OBS-002

Expected changes: the status row's `metric`, `dashboard_data.py`,
factory-floor.

Verification: `python3 -m unittest tests.test_dashboard_data.Throughput.test_a_metric_row_reports_its_tries_and_best`

### Phase 7: Docs and the live trial

Covers: AC-007, US-001, US-002, and the documentation every change carries

Expected changes: the docs listed above, [`CHANGELOG.md`](../../../CHANGELOG.md), then one live run on
`sanvio-factory-04` against `sanvio-vr-room`.

Verification: `python3 -m unittest tests.test_loop.TestMetricParts.test_the_docs_describe_metric_mode`, then
the live run's pull request and record, as T022 says.

## Testing Strategy

Python's `unittest`, the runner [`steering/building-and-testing.md`](../../../steering/building-and-testing.md) and
[`scripts/run_tests.py`](../../../scripts/run_tests.py) use:
`python3 -m unittest discover -s tests` for the suite, and each task's test by
its full name (`tests.test_loop.TestMetricMode.<test>`), since a `-k` filter
that matches nothing passes.

- **Unit:** `TestMetricParts` in [`tests/test_loop.py`](../../../tests/test_loop.py) for the pure functions and
  config checks.
- **Integration:** `TestMetricMode` in [`tests/test_loop.py`](../../../tests/test_loop.py), built on
  `TestAPass.setUp()`'s pattern (a bare origin, a clone, stand-in `gh` and
  `agent`) through a shared helper rather than a subclass, so `TestAPass`'s
  tests don't run twice, with a stand-in measurement script whose output the test scripts
  per call, so a run sees better, worse, equal and unreadable values in order.
- **Guards:** the existing guard test modules.
- **factory-floor:** its `*.test.ts`, run by `claude plugin test factory-floor`
  from [`examples/mods/`](../../../examples/mods/), which the suite runs where Claude Code is installed.
- **Live:** AC-007 on `sanvio-factory-04`.

## Migration Strategy

None. Both keys default to off: `metrics` empty means no issue can run in
metric mode, and an issue without `## Metric` runs as today.

## Rollback Strategy

Revert the change. A `loop.json` with `metrics` set then has a key the loop
doesn't know, which it ignores as it ignores any unknown key.

## Risks

- **A noisy measurement keeps a change that didn't help.** `min_change` and the
  median base are the spec's answer; the record shows every value so a person
  can judge.
- **A try that games the number.** FS-001 is held twice, by the guard and by
  the diff check, and the reviewer reads the final diff.
- **A long night.** 30 tries of build, tests and measurement can run for hours;
  `max_issue_cost_usd` and `--for` bound it, and `STOP` ends it between tries.
- **`process()` is long.** Keeping metric mode in its own method, entered from
  one branch, keeps the issue loop's code unchanged.

## Open Implementation Questions

For the spec's owner. None blocks Phase 1 or 2.

1. **Codex builds and SEC-002.** A codex build has no guard to refuse a write,
   so SEC-002's guard layer can't hold for it. The plan refuses a codex build
   agent in metric mode (Phase 4, T013). The diff check alone would hold FS-001
   after the fact; allowing codex on that alone is the owner's call.
2. **How an issue marks paths never to touch.** The spec says "the paths the
   issue marks as never to touch" without a form. The plan reads the backticked
   paths under Scope's **Out:**, the ticket convention the loop already parses
   **In:** from. US-002's "which files may change" is read as Scope's **In:**,
   given to the agent in its prompt.
3. **A metric issue put back while its pull request is open.** The issue loop
   continues on the open pull request's branch. For metric mode, the plan blocks
   such an issue, asking for the pull request to be closed first, so every run
   measures its own base (FS-002).
4. **Metric mode skips `plan()`, `plan_check()` and `tests_first()`.** The spec
   doesn't say. The plan skips them: a try is one small change the agent
   chooses, the record is its plan, and the reviewer gets the `## Metric`
   section and the record where it would get a plan. `ticket_check()` and
   `look_up()` still run.
5. **FS-001 names "the tests".** SEC-002's guard covers the metric's declared
   files and the issue's never-touch paths, which don't include the tests by
   default. The plan protects only what is declared, and a project lists its
   test folders in the metric's `protect` to cover them; the final review reads
   the diff either way. Protecting the tests by default is the owner's call.
6. **The REQ-006 marker.** The plan adds a `metric_label` and has `pull()` read
   labels. The cheaper alternative is to open a metric pull request as a draft,
   which `merge_held()` already holds, at the cost of a reviewer reading it as
   unfinished. The plan takes the label.
7. **The issue after a run with no kept try.** The spec says comment the record.
   The plan also takes the ready label off and marks the row `no-gain`, so the
   loop doesn't take the issue again at once.
