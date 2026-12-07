-- =====================================================================
-- AgriLink Sierra Leone | 08_database_tests.sql | Automatic database tests
-- Run in pgAdmin 4 (Query Tool) AFTER scripts 01-05. Whole script, F5.
-- It runs inside a transaction that is ROLLED BACK at the end, so it leaves
-- NO test data behind. Read the results in the "Messages" tab:
--     NOTICE:  PASS T04 ...      NOTICE:  FAIL T07 ...      NOTICE:  RESULT: 20 passed, 0 failed
-- Take a screenshot of the Messages tab for the report ("database testing results").
-- =====================================================================
BEGIN;

DO $$
DECLARE
    passed int := 0;  failed int := 0;
    v_farmer bigint;  v_farmer2 bigint;  v_crop bigint;  v_buyer bigint;
    v_l1 bigint;  v_l2 bigint;  v_order bigint;
    v_qty numeric;  v_status text;  v_n int;  v_num numeric;
BEGIN
    -- ---------- test data ----------
    INSERT INTO farmers (name, phone, region, district) VALUES ('TEST Farmer', '+23276000001', 'Southern Province', 'Bo') RETURNING id INTO v_farmer;
    INSERT INTO farmers (name, phone, region, district) VALUES ('TEST Farmer 2', '+23276000002', 'Eastern Province', 'Kono') RETURNING id INTO v_farmer2;
    INSERT INTO crops (name, category, growing_days) VALUES ('TEST Crop', 'Cereal', 100) RETURNING id INTO v_crop;
    INSERT INTO buyers (name, phone, region, buyer_type) VALUES ('TEST Buyer', '+23275000003', 'Western Area', 'Trader') RETURNING id INTO v_buyer;
    INSERT INTO listings (farmer_id, crop_id, quantity_kg, price_per_kg, harvest_date) VALUES (v_farmer, v_crop, 100, 10, CURRENT_DATE) RETURNING id INTO v_l1;
    INSERT INTO listings (farmer_id, crop_id, quantity_kg, price_per_kg, harvest_date) VALUES (v_farmer2, v_crop, 50, 20, CURRENT_DATE) RETURNING id INTO v_l2;

    -- ---------- constraints and keys ----------
    BEGIN
        INSERT INTO listings (farmer_id, crop_id, quantity_kg, price_per_kg) VALUES (-1, v_crop, 1, 1);
        failed := failed + 1; RAISE NOTICE 'FAIL T01 listing with a missing farmer was accepted';
    EXCEPTION WHEN foreign_key_violation THEN
        passed := passed + 1; RAISE NOTICE 'PASS T01 foreign key rejects a listing for a farmer that does not exist';
    END;

    BEGIN
        INSERT INTO farmers (name, phone, region) VALUES ('Bad Phone', 'abc', 'Bo');
        failed := failed + 1; RAISE NOTICE 'FAIL T02 invalid phone number was accepted';
    EXCEPTION WHEN check_violation THEN
        passed := passed + 1; RAISE NOTICE 'PASS T02 CHECK constraint rejects an invalid Sierra Leone phone number';
    END;

    BEGIN
        INSERT INTO listings (farmer_id, crop_id, quantity_kg, price_per_kg) VALUES (v_farmer, v_crop, 10, -5);
        failed := failed + 1; RAISE NOTICE 'FAIL T03 negative price was accepted';
    EXCEPTION WHEN raise_exception OR check_violation THEN
        passed := passed + 1; RAISE NOTICE 'PASS T03 negative price rejected (trigger / CHECK)';
    END;

    BEGIN
        DELETE FROM farmers WHERE id = v_farmer;
        failed := failed + 1; RAISE NOTICE 'FAIL T04 farmer with listings was deleted';
    EXCEPTION WHEN foreign_key_violation THEN
        passed := passed + 1; RAISE NOTICE 'PASS T04 ON DELETE RESTRICT protects a farmer that has listings';
    END;

    -- ---------- stored procedure: place order ----------
    CALL agri_place_order(v_l1, v_buyer, 30, 'Orange Money', 'TEST-REF-1', 'paid');
    SELECT quantity_kg INTO v_qty FROM listings WHERE id = v_l1;
    IF v_qty = 70 THEN passed := passed + 1; RAISE NOTICE 'PASS T05 agri_place_order reduced stock from 100 to 70';
    ELSE failed := failed + 1; RAISE NOTICE 'FAIL T05 stock is % (expected 70)', v_qty; END IF;

    SELECT id, total_amount INTO v_order, v_num FROM orders WHERE payment_ref = 'TEST-REF-1';
    IF v_num = 300.00 THEN passed := passed + 1; RAISE NOTICE 'PASS T06 order total calculated by the database: 30 kg x 10 = 300.00';
    ELSE failed := failed + 1; RAISE NOTICE 'FAIL T06 total is % (expected 300.00)', v_num; END IF;

    BEGIN
        CALL agri_place_order(v_l1, v_buyer, 500, 'Orange Money', 'TEST-REF-X', 'paid');
        failed := failed + 1; RAISE NOTICE 'FAIL T07 overselling was allowed';
    EXCEPTION WHEN raise_exception THEN
        passed := passed + 1; RAISE NOTICE 'PASS T07 overselling rejected: %', SQLERRM;
    END;

    SELECT COUNT(*) INTO v_n FROM orders WHERE payment_ref = 'TEST-REF-X';
    SELECT quantity_kg INTO v_qty FROM listings WHERE id = v_l1;
    IF v_n = 0 AND v_qty = 70 THEN passed := passed + 1; RAISE NOTICE 'PASS T08 the failed order left no order row and no stock change (atomic)';
    ELSE failed := failed + 1; RAISE NOTICE 'FAIL T08 partial data after a failed order'; END IF;

    -- ---------- triggers: cancel / status rules ----------
    CALL agri_update_order_status(v_order::integer, 'cancelled');
    SELECT quantity_kg INTO v_qty FROM listings WHERE id = v_l1;
    IF v_qty = 100 THEN passed := passed + 1; RAISE NOTICE 'PASS T09 trigger restored the stock after cancelling (back to 100)';
    ELSE failed := failed + 1; RAISE NOTICE 'FAIL T09 stock is % (expected 100)', v_qty; END IF;

    BEGIN
        CALL agri_update_order_status(v_order::integer, 'paid');
        failed := failed + 1; RAISE NOTICE 'FAIL T10 a cancelled order was reopened';
    EXCEPTION WHEN raise_exception THEN
        passed := passed + 1; RAISE NOTICE 'PASS T10 cancelled order cannot be reopened: %', SQLERRM;
    END;

    CALL agri_place_order(v_l1, v_buyer, 10, 'Afrimoney', 'TEST-REF-2', 'paid');
    SELECT id INTO v_order FROM orders WHERE payment_ref = 'TEST-REF-2';
    CALL agri_update_order_status(v_order::integer, 'delivered');
    BEGIN
        CALL agri_update_order_status(v_order::integer, 'cancelled');
        failed := failed + 1; RAISE NOTICE 'FAIL T11 a delivered order was cancelled';
    EXCEPTION WHEN raise_exception THEN
        passed := passed + 1; RAISE NOTICE 'PASS T11 delivered order cannot be cancelled: %', SQLERRM;
    END;

    -- ---------- sell-out ----------
    CALL agri_place_order(v_l1, v_buyer, 90, 'Bank Transfer', 'TEST-REF-3', 'paid');
    SELECT status INTO v_status FROM listings WHERE id = v_l1;
    IF v_status = 'sold_out' THEN passed := passed + 1; RAISE NOTICE 'PASS T12 listing became sold_out when stock reached 0';
    ELSE failed := failed + 1; RAISE NOTICE 'FAIL T12 status is % (expected sold_out)', v_status; END IF;

    BEGIN
        CALL agri_place_order(v_l1, v_buyer, 1, 'Orange Money', 'TEST-REF-4', 'paid');
        failed := failed + 1; RAISE NOTICE 'FAIL T13 order accepted on a sold-out listing';
    EXCEPTION WHEN raise_exception THEN
        passed := passed + 1; RAISE NOTICE 'PASS T13 sold-out listing cannot be ordered';
    END;

    -- ---------- views and functions ----------
    SELECT COUNT(*) INTO v_n FROM v_active_listings WHERE listing_id = v_l2;
    IF v_n = 1 THEN passed := passed + 1; RAISE NOTICE 'PASS T14 view v_active_listings shows the active listing';
    ELSE failed := failed + 1; RAISE NOTICE 'FAIL T14 v_active_listings returned % rows', v_n; END IF;

    SELECT average_price_per_kg_nle INTO v_num FROM v_crop_market_summary WHERE crop_id = v_crop;
    IF v_num = 20.00 THEN passed := passed + 1; RAISE NOTICE 'PASS T15 view v_crop_market_summary averages only active listings (20.00)';
    ELSE failed := failed + 1; RAISE NOTICE 'FAIL T15 average is % (expected 20.00)', v_num; END IF;

    IF agri_farmer_credit_score(v_farmer) = 21 THEN passed := passed + 1; RAISE NOTICE 'PASS T16 agri_farmer_credit_score = 21 (2 sales, NLe 1000)';
    ELSE failed := failed + 1; RAISE NOTICE 'FAIL T16 credit score is % (expected 21)', agri_farmer_credit_score(v_farmer); END IF;

    SELECT credit_score INTO v_n FROM v_farmer_sales_summary WHERE farmer_id = v_farmer;
    IF v_n = 21 THEN passed := passed + 1; RAISE NOTICE 'PASS T17 view v_farmer_sales_summary agrees with the function (21)';
    ELSE failed := failed + 1; RAISE NOTICE 'FAIL T17 view credit score is % (expected 21)', v_n; END IF;

    -- ---------- trigger: price history, updated_at ----------
    UPDATE listings SET price_per_kg = 12 WHERE id = v_l1;
    SELECT COUNT(*) INTO v_n FROM price_history WHERE listing_id = v_l1;
    IF v_n = 2 THEN passed := passed + 1; RAISE NOTICE 'PASS T18 price_history recorded the first price and the change (2 rows)';
    ELSE failed := failed + 1; RAISE NOTICE 'FAIL T18 price_history has % rows (expected 2)', v_n; END IF;

    UPDATE farmers SET updated_at = '2000-01-01', district = 'Kenema' WHERE id = v_farmer;
    IF (SELECT updated_at FROM farmers WHERE id = v_farmer) > '2020-01-01' THEN
        passed := passed + 1; RAISE NOTICE 'PASS T19 trigger refreshed updated_at automatically';
    ELSE failed := failed + 1; RAISE NOTICE 'FAIL T19 updated_at was not refreshed'; END IF;

    -- ---------- login accounts ----------
    BEGIN
        INSERT INTO users (username, password_hash, role) VALUES ('test_nolink', 'x', 'farmer');
        failed := failed + 1; RAISE NOTICE 'FAIL T20 farmer account without a profile was accepted';
    EXCEPTION WHEN check_violation THEN
        passed := passed + 1; RAISE NOTICE 'PASS T20 an account must be linked to exactly one matching profile';
    END;

    INSERT INTO users (username, password_hash, role, farmer_id) VALUES ('test_user', 'x', 'farmer', v_farmer);
    BEGIN
        INSERT INTO users (username, password_hash, role, farmer_id) VALUES ('TEST_USER', 'x', 'farmer', v_farmer2);
        failed := failed + 1; RAISE NOTICE 'FAIL T21 duplicate username (different capitals) was accepted';
    EXCEPTION WHEN unique_violation THEN
        passed := passed + 1; RAISE NOTICE 'PASS T21 usernames are unique regardless of capital letters';
    END;

    RAISE NOTICE 'RESULT: % passed, % failed', passed, failed;
    IF failed > 0 THEN RAISE WARNING 'Some database tests FAILED - read the FAIL lines above'; END IF;
END;
$$;

ROLLBACK;   -- removes every TEST row; the real data is untouched
