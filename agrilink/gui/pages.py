"""Role-specific screens: limited copies of the management tabs, dashboards,
the customer marketplace, account management and database reports."""
from __future__ import annotations

from html import escape

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (QAbstractItemView, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,
                             QFrame, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog,
                             QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget,
                             QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget)

from agrilink.gui.crud_tab import HANDLED_ERRORS
from agrilink.gui.login import ChangePasswordDialog
from agrilink.gui.pdf import write_pdf
from agrilink.gui.tabs import (AlertsTab, BuyersTab, FarmersTab, ListingsTab, OrdersTab, PlantingsTab,
                               SmsOutboxTab, YieldTab)
from agrilink.i18n import tr
from agrilink.reports import loan_report_html, order_receipt_html
from agrilink.gui.widgets import BarChart, StatCard, make_avatar, pixmap_from_bytes
from agrilink.models import PAYMENT_METHODS, REGIONS


# =====================================================================
# Farmer screens  (same classes as the agent's, limited to the farmer's own data)
# =====================================================================
class MyListingsTab(ListingsTab):
    title = "My listings"

    def __init__(self, service, session, parent=None):
        self.session = session
        super().__init__(service, parent)

    def fields(self):
        return [f for f in super().fields() if f.name != "farmer_id"]     # the farmer is always "me"

    def fixed_values(self):
        return {"farmer_id": self.session.profile_id}

    def row_filter(self, entity):
        return entity.farmer_id == self.session.profile_id


class MyYieldTab(YieldTab):
    title = "My yield records"

    def __init__(self, service, session, parent=None):
        self.session = session
        super().__init__(service, parent)

    def fields(self):
        return [f for f in super().fields() if f.name != "farmer_id"]

    def fixed_values(self):
        return {"farmer_id": self.session.profile_id}

    def row_filter(self, entity):
        return entity.farmer_id == self.session.profile_id


class MyPlantingsTab(PlantingsTab):
    """The farmer's own harvest planner."""
    title = "My harvest planner"

    def __init__(self, service, session, parent=None):
        self.session = session
        super().__init__(service, parent)

    def fields(self):
        return [f for f in super().fields() if f.name != "farmer_id"]

    def fixed_values(self):
        return {"farmer_id": self.session.profile_id}

    def row_filter(self, entity):
        return entity.farmer_id == self.session.profile_id


class ReceiptMixin:
    """Adds a 'Receipt (PDF)' button to an orders screen."""

    def receipt_button(self):
        button = QPushButton(tr("Receipt (PDF)"))
        button.setToolTip(tr("Save a printable receipt for the selected order"))
        button.clicked.connect(lambda _c=False: self.save_receipt())
        return button

    def save_receipt(self):
        order = self.selected_entity() or self._selected
        if order is None:
            self.warn(tr("Click an order in the table first."))
            return
        try:
            listing = self.service.listings.get(order.listing_id)
            crop = self.service.crops.get(listing.crop_id)
            farmer = self.service.farmers.get(listing.farmer_id)
            buyer = self.service.buyers.get(order.buyer_id)
            path, _ = QFileDialog.getSaveFileName(self, tr("Receipt (PDF)"), f"receipt_order_{order.id}.pdf",
                                                  "PDF files (*.pdf)")
            if not path:
                return
            write_pdf(order_receipt_html(order, crop, farmer, buyer), path)
        except HANDLED_ERRORS as exc:
            self.warn(str(exc))
            return
        self.message.emit(f"{tr('Receipt saved to')} {path}")


class IncomingOrdersTab(ReceiptMixin, OrdersTab):
    """Orders buyers placed on the farmer's listings. The farmer can only change the status."""
    title = "Orders received"
    allow_add = False
    allow_delete = False
    locked_fields = frozenset({"listing_id", "buyer_id", "quantity_kg", "payment_method"})

    def __init__(self, service, session, parent=None):
        self.session = session
        self._listing_ids: set = set()
        super().__init__(service, parent)

    def refresh(self):
        self._listing_ids = self.service.listing_ids_of_farmer(self.session.profile_id)
        super().refresh()

    def extra_buttons(self):
        return [self.receipt_button()]

    def row_filter(self, entity):
        return entity.listing_id in self._listing_ids


class FarmInsightsTab(QWidget):
    """The farmer's trust badge, ratings, harvest losses and the loan-readiness PDF."""
    message = pyqtSignal(str)

    def __init__(self, service, session, parent=None):
        super().__init__(parent)
        self.service, self.session = service, session
        layout = QVBoxLayout(self)
        self.view = QTextBrowser()
        self.view.setAccessibleName("Trust and loss report")
        layout.addWidget(self.view, stretch=1)
        row = QHBoxLayout()
        pdf = QPushButton(tr("Loan report (PDF)"))
        pdf.setToolTip(tr("Save a one-page summary of your sales, rating and farm record to show a lender"))
        pdf.clicked.connect(lambda _c=False: self.save_report())
        refresh = QPushButton(tr("Refresh"))
        refresh.setObjectName("secondary")
        refresh.clicked.connect(lambda _c=False: self.refresh())
        row.addWidget(pdf)
        row.addWidget(refresh)
        row.addStretch(1)
        layout.addLayout(row)
        self.refresh()

    def refresh(self):
        s, fid = self.service, self.session.profile_id
        try:
            r = s.loan_readiness(fid)
            loss = s.loss_summary(fid)
            coming = s.upcoming_harvests(fid)
        except HANDLED_ERRORS as exc:
            self.view.setHtml(f"<p>{escape(str(exc))}</p>")
            return
        rating = f"{r['rating']:.1f} / 5 ({r['rating_count']})" if r["rating"] is not None else tr("no ratings yet")
        loss_rows = "".join(
            f"<tr><td>{escape(x['crop'])}</td><td>{x['harvested_kg']:,.0f}</td><td>{x['lost_kg']:,.0f}</td>"
            f"<td><b>{x['loss_percent']:g}%</b></td><td>{x['sold_kg']:,.0f}</td></tr>" for x in loss
        ) or f"<tr><td colspan='5'>{tr('No yield records yet')}</td></tr>"
        plan_rows = "".join(
            f"<li>{escape(c['crop'].name)}: {c['ready']} ({escape(tr(s.harvest_text(c['days_left'])))})</li>"
            for c in coming) or f"<li>{tr('Nothing planted yet - add crops in the harvest planner')}</li>"
        todo = "".join(f"<li>{escape(tr(t))}</li>" for t in r["to_do"]) or f"<li>{tr('Nothing - keep up the good record.')}</li>"
        self.view.setHtml(
            f"<h2>{tr('Trust badge')}: {escape(tr(r['band']))} ({r['score']}/100)</h2>"
            f"<p>{tr('Completed sales')}: <b>{r['completed_orders']}</b> &nbsp; {tr('Sales')}: <b>NLe {r['total_sales']:,.2f}</b>"
            f" &nbsp; {tr('Customer rating')}: <b>{escape(rating)}</b></p>"
            f"<h3>{tr('Loan readiness')}: {escape(tr(r['status']))}</h3><ul>{todo}</ul>"
            f"<h3>{tr('Post-harvest loss')}</h3><table border='1' cellpadding='4'>"
            f"<tr><th>{tr('Crop')}</th><th>{tr('Harvested (kg)')}</th><th>{tr('Lost (kg)')}</th>"
            f"<th>{tr('Loss %')}</th><th>{tr('Sold (kg)')}</th></tr>{loss_rows}</table>"
            f"<h3>{tr('Crops growing')}</h3><ul>{plan_rows}</ul>")

    def save_report(self):
        try:
            r = self.service.loan_readiness(self.session.profile_id)
            path, _ = QFileDialog.getSaveFileName(self, tr("Loan report (PDF)"), "loan_report.pdf", "PDF files (*.pdf)")
            if not path:
                return
            write_pdf(loan_report_html(r, self.service.upcoming_harvests(self.session.profile_id)), path)
        except HANDLED_ERRORS as exc:
            QMessageBox.warning(self, "AgriLink", str(exc))
            return
        self.message.emit(f"{tr('Report saved to')} {path}")


class MySmsTab(SmsOutboxTab):
    """The text messages (simulated) that were prepared for this farmer's phone."""
    title = "My SMS messages"

    def __init__(self, service, session, parent=None):
        self.session = session
        super().__init__(service, parent)

    def row_filter(self, entity):
        return entity.farmer_id == self.session.profile_id


class _ChangePasswordMixin:
    """Adds a 'Change password' button to a profile screen."""

    def extra_buttons(self):
        button = QPushButton(tr("Change password"))
        button.setObjectName("secondary")
        button.clicked.connect(lambda: ChangePasswordDialog(self.auth, self.session, self).exec())
        return [button]


class MyFarmerProfileTab(_ChangePasswordMixin, FarmersTab):
    title = "My profile"
    allow_add = False
    allow_delete = False
    auto_select_single = True

    def __init__(self, service, session, auth, parent=None):
        self.session, self.auth = session, auth
        super().__init__(service, parent)

    def row_filter(self, entity):
        return entity.id == self.session.profile_id


class MyCustomerProfileTab(_ChangePasswordMixin, BuyersTab):
    title = "My profile"
    allow_add = False
    allow_delete = False
    auto_select_single = True

    def __init__(self, service, session, auth, parent=None):
        self.session, self.auth = session, auth
        super().__init__(service, parent)

    def row_filter(self, entity):
        return entity.id == self.session.profile_id


class RegionAlertsTab(AlertsTab):
    """Read-only alerts for the user's own province."""
    title = "Alerts for my area"
    read_only = True

    def __init__(self, service, region: str, parent=None):
        self.region = region
        super().__init__(service, parent)

    def row_filter(self, entity):
        return entity.region == self.region


# =====================================================================
# Customer screens
# =====================================================================
class MyOrdersTab(ReceiptMixin, OrdersTab):
    """A customer sees only their own orders and can cancel unfinished ones."""
    title = "My orders"
    read_only = True

    def __init__(self, service, session, parent=None):
        self.session = session
        super().__init__(service, parent)

    def row_filter(self, entity):
        return entity.buyer_id == self.session.profile_id

    def extra_buttons(self):
        button = QPushButton(tr("Cancel selected order"))
        button.setToolTip(tr("Cancel an order that has not been delivered; the stock goes back to the farmer"))
        button.clicked.connect(lambda _c=False: self.cancel_selected())
        rate = QPushButton(tr("Rate this farmer"))
        rate.setToolTip(tr("Give 1 to 5 stars for a delivered order. Other customers see the average."))
        rate.clicked.connect(lambda _c=False: self.rate_selected())
        return [button, rate, self.receipt_button()]

    def rate_selected(self):
        current = self.selected_entity() or self._selected
        if current is None:
            self.warn(tr("Click an order in the table first."))
            return
        if current.status != "delivered":
            self.warn(tr("You can rate an order once it has been delivered."))
            return
        stars, ok = QInputDialog.getInt(self, tr("Rate this farmer"), tr("Stars (1-5)") + ":", 5, 1, 5)
        if not ok:
            return
        comment, ok = QInputDialog.getText(self, tr("Rate this farmer"), tr("Comment (optional)") + ":")
        if not ok:
            return
        try:
            self.service.add_review(current.id, self.session.profile_id, stars, comment)
        except HANDLED_ERRORS as exc:
            self.warn(str(exc))
            return
        self.message.emit(tr("Thank you. Your rating was saved."))

    def cancel_selected(self):
        current = self.selected_entity() or self._selected
        if current is None:
            self.warn(tr("Click an order in the table first."))
            return
        answer = QMessageBox.question(self, tr("Cancel order"), f"{tr('Cancel order')} {current.id}?",
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.service.cancel_order(current.id)
        except HANDLED_ERRORS as exc:
            self.warn(str(exc))
            return
        self._selected = current
        self.refresh()
        self.message.emit(tr("Order cancelled."))


class MarketplaceTab(QWidget):
    """Browse what farmers are selling. Customers can order; farmers/agents just look."""
    message = pyqtSignal(str)

    def __init__(self, service, session, can_order: bool, parent=None):
        super().__init__(parent)
        self.service, self.session, self.can_order = service, session, can_order
        self._rows: list = []
        self._farmers, self._crops, self._crop_photos = {}, {}, {}
        self._current = None
        self._trust: dict = {}
        self._where = ("", "")                          # (province, district) of the person looking
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Search crop, farmer or district..."))
        self.search.setAccessibleName("Search the marketplace")
        self.crop_filter = QComboBox()
        self.crop_filter.setAccessibleName("Filter by crop")
        self.region_filter = QComboBox()
        self.region_filter.setAccessibleName("Filter by province")
        self.region_filter.addItem(tr("All provinces"), None)
        for region in REGIONS:
            self.region_filter.addItem(region, region)
        reload_button = QPushButton(tr("Refresh"))
        reload_button.setObjectName("secondary")
        reload_button.clicked.connect(self.refresh)
        for widget in (self.search, self.crop_filter, self.region_filter, reload_button):
            filters.addWidget(widget)
        filters.setStretch(0, 1)
        layout.addLayout(filters)
        self.search.textChanged.connect(self._fill_table)
        self.crop_filter.currentIndexChanged.connect(self._fill_table)
        self.region_filter.currentIndexChanged.connect(self._fill_table)

        body = QHBoxLayout()
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels([tr("Crop"), tr("Farmer"), tr("Location"), tr("Near you"), tr("Trust"), tr("Available (kg)"), tr("NLe / kg"), tr("Harvested")])
        self.table.setAccessibleName("Marketplace listings")
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setIconSize(QSize(40, 40))
        self.table.verticalHeader().setDefaultSectionSize(46)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._on_select)
        body.addWidget(self.table, stretch=1)

        panel = QFrame()
        panel.setObjectName("card")
        panel.setFixedWidth(300)
        box = QVBoxLayout(panel)
        self.crop_photo = QLabel()
        self.crop_photo.setFixedSize(170, 170)
        self.crop_photo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.crop_photo.setAccessibleName("Crop picture")
        box.addWidget(self.crop_photo, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.crop_title = QLabel(tr("Select a listing"))
        self.crop_title.setObjectName("h2")
        self.crop_title.setWordWrap(True)
        box.addWidget(self.crop_title)
        farmer_row = QHBoxLayout()
        self.farmer_photo = QLabel()
        self.farmer_photo.setFixedSize(56, 56)
        self.farmer_photo.setAccessibleName("Farmer picture")
        self.farmer_label = QLabel("")
        self.farmer_label.setWordWrap(True)
        farmer_row.addWidget(self.farmer_photo)
        farmer_row.addWidget(self.farmer_label, stretch=1)
        box.addLayout(farmer_row)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        box.addWidget(self.info)
        if self.can_order:
            form = QFormLayout()
            self.qty = QDoubleSpinBox()
            self.qty.setDecimals(2)
            self.qty.setRange(0, 1_000_000)
            self.qty.setSuffix(" kg")
            self.qty.setAccessibleName("Quantity to order")
            self.qty.valueChanged.connect(self._update_total)
            self.payment = QComboBox()
            self.payment.addItems(list(PAYMENT_METHODS))
            self.payment.setAccessibleName("Payment method")
            form.addRow(f"{tr('Quantity')}:", self.qty)
            form.addRow(f"{tr('Payment')}:", self.payment)
            box.addLayout(form)
            self.total = QLabel(f"{tr('Total')}: NLe 0.00")
            self.total.setObjectName("strong")
            box.addWidget(self.total)
            self.order_button = QPushButton(tr("Place order"))
            self.order_button.setEnabled(False)
            self.order_button.clicked.connect(self._place_order)
            box.addWidget(self.order_button)
        box.addStretch(1)
        body.addWidget(panel)
        layout.addLayout(body, stretch=1)
        self._show_blank()

    # ---- data -------------------------------------------------------------------
    def refresh(self):
        try:
            self._farmers = {f.id: f for f in self.service.farmers.list_all()}
            self._crops = {c.id: c for c in self.service.crops.list_all()}
            self._rows = [l for l in self.service.listings.list_all() if l.status == "active" and l.quantity_kg > 0]
            self._crop_photos = self.service.crops.photos_for({l.crop_id for l in self._rows})
            self._trust = self.service.trust_labels({l.farmer_id for l in self._rows})
            me = (self.service.buyers if self.session.role == "customer"
                  else self.service.farmers).get(self.session.profile_id)
            self._where = (me.region, getattr(me, "district", "")) if me else ("", "")
        except HANDLED_ERRORS as exc:
            QMessageBox.warning(self, "AgriLink", str(exc))
            return
        previous = self.crop_filter.currentData()
        self.crop_filter.blockSignals(True)
        self.crop_filter.clear()
        self.crop_filter.addItem(tr("All crops"), None)
        for crop in sorted(self._crops.values(), key=lambda c: c.name):
            self.crop_filter.addItem(crop.name, crop.id)
        self.crop_filter.setCurrentIndex(max(0, self.crop_filter.findData(previous)))
        self.crop_filter.blockSignals(False)
        self._fill_table()

    def _visible(self):
        needle = self.search.text().strip().lower()
        crop_id, region = self.crop_filter.currentData(), self.region_filter.currentData()
        for l in self._rows:
            farmer, crop = self._farmers.get(l.farmer_id), self._crops.get(l.crop_id)
            if farmer is None or crop is None:
                continue
            if crop_id is not None and l.crop_id != crop_id:
                continue
            if region is not None and farmer.region != region:
                continue
            text = f"{crop.name} {farmer.name} {farmer.district} {farmer.region}".lower()
            if needle and needle not in text:
                continue
            yield l, farmer, crop

    def _rank(self, farmer) -> int:
        return self.service.proximity(self._where[0], self._where[1], farmer)

    def _fill_table(self):
        # closest farmers first (same district, then same province), cheapest first inside each group
        self._shown = sorted(self._visible(), key=lambda t: (self._rank(t[1]), t[0].price_per_kg))
        self.table.setRowCount(len(self._shown))
        for r, (l, farmer, crop) in enumerate(self._shown):
            icon = QIcon(pixmap_from_bytes(self._crop_photos.get(crop.id), 40, crop.name))
            cells = [crop.name, farmer.name, f"{farmer.district}, {farmer.region}".strip(", "),
                     tr(self.service.PROXIMITY_LABELS[self._rank(farmer)]), tr(self._trust.get(farmer.id, "")),
                     f"{l.quantity_kg:,.2f}", f"{l.price_per_kg:,.2f}", str(l.harvest_date)]
            for c, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if c == 0:
                    item.setIcon(icon)
                self.table.setItem(r, c, item)
        self._show_blank()

    # ---- detail panel -------------------------------------------------------
    def _show_blank(self):
        self._current = None
        self.crop_photo.setPixmap(make_avatar("?", 170))
        self.farmer_photo.setPixmap(make_avatar("?", 56))
        self.crop_title.setText(tr("Select a listing"))
        self.farmer_label.setText("")
        self.info.setText("")
        if self.can_order:
            self.order_button.setEnabled(False)
            self.qty.setValue(0)

    def _on_select(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows or rows[0].row() >= len(self._shown):
            return
        listing, farmer, crop = self._shown[rows[0].row()]
        self._current = listing
        try:
            farmer_photo = self.service.farmers.get_photo(farmer.id)
        except HANDLED_ERRORS:
            farmer_photo = None
        self.crop_photo.setPixmap(pixmap_from_bytes(self._crop_photos.get(crop.id), 170, crop.name))
        self.farmer_photo.setPixmap(pixmap_from_bytes(farmer_photo, 56, farmer.name))
        self.crop_title.setText(f"{escape(crop.name)}  -  NLe {listing.price_per_kg:,.2f}/kg")
        self.farmer_label.setText(f"<b>{escape(farmer.name)}</b><br>{escape(farmer.district)}, {escape(farmer.region)}"
                                  f"<br>{escape(tr(self._trust.get(farmer.id, '')))}")
        self.info.setText(f"{listing.quantity_kg:,.2f} kg {tr('available')}<br>{tr('Harvested')} {listing.harvest_date}<br>"
                          f"{escape(crop.category)}, {tr('about')} {crop.growing_days} {tr('days to grow')}")
        if self.can_order:
            self.qty.setMaximum(listing.quantity_kg)
            self.qty.setValue(min(1.0, listing.quantity_kg))
            self.order_button.setEnabled(True)
            self._update_total()

    def _update_total(self):
        if self._current is not None and self.can_order:
            self.total.setText(f"{tr('Total')}: NLe {self.qty.value() * self._current.price_per_kg:,.2f}")

    def _place_order(self):
        if self._current is None:
            return
        try:
            order = self.service.place_order(self._current.id, self.session.profile_id,
                                             self.qty.value(), self.payment.currentText())
        except HANDLED_ERRORS as exc:
            QMessageBox.warning(self, "AgriLink", str(exc))
            self.refresh()
            return
        QMessageBox.information(
            self, tr("Order placed"),
            f"{tr('Order')} #{order.id} {tr('placed')}.\n\n{tr('Quantity')}: {order.quantity_kg:g} kg\n"
            f"{tr('Total')}: NLe {order.total_amount:,.2f}\n"
            f"{tr('Payment')}: {order.payment_method}\n{tr('Reference')}: {order.payment_ref}\n"
            f"{tr('Status')}: {tr(order.status.replace('_', ' ').capitalize())}\n\n"
            f"({tr('Payments are simulated in this prototype.')})")
        self.message.emit(f"{tr('Order')} {order.id} {tr('placed')} - {tr('reference')} {order.payment_ref}.")
        self.refresh()


# =====================================================================
# Dashboards
# =====================================================================
class OverviewTab(QWidget):
    """Role-specific summary cards and charts."""

    def __init__(self, service, session, parent=None):
        super().__init__(parent)
        self.service, self.session = service, session
        layout = QVBoxLayout(self)
        self.heading = QLabel()
        self.heading.setObjectName("bigTitle")
        layout.addWidget(self.heading)
        self.cards = QGridLayout()
        layout.addLayout(self.cards)
        self.chart1 = BarChart()
        self.chart2 = BarChart()
        charts = QHBoxLayout()
        for chart in (self.chart1, self.chart2):
            frame = QFrame()
            frame.setObjectName("card")
            QVBoxLayout(frame).addWidget(chart)
            charts.addWidget(frame)
        layout.addLayout(charts)
        layout.addStretch(1)
        button = QPushButton(tr("Refresh"))
        button.setObjectName("secondary")
        button.clicked.connect(lambda _c=False: self.refresh())
        layout.addWidget(button, alignment=Qt.AlignmentFlag.AlignRight)
        self.refresh()

    def _show_cards(self, stats: dict) -> None:
        while self.cards.count():
            item = self.cards.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for i, (title, value) in enumerate(stats.items()):
            text = f"{value:,.0f}" if float(value).is_integer() else f"{value:,.2f}"
            self.cards.addWidget(StatCard(tr(title), text), i // 3, i % 3)

    def refresh(self):
        s, who = self.service, self.session
        try:
            if who.role == "agent":
                self.heading.setText(tr("System overview"))
                self._show_cards(s.system_stats())
                self.chart1.title, self.chart1.unit = tr("Average price per crop"), "NLe/kg"
                self.chart1.set_data(s.market_prices())
                self.chart2.title, self.chart2.unit = tr("Orders by status"), "orders"
                self.chart2.set_data(s.orders_by_status())
            elif who.role == "farmer":
                self.heading.setText(f"{tr('Welcome')}, {who.display_name}")
                self._show_cards(s.farmer_stats(who.profile_id))
                self.chart1.title, self.chart1.unit = tr("My earnings by crop"), "NLe"
                self.chart1.set_data(s.earnings_by_crop(who.profile_id))
                self.chart2.title, self.chart2.unit = tr("Market price per crop"), "NLe/kg"
                self.chart2.set_data(s.market_prices())
            else:
                self.heading.setText(f"{tr('Welcome')}, {who.display_name}")
                self._show_cards(s.customer_stats(who.profile_id))
                self.chart1.title, self.chart1.unit = tr("My spending by crop"), "NLe"
                self.chart1.set_data(s.spend_by_crop(who.profile_id))
                self.chart2.title, self.chart2.unit = tr("Market price per crop"), "NLe/kg"
                self.chart2.set_data(s.market_prices())
        except HANDLED_ERRORS as exc:
            self.heading.setText(f"Could not load the overview: {exc}")


class AccountsTab(QWidget):
    """Agents create logins for farmers, customers and other agents."""
    message = pyqtSignal(str)

    def __init__(self, service, auth, session, parent=None):
        super().__init__(parent)
        self.service, self.auth, self.session = service, auth, session
        self._users: list = []
        layout = QVBoxLayout(self)
        box = QGroupBox("Accounts - give someone a login")
        form = QFormLayout(box)
        self.role = QComboBox()
        for label, value in (("Farmer", "farmer"), ("Customer", "customer"), ("Agent", "agent")):
            self.role.addItem(label, value)
        self.role.currentIndexChanged.connect(self._reload_profiles)
        self.profile = QComboBox()
        self.username = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText("At least 8 characters, with a letter and a number")
        for label, widget in (("Role", self.role), ("Profile without a login", self.profile),
                              ("Username", self.username), ("Password", self.password)):
            widget.setAccessibleName(label)
            form.addRow(f"{label}:", widget)
        layout.addWidget(box)
        row = QHBoxLayout()
        for text, handler, tip in (("Create login", self.create, "Create the account"),
                                   ("Reset password", self.reset, "Set a new password for the selected account (type it above)"),
                                   ("Enable / disable", self.toggle, "Block or allow the selected account"),
                                   ("Delete login", self.delete, "Remove the selected account (the profile stays)")):
            button = QPushButton(text)
            button.setToolTip(tip)
            button.clicked.connect(handler)
            row.addWidget(button)
        row.addStretch(1)
        layout.addLayout(row)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Username", "Role", "Profile", "Active", "Last sign-in"])
        self.table.setAccessibleName("Accounts table")
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, stretch=1)
        self.refresh()

    def _profile_repo(self, role):
        return {"farmer": self.service.farmers, "customer": self.service.buyers, "agent": self.service.agents}[role]

    def _reload_profiles(self):
        role = self.role.currentData() or "farmer"
        link = {"farmer": "farmer_id", "customer": "buyer_id", "agent": "agent_id"}[role]
        used = {getattr(u, link) for u in self.service.users.list_all() if u.role == role}
        self.profile.clear()
        for p in self._profile_repo(role).list_all():
            if p.id not in used:
                self.profile.addItem(p.name, p.id)

    def refresh(self):
        try:
            self._users = self.service.users.list_all()
            self._reload_profiles()
            names = {role: {p.id: p.name for p in self._profile_repo(role).list_all()}
                     for role in ("farmer", "customer", "agent")}
        except HANDLED_ERRORS as exc:
            QMessageBox.warning(self, "AgriLink", str(exc))
            return
        self.table.setRowCount(len(self._users))
        for r, u in enumerate(self._users):
            last = u.last_login.strftime("%Y-%m-%d %H:%M") if u.last_login else "never"
            cells = [u.username, u.role, names[u.role].get(u.profile_id, "?"), "yes" if u.is_active else "NO", last]
            for c, text in enumerate(cells):
                self.table.setItem(r, c, QTableWidgetItem(text))

    def _selected_user(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            QMessageBox.warning(self, "AgriLink", "Select an account in the table first.")
            return None
        return self._users[rows[0].row()]

    def _run(self, action, done: str):
        try:
            action()
        except HANDLED_ERRORS as exc:
            QMessageBox.warning(self, "AgriLink", str(exc))
            return
        self.password.clear()
        self.refresh()
        self.message.emit(done)

    def create(self):
        self._run(lambda: self.auth.create_login(self.role.currentData(), self.profile.currentData(),
                                                 self.username.text(), self.password.text()), "Login created.")
        self.username.clear()

    def reset(self):
        user = self._selected_user()
        if user:
            self._run(lambda: self.auth.reset_password(user.id, self.password.text()), f"Password reset for {user.username}.")

    def toggle(self):
        user = self._selected_user()
        if user is None:
            return
        if user.id == self.session.user_id:
            QMessageBox.warning(self, "AgriLink", "You cannot disable your own account.")
            return
        self._run(lambda: self.auth.set_active(user.id, not user.is_active), f"{user.username} updated.")

    def delete(self):
        user = self._selected_user()
        if user is None:
            return
        if user.id == self.session.user_id:
            QMessageBox.warning(self, "AgriLink", "You cannot delete your own account.")
            return
        answer = QMessageBox.question(self, "Delete login", f"Delete the login '{user.username}'?",
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes:
            self._run(lambda: self.service.users.delete(user.id), f"Login {user.username} deleted.")


REPORTS = [
    ("Crop market summary  (view v_crop_market_summary)", "SELECT * FROM v_crop_market_summary ORDER BY crop_name"),
    ("Active listings  (view v_active_listings)", "SELECT * FROM v_active_listings ORDER BY listing_id"),
    ("Order summary  (view v_order_summary)", "SELECT * FROM v_order_summary ORDER BY order_id"),
    ("Farmer yield summary  (view v_farmer_yield_summary)", "SELECT * FROM v_farmer_yield_summary ORDER BY farmer_name, crop_name"),
    ("Farmer sales and credit score  (view v_farmer_sales_summary)", "SELECT * FROM v_farmer_sales_summary ORDER BY farmer_id"),
    ("Price history  (view v_price_history)", "SELECT * FROM v_price_history ORDER BY recorded_at DESC, id DESC"),
    ("Farmer directory  (view v_farmer_directory)", "SELECT * FROM v_farmer_directory ORDER BY id"),
    ("Trust badge and rating  (view v_farmer_trust)", "SELECT * FROM v_farmer_trust ORDER BY farmer_id"),
    ("Post-harvest loss  (view v_farmer_loss_summary)", "SELECT * FROM v_farmer_loss_summary ORDER BY farmer_name, crop_name"),
    ("Upcoming harvests  (view v_upcoming_harvests)", "SELECT * FROM v_upcoming_harvests ORDER BY expected_harvest"),
    ("Fair price position  (function agri_price_position)",
     "SELECT l.id AS listing_id, c.name AS crop, l.price_per_kg, agri_price_position(l.crop_id, l.price_per_kg) AS percent_vs_average "
     "FROM listings l JOIN crops c ON c.id = l.crop_id WHERE l.status = 'active' ORDER BY l.id"),
    ("Credit score  (function agri_farmer_credit_score)",
     "SELECT id, name, agri_farmer_credit_score(id) AS credit_score FROM farmers ORDER BY id"),
    ("Market price  (function agri_market_price)",
     "SELECT id, name, agri_market_price(id) AS average_price_nle FROM crops ORDER BY id"),
]


class ReportsTab(QWidget):
    """Runs the PostgreSQL views and functions and shows the SQL used (handy for the presentation)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        self.choice = QComboBox()
        self.choice.setAccessibleName("Choose a database report")
        for label, sql in REPORTS:
            self.choice.addItem(label, sql)
        run = QPushButton("Run report")
        run.clicked.connect(self.run)
        row.addWidget(self.choice, stretch=1)
        row.addWidget(run)
        layout.addLayout(row)
        self.sql_label = QLabel()
        self.sql_label.setWordWrap(True)
        self.sql_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.sql_label.setObjectName("code")
        layout.addWidget(self.sql_label)
        self.table = QTableWidget()
        self.table.setAccessibleName("Report result")
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.table, stretch=1)
        self.choice.currentIndexChanged.connect(self.run)
        self.run()

    def refresh(self):
        self.run()

    def run(self):
        sql = self.choice.currentData()
        self.sql_label.setText(sql)
        try:
            import psycopg
            from agrilink.db import connect, translate_error
            try:
                with connect() as conn:
                    rows = conn.execute(sql).fetchall()
            except psycopg.Error as exc:
                raise translate_error(exc) from exc
        except HANDLED_ERRORS as exc:
            QMessageBox.warning(self, "AgriLink", str(exc))
            return
        columns = list(rows[0].keys()) if rows else []
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, key in enumerate(columns):
                value = row[key]
                self.table.setItem(r, c, QTableWidgetItem("" if value is None else str(value)))
