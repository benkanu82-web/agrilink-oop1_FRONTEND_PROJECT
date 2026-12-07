"""Farm side of AgriLink: Crop, Listing (produce for sale), YieldRecord."""
from __future__ import annotations

from datetime import date, timedelta

from agrilink.errors import InsufficientStockError, ValidationError
from agrilink.models.base import Entity


class Crop(Entity):
    TABLE = "crops"
    HAS_PHOTO = True
    COLUMNS = ("name", "category", "growing_days")
    CATEGORIES = ("Cereal", "Legume", "Vegetable", "Fruit", "Root & tuber", "Cash crop")

    def __init__(self, name, category="Cereal", growing_days=90, id=None):
        super().__init__(id)
        self.name = self.required_text(name, "Crop name")
        if category not in self.CATEGORIES:
            raise ValidationError("Unknown crop category.")
        self.category = category
        self.growing_days = int(self.positive_number(growing_days, "Growing days"))

    def describe(self) -> str:
        return f"{self.name} ({self.category}, {self.growing_days} days)"


class Listing(Entity):
    """Produce a farmer lists for buyers to order."""

    TABLE = "listings"
    COLUMNS = ("farmer_id", "crop_id", "quantity_kg", "price_per_kg", "harvest_date", "status")
    STATUSES = ("active", "sold_out", "withdrawn")

    def __init__(self, farmer_id, crop_id, quantity_kg, price_per_kg,
                 harvest_date=None, status="active", id=None):
        super().__init__(id)
        self.farmer_id = self.required_id(farmer_id, "farmer")
        self.crop_id = self.required_id(crop_id, "crop")
        self.__quantity_kg = 0.0
        self.__price_per_kg = 0.0
        self.quantity_kg = quantity_kg
        self.price_per_kg = price_per_kg
        self.harvest_date = harvest_date
        if status not in self.STATUSES:
            raise ValidationError("Unknown listing status.")
        self.status = status

    @property
    def quantity_kg(self) -> float:
        return self.__quantity_kg

    @quantity_kg.setter
    def quantity_kg(self, value) -> None:
        self.__quantity_kg = self.positive_number(value, "Quantity", allow_zero=True)

    @property
    def price_per_kg(self) -> float:
        return self.__price_per_kg

    @price_per_kg.setter
    def price_per_kg(self, value) -> None:
        self.__price_per_kg = self.positive_number(value, "Price per kg")

    @property
    def harvest_date(self) -> date:
        return self.__harvest_date

    @harvest_date.setter
    def harvest_date(self, value) -> None:
        if value in (None, ""):
            value = date.today()
        if isinstance(value, str):
            try:
                value = date.fromisoformat(value)
            except ValueError:
                raise ValidationError("Harvest date must look like 2026-11-24.") from None
        self.__harvest_date = value

    @property
    def total_value(self) -> float:
        return round(self.quantity_kg * self.price_per_kg, 2)

    def reduce_stock(self, amount: float) -> None:
        if amount > self.quantity_kg:
            raise InsufficientStockError(
                f"Only {self.quantity_kg:g} kg left, but {amount:g} kg was requested.")
        self.quantity_kg = self.quantity_kg - amount
        if self.quantity_kg == 0:
            self.status = "sold_out"

    def restore_stock(self, amount: float) -> None:
        self.quantity_kg = self.quantity_kg + amount
        if self.status == "sold_out":
            self.status = "active"

    def describe(self) -> str:
        return f"{self.quantity_kg:g} kg at NLe {self.price_per_kg:.2f}/kg ({self.status})"


class YieldRecord(Entity):
    """Crop-yield monitoring: what a farmer harvested from how much land (and how much was lost)."""

    TABLE = "yield_records"
    COLUMNS = ("farmer_id", "crop_id", "season", "area_ha", "harvested_kg", "lost_kg")

    def __init__(self, farmer_id, crop_id, season, area_ha, harvested_kg, lost_kg=0, id=None):
        super().__init__(id)
        self.farmer_id = self.required_id(farmer_id, "farmer")
        self.crop_id = self.required_id(crop_id, "crop")
        self.season = self.required_text(season, "Season")
        self.area_ha = self.positive_number(area_ha, "Area (ha)")
        self.harvested_kg = self.positive_number(harvested_kg, "Harvested kg", allow_zero=True)
        self.lost_kg = self.positive_number(lost_kg or 0, "Lost kg", allow_zero=True)
        if self.lost_kg > self.harvested_kg:
            raise ValidationError("Lost kg cannot be more than the harvested kg.")

    @property
    def yield_per_ha(self) -> float:
        return round(self.harvested_kg / self.area_ha, 2)

    @property
    def loss_percent(self) -> float:
        return round(self.lost_kg * 100 / self.harvested_kg, 1) if self.harvested_kg else 0.0

    def describe(self) -> str:
        return f"{self.season}: {self.harvested_kg:g} kg from {self.area_ha:g} ha ({self.yield_per_ha} kg/ha)"


class Planting(Entity):
    """Harvest planner: a crop a farmer planted. Ready date = planting date + the crop's growing days."""

    TABLE = "plantings"
    COLUMNS = ("farmer_id", "crop_id", "planted_on", "area_ha", "status")
    STATUSES = ("growing", "harvested", "failed")

    def __init__(self, farmer_id, crop_id, planted_on=None, area_ha=1.0, status="growing", id=None):
        super().__init__(id)
        self.farmer_id = self.required_id(farmer_id, "farmer")
        self.crop_id = self.required_id(crop_id, "crop")
        if planted_on in (None, ""):
            planted_on = date.today()
        if isinstance(planted_on, str):
            try:
                planted_on = date.fromisoformat(planted_on)
            except ValueError:
                raise ValidationError("Planting date must look like 2026-05-20.") from None
        self.planted_on = planted_on
        self.area_ha = self.positive_number(area_ha, "Area (ha)")
        if status not in self.STATUSES:
            raise ValidationError("Unknown planting status.")
        self.status = status

    def expected_harvest(self, growing_days: int) -> date:
        return self.planted_on + timedelta(days=int(growing_days))

    def describe(self) -> str:
        return f"Planted {self.planted_on} on {self.area_ha:g} ha ({self.status})"
