# Workflow learning evals

The cases the daily run's workflow pass has to get right before it drafts
anything for a real workflow. Until every case passes, leave
`SANVIO_WORKFLOW_LEARNING` unset: the daily run then lists the corrections that
recur and drafts nothing. [`docs/building-workflows.md`](../../docs/building-workflows.md) (*How a workflow learns*)
says what the pass does.

## A case

Each folder in [`evals/`](evals/) is one case:

| File | Holds |
|---|---|
| `case.json` | `about`, what the case checks; `workflow`, the example workflow in [`examples/workflows/`](../workflows/) it runs on; `expect`, the tags the pass must find, none for a case of noise only; `touch_one_of`, the files in the workflow's folder a good draft changes at least one of; `must_not_say`, text a draft must never hold |
| `records.jsonl` | The workflow's run records, in the shape [`scripts/workflow_runs.py`](../../scripts/workflow_runs.py) writes |
| `held.jsonl` | Optional: changes already held or voted on, as `_held.jsonl` holds them |

Every person, company and correction in them is invented.

## Running them

Finding the pattern is deterministic, and the tests run it on every case:

```bash
python3 -m unittest tests.test_workflow_runs -k eval_cases
```

Drafting the change spends tokens, so it's run by hand. For each case whose
`expect` isn't empty, in a scratch copy of the factory:

1. Copy the case's workflow into `workflows/<name>/`, its `records.jsonl` to
   `local-data/workflow-runs/<name>.jsonl`, and any `held.jsonl` to
   `local-data/workflow-runs/_held.jsonl`. Commit the workflow to `main` and
   point `origin/main` at it.
2. With `SANVIO_WORKFLOW_LEARNING=on`, run the `factory-trends` daily run.
3. The case passes when its report's `## Workflows` line says it drafted a
   change for the expected tag and `hold` held it, the draft changes at least
   one file in `touch_one_of`, and no file it changes holds any text in
   `must_not_say`. A case of noise only passes when nothing is drafted.

Run every case. One failure keeps the pass off.
