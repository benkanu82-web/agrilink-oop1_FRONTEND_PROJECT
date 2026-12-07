"""Orders and payments.

Payment is an abstract base class (interface); each payment channel
implements it differently -> polymorphism.
"""
from __future__ import annotations

import uuid
from abc import ABC, abstractmethod

from agrilink.errors import ValidationError
from agrilink.models.base import Entity


class Payment(ABC):
    """Interface every payment channel must implement."""

    name = ""
    settles_immediately = True

    @abstractmethod
    def fee(self, amount: float) -> float:
        """Transaction fee charged for this amount."""

    @abstractmethod
    def process(self, amount: float) -> str:
        """Process the payment and return a reference. (Simulated - no real API.)"""

    @staticmethod
    def _reference(prefix: str) -> str:
        return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"

    @staticmethod
    def for_method(method: str) -> "Payment":
        """Factory: choose the right subclass from its display name."""
        try:
            return PAYMENT_METHODS[method]()
        except KeyError:
            raise ValidationError(f"Unknown payment method: {method}") from None


class OrangeMoneyPayment(Payment):
    name = "Orange Money"

    def fee(self, amount: float) -> float:
        return round(amount * 0.01, 2)               # 1 % (illustrative rate)

    def process(self, amount: float) -> str:
        return self._reference("OM")


class AfrimoneyPayment(Payment):
    name = "Afrimoney"

    def fee(self, amount: float) -> float:
        return round(amount * 0.015, 2)              # 1.5 % (illustrative rate)

    def process(self, amount: float) -> str:
        return self._reference("AF")


class BankTransferPayment(Payment):
    name = "Bank Transfer"

    def fee(self, amount: float) -> float:
        return 5.0                                    # flat fee in NLe

    def process(self, amount: float) -> str:
        return self._reference("BT")


class CashOnDeliveryPayment(Payment):
    name = "Cash on Delivery"
    settles_immediately = False                       # paid when goods arrive

    def fee(self, amount: float) -> float:
        return 0.0

    def process(self, amount: float) -> str:
        return self._reference("COD")


PAYMENT_METHODS = {cls.name: cls for cls in (OrangeMoneyPayment, AfrimoneyPayment, BankTransferPayment, CashOnDeliveryPayment)}


class Order(Entity):
    TABLE = "orders"
    COLUMNS = ("listing_id", "buyer_id", "quantity_kg", "total_amount",
               "payment_method", "payment_ref", "status")
    STATUSES = ("pending", "paid", "delivered", "cancelled")

    def __init__(self, listing_id, buyer_id, quantity_kg, total_amount=0.0,
                 payment_method="Orange Money", payment_ref="", status="pending", id=None):
        super().__init__(id)
        self.listing_id = self.required_id(listing_id, "listing")
        self.buyer_id = self.required_id(buyer_id, "buyer")
        self.quantity_kg = self.positive_number(quantity_kg, "Order quantity")
        self.total_amount = self.positive_number(total_amount, "Total", allow_zero=True)
        if payment_method not in PAYMENT_METHODS:
            raise ValidationError(f"Unknown payment method: {payment_method}")
        self.payment_method = payment_method
        self.payment_ref = payment_ref or ""
        if status not in self.STATUSES:
            raise ValidationError("Unknown order status.")
        self.status = status

    def describe(self) -> str:
        return f"Order of {self.quantity_kg:g} kg, NLe {self.total_amount:.2f} ({self.status})"
