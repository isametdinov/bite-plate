"""OrderService - the coordinator the UI talks to.

This is where the three required patterns come together in one coherent flow,
exactly as the brief asks:

    1. A waiter builds an order and confirms it.
    2. *Strategy* prices the order (standard / happy hour / loyalty).
    3. *Command* sends a PrepareOrderCommand to the KitchenQueue (Invoker),
       which the Chef (Receiver) acts on - and which can be undone.
    4. *Singleton* appends the confirmed order to the one OrderHistoryLog.

Keeping this logic in a service (rather than in the Flask views) means the
web layer stays thin and the same flow can be unit-tested or driven from a
console.
"""

from __future__ import annotations

from decimal import Decimal

from ..domain.bill import Bill
from ..domain.exceptions import PermissionDenied, ValidationError
from ..domain.menu import MenuItem
from ..domain.order import Order
from ..domain.staff import Chef, Permission, Staff
from ..domain.table import Table
from ..patterns.commands import CancelOrderCommand, KitchenQueue, PrepareOrderCommand
from ..patterns.history import OrderHistoryLog
from ..patterns.pricing import PricingStrategy, StandardPricing


class OrderService:
    """Coordinates ordering, the kitchen queue and the history log."""

    def __init__(
        self,
        kitchen_queue: KitchenQueue | None = None,
        history: OrderHistoryLog | None = None,
    ):
        self._orders: dict[str, Order] = {}
        self._kitchen = kitchen_queue or KitchenQueue()
        self._history = history or OrderHistoryLog()

    # --- exposed collaborators ---------------------------------------------
    @property
    def kitchen(self) -> KitchenQueue:
        return self._kitchen

    @property
    def history(self) -> OrderHistoryLog:
        return self._history

    @property
    def orders(self) -> tuple[Order, ...]:
        return tuple(self._orders.values())

    def get_order(self, order_id: str) -> Order:
        try:
            return self._orders[order_id]
        except KeyError as exc:
            raise ValidationError(f"No order with id {order_id!r}") from exc

    def restore_order(self, order: Order) -> None:
        """Register an order rebuilt from storage (used on startup)."""
        self._orders[order.id] = order

    # --- taking an order ----------------------------------------------------
    def start_order(self, table: Table, waiter: Staff) -> Order:
        """Open a new draft order for a seated table."""
        if not waiter.has_permission(Permission.TAKE_ORDER):
            raise PermissionDenied(f"{waiter.role} cannot take orders")
        order = Order(table.number, waiter.staff_id)
        self._orders[order.id] = order
        return order

    def add_item(self, order: Order, item: MenuItem, quantity: int = 1, notes: str = "") -> None:
        order.add_item(item, quantity, notes)

    # --- the combined Strategy + Command + Singleton flow ------------------
    def confirm_order(
        self,
        order: Order,
        chef: Chef,
        pricing_strategy: PricingStrategy | None = None,
    ) -> Decimal:
        """Confirm an order: price it, send it to the kitchen, log it.

        Returns the priced total so the caller can show it immediately.
        """
        strategy = pricing_strategy or StandardPricing()

        # (Strategy) work out what the customer pays.
        total = strategy.calculate_total(order)

        # Move the order out of draft.
        order.confirm()

        # (Command) hand the work to the kitchen queue / chef.
        self._kitchen.submit(PrepareOrderCommand(self._kitchen, chef, order))

        # (Singleton) record it in the one global history log.
        self._history.record(order, total)

        return total

    def cancel_order(self, order: Order, chef: Chef) -> None:
        """Cancel an order through the kitchen queue (also undoable)."""
        self._kitchen.submit(CancelOrderCommand(self._kitchen, chef, order))

    def undo_last_kitchen_action(self) -> str:
        """Undo the most recent kitchen command; returns its description."""
        command = self._kitchen.undo_last()
        return command.description

    # --- billing ------------------------------------------------------------
    def generate_bill(
        self,
        order: Order,
        pricing_strategy: PricingStrategy | None = None,
    ) -> Bill:
        return Bill(order, pricing_strategy or StandardPricing())
