#!/usr/bin/env python3
"""Write Grafana's provisioning files from the SQL in queries/ (SPEC-004 REQ-022).

    python3 examples/usage-store/render.py           # write them
    python3 examples/usage-store/render.py --check   # change nothing, exit 1 if any is out of date

The SQL files are the one copy: the data sources' init SQL is views.sql (and views-detailed.sql for the
owner's), each dashboard panel's query is an rq-N.sql, an activity-*.sql or a health-*.sql, and each alert rule's query is an alert-*.sql. This
writes them into the files Grafana reads at start, so a fresh Grafana comes up with all of them, and
tests/test_usage_store.py fails when one is stale.

${USAGE_ROOT} and ${USAGE_INIT} stay as they are: Grafana fills them from its environment when it reads the
files, the folder or bucket the store is in, and the SQL a bucket needs first. Nothing here names a store.
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUERIES = HERE / "queries"
GRAFANA = HERE / "grafana"
PLUGIN = "motherduck-duckdb-datasource"
GENERAL, DETAILED = "usage", "usage-detailed"
TABLE, SERIES = 1, 0  # the plugin's query formats: a time series turns long rows into a series per label

PANELS = [
    ("rq-1.sql", "RQ-1 Skills, agents and commands used", GENERAL),
    ("rq-2.sql", "RQ-2 Cost of a pull request, by project and agent", GENERAL),
    ("rq-3.sql", "RQ-3 Fix rounds by agent, reviewer and factory version", GENERAL),
    ("rq-4.sql", "RQ-4 Guard refusals and asks", GENERAL),
    ("rq-5.sql", "RQ-5 Nodes and their loops", GENERAL),
    ("rq-7.sql", "RQ-7 All-in cost of an issue that reached a pull request, by project", GENERAL),
]
DETAILED_PANELS = [("rq-6.sql", "RQ-6 Shell commands agents ran", DETAILED)]

# The activity dashboard: when the loop works, and on what, as bar charts and a list of runs. Each is (query file,
# title, panel type, the label that splits its bars into stacked series or None, x, y, width, height, extra
# panel settings). The loop writes a run's start in its node's own clock with no time zone, so the dashboard
# shows times in UTC, which leaves them as written.
ACTIVITY_PANELS = [
    ("activity-runs-per-hour.sql", "Loop runs started each hour, by project", "timeseries", "project",
     0, 0, 24, 9, {}),
    ("activity-hour-of-day.sql", "Average loop runs by hour of day, on each node's clock", "barchart", None,
     0, 9, 14, 9, {}),
    ("activity-tokens-per-day.sql", "Tokens each day, by project", "timeseries", "project", 14, 9, 10, 9, {}),
    ("activity-prs-by-project.sql", "Pull requests the loop opened, and where each ended up, by project",
     "barchart", None, 0, 18, 10, 9, {"xfield": "project", "decimals": 0, "values": True, "stacked": True,
                                      "rotate": True,
                                      "colors": {"merged": "green", "closed": "red", "still open": "blue",
                                                 "not checked": "text"}}),
    ("activity-last-week.sql", "Last 7 days, loop runs each hour by node", "timeseries", "node", 10, 18, 14, 9,
     {"timeFrom": "7d"}),
    ("activity-work-done.sql", "Work done: each run, newest first", "table", None, 0, 27, 24, 16, {}),
]
ACTIVITY_NOTE = ("Times are each node's own clock, as the loop wrote them. The Project picker at the top narrows "
                 "every panel to the projects chosen, and each panel counts only the runs in its time range.")

# The activity board's picker: every activity query reads loop_runs, and render.py narrows that one view to the
# chosen projects and the panel's time range, so each SQL file still runs unchanged in DuckDB.
PROJECT_PICK = ("(SELECT * FROM loop_runs WHERE coalesce(project, 'factory') IN (${project:sqlstring}) "
                "AND $__timeFilter(CAST(started AS TIMESTAMP)))")
PROJECTS = "SELECT DISTINCT coalesce(project, 'factory') AS project FROM loop_runs ORDER BY 1"
# A query that reads loop_prs narrows it the same way.
PRS_PICK = "(SELECT * FROM loop_prs WHERE project IN (${project:sqlstring}))"
# The health board's step timeline reads loop_steps and loop_beats: its steps narrowed to the chosen projects and to
# those that end in the panel's time range, so a step that began before the range still shows, and its live steps
# to the loops whose label is a chosen project.
STEPS_PICK = ("(SELECT * FROM loop_steps WHERE project IN (${project:sqlstring}) "
              "AND $__timeFilter(\"end\"))")
BEATS_PICK = "(SELECT * FROM loop_beats WHERE label IN (${project:sqlstring}))"
PICKS = {"loop_runs": PROJECT_PICK, "loop_prs": PRS_PICK, "loop_steps": STEPS_PICK, "loop_beats": BEATS_PICK}
PICKED = re.compile(r"FROM (loop_runs|loop_prs|loop_steps|loop_beats)\b")

# The health dashboard: what's failing now, what each loop worked on step by step, and the runs that failed before.
# The five SQL panels are as in ACTIVITY_PANELS. Past alerts aren't here: Grafana 13 keeps each rule's history without a link to a dashboard,
# so no panel can list it. Each rule's own History tab, under Alerting, has it.
HEALTH = "factory-health"
HEALTH_PANELS = [
    ("health-nodes.sql", "Nodes now", "table", None, 0, 0, 24, 6, {}),
    ("health-loops.sql", "Loops now: what each is working on", "table", None, 0, 6, 24, 10,
     {"links": {"issue": "issues", "pr": "pull"}, "hide": ["repo"],
      "widths": {"state": 90, "step": 100, "round": 70, "issue": 80, "pr": 80, "minutes_on_step": 130,
                 "waiting": 80}}),
    ("health-timeline.sql", "Step timeline: what each node's loop worked on, step by step", "state-timeline", None,
     0, 16, 24, 10, {"lanes": "lane", "colors": {"SHAPE": "purple", "BUILD": "blue", "TEST": "yellow",
                                                 "VALIDATE": "orange", "SCALE": "green"}}),
    ("health-failures-per-day.sql", "Runs that didn't open a pull request, each day, by outcome", "timeseries",
     "outcome", 0, 33, 24, 8, {"colors": {"blocked": "red", "stopped": "orange", "skipped": "text",
                                          "no-gain": "blue"}}),
    ("health-failed-runs.sql", "Runs that didn't open a pull request, newest first", "table", None, 0, 41, 24, 10,
     {}),
]
HEALTH_NOTE = ("Nodes and loops are as of each node's latest heartbeat. An issue's and a pull request's number "
               "open it on GitHub. Run times are each node's own clock.")
TIMELINE_NOTE = ("A lane for each node and loop, showing the step it was at and the issue, such as BUILD #12, "
                 "colored by step. A lane is empty while its loop is idle, and where two issues overlap it shows "
                 "the step that began last. The step a live loop is at now runs to its node's latest heartbeat. "
                 "Finished steps are each node's own clock and the live step is UTC, so on a node outside UTC the "
                 "live step sits apart from the ones before it. The Project picker narrows the lanes to the "
                 "projects chosen, and a step shows if it ended inside the time range.")

# The nodes board: a box for each node, saying what it and each of its loops is doing now. nodes-boxes.sql has a row for
# each line of every node's box, and each box reads its own node's rows: the Node picker repeats the panel, and
# NODE_PICKED narrows the query's sources to the one node the box is for.
FLOOR = "factory-nodes"
NODES = "SELECT DISTINCT node FROM heartbeats ORDER BY 1"
NODE_PICKED = re.compile(r"FROM (heartbeats|loop_beats|loop_runs)\b")
FLOOR_NOTE = ("A box for each node, as of its latest heartbeat: its status, what each of its loops is doing (the step, "
              "issue and round, and how long it has been at that step), the issues waiting, its runs and pull requests "
              "over the last 7 days, its Claude plan, and when it last reported. A node that hasn't reported for 30 "
              "minutes is silent. Factory health has the same loops as a table, with links to GitHub.")
# A box's line colors, by what its value starts with: the status, then a loop's step or state.
FLOOR_COLORS = [("^🔴", "red"), ("^🟢", "green"), ("^⚪", "text"), ("^died$", "red"),
                ("^(SHAPE|BUILD|TEST|VALIDATE|SCALE) ", "blue")]

ALERTS = [
    ("alert-silent-node.sql", "usage-silent-node", "A node stopped sending heartbeats", "minutes_silent", 30),
    ("alert-budget.sql", "usage-budget", "A run passed 80% of its token budget", "percent_of_budget", 80),
    ("alert-dead-loop.sql", "usage-dead-loop", "A loop died while its machine still reports", "stopped", 0),
]


def sql(name):
    return (QUERIES / name).read_text(encoding="utf-8").strip()


def quoted(text, indent):
    """A YAML block scalar of text, indented."""
    pad = " " * indent
    return "|\n" + "\n".join(pad + line if line else "" for line in text.splitlines())


def datasource(uid, name, files, default):
    init = "${USAGE_INIT}\n" + "\n\n".join(sql(f) for f in list(files) + ["lock.sql"])
    return ("apiVersion: 1\n\ndatasources:\n"
            "  - name: {}\n    uid: {}\n    type: {}\n    access: proxy\n    isDefault: {}\n    editable: false\n"
            "    jsonData:\n      path: ''\n      initSql: {}\n").format(name, uid, PLUGIN, "true" if default else "false",
                                                                     quoted(init, 8))


def dashboard(uid, title, panels):
    out = []
    for i, (name, panel_title, ds) in enumerate(panels):
        out.append({"id": i + 1, "type": "table", "title": panel_title,
                    "gridPos": {"h": 9, "w": 12, "x": (i % 2) * 12, "y": (i // 2) * 9},
                    "datasource": {"type": PLUGIN, "uid": ds},
                    "targets": [{"refId": "A", "datasource": {"type": PLUGIN, "uid": ds}, "rawSql": sql(name),
                                 "format": TABLE, "editorMode": "code", "rawQuery": True}]})
    return json.dumps({"uid": uid, "title": title, "editable": False, "schemaVersion": 39, "time":
                       {"from": "now-30d", "to": "now"}, "panels": out, "tags": ["sanvio-factory", "usage"]},
                      indent=2) + "\n"


def target(name, ds, fmt, picked=False):
    text = sql(name)
    if picked:
        assert "FROM loop_runs" in text or "FROM loop_steps" in text, name + " reads neither loop_runs nor loop_steps"
        # One pass, so a pick's own FROM is never narrowed again.
        text = PICKED.sub(lambda found: "FROM " + PICKS[found.group(1)], text)
    return {"refId": "A", "datasource": {"type": PLUGIN, "uid": ds}, "rawSql": text, "format": fmt,
            "editorMode": "code", "rawQuery": True}


def chart(pid, spec, note, picked=False):
    """One SQL panel: a table, a bar chart, or bars over time split into a stacked series per label. picked
    narrows its runs to the board's Project picker and the panel's time range."""
    name, title, kind, series_by, x, y, w, h, extra = spec
    extra = dict(extra)
    xfield = extra.pop("xfield", "hour")  # a bar chart's category column
    decimals = extra.pop("decimals", 1)
    values = extra.pop("values", False)  # print each bar's value on it
    stacked = extra.pop("stacked", False)  # a bar chart's series stacked in one bar, not side by side
    rotate = extra.pop("rotate", False)  # a bar chart's category names upright, so long ones don't overlap
    colors = extra.pop("colors", {})  # a fixed color for a series, by its name
    links = extra.pop("links", {})  # a column whose value opens that GitHub issue or pull request, by the row's repo
    hide = extra.pop("hide", [])  # columns a link needs but nobody needs to read
    widths = extra.pop("widths", {})  # narrow columns, by name, so the table's width goes to the rest
    lanes = extra.pop("lanes", None)  # a state timeline's column that names each of its rows
    fmt = SERIES if series_by else TABLE  # a state timeline is a table: a series format turns its text into labels
    panel = {"id": pid, "type": kind, "title": title, "description": note,
             "gridPos": {"h": h, "w": w, "x": x, "y": y}, "datasource": {"type": PLUGIN, "uid": GENERAL},
             "targets": [target(name, GENERAL, fmt, picked)]}
    if kind == "barchart":
        panel["fieldConfig"] = {"defaults": {"unit": "short", "decimals": decimals}, "overrides": [
            {"matcher": {"id": "byName", "options": series}, "properties": [
                {"id": "color", "value": {"mode": "fixed", "fixedColor": color}}]}
            for series, color in sorted(colors.items())]}
        panel["options"] = {"xField": xfield, "orientation": "vertical",
                            "showValue": ("auto" if stacked else "always") if values else "never",
                            "stacking": "normal" if stacked else "none", "groupWidth": 0.8, "barWidth": 0.9,
                            "xTickLabelRotation": -90 if rotate else 0, "xTickLabelMaxLength": 24,
                            "legend": {"showLegend": True, "placement": "bottom"}}
    elif kind == "table":
        panel["fieldConfig"] = {"defaults": {}, "overrides": [
            {"matcher": {"id": "byName", "options": column}, "properties": [{"id": "links", "value": [
                {"title": "Open on GitHub", "targetBlank": True,
                 "url": "https://github.com/${__data.fields.repo}/%s/${__value.raw}" % path}]}]}
            for column, path in sorted(links.items())] + [
            {"matcher": {"id": "byName", "options": column}, "properties": [{"id": "custom.hidden", "value": True}]}
            for column in hide] + [
            {"matcher": {"id": "byName", "options": column}, "properties": [{"id": "custom.width", "value": width}]}
            for column, width in sorted(widths.items())]}
        panel["options"] = {"showHeader": True, "cellHeight": "sm"}
    elif kind == "state-timeline":
        # One row for each lane: partitionByValues splits the long table on it, and each row is named by its lane.
        # Each state's color comes from the step it starts with, and its text stays as it is, such as BUILD #12.
        panel["transformations"] = [{"id": "partitionByValues", "options": {
            "fields": [lanes], "keepFields": False, "naming": {"asLabels": True}}}]
        panel["fieldConfig"] = {"defaults": {"custom": {"fillOpacity": 80, "lineWidth": 0}, "mappings": [
            {"type": "regex", "options": {"pattern": "/^%s( |$)/" % state, "result": {"color": color, "index": i}}}
            for i, (state, color) in enumerate(colors.items())]}, "overrides": [
            {"matcher": {"id": "byType", "options": "string"}, "properties": [
                {"id": "displayName", "value": "${__field.labels.%s}" % lanes}]}]}
        panel["options"] = {"mergeValues": False, "showValue": "auto", "alignValue": "left", "rowHeight": 0.9,
                            "legend": {"showLegend": False}, "tooltip": {"mode": "single"}}
    else:
        panel["fieldConfig"] = {"defaults": {"unit": "short", "custom": {
            "drawStyle": "bars", "fillOpacity": 80, "lineWidth": 1, "barAlignment": 0, "showPoints": "never",
            "stacking": {"mode": "normal" if series_by else "none", "group": "A"}}}, "overrides": []}
        if series_by:  # name each series by its label alone, not "tokens {project=...}"
            panel["fieldConfig"]["overrides"] = [{"matcher": {"id": "byType", "options": "number"},
                                                  "properties": [{"id": "displayName",
                                                                  "value": "${__field.labels.%s}" % series_by}]}]
            panel["fieldConfig"]["overrides"] += [
                {"matcher": {"id": "byName", "options": series}, "properties": [
                    {"id": "color", "value": {"mode": "fixed", "fixedColor": color}}]}
                for series, color in sorted(colors.items())]
        panel["options"] = {"legend": {"showLegend": bool(series_by), "placement": "bottom"},
                            "tooltip": {"mode": "multi" if series_by else "single"}}
    panel.update(extra)
    return panel


def board(uid, title, panels, time_from="now-90d", variables=()):
    out = {"uid": uid, "title": title, "editable": False, "schemaVersion": 39, "timezone": "utc",
           "time": {"from": time_from, "to": "now"}, "panels": panels, "tags": ["sanvio-factory", "usage"]}
    if variables:
        out["templating"] = {"list": list(variables)}
    return json.dumps(out, indent=2) + "\n"


def project_picker():
    """Every project with a run, all chosen to start with. The DuckDB plugin takes a variable's query as the SQL
    text itself, not as a query object."""
    return {"name": "project", "label": "Project", "type": "query", "datasource": {"type": PLUGIN, "uid": GENERAL},
            "query": PROJECTS, "definition": PROJECTS, "refresh": 2, "multi": True, "includeAll": True, "sort": 1,
            "current": {"selected": True, "text": ["All"], "value": ["$__all"]}, "options": []}


def activity():
    return board("factory-activity", "Factory activity",
                 [chart(i + 1, spec, ACTIVITY_NOTE, picked=True) for i, spec in enumerate(ACTIVITY_PANELS)],
                 variables=[project_picker()])


def health():
    nodes, loops, steps, timeline, failed = HEALTH_PANELS
    # The step timeline is id 6, so the panels before it keep their ids and their links.
    panels = [chart(1, nodes, HEALTH_NOTE), chart(2, loops, HEALTH_NOTE), chart(6, steps, TIMELINE_NOTE, picked=True),
              {"id": 3, "type": "alertlist", "title": "Alerts now: firing, pending or in error",
               "description": "Each alert's past firings are in its History tab, under Alerting.",
               "gridPos": {"h": 7, "w": 24, "x": 0, "y": 26},
               "options": {"viewMode": "list", "groupMode": "default", "maxItems": 20, "sortOrder": 1,
                           "dashboardAlerts": False, "showInstances": True, "folder": "", "alertName": "",
                           "stateFilter": {"firing": True, "pending": True, "error": True, "noData": True,
                                           "normal": False}}},
              chart(4, timeline, HEALTH_NOTE), chart(5, failed, HEALTH_NOTE)]
    return board(HEALTH, "Factory health", panels, "now-30d", variables=[project_picker()])


def floor():
    text = NODE_PICKED.sub(lambda found: "FROM (SELECT * FROM {} WHERE node IN (${{node:sqlstring}}))".format(
        found.group(1)), sql("nodes-boxes.sql"))
    # A table with no header, so every line is the same height however many a box has: its line on the left, its
    # value on the right, and the whole row colored by what the value starts with.
    colors = [{"type": "regex", "options": {"pattern": "/%s/" % pattern, "result": {"color": color, "index": i}}}
              for i, (pattern, color) in enumerate(FLOOR_COLORS)]
    # 14 grid rows hold 12 lines before the box scrolls: a status, the summary lines and a stopped count, and room
    # for five loops running or dead.
    box = {"id": 1, "type": "table", "title": "$node", "description": FLOOR_NOTE,
           "gridPos": {"h": 14, "w": 8, "x": 0, "y": 0}, "repeat": "node", "repeatDirection": "h", "maxPerRow": 3,
           "datasource": {"type": PLUGIN, "uid": GENERAL},
           "targets": [{"refId": "A", "datasource": {"type": PLUGIN, "uid": GENERAL}, "rawSql": text,
                        "format": TABLE, "editorMode": "code", "rawQuery": True}],
           "fieldConfig": {"defaults": {"custom": {"align": "left"}}, "overrides": [
               # The line's name narrow, so the value, the longer of the two, gets the rest of the box.
               {"matcher": {"id": "byName", "options": "line"}, "properties": [{"id": "custom.width", "value": 140}]},
               {"matcher": {"id": "byName", "options": "value"}, "properties": [
                   {"id": "custom.align", "value": "right"},
                   {"id": "color", "value": {"mode": "thresholds"}},
                   {"id": "thresholds", "value": {"mode": "absolute",
                                                  "steps": [{"color": "transparent", "value": None}]}},
                   {"id": "mappings", "value": colors},
                   {"id": "custom.cellOptions", "value": {"type": "color-background", "mode": "basic",
                                                          "applyToRow": True}}]}] + [
               {"matcher": {"id": "byName", "options": column}, "properties": [{"id": "custom.hidden", "value": True}]}
               for column in ("node", "n")]},
           "options": {"showHeader": False, "cellHeight": "sm", "footer": {"show": False}}}
    picker = {"name": "node", "label": "Node", "type": "query", "datasource": {"type": PLUGIN, "uid": GENERAL},
              "query": NODES, "definition": NODES, "refresh": 2, "multi": True, "includeAll": True, "sort": 1,
              "current": {"selected": True, "text": ["All"], "value": ["$__all"]}, "options": []}
    out = json.loads(board(FLOOR, "Factory nodes", [box], "now-7d", variables=[picker]))
    out["refresh"] = "1m"
    out["links"] = [{"title": "Factory health", "type": "link", "url": "/d/factory-health", "icon": "dashboard"}]
    return json.dumps(out, indent=2) + "\n"


def rules():
    lines = ["apiVersion: 1", "", "groups:", "  - orgId: 1", "    name: usage", "    folder: Factory usage",
             "    interval: 1m", "    rules:"]
    for name, uid, title, column, threshold in ALERTS:
        lines += [
            "      - uid: {}".format(uid), "        title: {}".format(title), "        condition: C",
            "        for: 0s", "        noDataState: OK", "        execErrState: Error",
            "        annotations:", "          summary: {} ({} over {})".format(title, column, threshold),
            "        data:",
            "          - refId: A", "            datasourceUid: {}".format(GENERAL),
            "            relativeTimeRange: {from: 600, to: 0}", "            model:",
            "              refId: A", "              format: {}".format(TABLE), "              rawQuery: true",
            "              editorMode: code", "              rawSql: " + quoted(sql(name), 16),
            "          - refId: B", "            datasourceUid: __expr__", "            model:",
            "              refId: B", "              type: reduce", "              expression: A",
            "              reducer: last",
            "          - refId: C", "            datasourceUid: __expr__", "            model:",
            "              refId: C", "              type: threshold", "              expression: B",
            "              conditions:", "                - evaluator: {{type: gt, params: [{}]}}".format(threshold),
        ]
    return "\n".join(lines) + "\n"


CONTACT = """apiVersion: 1

# Where alerts go: a webhook whose address Grafana reads from USAGE_ALERT_WEBHOOK in its environment, never
# from this file. In the cloud the task reads it from the secret store by name. Each node's or run's alert is
# its own notification (group_by '...'), sent once, then once more when it resolves, and not again while it
# stays firing (REQ-015): repeat_interval is a year.
contactPoints:
  - orgId: 1
    name: usage-alerts
    receivers:
      - uid: usage-webhook
        type: webhook
        settings:
          url: ${USAGE_ALERT_WEBHOOK}
          httpMethod: POST

policies:
  - orgId: 1
    receiver: usage-alerts
    group_by: ['...']
    group_wait: 0s
    group_interval: 1m
    repeat_interval: 8760h
"""

DASHBOARD_PROVIDER = """apiVersion: 1

providers:
  - name: {name}
    folder: Factory usage
    type: file
    disableDeletion: true
    allowUiUpdates: false
    options:
      path: {path}
"""


def files():
    """Every file this writes, by path, with what it should hold."""
    return {
        GRAFANA / "provisioning" / "datasources" / "usage.yaml": datasource(GENERAL, "Usage", ["views.sql"], True),
        GRAFANA / "provisioning" / "dashboards" / "usage.yaml": DASHBOARD_PROVIDER.format(name="usage", path="/etc/grafana/dashboards"),
        GRAFANA / "provisioning" / "alerting" / "rules.yaml": rules(),
        GRAFANA / "provisioning" / "alerting" / "contact.yaml": CONTACT,
        GRAFANA / "dashboards" / "usage.json": dashboard("factory-usage", "Factory usage", PANELS),
        GRAFANA / "dashboards" / "activity.json": activity(),
        GRAFANA / "dashboards" / "health.json": health(),
        GRAFANA / "dashboards" / "nodes.json": floor(),
        GRAFANA / "local" / "datasources" / "detailed.yaml":
            datasource(DETAILED, "Usage, detailed", ["views.sql", "views-detailed.sql"], False),
        GRAFANA / "local" / "dashboards" / "usage.yaml": DASHBOARD_PROVIDER.format(name="usage-detailed", path="/etc/grafana/local-dashboards"),
        GRAFANA / "local" / "dashboards" / "detailed.json":
            dashboard("factory-usage-detailed", "Factory usage, detailed", DETAILED_PANELS),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="change nothing; exit 1 if any file is stale")
    args = parser.parse_args(argv)
    stale = []
    for path, text in files().items():
        current = path.read_text(encoding="utf-8") if path.is_file() else None
        if current == text:
            continue
        stale.append(path)
        if not args.check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    for path in stale:
        print(("stale: " if args.check else "wrote: ") + str(path.relative_to(HERE)))
    return 1 if args.check and stale else 0


if __name__ == "__main__":
    sys.exit(main())
