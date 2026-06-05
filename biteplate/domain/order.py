"""Orders and the lines that belong to them.

An :class:`Order` owns a list of :class:`OrderItem` objects. Each
``OrderItem`` ties a :class:`~biteplate.domain.menu.MenuItem` to a quantity
and optional notes (e.g. "no onions"). An order moves through a small
lifecycle and refuses edits once the kitchen has started cooking.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum

from .exceptions import OrderStateError, ValidationError
from .menu import MenuItem


class OrderStatus(Enum):
    """The lifecycle of an order."""

    DRAFT = "Draft"            # being built by the waiter
    CONFIRMED = "Confirmed"    # sent to the kitchen
    IN_PREP = "In Preparation"
    READY = "Ready to Serve"
    SERVED = "Served"
    CANCELLED = "Cancelled"


class OrderItem:
    """A single line on an order: a menu item, a quantity and notes."""

    def __init__(self, menu_item: MenuItem, quantity: int = 1, notes: str = ""):
        if not isinstance(menu_item, MenuItem):
            raise ValidationError("OrderItem requires a MenuItem")
        self._menu_item = menu_item
        self.quantity = quantity      # validated by the property setter below
        self._notes = (notes or "").strip()

    @property
    def menu_item(self) -> MenuItem:
        return self._menu_item

    @property
    def quantity(self) -> int:
        return self._quantity

    @quantity.setter
    def quantity(self, value: int) -> None:
        try:
            value = int(value)
        except (TypeError, ValueError) as exc:
            raise ValidationError("Quantity must be a whole number") from exc
        if value <= 0:
            raise ValidationError("Quantity must be at least 1")
        self._quantity = value

    @property
    def notes(self) -> str:
        return self._notes

    @property
    def subtotal(self) -> Decimal:
        """Line total = unit price x quantity."""
        return self._menu_item.price * self._quantity

    def __repr__(self) -> str:
        return f"OrderItem({self._menu_item.name!r} x{self._quantity})"


class Order:
    """A customer's order for a single table."""

    # Class-level counter gives every order a unique, readable id.
    # Kept as a resettable integer (not itertools.count) so the persistence
    # layer can continue numbering after orders are reloaded from the database.
    _next_id = 1

    @classmethod
    def _allocate_id(cls) -> str:
        value = cls._next_id
        cls._next_id += 1
        return f"ORD-{value:04d}"

    @classmethod
    def set_next_id(cls, value: int) -> None:
        """Persistence hook: ensure new ids are issued above ``value``."""
        cls._next_id = max(cls._next_id, int(value))

    def __init__(self, table_number: int, waiter_id: str):
        self._id = self._allocate_id()
        self._table_number = int(table_number)
        self._waiter_id = str(waiter_id)
        self._items: list[OrderItem] = []
        self._status = OrderStatus.DRAFT
        self._created_at = datetime.now()

    # --- read-only identity -------------------------------------------------
    @property
    def id(self) -> str:
        return self._id

    @property
    def table_number(self) -> int:
        return self._table_number

    @property
    def waiter_id(self) -> str:
        return self._waiter_id

    @property
    def created_at(self) -> datetime:
        return self._created_at

    @property
    def status(self) -> OrderStatus:
        return self._status

    @property
    def items(self) -> tuple[OrderItem, ...]:
        return tuple(self._items)

    @property
    def subtotal(self) -> Decimal:
        """Undiscounted total of every line on the order."""
        return sum((item.subtotal for item in self._items), Decimal("0.00"))

    @property
    def is_editable(self) -> bool:
        """Items may only be changed before the kitchen starts cooking."""
        return self._status in (OrderStatus.DRAFT, OrderStatus.CONFIRMED)

    # --- building the order -------------------------------------------------
    def add_item(self, menu_item: MenuItem, quantity: int = 1, notes: str = "") -> OrderItem:
        if not self.is_editable:
            raise OrderStateError(
                f"Cannot add items to an order that is {self._status.value}"
            )
        line = OrderItem(menu_item, quantity, notes)
        self._items.append(line)
        return line

    def remove_item(self, index: int) -> None:
        if not self.is_editable:
            raise OrderStateError(
                f"Cannot modify an order that is {self._status.value}"
            )
        try:
            self._items.pop(index)
        except IndexError as exc:
            raise ValidationError(f"No order line at position {index}") from exc

    # --- lifecycle ----------------------------------------------------------
    def confirm(self) -> None:
        if self._status is not OrderStatus.DRAFT:
            raise OrderStateError(f"Only draft orders can be confirmed (is {self._status.value})")
        if not self._items:
            raise OrderStateError("Cannot confirm an empty order")
        self._status = OrderStatus.CONFIRMED

    def set_status(self, status: OrderStatus) -> None:
        """Directly set the status.

        Used by kitchen Command objects (and their *undo*) which are
        responsible for enforcing legal transitions themselves.
        """
        if not isinstance(status, OrderStatus):
            raise ValidationError("status must be an OrderStatus")
        self._status = status

    # --- persistence hooks --------------------------------------------------
    @classmethod
    def restore(
        cls,
        order_id: str,
        table_number: int,
        waiter_id: str,
        status: OrderStatus,
        created_at: datetime,
    ) -> "Order":
        """Rebuild an order loaded from the database (does not allocate a new id)."""
        order = cls.__new__(cls)            # bypass __init__ so we keep the stored id
        order._id = order_id
        order._table_number = int(table_number)
        order._waiter_id = str(waiter_id)
        order._items = []
        order._status = status
        order._created_at = created_at
        cls.set_next_id(_id_number(order_id) + 1)
        return order

    def restore_item(self, item: OrderItem) -> None:
        """Append a line when rebuilding from storage (skips the editable check)."""
        self._items.append(item)

    def __repr__(self) -> str:
        return f"Order(id={self._id!r}, table={self._table_number}, status={self._status.value})"


def _id_number(order_id: str) -> int:
    """Extract the numeric part of an id like 'ORD-0007' -> 7 (0 if unparseable)."""
    digits = "".join(ch for ch in order_id if ch.isdigit())
    return int(digits) if digits else 0
