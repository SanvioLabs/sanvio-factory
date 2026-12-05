-- Health: each node now, from its latest heartbeat: when it last reported, whether that's longer than the
-- silent-node alert allows (30 minutes), how many of its loops are running, stopped on purpose, or died, and
-- the Claude plan it signs in on (RQ-11), such as max and max_20x, or team. A node that runs no loops, such as
-- one that only hosts a bot, is listed too, with no loops counted.
WITH latest AS (
    SELECT node, ts, claude FROM heartbeats
    QUALIFY row_number() OVER (PARTITION BY node ORDER BY ts DESC) = 1
)
SELECT h.node, CASE WHEN date_diff('minute', h.ts, now()) > 30 THEN 'silent' ELSE 'reporting' END AS status,
       h.claude.plan AS claude_plan, h.claude.tier AS claude_tier,
       count(b.label) FILTER (WHERE NOT b.alive AND NOT coalesce(b.on_purpose, false)) AS died,
       count(b.label) FILTER (WHERE NOT b.alive AND coalesce(b.on_purpose, false)) AS stopped,
       count(b.label) FILTER (WHERE b.alive) AS running,
       date_diff('minute', h.ts, now()) AS minutes_since, h.ts AS last_heartbeat
FROM latest AS h LEFT JOIN loop_beats AS b ON b.node = h.node
GROUP BY h.node, h.ts, h.claude
ORDER BY died DESC, minutes_since DESC, h.node;
