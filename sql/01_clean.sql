-- The two sheets both contain 1-9 Dec 2010. For invoices in both, keep the 2010-2011 copy.
-- Identical lines WITHIN one sheet are kept: they could be real repeated lines, and they
-- don't change return status or the number of different products.
CREATE OR REPLACE TABLE shared_invoices AS
SELECT invoice FROM raw GROUP BY invoice HAVING count(DISTINCT source_sheet) > 1;

CREATE OR REPLACE TABLE deduped AS
SELECT * FROM raw
WHERE NOT (source_sheet = 'Year 2009-2010'
           AND invoice IN (SELECT invoice FROM shared_invoices));

-- One row per product line in an identified customer's completed sale.
-- PADS and SP1002 are real products whose codes don't start with five digits.
CREATE OR REPLACE TABLE purchases AS
SELECT customer_id, invoice, stock_code, quantity, unit_price, country,
       CAST(invoice_ts AS DATE) AS purchase_date,
       quantity * unit_price AS line_value
FROM deduped
WHERE customer_id IS NOT NULL
  AND NOT starts_with(upper(invoice), 'C')
  AND quantity > 0
  AND unit_price > 0
  AND (regexp_matches(stock_code, '^[0-9]{5}') OR upper(stock_code) IN ('PADS', 'SP1002'));
