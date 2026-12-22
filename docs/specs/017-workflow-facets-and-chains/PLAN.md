---
spec: SPEC-017
status: complete
created: 2026-12-19
updated: 2026-12-20
---

# Implementation Plan: SPEC-017

## Specification

Link: [`./SPEC.md`](SPEC.md). Its status when this plan was written: `ready` as of
2026-12-19, at commit 153777ac, plus the commit that set it ready. If the spec
changes after this plan is written, this line is how a later reader knows the
plan may be stale.

## Repository Analysis

| Inspected | What it showed |
|---|---|
| [`scripts/workflows.py`](../../../scripts/workflows.py) (156 lines) | `list_workflows()` prints name, owner, status and runs, tab-separated; `show()` refuses a bad name; `read_manifest()` is the one reading of a `workflow.json`. `list` and `show` are argparse subcommands with `--dir` |
| [`scripts/check_workflow.py`](../../../scripts/check_workflow.py) (416 lines) | `KEYS`, `PATH_KEYS`, `STATUSES`, `RUNS` at the top; `check_manifest()` returns a list of one-line problems; `check(folder)` gathers them. It checks one folder and never looks at its siblings today |
| [`scripts/check_workflow.py`](../../../scripts/check_workflow.py) `check_manifest()` | `restricted_data` is a string, "none" or comma-separated categories (also [`docs/building-workflows.md`](../../../docs/building-workflows.md) line 89); a `schedule` workflow must be `none` |
| [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py) (1,139 lines) | `run_record()` writes one JSON line under the file's lock (`log_chain.locked`); `run_approve()` and `settle_run()` settle a waiting run; `Refused` errors print one line and exit 1; `tool()` runs `gh` with a timeout. No record names the approved output file today |
| [`skills/run-workflow/SKILL.md`](../../../skills/run-workflow/SKILL.md) | Records a chat run with `record ... --approved yes|no`, a loop or schedule run with `--approved waiting`, settled later by `approve` |
| [`scripts/workflow_updates.py`](../../../scripts/workflow_updates.py) (330 lines) | `plan` and `apply` compare a workflow with its recorded `source`, copying only files unchanged here |
| [`examples/workflows/supplier-terms/`](../../../examples/workflows/supplier-terms/) | The shape a third example copies: `workflow.json`, [`skills/`](../../../skills/), [`gates/`](../../../gates/) with a stdlib gate, `evals/gate` (at least 6 failing cases, `MIN_GATE_CASES`) and `evals/review` (at least 2), `sample/`, `standard/`, `templates/`, [`tests/`](../../../tests/), [`agents/reviewer.md`](../../../agents/reviewer.md), `inbox/`, `out/`, a blueprint in [`examples/blueprints/`](../../../examples/blueprints/) |
| [`tests/test_example_workflows.py`](../../../tests/test_example_workflows.py) | Runs `check_workflow` over every folder in [`examples/workflows/`](../../../examples/workflows/), so a third example is checked with no new wiring |
| [`extensions/workflows/extension.json`](../../../extensions/workflows/extension.json), [`tests/test_extensions_manifest.py`](../../../tests/test_extensions_manifest.py) | The default pack places every `examples/workflows/<item>/` holding `workflow.json`, and follows `blueprint`. A new example rides along; [`workflows/facets.json`](../../../workflows/facets.json) has to be added to `files` |
| `python3 -m unittest tests.test_check_workflow` / `test_workflows_script` / `test_example_workflows` / `test_workflow_updates`, `-k approve tests.test_workflow_runs` | All OK at the inspected commit, so the runner and narrowing by `-k` work |

## Existing Patterns

- One-line problems, one per line, from `check_manifest()`: facets and chain
  checks add to the same list, in the same words ("workflow.json: ...").
- Subcommands in `workflows.py` with `--dir`: `chain` follows `show`.
- Locked JSON-lines writes in `workflow_runs.py`: the hand-off's record is one
  more line, written under the same lock, in both workflows' files.
- `gh` through `tool()`: opening an issue for a loop receiver follows
  `run_open`.
- No new dependency. Standard library only (SPEC *Constraints*).

`facets.json` is new: nothing in the repo declares allowed values for a
workflow key today. It sits beside the workflows, as [`workflows/README.md`](../../../workflows/README.md)
does, so a factory edits one file.

## Architecture Impact

- `workflow.json` gains `facets` (object), `next` (list of names) and
  `on_handoff` (`ask` or `start`). `facets` is required once a factory has a
  required facet; `next` and `on_handoff` are optional.
- `check_workflow.py` starts reading two things beyond the folder: the facets
  file and the sibling workflows a chain names. The facets file is the
  workflow's parent folder's `facets.json` where there is one, else the
  factory's [`workflows/facets.json`](../../../workflows/facets.json), so the examples under
  [`examples/workflows/`](../../../examples/workflows/) check against the factory's list with no second copy.
- `workflow_runs.py` gains the hand-off: on an approval with `--output`, it
  copies, records and says what starts next.

## Files Expected to Change

| File | Change |
|---|---|
| [`scripts/check_workflow.py`](../../../scripts/check_workflow.py) | `facets` against the facets file; `next` and `on_handoff` types; chain walk for missing, retired and cycles; restricted categories as sets |
| [`scripts/workflows.py`](../../../scripts/workflows.py) | `read_facets()`; `list` shows facets, `--facet name=value`; new `chain <name>` |
| [`scripts/workflow_runs.py`](../../../scripts/workflow_runs.py) | `--output` on `record` and `approve`; `handoff()`; records in both files; `gh issue create` for a loop-only receiver |
| [`scripts/workflow_updates.py`](../../../scripts/workflow_updates.py) | keep this factory's facet values where the source's aren't on its list, and name them |
| [`skills/run-workflow/SKILL.md`](../../../skills/run-workflow/SKILL.md) | pass `--output`; act on the hand-off lines (ask or start in chat) |
| [`skills/build-workflow/SKILL.md`](../../../skills/build-workflow/SKILL.md), [`skills/blueprint-workflow/SKILL.md`](../../../skills/blueprint-workflow/SKILL.md) | ask for the facets and any `next` |
| [`docs/building-workflows.md`](../../building-workflows.md) | the three keys, `facets.json`, chains |
| [`workflows/README.md`](../../../workflows/README.md) | `list --facet`, `chain` |
| [`examples/workflows/supplier-terms/workflow.json`](../../../examples/workflows/supplier-terms/workflow.json), [`examples/workflows/event-contacts/workflow.json`](../../../examples/workflows/event-contacts/workflow.json) | facets; supplier-terms names `next` |
| [`extensions/workflows/extension.json`](../../../extensions/workflows/extension.json) | places [`workflows/facets.json`](../../../workflows/facets.json) |
| [`tests/test_check_workflow.py`](../../../tests/test_check_workflow.py), [`tests/test_workflows_script.py`](../../../tests/test_workflows_script.py), [`tests/test_workflow_runs.py`](../../../tests/test_workflow_runs.py), [`tests/test_workflow_updates.py`](../../../tests/test_workflow_updates.py) | the new behaviour, test first |
| [`tests/fixtures/check-workflow/workflow.json`](../../../tests/fixtures/check-workflow/workflow.json) | facets, so the fixture still passes |
| [`CHANGELOG.md`](../../../CHANGELOG.md) | one entry |

## New Files Expected

| File | Purpose |
|---|---|
| [`workflows/facets.json`](../../../workflows/facets.json) | `function` (required: finance, operations, sales, people, compliance, customer service) and `process` (optional: intake, review, scoring, drafting, reporting) |
| [`examples/workflows/supplier-setup/`](../../../examples/workflows/supplier-setup/) | The third, small example: turns an approved terms review into a supplier set-up checklist for the accounts system. `function: finance`, `process: drafting`. Every part the contract asks for |
| [`examples/blueprints/supplier-setup.md`](../../../examples/blueprints/supplier-setup.md) | Its blueprint |

## Data Model Changes

None identified. The run records gain a `handoff` line kind; old lines read as
before.

## API and Interface Changes

- `workflows.py list [--facet NAME=VALUE]...`, `workflows.py chain <name>`.
- `workflow_runs.py record|approve ... --output <file>`: required when the
  workflow names `next` and the run is approved `yes`; refused otherwise.

## Infrastructure Changes

None identified.

## Security Considerations

- SEC-001: `handoff()` resolves the output file inside the sender's `output`
  folder and the target inside each receiver's `inputs`, refuses a symlink or
  a path that leaves either, and copies nothing when any one is refused.
- SEC-002: `check_workflow` refuses a step whose sender's restricted
  categories aren't all in the receiver's; `handoff()` checks it again before
  copying, so an unchecked chain can't move the data either. `schedule`'s rule
  is unchanged.
- PRIV-001: the hand-off record holds the two names, the run, the file's path
  and its SHA-256, never its content, as the run records do.

## Observability

None identified. The hand-off prints one line per receiver and is in both
workflows' records.

## Test Strategy

Test first, in the existing suites, with temporary workflow folders as
`test_check_workflow.py` and `test_workflow_runs.py` already build. The third
example is proven by `tests.test_example_workflows`, which checks every
example. `tests.test_extensions_manifest` proves the pack still lands with
every link resolving.

## Rollout

One pull request to `main`, behind no flag: a workflow without facets fails
the check only once a factory has a required facet, and this factory ships
one, so both examples and the fixture gain `facets` in the same change. A
customer copy taking the update gets [`workflows/facets.json`](../../../workflows/facets.json) and a failing
check for each workflow without facets, which the CHANGELOG's **Do:** line
names.

## Risks

| Risk | Handling |
|---|---|
| Existing copies' workflows fail the check once `function` is required | The CHANGELOG **Do:** says to add `facets` to each; `check_workflow` names the allowed values |
| A receiver that lists several `runs` | Chat wins when listed (ask or start per `on_handoff`), else loop, else schedule. Recorded here as a plan decision |
| A loop receiver needs `gh` and a repo | `handoff()` refuses with one line when `gh` fails, after the copy, and the copy stays for a person to start |
