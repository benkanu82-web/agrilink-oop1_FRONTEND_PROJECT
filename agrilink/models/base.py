"""Base class for everything AgriLink stores.

OOP concepts shown here: abstract base class, class attribute, instance /
class / static methods.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from agrilink.errors import ValidationError


class Entity(ABC):
    """Abstract parent of every stored object (Farmer, Crop, Order, ...)."""

    TABLE: str = ""                      # PostgreSQL table name
    COLUMNS: tuple[str, ...] = ()        # columns (without id) - an immutable tuple
    HAS_PHOTO: bool = False              # True if the table has a picture column
    _objects_created = 0                 # class attribute shared by all entities

    def __init__(self, id: int | None = None):
        self.id = id
        Entity._objects_created += 1

    # ---- abstract interface -------------------------------------------------
    @abstractmethod
    def describe(self) -> str:
        """Return a short human-readable description (implemented by subclasses)."""

    # ---- instance method ----------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        """Return the column values as a dictionary (used by the database layer)."""
        return {column: getattr(self, column) for column in self.COLUMNS}

    # ---- class methods ------------------------------------------------------
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Entity":
        """Build an entity from a database row or a GUI form."""
        allowed = ("id",) + tuple(cls.COLUMNS)
        return cls(**{k: v for k, v in data.items() if k in allowed})

    @classmethod
    def objects_created(cls) -> int:
        return Entity._objects_created

    # ---- static methods -----------------------------------------------------
    @staticmethod
    def positive_number(value: Any, label: str, allow_zero: bool = False) -> float:
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ValidationError(f"{label} must be a number.") from None
        if number < 0 or (number == 0 and not allow_zero):
            raise ValidationError(f"{label} must be {'zero or more' if allow_zero else 'greater than zero'}.")
        return number

    @staticmethod
    def required_text(value: Any, label: str) -> str:
        text = str(value or "").strip()
        if not text:
            raise ValidationError(f"{label} is required.")
        return text

    @staticmethod
    def required_id(value: Any, label: str) -> int:
        if value in (None, ""):
            raise ValidationError(f"Please select a {label}.")
        return int(value)

    def __repr__(self) -> str:
        return f"<{type(self).__name__} id={self.id}: {self.describe()}>"
