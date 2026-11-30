-- Activity: pull requests the loop opened, a bar for each project ("factory" for the factory's own loop). An
-- issue the loop ran again counts once, since it updates the same pull request. Opened, not merged: merging is
-- a person's step on GitHub, and the bundle doesn't carry it.
SELECT coalesce(project, 'factory') AS project, count(DISTINCT node || '/' || issue) AS pull_requests
FROM loop_runs
WHERE outcome = 'pr'
GROUP BY 1
ORDER BY 2 DESC, 1;
