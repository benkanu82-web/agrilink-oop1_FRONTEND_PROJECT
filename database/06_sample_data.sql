-- =====================================================================
-- AgriLink Sierra Leone | 06_sample_data.sql | Realistic sample data
-- Names, numbers and businesses are INVENTED. Runs only when the database is
-- still empty, so it can never duplicate or overwrite your real data.
-- Run AFTER 01-05 (pgAdmin Query Tool) or:  python load_sample_data.py
--
-- Demo logins created here (change them for real use):
--     agent    / Agent@2026      (administrator)
--     mariama  / Farmer@2026     (farmer, Bo)
--     abdul    / Farmer@2026     (farmer, Port Loko)
--     aberdeen / Buyer@2026      (customer, Freetown supermarket)
-- Passwords are stored as salted PBKDF2 hashes, never as text.
-- Orders are created with the stored procedure so stock stays correct.
-- =====================================================================
DO $$
DECLARE
    v_rice bigint; v_cassava bigint; v_groundnut bigint; v_pepper bigint;
    v_sweet bigint; v_cocoa bigint; v_okra bigint;
    v_mariama bigint; v_abdul bigint; v_fatmata bigint; v_mohamed bigint; v_isatu bigint; v_ibrahim bigint;
    v_aberdeen bigint; v_kadi bigint; v_makeni bigint; v_bo bigint;
    v_agent bigint;
    v_l_rice bigint; v_l_cassava bigint; v_l_groundnut bigint; v_l_pepper bigint;
    v_l_sweet bigint; v_l_cocoa bigint; v_l_okra bigint; v_l_rice2 bigint;
    v_order bigint;
BEGIN
    IF EXISTS (SELECT 1 FROM farmers) OR EXISTS (SELECT 1 FROM crops) OR EXISTS (SELECT 1 FROM users) THEN
        RAISE NOTICE 'Sample data skipped: the database already contains data.';
        RETURN;
    END IF;

    -- crops
    INSERT INTO crops (name, category, growing_days) VALUES ('Rice', 'Cereal', 120) RETURNING id INTO v_rice;
    INSERT INTO crops (name, category, growing_days) VALUES ('Cassava', 'Root & tuber', 270) RETURNING id INTO v_cassava;
    INSERT INTO crops (name, category, growing_days) VALUES ('Groundnut', 'Legume', 110) RETURNING id INTO v_groundnut;
    INSERT INTO crops (name, category, growing_days) VALUES ('Hot pepper', 'Vegetable', 90) RETURNING id INTO v_pepper;
    INSERT INTO crops (name, category, growing_days) VALUES ('Sweet potato', 'Root & tuber', 120) RETURNING id INTO v_sweet;
    INSERT INTO crops (name, category, growing_days) VALUES ('Cocoa', 'Cash crop', 1460) RETURNING id INTO v_cocoa;
    INSERT INTO crops (name, category, growing_days) VALUES ('Okra', 'Vegetable', 60) RETURNING id INTO v_okra;

    -- farmers
    INSERT INTO farmers (name, phone, region, district, language) VALUES ('Mariama Kamara', '+23276501234', 'Southern Province', 'Bo', 'Mende') RETURNING id INTO v_mariama;
    INSERT INTO farmers (name, phone, region, district, language) VALUES ('Abdul Kargbo', '+23277612345', 'North West Province', 'Port Loko', 'Temne') RETURNING id INTO v_abdul;
    INSERT INTO farmers (name, phone, region, district, language) VALUES ('Fatmata Sesay', '+23288234567', 'Eastern Province', 'Kenema', 'Mende') RETURNING id INTO v_fatmata;
    INSERT INTO farmers (name, phone, region, district, language) VALUES ('Mohamed Bangura', '+23230456789', 'Northern Province', 'Bombali', 'Temne') RETURNING id INTO v_mohamed;
    INSERT INTO farmers (name, phone, region, district, language) VALUES ('Isatu Conteh', '+23278345678', 'Eastern Province', 'Kono', 'Krio') RETURNING id INTO v_isatu;
    INSERT INTO farmers (name, phone, region, district, language) VALUES ('Ibrahim Koroma', '+23275222333', 'Northern Province', 'Tonkolili', 'Limba') RETURNING id INTO v_ibrahim;

    -- customers (buyers)
    INSERT INTO buyers (name, phone, region, buyer_type, district) VALUES ('Aberdeen Fresh Foods', '+23279811222', 'Western Area', 'Supermarket', 'Freetown') RETURNING id INTO v_aberdeen;
    INSERT INTO buyers (name, phone, region, buyer_type, district) VALUES ('Mama Kadi''s Cookshop', '+23275333444', 'Western Area', 'Restaurant', 'Freetown') RETURNING id INTO v_kadi;
    INSERT INTO buyers (name, phone, region, buyer_type, district) VALUES ('Makeni Rice Traders', '+23233555666', 'Northern Province', 'Trader', 'Bombali') RETURNING id INTO v_makeni;
    INSERT INTO buyers (name, phone, region, buyer_type, district) VALUES ('Bo Agro Processors', '+23277888999', 'Southern Province', 'Processor', 'Bo') RETURNING id INTO v_bo;

    -- agent
    INSERT INTO agents (name, phone, region) VALUES ('Sulaiman Conteh', '+23278100200', 'Western Area') RETURNING id INTO v_agent;

    -- login accounts (password hashes only)
    INSERT INTO users (username, password_hash, role, agent_id)  VALUES ('agent',    'pbkdf2_sha256$200000$bc9e452c31b0cf1e8f692013aff9d1d0$faceeb7b956c1cb1be56598e973dfe291bb5aba28aaed0ecd52451a29a42c202',    'agent',    v_agent);
    INSERT INTO users (username, password_hash, role, farmer_id) VALUES ('mariama',  'pbkdf2_sha256$200000$7827a72d6b0fae47bb0516fe338ae33b$1baa1b44272285f19f7e173dde033d009babcdf47f8b4ed54e7b1a3728e87b85',  'farmer',   v_mariama);
    INSERT INTO users (username, password_hash, role, farmer_id) VALUES ('abdul',    'pbkdf2_sha256$200000$9e5d44f72ec527928d3fbafb668a2b07$85c0c3e933ba5685c04e8b9534bbf1c731a3e383b672e6d5d83dea50122cab9d',    'farmer',   v_abdul);
    INSERT INTO users (username, password_hash, role, buyer_id)  VALUES ('aberdeen', 'pbkdf2_sha256$200000$283c64d23e8396685a4b612da5b562ec$c9a73f77f53f2063dc314ee94697fb2fbbe45b3e01829ee2cbfc2b15c8aa9037', 'customer', v_aberdeen);

    -- listings (prices in New Leones per kg)
    INSERT INTO listings (farmer_id, crop_id, quantity_kg, price_per_kg, harvest_date) VALUES (v_mariama, v_rice, 500, 22.00, CURRENT_DATE - 10) RETURNING id INTO v_l_rice;
    INSERT INTO listings (farmer_id, crop_id, quantity_kg, price_per_kg, harvest_date) VALUES (v_abdul, v_cassava, 800, 8.00, CURRENT_DATE - 6) RETURNING id INTO v_l_cassava;
    INSERT INTO listings (farmer_id, crop_id, quantity_kg, price_per_kg, harvest_date) VALUES (v_fatmata, v_groundnut, 200, 35.00, CURRENT_DATE - 14) RETURNING id INTO v_l_groundnut;
    INSERT INTO listings (farmer_id, crop_id, quantity_kg, price_per_kg, harvest_date) VALUES (v_mohamed, v_pepper, 100, 40.00, CURRENT_DATE - 3) RETURNING id INTO v_l_pepper;
    INSERT INTO listings (farmer_id, crop_id, quantity_kg, price_per_kg, harvest_date) VALUES (v_isatu, v_sweet, 350, 9.50, CURRENT_DATE - 8) RETURNING id INTO v_l_sweet;
    INSERT INTO listings (farmer_id, crop_id, quantity_kg, price_per_kg, harvest_date) VALUES (v_ibrahim, v_cocoa, 150, 55.00, CURRENT_DATE - 20) RETURNING id INTO v_l_cocoa;
    INSERT INTO listings (farmer_id, crop_id, quantity_kg, price_per_kg, harvest_date) VALUES (v_isatu, v_okra, 60, 18.00, CURRENT_DATE - 2) RETURNING id INTO v_l_okra;
    INSERT INTO listings (farmer_id, crop_id, quantity_kg, price_per_kg, harvest_date) VALUES (v_fatmata, v_rice, 400, 23.50, CURRENT_DATE - 12) RETURNING id INTO v_l_rice2;

    -- a price change, so price_history shows a trend (the trigger records it)
    UPDATE listings SET price_per_kg = 23.00 WHERE id = v_l_rice;

    -- yield records
    INSERT INTO yield_records (farmer_id, crop_id, season, area_ha, harvested_kg, lost_kg) VALUES (v_mariama, v_rice, '2026A', 2.0, 3000, 240);
    INSERT INTO yield_records (farmer_id, crop_id, season, area_ha, harvested_kg, lost_kg) VALUES (v_abdul, v_cassava, '2026A', 1.5, 12000, 1800);
    INSERT INTO yield_records (farmer_id, crop_id, season, area_ha, harvested_kg, lost_kg) VALUES (v_fatmata, v_groundnut, '2026A', 0.8, 640, 64);
    INSERT INTO yield_records (farmer_id, crop_id, season, area_ha, harvested_kg, lost_kg) VALUES (v_fatmata, v_rice, '2026A', 1.2, 1900, 95);
    INSERT INTO yield_records (farmer_id, crop_id, season, area_ha, harvested_kg, lost_kg) VALUES (v_isatu, v_sweet, '2026A', 1.0, 4200, 630);
    INSERT INTO yield_records (farmer_id, crop_id, season, area_ha, harvested_kg, lost_kg) VALUES (v_mariama, v_rice, '2025B', 1.8, 2500, 125);

    -- orders (through the stored procedure, so stock is reduced in the same transaction)
    CALL agri_place_order(v_l_rice, v_aberdeen, 100, 'Orange Money', 'OM-SAMPLE01', 'paid');
    CALL agri_place_order(v_l_cassava, v_kadi, 150, 'Afrimoney', 'AF-SAMPLE02', 'paid');
    CALL agri_place_order(v_l_groundnut, v_aberdeen, 40, 'Cash on Delivery', 'COD-SAMPLE03', 'pending');
    CALL agri_place_order(v_l_rice2, v_makeni, 120, 'Bank Transfer', 'BT-SAMPLE04', 'paid');
    CALL agri_place_order(v_l_sweet, v_kadi, 50, 'Orange Money', 'OM-SAMPLE05', 'paid');
    CALL agri_place_order(v_l_pepper, v_kadi, 20, 'Orange Money', 'OM-SAMPLE06', 'paid');

    SELECT id INTO v_order FROM orders WHERE payment_ref = 'OM-SAMPLE01';
    CALL agri_update_order_status(v_order::integer, 'delivered');
    SELECT id INTO v_order FROM orders WHERE payment_ref = 'AF-SAMPLE02';
    CALL agri_update_order_status(v_order::integer, 'delivered');
    -- harvest planner (planting date = today minus some days, so "days left" always looks realistic)
    INSERT INTO plantings (farmer_id, crop_id, planted_on, area_ha) VALUES (v_mariama, v_rice,    CURRENT_DATE - 100, 1.5);
    INSERT INTO plantings (farmer_id, crop_id, planted_on, area_ha) VALUES (v_abdul,   v_cassava, CURRENT_DATE - 30,  2.0);
    INSERT INTO plantings (farmer_id, crop_id, planted_on, area_ha) VALUES (v_mohamed, v_pepper,  CURRENT_DATE - 95,  0.5);
    INSERT INTO plantings (farmer_id, crop_id, planted_on, area_ha) VALUES (v_fatmata, v_groundnut, CURRENT_DATE - 60, 0.8);

    -- ratings (only delivered orders can be rated; a trigger checks this)
    SELECT id INTO v_order FROM orders WHERE payment_ref = 'OM-SAMPLE01';
    INSERT INTO reviews (order_id, farmer_id, buyer_id, rating, comment) VALUES (v_order, v_mariama, v_aberdeen, 5, 'Clean rice, on time.');
    SELECT id INTO v_order FROM orders WHERE payment_ref = 'AF-SAMPLE02';
    INSERT INTO reviews (order_id, farmer_id, buyer_id, rating, comment) VALUES (v_order, v_abdul, v_kadi, 4, 'Good cassava.');

    SELECT id INTO v_order FROM orders WHERE payment_ref = 'OM-SAMPLE06';
    CALL agri_update_order_status(v_order::integer, 'cancelled');      -- stock returns to the pepper listing

    -- alerts
    INSERT INTO alerts (kind, region, subject, detail) VALUES ('weather', 'Southern Province', 'Heavy rain expected this week', 'Harvest and dry your rice early.');
    INSERT INTO alerts (kind, region, subject, detail) VALUES ('weather', 'Northern Province', 'Dry spell for 10 days', 'Water pepper beds in the evening.');
    INSERT INTO alerts (kind, region, subject, detail) VALUES ('price', 'Western Area', 'Rice', 'NLe 23 per kg in Freetown markets');
    INSERT INTO alerts (kind, region, subject, detail) VALUES ('price', 'Eastern Province', 'Cocoa', 'NLe 55 per kg - buyers collecting in Kenema');

    RAISE NOTICE 'Sample data loaded: 7 crops, 6 farmers, 4 customers, 1 agent, 4 logins, 8 listings, 6 orders.';
END;
$$;
