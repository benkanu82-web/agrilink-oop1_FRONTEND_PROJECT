"""Offline unit tests (no database, no GUI): models, business rules, orders, pictures."""
import unittest

from agrilink.errors import InsufficientStockError, RepositoryError, ValidationError
from agrilink.models import (Agent, Alert, Buyer, CreditScoreMixin, Crop, Entity, Farmer, Listing,
                             Payment, Person, PriceAlert, User, WeatherAlert, YieldRecord)
from tests.helpers import make_stack


class ModelTests(unittest.TestCase):
    def test_abstract_classes_cannot_be_created(self):
        for cls, args in ((Entity, ()), (Alert, ("Bo", "x")), (Payment, ())):
            with self.assertRaises(TypeError):
                cls(*args)

    def test_encapsulation_validates_sierra_leone_phone(self):
        farmer = Farmer("Mariama", "+23276501234", "Southern Province")
        for bad in ("abc", "12345", "+255712345678"):
            with self.assertRaises(ValidationError):
                farmer.phone = bad
        with self.assertRaises(ValidationError):
            farmer.name = "  "
        farmer.phone = "076 501 234"
        self.assertEqual(farmer.phone, "+23276501234")
        farmer.phone = "+232 77 612 345"
        self.assertEqual(farmer.phone, "+23277612345")

    def test_inheritance(self):
        self.assertTrue(issubclass(Farmer, Person) and issubclass(Farmer, CreditScoreMixin))
        self.assertTrue(issubclass(Buyer, Person) and issubclass(Agent, Person))
        self.assertIn("Supermarket buyer", Buyer("Shop", "075333444", "Western Area", "Supermarket").describe())
        self.assertEqual(Farmer("A", "075333444", "R", "D").location, ("R", "D"))

    def test_polymorphic_alerts(self):
        w = WeatherAlert("Bo", "Heavy rain", "Harvest early.")
        p = PriceAlert("Bo", "Rice", "NLe 22 per kg")
        self.assertTrue(w.message().startswith("WEATHER ALERT"))
        self.assertTrue(p.message().startswith("PRICE UPDATE"))
        self.assertEqual(len(WeatherAlert("Bo", "x" * 300).sms()), 160)
        self.assertIsInstance(Alert.from_dict({"kind": "price", "region": "R", "subject": "S", "detail": ""}), PriceAlert)

    def test_yield(self):
        self.assertEqual(YieldRecord(1, 1, "2026A", 2, 5200).yield_per_ha, 2600.0)

    def test_user_must_match_one_profile(self):
        User("kamara", "hash", "farmer", farmer_id=1)
        with self.assertRaises(ValidationError):
            User("kamara", "hash", "farmer")                       # no profile
        with self.assertRaises(ValidationError):
            User("kamara", "hash", "farmer", farmer_id=1, buyer_id=2)
        with self.assertRaises(ValidationError):
            User("ab", "hash", "agent", agent_id=1)                # username too short
        self.assertEqual(User("Kamara.S", "h", "customer", buyer_id=4).username, "kamara.s")


class OrderTests(unittest.TestCase):
    def setUp(self):
        self.s, _ = make_stack()

    def test_place_order_reduces_stock(self):
        order = self.s.place_order(1, 1, 100, "Orange Money")
        self.assertEqual((order.status, order.total_amount), ("paid", 2200.0))
        self.assertTrue(order.payment_ref.startswith("OM-"))
        self.assertEqual(self.s.listings.get(1).quantity_kg, 400)

    def test_cash_order_is_pending(self):
        self.assertEqual(self.s.place_order(1, 1, 10, "Cash on Delivery").status, "pending")

    def test_too_much_is_rejected_and_stock_unchanged(self):
        with self.assertRaises(InsufficientStockError):
            self.s.place_order(1, 1, 9999)
        self.assertEqual(self.s.listings.get(1).quantity_kg, 500)
        self.assertEqual(self.s.orders.list_all(), [])

    def test_bad_quantity(self):
        for q in (0, -5):
            with self.assertRaises(ValidationError):
                self.s.place_order(1, 1, q)

    def test_sell_out_and_cancel(self):
        order = self.s.place_order(1, 1, 500)
        self.assertEqual(self.s.listings.get(1).status, "sold_out")
        with self.assertRaises(ValidationError):
            self.s.place_order(1, 1, 1)
        self.s.cancel_order(order.id)
        listing = self.s.listings.get(1)
        self.assertEqual((listing.quantity_kg, listing.status), (500, "active"))

    def test_status_rules(self):
        order = self.s.place_order(1, 1, 50)
        self.s.set_order_status(order.id, "delivered")
        with self.assertRaises(ValidationError):
            self.s.cancel_order(order.id)                          # delivered cannot be cancelled
        other = self.s.place_order(1, 1, 50)
        self.s.cancel_order(other.id)
        with self.assertRaises(ValidationError):
            self.s.set_order_status(other.id, "paid")              # cancelled is final
        self.assertEqual(self.s.listings.get(1).quantity_kg, 450)  # cancel returned only its own 50

    def test_summaries(self):
        self.s.place_order(1, 1, 100)
        self.assertEqual(self.s.market_prices()["Rice"], 22.0)
        self.assertEqual(self.s.yield_per_hectare()["Rice"], 1500.0)
        self.assertGreater(self.s.farmer_credit_score(1), 0)

    def test_role_dashboards_stats(self):
        self.s.place_order(1, 1, 100)
        farmer = self.s.farmer_stats(1)
        self.assertEqual((farmer["Orders received"], farmer["Earnings (NLe)"]), (1, 2200.0))
        self.assertEqual(self.s.earnings_by_crop(1), {"Rice": 2200.0})
        customer = self.s.customer_stats(1)
        self.assertEqual((customer["Orders"], customer["Kg bought"]), (1, 100.0))
        self.assertEqual(self.s.spend_by_crop(1), {"Rice": 2200.0})
        self.assertEqual(self.s.farmer_stats(2)["Orders received"], 0)    # other farmer sees nothing
        self.assertEqual(self.s.system_stats()["Orders"], 1)


class StorageTests(unittest.TestCase):
    def test_find_by_and_unknown_column(self):
        s, _ = make_stack()
        self.assertEqual(len(s.listings.find_by("farmer_id", 1)), 1)
        with self.assertRaises(RepositoryError):
            s.listings.find_by("nope", 1)

    def test_photos(self):
        s, _ = make_stack()
        self.assertIsNone(s.farmers.get_photo(1))
        s.farmers.set_photo(1, b"\x89PNGfake")
        self.assertEqual(s.farmers.get_photo(1), b"\x89PNGfake")
        self.assertEqual(s.farmers.photos_for([1, 2]), {1: b"\x89PNGfake"})
        s.farmers.set_photo(1, None)
        self.assertIsNone(s.farmers.get_photo(1))
        with self.assertRaises(RepositoryError):
            s.listings.set_photo(1, b"x")                          # listings have no picture column

    def test_has_photo_flags(self):
        self.assertTrue(Farmer.HAS_PHOTO and Buyer.HAS_PHOTO and Crop.HAS_PHOTO)
        self.assertFalse(Listing.HAS_PHOTO or Agent.HAS_PHOTO)


if __name__ == "__main__":
    unittest.main()


class FixesAfterManualTesting(unittest.TestCase):
    def test_new_listing_starts_active_and_needs_stock(self):
        from agrilink.errors import ValidationError
        from agrilink.models import Listing
        service, _ = make_stack()
        farmer, crop = service.farmers.list_all()[0], service.crops.list_all()[0]
        listing = service.add_listing(Listing(farmer.id, crop.id, 40, 10, status="withdrawn"))
        self.assertEqual(service.listings.get(listing.id).status, "active")
        with self.assertRaises(ValidationError):
            service.add_listing(Listing(farmer.id, crop.id, 0, 10))

    def test_sold_out_and_restock_are_automatic(self):
        service, _ = make_stack()
        listing = service.listings.list_all()[0]
        listing.quantity_kg = 0
        service.update_listing(listing)
        self.assertEqual(service.listings.get(listing.id).status, "sold_out")
        listing.quantity_kg = 25
        service.update_listing(listing)
        self.assertEqual(service.listings.get(listing.id).status, "active")

    def test_other_crop_is_reused_not_duplicated(self):
        service, _ = make_stack()
        a = service.get_or_create_crop("okra", "Vegetable")
        b = service.get_or_create_crop("  Okra ")
        self.assertEqual(a.id, b.id)

    def test_sms_goes_to_every_farmer_in_the_province(self):
        from agrilink.models import Alert
        service, _ = make_stack()
        alert = next(a for a in service.alerts.list_all() if a.region == "Southern Province")
        n = service.send_alert_sms(alert)
        expected = len([f for f in service.farmers.list_all() if f.region == "Southern Province"])
        self.assertEqual(n, expected)
        self.assertEqual(len(service.sms.list_all()), expected)

    def test_tribe_list_has_sierra_leone_tribes(self):
        from agrilink.models import Farmer
        self.assertIn("Limba", Farmer.TRIBES)
        self.assertEqual(Farmer("A B", "076 111 222", "Western Area", language="Unknown").language, "Other")
