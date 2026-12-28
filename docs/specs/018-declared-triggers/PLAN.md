---
spec: SPEC-018
status: complete
created: 2026-12-21
updated: 2026-12-21
---

# Implementation Plan: SPEC-018

## Specification

Link: [`./SPEC.md`](SPEC.md). Its status when this plan was written: `ready` as of
2026-12-21, on `spec/018-declared-triggers`.

## Repository Analysis

| Inspected | What it showed |
|---|---|
| [`scripts/check_workflow.py`](../../../scripts/check_workflow.py) | `KEYS` lists the manifest's keys; `RUNS = ("chat", "loop", "schedule")`; `check_manifest()` checks each key's type and value and returns one line per problem |
| [`scripts/workflows.py`](../../../scripts/workflows.py) (398 lines) | `list`, `show`, `chain`; `refusal(manifest, mode)` already refuses `schedule` for restricted data; `runs_of()` reads `runs` |
| [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py) | Records in `local-data/workflow-runs/<name>.jsonl`, which git ignores; a hand-off to a schedule-only receiver `waits`, meaning "the schedule picks the copy up", which nothing does yet. Its `draft` command starts an agent as `SANVIO_DRAFT_AGENT` (default `claude`) `-p <prompt>` with a timeout |
| [`skills/run-workflow/SKILL.md`](../../../skills/run-workflow/SKILL.md) | A `schedule` run is "started by cron, launchd or a CI job"; the skill does the run and records it |

## Existing Patterns

- An agent started by a script: `SANVIO_DRAFT_AGENT`, `-p`, a timeout, the
  error's tail on failure (`workflow_runs.py draft`). `due` follows it with
  `SANVIO_WORKFLOW_AGENT`, running `/run-workflow <name> --as schedule`.
- Local state under `local-data/`, git-ignored, one file per workflow, written
  whole.
- Refusals as one line each from `check_manifest()`.

## Architecture Impact

`workflows.py` gains `due`. It reads every workflow's `triggers`, its own state
in `local-data/workflow-triggers/<name>.json` (when each schedule trigger last
fired, which inbox files a run already took) and a lock,
`local-data/workflow-triggers/<name>.lock`, held while the run it started is
going. A run is the agent running the `run-workflow` skill as `schedule`, so the
skill's checks, gate, reviewer and record are the only run path (Forbidden
Shortcuts). The skill is unchanged apart from saying a run may be started by
`due`.

Schedule semantics: a trigger is due when its most recent scheduled time is
after the time it last fired. The first `due` to see a trigger records now and
fires nothing for times already past; a machine that was off fires once on its
next check, not once per missed time. Inbox semantics: a file in `inputs`
matching the glob that no earlier `due` has taken, by name, size and modified time.

## Files Expected to Change

| File | Change |
|---|---|
| [`scripts/check_workflow.py`](../../../scripts/check_workflow.py) | `triggers` in `KEYS`; its checks (REQ-001 to REQ-005) |
| [`scripts/workflows.py`](../../../scripts/workflows.py) | `due`, `--dry-run`; `list` shows triggers and last fired |
| [`skills/run-workflow/SKILL.md`](../../../skills/run-workflow/SKILL.md) | `due` as a way a schedule run starts |
| [`skills/build-workflow/SKILL.md`](../../../skills/build-workflow/SKILL.md) | asks when a scheduled workflow runs, and writes `triggers` |
| [`docs/building-workflows.md`](../../building-workflows.md) | the `triggers` row and forms, and the one cron and launchd line |
| [`examples/workflows/supplier-setup/workflow.json`](../../../examples/workflows/supplier-setup/workflow.json) | an `inbox` trigger and `schedule` in `runs`, for AC-004 |
| [`tests/test_check_workflow.py`](../../../tests/test_check_workflow.py), [`tests/test_workflows_script.py`](../../../tests/test_workflows_script.py) | the tests |
| [`CHANGELOG.md`](../../../CHANGELOG.md) | one entry per phase |

## Data Model Changes

`workflow.json` gains optional `triggers`. `local-data/workflow-triggers/` is
new, git-ignored state.

## Security Considerations

- A triggered run is a `schedule` run: restricted data can't declare triggers
  (REQ-005), and `run-workflow` refuses it again at run time.
- An `inbox` glob is matched against names in `inputs` only: no `/`, no `..`.
- The agent command comes from the environment, as `SANVIO_DRAFT_AGENT` does,
  never from a `workflow.json`.

## Test Strategy

Test first. The clock, the agent command and the records are passed in or
patched, so `due` is tested without starting an agent or waiting for a time.

## Rollout

Three phases, each one loop issue: the check; `due`; `list`, the example, the
skills and the docs.

## Risks

| Risk | Handling |
|---|---|
| `supplier-setup` is a `chat`, `loop` workflow today | Adding `schedule` to its `runs` changes what it allows; it has `restricted_data: none`, and the hand-off from `supplier-terms` already lands in its inbox, which is what an `inbox` trigger is for |
| An agent run hangs | The run has a timeout, as `draft`'s does; the lock is released when it ends either way |
