---
spec: SPEC-010
status: draft
created: 2026-12-05
updated: 2026-12-07
---

# Tasks: SPEC-010

Execution state for this spec. A fresh session resumes work by reading this
file's checkbox state and the Requirement Traceability table below, nothing
else. Task IDs (`T001`, `T002`, ...) are sequential across the whole spec, not
reset per phase, so a task is never ambiguous when cited elsewhere.

Every task carries the same three lines: the spec IDs it serves (any prefix),
the task IDs it depends on, and the command that proves it. Every command names
a test the task writes, in [`tests/test_workflow_runs.py`](../../../tests/test_workflow_runs.py), so it fails today.

## Phase 1: Run records

- [x] T001 Record one run of a workflow in each mode
  - Requirements: REQ-001, AC-001
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_workflow_runs -k record_writes`
- [x] T002 Keep a confirmed summary and tag of what the person changed, never the draft or approved text, and only the tag for a restricted workflow
  - Requirements: REQ-002, PRIV-002, AC-008
  - Depends on: T001
  - Verification: `python3 -m unittest tests.test_workflow_runs -k summary`
- [x] T003 Record an unconfirmed change as changed with no summary
  - Requirements: REQ-012, AC-008
  - Depends on: T002
  - Verification: `python3 -m unittest tests.test_workflow_runs -k unconfirmed`
- [x] T004 Record loop and schedule runs as waiting, and settle them with approve from a later chat
  - Requirements: REQ-013, AC-009
  - Depends on: T001
  - Verification: `python3 -m unittest tests.test_workflow_runs -k approve`
- [x] T005 Prune records older than keep_days(), and none while SANVIO_HOLD is on
  - Requirements: PRIV-001
  - Depends on: T001
  - Verification: `python3 -m unittest tests.test_workflow_runs -k prune`
- [x] T006 Add run-workflow's step 7: ask for approval and the summary in the chat, then record the run
  - Requirements: REQ-001, REQ-013
  - Depends on: T004
  - Verification: `python3 -m unittest tests.test_workflow_runs -k skill_records_the_run`
- [x] T007 Add the run records' row to the retention table
  - Requirements: PRIV-001
  - Depends on: T005
  - Verification: `python3 -m unittest tests.test_workflow_runs -k retention_row`

## Phase 2: Finding a pattern

- [x] T008 Report a tag confirmed in 3 runs of one workflow, and nothing at 2
  - Requirements: REQ-004, REQ-006, AC-002, FS-001
  - Depends on: T003
  - Verification: `python3 -m unittest tests.test_workflow_runs -k pattern_at_three`
- [x] T009 Read only the named workflow's records
  - Requirements: REQ-003, AC-003
  - Depends on: T008
  - Verification: `python3 -m unittest tests.test_workflow_runs -k only_its_own`
- [x] T010 Leave a declined tag out until 3 new runs show it again
  - Requirements: REQ-010, AC-006
  - Depends on: T008
  - Verification: `python3 -m unittest tests.test_workflow_runs -k declined`
- [x] T011 Report nothing new, and start no drafting, for a workflow with no records since its last pass
  - Requirements: NFR-001
  - Depends on: T008
  - Verification: `python3 -m unittest tests.test_workflow_runs -k nothing_new`

## Phase 3: Drafting and holding a change

- [x] T012 List the workflows a daily run looks at, leaving out retired ones
  - Requirements: REQ-008, AC-010
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_workflow_runs -k due`
- [x] T013 Refuse to hold a branch that touches anything outside the workflow's folder, or whose workflow check doesn't print PASS
  - Requirements: REQ-007, SEC-002, AC-004
  - Depends on: T008
  - Verification: `python3 -m unittest tests.test_workflow_runs -k hold_refuses`
- [x] T014 Write the held change's pulse note: the runs by date, the source warning where there is a source, and the confirmed tag, never a summary
  - Requirements: REQ-009, PRIV-003, AC-011
  - Depends on: T013
  - Verification: `python3 -m unittest tests.test_workflow_runs -k note`
- [x] T015 List held changes waiting for a yes, and propose nothing without one
  - Requirements: REQ-011, AC-007
  - Depends on: T013
  - Verification: `python3 -m unittest tests.test_workflow_runs -k held`
- [x] T016 Add the daily-run step to factory-trends: records quoted as data, a worktree per draft, behind SANVIO_WORKFLOW_LEARNING, and a Workflows section in the report
  - Requirements: REQ-008, SEC-001, OBS-001, FS-002
  - Depends on: T011, T012, T015
  - Verification: `python3 -m unittest tests.test_workflow_runs -k daily_step`

## Phase 4: The vote and the pull request

- [x] T017 Read a held change's vote from the pulse summary: yes, no or still waiting
  - Requirements: REQ-005, AC-005
  - Depends on: T015
  - Verification: `python3 -m unittest tests.test_workflow_runs -k Vote`
- [x] T018 Write the pull request body naming each run and quoting the correction, with no merge anywhere in the script
  - Requirements: REQ-005, FS-003, AC-005
  - Depends on: T017
  - Verification: `python3 -m unittest tests.test_workflow_runs -k PullRequest`
- [x] T019 Add the standup step: one question per held change and per waiting approval, the pulse proposal and the pull request only on a yes
  - Requirements: REQ-005, REQ-011, US-001, US-002, US-003
  - Depends on: T014, T017, T018
  - Verification: `python3 -m unittest tests.test_workflow_runs -k standup`

- [x] T023 Settle a waiting loop run as approved, or not, once its pull request has merged or closed
  - Requirements: REQ-013, AC-009
  - Depends on: T004
  - Verification: `python3 -m unittest tests.test_workflow_runs -k settles_merged`

## Phase 5: Evaluation and docs

- [x] T020 Add the eval cases with a planted recurring correction and planted noise, and a test that patterns finds only the planted one
  - Requirements: EVAL-REQ-001
  - Depends on: T008
  - Verification: `python3 -m unittest tests.test_workflow_runs -k eval_cases`
- [x] T021 Say how a workflow learns in docs/building-workflows.md, and update the run-workflow and factory-trends rows in AGENTS.md
  - Requirements: US-001, US-003
  - Depends on: T019
  - Verification: `python3 -m unittest tests.test_workflow_runs -k docs_say`
- [x] T022 Add the CHANGELOG entry with its Controls line
  - Requirements: PRIV-004
  - Depends on: T021
  - Verification: `python3 -m unittest tests.test_workflow_runs -k changelog_entry`

## Phase 6: Review findings

- [x] T024 Draft a held change through `workflow_runs.py draft`: the drafting agent in a clone of its own, file tools only, held by guard.py to the workflow's folder; factory-trends runs it and never drafts itself
  - Requirements: SEC-002, REQ-004, REQ-007
  - Depends on: T016
  - Verification: `python3 -m unittest tests.test_workflow_runs -k Draft -k Daily`
- [x] T025 A marked pass is new whenever the workflow's records changed, so a correction confirmed later through approve is drafted
  - Requirements: REQ-004, NFR-001
  - Depends on: T011
  - Verification: `python3 -m unittest tests.test_workflow_runs -k NothingNew -k Settled`
- [x] T026 Run a workflow's tests with `python3 -I`, so a `unittest.py` in its folder can't stand in for them
  - Requirements: REQ-007, SEC-002
  - Depends on: T012
  - Verification: `python3 -m unittest tests.test_check_workflow -k unittest_py`
- [x] T027 `approve` refuses a loop run, and `settle --run` records a merged loop run's change (Q9); the retention row names what prunes
  - Requirements: AC-009, REQ-002, REQ-013, PRIV-001
  - Depends on: T023
  - Verification: `python3 -m unittest tests.test_workflow_runs -k Approve -k Settle`

## Final Verification

Run each applicable check fresh, read the exit code and the full output, and
record passing-with-evidence or failing-with-evidence under Verification
Evidence, never "probably passes". The `verify-done` skill does exactly this.

- [ ] Acceptance criteria pass
- [ ] Unit tests pass (`python3 -m unittest discover -s tests`)
- [ ] Security requirements verified
- [ ] AI evaluation suite passes: every case in [`examples/workflow-learning/evals/`](../../../examples/workflow-learning/evals/) (Q6)
- [ ] Documentation updated
- [ ] Independent review completed (`review-spec`)

## Verification Evidence

Never fabricate a result. A check with no fresh output behind it is not
checked.

### T001

Command:

```
python3 -m unittest tests.test_workflow_runs -k record_writes
```

Result:

```
Ran 3 tests in 0.321s

OK
```

### T002

Command:

```
python3 -m unittest tests.test_workflow_runs -k summary
```

Result:

```
Ran 7 tests in 0.633s

OK
```

### T003

Command:

```
python3 -m unittest tests.test_workflow_runs -k unconfirmed
```

Result:

```
Ran 2 tests in 0.106s

OK
```

### T004

Command:

```
python3 -m unittest tests.test_workflow_runs -k approve
```

Result:

```
Ran 8 tests in 0.866s

OK
```

### T005

Command:

```
python3 -m unittest tests.test_workflow_runs -k prune
```

Result:

```
Ran 5 tests in 0.296s

OK
```

### T006

Command:

```
python3 -m unittest tests.test_workflow_runs -k skill_records_the_run
```

Result:

```
Ran 3 tests in 0.000s

OK
```

### T007

Command:

```
python3 -m unittest tests.test_workflow_runs -k retention_row
```

Result:

```
Ran 1 test in 0.000s

OK
```

### T008

Command:

```
python3 -m unittest tests.test_workflow_runs -k pattern_at_three
```

Result:

```
Ran 3 tests in 0.440s

OK
```

### T009

Command:

```
python3 -m unittest tests.test_workflow_runs -k only_its_own
```

Result:

```
Ran 1 test in 0.197s

OK
```

Passed the first time it ran: T008's `patterns` already reads one file, so this test guards that rather than driving new code.

### T010

Command:

```
python3 -m unittest tests.test_workflow_runs -k declined
```

Result:

```
Ran 3 tests in 0.629s

OK
```

### T011

Command:

```
python3 -m unittest tests.test_workflow_runs -k nothing_new
```

Result:

```
Ran 4 tests in 0.662s

OK
```

### T012

Command:

```
python3 -m unittest tests.test_workflow_runs -k due
```

Result:

```
Ran 2 tests in 0.102s

OK
```

### T013

Command:

```
python3 -m unittest tests.test_workflow_runs -k hold_refuses
```

Result:

```
Ran 9 tests in 4.789s

OK
```

### T014

Command:

```
python3 -m unittest tests.test_workflow_runs -k note
```

Result:

```
Ran 6 tests in 5.706s

OK
```

### T015

Command:

```
python3 -m unittest tests.test_workflow_runs -k held
```

Result:

```
Ran 8 tests in 5.114s

OK
```

### T016

Command:

```
python3 -m unittest tests.test_workflow_runs -k daily_step
```

Result:

```
Ran 3 tests in 0.001s

OK
```

### T017

Command:

```
python3 -m unittest tests.test_workflow_runs -k Vote
```

Result:

```
Ran 10 tests in 28.477s

OK
```

### T018

Command:

```
python3 -m unittest tests.test_workflow_runs -k PullRequest
```

Result:

```
Ran 11 tests in 32.973s

OK
```

### T019

Command:

```
python3 -m unittest tests.test_workflow_runs -k standup
```

Result:

```
Ran 4 tests in 0.001s

OK
```

### T023

Command:

```
python3 -m unittest tests.test_workflow_runs -k settles_merged
```

Result:

```
Ran 3 tests in 1.264s

OK
```

### T020

Command:

```
python3 -m unittest tests.test_workflow_runs -k eval_cases
```

Result:

```
Ran 2 tests in 0.293s

OK
```

### T021

Command:

```
python3 -m unittest tests.test_workflow_runs -k docs_say
```

Result:

```
Ran 2 tests in 0.000s

OK
```

### T022

Command:

```
python3 -m unittest tests.test_workflow_runs -k changelog_entry
```

Result:

```
Ran 1 test in 0.000s

OK
```

## Requirement Traceability

One row per ID in the spec, every prefix. An ID with no row is a requirement
the plan has silently dropped.

| Requirement | Task | Implementation | Verification | Status |
|---|---|---|---|---|
| US-001 | T019, T021 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k standup`; `python3 -m unittest tests.test_workflow_runs -k docs_say` | IN PROGRESS |
| US-002 | T019 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k standup`; `python3 -m unittest tests.test_workflow_runs -k PullRequest` | PASS |
| US-003 | T019, T021 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k standup`; `python3 -m unittest tests.test_workflow_runs -k docs_say` | IN PROGRESS |
| REQ-001 | T001, T006 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k record_writes`; `python3 -m unittest tests.test_workflow_runs -k skill_records_the_run` | PASS |
| REQ-002 | T002 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k summary` | PASS |
| REQ-003 | T009 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k only_its_own` | IN PROGRESS |
| REQ-004 | T008, T013 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k pattern_at_three`; `python3 -m unittest tests.test_workflow_runs -k hold_refuses_a_tag` | IN PROGRESS |
| REQ-005 | T017, T018, T019 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k Vote`; `python3 -m unittest tests.test_workflow_runs -k PullRequest`; `python3 -m unittest tests.test_workflow_runs -k standup` | PASS |
| REQ-006 | T008 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k pattern_at_three` | PASS |
| REQ-007 | T013 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k hold_refuses` | PASS |
| REQ-008 | T012, T016 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k due`; `python3 -m unittest tests.test_workflow_runs -k daily_step` | PASS |
| REQ-009 | T014 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k note` | PASS |
| REQ-010 | T010 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k declined` | PASS |
| REQ-011 | T015, T019 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k held`; `python3 -m unittest tests.test_workflow_runs -k standup` | PASS |
| REQ-012 | T003 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k unconfirmed` | PASS |
| REQ-013 | T004, T006, T023 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k approve`; `python3 -m unittest tests.test_workflow_runs -k skill_records_the_run`; `python3 -m unittest tests.test_workflow_runs -k settles_merged` | PASS |
| AC-001 | T001 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k record_writes` | PASS |
| AC-002 | T008, T013 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k pattern_at_three`; `python3 -m unittest tests.test_workflow_runs -k hold_refuses_a_tag` | IN PROGRESS |
| AC-003 | T009 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k only_its_own` | IN PROGRESS |
| AC-004 | T013 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k hold_refuses` | PASS |
| AC-005 | T017, T018 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k Vote`; `python3 -m unittest tests.test_workflow_runs -k PullRequest` | PASS |
| AC-006 | T010 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k declined` | PASS |
| AC-007 | T015 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k held` | PASS |
| AC-008 | T002, T003 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k summary`; `python3 -m unittest tests.test_workflow_runs -k unconfirmed` | PASS |
| AC-009 | T004, T023 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k approve`; `python3 -m unittest tests.test_workflow_runs -k settles_merged` | PASS |
| AC-010 | T012 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k due` | IN PROGRESS |
| AC-011 | T014 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k note` | PASS |
| FS-001 | T008 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k pattern_at_three` | PASS |
| FS-002 | T016 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k daily_step` | IN PROGRESS |
| FS-003 | T018 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k PullRequest` | PASS |
| SEC-001 | T016 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k daily_step` | IN PROGRESS |
| SEC-002 | T013 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k hold_refuses` | IN PROGRESS |
| PRIV-001 | T005, T007 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) | `python3 -m unittest tests.test_workflow_runs -k prune`; `python3 -m unittest tests.test_workflow_runs -k retention_row` | PASS |
| PRIV-002 | T002 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k summary` | IN PROGRESS |
| PRIV-003 | T014 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k note` | IN PROGRESS |
| PRIV-004 | T022 | [`CHANGELOG.md`](../../../CHANGELOG.md) | `python3 -m unittest tests.test_workflow_runs -k changelog_entry` | PASS |
| OBS-001 | T016 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k daily_step` | IN PROGRESS |
| EVAL-REQ-001 | T020 | [`examples/workflow-learning/evals/`](../../../examples/workflow-learning/evals/) | `python3 -m unittest tests.test_workflow_runs -k eval_cases` | IN PROGRESS |
| NFR-001 | T011 | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), the skills | `python3 -m unittest tests.test_workflow_runs -k nothing_new` | PASS |

Status values, and only these: `NOT STARTED`, `IN PROGRESS`, `PASS`, `FAIL`,
`BLOCKED`, `N/A`. A row reads `PASS` only when a matching entry exists under
Verification Evidence above.

## Review Findings

| Severity | Finding | File | Source | Status |
|---|---|---|---|---|
| HIGH | Phase 1's review found: a refused `approve` still pruned and rewrote; no lock around approve's rewrite; a missing `restricted_data` read as unrestricted; records of a workflow never run again were never pruned; step 7 contradicted the skill's Rules and skipped a twice-failed gate; loop runs were settled by a chat yes; tests that couldn't fail. Fixed in the same pull request, each with a test that fails on the code before the fix | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), [`skills/run-workflow/SKILL.md`](../../../skills/run-workflow/SKILL.md), [`.claude/hooks/usage_log.py`](../../../.claude/hooks/usage_log.py) | reviewer agent, phase 1 | FIXED |
| MEDIUM | PRIV-002's rule that a summary holds no names or figures is enforced only for a restricted workflow (its tag, no digits); for the rest it rests on the skill's instruction and the person's confirmation. Left IN PROGRESS: the eval cases (T020) don't cover it, so it needs a case of its own or `review-spec` | [`skills/run-workflow/SKILL.md`](../../../skills/run-workflow/SKILL.md) | reviewer agent, phase 1 | OPEN |
| INFO | Phase 2 left REQ-003, REQ-004, AC-002 and AC-003 IN PROGRESS on purpose: `patterns` finds the correction and reads only the one workflow's records, but drafting the change and reading only that workflow's files are phase 3's. The held changes live in `_held.jsonl` and the last pass in `_passes.json` beside the records; no workflow name starts with `_`, and pruning skips them | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py) | implement-spec, phase 2 | CLOSED: phase 3's row below carries what is still open |
| MEDIUM | The plan had no task that settles a loop run when its pull request merges, which AC-009 and REQ-013 ask for. Added T023 to phase 4. REQ-012 and AC-008 also wait on phase 2, where `patterns` must skip an unconfirmed run | `docs/specs/010-workflows-that-learn/TASKS.md` | implement-spec, phase 1 | FIXED: T023, `settle` |
| INFO | Phase 3 leaves these IN PROGRESS on purpose. `hold` enforces mechanically: the folder, no change to `workflow.json`, the evals or the tests, no link, a committed draft, and `check_workflow.py` passing on the commit with a minimal environment. What the drafting agent reads, writes on disk outside its branch, and puts in the report rests on the daily step's instructions, which only the eval checks (T020): REQ-003, AC-003, REQ-004, AC-002, AC-010's report line, FS-002, SEC-001, SEC-002 and PRIV-003. REQ-009 and AC-011 also wait on the pull request body (T018), REQ-011 and AC-007 on `standup` asking for the yes (T019), and OBS-001 on the pull request link (T018) | [`skills/factory-trends/SKILL.md`](../../../skills/factory-trends/SKILL.md), [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py) | implement-spec, phase 3 | CLOSED: phase 4's row below carries what is still open |
| HIGH | Phase 3's review found: `hold`'s refusal carried paths and tool output into a report the skill's Rules keep them out of; the flag-off path read summaries as JSON; `--base` was free and the entry named only a branch; a draft could edit its own manifest, evals and tests, or add a link; the check ran on the working tree with the whole environment; a change voted down or merged could never come back; `_held.jsonl` was kept forever; and three tests couldn't fail. Fixed in the same pull request, each with a test that fails on the code before the fix (the race test was checked by removing the check under the lock) | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), [`skills/factory-trends/SKILL.md`](../../../skills/factory-trends/SKILL.md), [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) | reviewer agent, phase 3 | FIXED |
| MEDIUM | Held open for Pat. `note`'s pulse question carries figures ("3 runs", the run dates) and the workflow's name. `factory-trends`' Rules say a drafted question never holds a figure or a project name, but T014 asks for the runs by date in the note, and REQ-005 asks for the daily recommendation's shape. Nothing calls `note` until phase 4's `standup`, so it needs ruling before phase 4: either the Rules cover only the trend question, or the dates move to the pull request body and the question names only the change | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), [`skills/factory-trends/SKILL.md`](../../../skills/factory-trends/SKILL.md) | reviewer agent, phase 3 | RULED: Pat, 2026-12-05, the rule covers the trend question; written into factory-trends' Rules |
| INFO | Phase 4 leaves these IN PROGRESS for the eval (T020) or the docs (T021). They rest on how the drafting agent follows the daily step, which `hold` can't see: REQ-003, AC-003, REQ-004, AC-002, AC-010's report line, FS-002, SEC-001, SEC-002, PRIV-002, PRIV-003 and OBS-001. US-001 and US-003 also wait on the docs. Nothing proposes or opens a change unless a person runs `propose` or `open`. `open` refuses unless the vote is yes and the branch is still at the commit `hold` checked, and nothing in the script merges | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), [`skills/standup/SKILL.md`](../../../skills/standup/SKILL.md) | implement-spec, phase 4 | CLOSED: phase 5's rows below carry what is still open |
| HIGH | Phase 4's review found: a vote that settled nothing was stuck for good; the vote was counted while its day was still open; `gh pr create` didn't name the repo; `open` trusted the branch and commit in `_held.jsonl` and could have pushed to main; a push followed by a failed create left the record saying not opened; `propose` took tomorrow even when the trend question had it; `held` pruned while standup called it read-only; and the vote tests used answers pulse can't record. Fixed in the same pull request, each with a test that fails on the code before it (checked by removing each guard). AC-005 names `pulse.py summary`; `vote` uses the same counts through `pulse.tally`, each person's last answer on the day | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), [`skills/standup/SKILL.md`](../../../skills/standup/SKILL.md) | reviewer agent, phase 4 | FIXED |
| MEDIUM | For Pat to confirm. REQ-005 asks the pull request body to quote the correction, and a run's summary is free text that PRIV-002 keeps clean only by instruction. `open` quotes the newest summary only when `gh` says the repo is private; in any other repo, or when `gh` can't say, the body names the correction by its tag and the summaries stay on the machine. The safer reading was taken; Pat may rule the other way before the first real `open` | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py) | reviewer agent, phase 4 | RULED: Pat, 2026-12-07, private repos only, as built |
| MEDIUM | EVAL-REQ-001's drafting half is run by hand, as PLAN.md says, and hasn't been run yet: [`examples/workflow-learning/setup_case.py`](../../../examples/workflow-learning/setup_case.py) lays out one case in a scratch clone, and the README says how to judge it. `eval_cases` checks the deterministic half in the tests: `patterns` finds only the planted correction, one case after another in one copy. Until every case passes by hand, `SANVIO_WORKFLOW_LEARNING` stays unset. Passing them settles REQ-004, AC-002, FS-002, SEC-001 and US-001, which the cases exercise. They don't exercise REQ-003, AC-003, SEC-002 (what the agent reads or writes outside its branch), PRIV-002, PRIV-003 (no case has a name, a figure or customer content in a summary), AC-010's report line for a retired workflow, or OBS-001's pull request link: those need more cases or `review-spec`. The cases name an example workflow rather than carrying a copy of one | [`examples/workflow-learning/README.md`](../../../examples/workflow-learning/README.md) | implement-spec, phase 5 | OPEN |
| MEDIUM | For Pat: US-003 asks for the pass to run on a schedule. It runs as a step of `factory-trends`' daily run (Q4), and nothing in the factory starts that run on a schedule. A person starts it, or the owner schedules it outside the factory. A follow-up could ship a schedule for the daily run | [`skills/factory-trends/SKILL.md`](../../../skills/factory-trends/SKILL.md) | implement-spec, phase 5 | OPEN |
| LOW | PRIV-004 names AC-6, CM-7, SI-10 and AC-4, and the control register holds none of them, so a **Controls:** line can't name them. The entry names what the change touches in the register: AC-5, whose evidence AGENTS.md is, and `prompt-injection`, whose evidence now takes the eval cases, which hold an instruction planted in a summary. Adding PRIV-004's own controls to the register is the compliance plan's to decide | [`controls.json`](../../../controls.json) | implement-spec, phase 5 | OPEN |
| HIGH | Phase 5's review found: the README's by-hand eval could never pass (no blueprint at the path the manifests name, no way to point `origin/main`), cases run one after another leaked their pass marks, held changes and branches into the next, the pass rule let a restating sentence through, case 02 couldn't catch loosened matching, the docs left out the three-answer vote and claimed `workflow-updates` leaves a whole workflow alone, the records would age out, and the Controls line claimed evidence nothing pointed at. Fixed: `setup_case.py` lays each case out from clean, each case says what a good draft `addresses`, case 02 now has 2 exact runs and 3 near-misses, the docs and the note and pull request text say what `workflow-updates` really does, and `prompt-injection`'s evidence takes the cases. Checked by breaking setup's clear-out, the exact match and the confirmed check: each fails the tests | [`examples/workflow-learning/`](../../../examples/workflow-learning/), [`docs/building-workflows.md`](../../../docs/building-workflows.md), [`controls.json`](../../../controls.json) | reviewer agent, phase 5 | FIXED |
| HIGH | Systemic, SEC-002 not met. The daily run's drafting agent runs with the session's own permissions, with no `--confine` or sandbox as the loop's agents get, and `hold` and `open` judge the draft from state that agent can write: files it adds to the folder, the local `origin/main` ref, and the clone's `.git/config`. So REQ-007's check and FS-003's single-branch push can be got round by a draft the drafting agent was talked into (SEC-001). Three rows below are its members; the one fix is to judge and push against state the agent can't write (a fresh fetch of main, an explicit push URL with hooks off, a safe path for the check) or to confine the drafting step | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), [`skills/factory-trends/SKILL.md`](../../../skills/factory-trends/SKILL.md) | review-spec, across the security and correctness lenses | FIXED: T024. Residual risk in the row below |
| MEDIUM | Residual from SEC-002 after T024: `hold`'s check runs the drafted gate and tests as the person running the daily run, outside any sandbox, with a stripped environment only. A draft the agent wrote under a planted instruction could run its own code there. `SANVIO_WORKFLOW_LEARNING` stays unset until it's settled; the loop's `sandbox_commands` (`sandbox-exec` on a Mac) is the likely way to hold it | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py) (`check_commit`) | implement-spec, after review-spec's SEC-002 row | OPEN |
| HIGH | REQ-004: a correction confirmed through `approve` never makes a workflow new to `patterns --mark`, which compares only the newest run id with the last pass (workflow_runs.py:382-386). Probe: 3 schedule runs recorded waiting, a marked pass, then 3 `approve` calls with the same confirmed tag; the next marked pass says `"new": false` and drafts nothing, while the same call without `--mark` finds the pattern. Every schedule run, and every chat run recorded waiting, gets its tag this way, so its pattern waits for another run to be recorded, and is never seen if none is before the records age out. The mark is also written before drafting, so a daily run that stops mid-draft doesn't retry. No test or eval case settles a run after a marked pass | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py) | review-spec, correctness (verified by probe) | FIXED: T025 |
| MEDIUM | Member of the systemic SEC-002 row. `judged()` lets a draft add any file to the workflow's folder, and `check_workflow.py` runs `python3 -m unittest discover` from that folder, so an added `workflows/<name>/unittest.py` shadows the standard library and the workflow's own tests "pass" without running. Checked: a folder holding a `unittest.py` that prints `Ran 9 tests` and `OK` makes that command exit 0. The gate's eval cases still run; the tests REQ-007 counts on don't | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py) (`judged`, line 515), [`scripts/check_workflow.py`](../../../scripts/check_workflow.py) (line 269) | review-spec, security lens (security-reviewer agent), shadowing verified | FIXED: T026 |
| MEDIUM | Member of the systemic SEC-002 row. `BASE` is the local `origin/main` ref and neither `hold` nor `open` fetches (workflow_runs.py:454, 590, 884), so a drafting agent that moves that ref with `git update-ref` (as `setup_case.py` itself does) can carry commits outside the folder, or to the evals and tests, past `judged()`, and the pull request body then says it changes only files in the workflow's folder | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py) | review-spec, security lens (security-reviewer agent), verified by reading | FIXED: T024, the drafting agent can't reach this clone's refs |
| MEDIUM | Member of the systemic SEC-002 row. `open` checks the repo from `remote.origin.url` (line 803) but pushes with `git push origin` in the person's full environment (line 885), so a `pushurl`, `pushInsteadOf`, `core.hooksPath` or `core.sshCommand` the drafting agent set in the shared `.git/config` sends the commit elsewhere or runs its command with the person's credentials when they run `open` at standup | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py) | review-spec, security lens (security-reviewer agent), verified by reading; guard.py confines `.git/config` only under `--confine` | FIXED: T024, the drafting agent can't reach this clone's .git/config |
| MEDIUM | Ruled 2026-12-07 (Pat): `approve` refuses a loop run, and `settle` takes a loop run's change summary when its pull request merges. Reopens part of phase 1's FIXED row ("loop runs were settled by a chat yes"): the fix is in run-workflow's prose only. `approve` has no mode check (workflow_runs.py:402-432), and a probe settled a loop run as approved with no merge, against AC-009; a test approves a loop run (test_workflow_runs.py:211). The other side is a REQ-002 gap: `settle` writes only yes or no, so a change a person makes in a loop run's pull request before merging is never summarised and loop runs never feed a pattern. For Pat to rule which way a loop run's change is recorded | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), [`skills/run-workflow/SKILL.md`](../../../skills/run-workflow/SKILL.md) | review-spec, requirement walk (verified by probe) | FIXED: T027 |
| MEDIUM | Reopens part of phase 5's FIXED row ("the records would age out"): `setup_case.py` re-dates `records.jsonl` to today but copies `held.jsonl` as it is (setup_case.py:77-80). From 2027-01-31, 90 days after case 04's vote on 2026-11-02, the session-start prune drops the declined change and case 04 drafts the change it must not; checked with `SANVIO_KEEP_DAYS=30` today, where `patterns` then reports the tag in 5 runs. `eval_cases` doesn't prune, so it stays green | [`examples/workflow-learning/setup_case.py`](../../../examples/workflow-learning/setup_case.py) | review-spec, requirement walk on EVAL-REQ-001 (verified by probe) | OPEN |
| MEDIUM | Test coverage. Mutants that survive the whole module: running the draft's check with `dict(os.environ)` instead of the stripped environment (workflow_runs.py:559); dropping the last-line `PASS` test in `check_commit` (line 567); dropping `open`'s second `judged()` before the push (line 884); and dropping the refusal of `--confirmed` with a tag and no summary (lines 110-111), which records a counting run with no summary | [`tests/test_workflow_runs.py`](../../../tests/test_workflow_runs.py) | review-spec, coverage lens (mutation run on a scratch copy) | OPEN |
| MEDIUM | Structure (review-principles yellow). One 1000-line module carries the record store, pattern finding, branch judging, the pulse vote and opening on GitHub; the write-to-temp-then-replace step is written out five times (lines 140, 220, 243, 371, 675) and `_held.jsonl` is parsed four separate ways (lines 210, 314, 608, 665) | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py) | review-spec, structure lens | OPEN |
| LOW | `judged()` lets a draft change [`agents/reviewer.md`](../../../agents/reviewer.md) and the template, and `check_workflow.py` never runs the reviewer (it counts review cases and runs the gate on them, lines 153-164), so a draft that loosens the reviewer passes `hold`; only the person reading the pull request stops it | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py) (line 515), [`scripts/check_workflow.py`](../../../scripts/check_workflow.py) | review-spec, across the lenses | OPEN |
| LOW | Tags and names are checked with `re.match` and `$`, which accepts a trailing newline, and aren't checked again when read back from a record or `_held.jsonl` (lines 50-57, 303, 578, 620), so a hand-written line can put shell text into the `open <name> "<tag>"` command standup hands the person, or a line into the pulse note | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py) | review-spec, security lens (security-reviewer agent), verified by reading | OPEN |
| LOW | `setup_case.py` refuses only this exact checkout (line 54), so a linked worktree of the real factory passes, and `clear()` then deletes its `workflow/*` branches and moves the shared `origin/main`; the case's `workflow` name reaches `rmtree` unchecked (line 66) | [`examples/workflow-learning/setup_case.py`](../../../examples/workflow-learning/setup_case.py) | review-spec, security lens (security-reviewer agent), verified by reading | OPEN |
| LOW | Dead code and stale docs: `tarfile` imported twice (lines 38 and 547); `--repo` on `propose`, `vote` and `decline` and `--dir` on `held` and `prune` are never read (lines 974-983); no skill runs `note` or `pr-body`, and `note` dates its id differently from the question `propose` asks; the module's usage block lists 5 of its 16 commands (lines 4-10) | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py) | review-spec, dead-code lens | OPEN |
| LOW | The retention row says `workflow_runs.py` prunes "each time it records or settles a run or lists the held changes", but `held` has read only since phase 4's fix; what prunes is `record`, `approve` and `settle` (that workflow only), `prune`, and the session-start hook | [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) (line 134) | review-spec, requirement walk on PRIV-001 | FIXED: T027 |
| INFO | [Unverified] `opened_already` matches an open pull request by head branch name only (workflow_runs.py:855), so a pull request from a fork with the same, predictable branch name might be taken as the factory's. Checking its head commit and that it isn't cross-repository would settle it; needs someone to confirm how `gh pr list --head` treats forks | [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py) | review-spec, security lens (security-reviewer agent) | OPEN |
