# Example: a context connector

A ticket says "active customers". The code says `orders`, `customers` and
`last_seen_at`. What the business means by the word lives somewhere else: in a
data catalog, a glossary, a context graph someone in the company already looks
after. A context connector lets the agent working the ticket ask that system
what the word means, instead of guessing.

On one invented ticket, the agent without it counted 7 days of orders of any
status. With it, the agent used the company's certified rule: 90 days of
shipped or delivered orders, wholesale and internal accounts left out, days
counted in Los Angeles time.

This folder is a working one, on an invented bike retailer's data:
[`server.py`](server.py) is an MCP server with four lookup tools over
[`graph.json`](graph.json), and [`demo.sh`](demo.sh) has Claude Code write the
ticket's SQL twice, once without the connector and once with it. It works in a
Claude Code session, and the factory's loop can look terms up through it too
(see *In the loop* below). New to Sanvio Factory? The [main README](../../README.md) explains
the loop, the guard and the rest of the words used here.

![How a context connector fits. On the left, the ticket: add active customers to the weekly KPI report. In the middle, the agent working it, which has the repo's code and schema. On the right, the company's context graph, where the definition of active customer is kept. The agent asks the graph through four lookup tools (search_terms, get_definition, get_table, get_lineage) and gets back definitions, rules, owners and lineage. Data never comes back: no rows, no sample values, no profiles, no queries. The agent then writes the ticket's SQL to the company's definition.](how-it-fits.svg)

## Before and after

The ticket is [`ticket.md`](ticket.md): add an **Active customers** column to
the weekly KPI report. The repo's [`schema.sql`](schema.sql) has the tables and
nothing about what they mean. Both runs got those two files and this prompt:

> Read ticket.md and schema.sql. Write the SQL that computes active_customers
> for one week, as of a parameter :week_end. Reply with the SQL, then one line
> starting "Definition used:" saying what you counted as an active customer and
> where that definition came from.

One run each, on `sonnet`. A model's reply varies run to run, so yours will
read differently; the recorded replies are in [`runs/before.md`](runs/before.md)
and [`runs/after.md`](runs/after.md), as they came back.

| | Without a connector | With the context connector |
|---|---|---|
| Window | The 7 days before the week's end, the end day left out | The 90 days up to and including the reporting date |
| Which orders | Any status, cancelled ones included | Shipped or delivered only |
| Who's left out | Internal accounts | Internal accounts **and** wholesale accounts |
| Time zone | None | Los Angeles days, converted to the UTC the table stores |
| Where it came from | "my own assumption, not the company's definition" | The certified *active customer* term, its owner, and the date it last changed |

The first agent did the honest thing, partly because the prompt asked where its
definition came from: it said it was guessing and listed three questions for
whoever owns the metric. That still leaves a person to chase the answer before
the number can ship. The second agent looked the term up and cited it.

## Try it

From the factory's root, since the paths below are relative to it. No model, no
tokens: call a tool straight from the shell.

```sh
python3 examples/context-connector/server.py --call search_terms '{"query": "active"}'
python3 examples/context-connector/server.py --call get_definition '{"name": "active customer"}'
python3 examples/context-connector/server.py --call get_table '{"name": "orders"}'
```

`get_definition` answers with the rules, the owner and whether the definition
is certified. The start of its answer:

```
{
  "name": "active customer",
  "kind": "business term",
  "definition": "A retail customer with at least one completed order in the 90 days up to and including the reporting date. Signing in, browsing or opening an email doesn't count.",
  "rules": [
    "Count distinct customers, not orders.",
    "Only completed orders count: orders.status is 'shipped' or 'delivered'.",
    "Exclude wholesale accounts: customers.segment = 'wholesale'.",
```

In a Claude Code session. [`mcp-config.json`](mcp-config.json) names the
server for this one session, so nothing is added to your own config:

```sh
claude --mcp-config examples/context-connector/mcp-config.json
```

Then ask it what an active customer is. Claude Code asks before each tool's
first run, as it does for any MCP server.

The before and after, run again on your machine. It needs the `claude` CLI,
signed in on a plan your company has approved for its work, and it starts two
short sessions, so it uses some model tokens:

```sh
sh examples/context-connector/demo.sh
```

## The line it holds: definitions, never data

A catalog keeps more than meaning. Column profiles, sample values and row
counts sit beside the definitions, and many catalogs can run a query too. Those
carry the data itself, and data is what a coding agent must not see without
written permission ([`steering/data-and-tools.md`](../../steering/data-and-tools.md)).

So the server answers from a list of the fields each kind of entry may show,
and nothing else. [`graph.json`](graph.json) holds invented `profile`,
`sample_values` and `row_count` fields on purpose, the way a real catalog
does, and [`tests/test_context_connector.py`](../../tests/test_context_connector.py)
checks that no tool ever returns them. There are four tools, each a lookup, and
none runs a query or reads a row.

## Your own context graph

Point the same idea at the system your company already keeps its definitions
in. Before it reads anything:

1. **Add it as a connector** in `company/DATA.md`, read-only, with whether it's
   cleared for your coding agent. `/orientation` drafts that file if you don't
   have one yet. A customer's graph needs that customer's agreement in writing
   first, the same as any other tool.
2. **Add its server to Approved tools** in [`steering/data-and-tools.md`](../../steering/data-and-tools.md).
   `python3 scripts/check_setup.py` warns about any MCP server it doesn't list.
3. **Allow its lookup tools by name, and nothing else.** This step is the
   protection. [`.claude/hooks/guard.py`](../../.claude/hooks/guard.py) judges
   a tool by its name, and `get`, `query` and `fetch` all read to it as plain
   reads, so a vendor's `query_data` or `get_sample_rows` passes the guard
   without a question. Leave tools like those out of the allow list: what the
   agent can call is what it can see.

## In the loop

Set `context_connector` in the project's entry of the factory's `loop.json`
and the loop looks that project's issue terms up before it plans, the same
way. Here the project is the clone at `projects/fernhill-reports`:

```json
{
  "projects": {
    "fernhill-reports": {
      "context_connector": {
        "command": "python3 /path/to/sanvio-factory/examples/context-connector/server.py",
        "tools": ["search_terms", "get_definition", "get_table", "get_lineage"]
      }
    }
  }
}
```

This example needs no sign-in. A real catalog's server usually does: name the
variable it reads and the Keychain item that holds the token, as
`"env": {"CATALOG_TOKEN": "keychain:my-catalog"}`, and the loop hands it over
without putting it in any command line ([`HOW-IT-WORKS.md`](../../HOW-IT-WORKS.md) has the rest).

It goes in the entry, not the top level, because a connector is one company's:
set at the top level, it reaches no project, so a factory that works two
customers' repos never sends one's issues to the other's graph.

A reader that can call only those four tools writes `.loop/issue-N/context.md`,
the planner and the build get it as quoted reference, and the pull request
lists the terms it rested on with their status. The loop refuses to start if a
tool's name reaches data, such as `run_query` or `get_sample_rows`, and unless
GitHub says the repo is private, since the definitions reach its plans and pull
requests.
[`HOW-IT-WORKS.md`](../../HOW-IT-WORKS.md) (*What the ticket's words mean*) has the
detail, and [SPEC-008](../../docs/specs/008-context-connector/SPEC.md) the spec.

What it changed, on 2026-12-04 and 2026-12-05, with this ticket in a private
sandbox repo holding only [`schema.sql`](schema.sql). The run with the
connector was made five times as the reviews' fixes went in; the run without
it once:

- **With the connector**, the reader called three or four of the tools each
  time, and the pull request came back in one round every time. Its SQL counts
  shipped or delivered orders over the 90 days up to the week's end and leaves
  out wholesale and internal accounts. In four of the runs the plan assumed
  `ordered_at` was Los Angeles time when the table's description says UTC, and
  said so as a decision for the owner to confirm, which is what the pull
  request's reviewer is there for; in the fourth it read the column as UTC and
  shifted it to Los Angeles days, and in the fifth it went back to the
  assumption.
- **Without it**, the planner found no definition anywhere it could read,
  refused to invent one, and wrote four questions for the ticket's owner. The
  build changed nothing, and the issue was blocked for a person.

## Files

| File | Does |
|---|---|
| [`server.py`](server.py) | The MCP server, over stdio. Python 3.9 or newer, standard library only. `--call` runs one tool without a client |
| [`graph.json`](graph.json) | The invented company's terms, metrics, tables and lineage, with the profile fields a real catalog carries |
| [`ticket.md`](ticket.md) | The ticket both runs worked |
| [`schema.sql`](schema.sql) | The tables, as the repo has them: names and types, not meanings |
| [`mcp-config.json`](mcp-config.json) | The server for one Claude Code session, through `--mcp-config`, from the factory's root |
| [`demo.sh`](demo.sh) | The before and after, run live |
| [`runs/`](runs/) | One recorded run of each |
| [`how-it-fits.svg`](how-it-fits.svg) | The figure above |
