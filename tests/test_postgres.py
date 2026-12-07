"""PostgreSQL integration tests.

They create a throw-away database (e.g. AgriLink -> AgriLink_test) from DATABASE_URL,
build it with the numbered scripts in database/, run the checks, and drop it again.
Your real AgriLink database is never touched. Skipped automatically when
DATABASE_URL / psycopg are missing, so the offline tests still pass anywhere.

Run:  python -m unittest tests.test_postgres -v
"""
from __future__ import annotations

import os
import unittest
from pathlib import Path
from urllib.parse import urlparse, urlunparse

try:
    import psycopg
    from psycopg.rows import dict_row
    from agrilink.config import ENV_PATH, load_config
    HAVE_PSYCOPG = True
except ImportError:                      # psycopg or python-dotenv not installed
    HAVE_PSYCOPG = False
    ENV_PATH = Path("/nonexistent")

from agrilink.errors import AuthError, InsufficientStockError, RepositoryError, ValidationError
from agrilink.models import (Agent, Alert, Buyer, Crop, Farmer, Listing, Order, Planting, Review,
                             SmsMessage, User, YieldRecord)

ENTITIES = (Farmer, Buyer, Agent, Crop, Listing, YieldRecord, Order, Alert, User, SmsMessage, Planting, Review)


def _swap_dbname(dsn: str, name: str) -> str:
    return urlunparse(urlparse(dsn)._replace(path="/" + name))


@unittest.skipUnless(HAVE_PSYCOPG and (os.getenv("DATABASE_URL") or ENV_PATH.exists()),
                     "psycopg or DATABASE_URL not available")
class PostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from agrilink.db import run_migrations
        cls.base_dsn = load_config()
        name = urlparse(cls.base_dsn).path.lstrip("/") or "postgres"
        cls.dbname = f"{name}_test"
        cls.dsn = _swap_dbname(cls.base_dsn, cls.dbname)
        admin = _swap_dbname(cls.base_dsn, "postgres")
        with psycopg.connect(admin, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{cls.dbname}"')
            conn.execute(f'CREATE DATABASE "{cls.dbname}"')
        cls.applied = run_migrations(cls.dsn)
        run_migrations(cls.dsn)                       # a second run must also succeed (idempotent)

    @classmethod
    def tearDownClass(cls):
        admin = _swap_dbname(cls.base_dsn, "postgres")
        with psycopg.connect(admin, autocommit=True) as conn:
            conn.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                         "WHERE datname = %s AND pid <> pg_backend_pid()", (cls.dbname,))
            conn.execute(f'DROP DATABASE IF EXISTS "{cls.dbname}"')

    def setUp(self):
        from agrilink.auth import AuthService, PasswordHasher
        from agrilink.order_store import PostgresOrderStore
        from agrilink.repository import PostgresRepository
        from agrilink.service import AgriLinkService
        PasswordHasher.ITERATIONS = 1000
        self.repos = {cls: PostgresRepository(cls, self.dsn) for cls in ENTITIES}
        self.service = AgriLinkService(self.repos, PostgresOrderStore(self.dsn))
        self.auth = AuthService(self.repos[User], self.repos[Farmer], self.repos[Buyer], self.repos[Agent])

    def _stock(self, tag):
        farmer = self.service.farmers.add(Farmer(f"{tag} Farmer", "076 000 111", "Southern Province", "Bo"))
        crop = self.service.crops.add(Crop(f"{tag} Crop", "Cereal", 90))
        buyer = self.service.buyers.add(Buyer(f"{tag} Buyer", "075 000 333", "Western Area"))
        listing = self.service.listings.add(Listing(farmer.id, crop.id, 100, 10.0))
        return farmer, crop, buyer, listing

    # ---- structure ----------------------------------------------------------
    def test_all_objects_exist(self):
        with psycopg.connect(self.dsn, row_factory=dict_row) as conn:
            tables = {r["table_name"] for r in conn.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema='public'").fetchall()}
            for t in ("farmers", "buyers", "agents", "crops", "listings", "yield_records",
                      "orders", "alerts", "users", "price_history", "sms_messages", "plantings", "reviews"):
                self.assertIn(t, tables)
            views = {r["table_name"] for r in conn.execute(
                "SELECT table_name FROM information_schema.views WHERE table_schema='public'").fetchall()}
            self.assertEqual(len(views & {"v_farmer_directory", "v_active_listings", "v_order_summary",
                                          "v_farmer_yield_summary", "v_crop_market_summary",
                                          "v_farmer_sales_summary", "v_price_history", "v_farmer_trust",
                                          "v_farmer_ratings", "v_farmer_loss_summary",
                                          "v_upcoming_harvests"}), 11)
            procs = {r["proname"] for r in conn.execute(
                "SELECT proname FROM pg_proc WHERE proname LIKE 'agri_%'").fetchall()}
            for p in ("agri_place_order", "agri_update_order_status", "agri_register_farmer",
                      "agri_farmer_credit_score", "agri_market_price", "agri_price_position"):
                self.assertIn(p, procs)

    # ---- CRUD ---------------------------------------------------------------
    def test_crud_round_trip(self):
        farmer = self.service.farmers.add(Farmer("Test Farmer", "+232 76 000 111", "Southern Province", "Bo"))
        fetched = self.service.farmers.get(farmer.id)
        self.assertEqual((fetched.name, fetched.phone), ("Test Farmer", "+23276000111"))
        fetched.district = "Kenema"
        self.service.farmers.update(fetched)
        self.assertEqual(self.service.farmers.get(farmer.id).district, "Kenema")
        self.assertEqual(len(self.service.farmers.find_by("id", farmer.id)), 1)
        self.service.farmers.delete(farmer.id)
        self.assertIsNone(self.service.farmers.get(farmer.id))

    def test_foreign_key_enforced(self):
        with self.assertRaises(RepositoryError):
            self.service.listings.add(Listing(999999, 999999, 10, 5.0))

    # ---- pictures -----------------------------------------------------------
    def test_photo_round_trip(self):
        farmer, crop, buyer, _ = self._stock("Photo")
        self.service.farmers.set_photo(farmer.id, b"\xff\xd8fakejpeg")
        self.assertEqual(self.service.farmers.get_photo(farmer.id), b"\xff\xd8fakejpeg")
        self.assertEqual(self.service.farmers.photos_for([farmer.id]), {farmer.id: b"\xff\xd8fakejpeg"})
        self.service.farmers.set_photo(farmer.id, None)
        self.assertIsNone(self.service.farmers.get_photo(farmer.id))
        self.service.crops.set_photo(crop.id, b"x")
        self.service.buyers.set_photo(buyer.id, b"y")
        with self.assertRaises(RepositoryError):
            self.service.listings.set_photo(1, b"x")

    # ---- orders use the stored procedure -----------------------------------------
    def test_order_flow_and_cancel(self):
        farmer, crop, buyer, listing = self._stock("Order")
        order = self.service.place_order(listing.id, buyer.id, 30, "Orange Money")
        self.assertEqual((order.status, order.total_amount), ("paid", 300.0))
        self.assertEqual(self.service.listings.get(listing.id).quantity_kg, 70)
        self.service.cancel_order(order.id)
        self.assertEqual(self.service.orders.get(order.id).status, "cancelled")
        self.assertEqual(self.service.listings.get(listing.id).quantity_kg, 100)

    def test_overselling_rejected_and_nothing_saved(self):
        _, _, buyer, listing = self._stock("Oversell")
        with self.assertRaises(InsufficientStockError):
            self.service.place_order(listing.id, buyer.id, 5000, "Orange Money")
        self.assertEqual(self.service.listings.get(listing.id).quantity_kg, 100)
        self.assertEqual(self.service.orders.find_by("listing_id", listing.id), [])

    def test_status_rules_enforced_by_triggers(self):
        _, _, buyer, listing = self._stock("Rules")
        order = self.service.place_order(listing.id, buyer.id, 10, "Afrimoney")
        self.service.set_order_status(order.id, "delivered")
        with self.assertRaises(RepositoryError):
            self.service.cancel_order(order.id)

    def test_sell_out(self):
        _, _, buyer, listing = self._stock("Sellout")
        self.service.place_order(listing.id, buyer.id, 100, "Orange Money")
        self.assertEqual(self.service.listings.get(listing.id).status, "sold_out")

    # ---- triggers / views / functions ---------------------------------------------
    def test_price_history_and_views(self):
        farmer, crop, buyer, listing = self._stock("History")
        listing.price_per_kg = 12
        self.service.listings.update(listing)
        with psycopg.connect(self.dsn, row_factory=dict_row) as conn:
            n = conn.execute("SELECT COUNT(*) AS n FROM price_history WHERE listing_id = %s", (listing.id,)).fetchone()["n"]
            self.assertEqual(n, 2)
            row = conn.execute("SELECT average_price_per_kg_nle FROM v_crop_market_summary WHERE crop_id = %s",
                               (crop.id,)).fetchone()
            self.assertEqual(float(row["average_price_per_kg_nle"]), 12.0)

    def test_credit_score_function_matches_python(self):
        farmer, _, buyer, listing = self._stock("Credit")
        self.service.place_order(listing.id, buyer.id, 50, "Orange Money")
        with psycopg.connect(self.dsn, row_factory=dict_row) as conn:
            db_score = list(conn.execute("SELECT agri_farmer_credit_score(%s)", (farmer.id,)).fetchone().values())[0]
        self.assertEqual(db_score, self.service.farmer_credit_score(farmer.id))

    # ---- newer features: planner, ratings, losses, nearby, fair price ---------------------------
    def test_planting_round_trip_and_view(self):
        from datetime import date, timedelta
        farmer, crop, _, _ = self._stock("Plant")
        planted = date.today() - timedelta(days=30)
        p = self.service.plantings.add(Planting(farmer.id, crop.id, planted, 1.5))
        self.assertEqual(self.service.plantings.get(p.id).planted_on, planted)
        with psycopg.connect(self.dsn, row_factory=dict_row) as conn:
            row = conn.execute("SELECT expected_harvest, days_left FROM v_upcoming_harvests WHERE planting_id = %s",
                               (p.id,)).fetchone()
        self.assertEqual(row["expected_harvest"], planted + timedelta(days=crop.growing_days))
        mine = self.service.upcoming_harvests(farmer_id=farmer.id)
        self.assertEqual(mine[0]["ready"], row["expected_harvest"])
        self.assertEqual(mine[0]["days_left"], row["days_left"])

    def test_rating_rules_in_database_and_python(self):
        farmer, _, buyer, listing = self._stock("Rate")
        order = self.service.place_order(listing.id, buyer.id, 10, "Orange Money")
        with self.assertRaises(ValidationError):                      # Python check: not delivered yet
            self.service.add_review(order.id, buyer.id, 5)
        with self.assertRaises(RepositoryError):                      # the database trigger says the same
            self.service.reviews.add(Review(order.id, farmer.id, buyer.id, 5))
        self.service.set_order_status(order.id, "delivered")
        self.service.add_review(order.id, buyer.id, 4, "Good")
        self.assertEqual(self.service.farmer_rating(farmer.id), (4.0, 1))
        with self.assertRaises(ValidationError):
            self.service.add_review(order.id, buyer.id, 5)            # only once
        with psycopg.connect(self.dsn, row_factory=dict_row) as conn:
            row = conn.execute("SELECT trust_band, review_count, average_rating FROM v_farmer_trust "
                               "WHERE farmer_id = %s", (farmer.id,)).fetchone()
        self.assertEqual((row["trust_band"], row["review_count"], float(row["average_rating"])),
                         (Farmer.trust_band(self.service.farmer_credit_score(farmer.id)), 1, 4.0))

    def test_loss_column_rule_and_view(self):
        farmer, crop, buyer, listing = self._stock("Loss")
        self.service.yields.add(YieldRecord(farmer.id, crop.id, "2026A", 1.0, 1000, 150))
        self.service.place_order(listing.id, buyer.id, 40, "Orange Money")
        with psycopg.connect(self.dsn, row_factory=dict_row) as conn:
            row = conn.execute("SELECT lost_kg, sold_kg, loss_percent FROM v_farmer_loss_summary "
                               "WHERE farmer_id = %s AND crop_id = %s", (farmer.id, crop.id)).fetchone()
            self.assertEqual((float(row["lost_kg"]), float(row["sold_kg"]), float(row["loss_percent"])), (150.0, 40.0, 15.0))
        with self.assertRaises(psycopg.Error):                        # lost cannot exceed harvested
            with psycopg.connect(self.dsn) as conn:
                conn.execute("INSERT INTO yield_records (farmer_id, crop_id, season, area_ha, harvested_kg, lost_kg) "
                             "VALUES (%s, %s, 'bad', 1, 10, 11)", (farmer.id, crop.id))
        python_row = self.service.loss_summary(farmer.id)[0]
        self.assertEqual((python_row["lost_kg"], python_row["sold_kg"], python_row["loss_percent"]), (150.0, 40.0, 15.0))

    def test_buyer_district_round_trip(self):
        buyer = self.service.buyers.add(Buyer("District Buyer", "075 111 999", "Southern Province", "Trader", "Bo"))
        self.assertEqual(self.service.buyers.get(buyer.id).district, "Bo")

    def test_price_position_function_matches_python(self):
        farmer, crop, _, listing = self._stock("Fair")                # one active listing at NLe 10
        with psycopg.connect(self.dsn, row_factory=dict_row) as conn:
            value = list(conn.execute("SELECT agri_price_position(%s, 12)", (crop.id,)).fetchone().values())[0]
        self.assertEqual(float(value), 20.0)
        self.assertEqual(self.service.fair_price_check(crop.id, 12)["percent"], 20.0)

    # ---- accounts / login against PostgreSQL ------------------------------------------
    def test_register_and_login(self):
        farmer, user = self.auth.register_farmer("Login Farmer", "077 123 456", "Eastern Province", "Kono",
                                                 "Krio", "pg_login_farmer", "Farmer2026")
        session = self.auth.login("PG_Login_Farmer", "Farmer2026")
        self.assertEqual((session.role, session.profile_id), ("farmer", farmer.id))
        with self.assertRaises(AuthError):
            self.auth.login("pg_login_farmer", "wrong")
        with self.assertRaises((ValidationError, RepositoryError)):
            self.auth.register_farmer("Dup", "077 123 457", "Eastern Province", "Kono", "Krio",
                                      "pg_login_farmer", "Farmer2026")

    # ---- transaction rollback -----------------------------------------------------------
    def test_transaction_rolls_back_on_error(self):
        with self.assertRaises(psycopg.Error):
            with psycopg.connect(self.dsn, row_factory=dict_row) as conn:
                conn.execute("INSERT INTO crops (name, category, growing_days) VALUES ('Rollback', 'Cereal', 90)")
                conn.execute("INSERT INTO crops (name) VALUES (NULL)")           # NOT NULL violation
        with psycopg.connect(self.dsn, row_factory=dict_row) as conn:
            self.assertIsNone(conn.execute("SELECT 1 FROM crops WHERE name = 'Rollback'").fetchone())


if __name__ == "__main__":
    unittest.main()
