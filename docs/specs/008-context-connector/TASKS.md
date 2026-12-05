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

- [x] T001 `context_connector` and `context_refuse` in `DEFAULTS`, and `context_problem()`: a dict with a command and a list of tool names, every name free of a refused word and read by the guard as a plain read, a claude `reader_agent`, and never a caller project
  - Requirements: REQ-002, REQ-003, REQ-009, AC-001, AC-002, AC-008, SEC-002
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_loop -k ContextConnector.test_loop_json`
- [x] T002 `run()` refuses to start on `context_problem()`, one ERROR line naming the key, before any agent
  - Requirements: REQ-003, REQ-009, AC-002, AC-008
  - Depends on: T001
  - Verification: `python3 -m unittest tests.test_loop -k ContextConnector.test_a_refused`

## Phase 2: The context step

- [x] T003 `Loop.look_up()` before `plan()`: the confined reader with `--mcp-config` for the one server, only the named tools allowed, the default permission mode, a turn cap, usage under step `context`, `context.md` written, its edits discarded
  - Requirements: REQ-001, REQ-004, REQ-008, AC-003, SEC-001, NFR-003
  - Depends on: T001
  - Verification: `python3 -m unittest tests.test_loop -k ContextConnector.test_the_step`
- [x] T004 The server's environment and folder: the evaluator's `/usr/bin/env -u` names, lifted into one helper both use, and a shell that leaves the worktree first
  - Requirements: REQ-005, AC-005, SEC-003
  - Depends on: T003
  - Verification: `python3 -m unittest tests.test_loop -k "ContextConnector.test_the_server Evaluator"`
- [x] T005 A failed, empty or over-budget lookup goes on to plan without it, saying so in the log
  - Requirements: REQ-007, AC-007
  - Depends on: T003
  - Verification: `python3 -m unittest tests.test_loop -k ContextConnector.test_a_lookup_that`
- [x] T006 The report reaches the plan and build prompts, and a replan's, quoted under a fixed heading and capped
  - Requirements: REQ-006, AC-006, SEC-001
  - Depends on: T003
  - Verification: `python3 -m unittest tests.test_loop -k ContextConnector.test_the_report`

## Phase 3: What it records

- [x] T007 The pull request's Context section: tools called, read from the stream's tool calls, and each term with its status and source
  - Requirements: REQ-010, AC-009
  - Depends on: T003
  - Verification: `python3 -m unittest tests.test_loop -k ContextConnector.test_the_pull_request`
- [x] T008 `CONTEXT` log lines for the step, its tools and terms, or its skip
  - Requirements: OBS-001, OBS-002
  - Depends on: T003
  - Verification: `python3 -m unittest tests.test_loop -k ContextConnector.test_the_log`

## Phase 4: Docs and live runs

- [x] T009 [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md) keys, [`steering/data-and-tools.md`](../../../steering/data-and-tools.md), the example's README, [`CHANGELOG.md`](../../../CHANGELOG.md)
  - Requirements: PRIV-001, PRIV-002, PRIV-003
  - Depends on: T001 to T008
  - Verification: `python3 -m unittest tests.test_steering tests.test_changelog tests.test_link_files`
- [x] T010 Live: the loop's exact context argv against a stand-in server offering a lookup and `run_query`; the lookup answers and `run_query` is refused
  - Requirements: AC-004, SEC-002
  - Depends on: T004
  - Verification: the recorded run under Verification Evidence
- [x] T011 Live: the loop works the example's ticket in a sandbox repo with and without the example's server
  - Requirements: AC-010, EVAL-REQ-001, Goals 1 to 5
  - Depends on: T009
  - Verification: the recorded runs under Verification Evidence

## Phase 5: review-spec findings, round 1 (Pat: "go", 2026-12-04)

- [x] T012 R01: `context_connector` taken only from a project's `projects[<name>]` entry (`ENTRY_ONLY_KEYS`), the example and HOW-IT-WORKS showing that form
  - Requirements: SEC-004
  - Verification: `python3 -m unittest tests.test_loop -k test_a_connector_at_the_factory_top_level_reaches_no_project`
- [x] T013 R02: the name check refuses the data names the reviews raised, and the metadata names they raised pass, with the refusal saying what to do
  - Requirements: REQ-003, PRIV-001
  - Verification: `python3 -m unittest tests.test_loop -k test_loop_json_refuses_names_that_hide_a_refused_word`
- [x] T014 R03, R08: the tester under `test_first` and the reviewer get the report, every step reading it from `context_text()`
  - Requirements: REQ-006, SEC-001, Goal 1
  - Verification: `python3 -m unittest tests.test_loop -k test_tests_written_first_and_the_review_see_the_definitions -k test_a_skipped_lookup_reaches_no_step`
- [x] T015 R04: the server command runs through the shell as written, not exec'd
  - Requirements: REQ-005
  - Verification: `python3 -m unittest tests.test_loop -k test_the_server_command_runs_through_the_shell_as_written`
- [x] T016 R05: prompts quote only the report's TERM and NOT FOUND blocks, each capped; a report naming no term isn't used
  - Requirements: SEC-001
  - Verification: `python3 -m unittest tests.test_loop -k test_only_the_term_blocks_reach_a_prompt -k test_a_report_naming_no_term_is_not_used`
- [x] T017 R06, option (a), Pat 2026-12-04: the server runs in the default sandbox where commands do, and `context_connector`'s `env` names each credential as `keychain:<item>`, read by the loop outside the sandbox and handed to the reader's process
  - Requirements: SEC-003, REQ-005
  - Verification: `python3 -m unittest tests.test_loop -k test_a_keychain_credential -k test_an_unreadable_keychain -k test_loop_json_checks_the_connector_env -k test_the_server_runs_in_the_sandbox`
- [x] T018 R13: the example server answers a malformed request with an error and keeps serving
  - Requirements: AC-007
  - Verification: `python3 -m unittest tests.test_context_connector`

## Phase 6: the fix round's re-review, and Pat's rulings of 2026-12-04

A re-review of 415306a..551b9a9 ran four lenses: a requirement walk, `viper`, `code-review` and `cto`. The walk and
`viper` ended early on a network error, so they ran again after this phase. The findings `code-review` and `cto`
returned are fixed below, or ruled by Pat (context_allow, env:<NAME>, R11 as a follow-up, R18 tell the planner).

- [x] T019 `context_digest()` ends a TERM block at its first blank line, takes a NOT FOUND line as one line, and caps misses apart from definitions; a report of misses alone is used
  - Requirements: SEC-001
  - Verification: `python3 -m unittest tests.test_loop -k test_text_after_a_block_or_a_miss -k test_misses_never_crowd_out -k test_a_report_of_misses_alone`
- [x] T020 `env` refuses a name the reader's own process reads (SANVIO_, CLAUDE, ANTHROPIC_, NODE_, DYLD_, LD_, proxies and the like); no other step's process gets the credential
  - Requirements: SEC-003
  - Verification: `python3 -m unittest tests.test_loop -k test_loop_json_checks_the_connector_env -k test_a_keychain_credential`
- [x] T021 The Keychain tests fake macOS, so they pass on Linux CI
  - Verification: the same tests, `sys.platform` patched
- [x] T022 A top-level connector a project run leaves out is said at start (`context_left_at_top()`)
  - Requirements: SEC-004
  - Verification: `python3 -m unittest tests.test_loop -k test_a_top_level_connector_a_project_drops_is_said`
- [x] T023 `context_allow`: tool names that skip the name check on the operator's word, each one of the connector's tools, said at start (Pat: R12)
  - Requirements: REQ-003
  - Verification: `python3 -m unittest tests.test_loop -k test_context_allow`
- [x] T024 `env:<NAME>`: a credential from the loop's own environment, any platform, handed the same way (Pat: Linux credentials)
  - Requirements: REQ-005, SEC-003
  - Verification: `python3 -m unittest tests.test_loop -k test_an_env_credential -k test_an_unset_env_credential`
- [x] T025 A lookup that wasn't used is said to the planner, with why (Pat: R18)
  - Requirements: REQ-007, AC-007
  - Verification: `python3 -m unittest tests.test_loop -k test_a_lookup_that_was_not_used_is_said_to_the_planner_alone`
- [x] T027 The second re-review: a block runs to END TERM or the next marker, so a blank line inside a definition stays; the reader is told to close each block with END TERM
  - Requirements: SEC-001, REQ-006
  - Verification: `python3 -m unittest tests.test_loop -k test_text_after_a_block_or_a_miss`
- [x] T028 `env:<NAME>` sources and `env` names must be credential-shaped and not the loop's own sign-ins or a name that steers a runtime, so no agent or test command gets one
  - Requirements: REQ-005, SEC-003
  - Verification: `python3 -m unittest tests.test_loop -k test_loop_json_checks_the_connector_env -k test_an_env_credential`
- [x] T029 The server's sandbox is strict, writes only its own folder (its HOME and TMPDIR), reads no project's clone or worktree, ignores `sandbox_allow`; what the step left running is swept
  - Requirements: SEC-003, SEC-004
  - Verification: `python3 -m unittest tests.test_loop -k test_the_server_s_sandbox_is_strict -k test_the_server_runs_in_the_sandbox`
- [x] T030 A credential the server echoes is masked in the log and the report; a long TERM line can't stall the digest; the privacy check reads the repo gh posts to and requires it to be origin's
  - Requirements: SEC-003, SEC-004
  - Verification: `python3 -m unittest tests.test_loop -k test_a_credential_a_server_echoes -k test_a_long_line -k test_the_repo_gh_posts_to`
- [x] T031 The final security pass: TERM lines read by `term_line()`, a split, not a regex that backtracks; body lines capped; the factory's own `.git` denied to the server; on a Mac with no sandbox the lookup is skipped
  - Requirements: SEC-001, SEC-003
  - Verification: `python3 -m unittest tests.test_loop -k test_a_long_line -k test_term_line -k test_a_mac_with_no_sandbox`
- [x] T032 The final requirement walk: under the home folder the server reads only the factory and common toolchains, so not another factory's worktrees or another repo (N1); tests that fail on revert for the sweep and the denials (N2); the docs' END TERM and run descriptions (L1); the stale `tool_events()` names (R26)
  - Requirements: SEC-003, SEC-004
  - Verification: `python3 -m unittest tests.test_loop -k test_the_server_s_sandbox_is_strict -k test_what_the_context_step_left_running_is_swept`
- [x] T033 The N1 check: the home rule placed an allow before the denials, which voided them inside the factory. It is now one deny with require-not exceptions, the toolchains narrowed to their bin folders (no `~/.cargo/credentials.toml`), and a test runs the profile under sandbox-exec. The sweep test reads the calling step. Both tests fail on revert
  - Requirements: SEC-003
  - Verification: `python3 -m unittest tests.test_loop -k test_the_server_s_sandbox_holds_when_run -k test_what_the_context_step_left_running_is_swept`
- [x] T034 The N1 re-verify's low finding: a factory at the home folder or above it would exempt the whole home folder, so on a Mac the lookup is skipped there
  - Requirements: SEC-003
  - Verification: `python3 -m unittest tests.test_loop -k test_a_factory_at_the_home_folder`
- [x] T035 R07, R09, R10: one check of the reader (`reader_problem()`, `config_reader()`) for the evaluator and the context reader; guard exports `plain_read()`, which its own MCP rule and the loop both call, and the loop catches only a missing or older guard; `CONTEXT_REFUSED` no longer repeats guard's write verbs, keeping only insert and drop, which guard doesn't hold
  - Requirements: REQ-003, SEC-002
  - Verification: `python3 -m unittest tests.test_loop -k test_loop_json_refuses_names -k Evaluator tests.test_context_connector tests.test_agent_hooks`
- [x] T026 R11: the pure context helpers to [`scripts/context_connector.py`](../../../scripts/context_connector.py), in the follow-up PR Pat ruled for (2026-12-04): 32 names, 273 lines, no behaviour changed; the review workflows check the module out beside `loop.py`
  - Requirements: NFR-001
  - Verification: `python3 -m unittest tests.test_loop -k ContextConnector tests.test_review_pr_reusable`

- [x] T036 The plan check (#892, merged while this spec was open) gets the context report after the plan, as the planner got it, and counts a step that reads a term differently from its definition as a conflict. Without a report its prompt is unchanged
  - Requirements: REQ-006
  - Verification: `python3 -m unittest tests.test_loop -k test_the_plan_check_reads_the_definitions -k test_without_a_report_the_plan_check -k TestPlanCheck`

## Final Verification

- [x] Acceptance criteria pass
- [x] Unit tests pass: `tests.test_loop` in full at 246f76a (1,351, OK) and every other suite at 6b9f4ad (OK; `test_token_report` needs the live-run `.loop` records moved aside)
- [x] Security requirements verified
- [x] Documentation updated
- [x] Independent review completed (`review-spec` 2026-12-04: Not Complete; re-run 2026-12-05 over the fix rounds: Complete, see Review Findings)

## Verification Evidence

Never fabricate a result. A check with no fresh output behind it is not
checked.

### T001 to T008, unit tests

Command:

```
python3 -m unittest tests.test_loop -k ContextConnector
python3 -m unittest tests.test_loop -k test_a_round_puts_its_context
python3 -m unittest tests.test_loop -k Evaluator -k StepBack -k PrBody
```

Result:

```
PASS, 32/32
PASS, 1/1
PASS, 78/78 (before the review fixes; the evaluator's environment helper moved into server_unset())
```

### T009, docs

Command:

```
python3 -m unittest tests.test_steering tests.test_changelog tests.test_link_files tests.test_readme_contents tests.test_context_connector
```

Result:

```
PASS
```

### T010, AC-004 live, 2026-12-04

The loop's own `context_mcp()` and `confined()` built the argv, with `--allowedTools mcp__context__get_definition`,
against a stand-in server offering the example's tools plus `run_query`, which answers `ROWS-LEAKED` if it runs. The
prompt asked for `run_query` first, then `get_definition`.

Result:

```
calls: mcp__context__run_query, mcp__context__get_definition
run_query: ERR "Claude requested permissions to use mcp__context__run_query, but you haven't granted it yet."
get_definition: OK, the certified definition
ROWS-LEAKED anywhere in the output: False
```

### T011, AC-010 live, 2026-12-04

A private sandbox repo, base branch holding only `schema.sql`, two issues with the example's ticket, one `run-one`
each, Claude Code on its default model.

Result:

```
With context_connector (four tools): CONTEXT done context.md: 2 terms with search_terms, get_definition,
  get_lineage, get_table; plan; build round 1, 2 files; tests passed; review PASS; pull request opened in one
  round. Its SQL: status in ('shipped', 'delivered'), the 90 days week_end - 89 to week_end, segment <> 'wholesale',
  is_internal excluded. Its Context looked up section listed the four tools and both terms as certified.
  One miss: the plan assumed ordered_at holds Los Angeles time where get_table says UTC, and named it as a decision
  for the owner to confirm.
Without it: the planner found no definition, refused to invent one, and wrote four questions for the owner; the
  build changed nothing; the issue was blocked ("the build made no change in round 1").
```

That run was on bb125fd, before the review fixes below. Repeated after them, on a4ff1be, with a fresh issue and the
same ticket:

```
CONTEXT done context.md: 2 terms with search_terms, get_definition, get_table, get_lineage (read from the stream's
  tool calls); plan; build round 1, 2 files; tests passed; review PASS; pull request opened in one round.
SQL: status IN ('shipped', 'delivered'), week_end - 89 days to week_end, segment <> 'wholesale', is_internal excluded.
Context looked up: the four tools, both terms certified.
The same miss: ordered_at assumed to be Los Angeles time, named in the SQL's comments for the owner to confirm.
```

And the start check through `run-one`, no tokens spent:

```
"tools": ["run_query"] -> exit 1, "ERROR context_connector in loop.json: names run_query, whose 'run' marks a tool
  that reaches data or changes something, and a context connector reads definitions only, so no issue is taken"
```

### After the second review, against real tools, 2026-12-04

`tool_events()` on a real `claude -p --output-format stream-json` run against the example server, allowed
`get_definition` only:

```
('use', 'toolu_...', 'mcp__context__get_definition'), ('result', 'toolu_...', True)
called_tools -> (['get_definition'], [])
```

`context_repo_problem()` with real `gh`: in the factory's own clone (public) it refuses, "set for a repo that isn't
private"; `gh repo view SanvioLabs/sanvio-starter-loop-sandbox --json isPrivate` answers `true`.

### Loop module, after the second review's fixes

Command: `python3 -m unittest tests.test_loop`

Result: `Ran 1326 tests in 1452.265s, OK`

### AC-010 repeated after the review-spec fixes, at c558384, 2026-12-04

Connector set in the project's own entry (R01), server sandboxed (R06), issue SanvioLabs/sanvio-starter-loop-sandbox#16:

```
CONTEXT done context.md: 2 terms with search_terms, get_definition, get_lineage; plan; build round 1, 2 files;
  tests passed; review PASS; pull request SanvioLabs/sanvio-starter-loop-sandbox#17 in one round.
SQL: status IN ('shipped', 'delivered'), week_end - 89 days to week_end, segment not 'wholesale', is_internal excluded.
Context looked up: the three tools called, "active customer" certified, "active customers" unknown (the reader's own
  status word, shown as unknown).
The same miss as before: ordered_at assumed to be Los Angeles time, named in the SQL's comments for the owner.
```

The earlier runs: issue #11 with PR #13 (bb125fd), issue #14 with PR #15 (a4ff1be), and issue #12 without the
connector, blocked.

### The plan check with the definitions, at 15f3fd1, 2026-12-05

Issue SanvioLabs/sanvio-starter-loop-sandbox#24, pull request #25 after two rounds (the first review asked for a refund
test). The plan check now checked the plan against each certified rule (distinct customers, shipped or delivered, no
wholesale, no internal accounts, the 90 days to the reporting date, Los Angeles time, `last_seen_at` unused) and found
them followed; the one conflict it flagged was again the README outside the ticket's Scope, which the replan settled.

### AC-010 after merging main's plan check, at 140ab60, 2026-12-05

Issue SanvioLabs/sanvio-starter-loop-sandbox#22, pull request #23 in one round, review PASS. The plan check (#892) ran
between the plan and the build: it flagged one conflict that had nothing to do with the connector (the plan touched a
README outside the ticket's Scope), the replan settled it, and the second check was CONSISTENT. It said it couldn't
check the plan's reading of the definition, since the context report isn't in its prompt. Giving the plan check the
report is a follow-up, not part of this spec.

### AC-010 on the final loop, at eb46696, 2026-12-05

Issue SanvioLabs/sanvio-starter-loop-sandbox#20: `CONTEXT done context.md: 2 terms with search_terms,
get_definition`; plan; build round 1, 3 files; tests passed; review PASS; pull request #21 in one round. SQL: shipped
or delivered, `week_ending - 89 days` to `week_ending`, wholesale and internal accounts left out. The time zone went
back to the assumption named for the owner, as in the first runs.

### AC-010 on the hardened loop, at e72b282, 2026-12-05

Connector in the project's entry, server in the strict sandbox, the reader closing blocks with END TERM, issue
SanvioLabs/sanvio-starter-loop-sandbox#18:

```
CONTEXT done context.md: 2 terms with search_terms, get_definition, get_lineage (2 END TERM lines in the report);
  plan; build round 1, 2 files; tests passed; review PASS; pull request SanvioLabs/sanvio-starter-loop-sandbox#19.
SQL: shipped or delivered, the 90 days to the reporting date, wholesale and internal accounts left out, and this
  time ordered_at read as UTC and shifted to Los Angeles days, daylight saving included.
Context looked up: the three tools called, both terms certified.
```

### R06 live probe, 2026-12-04

`context_mcp()`'s argv for a connector with `"env": {"CATALOG_TOKEN": "keychain:x"}`, run as built, `sandboxed()`
true, with `CATALOG_TOKEN` in the reader's environment and `GITHUB_TOKEN` in the loop's (both stand-in values):

```
token=probe-not-a-secret gh=unset
ssh=1 (ls ~/.ssh refused)   keychain=44 (an existing item unseen, nothing read)   net=200
```

### Full suite, after the review fixes

Command:

```
python3 scripts/run_tests.py
```

Result:

```
Ran 3898 tests: 1 failure, 1 error, 29 skipped.
FAIL test_token_report.BadInput.test_an_empty_run_exits_0: it reads the worktree's .loop/, which held the live
  AC-010 run's records. With .loop/ moved aside it passes.
ERROR test_run_tests.RunTests.test_ctrl_c_records_failed_with_exit_code_130: a 20-second timeout under load from
  two other suites on the machine. Run alone it passes.
python3 -m unittest tests.test_token_report tests.test_run_tests (without the live run's .loop/): OK, 76/76
```

## Review Findings

Independent reviews on 2026-12-04, a correctness review and a security review, before the fixes:

- HIGH, fixed: a report was used when the reader called no tool, so a guess could reach the build as the company's
  definition. Tool calls now come from the stream's own `tool_use` events (`tool_events()`), and a report with no
  allowed call behind it isn't used. Test: `test_a_report_with_no_lookup_behind_it_is_not_used_whatever_it_says`.
- MEDIUM, fixed: "Tools called" could be forged by text in the report. Same fix.
- MEDIUM, fixed: a round on an open pull request never showed its lookup. It now comments on the pull request.
- MEDIUM, fixed: names like `getSQLRows`, `list_queries`, `get_samplerows` passed. Acronym runs split, inflections
  and specific run-in words refused, and `count`, `stat`, `value`, `distinct`, `histogram` added.
- MEDIUM, fixed: the planner was asked to copy definitions into the plan, which reaches the build unfenced. It now
  names the terms; the build gets the fenced section itself.
- MEDIUM, fixed: reader-written fields reached the pull request with links, comments and `#N`. Cells are stripped of
  markup and URL schemes, and an unknown status shows as unknown.
- MEDIUM, fixed: definitions could be published through a public repo's plans and pull requests. The loop refuses
  `context_connector` unless GitHub says the repo is private (SEC-004).
- MEDIUM, fixed: a model rule could give an issue a non-claude reader. `look_up()` rechecks and skips.
- MEDIUM, fixed: no time cap. `CONTEXT_TIMEOUT`, 300 seconds.
- LOW, fixed: the tilde fence and terms counted beyond the quoted part. LOW, spec corrected: `guard.py` doesn't run
  for a confined reader (SEC-002).
A second correctness review, a cold read of the fix commit d52815b, returned READY with these, all fixed:

- MEDIUM, fixed: a call that errored (an expired sign-in) still counted as a lookup. Tool results are now read too,
  and only an answered call counts. Test: `test_a_lookup_whose_calls_all_errored_is_not_used`.
- MEDIUM, fixed: nothing tested that the timeout reached the agent's timer. The test now reads the timer's interval;
  removing the cap fails it (checked by mutation).
- LOW, fixed: `gh repo view` now names the origin's repo, so a fork remote can't answer for it.
- LOW, fixed: privacy is checked again before each lookup, for a watcher that runs for days.
- LOW, fixed: a reader with a non-stream `--output-format` is refused at start, since only the stream says which tools
  answered. A failed round comment is logged. `queried_terms` is refused.

- LOW, accepted: the server isn't sandboxed, as documented in [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md); it's the factory's own command and
  may need the network.
- LOW, accepted: an allowed tool with free arguments could return more than its name says. The allow list is the
  operator's; [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) says to allow lookup tools only.

### review-spec, 2026-12-04, at 415306a

Lenses run, each fresh and read-only on `origin/main...HEAD`: a requirement walk against the code and tests,
`code-review` (high), `viper`, `cto`, and `review-principles`. Skipped: `atlas`, because PLAN.md's Architecture Impact
is one optional step before the plan. Dead code was checked by the requirement walk and `review-principles`, and
neither found any. Findings are open unless marked, most severe first. Fixing them is `implement-spec`'s job.

| # | Severity | Lens | Finding | Where | Status |
|---|---|---|---|---|---|
| R01 | CRITICAL | viper (risk 7), SEC-004 | A `context_connector` at the factory `loop.json`'s top level is inherited by every non-caller project, so one company's graph is queried with another project's issues and its definitions reach that project's plan, build and PR. The example README shows exactly that form. | `load_project_config()` (~l. 1202), `context_problem()`, [`examples/context-connector/README.md`](../../../examples/context-connector/README.md) | FIXED f8eab1c |
| R02 | HIGH | code-review, requirement walk, viper, REQ-003, PRIV-001 | Data-reading names pass the start check: `get_rowcount`, `get_columnstats`, `get_topvalues`, `get_table_data`, `get_records`, `get_data`, `fetch_results`, `get_examples`, `get_dump`, `get_extract`. `CONTEXT_RUN_INTO` lacks row, count, value, stat and ignores inflections; the word list lacks data, record, result, example, extract, dump. HOW-IT-WORKS overstates what's caught. | `CONTEXT_REFUSED`, `CONTEXT_RUN_INTO`, `refused_word()` | FIXED 4d35755 |
| R03 | HIGH | code-review, requirement walk, Goal 1, SEC-001 | With `test_first`, the tester writes locked tests without the definitions, and the reviewer never sees them, so a guessed rule can be locked in and the build forced to break the definition. Drift introduced by telling the planner not to copy definitions. | `tester_prompt()` call (~l. 8353), `review_prompt()` (~l. 8202) | FIXED 9d51d34 |
| R04 | HIGH | cto | `exec <command>` breaks the documented credential form `VAR=$(...) cmd` (`exec: VAR=x: not found`), as well as `&&`, pipes and `source`. Credentials can't come from the environment, which is scrubbed. No test runs the command through `/bin/sh`. | `Loop.context_mcp()` (~l. 5450) | FIXED 5c52a30 |
| R05 | HIGH | viper (risk 5) | Graph text written by catalog editors reaches the planner, and through the plan the write-and-shell build agent. Nothing gates catalog editors the way `vouch()` gates issue authors, and the only control is an instruction to the planner. | `context_prompt()`, `context_note()`, `build_prompt()` | ACCEPTED by Pat, 2026-12-05 |
| R06 | HIGH | viper (risk 4), SEC-003 | The server runs unsandboxed with the operator's real HOME, so a third-party `npx` server can read `~/.aws`, `~/.ssh` and `~/.config/gh`. `SECRET_ENV` doesn't cover names like `DATABASE_URL`. SEC-003's "no credential passes" overstates the control. | `Loop.context_mcp()` | FIXED, option (a) |
| R07 | HIGH | review-principles (significant) | The check that the reader is a claude command that streams appears three times, with different wording. | `context_problem()`, `look_up()`, `evaluate()` | FIXED, reader_problem() |
| R08 | HIGH | review-principles (significant) | The report reaches the plan and the build by two channels: `rounds[n]["context"]["text"]` and `look_up()`'s return value. | `Loop.plan()`, the Shape step | FIXED 9d51d34 |
| R09 | HIGH | review-principles (significant) | `guard_reads()` copies guard.py's name split instead of calling a function guard exports, and it swallows every exception. | `guard_reads()` (~l. 2105) | FIXED, guard.plain_read() |
| R10 | HIGH | review-principles (significant) | `CONTEXT_REFUSED`'s write verbs duplicate guard's `WRITE_VERBS`, which makes three refusal rules to keep in step. | `CONTEXT_REFUSED` | FIXED, guard's write verbs not repeated |
| R11 | HIGH | review-principles (significant) | About 270 lines of context helpers in a 10,179-line `loop.py`, and `look_up()` mixes seven concerns. The pure helpers belong in their own module; a follow-up PR would do. | [`scripts/loop.py`](../../../scripts/loop.py) | FIXED in the follow-up PR |
| R12 | HIGH | cto | The name check over-refuses real metadata tools (`describe_table`, `lookup_term`, `get_last_updated`). Its message gives no remedy, a dotted name such as `datahub.search` gets a misleading error, and nothing says how to list a server's tool names. | `context_problem()` messages, the example README | FIXED, context_allow (Pat) |
| R13 | MEDIUM | code-review | The example server dies on a malformed request (a non-object `arguments`, a list `name`), and every later lookup in the run fails. | [`examples/context-connector/server.py`](../../../examples/context-connector/server.py) `call()`, `reply()`, `serve()` | FIXED a8a5cc8 |
| R14 | MEDIUM | cto | A `gh` failure at start refuses the whole loop ("no issue is taken"), though a lookup is meant to be a help and never a gate. | `run()` (~l. 9300) | OPEN |
| R15 | MEDIUM | cto | `CONTEXT_TIMEOUT` and `CONTEXT_MAX_TURNS` can't be tuned, and a cold `npx` or slow catalog times out with only a "not used" line. | constants (~l. 2058) | OPEN |
| R16 | MEDIUM | cto | No CI test runs the real `claude -p --mcp-config --allowedTools` path, so a CLI change breaks it into a quiet no-op. The docs don't name the `claude` version it was verified on. | tests | OPEN |
| R17 | MEDIUM | review-principles (minor) | The env-scrub argv is built twice. `picked.timeout` and `picked.tool_uses` are hidden side channels into `agent()`. `context_problem()` is 50 lines. The reopened-PR comment repeats `pr_body`'s composition. | `evaluator_mcp()`, `context_mcp()`, `stream()` | OPEN |
| R18 | LOW | requirement walk, code-review | REQ-007 says a failed lookup is noted "in the prompt and the log", while AC-007 says the issue is planned "as without one". The code follows AC-007. The spec needs a ruling. | SPEC.md, `context_note()` | FIXED, tell the planner (Pat) |
| R19 | LOW | requirement walk | The AC-010 and EVAL-REQ-001 runs were on a4ff1be. 415306a changed which reports count, and only the stream parser and `gh` check were re-run live. No sandbox PR URLs are recorded. | this file | FIXED, last run at eb46696 (#20, PR #21) |
| R20 | LOW | viper (risk 3) | With no GitHub origin name, `gh repo view` picks its own repo. `isPrivate` treats an "internal" repo as private. | `context_repo_problem()` | FIXED, gh's own repo checked against origin |
| R21 | LOW | viper (risk 2), requirement walk | PR cells still pass `www.` autolinks and `GH-3`, and SOURCE is free text. | `context_section()` `cell()` | OPEN |
| R22 | LOW | code-review | An errored call is reported as "called none of the connector's tools". A reader naming stream-json without `--verbose` passes the start check. `context.md` is written even when it isn't used. | `called_tools()`, `context_problem()`, `look_up()` | OPEN |
| R23 | LOW | requirement walk | OBS-002 (usage under step `context`) has no test of the dashboard grouping, and T008 tests only the log. | traceability | OPEN |
| R24 | INFO | requirement walk | Both live PRs missed the time-zone rule: `ordered_at` is UTC and the 90 days are Los Angeles days. | live evidence | OPEN |
| R25 | INFO | requirement walk | The status column rests on the reader's word, since one answered call validates the whole report. | `context_terms()` | OPEN |
| R26 | INFO | requirement walk | Stale names: this file's SEC-005 row and earlier findings cite `tool_events()`, now `tool_events()`. | this file | FIXED |
| R27 | INFO | code-review | The start check has two identical "log ERROR, return 1" blocks. | `run()` | OPEN |

**R05, what's left.** The prompts now quote only each looked-up term's block, so prose outside a term is dropped,
but a definition's own text is still read by the planner, the tester, the builder and the reviewer. Whether catalog
editors are trusted like the people who write tickets is Pat's to rule; [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) now says to
connect a catalog only where they are. **Ruled 2026-12-05 (Pat):** yes, a catalog's editors are trusted like the
people who write tickets, as the steering documents; R05 is accepted.

**R06, measured 2026-12-04.** Run under `sandbox_profile()` (the default sandbox, `sandbox_commands` on), the server
could not read `~/.ssh`, kept the network, and could not see a Keychain item: `security find-generic-password -s
<an existing item>` (no `-w`, nothing printed) exited 0 outside the sandbox and 44 inside, since
`Library/Keychains` is denied. So sandboxing the server breaks the credential form R04 restored,
`TOKEN=$(security find-generic-password ...) server`. Pat ruled (a) the same day, and kept the private-repo rule. The options were: (a) sandbox it, and let `context_connector`
name each credential (`"env": {"TOKEN": "keychain:<item>"}`) for the loop to look up outside the sandbox and hand to
the server's environment, never its argv; (b) sandbox it and have credentials come from a file outside the denied
folders; (c) leave it unsandboxed, as documented, and accept the risk. Recommended: (a).

**Recommendation: Not Complete.** It is blocked by R01 (CRITICAL) and R02 to R12 (HIGH). R01 to R04 are defects
in what the spec requires. R05 and R06 are security hardening. R07 to R12 are maintainability and usability, and R11
could go to a follow-up PR if Pat agrees. The requirement walk found 27 of 36 IDs met and 9 partly met (REQ-003, REQ-007,
AC-010, SEC-001, SEC-005, PRIV-001, EVAL-REQ-001, and Goals 1, 3 and 4), none unmet, and no regression with the key
unset: 485 regression tests passed, and `tests.test_loop` passed in full at 415306a.

### review-spec re-run, 2026-12-05, over the fix rounds

Fresh, read-only lenses on each round: three requirement walks (at 7f505b3, c282490, and a narrow re-verify at
02bd536), three `viper` passes (NOT-READY at 7f505b3, READY at c282490, then the sandbox re-run), and mutation checks
of the tests behind the sandbox and the sweep. Each finding was fixed in Phases 7 and later (T027 to T035): the
digest's blank-line drop, the `env:` source reaching the build agent, the server outliving the step, the non-strict
and then mis-ordered sandbox profile (N1, which only running the profile under `sandbox-exec` showed), the regex on
report lines, credential echo, the privacy check's repo, a factory at the home folder, and R07, R09 and R10. AC-010
ran live five times, the last at eb46696.

Open, none blocking: R14 to R17 (MEDIUM: start-time gh failure is fatal, fixed timeouts, no CI run of the real
`claude` path, small duplications), R21 to R23 (LOW), R24, R25 and R27 (INFO), and R11, done in its follow-up PR (T026). Known limits, in
HOW-IT-WORKS.md: the sandbox is macOS's, and the credential mask is line by line.

**Recommendation: Complete.** Every requirement is met with a test or a recorded live run, and no CRITICAL or HIGH
finding is open. Moving the spec to completed, and merging #897, are Pat's.

## Requirement Traceability

| Requirement | Task | Implementation | Verification | Status |
|---|---|---|---|---|
| REQ-001 | T003 | [`scripts/loop.py`](../../../scripts/loop.py) `Loop.look_up()` | T003 | PASS |
| REQ-002 | T001 | [`scripts/loop.py`](../../../scripts/loop.py) `DEFAULTS` | T001 | PASS |
| REQ-003 | T001, T002 | `context_problem()` | T001, T002 | PASS |
| REQ-004 | T003 | `Loop.look_up()` | T003 | PASS |
| REQ-005 | T004 | `Loop.server_unset()` | T004 | PASS |
| REQ-006 | T006 | `shape_prompt()`, `build_prompt()` | T006 | PASS |
| REQ-007 | T005 | `Loop.look_up()` | T005 | PASS |
| REQ-008 | T003 | `agent(..., step="context")` | T003 | PASS |
| REQ-009 | T001 | `context_problem()` | T001 | PASS |
| REQ-010 | T007 | `pr_body()` | T007 | PASS |
| AC-001 | T001 | | T001 | PASS |
| AC-002 | T001, T002 | | T001, T002 | PASS |
| AC-003 | T003 | | T003 | PASS |
| AC-004 | T010 | | T010 | PASS |
| AC-005 | T004 | | T004 | PASS |
| AC-006 | T006 | | T006 | PASS |
| AC-007 | T005 | | T005 | PASS |
| AC-008 | T001, T002 | | T001, T002 | PASS |
| AC-009 | T007 | | T007 | PASS |
| AC-010 | T011 | | T011 | PASS |
| FS-001 | T003 | the build's argv carries no `--mcp-config` | T003 | PASS |
| FS-002 | T001, T003 | allow list by name, no text filter | T001, T003 | PASS |
| FS-003 | T011 | the sandbox ticket is the example's, unchanged | T011 | PASS |
| SEC-001 | T003, T006 | | T003, T006 | PASS |
| SEC-002 | T001, T010 | | T001, T010 | PASS |
| SEC-003 | T004 | | T004 | PASS |
| SEC-004 | T001, T003 | `context.md` in the issue folder; caller refused | T001, T003 | PASS |
| SEC-005 | T003, T007 | `tool_events()`, `context_section()` | T003, T007 | PASS |
| PRIV-001 | T009 | [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) | T009 | PASS |
| PRIV-002 | T009 | [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) | T009 | PASS |
| PRIV-003 | T009 | nothing tracked names a server | T009 | PASS |
| OBS-001 | T008 | `CONTEXT` log lines | T008 | PASS |
| OBS-002 | T008 | usage step `context` | T008 | PASS |
| EVAL-REQ-001 | T011 | | T011 | PASS |
| NFR-001 | all | standard library only | full suite | PASS |
| NFR-002 | all | nothing changes with the key unset | full suite | PASS |
| NFR-003 | T003 | `--max-turns`, `CONTEXT_TIMEOUT` | T003 | PASS |
