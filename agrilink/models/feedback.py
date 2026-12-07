"""Ratings: a customer rates the farmer after an order was delivered."""
from __future__ import annotations

from agrilink.errors import ValidationError
from agrilink.models.base import Entity


class Review(Entity):
    TABLE = "reviews"
    COLUMNS = ("order_id", "farmer_id", "buyer_id", "rating", "comment")

    def __init__(self, order_id, farmer_id, buyer_id, rating, comment="", id=None):
        super().__init__(id)
        self.order_id = self.required_id(order_id, "order")
        self.farmer_id = self.required_id(farmer_id, "farmer")
        self.buyer_id = self.required_id(buyer_id, "customer")
        try:
            rating = int(rating)
        except (TypeError, ValueError):
            raise ValidationError("The rating must be a whole number from 1 to 5.") from None
        if not 1 <= rating <= 5:
            raise ValidationError("The rating must be from 1 to 5 stars.")
        self.rating = rating
        self.comment = str(comment or "").strip()[:300]

    def describe(self) -> str:
        return f"{self.rating}/5 - {self.comment}" if self.comment else f"{self.rating}/5"
