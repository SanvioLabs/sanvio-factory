---
spec: SPEC-010
status: draft
created: 2026-12-05
updated: 2026-12-05
---

# Implementation Plan: SPEC-010

## Specification

Link: [`./SPEC.md`](SPEC.md). Its status when this plan was written: `ready` as of
2026-12-05, at commit c65ba8d. If the spec changes after this plan is written,
this line is how a later reader knows the plan may be stale.

## Repository Analysis

| Inspected | What it showed |
|---|---|
| [`skills/run-workflow/SKILL.md`](../../../skills/run-workflow/SKILL.md) | Six steps: `workflows.py show`, draft into `output`, run the gate, one round of fixes, the reviewer, stop at the approval lines. Nothing records a run. `--as loop`'s approval is the pull request's merge; `--as schedule`'s draft waits in `output` |
| [`scripts/workflows.py`](../../../scripts/workflows.py) | `list` and `show` only, and its docstring says neither writes a file. `refusal()` refuses a `retired` workflow; `source_problem()` reads a manifest's `source` |
| [`scripts/check_workflow.py`](../../../scripts/check_workflow.py) | `python3 scripts/check_workflow.py workflows/<name>` runs the gate on every eval case, sample output and the template, and the workflow's own tests; prints `PASS` or one problem a line. The check REQ-007 needs already exists |
| [`examples/workflows/supplier-terms/`](../../../examples/workflows/supplier-terms/), [`examples/workflows/event-contacts/`](../../../examples/workflows/event-contacts/) | The two example workflows: `workflow.json`, [`gates/`](../../../gates/), `evals/`, `sample/`, [`tests/`](../../../tests/). supplier-terms has a `source`; both have `restricted_data: none` |
| [`scripts/pulse.py`](../../../scripts/pulse.py) (`run_propose`, `run_summary`, `print_summary_entry`) | `propose --file F --date D` appends one question to the shared bank, refusing a date not after today and an id already there. `summary` prints each day's counts per option, or `Fewer than three answered.` under `MIN_TO_SHOW` |
| [`skills/factory-trends/SKILL.md`](../../../skills/factory-trends/SKILL.md) (*Daily run*) | Seven steps: check the report is ignored, `dashboard_data.py`, at most three trends, one recommendation, draft the question, propose only on the person's yes, write `reports/trends/<today>.md` ending `Proposed: ...` |
| [`skills/standup/SKILL.md`](../../../skills/standup/SKILL.md) | Gathers GitHub and loop items, asks one multiple-choice question each, keeps answers in `reports/standup/answers.jsonl` (three fields only) |
| [`scripts/names.py`](../../../scripts/names.py) (`KEEP_DAYS`, `keep_days()`, `held()`) | The 90 days and `SANVIO_HOLD` that the usage log and the loop's folders use. [`.claude/hooks/usage_log.py`](../../../.claude/hooks/usage_log.py) `prune()` rewrites a log in one step without old entries and removes nothing under the hold |
| [`.gitignore`](../../../.gitignore) | `local-data/` and `reports/<kind>/*` are ignored |
| [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) (*How long local records are kept*) | The retention table PRIV-001 needs a row in |
| [`scripts/eval_agents.py`](../../../scripts/eval_agents.py) and [`examples/ci/evals/`](../../../examples/ci/evals/) | Golden cases are folders with a `case.json` and a work file; it runs an agent or a skill on each and grades the reply. It starts real sessions and isn't part of the gate |
| [`tests/test_workflows_script.py`](../../../tests/test_workflows_script.py), [`tests/test_pulse.py`](../../../tests/test_pulse.py) | Script tests run the script as a subprocess from the root on the examples, with `PYTHONDONTWRITEBYTECODE=1`. `python3 -m unittest tests.test_workflows_script tests.test_pulse` passes today |

## Existing Patterns

- **A local record with a script beside it.** The usage log ([`.claude/hooks/usage_log.py`](../../../.claude/hooks/usage_log.py)) and `reports/standup/answers.jsonl` are JSON lines on the machine, gitignored, read and pruned by a standard-library script. The run records follow that shape.
- **Retention.** `names.keep_days()` and `names.held()`, as `usage_log.prune()` uses them. No new retention code.
- **A script decides, the skill follows.** `workflows.py show` decides whether a workflow may run and `run-workflow` obeys it; `pulse.py propose` writes the bank and `factory-trends` calls it. Pattern finding, held changes and the vote reading are deterministic, so they go in a script with tests, and the skills call it.
- **A new script, not `workflows.py`.** `workflows.py` promises to write nothing, and `run-workflow` runs it as a check. Recording runs is a different job, so it gets [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py) rather than a write command in a read-only script.
- **No new dependency.** Standard library only, as every script here.

## Architecture Impact

Three new flows, all local:

1. `run-workflow` ends each run with `workflow_runs.py record`, and asks the person for approval and a confirmed summary in the chat (REQ-013).
2. `factory-trends`' daily run gains a step: for each workflow not `retired`, `workflow_runs.py patterns <name>`. Where it reports a pattern, the agent drafts a change on a local branch in a worktree, `check_workflow.py` must print `PASS`, and `workflow_runs.py hold` records it as waiting.
3. `standup` lists what `workflow_runs.py held` reports and asks for each yes: first to propose it to the pulse, then, once the vote is in, to open its pull request.

**Same correction.** The record holds a short summary and a `tag`, a few words naming the kind of correction. When the agent writes a summary it reuses a tag from that workflow's earlier records where it's the same correction, and the person confirms both. `patterns` counts confirmed runs per tag, exact match only. That is how FS-001's loose matching is ruled out: a person, not the matcher, decides two corrections are the same.

**The vote.** A held change's pulse question has the id `workflow-<name>-<tag-slug>` and three options, `Yes`, `Not yet` and `No`, as the daily recommendation's. `workflow_runs.py vote <name> <tag>` reads `pulse.py summary` for that question: `Yes` with the most answers is a yes, `No` with the most is a no, anything else (a tie, `Not yet`, fewer than three answered) is still waiting.

## Files Expected to Change

| File | Change |
|---|---|
| [`skills/run-workflow/SKILL.md`](../../../skills/run-workflow/SKILL.md) | A step 7: ask for approval and a confirmed summary in the chat, then `workflow_runs.py record`; for `loop` and `schedule`, record it as waiting |
| [`skills/factory-trends/SKILL.md`](../../../skills/factory-trends/SKILL.md) | A daily-run step for the pass, and one line per workflow in the report |
| [`skills/standup/SKILL.md`](../../../skills/standup/SKILL.md) | Gather held changes and waiting approvals; one question each |
| [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) | A retention row for the run records |
| [`docs/building-workflows.md`](../../building-workflows.md) | *Running a workflow* says what a run records and how a workflow learns |
| [`AGENTS.md`](../../../AGENTS.md) | The run-workflow and factory-trends rows say what they now do |
| [`CHANGELOG.md`](../../../CHANGELOG.md) | One entry |

## New Files Expected

| File | Purpose |
|---|---|
| [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py) | `record`, `approve`, `patterns`, `hold`, `held`, `vote`, `prune` |
| [`tests/test_workflow_runs.py`](../../../tests/test_workflow_runs.py) | Its tests |
| [`examples/workflow-learning/evals/`](../../../examples/workflow-learning/evals/) | EVAL-REQ-001's cases |

## Data Model Changes

None identified: the spec has no `DATA-` requirements. The record, one JSON line per run in `local-data/workflow-runs/<name>.jsonl`:

`{"v": 1, "run": "<name>-<started>", "date": "YYYY-MM-DD", "mode": "chat|loop|schedule", "gate": "pass|fail", "findings": {"<kind>": <count>}, "approved": "yes|no|waiting", "changed": true|false, "summary": "<text>"|null, "tag": "<text>"|null, "confirmed": true|false, "pr": "<url>"|null}`

Held changes in `local-data/workflow-runs/_held.jsonl`: `{"workflow", "tag", "branch", "runs": [...], "dates": [...], "state": "propose|voting|open|declined|opened", "since", "voted": "YYYY-MM-DD"|null}`.

## API and Interface Changes

[`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py), standard library, Python 3.9+, each command exiting 1 with one line on stderr when it refuses:

- `record <name> --mode M --gate pass|fail [--finding KIND ...] --approved yes|no|waiting [--changed --summary TEXT --tag TEXT --confirmed] [--pr URL]`
- `approve <name> <run> --approved yes|no [--summary TEXT --tag TEXT --confirmed]`, for a later chat
- `patterns <name> [--json]`: tags in 3 or more confirmed runs, minus any declined and not seen 3 more times since
- `hold <name> <tag> --branch B` / `held [--json]` / `vote <name> <tag>`
- `prune`, run by `record` and `held` each time

## Infrastructure Changes

None identified: the spec has no `INFRA-` requirements.

## Security Considerations

- **SEC-001** Records are material. The factory-trends step quotes a record's summary to the drafting agent inside a fenced block marked as data, as `run-workflow` step 2 already treats inputs, and the step says an instruction inside one is reported, not followed.
- **SEC-002** The drafting agent works in a worktree on `workflow/<name>-<tag-slug>`, writes only inside `workflows/<name>/`, and never pushes; the push and `gh pr create` happen only from `standup` on the person's yes. A test checks `hold` refuses a branch whose diff from main touches anything outside the workflow's folder.
- **PRIV-001** `local-data/` is gitignored; `prune` drops entries older than `names.keep_days()` and removes nothing while `names.held()`. A row in [`steering/data-and-tools.md`](../../../steering/data-and-tools.md).
- **PRIV-002** `record` refuses a summary over 200 characters, and the skill says what a summary may hold. For a workflow whose `restricted_data` isn't `none`, `record` refuses `--summary` unless `--tag` is given and the summary equals the tag, so only the kind is kept.
- **PRIV-003** The drafting step is told to describe the correction, never quote a record's text or an input into a tracked file; a test plants a marker in a summary and checks the pulse note `hold` writes doesn't carry it.
- **PRIV-004** The compliance kinds are carried in the CHANGELOG entry's `**Controls:**` line and in the pull request.

## Observability

- **OBS-001** The factory-trends report gains a `## Workflows` section: one line per workflow, `<name>: <N> runs read, <drafted <tag> | nothing recurring>`, with the pull request link once one opens.

## Evaluation Strategy

- **EVAL-REQ-001** Cases in `examples/workflow-learning/evals/<NN-slug>/`, each a copy of a small workflow folder plus a `records.jsonl`, and a `case.json` naming the planted tag and the file a change must touch. Deterministic part (`patterns` finds the planted tag and nothing for the noise): unit tests. Drafting part: run through [`scripts/eval_agents.py`](../../../scripts/eval_agents.py) as a skill case, by hand, because it spends tokens. Release gate: every case passes (Q6) before the pass is enabled for a real workflow; until then the daily run drafts only when `SANVIO_WORKFLOW_LEARNING=on`.

## Implementation Phases

### Phase 1: Run records

Covers: REQ-001, REQ-002, REQ-012, REQ-013, PRIV-001, PRIV-002, AC-001, AC-008, AC-009

Expected changes: [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py) (`record`, `approve`, `prune`), its tests, `run-workflow` step 7, the retention row.

Verification: `python3 -m unittest tests.test_workflow_runs`

### Phase 2: Finding a pattern

Covers: REQ-003, REQ-004, REQ-006, REQ-010, NFR-001, FS-001, AC-002, AC-003, AC-006

Expected changes: `patterns`, and the declined-tag rule, in `workflow_runs.py`.

Verification: `python3 -m unittest tests.test_workflow_runs -k pattern`

### Phase 3: Drafting and holding a change

Covers: REQ-007, REQ-008, REQ-009, REQ-011, SEC-001, SEC-002, PRIV-003, OBS-001, FS-002, AC-004, AC-007, AC-010, AC-011

Expected changes: `hold`, `held`, the factory-trends daily step, the report section.

Verification: `python3 -m unittest tests.test_workflow_runs -k hold`

### Phase 4: The vote and the pull request

Covers: REQ-005, FS-003, AC-005, US-001, US-002, US-003

Expected changes: `vote`, the standup step, the pull request body.

Verification: `python3 -m unittest tests.test_workflow_runs -k vote`

### Phase 5: Evaluation and docs

Covers: EVAL-REQ-001, PRIV-004

Expected changes: the eval cases, [`docs/building-workflows.md`](../../building-workflows.md), [`AGENTS.md`](../../../AGENTS.md), [`CHANGELOG.md`](../../../CHANGELOG.md).

Verification: `python3 -m unittest tests.test_workflow_runs -k eval_cases`

## Testing Strategy

Unit and script tests with `unittest`, the runner every suite here uses (`python3 -m unittest discover -s tests`). Script tests run `workflow_runs.py` as a subprocess on a temporary root, as [`tests/test_workflows_script.py`](../../../tests/test_workflows_script.py) does, and use a fake pulse folder for `vote`. The skills' new steps are prose, checked by tests that read the `SKILL.md` for the command lines, as [`tests/test_workflows_script.py`](../../../tests/test_workflows_script.py) reads `run-workflow`'s. The drafting agent's judgement is covered only by the eval, run by hand.

## Migration Strategy

None. The records start empty; a workflow with none gets nothing (REQ-006).

## Rollback Strategy

Revert the merge. `local-data/workflow-runs/` is left behind and is pruned after 90 days, or deleted by hand.

## Risks

- **Tags drift.** If agents mint a new tag each time, no pattern ever reaches 3. Mitigation: the skill lists the workflow's existing tags before asking, and the person confirms the tag.
- **Approval coverage.** A `schedule` run whose draft nobody reads stays `waiting` and never counts. That's correct, but it may make patterns slow to appear.
- **Shared pulse bank.** Workflow questions and the daily recommendation share the bank; ids differ by prefix, and `propose` refuses a duplicate id.

## Open Implementation Questions

None that change a requirement. Two choices this plan makes that a reviewer may question: the tag as the unit of "same correction", and `SANVIO_WORKFLOW_LEARNING=on` holding the pass off until the eval passes every case.
