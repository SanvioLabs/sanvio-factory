# Add active customers to the weekly KPI report

An invented ticket for an invented company, used to show what a context
connector changes. It reads the way real tickets do: the business word is in
it, the definition isn't.

## Objective

The weekly KPI report gets an **Active customers** column, one value per week,
so the leadership review can see the customer base grow or shrink.

## Acceptance Criteria

- `reports/weekly_kpi.sql` returns an `active_customers` column for each week
  in the report.
- The number matches the company's definition of an active customer.
- A test covers the week boundary and the customers who must not be counted.

## Scope

In: `reports/weekly_kpi.sql`, `tests/test_weekly_kpi.py`.
Out: the dashboard that reads the report.

## Verify

`python3 -m unittest tests.test_weekly_kpi`
