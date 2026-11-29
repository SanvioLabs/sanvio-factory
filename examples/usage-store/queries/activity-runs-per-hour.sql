-- Activity: loop runs started each hour, a series for each project ("factory" for the factory's own loop). A
-- run's start is its node's own clock, as the loop writes it, with no time zone.
SELECT date_trunc('hour', CAST(started AS TIMESTAMP)) AS time, coalesce(project, 'factory') AS project, count(*) AS runs
FROM loop_runs
GROUP BY 1, 2
ORDER BY 1, 2;
