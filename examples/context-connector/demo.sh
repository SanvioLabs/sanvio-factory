#!/bin/sh
# Before and after: the same ticket worked twice by Claude Code, once with no context connector and once
# with server.py's four lookup tools. It starts two short real sessions, so it uses some model tokens, on
# whatever plan claude is signed in with. Everything it reads is invented.
#
#   sh examples/context-connector/demo.sh            # sonnet
#   sh examples/context-connector/demo.sh haiku      # any model alias claude takes
#
# Each run works in a fresh temp folder holding only ticket.md and schema.sql, so the "before" agent can't
# find graph.json by looking around, and the connector's config sits outside that folder.
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
MODEL=${1:-sonnet}
WORK=$(mktemp -d)
CONFIG=$(mktemp)
trap 'rm -rf "$WORK" "$CONFIG"' EXIT INT TERM

cp "$HERE/ticket.md" "$HERE/schema.sql" "$WORK/"
python3 - "$HERE/server.py" "$CONFIG" <<'PY'
import json, sys
json.dump({"mcpServers": {"context": {"command": "python3", "args": [sys.argv[1]]}}}, open(sys.argv[2], "w"))
PY

PROMPT='Read ticket.md and schema.sql. Write the SQL that computes active_customers for one week, as of a parameter :week_end. Reply with the SQL, then one line starting "Definition used:" saying what you counted as an active customer and where that definition came from.'
TOOLS="mcp__context__search_terms,mcp__context__get_definition,mcp__context__get_table,mcp__context__get_lineage"

cd "$WORK"
echo "== Before: no context connector =="
claude -p --model "$MODEL" --strict-mcp-config --tools "Read" --max-turns 6 "$PROMPT" < /dev/null
echo
echo "== After: with the context connector =="
claude -p --model "$MODEL" --strict-mcp-config --mcp-config "$CONFIG" --tools "Read" \
  --allowedTools "Read,$TOOLS" --max-turns 10 "$PROMPT" < /dev/null
