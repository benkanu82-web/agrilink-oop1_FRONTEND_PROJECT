-- =====================================================================
-- AgriLink Sierra Leone | 05_stored_procedures.sql
-- Six procedures + three functions. The app calls agri_place_order and
-- agri_update_order_status for every order, so stock changes and the order
-- row are saved together in ONE transaction (all or nothing).
-- Safe to run many times.
-- =====================================================================
BEGIN;

CREATE OR REPLACE PROCEDURE agri_register_farmer(
    p_name text, p_phone text, p_region text,
    p_district text DEFAULT '', p_language text DEFAULT 'Krio')
LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO farmers (name, phone, region, district, language)
    VALUES (trim(p_name), trim(p_phone), trim(p_region),
            COALESCE(trim(p_district), ''), COALESCE(NULLIF(trim(p_language), ''), 'Krio'));
END;
$$;

CREATE OR REPLACE PROCEDURE agri_register_buyer(
    p_name text, p_phone text, p_region text, p_buyer_type text DEFAULT 'Trader')
LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO buyers (name, phone, region, buyer_type)
    VALUES (trim(p_name), trim(p_phone), trim(p_region),
            COALESCE(NULLIF(trim(p_buyer_type), ''), 'Trader'));
END;
$$;

CREATE OR REPLACE PROCEDURE agri_create_listing(
    p_farmer_id integer, p_crop_id integer, p_quantity_kg numeric,
    p_price_per_kg numeric, p_harvest_date date DEFAULT CURRENT_DATE)
LANGUAGE plpgsql AS $$
BEGIN
    IF p_quantity_kg <= 0 OR p_price_per_kg <= 0 THEN
        RAISE EXCEPTION 'Quantity and price must be greater than zero';
    END IF;
    INSERT INTO listings (farmer_id, crop_id, quantity_kg, price_per_kg, harvest_date, status)
    VALUES (p_farmer_id, p_crop_id, p_quantity_kg, p_price_per_kg,
            COALESCE(p_harvest_date, CURRENT_DATE), 'active');
END;
$$;

-- The atomic order operation: lock the listing row, check stock, insert the
-- order, reduce the stock - all in one transaction.
-- (Old 5-argument version is removed; this one adds p_status.)
DROP PROCEDURE IF EXISTS agri_place_order(integer, integer, numeric, text, text);
DROP PROCEDURE IF EXISTS agri_place_order(bigint, bigint, numeric, text, text, text);

CREATE PROCEDURE agri_place_order(
    p_listing_id bigint, p_buyer_id bigint, p_quantity_kg numeric,
    p_payment_method text, p_payment_ref text DEFAULT '', p_status text DEFAULT 'pending')
LANGUAGE plpgsql AS $$
DECLARE
    v_price     numeric;
    v_available numeric;
    v_status    text;
    v_total     numeric(14,2);
BEGIN
    IF p_quantity_kg <= 0 THEN
        RAISE EXCEPTION 'Order quantity must be greater than zero';
    END IF;
    IF p_status NOT IN ('pending', 'paid') THEN
        RAISE EXCEPTION 'A new order must start as pending or paid';
    END IF;

    SELECT price_per_kg, quantity_kg, status
      INTO v_price, v_available, v_status
      FROM listings WHERE id = p_listing_id FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Listing % does not exist', p_listing_id;
    END IF;
    IF v_status <> 'active' OR p_quantity_kg > v_available THEN
        RAISE EXCEPTION 'Insufficient stock or listing is not active';
    END IF;

    v_total := ROUND(p_quantity_kg * v_price, 2);

    INSERT INTO orders (listing_id, buyer_id, quantity_kg, total_amount,
                        payment_method, payment_ref, status)
    VALUES (p_listing_id, p_buyer_id, p_quantity_kg, v_total,
            p_payment_method, COALESCE(p_payment_ref, ''), p_status);

    UPDATE listings
       SET quantity_kg = quantity_kg - p_quantity_kg,
           status = CASE WHEN quantity_kg - p_quantity_kg = 0 THEN 'sold_out' ELSE 'active' END
     WHERE id = p_listing_id;
END;
$$;

-- Changing a status (the triggers enforce the rules and restore stock on cancel).
CREATE OR REPLACE PROCEDURE agri_update_order_status(p_order_id integer, p_new_status text)
LANGUAGE plpgsql AS $$
BEGIN
    IF p_new_status NOT IN ('pending', 'paid', 'delivered', 'cancelled') THEN
        RAISE EXCEPTION 'Invalid order status: %', p_new_status;
    END IF;
    UPDATE orders SET status = p_new_status WHERE id = p_order_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Order % does not exist', p_order_id;
    END IF;
END;
$$;

CREATE OR REPLACE PROCEDURE agri_record_yield(
    p_farmer_id integer, p_crop_id integer, p_season text,
    p_area_ha numeric, p_harvested_kg numeric)
LANGUAGE plpgsql AS $$
BEGIN
    IF p_area_ha <= 0 OR p_harvested_kg < 0 THEN
        RAISE EXCEPTION 'Area must be positive and harvested quantity cannot be negative';
    END IF;
    INSERT INTO yield_records (farmer_id, crop_id, season, area_ha, harvested_kg)
    VALUES (p_farmer_id, p_crop_id, trim(p_season), p_area_ha, p_harvested_kg);
END;
$$;

-- ---------- functions (return a value) ----------
-- Credit score 0-100 from completed sales (same formula as the Python code).
CREATE OR REPLACE FUNCTION agri_farmer_credit_score(p_farmer_id bigint)
RETURNS integer LANGUAGE sql STABLE AS $$
    SELECT LEAST(100, FLOOR(COUNT(o.id) * 10 + COALESCE(SUM(o.total_amount), 0) / 1000))::integer
      FROM orders o
      JOIN listings l ON l.id = o.listing_id
     WHERE l.farmer_id = p_farmer_id AND o.status IN ('paid', 'delivered');
$$;

-- Average asking price (NLe per kg) of a crop across active listings.
CREATE OR REPLACE FUNCTION agri_market_price(p_crop_id bigint)
RETURNS numeric LANGUAGE sql STABLE AS $$
    SELECT ROUND(AVG(price_per_kg), 2)
      FROM listings
     WHERE crop_id = p_crop_id AND status = 'active' AND quantity_kg > 0;
$$;

-- Fair price check: how far (in %) a price is above (+) or below (-) the average
-- asking price of the same crop. NULL when nobody else is selling that crop.
CREATE OR REPLACE FUNCTION agri_price_position(p_crop_id bigint, p_price numeric)
RETURNS numeric LANGUAGE sql STABLE AS $$
    SELECT CASE WHEN AVG(price_per_kg) > 0
                THEN ROUND((p_price - AVG(price_per_kg)) * 100 / AVG(price_per_kg), 1) END
      FROM listings
     WHERE crop_id = p_crop_id AND status = 'active' AND quantity_kg > 0;
$$;

COMMIT;
