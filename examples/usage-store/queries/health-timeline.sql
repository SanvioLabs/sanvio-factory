-- Health: RQ-10, what each node's loop worked on through the day, step by step. A lane for each node and loop,
-- showing the step it was at and the issue, such as BUILD #12: each finished run's steps from loop_steps, and the
-- step each live loop is at now, from when that step began up to its node's latest heartbeat. Finished steps are
-- the node's own clock and the live one is UTC, as the heartbeat sends it. A row marks each moment a lane changes,
-- holding the step that covers that moment, the one that began last where two issues overlap, or null where none
-- does, so a lane is empty while its loop is idle.
WITH spans AS (
    SELECT node || ' / ' || project AS lane, step || coalesce(' #' || issue, '') AS state, start, "end"
    FROM loop_steps
    UNION ALL
    SELECT node || ' / ' || label, w.step || ' #' || w.issue, timezone('UTC', w.since), timezone('UTC', ts)
    FROM (SELECT node, label, ts, unnest(work) AS w FROM loop_beats WHERE alive AND len(coalesce(work, [])) > 0)
    WHERE w.since IS NOT NULL AND coalesce(w.step, '') <> ''
),
changes AS (
    SELECT lane, start AS time FROM spans
    UNION
    SELECT lane, "end" FROM spans
)
SELECT c.time AS time, c.lane AS lane, arg_max(s.state, s.start) AS state
FROM changes c LEFT JOIN spans s ON s.lane = c.lane AND s.start <= c.time AND c.time < s."end"
GROUP BY c.time, c.lane
ORDER BY lane, time;
