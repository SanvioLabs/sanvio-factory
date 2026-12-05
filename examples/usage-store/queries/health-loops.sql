-- Health: each loop now, from its node's latest heartbeat (RQ-8), a row for each issue it's working on. "died"
-- is what the dead-loop alert fires on: killed, or ended on an error. "stopped" is a loop someone stopped,
-- whose --for ran out, or that finished. Step, round, issue and pull request show only for a project the
-- machine lists in export_projects, and repo is what the dashboard links each issue and pull request with. model
-- is the one the loop's agent last ran on (RQ-11).
SELECT node, label AS loop,
       CASE WHEN alive THEN (CASE WHEN w.issue IS NULL THEN 'idle' ELSE 'working' END)
            WHEN coalesce(on_purpose, false) THEN 'stopped' ELSE 'died' END AS state,
       w.step AS step, CASE WHEN w.issue IS NULL THEN NULL
                            ELSE w.round || coalesce('/' || w.max_rounds, '') END AS round,
       w.issue AS issue, w.pr AS pr, date_diff('minute', w.since, now()) AS minutes_on_step, w.tokens AS tokens,
       model, waiting, repo, ts AS reported
FROM (SELECT *, unnest(CASE WHEN len(coalesce(work, [])) = 0 THEN [NULL] ELSE work END) AS w FROM loop_beats)
ORDER BY CASE state WHEN 'died' THEN 0 WHEN 'working' THEN 1 WHEN 'idle' THEN 2 ELSE 3 END, node, loop, issue;
