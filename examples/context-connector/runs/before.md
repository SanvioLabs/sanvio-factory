# Before: no context connector

Without a connector: the agent had ticket.md and schema.sql, and nothing else. Recorded 2026-12-04 with Claude Code 2.1.336, `--model sonnet`, by [`demo.sh`](../demo.sh). A model's reply varies run to run; this is one run, kept as it came back, inside the fence below.

---

~~~~markdown
```sql
-- active_customers for the 7 days before :week_end (:week_end itself is excluded)
SELECT
    COUNT(DISTINCT o.customer_id) AS active_customers
FROM orders o
JOIN customers c
  ON c.customer_id = o.customer_id
WHERE o.ordered_at >= CAST(:week_end AS TIMESTAMP) - INTERVAL '7' DAY
  AND o.ordered_at <  CAST(:week_end AS TIMESTAMP)
  AND c.is_internal IS NOT TRUE   -- assumed: internal accounts don't count; NULL is treated as external
  -- To confirm: no status filter, because the schema doesn't list the status values.
  --   Cancelled or test orders are currently counted.
  -- To confirm: refunds are ignored, so a fully refunded order still counts.
  -- To confirm: activity means placing an order, not customers.last_seen_at.
;
```

Definition used: my own assumption, **not the company's definition** (a non-internal customer with at least one order, of any status, in the 7 days before `:week_end`); I found none in `ticket.md` or `schema.sql`, and no `CLAUDE.md`, `README.md`, memory index or existing `reports/weekly_kpi.sql` to supply one, so please confirm it with whoever owns the metric before relying on it. I haven't run the SQL.
~~~~
