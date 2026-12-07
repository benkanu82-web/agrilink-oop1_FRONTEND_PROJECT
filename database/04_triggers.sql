-- =====================================================================
-- AgriLink Sierra Leone | 04_triggers.sql | Six trigger functions.
-- A trigger runs automatically inside PostgreSQL when a row changes, so the
-- rules hold no matter which program (the app, pgAdmin, a script) changes data.
-- Safe to run many times.
-- =====================================================================
BEGIN;

-- 1. updated_at is refreshed automatically on every UPDATE ------------------
CREATE OR REPLACE FUNCTION agri_set_updated_at()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;

DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['farmers','buyers','agents','crops','listings',
                             'yield_records','orders','alerts','users','sms_messages','plantings','reviews'] LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_%I_updated_at ON %I', t, t);
        EXECUTE format('CREATE TRIGGER trg_%I_updated_at BEFORE UPDATE ON %I
                        FOR EACH ROW EXECUTE FUNCTION agri_set_updated_at()', t, t);
    END LOOP;
END;
$$;

-- 2. Listing rules: no negative stock, positive price, auto "sold_out" -------
CREATE OR REPLACE FUNCTION agri_validate_listing()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.quantity_kg < 0 THEN
        RAISE EXCEPTION 'Listing quantity cannot be negative';
    END IF;
    IF NEW.price_per_kg <= 0 THEN
        RAISE EXCEPTION 'Listing price per kg must be greater than zero';
    END IF;
    IF NEW.quantity_kg = 0 AND NEW.status = 'active' THEN
        NEW.status := 'sold_out';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_validate_listing ON listings;
CREATE TRIGGER trg_validate_listing
BEFORE INSERT OR UPDATE OF quantity_kg, price_per_kg, status ON listings
FOR EACH ROW EXECUTE FUNCTION agri_validate_listing();

-- 3. New orders must not exceed the stock of an active listing --------------
-- (Validates only; stock is reduced by the stored procedure agri_place_order.)
CREATE OR REPLACE FUNCTION agri_validate_order_stock()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    available_qty  numeric;
    listing_status text;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.listing_id = OLD.listing_id AND NEW.quantity_kg = OLD.quantity_kg THEN
            RETURN NEW;      -- status/payment-only edits need no stock check
        END IF;
        RAISE EXCEPTION 'Changing the listing or quantity of an existing order is not supported';
    END IF;

    SELECT quantity_kg, status INTO available_qty, listing_status
      FROM listings WHERE id = NEW.listing_id FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Listing % does not exist', NEW.listing_id;
    END IF;
    IF listing_status <> 'active' OR available_qty <= 0 THEN
        RAISE EXCEPTION 'Listing % is not available', NEW.listing_id;
    END IF;
    IF NEW.quantity_kg <= 0 OR NEW.quantity_kg > available_qty THEN
        RAISE EXCEPTION 'Requested quantity % kg exceeds available stock % kg',
            NEW.quantity_kg, available_qty;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_validate_order_stock ON orders;
CREATE TRIGGER trg_validate_order_stock
BEFORE INSERT OR UPDATE OF listing_id, quantity_kg ON orders
FOR EACH ROW EXECUTE FUNCTION agri_validate_order_stock();

-- 4. Order status rules: cancelled is final, delivered cannot be cancelled ---
CREATE OR REPLACE FUNCTION agri_order_status_rules()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status = OLD.status THEN
        RETURN NEW;
    END IF;
    IF OLD.status = 'cancelled' THEN
        RAISE EXCEPTION 'A cancelled order cannot be reopened';
    END IF;
    IF OLD.status = 'delivered' AND NEW.status = 'cancelled' THEN
        RAISE EXCEPTION 'A delivered order cannot be cancelled';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_order_status_rules ON orders;
CREATE TRIGGER trg_order_status_rules
BEFORE UPDATE OF status ON orders
FOR EACH ROW EXECUTE FUNCTION agri_order_status_rules();

-- 5. Cancelling an order puts the kilograms back on the listing -------------
CREATE OR REPLACE FUNCTION agri_restore_stock_on_cancel()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status = 'cancelled' AND OLD.status <> 'cancelled' THEN
        UPDATE listings
           SET quantity_kg = quantity_kg + NEW.quantity_kg,
               status = CASE WHEN status = 'sold_out' THEN 'active' ELSE status END
         WHERE id = NEW.listing_id;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_restore_stock_on_cancel ON orders;
CREATE TRIGGER trg_restore_stock_on_cancel
AFTER UPDATE OF status ON orders
FOR EACH ROW EXECUTE FUNCTION agri_restore_stock_on_cancel();

-- 6. Every listed price is remembered (price transparency / trends) ---------
CREATE OR REPLACE FUNCTION agri_log_price_history()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' OR NEW.price_per_kg IS DISTINCT FROM OLD.price_per_kg THEN
        INSERT INTO price_history (listing_id, crop_id, price_per_kg)
        VALUES (NEW.id, NEW.crop_id, NEW.price_per_kg);
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_log_price_history ON listings;
CREATE TRIGGER trg_log_price_history
AFTER INSERT OR UPDATE OF price_per_kg ON listings
FOR EACH ROW EXECUTE FUNCTION agri_log_price_history();

-- 7. A rating is only allowed for a DELIVERED order, by the customer who bought it,
--    and it is always about the farmer who sold it ------------------------------
CREATE OR REPLACE FUNCTION agri_validate_review()
RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    o_status text; o_buyer bigint; o_farmer bigint;
BEGIN
    SELECT o.status, o.buyer_id, l.farmer_id INTO o_status, o_buyer, o_farmer
      FROM orders o JOIN listings l ON l.id = o.listing_id WHERE o.id = NEW.order_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Order % does not exist', NEW.order_id;
    END IF;
    IF o_status <> 'delivered' THEN
        RAISE EXCEPTION 'Only a delivered order can be rated';
    END IF;
    IF o_buyer <> NEW.buyer_id THEN
        RAISE EXCEPTION 'Only the customer who placed the order can rate it';
    END IF;
    NEW.farmer_id := o_farmer;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_validate_review ON reviews;
CREATE TRIGGER trg_validate_review
BEFORE INSERT ON reviews
FOR EACH ROW EXECUTE FUNCTION agri_validate_review();

COMMIT;
