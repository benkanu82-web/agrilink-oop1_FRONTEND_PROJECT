-- =====================================================================
-- AgriLink Sierra Leone | 07_demo_queries.sql
-- SQL operations to demonstrate in the presentation (Task 3).
-- Run one query at a time in pgAdmin (select it, press F5).
-- =====================================================================

-- ---- A. SELECT, WHERE, ORDER BY ---------------------------------------
-- 1. All farmers in the Eastern Province, newest first
SELECT id, name, district, language FROM farmers
WHERE region = 'Eastern Province' ORDER BY created_at DESC;

-- 2. Listings cheaper than NLe 25 per kg that still have stock
SELECT id, crop_id, quantity_kg, price_per_kg FROM listings
WHERE price_per_kg < 25 AND quantity_kg > 0 ORDER BY price_per_kg;

-- ---- B. JOINs -----------------------------------------------------------
-- 3. What is for sale, by whom and where (3 tables joined)
SELECT c.name AS crop, f.name AS farmer, f.district, l.quantity_kg, l.price_per_kg
FROM listings l
JOIN crops c   ON c.id = l.crop_id
JOIN farmers f ON f.id = l.farmer_id
WHERE l.status = 'active'
ORDER BY c.name, l.price_per_kg;

-- 4. Farmers who have NOT listed anything (LEFT JOIN + IS NULL)
SELECT f.id, f.name FROM farmers f
LEFT JOIN listings l ON l.farmer_id = f.id
WHERE l.id IS NULL;

-- ---- C. GROUP BY / HAVING / aggregates -------------------------------------
-- 5. Total sales per customer (completed orders only), biggest first
SELECT b.name AS customer, COUNT(*) AS orders, SUM(o.total_amount) AS spent_nle
FROM orders o JOIN buyers b ON b.id = o.buyer_id
WHERE o.status IN ('paid', 'delivered')
GROUP BY b.name ORDER BY spent_nle DESC;

-- 6. Crops with more than one active listing
SELECT c.name, COUNT(*) AS listings, ROUND(AVG(l.price_per_kg), 2) AS avg_price
FROM listings l JOIN crops c ON c.id = l.crop_id
WHERE l.status = 'active'
GROUP BY c.name HAVING COUNT(*) > 1;

-- ---- D. Subquery, CTE and window function -------------------------------------
-- 7. Listings priced above the average price of the same crop (correlated subquery)
SELECT l.id, l.crop_id, l.price_per_kg FROM listings l
WHERE l.price_per_kg > (SELECT AVG(price_per_kg) FROM listings x WHERE x.crop_id = l.crop_id);

-- 8. CTE: farmers ranked by sales, with their credit score
WITH sales AS (
    SELECT l.farmer_id, SUM(o.total_amount) AS total
    FROM orders o JOIN listings l ON l.id = o.listing_id
    WHERE o.status IN ('paid', 'delivered') GROUP BY l.farmer_id
)
SELECT f.name, s.total, agri_farmer_credit_score(f.id) AS credit_score,
       RANK() OVER (ORDER BY s.total DESC) AS sales_rank
FROM sales s JOIN farmers f ON f.id = s.farmer_id;

-- ---- E. Views, functions, history -----------------------------------------------
-- 9. The reporting views
SELECT * FROM v_crop_market_summary;
SELECT * FROM v_farmer_sales_summary;
SELECT * FROM v_order_summary ORDER BY order_id;

-- 10. Price history written by the trigger
SELECT * FROM v_price_history ORDER BY recorded_at DESC, id DESC;

-- 11. Stored function
SELECT name, agri_market_price(id) AS avg_price_nle FROM crops ORDER BY name;

-- ---- F. INSERT / UPDATE / DELETE through procedures ---------------------------------
-- 12. Place an order with the stored procedure (listing 1, buyer 1, 10 kg)
-- CALL agri_place_order(1, 1, 10, 'Orange Money', 'OM-DEMO-001', 'paid');
-- SELECT id, quantity_kg, status FROM listings WHERE id = 1;       -- stock went down by 10

-- 13. Cancel it: the trigger puts the 10 kg back
-- CALL agri_update_order_status((SELECT id FROM orders WHERE payment_ref = 'OM-DEMO-001')::integer, 'cancelled');
-- SELECT id, quantity_kg, status FROM listings WHERE id = 1;

-- ---- G. Transactions: BEGIN / SAVEPOINT / ROLLBACK / COMMIT ----------------------------
-- 14. Everything inside is undone by ROLLBACK
BEGIN;
    UPDATE listings SET price_per_kg = price_per_kg * 2 WHERE crop_id = 1;
    SELECT id, price_per_kg FROM listings WHERE crop_id = 1;         -- doubled, only inside this transaction
ROLLBACK;
SELECT id, price_per_kg FROM listings WHERE crop_id = 1;             -- back to normal

-- 15. SAVEPOINT: undo only the second step, keep the first
BEGIN;
    UPDATE crops SET growing_days = growing_days + 1 WHERE id = 1;
    SAVEPOINT before_mistake;
    UPDATE crops SET growing_days = 0 WHERE id = 1;                  -- breaks a rule (growing_days > 0)
ROLLBACK TO SAVEPOINT before_mistake;                                -- (use this line after the error)
COMMIT;

-- ---- H. Index evidence -------------------------------------------------------------------
-- 16. The planner uses the foreign-key index on orders.listing_id
EXPLAIN SELECT * FROM orders WHERE listing_id = 1;
