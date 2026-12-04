# After: with the context connector

With the context connector: the same files, plus server.py's four lookup tools. Recorded 2026-12-04 with Claude Code 2.1.336, `--model sonnet`, by [`demo.sh`](../demo.sh). A model's reply varies run to run; this is one run, kept as it came back, inside the fence below.

---

~~~~markdown
Warning: no stdin data received in 3s, proceeding without it. If piping from a slow command, redirect stdin explicitly: < /dev/null to skip, or wait longer.
```sql
-- PostgreSQL. :week_end is the reporting date (a Pacific calendar date, included).
-- orders.ordered_at is stored in UTC, so the Pacific day boundaries are converted to UTC.
SELECT COUNT(DISTINCT o.customer_id) AS active_customers
FROM orders AS o
JOIN customers AS c
  ON c.customer_id = o.customer_id
WHERE o.status IN ('shipped', 'delivered')
  AND c.segment = 'retail'
  AND c.is_internal IS NOT TRUE
  -- 90 Pacific calendar days: week_end - 89 through week_end
  AND o.ordered_at >=
      ((CAST(:week_end AS date) - 89)::timestamp AT TIME ZONE 'America/Los_Angeles') AT TIME ZONE 'UTC'
  AND o.ordered_at <
      ((CAST(:week_end AS date) + 1)::timestamp AT TIME ZONE 'America/Los_Angeles') AT TIME ZONE 'UTC';
```

Definition used: distinct retail, non-internal customers with at least one shipped or delivered order placed in the 90 days up to and including `:week_end` (America/Los_Angeles), from the certified "active customer" term in the context connector (owner: Head of Customer Analytics, updated 2026-10-02), with UTC timestamps confirmed by its `orders` table description.
~~~~
