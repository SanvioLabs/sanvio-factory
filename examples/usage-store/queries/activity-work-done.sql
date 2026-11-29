-- Activity: each loop run, newest first: when, on which machine, which project and issue, how it ended, and
-- what it took. The project is the label the machine's export_projects gives it, "factory" for the factory's
-- own loop. No title or text: the bundle carries none.
SELECT CAST(started AS TIMESTAMP) AS started, node, coalesce(project, 'factory') AS project, issue, outcome,
       rounds, tokens, round(cost_usd, 2) AS cost_usd,
       date_diff('minute', CAST(started AS TIMESTAMP), CAST(ended AS TIMESTAMP)) AS minutes
FROM loop_runs
ORDER BY started DESC
LIMIT 500;
