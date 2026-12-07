"""The dashboard window. Which tabs appear depends on who signed in."""
from __future__ import annotations

from html import escape

from PyQt6.QtCore import QSize, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (QApplication, QComboBox, QFrame, QHBoxLayout, QLabel, QMainWindow,
                             QMessageBox, QPushButton, QTabWidget, QVBoxLayout, QWidget)

from agrilink.errors import RepositoryError
from agrilink.gui.pages import (AccountsTab, FarmInsightsTab, IncomingOrdersTab, MarketplaceTab,
                                MyCustomerProfileTab, MyFarmerProfileTab, MyListingsTab, MyOrdersTab,
                                MyPlantingsTab, MySmsTab, MyYieldTab, OverviewTab, RegionAlertsTab,
                                ReportsTab)
from agrilink.gui.tabs import (AgentsTab, AlertsTab, BuyersTab, ComingSoonTab, CropsTab, FarmersTab,
                               InsightsTab, ListingsTab, OrdersTab, PlantingsTab, ReviewsTab,
                               SmsOutboxTab, YieldTab)
from agrilink.gui.widgets import ThemeToggleButton, emoji_icon, pixmap_from_bytes
from agrilink.i18n import LANGUAGES, current_language, tr

ROLE_LABELS = {"agent": "Agent", "farmer": "Farmer", "customer": "Customer"}

# One small emoji per tab (single code points, so they draw the same everywhere).
TAB_ICONS = {
    "Overview": "\U0001F4CA", "Farmers": "\U0001F331", "Customers": "\U0001F6D2", "Crops": "\U0001F33E",
    "Listings": "\U0001F4E6", "Orders": "\U0001F9FE", "Yield": "\U0001F4C8", "Alerts": "\U0001F514",
    "Harvest planner": "\U0001F4C5", "Ratings": "\u2B50", "SMS outbox": "\U0001F4AC", "Insights": "\U0001F4A1",
    "DB reports": "\U0001F4BE", "Agents": "\U0001F9ED", "Accounts": "\U0001F511", "My profile": "\U0001F464",
    "My listings": "\U0001F4E6", "Orders received": "\U0001F4E5", "My yield": "\U0001F4C8",
    "Market prices": "\U0001F4B0", "My harvest planner": "\U0001F4C5", "My farm insights": "\U0001F4A1",
    "My SMS": "\U0001F4AC", "Marketplace": "\U0001F3EA", "My orders": "\U0001F9FE", "Coming soon": "\u2728",
}


class DashboardWindow(QMainWindow):
    logged_out = pyqtSignal()
    language_changed = pyqtSignal(str)          # the person picked another language in the header menu

    def __init__(self, service, auth, session, mode: str, has_database: bool):
        super().__init__()
        self.service, self.auth, self.session = service, auth, session
        self._logging_out = False
        self.setWindowTitle(f"AgriLink Sierra Leone - {tr(ROLE_LABELS[session.role])} {tr('dashboard')}  [{mode}]")
        self.resize(1150, 760)

        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_header())
        self.tabs = QTabWidget()
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setIconSize(QSize(20, 20))
        self.pages: list[QWidget] = []
        for title, page in self._build_pages(has_database):
            if title in TAB_ICONS:
                self.tabs.addTab(page, emoji_icon(TAB_ICONS[title]), tr(title))
            else:
                self.tabs.addTab(page, tr(title))
            self.pages.append(page)
            if hasattr(page, "message"):
                page.message.connect(self.statusBar().showMessage)
        self.tabs.currentChanged.connect(self._refresh_page)      # re-read data when a tab opens
        body = QVBoxLayout()                                      # breathing space around the tabs
        body.setContentsMargins(18, 10, 18, 12)
        body.addWidget(self.tabs)
        outer.addLayout(body, stretch=1)
        self.setCentralWidget(central)
        self.statusBar().showMessage(f"{tr('Signed in as')} {session.username} ({tr(ROLE_LABELS[session.role])}) - {tr('storage')}: {mode}")

    # ---- header ----------------------------------------------------------------
    def _own_photo(self):
        repo = {"farmer": self.service.farmers, "customer": self.service.buyers}.get(self.session.role)
        if repo is None:
            return None
        try:
            return repo.get_photo(self.session.profile_id)
        except RepositoryError:
            return None

    def _build_header(self) -> QFrame:
        header = QFrame()
        header.setObjectName("header")
        row = QHBoxLayout(header)
        row.setContentsMargins(20, 12, 20, 12)
        row.setSpacing(12)
        brand = QLabel("\U0001F33F  AgriLink")
        brand.setObjectName("brand")
        avatar = QLabel()
        avatar.setPixmap(pixmap_from_bytes(self._own_photo(), 48, self.session.display_name))
        avatar.setFixedSize(QSize(48, 48))
        text = QLabel(f"<span style='font-size:14pt'><b>{escape(self.session.display_name)}</b></span><br>"
                      f"{tr(ROLE_LABELS[self.session.role])} {tr('account')}")
        language_label = QLabel(f"{tr('Language')}:")
        self.language_box = QComboBox()                       # like the language setting on a phone
        self.language_box.setAccessibleName(tr("Language"))
        self.language_box.setToolTip(tr("Change the language of the whole app. English is the default."))
        for code, name in LANGUAGES.items():
            self.language_box.addItem(name, code)
        self.language_box.setCurrentIndex(max(0, self.language_box.findData(current_language())))
        self.language_box.activated.connect(self._language_picked)
        logout = QPushButton(tr("Log out"))
        logout.setObjectName("secondary")
        logout.setToolTip(tr("Sign out and return to the login screen"))
        logout.clicked.connect(lambda _c=False: self.log_out())
        self.theme_button = ThemeToggleButton()                  # light / dark mode
        row.addWidget(brand)
        row.addSpacing(16)
        row.addWidget(avatar)
        row.addWidget(text, stretch=1)
        row.addWidget(language_label)
        row.addWidget(self.language_box)
        row.addWidget(self.theme_button)
        row.addWidget(logout)
        return header

    # ---- tabs per role ----------------------------------------------------------------
    def _build_pages(self, has_database: bool):
        s, who, auth = self.service, self.session, self.auth
        has_sms = s.sms is not None
        if who.role == "agent":
            pages = [("Overview", OverviewTab(s, who)), ("Farmers", FarmersTab(s)), ("Customers", BuyersTab(s)),
                     ("Crops", CropsTab(s)), ("Listings", ListingsTab(s)), ("Orders", OrdersTab(s)),
                     ("Yield", YieldTab(s)), ("Alerts", AlertsTab(s))]
            if s.plantings is not None:
                pages.append(("Harvest planner", PlantingsTab(s)))
            if s.reviews is not None:
                pages.append(("Ratings", ReviewsTab(s)))
            if has_sms:
                pages.append(("SMS outbox", SmsOutboxTab(s)))
            pages.append(("Insights", InsightsTab(s)))
            if has_database:
                pages.append(("DB reports", ReportsTab()))
            pages += [("Agents", AgentsTab(s)), ("Accounts", AccountsTab(s, auth, who))]
            return pages
        if who.role == "farmer":
            region = s.farmers.get(who.profile_id).region
            pages = [("Overview", OverviewTab(s, who)), ("My profile", MyFarmerProfileTab(s, who, auth)),
                     ("My listings", MyListingsTab(s, who)), ("Orders received", IncomingOrdersTab(s, who)),
                     ("My yield", MyYieldTab(s, who)), ("Market prices", MarketplaceTab(s, who, can_order=False)),
                     ("Alerts", RegionAlertsTab(s, region))]
            if s.plantings is not None:                       # new tabs go after "Alerts" so older tab positions stay
                pages.append(("My harvest planner", MyPlantingsTab(s, who)))
            pages.append(("My farm insights", FarmInsightsTab(s, who)))
            if has_sms:
                pages.append(("My SMS", MySmsTab(s, who)))
            return pages
        region = s.buyers.get(who.profile_id).region
        pages = [("Overview", OverviewTab(s, who)), ("Marketplace", MarketplaceTab(s, who, can_order=True)),
                 ("My orders", MyOrdersTab(s, who)), ("My profile", MyCustomerProfileTab(s, who, auth)),
                 ("Alerts", RegionAlertsTab(s, region))]
        if s.plantings is not None:
            pages.append(("Coming soon", ComingSoonTab(s, who)))
        return pages

    # ---- language ------------------------------------------------------------------------------
    def _language_picked(self, index: int) -> None:
        code = self.language_box.itemData(index)
        if code == current_language():
            return
        if code != "en":
            from agrilink.i18n import _load                      # how much of the app is translated?
            if not _load(code):
                QMessageBox.information(
                    self, "AgriLink",
                    f"{LANGUAGES[code]}: the translation is not added yet, so the app will stay in English.\n"
                    "(Add the words to agrilink/locales/ - see the README.)")
                self.language_box.setCurrentIndex(max(0, self.language_box.findData(current_language())))
                return
        self.language_changed.emit(code)

    def _refresh_page(self, index: int) -> None:
        page = self.pages[index]
        if hasattr(page, "refresh"):
            page.refresh()

    def replace_without_quitting(self) -> None:
        """Close this window for a rebuild (new language) without ending the program."""
        self._logging_out = True
        self.close()

    # ---- leaving ---------------------------------------------------------------------------
    def log_out(self) -> None:
        self._logging_out = True
        self.logged_out.emit()
        self.close()

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        if not self._logging_out:
            QApplication.quit()               # closing the window with X exits the program
        super().closeEvent(event)
