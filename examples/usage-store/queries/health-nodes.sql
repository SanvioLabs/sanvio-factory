-- Health: each node now, from its latest heartbeat: when it last reported, whether that's longer than the
-- silent-node alert allows (30 minutes), how many of its loops are running, stopped on purpose, or died, and
-- the Claude plan it signs in on (RQ-11), such as max and max_20x, or team.
SELECT node, CASE WHEN date_diff('minute', max(ts), now()) > 30 THEN 'silent' ELSE 'reporting' END AS status,
       any_value(claude.plan) AS claude_plan, any_value(claude.tier) AS claude_tier,
       count(*) FILTER (WHERE NOT alive AND NOT coalesce(on_purpose, false)) AS died,
       count(*) FILTER (WHERE NOT alive AND coalesce(on_purpose, false)) AS stopped,
       count(*) FILTER (WHERE alive) AS running,
       date_diff('minute', max(ts), now()) AS minutes_since, max(ts) AS last_heartbeat
FROM loop_beats
GROUP BY node
ORDER BY died DESC, minutes_since DESC, node;
