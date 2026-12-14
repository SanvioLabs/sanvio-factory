-- Nodes: each node now, as the lines of its box on the Factory nodes board, from its latest heartbeat. A row for
-- each line, in order (n): its status, then a line for each loop that's running or died with what it's doing, one
-- line counting the loops stopped on purpose (a machine keeps every loop it ever ran), then the issues waiting,
-- its runs and pull requests over the last 7 days, its Claude plan, and how long since it reported. The board
-- draws one box for each node, from that node's rows. "silent" is the silent-node alert's 30 minutes, and a loop
-- "died" is what the dead-loop alert fires on. Step, issue and round show only for a project the machine lists in
-- export_projects.
WITH latest AS (
    SELECT node, ts, claude FROM heartbeats
    QUALIFY row_number() OVER (PARTITION BY node ORDER BY ts DESC) = 1
),
loops AS (
    SELECT node, label, waiting,
           CASE WHEN alive AND len(coalesce(work, [])) > 0 THEN 'working'
                WHEN alive THEN 'idle'
                WHEN coalesce(on_purpose, false) THEN 'stopped' ELSE 'died' END AS state,
           list_transform(list_sort(coalesce(work, []), 'ASC'),
                          w -> coalesce(w.step, 'working') || ' #' || w.issue
                               || coalesce(', round ' || w.round || coalesce('/' || w.max_rounds, ''), '')
                               || coalesce(', ' || date_diff('minute', w.since, now()) || ' min', '')) AS doing
    FROM loop_beats
),
per_node AS (
    SELECT h.node, h.ts, h.claude,
           count(l.label) FILTER (WHERE l.state = 'died') AS died,
           count(l.label) FILTER (WHERE l.state = 'working') AS working,
           count(l.label) FILTER (WHERE l.state IN ('working', 'idle')) AS running,
           count(l.label) FILTER (WHERE l.state = 'stopped') AS stopped,
           sum(l.waiting) AS waiting
    FROM latest AS h LEFT JOIN loops AS l ON l.node = h.node
    GROUP BY h.node, h.ts, h.claude
),
week AS (
    SELECT node, count(*) AS runs, count(*) FILTER (WHERE outcome = 'pr') AS prs
    FROM loop_runs WHERE CAST(started AS TIMESTAMP) > now() - INTERVAL 7 DAY
    GROUP BY node
)
SELECT node, 0 AS n, 'Status' AS line,
       CASE WHEN date_diff('minute', ts, now()) > 30 THEN '🔴 silent'
            WHEN died > 0 THEN '🔴 a loop died'
            WHEN working > 0 THEN '🟢 working'
            WHEN running > 0 THEN '⚪ idle'
            WHEN stopped > 0 THEN '⚪ loops stopped'
            ELSE '⚪ runs no loops' END AS value
FROM per_node
UNION ALL
SELECT node, 1 AS n, label AS line,
       CASE state WHEN 'working' THEN array_to_string(doing, '; ') ELSE state END AS value
FROM loops WHERE state <> 'stopped'
UNION ALL
SELECT node, 2 AS n, 'Stopped' AS line, stopped || CASE stopped WHEN 1 THEN ' loop' ELSE ' loops' END AS value
FROM per_node WHERE stopped > 0
UNION ALL
SELECT p.node, 3 AS n, 'Waiting' AS line, coalesce(p.waiting, 0) || CASE coalesce(p.waiting, 0) WHEN 1 THEN ' issue' ELSE ' issues' END AS value FROM per_node AS p
UNION ALL
SELECT p.node, 4 AS n, 'Last 7 days' AS line,
       coalesce(w.runs, 0) || ' runs, ' || coalesce(w.prs, 0) || ' pull requests' AS value
FROM per_node AS p LEFT JOIN week AS w ON w.node = p.node
UNION ALL
SELECT node, 5 AS n, 'Claude plan' AS line,
       coalesce(claude.plan, 'unknown') || coalesce(' ' || nullif(claude.tier, ''), '') AS value
FROM per_node
UNION ALL
SELECT node, 6 AS n, 'Reported' AS line, date_diff('minute', ts, now()) || ' min ago' AS value FROM per_node
ORDER BY node, n, line;
