"""Staff roles and their permissions.

``Staff`` is abstract; each concrete role (``Waiter``, ``Chef``, ``Cashier``,
``Manager``) declares the set of permissions it holds. Permission checks are
therefore polymorphic - the calling code asks ``staff.has_permission(...)``
without caring which role it is talking to.

``Chef`` additionally acts as the **Receiver** in the Command pattern: the
kitchen commands tell a chef to ``prepare`` or ``cancel`` an order.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from enum import Enum, auto

from .exceptions import ValidationError
from .order import Order, OrderStatus


class Permission(Enum):
    TAKE_ORDER = auto()
    MODIFY_KITCHEN = auto()
    VIEW_BILL = auto()
    CLOSE_BILL = auto()
    VIEW_REPORTS = auto()
    MANAGE_STAFF = auto()


class Staff(ABC):
    """Abstract base for every member of staff."""

    def __init__(self, staff_id: str, name: str):
        staff_id = (staff_id or "").strip()
        name = (name or "").strip()
        if not staff_id:
            raise ValidationError("Staff id cannot be empty")
        if not name:
            raise ValidationError("Staff name cannot be empty")
        self._staff_id = staff_id
        self._name = name

    @property
    def staff_id(self) -> str:
        return self._staff_id

    @property
    def name(self) -> str:
        return self._name

    @property
    @abstractmethod
    def role(self) -> str:
        """Human-readable role name."""

    @property
    @abstractmethod
    def permissions(self) -> frozenset[Permission]:
        """The set of permissions this role grants."""

    def has_permission(self, permission: Permission) -> bool:
        return permission in self.permissions

    def __repr__(self) -> str:
        return f"{type(self).__name__}(id={self._staff_id!r}, name={self._name!r})"


class Waiter(Staff):
    @property
    def role(self) -> str:
        return "Waiter"

    @property
    def permissions(self) -> frozenset[Permission]:
        return frozenset({Permission.TAKE_ORDER, Permission.VIEW_BILL})


class Chef(Staff):
    """Head chef / kitchen staff - also the Command pattern Receiver."""

    @property
    def role(self) -> str:
        return "Head Chef"

    @property
    def permissions(self) -> frozenset[Permission]:
        return frozenset({Permission.MODIFY_KITCHEN})

    # --- Receiver behaviour for the kitchen Command pattern ----------------
    def prepare(self, order: Order) -> None:
        """Begin preparing an order (called by PrepareOrderCommand)."""
        order.set_status(OrderStatus.IN_PREP)

    def cancel(self, order: Order) -> None:
        """Cancel an order (called by CancelOrderCommand)."""
        order.set_status(OrderStatus.CANCELLED)


class Cashier(Staff):
    @property
    def role(self) -> str:
        return "Cashier"

    @property
    def permissions(self) -> frozenset[Permission]:
        return frozenset({Permission.VIEW_BILL, Permission.CLOSE_BILL})


class Manager(Staff):
    """A manager can do everything."""

    @property
    def role(self) -> str:
        return "Manager"

    @property
    def permissions(self) -> frozenset[Permission]:
        return frozenset(Permission)  # every permission
