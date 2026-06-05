"""Strategy pattern - pricing and discount engine.

The ``Bill`` needs a total, but *how* that total is calculated changes with
the promotion in force (happy hour, loyalty card, ...). Instead of branching
on a flag inside the billing code, each rule lives in its own interchangeable
strategy object that implements :class:`PricingStrategy`. New promotions are
added by writing a new class - existing code is left untouched (Open/Closed).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal

from ..domain.menu import Category
from ..domain.order import Order


class PricingStrategy(ABC):
    """Interface every pricing rule must implement."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Display name shown on the bill (e.g. "Happy Hour")."""

    @abstractmethod
    def calculate_total(self, order: Order) -> Decimal:
        """Return the order subtotal after this strategy is applied."""


class StandardPricing(PricingStrategy):
    """No discount - the full menu price."""

    @property
    def name(self) -> str:
        return "Standard"

    def calculate_total(self, order: Order) -> Decimal:
        return order.subtotal


class HappyHourPricing(PricingStrategy):
    """20% off the whole order during happy hour."""

    DISCOUNT = Decimal("0.20")

    @property
    def name(self) -> str:
        return "Happy Hour (-20%)"

    def calculate_total(self, order: Order) -> Decimal:
        return order.subtotal * (Decimal("1") - self.DISCOUNT)


class LoyaltyCardPricing(PricingStrategy):
    """10% off, and the customer's cheapest drink is free."""

    DISCOUNT = Decimal("0.10")

    @property
    def name(self) -> str:
        return "Loyalty Card (-10% + free drink)"

    def calculate_total(self, order: Order) -> Decimal:
        discounted = order.subtotal * (Decimal("1") - self.DISCOUNT)
        # Find the cheapest beverage line and knock one unit off.
        drink_prices = [
            item.menu_item.price
            for item in order.items
            if item.menu_item.category is Category.BEVERAGE
        ]
        if drink_prices:
            discounted -= min(drink_prices)
        return max(discounted, Decimal("0.00"))
