-- Activity (RQ-9): pull requests the loop opened, and those merged or closed without merging, a group of bars
-- for each project ("factory" for the factory's own loop). Opened comes from the runs, an issue the loop ran
-- again counted once, since it updates the same pull request. Merged and closed come from each node's latest
-- heartbeat, by GitHub's time for it, for the projects the machine lists. Each counts what happened in the
-- window: win is everything to now here, and the dashboard's time range in Grafana.
WITH win AS (SELECT TIMESTAMPTZ '2000-01-01 00:00:00+00' AS lo, now() AS hi),
opened AS (SELECT coalesce(project, 'factory') AS project, count(DISTINCT node || '/' || issue) AS opened
           FROM loop_runs WHERE outcome = 'pr' GROUP BY 1),
ended AS (SELECT project, count(*) FILTER (WHERE state = 'merged') AS merged,
                 count(*) FILTER (WHERE state = 'closed') AS closed
          FROM loop_prs AS p, win WHERE p.closed BETWEEN win.lo AND win.hi GROUP BY 1)
SELECT project, coalesce(opened, 0) AS opened, coalesce(merged, 0) AS merged, coalesce(closed, 0) AS closed
FROM opened FULL OUTER JOIN ended USING (project)
ORDER BY opened DESC, merged DESC, project;
