-- Activity (RQ-9): the pull requests the loop opened, a stacked bar for each project ("factory" for the factory's
-- own loop), split by where each one ended up. An issue the loop ran again counts once, since it updates the same
-- pull request. Where each ended up comes from its node's latest heartbeat: merged or closed once the loop saw it
-- on GitHub, open while a running loop still finds it open, and not checked where no running loop reports it.
WITH opened AS (SELECT DISTINCT node, coalesce(project, 'factory') AS project, issue FROM loop_runs
                WHERE outcome = 'pr'),
pulls AS (SELECT node, project, issue, state, alive FROM loop_prs)
SELECT o.project,
       count(*) FILTER (WHERE p.state = 'merged') AS merged,
       count(*) FILTER (WHERE p.state = 'closed') AS closed,
       count(*) FILTER (WHERE p.state = 'open' AND p.alive) AS "still open",
       count(*) FILTER (WHERE p.state IS NULL OR (p.state = 'open' AND NOT coalesce(p.alive, false))) AS "not checked"
FROM opened AS o LEFT JOIN pulls AS p USING (node, project, issue)
GROUP BY 1
ORDER BY count(*) DESC, 1;
