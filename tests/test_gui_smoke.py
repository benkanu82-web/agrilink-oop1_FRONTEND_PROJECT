"""Builds every dashboard for every role. With PyQt6 installed it runs headless (offscreen);
without it, a fake Qt is used so at least typos and wrong arguments are caught."""
import os
import sys
import unittest

from tests import qt_stub

REAL_QT = qt_stub.using_real_qt()
if REAL_QT:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
else:
    qt_stub.install()

from tests.helpers import make_stack  # noqa: E402


class DashboardSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if REAL_QT:
            from PyQt6.QtWidgets import QApplication
            cls.app = QApplication.instance() or QApplication(sys.argv)

    def _build(self, username, password):
        from agrilink.gui.main_window import DashboardWindow
        service, auth = make_stack()
        session = auth.login(username, password)
        return DashboardWindow(service, auth, session, "TEST", has_database=False), service

    def test_agent_dashboard_tabs(self):
        window, _ = self._build("agent", "Agent@2026")
        self.assertEqual(len(window.pages), 14)            # 15 when a database is connected (adds "DB reports")

    def test_farmer_dashboard_tabs(self):
        window, _ = self._build("mariama", "Farmer@2026")
        self.assertEqual(len(window.pages), 10)

    def test_customer_dashboard_tabs(self):
        window, _ = self._build("aberdeen", "Buyer@2026")
        self.assertEqual(len(window.pages), 6)

    def test_login_dialogs_construct(self):
        from agrilink.gui.login import ChangePasswordDialog, FirstRunDialog, LoginDialog
        service, auth = make_stack()
        LoginDialog(auth)
        FirstRunDialog(auth)
        ChangePasswordDialog(auth, auth.login("agent", "Agent@2026"))


@unittest.skipUnless(REAL_QT, "needs PyQt6")
class RealQtBehaviour(unittest.TestCase):
    """Only runs where PyQt6 is installed: drives the real widgets."""

    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def test_farmer_only_sees_own_listings(self):
        from agrilink.gui.pages import MyListingsTab
        service, auth = make_stack()
        session = auth.login("mariama", "Farmer@2026")
        tab = MyListingsTab(service, session)
        self.assertEqual(tab.table.rowCount(), 1)
        self.assertEqual(tab._entities[0].farmer_id, session.profile_id)

    def test_add_farmer_through_the_form(self):
        from agrilink.gui.tabs import FarmersTab
        service, _ = make_stack()
        tab = FarmersTab(service)
        before = tab.table.rowCount()
        tab._widgets["name"].setText("Test Farmer")
        tab._widgets["phone"].setText("076 111 222")
        tab.on_add()
        self.assertEqual(tab.table.rowCount(), before + 1)
        self.assertEqual(service.farmers.list_all()[-1].phone, "+23276111222")

    # ---- fixes requested after testing the app by hand -------------------------------------
    def _build(self, username, password):
        from agrilink.gui.main_window import DashboardWindow
        service, auth = make_stack()
        return DashboardWindow(service, auth, auth.login(username, password), "TEST", has_database=False), service

    def _select_row(self, tab, entity_id):
        for r, e in enumerate(tab._entities):
            if e.id == entity_id:
                tab.table.selectRow(r)
                return
        self.fail("row not found")

    def test_update_works_after_refresh_with_row_selected(self):
        """Bug: after a refresh the row stayed highlighted but Update said 'Select a row'."""
        from agrilink.gui.pages import MyListingsTab
        service, auth = make_stack()
        session = auth.login("mariama", "Farmer@2026")
        tab = MyListingsTab(service, session)
        warnings = []
        tab.warn = warnings.append
        self._select_row(tab, tab._entities[0].id)
        tab.refresh()                                   # e.g. switching tabs or pressing Refresh
        tab.table.selectRow(0)                          # highlight is still there
        tab._selected = None                            # worst case: the cached copy is lost
        tab._widgets["quantity_kg"].setValue(321)
        tab.on_update()
        self.assertEqual(warnings, [])
        self.assertEqual(service.listings.get(tab._entities[0].id).quantity_kg, 321)
        tab.on_update()                                 # a second Update must also work
        self.assertEqual(warnings, [])

    def test_new_listing_is_active_and_other_crop_is_created(self):
        from agrilink.gui.pages import MyListingsTab
        service, auth = make_stack()
        session = auth.login("mariama", "Farmer@2026")
        tab = MyListingsTab(service, session)
        crop_box = tab._widgets["crop_id"]
        crop_box.combo.setCurrentIndex(crop_box.combo.count() - 1)        # "Others (type it in)"
        self.assertTrue(crop_box.is_other())
        crop_box.typed.setText("  sweet   potato ")
        tab._widgets["quantity_kg"].setValue(50)
        tab._widgets["price_per_kg"].setValue(12)
        tab._widgets["status"].setCurrentIndex(2)                         # even if 'Withdrawn' is picked ...
        tab.on_add()
        new = service.listings.list_all()[-1]
        self.assertEqual(new.status, "active")                           # ... a new listing starts Active
        self.assertEqual(service.crops.get(new.crop_id).name, "Sweet potato")
        # typing the same crop again re-uses it instead of creating a duplicate
        before = len(service.crops.list_all())
        service.get_or_create_crop("SWEET POTATO")
        self.assertEqual(len(service.crops.list_all()), before)

    def test_language_switch_translates_tabs_and_falls_back_to_english(self):
        from agrilink import i18n
        try:
            i18n.set_language("kri")
            self.assertEqual(i18n.tr("Log out"), "Lɔg awt")
            self.assertEqual(i18n.tr("A sentence nobody translated"), "A sentence nobody translated")
            window, _ = self._build("mariama", "Farmer@2026")
            self.assertEqual(window.tabs.tabText(2), "Mi lis dɛn")
            i18n.set_language("lia")                    # a language that is not offered -> English everywhere
            self.assertEqual(i18n.tr("Log out"), "Log out")
        finally:
            i18n.set_language("en")


if __name__ == "__main__":
    unittest.main()
