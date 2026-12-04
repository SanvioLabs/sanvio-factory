-- An invented company's tables, as a code repo usually has them: names and types, not what they mean.

CREATE TABLE customers (
  customer_id   TEXT PRIMARY KEY,
  segment       TEXT,
  is_internal   BOOLEAN,
  created_at    TIMESTAMP,
  last_seen_at  TIMESTAMP
);

CREATE TABLE orders (
  order_id         TEXT PRIMARY KEY,
  customer_id      TEXT REFERENCES customers (customer_id),
  status           TEXT,
  ordered_at       TIMESTAMP,
  gross_amount     DECIMAL(12, 2),
  discount_amount  DECIMAL(12, 2),
  tax_amount       DECIMAL(12, 2),
  shipping_amount  DECIMAL(12, 2)
);

CREATE TABLE refunds (
  refund_id    TEXT PRIMARY KEY,
  order_id     TEXT REFERENCES orders (order_id),
  amount       DECIMAL(12, 2),
  refunded_at  TIMESTAMP
);
