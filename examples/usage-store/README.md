# The usage store

Where a team's usage bundles and heartbeats go, and the interface for reading them
([SPEC-004](../../docs/specs/004-usage-export/SPEC.md)). It runs in one of two places, with the same
queries, dashboards and alert rules in both:

| | Local | Cloud |
|---|---|---|
| The store | A folder on your machine | A bucket in your own cloud account |
| Who sorts what lands | `python3 validator.py --folder <folder>`, run by you | The same file, as the function the bucket calls |
| Grafana | A container on `127.0.0.1` only, from [`local/compose.yaml`](local/compose.yaml) | A container behind your identity provider's sign-in, from [`cloud/`](cloud/) |
| Detailed bundles | The owner's own data source and dashboard | Not readable by the team's Grafana at all: the owner reads them from a copy of the bucket, locally |

Nothing here names a store, an account or a person. Senders point at a store from their own gitignored
`.sanvio/export.json`, as [`reports/usage/README.md`](../../reports/usage/README.md) says.

## What's in it

| Path | What it is |
|---|---|
| [`queries/`](queries/) | The one copy of the SQL. `views.sql` reads `accepted/`, `views-detailed.sql` the detailed bundles, `rq-1.sql` to `rq-7.sql` answer the spec's seven questions, the `activity-*.sql` files draw *Factory activity* and the `health-*.sql` files *Factory health*, `health-timeline.sql` answering RQ-10, `nodes-boxes.sql` draws *Factory nodes*, the `alert-*.sql` files feed the alert rules, and `lock.sql`, last in every data source, limits DuckDB to the store. `${USAGE_ROOT}` is the folder or bucket |
| [`validator.py`](validator.py) | Moves each object from `incoming/` to `accepted/` or `rejected/`, checked against [`scripts/usage_shape.py`](../../scripts/usage_shape.py), and marks a chain that changed between sends. On a folder it also removes what's older than 90 days, as the bucket's lifecycle does in the cloud |
| [`render.py`](render.py) | Writes Grafana's provisioning files from [`queries/`](queries/). Run it after changing a query; `--check` says if any is stale, and the tests run it |
| [`grafana/`](grafana/) | What [`render.py`](render.py) writes: the data sources, the dashboards and the alert rules |
| [`Dockerfile`](Dockerfile) | Grafana 13 with the DuckDB data source, both pinned, for the local and cloud forms alike |
| [`demo_store.py`](demo_store.py) | Fills a folder with invented usage in the real shape, to try the dashboards and the SQL with no factory sending anything |
| [`query.py`](query.py) | Runs SQL, or a file from [`queries/`](queries/), over a folder store with the same views and lock Grafana uses: the rows printed, or written to CSV |
| [`local/`](local/) | Running it on your machine |
| [`cloud/`](cloud/) | Running it in your own account, as Terraform |

## The questions

| Panel | Question |
|---|---|
| RQ-1 | Which skills, agents and slash commands did the team use, and which went unused? |
| RQ-2 | What does a pull request cost, by project and by agent? |
| RQ-3 | How many fix rounds does an issue take, by agent, reviewer and factory version? |
| RQ-4 | Where does the guard refuse or ask most, and which asks do people always say yes to? |
| RQ-5 | Is every node's loop running, and when did each last report? |
| RQ-6 | Which shell commands do agents run most, and which get refused or asked about? (detailed, owner only) |
| RQ-7 | What does an issue that reached a pull request cost all in, counting every run on it, and how much spend sits on issues with no pull request yet, by project? A pull request the loop opened, not one that merged |

*Factory activity* shows when the loop works and on what: runs started each hour over 90 days and tokens
each day, both split by project, the average runs at each hour of the day on weekdays and at weekends,
the last week's runs each hour by node, *Pull requests the loop opened, and where each ended up, by project*, a stacked bar
for each project of the pull requests opened in the time range (an issue the loop ran again counts once), split
into merged, closed without merging, still open, and not checked: open in a heartbeat from a loop that isn't
running, or with no heartbeat record at all, so nobody has looked at GitHub for it lately, and *Work done*, a list of each run, newest first, with its
machine, project, issue, outcome, rounds, tokens, cost and minutes. The *Project* picker at the top narrows
every panel to the projects chosen, and every panel counts only the runs in its time range: [`render.py`](render.py) puts
both into the dashboard's SQL, so each `activity-*.sql` file still runs unchanged in DuckDB. A project shows under the label its
machine's `export_projects` gives it, and the factory's own loop as `factory`. The loop writes a run's start
in its node's own clock, with no time zone, so the dashboard shows times in UTC, which leaves them as
written. Nodes in different time zones share one axis.

*Factory health* shows what each factory is doing and what's failing. *Nodes now* and *Loops now* read each
node's latest heartbeat: a node is `silent` past 30 minutes, and each loop is `working`, `idle`, `stopped`
(someone stopped it, its `--for` ran out, or it finished) or `died` (killed, or ended on an error). A working
loop has a row for each issue it's on, with its step (`SHAPE` to `SCALE`), its round out of its limit, how long
it's been on that step and its tokens; the issue's number and its pull request's open them on GitHub. That
detail comes only from a project the machine lists in `export_projects`, with the clone's GitHub repository as
`owner/name`: never its title, and never the origin's URL. *Nodes now* also shows the Claude plan and tier the
machine signs in on, such as `max` and `max_20x` or `team`, from `claude auth status`, and *Loops now* the model
each loop's agent last ran on, from its newest usage record. Only those words leave the machine: never the
login's email, organization or ids.

*Factory nodes* shows the same thing as a box for each node, refreshed every minute: its status (green working,
grey idle or stopped, red silent or a loop died), a line for each running or dead loop with its step, issue, round and
minutes on the step, a count of the loops stopped on purpose,
the issues waiting, its runs and pull requests over the last 7 days, its Claude plan, and when it last reported.
The Node picker narrows it to the machines chosen. Each box reads only its own node's rows, by the picker's value.

The *Step timeline* below them answers what each node's loop worked on through the day. It has a lane for
each node and loop, such as `pi-1 / web-app`, and a bar for each step a run worked at, labelled with the step
and the issue, such as `BUILD #12`, and colored by step: `SHAPE` purple, `BUILD` blue, `TEST` yellow,
`VALIDATE` orange, `SCALE` green. A lane is empty while its loop is idle, and where two issues' steps overlap
in one lane it shows the step that began last, with the issue's number on it. Finished runs come from the
`steps` each run's history line carries, which the machine sends in its bundle, so a run shows once it ends
and the bundle goes. The step a live loop is at now comes from its node's latest heartbeat and runs up to
that heartbeat. Every time on it is UTC: the machine converts its runs' steps from its own clock before it
sends them, so a lane's finished and live steps line up whatever the node's zone. The *Project* picker at the top narrows the lanes to
the projects chosen, and a step shows when it ended inside the time range, even if it began before it.

*Alerts now* lists
the alert rules firing, pending or in error. Below them, the runs that didn't open a pull request (`blocked`,
`stopped`, `skipped`, or `no-gain` for a metric run that kept no try): a bar each day by outcome, and a list,
newest first. Why a run blocked is in the issue's block comment on GitHub, since a bundle carries no text. An
alert's past firings aren't on a dashboard: Grafana 13 keeps each rule's history without a link to one, so a rule's *History* tab, under
Alerting, has them.

Three alert rules come with it: a node whose last heartbeat is over 30 minutes old, a loop that died
(killed, or ended on an error) on a machine still sending heartbeats, and a run past 80% of its token budget. Each node's or run's alert goes once to the webhook in `USAGE_ALERT_WEBHOOK`, once more
when it recovers, and not again while it stays down. A loop stopped on purpose (`loop.py stop`, or its
`--for` ran out), or one that never ran there, shows as stopped in RQ-5 and sends nothing.

## Checking the SQL

The tests run each query over a folder of invented bundles with the DuckDB the plugin carries:

```
uv run --no-project --with duckdb==1.5.6 --with pytz python3 -m unittest tests.test_usage_store
```

Without DuckDB those tests skip, and the validator's still run. [`tests/test_demo_store.py`](../../tests/test_demo_store.py)
runs every query over the invented store, so a change to the shape or the views that [`demo_store.py`](demo_store.py)
doesn't follow fails there.
