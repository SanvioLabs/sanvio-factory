-- Health: each loop now, from its node's latest heartbeat. "died" is what the dead-loop alert fires on: killed,
-- or ended on an error. "stopped" is a loop someone stopped, whose --for ran out, or that finished.
SELECT node, label AS loop,
       CASE WHEN alive THEN 'running' WHEN coalesce(on_purpose, false) THEN 'stopped' ELSE 'died' END AS state,
       waiting, ts AS reported
FROM loop_beats
ORDER BY CASE WHEN alive THEN 2 WHEN coalesce(on_purpose, false) THEN 1 ELSE 0 END, node, loop;
