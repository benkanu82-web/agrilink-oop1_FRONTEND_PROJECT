"""Weather and price alerts sent to farmers (SMS-length messages).

Alert is abstract; WeatherAlert and PriceAlert override message() ->
polymorphism. Hierarchical inheritance (two children of one parent).
"""
from __future__ import annotations

from abc import abstractmethod

from agrilink.models.base import Entity


class Alert(Entity):
    TABLE = "alerts"
    COLUMNS = ("kind", "region", "subject", "detail")
    KIND = ""
    _registry: dict[str, type] = {}
    SMS_LIMIT = 160

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if cls.KIND:
            Alert._registry[cls.KIND] = cls

    def __init__(self, region, subject, detail="", id=None, kind=None):
        super().__init__(id)
        self.region = self.required_text(region, "Region")
        self.subject = self.required_text(subject, "Subject")
        self.detail = str(detail or "").strip()

    @property
    def kind(self) -> str:
        return self.KIND

    @abstractmethod
    def message(self) -> str:
        """Full text of the alert."""

    def sms(self) -> str:
        """Message trimmed to one SMS so basic phones can receive it."""
        text = self.message()
        return text if len(text) <= self.SMS_LIMIT else text[: self.SMS_LIMIT - 3] + "..."

    def describe(self) -> str:
        return self.sms()

    @classmethod
    def from_dict(cls, data):
        """Pick the right subclass from the 'kind' column."""
        target = cls._registry.get(data.get("kind"), cls) if cls is Alert else cls
        allowed = ("id", "kind") + tuple(cls.COLUMNS)
        return target(**{k: v for k, v in data.items() if k in allowed})


class WeatherAlert(Alert):
    KIND = "weather"

    def message(self) -> str:
        advice = f" {self.detail}" if self.detail else ""
        return f"WEATHER ALERT for {self.region}: {self.subject}.{advice}"


class PriceAlert(Alert):
    KIND = "price"

    def message(self) -> str:
        price = f" now {self.detail}" if self.detail else ""
        return f"PRICE UPDATE for {self.region}: {self.subject}{price}."


class SmsMessage(Entity):
    """One text message prepared for one farmer (simulated - no real SMS gateway is called)."""

    TABLE = "sms_messages"
    COLUMNS = ("farmer_id", "phone", "region", "message", "status")
    STATUSES = ("sent (simulated)", "failed")

    def __init__(self, farmer_id, phone, region, message, status="sent (simulated)", id=None):
        super().__init__(id)
        self.farmer_id = self.required_id(farmer_id, "farmer")
        self.phone = self.required_text(phone, "Phone")
        self.region = self.required_text(region, "Region")
        self.message = self.required_text(message, "Message")
        self.status = status if status in self.STATUSES else "failed"

    def describe(self) -> str:
        return f"SMS to {self.phone}: {self.message}"
