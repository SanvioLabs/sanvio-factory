# After: with the context connector

With the context connector: the same files, plus server.py's four lookup tools. Recorded 2026-12-04 by [`demo.sh`](../demo.sh), with Claude Code 2.1.336 and `--model sonnet`. A model's reply varies run to run; this is one run, kept as it came back, inside the fence below.

---

~~~~markdown
```sql
-- PostgreSQL. :week_end is the reporting date (a Los Angeles calendar date), inclusive.
-- orders.ordered_at is a timestamp stored in UTC.
SELECT COUNT(DISTINCT o.customer_id) AS active_customers
FROM orders AS o
JOIN customers AS c
  ON c.customer_id = o.customer_id
WHERE o.status IN ('shipped', 'delivered')
  AND c.segment = 'retail'
  AND c.is_internal IS NOT TRUE
  -- 90 calendar days: week_end - 89 through week_end
  AND o.ordered_at >= ((CAST(:week_end AS date) - 89)::timestamp
                         AT TIME ZONE 'America/Los_Angeles') AT TIME ZONE 'UTC'
  AND o.ordered_at <  ((CAST(:week_end AS date) + 1)::timestamp
                         AT TIME ZONE 'America/Los_Angeles') AT TIME ZONE 'UTC';
```

Definition used: the certified "active customer" term from the context connector (owner: Head of Customer Analytics, updated 2026-10-02), meaning distinct retail, non-internal customers with at least one shipped or delivered order in the 90 days up to and including :week_end, Los Angeles time (sign-ins don't count).
~~~~
