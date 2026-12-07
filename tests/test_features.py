"""Tests for the newer features: fair price, harvest planner, trust + ratings, nearby matching,
post-harvest loss, and the printable receipt / loan report."""
import os
import sys
import unittest
from datetime import date, timedelta
from unittest import mock

from tests import qt_stub

REAL_QT = qt_stub.using_real_qt()
if REAL_QT:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
else:
    qt_stub.install()

from agrilink.errors import ValidationError  # noqa: E402
from agrilink.models import Buyer, Farmer, Listing, Planting, Review, YieldRecord  # noqa: E402
from agrilink.reports import loan_report_html, order_receipt_html  # noqa: E402
from tests.helpers import make_stack  # noqa: E402


class FairPriceTests(unittest.TestCase):
    def setUp(self):
        self.s, _ = make_stack()                       # rice: Mariama asks NLe 22 (farmer 1)

    def test_no_data_when_nobody_else_sells_the_crop(self):
        r = self.s.fair_price_check(1, 50, farmer_id=1)            # her own listing is not compared with itself
        self.assertEqual(r["verdict"], "no_data")

    def test_fair_high_and_low(self):
        self.assertEqual(self.s.fair_price_check(1, 22.5)["verdict"], "fair")
        high = self.s.fair_price_check(1, 30)
        self.assertEqual((high["verdict"], high["percent"]), ("high", 36.4))
        self.assertEqual(self.s.fair_price_check(1, 15)["verdict"], "low")

    def test_text_mentions_the_market(self):
        self.assertIn("ABOVE", self.s.fair_price_text(1, 30))
        self.assertIn("BELOW", self.s.fair_price_text(1, 10))
        self.assertIn("nothing to compare", self.s.fair_price_text(1, 22, farmer_id=1))

    def test_bad_price_rejected(self):
        with self.assertRaises(ValidationError):
            self.s.fair_price_check(1, 0)


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.s, _ = make_stack()

    def test_expected_harvest_uses_growing_days(self):
        p = Planting(1, 1, "2026-01-01", 1)
        self.assertEqual(p.expected_harvest(120), date(2026, 5, 1))

    def test_upcoming_sorted_and_overdue_marked(self):
        rows = self.s.upcoming_harvests()
        self.assertEqual(len(rows), 3)
        self.assertEqual([r["days_left"] < 0 for r in rows], [True, False, False])   # pepper overdue first
        self.assertEqual(rows, sorted(rows, key=lambda r: r["ready"]))
        self.assertIn("overdue", self.s.harvest_text(-3))
        self.assertIn("today", self.s.harvest_text(0))

    def test_filters(self):
        self.assertEqual(len(self.s.upcoming_harvests(farmer_id=1)), 1)
        self.assertEqual(len(self.s.upcoming_harvests(include_overdue=False)), 2)
        self.assertEqual(len(self.s.upcoming_harvests(within_days=25, include_overdue=False)), 1)

    def test_harvested_plants_leave_the_list(self):
        p = self.s.plantings.list_all()[0]
        p.status = "harvested"
        self.s.plantings.update(p)
        self.assertEqual(len(self.s.upcoming_harvests()), 2)

    def test_validation(self):
        with self.assertRaises(ValidationError):
            Planting(1, 1, "not a date")
        with self.assertRaises(ValidationError):
            Planting(1, 1, "2026-01-01", 0)
        with self.assertRaises(ValidationError):
            Planting(1, 1, "2026-01-01", 1, "gone")


class RatingAndTrustTests(unittest.TestCase):
    def setUp(self):
        self.s, _ = make_stack()

    def _delivered(self, listing=1, buyer=1, qty=10):
        order = self.s.place_order(listing, buyer, qty)
        self.s.set_order_status(order.id, "delivered")
        return order

    def test_bands(self):
        self.assertEqual([Farmer.trust_band(x) for x in (0, 1, 29, 30, 69, 70, 100)],
                         ["New", "Bronze", "Bronze", "Silver", "Silver", "Gold", "Gold"])

    def test_rating_rules(self):
        pending = self.s.place_order(1, 1, 5, "Cash on Delivery")
        with self.assertRaises(ValidationError):
            self.s.add_review(pending.id, 1, 5)                    # not delivered yet
        done = self._delivered()
        with self.assertRaises(ValidationError):
            self.s.add_review(done.id, 2, 5)                       # somebody else's order
        with self.assertRaises(ValidationError):
            self.s.add_review(done.id, 1, 6)                       # out of range
        with self.assertRaises(ValidationError):
            self.s.add_review(done.id, 1, 0)
        review = self.s.add_review(done.id, 1, 4, "Good rice")
        self.assertEqual((review.farmer_id, review.rating), (1, 4))
        with self.assertRaises(ValidationError):
            self.s.add_review(done.id, 1, 5)                       # only once per order

    def test_average_and_label(self):
        self.assertEqual(self.s.farmer_rating(1), (None, 0))
        self.s.add_review(self._delivered(qty=5).id, 1, 5)
        self.s.add_review(self._delivered(qty=5).id, 1, 4)
        self.assertEqual(self.s.farmer_rating(1), (4.5, 2))
        self.assertIn("4.5/5 (2)", self.s.trust_label(1))

    def test_bulk_labels_match_single_labels(self):
        self._delivered()
        self.s.add_review(self._delivered(qty=3).id, 1, 3)
        ids = [f.id for f in self.s.farmers.list_all()]
        bulk = self.s.trust_labels(ids)
        for fid in ids:
            self.assertEqual(bulk[fid], self.s.trust_label(fid))

    def test_review_model_validation(self):
        with self.assertRaises(ValidationError):
            Review(1, 1, 1, "five")
        self.assertEqual(len(Review(1, 1, 1, 5, "x" * 500).comment), 300)

    def test_loan_readiness_levels(self):
        self.assertEqual(self.s.loan_readiness(2)["status"], "Not yet")
        self._delivered(listing=1, qty=10)
        self.assertEqual(self.s.loan_readiness(1)["status"], "Almost ready")
        self._delivered(listing=1, qty=10)
        self._delivered(listing=1, qty=10)
        report = self.s.loan_readiness(1)
        self.assertEqual(report["status"], "Ready")
        self.assertEqual(report["to_do"], [])
        self.s.add_review(self._delivered(listing=1, qty=1).id, 1, 1)        # a 1-star rating hurts
        self.assertEqual(self.s.loan_readiness(1)["status"], "Almost ready")
        self.assertIn("ratings", " ".join(self.s.loan_readiness(1)["to_do"]))


class NearbyTests(unittest.TestCase):
    def test_proximity(self):
        s, _ = make_stack()
        mariama = s.farmers.get(1)                                   # Bo, Southern Province
        self.assertEqual(s.proximity("Southern Province", "bo", mariama), 0)     # not case sensitive
        self.assertEqual(s.proximity("Southern Province", "Kenema", mariama), 1)
        self.assertEqual(s.proximity("Southern Province", "", mariama), 1)
        self.assertEqual(s.proximity("Western Area", "Freetown", mariama), 2)
        self.assertEqual(s.proximity("", "", mariama), 2)

    def test_buyer_district_is_saved(self):
        s, auth = make_stack()
        profile, _ = auth.register_customer("Bo Traders", "033 111 222", "Southern Province", "Trader",
                                            "botraders", "Strong@2026", district="Bo")
        self.assertEqual(s.buyers.get(profile.id).district, "Bo")
        self.assertEqual(Buyer("A", "075333444", "Western Area").district, "")


class LossTests(unittest.TestCase):
    def test_model(self):
        y = YieldRecord(1, 1, "2026A", 1, 1000, 250)
        self.assertEqual(y.loss_percent, 25.0)
        self.assertEqual(YieldRecord(1, 1, "2026A", 1, 0).loss_percent, 0.0)
        with self.assertRaises(ValidationError):
            YieldRecord(1, 1, "2026A", 1, 100, 101)
        with self.assertRaises(ValidationError):
            YieldRecord(1, 1, "2026A", 1, 100, -1)

    def test_summary_and_sold_kg(self):
        s, _ = make_stack()
        s.place_order(1, 1, 100)                                     # 100 kg of Mariama's rice, paid
        row = s.loss_summary(1)[0]
        self.assertEqual((row["harvested_kg"], row["lost_kg"], row["sold_kg"]), (3000, 240, 100))
        self.assertEqual(row["loss_percent"], 8.0)
        self.assertEqual(row["left_kg"], 2660)
        self.assertEqual(s.loss_by_crop(1), {"Rice": 8.0})
        self.assertEqual(s.loss_by_crop()["Cassava"], 15.0)


class ReportTests(unittest.TestCase):
    def test_receipt_and_loan_report_html(self):
        s, _ = make_stack()
        order = s.place_order(1, 1, 10)
        listing = s.listings.get(1)
        html = order_receipt_html(order, s.crops.get(listing.crop_id), s.farmers.get(1), s.buyers.get(1))
        for text in ("Receipt for order", "Rice", "Mariama Kamara", "Aberdeen Fresh Foods", "NLe 220.00"):
            self.assertIn(text, html)
        report = loan_report_html(s.loan_readiness(1), s.upcoming_harvests(1))
        for text in ("Mariama Kamara", "Loan readiness", "not a credit decision", "Rice"):
            self.assertIn(text, report)

    def test_html_is_escaped(self):
        s, _ = make_stack()
        farmer = s.farmers.get(1)
        farmer.name = "<b>Bad</b>"
        s.farmers.update(farmer)
        self.assertNotIn("<b>Bad</b>", loan_report_html(s.loan_readiness(1)))


class GuiHandlerTests(unittest.TestCase):
    """The button handlers, with the Qt dialogs replaced so no window is needed."""

    @classmethod
    def setUpClass(cls):
        if REAL_QT:
            from PyQt6.QtWidgets import QApplication
            cls.app = QApplication.instance() or QApplication(sys.argv)

    def _stack(self, user, password):
        service, auth = make_stack()
        return service, auth.login(user, password)

    def test_customer_rates_delivered_order(self):
        from agrilink.gui import pages
        service, session = self._stack("aberdeen", "Buyer@2026")
        order = service.place_order(1, session.profile_id, 10)
        service.set_order_status(order.id, "delivered")
        order = service.orders.get(order.id)                         # fresh copy, as the table would hold
        tab = pages.MyOrdersTab(service, session)
        tab._selected = order
        tab.selected_entity = lambda: order
        with mock.patch.object(pages.QInputDialog, "getInt", return_value=(5, True)), \
             mock.patch.object(pages.QInputDialog, "getText", return_value=("Great", True)):
            tab.rate_selected()
        self.assertEqual(service.farmer_rating(1), (5.0, 1))

    def test_rating_blocked_before_delivery(self):
        from agrilink.gui import pages
        service, session = self._stack("aberdeen", "Buyer@2026")
        order = service.place_order(1, session.profile_id, 10)
        tab = pages.MyOrdersTab(service, session)
        tab.selected_entity = lambda: order
        warnings = []
        tab.warn = warnings.append
        tab.rate_selected()
        self.assertEqual(len(warnings), 1)
        self.assertEqual(service.farmer_rating(1), (None, 0))

    def test_receipt_button_writes_a_pdf(self):
        from agrilink.gui import pages
        service, session = self._stack("aberdeen", "Buyer@2026")
        order = service.place_order(1, session.profile_id, 10)
        tab = pages.MyOrdersTab(service, session)
        tab.selected_entity = lambda: order
        saved = []
        with mock.patch.object(pages.QFileDialog, "getSaveFileName", return_value=("/tmp/r.pdf", "")), \
             mock.patch.object(pages, "write_pdf", side_effect=lambda html, path: saved.append((html, path))):
            tab.save_receipt()
        self.assertEqual(len(saved), 1)
        self.assertIn("Receipt for order", saved[0][0])

    def test_loan_report_button(self):
        from agrilink.gui import pages
        service, session = self._stack("mariama", "Farmer@2026")
        tab = pages.FarmInsightsTab(service, session)
        saved = []
        with mock.patch.object(pages.QFileDialog, "getSaveFileName", return_value=("/tmp/l.pdf", "")), \
             mock.patch.object(pages, "write_pdf", side_effect=lambda html, path: saved.append(html)):
            tab.save_report()
        self.assertIn("Mariama Kamara", saved[0])

    def test_check_price_button_shows_verdict(self):
        from agrilink.gui import pages
        service, session = self._stack("abdul", "Farmer@2026")       # Abdul sells cassava; nobody else does
        tab = pages.MyListingsTab(service, session)
        shown = []
        with mock.patch.object(pages.QMessageBox, "information", side_effect=lambda *a: shown.append(a)):
            tab._widgets["crop_id"].combo = mock.MagicMock()
            tab._widgets["crop_id"].is_other = lambda: False
            tab._widgets["crop_id"].currentData = lambda: 1                  # rice (Mariama asks NLe 22)
            tab._widgets["price_per_kg"].value = lambda: 40.0
            from agrilink.gui import tabs
            with mock.patch.object(tabs.QMessageBox, "information", side_effect=lambda *a: shown.append(a)):
                tab.check_price()
        self.assertTrue(any("ABOVE" in str(a) for a in shown))


if __name__ == "__main__":
    unittest.main()
