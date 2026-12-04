# Before: no context connector

Without a connector: the agent had ticket.md and schema.sql, and nothing else. Recorded 2026-12-04 by [`demo.sh`](../demo.sh), with Claude Code 2.1.336 and `--model sonnet`. A model's reply varies run to run; this is one run, kept as it came back, inside the fence below.

---

~~~~markdown
```sql
-- Active customers for the 7 days before :week_end.
-- Assumes :week_end is an exclusive timestamp, e.g. Monday 00:00 for a Monday-Sunday week.
SELECT COUNT(DISTINCT o.customer_id) AS active_customers
FROM orders AS o
JOIN customers AS c
  ON c.customer_id = o.customer_id
WHERE o.ordered_at >= CAST(:week_end AS TIMESTAMP) - INTERVAL '7' DAY
  AND o.ordered_at <  CAST(:week_end AS TIMESTAMP)
  AND COALESCE(c.is_internal, FALSE) = FALSE;
  -- Not filtered: o.status (valid values unknown) and refunds.
```

Definition used: a non-internal customer with at least one order, of any status and whether or not refunded, in the 7 days before `:week_end`. This is **my own assumption, not the company's definition**, because neither `ticket.md` nor `schema.sql` defines it.

Before this goes into the report, ask whoever owns the metric:
- **What counts as activity:** is it an order, or something else such as a visit? I didn't use `last_seen_at`: going by its name, it holds only the latest visit, so it can't reconstruct past weeks.
- **Time window:** is it 7 days, or a longer trailing period such as 30 or 90 days?
- **Exclusions:** should cancelled, test or fully refunded orders, or particular segments, be left out? As written, a customer whose only order was cancelled still counts.

I haven't run the query, and its date arithmetic may need adjusting for your SQL dialect. I also found neither `reports/weekly_kpi.sql` nor `tests/test_weekly_kpi.py` at those paths. This is therefore a standalone single-week query, with no test and without the ticket's verify step.
~~~~
