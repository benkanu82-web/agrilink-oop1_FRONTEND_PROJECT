"""People in AgriLink: Person -> Farmer / Buyer.

OOP concepts: encapsulation (private variables, @property), single
inheritance (Buyer), multiple inheritance (Farmer + CreditScoreMixin),
method overriding and super().
"""
from __future__ import annotations

import re
from typing import Iterable

from agrilink.errors import ValidationError
from agrilink.models.base import Entity


REGIONS = ("Western Area", "Northern Province", "North West Province",
           "Southern Province", "Eastern Province")


class Person(Entity):
    """Common data for anyone using the platform. Private fields + properties."""

    _PHONE_RE = re.compile(r"^(?:\+?232|0)?(\d{8})$")   # Sierra Leone: +232 XX XXX XXX or 0XX XXX XXX

    def __init__(self, name: str, phone: str, region: str, id: int | None = None):
        super().__init__(id)
        self.__name = ""
        self.__phone = ""
        self.__region = ""
        self.name = name          # goes through the setters (validation)
        self.phone = phone
        self.region = region

    @property
    def name(self) -> str:
        return self.__name

    @name.setter
    def name(self, value: str) -> None:
        self.__name = self.required_text(value, "Name")

    @property
    def phone(self) -> str:
        return self.__phone

    @phone.setter
    def phone(self, value: str) -> None:
        cleaned = re.sub(r"[\s\-()]", "", str(value or ""))
        match = self._PHONE_RE.match(cleaned)
        if not match:
            raise ValidationError("Enter a Sierra Leone number, e.g. +232 76 123 456 or 076 123 456.")
        self.__phone = "+232" + match.group(1)          # always stored in international format

    @property
    def region(self) -> str:
        return self.__region

    @region.setter
    def region(self, value: str) -> None:
        self.__region = self.required_text(value, "Region")

    def describe(self) -> str:
        return f"{self.name} ({self.region})"


class CreditScoreMixin:
    """Mixin: turns a farmer's sales history into a simple 0-100 score.

    AgriLink's report says transaction history helps farmers qualify for credit.
    """

    def credit_score(self, sale_amounts: Iterable[float]) -> int:
        amounts = tuple(sale_amounts)          # tuple = immutable snapshot
        if not amounts:
            return 0
        return int(min(100, len(amounts) * 10 + sum(amounts) / 1000))

    @staticmethod
    def trust_band(score: int) -> str:
        """Badge shown next to a farmer: New (0), Bronze (1-29), Silver (30-69), Gold (70+).
        Same thresholds as the SQL view v_farmer_trust."""
        if score >= 70:
            return "Gold"
        if score >= 30:
            return "Silver"
        return "Bronze" if score >= 1 else "New"


class Farmer(Person, CreditScoreMixin):          # multiple inheritance
    TABLE = "farmers"
    HAS_PHOTO = True
    COLUMNS = ("name", "phone", "region", "district", "language")
    # The farmer's tribe (ethnic group) is collected as farmer data. It is stored in the
    # database column "language" (kept so older databases and SQL scripts keep working).
    TRIBES = ("Mende", "Temne", "Limba", "Krio", "Kono", "Kissi", "Loko", "Koranko", "Fula",
              "Mandingo", "Sherbro", "Susu", "Yalunka", "Vai", "Gola", "Kru", "Other")
    LANGUAGES = TRIBES                            # old name, kept for compatibility

    def __init__(self, name, phone, region, district="", language="Krio", id=None):
        super().__init__(name, phone, region, id)
        self.district = str(district or "").strip()
        self.language = language if language in self.TRIBES else "Other"

    @property
    def tribe(self) -> str:
        return self.language

    @property
    def location(self) -> tuple[str, str]:
        """Immutable (region, district) pair."""
        return (self.region, self.district)

    def describe(self) -> str:                    # overriding
        return f"Farmer {self.name} - {self.district or 'n/a'}, {self.region}"


class Buyer(Person):                              # single inheritance
    TABLE = "buyers"
    HAS_PHOTO = True                              # the picture is the business logo
    COLUMNS = ("name", "phone", "region", "buyer_type", "district")
    BUYER_TYPES = ("Trader", "Restaurant", "Processor", "Supermarket")

    def __init__(self, name, phone, region, buyer_type="Trader", district="", id=None):
        super().__init__(name, phone, region, id)
        if buyer_type not in self.BUYER_TYPES:
            raise ValidationError(f"Buyer type must be one of {', '.join(self.BUYER_TYPES)}.")
        self.buyer_type = buyer_type
        self.district = str(district or "").strip()           # used for "near you" matching

    def describe(self) -> str:
        return f"{self.buyer_type} buyer {super().describe()}"


class Agent(Person):
    """A field agent / administrator. Can manage everything and create accounts."""
    TABLE = "agents"
    COLUMNS = ("name", "phone", "region")

    def describe(self) -> str:
        return f"Agent {super().describe()}"
