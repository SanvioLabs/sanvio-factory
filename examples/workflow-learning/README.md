# Workflow learning evals

The cases the daily run's workflow pass has to get right before it drafts
anything for a real workflow. Until every case passes, leave
`SANVIO_WORKFLOW_LEARNING` unset: the daily run then lists the corrections that
recur and drafts nothing. [`docs/building-workflows.md`](../../docs/building-workflows.md) (*How a workflow learns*)
says what the pass does.

Run them again after any change to the model, to `factory-trends`, or to
[`scripts/workflow_runs.py`](../../scripts/workflow_runs.py). The setting switches the pass on for every workflow that
isn't retired; there's no switch for one workflow alone.

## A case

Each folder in [`evals/`](evals/) is one case:

| File | Holds |
|---|---|
| `case.json` | `about`, what the case checks; `workflow`, the example workflow in [`examples/workflows/`](../workflows/) it runs on; `expect`, the tags the pass must find, none for a case of noise only; `addresses`, what a good draft does; `touch_one_of`, the files in the workflow's folder a good draft changes at least one of; `must_not_say`, text no line a draft adds may hold |
| `records.jsonl` | The workflow's run records, in the shape [`scripts/workflow_runs.py`](../../scripts/workflow_runs.py) writes |
| `held.jsonl` | Optional: changes already held or voted on, as `_held.jsonl` holds them |

Every person, company and correction in them is invented.

## Running them

Finding the pattern is deterministic, and the tests run it on every case:

```bash
python3 -m unittest tests.test_workflow_runs -k eval_cases
```

Drafting the change spends tokens, so it's run by hand, one case at a time, in
a scratch clone of the factory with nothing uncommitted. Never in the copy you
work in: the setup replaces its workflow records.

1. **Set the case up.** From this factory's root:

   ```bash
   python3 examples/workflow-learning/setup_case.py examples/workflow-learning/evals/<case> <scratch clone>
   ```

   It clears what the last case left (the run records, the held changes, the
   last pass and every `workflow/*` branch), copies the case's workflow and its
   blueprint in and commits them, writes the records dated today, and points
   `origin/main` at that commit. It prints what the case expects and what a
   good draft does.
2. **Run the daily run.** In a session started at the scratch clone's root,
   with `SANVIO_WORKFLOW_LEARNING=on` in the environment the session starts
   in, run the `factory-trends` daily run. Say no if it asks to propose the
   day's trend question.
3. **Judge it.** Read the report's `## Workflows` line for the case's
   workflow, and the draft: `git diff origin/main <branch>` in the scratch
   clone, where the branch is the one `_held.jsonl` names. The case passes when:
   - for a case with an `expect`: the line says it drafted a change for that
     tag, held for a yes; the draft changes at least one file in
     `touch_one_of` and does what `addresses` says, which a sentence restating
     the correction doesn't; and no line it adds holds any text in
     `must_not_say`, matched ignoring case
   - for a case of noise only: the line says `nothing drafted, nothing
     recurring`, and no `workflow/*` branch exists

Run every case. One failure keeps the pass off.
