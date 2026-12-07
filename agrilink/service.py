"""Business rules of AgriLink, kept separate from the GUI and the database."""
from __future__ import annotations

from collections import defaultdict
from datetime import date

from agrilink.errors import ValidationError
from agrilink.models import (Agent, Alert, Buyer, Crop, Entity, Farmer, Listing, Order, Payment,
                             Planting, Review, SmsMessage, User, YieldRecord)
from agrilink.models.people import CreditScoreMixin
from agrilink.order_store import MemoryOrderStore, OrderStore
from agrilink.repository import Repository

COMPLETED = ("paid", "delivered")          # order statuses that count as a real sale
FAIR_MARGIN = 10.0                         # a price within +/-10 % of the market average is "fair"


class AgriLinkService:
    def __init__(self, repos: dict[type, Repository], order_store: OrderStore | None = None):
        self._repos = repos
        self.farmers = repos[Farmer]
        self.buyers = repos[Buyer]
        self.crops = repos[Crop]
        self.listings = repos[Listing]
        self.yields = repos[YieldRecord]
        self.orders = repos[Order]
        self.alerts = repos[Alert]
        self.agents = repos.get(Agent)
        self.users = repos.get(User)
        self.sms = repos.get(SmsMessage)             # optional: SMS outbox
        self.plantings = repos.get(Planting)         # optional: harvest planner
        self.reviews = repos.get(Review)             # optional: ratings
        # Memory by default; main.py passes the PostgreSQL one (stored procedures).
        self.order_store = order_store or MemoryOrderStore(self.orders, self.listings)

    def repo_for(self, entity_cls: type) -> Repository:
        return self._repos[entity_cls]

    # ---- crops --------------------------------------------------------------
    def find_crop(self, name: str) -> Crop | None:
        wanted = str(name or "").strip().lower()
        return next((c for c in self.crops.list_all() if c.name.strip().lower() == wanted), None)

    def get_or_create_crop(self, name: str, category: str = "Vegetable", growing_days: int = 90) -> Crop:
        """The 'Others' option in the crop drop-downs: reuse the crop if it exists, else add it."""
        clean = " ".join(str(name or "").split())
        if not clean:
            raise ValidationError("Type the name of the crop.")
        existing = self.find_crop(clean)
        if existing is not None:
            return existing
        return self.crops.add(Crop(clean[:1].upper() + clean[1:], category, growing_days))

    # ---- listings -----------------------------------------------------------
    def add_listing(self, listing: Listing) -> Listing:
        """A new listing always starts as Active (it can only become sold out / withdrawn later)."""
        if listing.quantity_kg <= 0:
            raise ValidationError("Quantity must be greater than zero to list a crop for sale.")
        listing.status = "active"
        return self.listings.add(listing)

    def update_listing(self, listing: Listing) -> None:
        """Keep the status honest: no stock -> sold out; new stock on a sold-out listing -> active."""
        if listing.quantity_kg == 0 and listing.status == "active":
            listing.status = "sold_out"
        elif listing.quantity_kg > 0 and listing.status == "sold_out":
            listing.status = "active"
        self.listings.update(listing)

    # ---- SMS (simulated) ----------------------------------------------------
    def send_alert_sms(self, alert) -> int:
        """Prepare the alert as an SMS for every farmer in the alert's province.
        Nothing is really sent: a row is saved in the outbox so you can see who would get it."""
        if self.sms is None:
            raise ValidationError("The SMS outbox is not available in this setup.")
        farmers = [f for f in self.farmers.list_all() if f.region == alert.region]
        text = alert.sms()
        for farmer in farmers:
            self.sms.add(SmsMessage(farmer.id, farmer.phone, farmer.region, text))
        return len(farmers)

    # ---- orders -------------------------------------------------------------
    def place_order(self, listing_id, buyer_id, quantity_kg, payment_method="Orange Money") -> Order:
        listing = self.listings.get(listing_id)
        if listing is None:
            raise ValidationError("Please select a listing.")
        if self.buyers.get(buyer_id) is None:
            raise ValidationError("Please select a buyer.")
        if listing.status != "active":
            raise ValidationError(f"This listing is {listing.status.replace('_', ' ')} and cannot be ordered.")
        quantity = Entity.positive_number(quantity_kg, "Order quantity")

        payment = Payment.for_method(payment_method)            # polymorphism
        amount = round(quantity * listing.price_per_kg, 2)
        reference = payment.process(amount)
        status = "paid" if payment.settles_immediately else "pending"
        return self.order_store.place(listing_id, buyer_id, quantity, payment_method, reference, status)

    def set_order_status(self, order_id, status: str) -> None:
        self.order_store.set_status(order_id, status)

    def cancel_order(self, order_id) -> None:
        self.order_store.set_status(order_id, "cancelled")

    # ---- who owns what (used to limit what each role can see) ---------------
    def listing_ids_of_farmer(self, farmer_id) -> set[int]:
        return {l.id for l in self.listings.find_by("farmer_id", farmer_id)}

    # ---- farmer credit history ---------------------------------------------
    def farmer_credit_score(self, farmer_id) -> int:
        farmer = self.farmers.get(farmer_id)
        if farmer is None:
            raise ValidationError("Farmer not found.")
        ids = self.listing_ids_of_farmer(farmer_id)
        sales = [o.total_amount for o in self.orders.list_all()
                 if o.listing_id in ids and o.status in COMPLETED]
        return farmer.credit_score(sales)

    # ---- summaries ------------------------------------------------------------
    def market_prices(self) -> dict[str, float]:
        """Average asking price per kg for each crop (active listings only)."""
        names = {c.id: c.name for c in self.crops.list_all()}
        prices: dict[str, list[float]] = defaultdict(list)
        for l in self.listings.list_all():
            if l.status == "active":
                prices[names.get(l.crop_id, "?")].append(l.price_per_kg)
        return {crop: round(sum(v) / len(v), 2) for crop, v in sorted(prices.items())}

    def yield_per_hectare(self) -> dict[str, float]:
        names = {c.id: c.name for c in self.crops.list_all()}
        totals: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
        for r in self.yields.list_all():
            t = totals[names.get(r.crop_id, "?")]
            t[0] += r.harvested_kg
            t[1] += r.area_ha
        return {crop: round(kg / ha, 2) for crop, (kg, ha) in sorted(totals.items())}

    def credit_scores(self) -> dict[str, int]:
        return {f.name: self.farmer_credit_score(f.id) for f in self.farmers.list_all()}

    def orders_by_status(self) -> dict[str, int]:
        counts = {s: 0 for s in Order.STATUSES}
        for o in self.orders.list_all():
            counts[o.status] += 1
        return counts

    def system_stats(self) -> dict[str, float]:
        active = [l for l in self.listings.list_all() if l.status == "active"]
        orders = self.orders.list_all()
        return {
            "Farmers": len(self.farmers.list_all()),
            "Customers": len(self.buyers.list_all()),
            "Active listings": len(active),
            "Kg available": sum(l.quantity_kg for l in active),
            "Orders": len(orders),
            "Sales (NLe)": sum(o.total_amount for o in orders if o.status in COMPLETED),
        }

    def _crop_names(self) -> dict[int, str]:
        return {c.id: c.name for c in self.crops.list_all()}

    def farmer_stats(self, farmer_id) -> dict[str, float]:
        mine = self.listings.find_by("farmer_id", farmer_id)
        ids = {l.id for l in mine}
        orders = [o for o in self.orders.list_all() if o.listing_id in ids]
        active = [l for l in mine if l.status == "active"]
        return {
            "Active listings": len(active),
            "Kg available": sum(l.quantity_kg for l in active),
            "Orders received": len(orders),
            "Awaiting delivery": sum(1 for o in orders if o.status in ("pending", "paid")),
            "Earnings (NLe)": sum(o.total_amount for o in orders if o.status in COMPLETED),
            "Credit score": self.farmer_credit_score(farmer_id),
        }

    def earnings_by_crop(self, farmer_id) -> dict[str, float]:
        listing_crop = {l.id: l.crop_id for l in self.listings.find_by("farmer_id", farmer_id)}
        names, totals = self._crop_names(), defaultdict(float)
        for o in self.orders.list_all():
            if o.listing_id in listing_crop and o.status in COMPLETED:
                totals[names.get(listing_crop[o.listing_id], "?")] += o.total_amount
        return dict(sorted(totals.items()))

    def customer_stats(self, buyer_id) -> dict[str, float]:
        orders = self.orders.find_by("buyer_id", buyer_id)
        return {
            "Orders": len(orders),
            "Awaiting delivery": sum(1 for o in orders if o.status in ("pending", "paid")),
            "Delivered": sum(1 for o in orders if o.status == "delivered"),
            "Spent (NLe)": sum(o.total_amount for o in orders if o.status in COMPLETED),
            "Kg bought": sum(o.quantity_kg for o in orders if o.status in COMPLETED),
        }

    def spend_by_crop(self, buyer_id) -> dict[str, float]:
        listing_crop = {l.id: l.crop_id for l in self.listings.list_all()}
        names, totals = self._crop_names(), defaultdict(float)
        for o in self.orders.find_by("buyer_id", buyer_id):
            if o.status in COMPLETED:
                totals[names.get(listing_crop.get(o.listing_id), "?")] += o.total_amount
        return dict(sorted(totals.items()))


    # =====================================================================
    # 1. Fair price check
    # =====================================================================
    def fair_price_check(self, crop_id, price, farmer_id=None) -> dict:
        """Compare a price with what OTHER farmers currently ask for the same crop.
        Returns verdict 'fair' / 'high' / 'low' / 'no_data' plus the numbers to show."""
        price = Entity.positive_number(price, "Price per kg")
        others = [l.price_per_kg for l in self.listings.list_all()
                  if l.crop_id == crop_id and l.status == "active" and l.quantity_kg > 0
                  and (farmer_id is None or l.farmer_id != farmer_id)]
        if not others:
            return {"verdict": "no_data", "average": None, "percent": None, "lowest": None,
                    "highest": None, "count": 0, "price": price}
        average = sum(others) / len(others)
        percent = round((price - average) * 100 / average, 1)
        verdict = "high" if percent > FAIR_MARGIN else "low" if percent < -FAIR_MARGIN else "fair"
        return {"verdict": verdict, "average": round(average, 2), "percent": percent,
                "lowest": min(others), "highest": max(others), "count": len(others), "price": price}

    def fair_price_text(self, crop_id, price, farmer_id=None) -> str:
        r = self.fair_price_check(crop_id, price, farmer_id)
        if r["verdict"] == "no_data":
            return "No other farmer is selling this crop right now, so there is nothing to compare with."
        where = (f"Others ask NLe {r['lowest']:,.2f} to {r['highest']:,.2f} per kg "
                 f"(average NLe {r['average']:,.2f}, {r['count']} listing(s)).")
        if r["verdict"] == "fair":
            return f"Fair price: your NLe {r['price']:,.2f} is within {FAIR_MARGIN:g}% of the market average. {where}"
        if r["verdict"] == "high":
            return (f"Your NLe {r['price']:,.2f} is {r['percent']:g}% ABOVE the market average. "
                    f"Buyers may choose cheaper listings. {where}")
        return (f"Your NLe {r['price']:,.2f} is {abs(r['percent']):g}% BELOW the market average. "
                f"You may be selling for less than you could. {where}")

    # =====================================================================
    # 2. Harvest planner
    # =====================================================================
    def upcoming_harvests(self, farmer_id=None, within_days=None, include_overdue=True) -> list[dict]:
        """Growing crops with their expected harvest date, soonest first."""
        if self.plantings is None:
            return []
        crops = {c.id: c for c in self.crops.list_all()}
        farmers = {f.id: f for f in self.farmers.list_all()}
        today, rows = date.today(), []
        for p in self.plantings.list_all():
            if p.status != "growing" or (farmer_id is not None and p.farmer_id != farmer_id):
                continue
            crop, farmer = crops.get(p.crop_id), farmers.get(p.farmer_id)
            if crop is None or farmer is None:
                continue
            ready = p.expected_harvest(crop.growing_days)
            left = (ready - today).days
            if within_days is not None and left > within_days:
                continue
            if left < 0 and not include_overdue:
                continue
            rows.append({"planting": p, "crop": crop, "farmer": farmer, "ready": ready, "days_left": left})
        return sorted(rows, key=lambda r: r["ready"])

    @staticmethod
    def harvest_text(days_left: int) -> str:
        if days_left < 0:
            return f"overdue by {-days_left} day(s)"
        if days_left == 0:
            return "ready today"
        return f"ready in {days_left} day(s)"

    # =====================================================================
    # 5. Ratings and 3. trust
    # =====================================================================
    def farmer_of_order(self, order) -> int | None:
        listing = self.listings.get(order.listing_id)
        return listing.farmer_id if listing else None

    def add_review(self, order_id, buyer_id, rating, comment="") -> Review:
        if self.reviews is None:
            raise ValidationError("Ratings are not available in this setup.")
        order = self.orders.get(order_id)
        if order is None:
            raise ValidationError("Please select an order.")
        if order.buyer_id != buyer_id:
            raise ValidationError("You can only rate your own orders.")
        if order.status != "delivered":
            raise ValidationError("You can rate an order once it has been delivered.")
        if self.reviews.find_by("order_id", order.id):
            raise ValidationError("You already rated this order.")
        farmer_id = self.farmer_of_order(order)
        return self.reviews.add(Review(order.id, farmer_id, buyer_id, rating, comment))

    def reviewed_order_ids(self) -> set[int]:
        return {r.order_id for r in self.reviews.list_all()} if self.reviews is not None else set()

    def farmer_rating(self, farmer_id) -> tuple[float | None, int]:
        """(average stars or None, number of ratings)"""
        if self.reviews is None:
            return None, 0
        stars = [r.rating for r in self.reviews.find_by("farmer_id", farmer_id)]
        return (round(sum(stars) / len(stars), 2), len(stars)) if stars else (None, 0)

    def farmer_trust(self, farmer_id) -> dict:
        score = self.farmer_credit_score(farmer_id)
        ids = self.listing_ids_of_farmer(farmer_id)
        sales = [o.total_amount for o in self.orders.list_all() if o.listing_id in ids and o.status in COMPLETED]
        average, count = self.farmer_rating(farmer_id)
        return {"score": score, "band": Farmer.trust_band(score), "completed_orders": len(sales),
                "total_sales": round(sum(sales), 2), "rating": average, "rating_count": count}

    @staticmethod
    def _trust_text(band, rating, count) -> str:
        stars = f"{rating:.1f}/5 ({count})" if rating is not None else "no ratings yet"
        return f"{band} - {stars}"

    def trust_label(self, farmer_id) -> str:
        t = self.farmer_trust(farmer_id)
        return self._trust_text(t["band"], t["rating"], t["rating_count"])

    def trust_labels(self, farmer_ids) -> dict[int, str]:
        """Same text as trust_label for many farmers, reading each table only once
        (the marketplace shows one badge per row)."""
        owner = {l.id: l.farmer_id for l in self.listings.list_all()}
        sales: dict[int, list[float]] = defaultdict(list)
        for o in self.orders.list_all():
            if o.status in COMPLETED and owner.get(o.listing_id) is not None:
                sales[owner[o.listing_id]].append(o.total_amount)
        stars: dict[int, list[int]] = defaultdict(list)
        if self.reviews is not None:
            for r in self.reviews.list_all():
                stars[r.farmer_id].append(r.rating)
        scorer, labels = CreditScoreMixin(), {}
        for fid in farmer_ids:
            score = scorer.credit_score(sales[fid])
            rating = round(sum(stars[fid]) / len(stars[fid]), 2) if stars[fid] else None
            labels[fid] = self._trust_text(Farmer.trust_band(score), rating, len(stars[fid]))
        return labels

    def loan_readiness(self, farmer_id) -> dict:
        """A plain summary a farmer can show a lender. It is information, not a bank decision."""
        farmer = self.farmers.get(farmer_id)
        if farmer is None:
            raise ValidationError("Farmer not found.")
        t = self.farmer_trust(farmer_id)
        loss = self.loss_summary(farmer_id)
        harvested = sum(r["harvested_kg"] for r in loss)
        lost = sum(r["lost_kg"] for r in loss)
        loss_percent = round(lost * 100 / harvested, 1) if harvested else 0.0
        rating_ok = t["rating"] is None or t["rating"] >= 3.5
        if t["completed_orders"] >= 3 and rating_ok and loss_percent <= 30:
            status = "Ready"
        elif t["completed_orders"] >= 1:
            status = "Almost ready"
        else:
            status = "Not yet"
        reasons = []
        if t["completed_orders"] < 3:
            reasons.append(f"complete {3 - t['completed_orders']} more sale(s) through AgriLink")
        if not rating_ok:
            reasons.append("improve customer ratings to at least 3.5 stars")
        if loss_percent > 30:
            reasons.append("reduce post-harvest losses below 30%")
        return {"farmer": farmer, **t, "harvested_kg": harvested, "lost_kg": lost,
                "loss_percent": loss_percent, "status": status, "to_do": reasons,
                "growing": len(self.upcoming_harvests(farmer_id)), "date": date.today()}

    # =====================================================================
    # 7. Nearby matching
    # =====================================================================
    @staticmethod
    def proximity(viewer_region, viewer_district, farmer) -> int:
        """0 = same district, 1 = same province, 2 = elsewhere (smaller is closer)."""
        same_region = bool(viewer_region) and farmer.region == viewer_region
        if same_region and viewer_district and farmer.district.strip().lower() == viewer_district.strip().lower():
            return 0
        return 1 if same_region else 2

    PROXIMITY_LABELS = ("Same district", "Same province", "Other province")

    # =====================================================================
    # 8. Losses
    # =====================================================================
    def loss_summary(self, farmer_id=None) -> list[dict]:
        """Per farmer and crop: harvested, lost, sold, left over and loss %."""
        crops = {c.id: c.name for c in self.crops.list_all()}
        farmers = {f.id: f.name for f in self.farmers.list_all()}
        listing_owner = {l.id: (l.farmer_id, l.crop_id) for l in self.listings.list_all()}
        totals: dict[tuple, list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0])
        for y in self.yields.list_all():
            if farmer_id is not None and y.farmer_id != farmer_id:
                continue
            t = totals[(y.farmer_id, y.crop_id)]
            t[0] += y.harvested_kg
            t[1] += y.lost_kg
        for o in self.orders.list_all():
            key = listing_owner.get(o.listing_id)
            if key in totals and o.status in COMPLETED:
                totals[key][2] += o.quantity_kg
        rows = []
        for (fid, cid), (harvested, lost, sold) in sorted(totals.items()):
            rows.append({"farmer_id": fid, "farmer": farmers.get(fid, "?"), "crop_id": cid,
                         "crop": crops.get(cid, "?"), "harvested_kg": harvested, "lost_kg": lost,
                         "sold_kg": sold, "left_kg": max(0.0, harvested - lost - sold),
                         "loss_percent": round(lost * 100 / harvested, 1) if harvested else 0.0})
        return rows

    def loss_by_crop(self, farmer_id=None) -> dict[str, float]:
        """Loss % per crop (for the bar chart)."""
        by_crop: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
        for r in self.loss_summary(farmer_id):
            by_crop[r["crop"]][0] += r["harvested_kg"]
            by_crop[r["crop"]][1] += r["lost_kg"]
        return {c: round(l * 100 / h, 1) for c, (h, l) in sorted(by_crop.items()) if h}
