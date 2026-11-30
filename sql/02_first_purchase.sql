-- A customer is "new" if their first identified purchase is on or after 1 Jun 2010,
-- so there were at least 6 months of data with no identified purchase before it.
-- The last start date is 9 Sep 2011: day 90 is 8 Dec 2011, the last complete day of data.
CREATE OR REPLACE TABLE first_day AS
SELECT customer_id, min(purchase_date) AS first_date
FROM purchases GROUP BY customer_id;

CREATE OR REPLACE TABLE customers AS
WITH first_order AS (
    SELECT p.customer_id, f.first_date,
           count(DISTINCT p.stock_code) AS n_products,
           sum(p.quantity) AS units,
           sum(p.line_value) AS order_value,
           max(p.quantity) AS max_line_qty,
           min(p.country) AS country
    FROM purchases p
    JOIN first_day f ON p.customer_id = f.customer_id AND p.purchase_date = f.first_date
    WHERE f.first_date BETWEEN DATE '2010-06-01' AND DATE '2011-09-09'
    GROUP BY p.customer_id, f.first_date
), next_order AS (
    SELECT f.customer_id, min(p.purchase_date) AS next_date
    FROM first_day f
    JOIN purchases p ON p.customer_id = f.customer_id AND p.purchase_date > f.first_date
    GROUP BY f.customer_id
)
SELECT o.*, date_trunc('month', o.first_date)::DATE AS cohort_month,
       date_diff('day', o.first_date, n.next_date) AS days_to_return,
       coalesce(date_diff('day', o.first_date, n.next_date) <= 90, FALSE) AS returned_90d,
       CASE WHEN n_products <= 5 THEN '1-5' WHEN n_products <= 15 THEN '6-15'
            WHEN n_products <= 30 THEN '16-30' ELSE '31+' END AS product_band,
       ntile(3) OVER (ORDER BY order_value, o.customer_id) AS value_third
FROM first_order o LEFT JOIN next_order n USING (customer_id);
