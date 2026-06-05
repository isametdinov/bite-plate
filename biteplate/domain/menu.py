"""Menu items and combo meals.

Design notes
------------
* ``MenuItem`` is an **abstract base class** (abstraction). It defines the
  contract every sellable item must honour - a name, a price, a category
  and the kitchen station that prepares it.
* ``Starter``, ``MainCourse``, ``Dessert`` and ``Beverage`` are concrete
  subclasses (inheritance) that each answer ``category`` and ``prep_station``
  differently (polymorphism).
* ``ComboMeal`` is a lightweight **Composite**: it *is a* ``MenuItem`` but is
  also *composed of* other ``MenuItem`` objects, so combos and individual
  dishes can be priced and displayed through the very same interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal
from enum import Enum
from typing import Iterable

from .exceptions import ValidationError


class Category(Enum):
    """High-level grouping used for menus and reporting."""

    STARTER = "Starter"
    MAIN = "Main Course"
    DESSERT = "Dessert"
    BEVERAGE = "Beverage"
    COMBO = "Combo"


class Station(Enum):
    """Kitchen station responsible for preparing an item."""

    HOT = "Hot"
    COLD = "Cold"
    DESSERT = "Dessert"
    BAR = "Bar"
    MULTI = "Multi"


def _to_money(value: object, field: str) -> Decimal:
    """Coerce a user-supplied value to a non-negative 2dp :class:`Decimal`.

    Money is handled with :class:`~decimal.Decimal` (never ``float``) so tax
    and discount maths stay exact - a correctness requirement for billing.
    """
    try:
        amount = Decimal(str(value))
    except (ArithmeticError, ValueError, TypeError) as exc:
        raise ValidationError(f"{field} must be a number, got {value!r}") from exc
    if amount.is_nan() or amount < 0:
        raise ValidationError(f"{field} must be zero or positive, got {amount}")
    return amount.quantize(Decimal("0.01"))


class MenuItem(ABC):
    """Abstract contract shared by every sellable item on the menu."""

    def __init__(self, name: str, price: object, allergens: Iterable[str] | None = None):
        name = (name or "").strip()
        if not name:
            raise ValidationError("Menu item name cannot be empty")
        self._name = name
        self._price = _to_money(price, "price")
        # Stored as a private set so callers cannot mutate it from outside
        # (encapsulation); exposed read-only via the ``allergens`` property.
        self._allergens: set[str] = {a.strip().lower() for a in (allergens or []) if a.strip()}

    @property
    def name(self) -> str:
        return self._name

    @property
    def price(self) -> Decimal:
        """Unit price of the item."""
        return self._price

    @property
    def allergens(self) -> frozenset[str]:
        """Read-only view of allergen tags (e.g. ``{"nuts", "gluten"}``)."""
        return frozenset(self._allergens)

    @property
    @abstractmethod
    def category(self) -> Category:
        """The menu category this item belongs to."""

    @property
    @abstractmethod
    def station(self) -> Station:
        """The kitchen station that prepares this item."""

    def describe(self) -> str:
        """Human-readable one-line description (used by the UI and kitchen)."""
        return f"{self._name} ({self.category.value}) - ${self._price:.2f}"

    def __repr__(self) -> str:  # helpful in logs and the console
        return f"{type(self).__name__}(name={self._name!r}, price={self._price})"


class Starter(MenuItem):
    @property
    def category(self) -> Category:
        return Category.STARTER

    @property
    def station(self) -> Station:
        return Station.COLD


class MainCourse(MenuItem):
    @property
    def category(self) -> Category:
        return Category.MAIN

    @property
    def station(self) -> Station:
        return Station.HOT


class Dessert(MenuItem):
    @property
    def category(self) -> Category:
        return Category.DESSERT

    @property
    def station(self) -> Station:
        return Station.DESSERT


class Beverage(MenuItem):
    @property
    def category(self) -> Category:
        return Category.BEVERAGE

    @property
    def station(self) -> Station:
        return Station.BAR


class ComboMeal(MenuItem):
    """A set meal made of several :class:`MenuItem` objects (Composite).

    The combo can carry its own headline ``price`` (e.g. a discounted deal);
    if none is given it falls back to the sum of its parts. Because it
    subclasses :class:`MenuItem`, the rest of the system treats a combo
    exactly like a single dish.
    """

    def __init__(self, name: str, items: Iterable[MenuItem], price: object | None = None):
        parts = list(items)
        if not parts:
            raise ValidationError("A combo meal must contain at least one item")
        self._items = parts
        headline = price if price is not None else sum((p.price for p in parts), Decimal("0"))
        # Combine the allergens of every child item so warnings still surface.
        combined = {a for part in parts for a in part.allergens}
        super().__init__(name, headline, allergens=combined)

    @property
    def category(self) -> Category:
        return Category.COMBO

    @property
    def station(self) -> Station:
        return Station.MULTI

    @property
    def items(self) -> tuple[MenuItem, ...]:
        """The child items that make up the combo (read-only)."""
        return tuple(self._items)

    def describe(self) -> str:
        parts = ", ".join(p.name for p in self._items)
        return f"{self._name} [combo: {parts}] - ${self._price:.2f}"


class RestoredMenuItem(MenuItem):
    """A menu item rebuilt from storage with an explicit category and station.

    Used only by the persistence layer when reconstructing past order lines,
    where only the stored name/price/category are available (not the original
    subclass). It still honours the :class:`MenuItem` contract.
    """

    def __init__(
        self,
        name: str,
        price: object,
        category: Category,
        station: Station = Station.HOT,
        allergens: Iterable[str] | None = None,
    ):
        self._category_value = category
        self._station_value = station
        super().__init__(name, price, allergens)

    @property
    def category(self) -> Category:
        return self._category_value

    @property
    def station(self) -> Station:
        return self._station_value


def restore_menu_item(name: str, price: object, category_name: str) -> MenuItem:
    """Rebuild a menu item from stored fields (``category_name`` is ``Category.name``)."""
    try:
        category = Category[category_name]
    except KeyError:
        category = Category.MAIN
    return RestoredMenuItem(name, price, category)
