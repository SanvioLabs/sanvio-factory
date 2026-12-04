# Example: a context connector

A ticket says "active customers". The code says `orders`, `customers` and
`last_seen_at`. What the business means by the word lives somewhere else: in a
data catalog, a glossary, a context graph someone in the company already looks
after. A context connector lets the agent working the ticket ask that system
what the word means, instead of guessing.

This folder is a working one, on an invented bike retailer's data:
[`server.py`](server.py) is an MCP server with four lookup tools over
[`graph.json`](graph.json), and [`demo.sh`](demo.sh) works the same ticket
twice, once without it and once with it.

![How a context connector fits. On the left, the ticket: add active customers to the weekly KPI report. In the middle, the agent working it, which has the repo's code and schema. On the right, the company's context graph, where the definition of active customer is kept. The agent asks the graph through four lookup tools (search_terms, get_definition, get_table, get_lineage) and gets back definitions, rules, owners and lineage. Data never comes back: no rows, no sample values, no profiles, no queries. The agent then writes the change and opens a pull request.](how-it-fits.svg)

## Before and after

The ticket is [`ticket.md`](ticket.md): add an **Active customers** column to
the weekly KPI report. The repo's [`schema.sql`](schema.sql) has the tables and
nothing about what they mean. Both runs got the same two files and the same
prompt.

| | Without a connector | With the context connector |
|---|---|---|
| Window | The 7 days before the week's end, the end day left out | The 90 days up to and including the reporting date |
| Which orders | Any status, cancelled ones included | Shipped or delivered only |
| Who's left out | Internal accounts | Internal accounts **and** wholesale accounts |
| Time zone | None | Los Angeles days, converted to the UTC the table stores |
| Where it came from | "My own assumption, not the company's definition" | The certified *active customer* term, its owner, and the date it last changed |

The first agent did the honest thing: it said it was guessing and listed what
to confirm. That still leaves a person to chase the answer, and an agent that
doesn't say so ships the wrong number. The second agent looked the term up and
cited it. Both replies, as they came back, are in [`runs/before.md`](runs/before.md)
and [`runs/after.md`](runs/after.md).

## Try it

No model, no tokens: call a tool straight from the shell.

```sh
python3 examples/context-connector/server.py --call search_terms '{"query": "active"}'
python3 examples/context-connector/server.py --call get_definition '{"name": "active customer"}'
python3 examples/context-connector/server.py --call get_table '{"name": "orders"}'
```

In a Claude Code session, from the factory's root. [`mcp-config.json`](mcp-config.json)
names the server for this one session, so nothing is added to your own config:

```sh
claude --mcp-config examples/context-connector/mcp-config.json
```

Then ask it what an active customer is. The guard lets the four tools run
unasked, because each name says it searches or gets.

The before and after above, run again on your machine. It starts two real
sessions, so it spends a few cents of model tokens:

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
   cleared for your coding agent. A customer's graph needs that customer's
   agreement in writing first, the same as any other tool.
2. **Add its server to Approved tools** in [`steering/data-and-tools.md`](../../steering/data-and-tools.md).
   `python3 scripts/check_setup.py` warns about any MCP server it doesn't list.
3. **Allow its lookup tools by name, and nothing else.** A vendor's server
   often has a tool that runs a query or previews rows. Leave those out of the
   allow list: what the agent can call is what it can see.

## In the loop

Today this is for sessions: a person is there, and the guard asks before any
connector call that isn't a plain read. The loop's agents run with nobody
watching, so they start with no MCP servers of yours (`--strict-mcp-config`);
the one server the loop starts itself is the evaluator's browser, held to a
fixed list of tools. [SPEC-008](../../docs/specs/008-context-connector/SPEC.md)
is the draft for letting a loop run look terms up before it plans, held the
same way to a list of lookup tools the person running the factory sets. Until
it's ready, a loop run doesn't use this.

## Files

| File | Does |
|---|---|
| [`server.py`](server.py) | The MCP server, over stdio. Python 3.9 or newer, standard library only. `--call` runs one tool without a client |
| [`graph.json`](graph.json) | The invented company's terms, metrics, tables and lineage, with the profile fields a real catalog carries |
| [`ticket.md`](ticket.md) | The ticket both runs worked |
| [`schema.sql`](schema.sql) | The tables, as the repo has them: names and types, not meanings |
| [`mcp-config.json`](mcp-config.json) | The server for one Claude Code session, through `--mcp-config` |
| [`demo.sh`](demo.sh) | The before and after, run live |
| [`runs/`](runs/) | One recorded run of each |
| [`how-it-fits.svg`](how-it-fits.svg) | The figure above |
