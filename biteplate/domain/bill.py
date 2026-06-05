"""Billing.

A :class:`Bill` is built from an :class:`~biteplate.domain.order.Order` and a
pricing strategy. The individual :class:`BillLineItem` objects are created and
owned by the bill - they have no meaning on their own, which makes this a
textbook **composition** relationship.

The discounted subtotal is delegated to a
:class:`~biteplate.patterns.pricing.PricingStrategy`, so the ``Bill`` class
never needs to change when a new discount scheme is introduced.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from .exceptions import ValidationError
from .order import Order

# Default sales-tax rate. Kept as a constructor default (not hard-coded deep
# inside a method) so it can be configured per restaurant later.
DEFAULT_TAX_RATE = Decimal("0.12")

_CENTS = Decimal("0.01")


def _round(amount: Decimal) -> Decimal:
    return amount.quantize(_CENTS, rounding=ROUND_HALF_UP)


class BillLineItem:
    """One printed line on a bill. Owned exclusively by a :class:`Bill`."""

    def __init__(self, description: str, quantity: int, unit_price: Decimal):
        self._description = description
        self._quantity = quantity
        self._unit_price = unit_price

    @property
    def description(self) -> str:
        return self._description

    @property
    def quantity(self) -> int:
        return self._quantity

    @property
    def unit_price(self) -> Decimal:
        return self._unit_price

    @property
    def line_total(self) -> Decimal:
        return _round(self._unit_price * self._quantity)


class Bill:
    """An itemised bill for a confirmed order."""

    def __init__(self, order: Order, pricing_strategy, tax_rate: Decimal = DEFAULT_TAX_RATE):
        if not order.items:
            raise ValidationError("Cannot bill an order with no items")
        self._order_id = order.id
        self._table_number = order.table_number
        self._tax_rate = Decimal(str(tax_rate))
        # Composition: the bill creates and owns its line items.
        self._lines: list[BillLineItem] = [
            BillLineItem(item.menu_item.name, item.quantity, item.menu_item.price)
            for item in order.items
        ]
        # Strategy decides the discounted subtotal.
        self._strategy_name = pricing_strategy.name
        self._discounted_subtotal = _round(pricing_strategy.calculate_total(order))
        self._tip = Decimal("0.00")

    @property
    def order_id(self) -> str:
        return self._order_id

    @property
    def table_number(self) -> int:
        return self._table_number

    @property
    def lines(self) -> tuple[BillLineItem, ...]:
        return tuple(self._lines)

    @property
    def strategy_name(self) -> str:
        return self._strategy_name

    @property
    def gross_subtotal(self) -> Decimal:
        """Undiscounted total of the printed lines."""
        return _round(sum((line.line_total for line in self._lines), Decimal("0.00")))

    @property
    def discounted_subtotal(self) -> Decimal:
        """Subtotal after the pricing strategy has been applied."""
        return self._discounted_subtotal

    @property
    def discount(self) -> Decimal:
        return _round(self.gross_subtotal - self._discounted_subtotal)

    @property
    def tax(self) -> Decimal:
        return _round(self._discounted_subtotal * self._tax_rate)

    @property
    def tip(self) -> Decimal:
        return self._tip

    def set_tip(self, amount: object) -> None:
        try:
            tip = Decimal(str(amount))
        except (ArithmeticError, ValueError, TypeError) as exc:
            raise ValidationError("Tip must be a number") from exc
        if tip < 0:
            raise ValidationError("Tip cannot be negative")
        self._tip = _round(tip)

    @property
    def total(self) -> Decimal:
        return _round(self._discounted_subtotal + self.tax + self._tip)

    def split(self, guests: int) -> Decimal:
        """Return the per-guest amount when the bill is split evenly."""
        try:
            guests = int(guests)
        except (TypeError, ValueError) as exc:
            raise ValidationError("Number of guests must be a whole number") from exc
        if guests < 1:
            raise ValidationError("Must split between at least one guest")
        return _round(self.total / guests)
