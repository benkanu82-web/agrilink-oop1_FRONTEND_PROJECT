"""The management screens (used by agents; farmers and customers get limited copies in pages.py)."""
from __future__ import annotations

from datetime import date
from html import escape

from PyQt6.QtWidgets import (QAbstractItemView, QHeaderView, QLabel, QPushButton, QTableWidget,
                             QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget)

from PyQt6.QtWidgets import QMessageBox

from agrilink.errors import ValidationError
from agrilink.gui.crud_tab import HANDLED_ERRORS, CrudTab, Field
from agrilink.i18n import tr
from agrilink.models import (PAYMENT_METHODS, REGIONS, Agent, Alert, Buyer, Crop, Farmer, Listing,
                             Order, Planting, Review, SmsMessage, YieldRecord)


def status_choices(statuses):
    """Return a function giving [(label, value)] for a status drop-down, e.g. ('Sold out', 'sold_out')."""
    return lambda: [(tr(s.replace("_", " ").capitalize()), s) for s in statuses]


class FarmersTab(CrudTab):
    title, entity_cls = "Farmers", Farmer
    show_photo, photo_caption = True, "Farmer picture"

    def fields(self):
        return [Field("name", "Full name"),
                Field("phone", "Phone", tip="e.g. +232 76 123 456 or 076 123 456"),
                Field("region", "Province / area", "combo", REGIONS),
                Field("district", "District", tip="e.g. Bo, Kenema, Port Loko, Bombali, Kono"),
                Field("language", "Tribe", "combo", Farmer.TRIBES,
                      tip="The farmer's tribe (ethnic group). Used to choose the language for SMS and voice tutorials")]


class BuyersTab(CrudTab):
    title, entity_cls = "Customers", Buyer
    show_photo, photo_caption = True, "Picture / business logo"

    def fields(self):
        return [Field("name", "Name / business"),
                Field("phone", "Phone"),
                Field("region", "Province / area", "combo", REGIONS),
                Field("district", "District", tip="e.g. Freetown, Bo, Kenema. Used to show you the closest farmers first"),
                Field("buyer_type", "Customer type", "combo", Buyer.BUYER_TYPES)]


class AgentsTab(CrudTab):
    title, entity_cls = "Agents", Agent

    def fields(self):
        return [Field("name", "Full name"),
                Field("phone", "Phone"),
                Field("region", "Province / area", "combo", REGIONS)]


class CropsTab(CrudTab):
    title, entity_cls = "Crops", Crop
    show_photo, photo_caption = True, "Crop picture"

    def fields(self):
        return [Field("name", "Crop name"),
                Field("category", "Category", "combo", Crop.CATEGORIES),
                Field("growing_days", "Growing days", "int", maximum=730)]

    def save_new(self, entity):
        if self.service.find_crop(entity.name) is not None:
            raise ValidationError(f"{entity.name} is already in the crop list.")
        return super().save_new(entity)


class _Lookups:
    """Helpers that turn stored records into (label, id) pairs for drop-downs."""

    def __init__(self, service):
        self.s = service

    def farmers(self):
        return [(f.name, f.id) for f in self.s.farmers.list_all()]

    def crops(self):
        return [(c.name, c.id) for c in self.s.crops.list_all()]

    def buyers(self):
        return [(b.name, b.id) for b in self.s.buyers.list_all()]

    def listings(self):
        farmers, crops = dict((v, k) for k, v in self.farmers()), dict((v, k) for k, v in self.crops())
        return [(f"#{l.id} {crops.get(l.crop_id, '?')} - {farmers.get(l.farmer_id, '?')} "
                 f"({l.quantity_kg:g} kg @ NLe {l.price_per_kg:.2f})", l.id)
                for l in self.s.listings.list_all()]


class ListingsTab(CrudTab):
    title, entity_cls = "Listings", Listing

    def fields(self):
        lk = _Lookups(self.service)
        return [Field("farmer_id", "Farmer", "choice", choices=lk.farmers),
                Field("crop_id", "Crop", "choice", choices=lk.crops, allow_other=True,
                      tip="Pick a crop, or choose 'Others' and type it in"),
                Field("quantity_kg", "Quantity (kg)", "float"),
                Field("price_per_kg", "Price per kg (NLe)", "float"),
                Field("harvest_date", "Harvest date", "date"),
                Field("status", "Status", "choice", choices=status_choices(Listing.STATUSES),
                      tip="New listings are always Active. Sold out happens by itself when the stock reaches 0.")]

    def extra_buttons(self):
        button = QPushButton(tr("Check my price"))
        button.setToolTip(tr("Compare the price in the form with what other farmers ask for the same crop"))
        button.clicked.connect(lambda _c=False: self.check_price())
        return [button]

    def _farmer_for_price_check(self):
        return self.fixed_values().get("farmer_id")

    def check_price(self):
        crop_box = self._widgets["crop_id"]
        crop_id = crop_box.currentData()
        if crop_box.is_other() or crop_id is None:
            self.warn(tr("Pick an existing crop first. A crop nobody sells yet has no market price to compare."))
            return
        try:
            text = self.service.fair_price_text(crop_id, self._widgets["price_per_kg"].value(),
                                                self._farmer_for_price_check())
        except HANDLED_ERRORS as exc:
            self.warn(str(exc))
            return
        QMessageBox.information(self, tr("Fair price check"), tr(text))

    def save_new(self, entity):                        # a new listing always starts as Active
        saved = self.service.add_listing(entity)
        try:                                           # tell the farmer at once if the price is far from the market
            check = self.service.fair_price_check(saved.crop_id, saved.price_per_kg, saved.farmer_id)
            if check["verdict"] in ("high", "low"):
                self.message.emit(self.service.fair_price_text(saved.crop_id, saved.price_per_kg, saved.farmer_id))
        except HANDLED_ERRORS:
            pass
        return saved

    def save_changes(self, entity):
        self.service.update_listing(entity)


class YieldTab(CrudTab):
    title, entity_cls = "Yield records", YieldRecord

    def fields(self):
        lk = _Lookups(self.service)
        return [Field("farmer_id", "Farmer", "choice", choices=lk.farmers),
                Field("crop_id", "Crop", "choice", choices=lk.crops, allow_other=True,
                      tip="Pick a crop, or choose 'Others' and type it in"),
                Field("season", "Season", tip="e.g. 2026A"),
                Field("area_ha", "Area (hectares)", "float"),
                Field("harvested_kg", "Harvested (kg)", "float"),
                Field("lost_kg", "Lost or spoiled (kg)", "float",
                      tip="Harvest that rotted, was damaged by pests or could not be sold. Helps measure post-harvest loss"),
                Field("yield_per_ha", "Yield kg/ha", "float", form=False),
                Field("loss_percent", "Loss %", "float", form=False)]


class OrdersTab(CrudTab):
    """Orders go through the service, so stock and payment rules are applied
    (in PostgreSQL: by the stored procedures and triggers)."""
    title, entity_cls = "Orders", Order

    def fields(self):
        lk = _Lookups(self.service)
        return [Field("listing_id", "Listing", "choice", choices=lk.listings),
                Field("buyer_id", "Customer", "choice", choices=lk.buyers),
                Field("quantity_kg", "Quantity (kg)", "float"),
                Field("payment_method", "Payment", "combo", tuple(PAYMENT_METHODS)),
                Field("status", "Status", "choice", choices=status_choices(Order.STATUSES),
                      tip="Choose 'Cancelled' to cancel and return the stock"),
                Field("total_amount", "Total (NLe)", "float", form=False),
                Field("payment_ref", "Reference", form=False)]

    def on_add(self):                                   # overriding the base behaviour
        v = self.read_form()
        try:
            order = self.service.place_order(v["listing_id"], v["buyer_id"],
                                             v["quantity_kg"], v["payment_method"])
        except HANDLED_ERRORS as exc:
            self.warn(str(exc))
            return
        self.refresh()
        self.message.emit(f"{tr('Order')} {order.id} {tr('placed')} - {tr('payment reference')} {order.payment_ref}.")

    def on_update(self):                                # only the status can change
        current = self.selected_entity() or self._selected
        if current is None:
            self.warn(tr("Click an order in the table first, then press Update."))
            return
        try:
            self.service.set_order_status(current.id, self.read_form()["status"])
        except HANDLED_ERRORS as exc:
            self.warn(str(exc))
            return
        self._selected = current
        self.refresh()
        self.message.emit(tr("Order status updated."))


class AlertsTab(CrudTab):
    title, entity_cls = "Alerts", Alert

    def fields(self):
        return [Field("kind", "Type", "combo", tuple(sorted(Alert._registry))),
                Field("region", "Province / area", "combo", REGIONS),
                Field("subject", "Subject", tip="Weather: the condition. Price: the crop name."),
                Field("detail", "Detail", tip="Weather: advice. Price: the new price.")]

    def extra_buttons(self):
        preview = QPushButton(tr("Preview SMS"))
        preview.setToolTip(tr("Show the text a farmer on a basic phone would receive"))
        preview.clicked.connect(lambda _c=False: self.preview())
        send = QPushButton(tr("Send SMS to farmers in this province"))
        send.setToolTip(tr("Simulated: saves one message per farmer in the province in the SMS outbox"))
        send.clicked.connect(lambda _c=False: self.send_sms())
        return [preview, send]

    def send_sms(self):
        alert = self.selected_entity() or self._selected
        if alert is None:
            self.warn(tr("Click an alert in the table first, then press Send."))
            return
        farmers = [f for f in self.service.farmers.list_all() if f.region == alert.region]
        if not farmers:
            self.warn(f"{tr('There are no farmers registered in')} {alert.region}.")
            return
        answer = QMessageBox.question(
            self, tr("Send SMS"),
            f"{tr('Send this alert to')} {len(farmers)} {tr('farmer(s) in')} {alert.region}?\n\n{alert.sms()}\n\n"
            f"({tr('Simulated - no real text message is sent.')})",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            count = self.service.send_alert_sms(alert)
        except HANDLED_ERRORS as exc:
            self.warn(str(exc))
            return
        self.message.emit(f"{count} {tr('SMS saved in the outbox (see the SMS outbox tab).')}")

    def preview(self):
        try:
            alert = self.create_entity(self.read_form())
        except HANDLED_ERRORS as exc:
            self.warn(str(exc))
            return
        # Same call, different text depending on the subclass -> polymorphism.
        self.warn(f"{type(alert).__name__} ({len(alert.sms())}/160 characters):\n\n{alert.sms()}")


class SmsOutboxTab(CrudTab):
    """Every SMS the system has prepared (simulated). Read-only; shows who got which message."""
    title, entity_cls = "SMS outbox", SmsMessage
    read_only = True

    def fields(self):
        lk = _Lookups(self.service)
        return [Field("farmer_id", "Farmer", "choice", choices=lk.farmers),
                Field("phone", "Phone"),
                Field("region", "Province / area"),
                Field("message", "Message"),
                Field("status", "Status")]


class PlantingsTab(CrudTab):
    """Harvest planner: what is planted, and the day it should be ready (planting date + growing days)."""
    title, entity_cls = "Harvest planner", Planting

    def fields(self):
        lk = _Lookups(self.service)
        return [Field("farmer_id", "Farmer", "choice", choices=lk.farmers),
                Field("crop_id", "Crop", "choice", choices=lk.crops, allow_other=True,
                      tip="Pick a crop, or choose 'Others' and type it in"),
                Field("planted_on", "Planted on", "date"),
                Field("area_ha", "Area (hectares)", "float"),
                Field("status", "Status", "choice", choices=status_choices(Planting.STATUSES),
                      tip="Set to Harvested when the crop is in, or Failed if it was lost"),
                Field("expected_harvest", "Expected harvest", form=False),
                Field("harvest_note", "When", form=False)]

    def value_of(self, entity, name):
        if name in ("expected_harvest", "harvest_note"):          # calculated from the crop's growing days
            crop = self.service.crops.get(entity.crop_id)
            if crop is None:
                return ""
            ready = entity.expected_harvest(crop.growing_days)
            if name == "expected_harvest":
                return str(ready)
            if entity.status != "growing":
                return ""
            return tr(self.service.harvest_text((ready - date.today()).days))
        return super().value_of(entity, name)


class ReviewsTab(CrudTab):
    """Customer ratings of farmers (read-only for the agent)."""
    title, entity_cls = "Ratings", Review
    read_only = True

    def fields(self):
        lk = _Lookups(self.service)
        return [Field("order_id", "Order"), Field("farmer_id", "Farmer", "choice", choices=lk.farmers),
                Field("buyer_id", "Customer", "choice", choices=lk.buyers),
                Field("rating", "Stars (1-5)", "int", maximum=5), Field("comment", "Comment")]


class ComingSoonTab(QWidget):
    """For customers: crops that nearby farmers will harvest soon, closest farmers first."""

    def __init__(self, service, session, parent=None):
        super().__init__(parent)
        self.service, self.session = service, session
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(tr("Crops about to be harvested (next 45 days). Closest farmers are listed first.")))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels([tr("Crop"), tr("Farmer"), tr("Location"), tr("Expected harvest"), tr("Near you")])
        self.table.setAccessibleName("Coming soon table")
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, stretch=1)
        button = QPushButton(tr("Refresh"))
        button.setObjectName("secondary")
        button.clicked.connect(lambda _c=False: self.refresh())
        layout.addWidget(button)
        self.refresh()

    def refresh(self):
        try:
            me = (self.service.buyers if self.session.role == "customer" else self.service.farmers).get(self.session.profile_id)
            region, district = (me.region, getattr(me, "district", "")) if me else ("", "")
            rows = [(self.service.proximity(region, district, r["farmer"]), r)
                    for r in self.service.upcoming_harvests(within_days=45, include_overdue=False)]
        except HANDLED_ERRORS as exc:
            self.warn(str(exc))
            return
        rows.sort(key=lambda x: (x[0], x[1]["ready"]))
        self.table.setRowCount(len(rows))
        for r, (rank, row) in enumerate(rows):
            farmer = row["farmer"]
            cells = [row["crop"].name, farmer.name, f"{farmer.district}, {farmer.region}".strip(", "),
                     f"{row['ready']} ({tr(self.service.harvest_text(row['days_left']))})",
                     tr(self.service.PROXIMITY_LABELS[rank])]
            for c, text in enumerate(cells):
                self.table.setItem(r, c, QTableWidgetItem(text))

    def warn(self, text):
        QMessageBox.warning(self, "AgriLink", text)


class InsightsTab(QWidget):
    """Read-only summaries calculated from the stored data."""

    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service = service
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<b>Insights</b>"))
        self.view = QTextBrowser()
        self.view.setAccessibleName("Insights report")
        layout.addWidget(self.view)
        button = QPushButton("Refresh")
        button.clicked.connect(self.refresh)
        layout.addWidget(button)
        self.refresh()

    def refresh(self):
        def rows(data, unit):
            return "".join(f"<li>{escape(str(k))}: <b>{v:,.2f}</b> {unit}</li>" for k, v in data.items()) or "<li>No data yet</li>"
        try:
            scores = self.service.credit_scores()
            trust = "".join(f"<li>{escape(f.name)}: <b>{escape(self.service.trust_label(f.id))}</b></li>"
                            for f in self.service.farmers.list_all()) or "<li>No data yet</li>"
            html = (f"<h3>Average asking price (active listings)</h3><ul>{rows(self.service.market_prices(), 'NLe per kg')}</ul>"
                    f"<h3>Average yield per hectare</h3><ul>{rows(self.service.yield_per_hectare(), 'kg/ha')}</ul>"
                    f"<h3>Farmer credit score (from sales history)</h3>"
                    f"<ul>{''.join(f'<li>{escape(k)}: <b>{v}</b> / 100</li>' for k, v in scores.items()) or '<li>No data yet</li>'}</ul>"
                    f"<h3>Trust badge and customer rating</h3><ul>{trust}</ul>"
                    f"<h3>Post-harvest loss per crop (lost kg as % of harvested)</h3><ul>{rows(self.service.loss_by_crop(), '%')}</ul>")
        except HANDLED_ERRORS as exc:
            html = f"<p>Could not load insights: {exc}</p>"
        self.view.setHtml(html)
