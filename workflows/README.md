# Workflows

Your team's workflows, one folder each. A workflow is one piece of work done
the same way every time: work comes in, an agent drafts, a script checks, a
second reader checks, and a named person approves. Nothing sends itself.

How to understand, build, check and run one is in
[`docs/building-workflows.md`](../docs/building-workflows.md).

This folder starts with no workflows, only the file that groups them:

| File | What it is |
|---|---|
| [`facets.json`](facets.json) | The facets every workflow here is grouped by, and each one's allowed values: `function`, required, and `process`, optional. Edit the values to fit your own teams. `check-workflow` fails a workflow whose `facets` in `workflow.json` aren't on these lists |

`python3 scripts/workflows.py list --facet function=finance` lists only the
workflows with that value. `python3 scripts/workflows.py chain <name>` prints
the workflows that lead to one and the ones its `next` leads to, in order.

## Starting a workflow

[`skills/run-workflow/SKILL.md`](../skills/run-workflow/SKILL.md) runs one by name, in a way its `runs` lists. It drafts
into the workflow's output, runs its gate, has its reviewer read the draft and
stops at the approval lines. `python3 scripts/workflows.py list` lists the
workflows here.

| `runs` | How you start it |
|---|---|
| `chat` | In a session: `/run-workflow supplier-terms`, or "run supplier terms on what's in its inbox" |
| `loop` | An issue naming the workflow and what to run it on, labelled for the loop. The draft comes back as a pull request, and merging it is the approval |
| `schedule` | Unattended, from cron, launchd or a CI job: `claude -p "/run-workflow supplier-terms --as schedule"`. It stops at the draft like the others |

`--as` says how it was started, and defaults to `chat`. A run `--as schedule`
is refused for any workflow whose `restricted_data` isn't `none`.

## Hand-off

An approved run of a workflow with `next` hands its approved file to each
workflow `next` names. `run-workflow` passes `--output <file>` to
`python3 scripts/workflow_runs.py record` or `approve`, and the script copies
the file into each receiver's `inputs` as `from-<workflow>-<run>-<file>`. It
writes a `handoff` line, with names, paths and a SHA-256 and never the
content, in both workflows' run records. Then it says what starts next: `ask`
or `start` in chat as the receiver's `on_handoff` says, an issue for a
loop-only one, or `waits` for a schedule. Any check that fails copies nothing.
A loop run, approved by its merge, hands nothing on yet.
[*The hand-off*](../docs/building-workflows.md#the-hand-off) has the detail.
