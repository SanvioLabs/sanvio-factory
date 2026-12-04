#!/usr/bin/env python3
"""A context connector: an MCP server that answers what a company's words mean, and nothing more.

    python3 examples/context-connector/server.py                       # serve MCP over stdio
    python3 examples/context-connector/server.py --call search_terms '{"query": "active"}'
    python3 examples/context-connector/server.py --call get_definition '{"name": "active customer"}'

It serves graph.json beside it: an invented bike retailer's glossary, metric definitions, tables and
lineage, the kind of map a context graph or data catalog holds. An agent working a ticket asks it what
"active customer" means instead of guessing.

The line it holds is definitions only. A catalog keeps more than meaning about its data: sample values,
column profiles, row counts, and often a way to run a query. Those carry the data itself, so this server
never returns them. Each answer is built from FIELDS, a list of what each kind of entry may show, so a
field the list doesn't name stays in graph.json however it got there. And no tool here runs a query or
reads a row: there are four, each a lookup, and each name says so (search, get).

Python 3.9 or newer, standard library only. MCP's stdio transport: one JSON-RPC 2.0 message per line on
stdin, one reply per line on stdout, nothing else on stdout. Everything in graph.json is invented.
"""
import json
import sys
from pathlib import Path

GRAPH = Path(__file__).resolve().parent / "graph.json"
NAME = "context-connector-example"
VERSION = "1.0.0"
# The protocol versions it answers. A client asking for another gets the newest of these, which MCP allows.
PROTOCOLS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
# The most text one answer carries, so a broad search can't fill an agent's context.
ANSWER_CAP = 6_000
SEARCH_LIMIT = 10

# What each kind of entry may show. Anything else in graph.json (profile, sample_values, row_count) is never
# returned: this list, not the file, decides what leaves.
FIELDS = {
    "term": ("name", "kind", "definition", "rules", "synonyms", "not_to_be_confused_with", "owner", "status",
             "source_columns", "updated"),
    "metric": ("name", "kind", "definition", "grain", "rules", "time_zone", "owner", "status", "source_columns",
               "updated"),
    "table": ("name", "kind", "description", "owner", "grain"),
    "column": ("name", "type", "description", "allowed_values"),
}

TOOLS = [
    {
        "name": "search_terms",
        "description": ("Find business terms, metrics and tables whose name, synonyms or description match the "
                        "query. Returns names and one-line summaries. Definitions only: no data values."),
        "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    },
    {
        "name": "get_definition",
        "description": ("The governed definition of a business term or metric: what it means, the rules that "
                        "decide it, its owner, whether it's certified, and the columns it's built from."),
        "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
    },
    {
        "name": "get_table",
        "description": ("A table's description and its columns' names, types, meanings and allowed values. Never "
                        "sample values, profiles or row counts."),
        "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
    },
    {
        "name": "get_lineage",
        "description": ("What a metric, table or table.column is built from (upstream) and what uses it "
                        "(downstream)."),
        "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
    },
]


def key(text):
    return " ".join(str(text or "").lower().replace("_", " ").split())


def load(path=GRAPH):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def shown(entry, kind):
    """entry with only the fields FIELDS lets its kind show, columns included."""
    out = {name: entry[name] for name in FIELDS[kind] if name in entry}
    if kind == "table":
        out["columns"] = [shown(column, "column") for column in entry.get("columns", [])]
    return out


def entries(graph):
    """(kind, entry) for every term, metric and table, in the file's order."""
    for kind, section in (("term", "terms"), ("metric", "metrics"), ("table", "tables")):
        for entry in graph.get(section, []):
            yield kind, entry


def find(graph, name, kinds):
    """The (kind, entry) whose name or a synonym matches name, among kinds, or (None, None)."""
    wanted = key(name)
    for kind, entry in entries(graph):
        if kind in kinds and (key(entry.get("name")) == wanted
                              or wanted in (key(s) for s in entry.get("synonyms", []))):
            return kind, entry
    return None, None


def search_terms(graph, query):
    words = key(query).split()
    if not words:
        return {"error": "query is empty"}
    found = []
    for kind, entry in entries(graph):
        text = key(" ".join([entry.get("name", ""), entry.get("definition", ""), entry.get("description", "")]
                            + entry.get("synonyms", [])))
        if all(word in text for word in words):
            summary = entry.get("definition") or entry.get("description") or ""
            found.append({"name": entry["name"], "kind": kind, "summary": summary.split(". ")[0].rstrip(".") + "."})
    return {"query": query, "matches": found[:SEARCH_LIMIT], "more": max(0, len(found) - SEARCH_LIMIT)}


def get_definition(graph, name):
    kind, entry = find(graph, name, ("term", "metric"))
    if entry is None:
        return {"error": "no term or metric is named {!r}; try search_terms".format(name)}
    return shown(entry, kind)


def get_table(graph, name):
    kind, entry = find(graph, name, ("table",))
    if entry is None:
        return {"error": "no table is named {!r}; try search_terms".format(name)}
    return shown(entry, kind)


def get_lineage(graph, name):
    wanted = key(name)
    for edge in graph.get("lineage", []):
        if key(edge.get("name")) == wanted:
            return {"name": edge["name"], "upstream": list(edge.get("upstream", [])),
                    "downstream": list(edge.get("downstream", []))}
    return {"error": "no lineage is recorded for {!r}".format(name)}


HANDLERS = {"search_terms": (search_terms, "query"), "get_definition": (get_definition, "name"),
            "get_table": (get_table, "name"), "get_lineage": (get_lineage, "name")}


def call(graph, tool, arguments):
    """(text, is_error) for one tool call. A name or arguments of the wrong type is an error answer, never a crash."""
    if not isinstance(tool, str) or tool not in HANDLERS:
        return "no tool is named {!r}".format(tool)[:200], True
    if arguments is not None and not isinstance(arguments, dict):
        return "{}'s arguments must be an object".format(tool), True
    handler, field = HANDLERS[tool]
    value = (arguments or {}).get(field)
    if not isinstance(value, str):
        return "{} needs a string {!r}".format(tool, field), True
    answer = handler(graph, value)
    text = json.dumps(answer, indent=2, ensure_ascii=False)
    if len(text) > ANSWER_CAP:
        text = text[:ANSWER_CAP] + "\n[cut at {} characters]".format(ANSWER_CAP)
    return text, "error" in answer


def reply(message, graph):
    """The JSON-RPC reply to one message, or None for a notification."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "not a JSON-RPC 2.0 request"}}
    method, ident = message.get("method"), message.get("id")
    if "id" not in message:
        return None  # notifications/initialized and the like want no answer
    params = message.get("params") or {}
    if not isinstance(params, dict):
        return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32602, "message": "params must be an object"}}
    if method == "initialize":
        asked = params.get("protocolVersion")
        result = {"protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[-1],
                  "capabilities": {"tools": {"listChanged": False}},
                  "serverInfo": {"name": NAME, "version": VERSION},
                  "instructions": "Definitions only. Look up what a business term, metric or table means before "
                                  "you assume it. Nothing here returns data values."}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        text, failed = call(graph, params.get("name"), params.get("arguments"))
        result = {"content": [{"type": "text", "text": text}], "isError": failed}
    else:
        return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": "no method {!r}".format(method)}}
    return {"jsonrpc": "2.0", "id": ident, "result": result}


def serve(stdin, stdout, graph):
    for line in stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except ValueError:
            answer = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "not JSON"}}
        else:
            try:
                answer = reply(message, graph)
            except Exception:  # noqa: BLE001 (one bad request answers an error; the server keeps serving)
                ident = message.get("id") if isinstance(message, dict) else None
                answer = {"jsonrpc": "2.0", "id": ident, "error": {"code": -32603, "message": "internal error"}}
        if answer is not None:
            stdout.write(json.dumps(answer, ensure_ascii=False) + "\n")
            stdout.flush()


def main(argv):
    graph = load()
    if len(argv) >= 2 and argv[0] == "--call":
        text, failed = call(graph, argv[1], json.loads(argv[2]) if len(argv) > 2 else {})
        print(text)
        return 1 if failed else 0
    if argv:
        print(__doc__.strip().splitlines()[0], file=sys.stderr)
        print("usage: server.py [--call TOOL 'JSON arguments']", file=sys.stderr)
        return 2
    serve(sys.stdin, sys.stdout, graph)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
