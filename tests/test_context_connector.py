"""Run with: python3 -m unittest tests.test_context_connector

The context connector example in examples/context-connector/: an MCP server that answers what a company's
words mean and never returns its data. All the data here is invented.
"""
import io
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "context-connector"
sys.path.insert(0, str(EXAMPLE))
sys.path.insert(0, str(ROOT / ".claude" / "hooks"))
import server  # noqa: E402 (the imports need those folders on the path first)
import guard  # noqa: E402 (same reason)

GRAPH = server.load()
DATA_FIELDS = ("profile", "sample_values", "row_count")


def leaks(graph):
    """Every string a tool must never return: the names of a catalog's data-bearing fields, and every value
    under them, found anywhere in graph.json. Key names inside a profile (distinct, null_fraction) are plain
    words a definition can use, so only their values count."""
    found = set()

    def walk(node, inside):
        if isinstance(node, dict):
            for name, value in node.items():
                data = inside or name in DATA_FIELDS
                if name in DATA_FIELDS:
                    found.add(name)
                walk(value, data)
                if name == "row_count":
                    found.add(str(value))
        elif isinstance(node, list):
            for item in node:
                walk(item, inside)
        elif inside and isinstance(node, (str, int, float)) and not isinstance(node, bool):
            found.add(str(node))

    walk(graph, False)
    return found


def every_call(graph):
    """(tool, arguments) for a call on every name the graph holds, and a search for every word in it."""
    calls = []
    for kind, entry in server.entries(graph):
        tool = "get_table" if kind == "table" else "get_definition"
        calls.append((tool, {"name": entry["name"]}))
        for word in server.key(entry["name"]).split():
            calls.append(("search_terms", {"query": word}))
        for column in entry.get("columns", []):
            calls.append(("get_lineage", {"name": "{}.{}".format(entry["name"], column["name"])}))
            calls.append(("search_terms", {"query": column["name"]}))
    for edge in graph.get("lineage", []):
        calls.append(("get_lineage", {"name": edge["name"]}))
    return calls


def session(*messages):
    """What serve() writes for these messages, one parsed reply per line."""
    out = io.StringIO()
    server.serve(io.StringIO("".join(m if isinstance(m, str) else json.dumps(m) + "\n" for m in messages)), out,
                 GRAPH)
    return [json.loads(line) for line in out.getvalue().splitlines()]


class DefinitionsOnly(unittest.TestCase):
    def test_the_graph_holds_data_bearing_fields_for_the_test_to_find(self):
        """Without them in graph.json the next test would pass on nothing."""
        found = leaks(GRAPH)
        for name in ("profile", "sample_values", "row_count", "cus_7Q2M", "48211"):
            self.assertIn(name, found)

    def test_no_tool_returns_a_profile_a_sample_value_or_a_row_count(self):
        forbidden = leaks(GRAPH)
        calls = every_call(GRAPH)
        self.assertGreater(len(calls), 30)
        for tool, arguments in calls:
            text, _ = server.call(GRAPH, tool, arguments)
            for word in forbidden:
                self.assertNotIn(word, text, "{} {} returned {!r}".format(tool, arguments, word))

    def test_a_field_the_list_does_not_name_never_leaves(self):
        graph = json.loads(json.dumps(GRAPH))
        graph["terms"][0]["internal_note"] = "planted-secret-note"
        graph["tables"][0]["columns"][0]["histogram"] = "planted-histogram"
        for tool, arguments in every_call(graph):
            text, _ = server.call(graph, tool, arguments)
            self.assertNotIn("planted-", text)

    def test_every_tool_is_a_lookup_the_guard_reads_as_a_plain_read(self):
        """guard.py lets an MCP tool run unasked only when its name reads as a read and not as a change."""
        names = [tool["name"] for tool in server.TOOLS]
        self.assertEqual(names, ["search_terms", "get_definition", "get_table", "get_lineage"])
        for name in names:
            self.assertTrue(guard.READ_VERBS.search(name), name)
            self.assertFalse(guard.WRITE_VERBS.search(name), name)

    def test_no_tool_takes_a_query_language(self):
        for tool in server.TOOLS:
            for field in tool["inputSchema"]["properties"]:
                self.assertNotIn(field, ("sql", "statement", "expression"))


class Answers(unittest.TestCase):
    def test_the_definition_carries_the_rules_the_ticket_needs(self):
        text, failed = server.call(GRAPH, "get_definition", {"name": "Active Customer"})
        self.assertFalse(failed)
        answer = json.loads(text)
        self.assertEqual(answer["status"], "certified")
        rules = " ".join(answer["rules"])
        for needed in ("90 days", "wholesale", "is_internal", "shipped", "America/Los_Angeles"):
            self.assertIn(needed, rules)

    def test_a_synonym_finds_the_term(self):
        text, failed = server.call(GRAPH, "get_definition", {"name": "active buyer"})
        self.assertFalse(failed)
        self.assertEqual(json.loads(text)["name"], "active customer")

    def test_search_finds_the_term_and_the_metric(self):
        text, _ = server.call(GRAPH, "search_terms", {"query": "active"})
        names = [match["name"] for match in json.loads(text)["matches"]]
        self.assertEqual(names, ["active customer", "active_customers"])

    def test_an_unknown_name_is_an_error_pointing_at_search(self):
        text, failed = server.call(GRAPH, "get_definition", {"name": "churn"})
        self.assertTrue(failed)
        self.assertIn("search_terms", text)

    def test_a_missing_or_wrong_argument_is_an_error(self):
        self.assertTrue(server.call(GRAPH, "get_table", {})[1])
        self.assertTrue(server.call(GRAPH, "get_table", {"name": 3})[1])
        self.assertTrue(server.call(GRAPH, "run_query", {"name": "orders"})[1])

    def test_an_answer_is_cut_at_the_cap(self):
        graph = json.loads(json.dumps(GRAPH))
        graph["terms"][0]["definition"] = "x" * (server.ANSWER_CAP * 2)
        text, _ = server.call(graph, "get_definition", {"name": "active customer"})
        self.assertLess(len(text), server.ANSWER_CAP + 100)
        self.assertIn("[cut at", text)


class Protocol(unittest.TestCase):
    def test_a_handshake_lists_the_four_tools(self):
        replies = session(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
             "params": {"name": "get_table", "arguments": {"name": "orders"}}})
        self.assertEqual([r["id"] for r in replies], [1, 2, 3])  # the notification got no reply
        self.assertEqual(replies[0]["result"]["protocolVersion"], "2025-06-18")
        self.assertIn("tools", replies[0]["result"]["capabilities"])
        self.assertEqual(len(replies[1]["result"]["tools"]), 4)
        self.assertFalse(replies[2]["result"]["isError"])
        self.assertIn("customer_id", replies[2]["result"]["content"][0]["text"])

    def test_an_unknown_protocol_version_gets_the_newest_it_knows(self):
        reply = session({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "1999"}})
        self.assertEqual(reply[0]["result"]["protocolVersion"], server.PROTOCOLS[-1])

    def test_bad_input_gets_the_json_rpc_errors(self):
        replies = session("not json\n", {"jsonrpc": "2.0", "id": 4, "method": "resources/list"},
                          {"id": 5, "method": "ping"}, "\n", {"jsonrpc": "2.0", "id": 6, "method": "ping"})
        self.assertEqual(replies[0]["error"]["code"], -32700)
        self.assertEqual(replies[1]["error"]["code"], -32601)
        self.assertEqual(replies[2]["error"]["code"], -32600)
        self.assertEqual(replies[3], {"jsonrpc": "2.0", "id": 6, "result": {}})

    def test_a_malformed_request_answers_an_error_and_the_server_keeps_serving(self):
        # review-spec R13: one bad message used to end the process, and every later lookup with it.
        replies = session({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "get_definition",
                                                                                          "arguments": "x"}},
                          {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": ["get_table"]}},
                          {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": "x"},
                          {"jsonrpc": "2.0", "id": 4, "method": "initialize", "params": [1]},
                          {"jsonrpc": "2.0", "id": 5, "method": "ping"})
        self.assertTrue(replies[0]["result"]["isError"])
        self.assertTrue(replies[1]["result"]["isError"])
        self.assertEqual(replies[2]["error"]["code"], -32602)
        self.assertEqual(replies[3]["error"]["code"], -32602)
        self.assertEqual(replies[4], {"jsonrpc": "2.0", "id": 5, "result": {}})


class Example(unittest.TestCase):
    def test_the_session_config_starts_this_server_and_nothing_else(self):
        config = json.loads((EXAMPLE / "mcp-config.json").read_text())
        self.assertEqual(list(config["mcpServers"]), ["context"])
        self.assertEqual(config["mcpServers"]["context"]["args"], ["examples/context-connector/server.py"])

    def test_the_demo_gives_the_before_run_no_connector(self):
        lines = [line for line in (EXAMPLE / "demo.sh").read_text().splitlines() if line.startswith("claude ")]
        self.assertEqual(len(lines), 2)
        self.assertNotIn("--mcp-config", lines[0])
        self.assertIn("--strict-mcp-config", lines[0])
        self.assertIn("--mcp-config", lines[1])

    def test_the_example_is_not_in_the_repos_own_mcp_config(self):
        """check_setup.py warns on a server Approved tools doesn't list, so the example stays out of it."""
        for name in (".mcp.json", ".claude/settings.json"):
            path = ROOT / name
            if path.is_file():
                self.assertNotIn("context-connector", path.read_text())


if __name__ == "__main__":
    unittest.main()
