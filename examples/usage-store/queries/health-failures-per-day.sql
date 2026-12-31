-- Health: loop runs that didn't open a pull request, each day, a series for each outcome (blocked, stopped,
-- skipped, no-gain). A run's start is its node's own clock.
SELECT date_trunc('day', CAST(started AS TIMESTAMP)) AS time, outcome, count(*) AS runs
FROM loop_runs
WHERE outcome <> 'pr'
GROUP BY 1, 2
ORDER BY 1, 2;
