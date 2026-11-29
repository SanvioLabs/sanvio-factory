-- Activity: the loop's tokens each day, a series for each project ("factory" for the factory's own loop).
SELECT date_trunc('day', CAST(started AS TIMESTAMP)) AS time, coalesce(project, 'factory') AS project,
       CAST(sum(tokens) AS DOUBLE) AS tokens
FROM loop_runs
GROUP BY 1, 2
ORDER BY 1, 2;
