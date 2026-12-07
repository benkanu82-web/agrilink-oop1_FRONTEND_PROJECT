"""How orders are saved. Same interface, two ways of keeping it correct.

* MemoryOrderStore   - Python code keeps stock and the order in step (tests)
* PostgresOrderStore - calls the stored procedures in PostgreSQL, so the order
                       row and the stock change happen in ONE database
                       transaction (all-or-nothing, safe for many buyers)
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal

from agrilink.errors import ValidationError
from agrilink.models import Order


class OrderStore(ABC):
    @abstractmethod
    def place(self, listing_id, buyer_id, quantity_kg, payment_method, payment_ref, status) -> Order: ...

    @abstractmethod
    def set_status(self, order_id, new_status) -> None: ...


class MemoryOrderStore(OrderStore):
    def __init__(self, orders_repo, listings_repo):
        self.orders, self.listings = orders_repo, listings_repo

    def place(self, listing_id, buyer_id, quantity_kg, payment_method, payment_ref, status):
        listing = self.listings.get(listing_id)
        if listing is None:
            raise ValidationError("Please select a listing.")
        if listing.status != "active":
            raise ValidationError(f"This listing is {listing.status.replace('_', ' ')} and cannot be ordered.")
        order = Order(listing_id, buyer_id, quantity_kg,
                      total_amount=round(float(quantity_kg) * listing.price_per_kg, 2),
                      payment_method=payment_method, payment_ref=payment_ref, status=status)
        listing.reduce_stock(order.quantity_kg)            # may raise InsufficientStockError
        self.orders.add(order)
        self.listings.update(listing)
        return order

    def set_status(self, order_id, new_status):
        order = self.orders.get(order_id)
        if order is None:
            raise ValidationError("Order not found.")
        if new_status not in Order.STATUSES:
            raise ValidationError("Unknown order status.")
        if new_status == order.status:
            return
        if order.status == "cancelled":
            raise ValidationError("A cancelled order cannot be reopened.")
        if order.status == "delivered" and new_status == "cancelled":
            raise ValidationError("A delivered order cannot be cancelled.")
        if new_status == "cancelled":                      # put the kilograms back
            listing = self.listings.get(order.listing_id)
            if listing is not None:
                listing.restore_stock(order.quantity_kg)
                self.listings.update(listing)
        order.status = new_status
        self.orders.update(order)


class PostgresOrderStore(OrderStore):
    def __init__(self, dsn: str | None = None):
        from agrilink.config import database_url
        self.dsn = dsn or database_url()

    def _run(self, action):
        import psycopg
        from agrilink.db import connect, translate_error
        try:
            with connect(self.dsn) as conn:
                return action(conn)
        except psycopg.Error as exc:
            raise translate_error(exc) from exc

    def place(self, listing_id, buyer_id, quantity_kg, payment_method, payment_ref, status):
        # Explicit casts (::bigint, ::numeric ...) let PostgreSQL pick the procedure signature.
        def action(conn):
            conn.execute("CALL agri_place_order(%s::bigint, %s::bigint, %s::numeric, %s::text, %s::text, %s::text)",
                         (listing_id, buyer_id, Decimal(str(quantity_kg)), payment_method, payment_ref, status))
            cols = ", ".join(("id",) + Order.COLUMNS)
            return conn.execute(f"SELECT {cols} FROM orders WHERE payment_ref = %s ORDER BY id DESC LIMIT 1",
                                (payment_ref,)).fetchone()
        return Order.from_dict(self._run(action))

    def set_status(self, order_id, new_status):
        self._run(lambda conn: conn.execute("CALL agri_update_order_status(%s::integer, %s::text)",
                                            (order_id, new_status)))
