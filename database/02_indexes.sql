-- =====================================================================
-- AgriLink Sierra Leone | 02_indexes.sql | Safe to run many times.
-- Indexes speed up joins on foreign keys and the filters the app uses.
-- =====================================================================
BEGIN;
CREATE INDEX IF NOT EXISTS idx_listings_farmer   ON listings (farmer_id);
CREATE INDEX IF NOT EXISTS idx_listings_crop     ON listings (crop_id);
CREATE INDEX IF NOT EXISTS idx_listings_status   ON listings (status);
CREATE INDEX IF NOT EXISTS idx_yields_farmer     ON yield_records (farmer_id);
CREATE INDEX IF NOT EXISTS idx_yields_crop       ON yield_records (crop_id);
CREATE INDEX IF NOT EXISTS idx_orders_listing    ON orders (listing_id);
CREATE INDEX IF NOT EXISTS idx_orders_buyer      ON orders (buyer_id);
CREATE INDEX IF NOT EXISTS idx_orders_status     ON orders (status);
CREATE INDEX IF NOT EXISTS idx_orders_pay_ref    ON orders (payment_ref);
CREATE INDEX IF NOT EXISTS idx_farmers_region    ON farmers (region);
CREATE INDEX IF NOT EXISTS idx_buyers_region     ON buyers (region);
CREATE INDEX IF NOT EXISTS idx_alerts_kind       ON alerts (kind);
CREATE INDEX IF NOT EXISTS idx_alerts_region     ON alerts (region);
CREATE INDEX IF NOT EXISTS idx_price_hist_crop   ON price_history (crop_id, recorded_at);
CREATE INDEX IF NOT EXISTS idx_sms_farmer        ON sms_messages (farmer_id);
CREATE INDEX IF NOT EXISTS idx_plantings_farmer  ON plantings (farmer_id);
CREATE INDEX IF NOT EXISTS idx_plantings_crop    ON plantings (crop_id);
CREATE INDEX IF NOT EXISTS idx_reviews_farmer    ON reviews (farmer_id);
CREATE INDEX IF NOT EXISTS idx_buyers_district   ON buyers (district);

-- Login rules: unique username (any capitalisation) and one login per profile.
CREATE UNIQUE INDEX IF NOT EXISTS uq_users_username ON users (lower(username));
CREATE UNIQUE INDEX IF NOT EXISTS uq_users_farmer   ON users (farmer_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_users_buyer    ON users (buyer_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_users_agent    ON users (agent_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_reviews_order  ON reviews (order_id);   -- one rating per order
COMMIT;
