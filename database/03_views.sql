-- =====================================================================
-- AgriLink Sierra Leone | 03_views.sql | Seven reporting views.
-- A view is a saved SELECT. The app's "Database Reports" tab reads them.
-- Safe to run many times (views are dropped and re-created).
-- =====================================================================
BEGIN;

DROP VIEW IF EXISTS v_farmer_directory, v_active_listings, v_order_summary,
                    v_farmer_yield_summary, v_crop_market_summary,
                    v_farmer_sales_summary, v_price_history,
                    v_farmer_trust, v_farmer_ratings, v_farmer_loss_summary, v_upcoming_harvests;

CREATE VIEW v_farmer_directory AS
SELECT id, name, phone, region, district, language, created_at
FROM farmers;

CREATE VIEW v_active_listings AS
SELECT l.id AS listing_id, l.farmer_id, f.name AS farmer_name, f.phone AS farmer_phone,
       f.region AS farmer_region, f.district AS farmer_district,
       l.crop_id, c.name AS crop_name, c.category AS crop_category,
       l.quantity_kg, l.price_per_kg,
       (l.quantity_kg * l.price_per_kg)::numeric(14,2) AS total_value_nle,
       l.harvest_date, l.status
FROM listings l
JOIN farmers f ON f.id = l.farmer_id
JOIN crops   c ON c.id = l.crop_id
WHERE l.status = 'active' AND l.quantity_kg > 0;

CREATE VIEW v_order_summary AS
SELECT o.id AS order_id, o.created_at AS order_date, o.listing_id,
       c.name AS crop_name, f.id AS farmer_id, f.name AS farmer_name,
       b.id AS buyer_id, b.name AS buyer_name,
       o.quantity_kg, o.total_amount, o.payment_method, o.payment_ref,
       o.status AS order_status
FROM orders o
JOIN listings l ON l.id = o.listing_id
JOIN crops    c ON c.id = l.crop_id
JOIN farmers  f ON f.id = l.farmer_id
JOIN buyers   b ON b.id = o.buyer_id;

CREATE VIEW v_farmer_yield_summary AS
SELECT f.id AS farmer_id, f.name AS farmer_name, f.region, f.district,
       c.id AS crop_id, c.name AS crop_name, yr.season,
       SUM(yr.area_ha)::numeric(14,2)       AS total_area_ha,
       SUM(yr.harvested_kg)::numeric(14,2)  AS total_harvested_kg,
       CASE WHEN SUM(yr.area_ha) > 0
            THEN ROUND(SUM(yr.harvested_kg) / SUM(yr.area_ha), 2)
            ELSE 0 END AS weighted_yield_kg_per_ha
FROM yield_records yr
JOIN farmers f ON f.id = yr.farmer_id
JOIN crops   c ON c.id = yr.crop_id
GROUP BY f.id, f.name, f.region, f.district, c.id, c.name, yr.season;

CREATE VIEW v_crop_market_summary AS
SELECT c.id AS crop_id, c.name AS crop_name, c.category,
       COUNT(l.id) FILTER (WHERE l.status = 'active' AND l.quantity_kg > 0) AS active_listing_count,
       COALESCE(SUM(l.quantity_kg) FILTER (WHERE l.status = 'active'), 0)::numeric(14,2) AS available_quantity_kg,
       ROUND(AVG(l.price_per_kg) FILTER (WHERE l.status = 'active'), 2) AS average_price_per_kg_nle,
       MIN(l.price_per_kg) FILTER (WHERE l.status = 'active') AS lowest_price_per_kg_nle,
       MAX(l.price_per_kg) FILTER (WHERE l.status = 'active') AS highest_price_per_kg_nle
FROM crops c
LEFT JOIN listings l ON l.crop_id = c.id
GROUP BY c.id, c.name, c.category;

-- Sales and credit score per farmer (same formula as the Python CreditScoreMixin).
CREATE VIEW v_farmer_sales_summary AS
SELECT f.id AS farmer_id, f.name AS farmer_name, f.region,
       COUNT(o.id) FILTER (WHERE o.status IN ('paid','delivered')) AS completed_orders,
       COALESCE(SUM(o.total_amount) FILTER (WHERE o.status IN ('paid','delivered')), 0)::numeric(14,2) AS total_sales_nle,
       LEAST(100, FLOOR(
           COUNT(o.id) FILTER (WHERE o.status IN ('paid','delivered')) * 10
           + COALESCE(SUM(o.total_amount) FILTER (WHERE o.status IN ('paid','delivered')), 0) / 1000
       ))::integer AS credit_score
FROM farmers f
LEFT JOIN listings l ON l.farmer_id = f.id
LEFT JOIN orders   o ON o.listing_id = l.id
GROUP BY f.id, f.name, f.region;

-- Every price a crop was listed at (rows are written by a trigger).
CREATE VIEW v_price_history AS
SELECT ph.id, c.name AS crop_name, ph.price_per_kg AS price_per_kg_nle,
       ph.recorded_at, ph.listing_id
FROM price_history ph
JOIN crops c ON c.id = ph.crop_id;

-- Average rating per farmer (from customers' reviews).
CREATE VIEW v_farmer_ratings AS
SELECT f.id AS farmer_id, f.name AS farmer_name,
       COUNT(r.id) AS review_count,
       ROUND(AVG(r.rating), 2) AS average_rating
FROM farmers f
LEFT JOIN reviews r ON r.farmer_id = f.id
GROUP BY f.id, f.name;

-- Trust badge: credit score + rating. Bands: New (0), Bronze (1-29), Silver (30-69), Gold (70+).
CREATE VIEW v_farmer_trust AS
SELECT s.farmer_id, s.farmer_name, s.region, s.completed_orders, s.total_sales_nle, s.credit_score,
       CASE WHEN s.credit_score >= 70 THEN 'Gold'
            WHEN s.credit_score >= 30 THEN 'Silver'
            WHEN s.credit_score >= 1  THEN 'Bronze'
            ELSE 'New' END AS trust_band,
       r.review_count, r.average_rating
FROM v_farmer_sales_summary s
JOIN v_farmer_ratings r ON r.farmer_id = s.farmer_id;

-- Post-harvest loss: harvested vs. recorded loss vs. what was actually sold.
CREATE VIEW v_farmer_loss_summary AS
SELECT y.farmer_id, f.name AS farmer_name, c.id AS crop_id, c.name AS crop_name,
       y.harvested_kg, y.lost_kg, COALESCE(s.sold_kg, 0)::numeric(14,2) AS sold_kg,
       CASE WHEN y.harvested_kg > 0 THEN ROUND(y.lost_kg * 100 / y.harvested_kg, 1) ELSE 0 END AS loss_percent
FROM (SELECT farmer_id, crop_id, SUM(harvested_kg)::numeric(14,2) AS harvested_kg,
             SUM(lost_kg)::numeric(14,2) AS lost_kg
        FROM yield_records GROUP BY farmer_id, crop_id) y
JOIN farmers f ON f.id = y.farmer_id
JOIN crops   c ON c.id = y.crop_id
LEFT JOIN (SELECT l.farmer_id, l.crop_id, SUM(o.quantity_kg) AS sold_kg
             FROM orders o JOIN listings l ON l.id = o.listing_id
            WHERE o.status IN ('paid','delivered')
            GROUP BY l.farmer_id, l.crop_id) s
       ON s.farmer_id = y.farmer_id AND s.crop_id = y.crop_id;

-- Harvest planner: when each growing crop should be ready.
CREATE VIEW v_upcoming_harvests AS
SELECT p.id AS planting_id, p.farmer_id, f.name AS farmer_name, f.region, f.district,
       c.id AS crop_id, c.name AS crop_name, p.planted_on, p.area_ha,
       (p.planted_on + c.growing_days) AS expected_harvest,
       ((p.planted_on + c.growing_days) - CURRENT_DATE) AS days_left
FROM plantings p
JOIN farmers f ON f.id = p.farmer_id
JOIN crops   c ON c.id = p.crop_id
WHERE p.status = 'growing';

COMMIT;
