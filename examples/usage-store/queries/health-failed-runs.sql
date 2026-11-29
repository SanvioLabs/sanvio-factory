-- Health: each loop run that didn't open a pull request, newest first: when, on which machine, which project and
-- issue, how it ended, and what it took. The reason is in the issue's block comment on GitHub, not here: the
-- bundle carries no text.
SELECT CAST(started AS TIMESTAMP) AS started, node, coalesce(project, 'factory') AS project, issue, outcome,
       rounds, tokens, round(cost_usd, 2) AS cost_usd
FROM loop_runs
WHERE outcome <> 'pr'
ORDER BY started DESC
LIMIT 500;
