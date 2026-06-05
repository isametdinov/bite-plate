"""Command pattern - the kitchen action queue.

Each kitchen action is wrapped as an object implementing :class:`Command`
(``execute`` / ``undo``). The :class:`KitchenQueue` is the **Invoker**: it
runs commands and keeps a history so the last action can be undone. The
:class:`~biteplate.domain.staff.Chef` is the **Receiver** that actually does
the work.

Participant mapping (for the UML annotations in Task 2b):
    Command          -> Command (abstract)
    ConcreteCommand  -> PrepareOrderCommand, CancelOrderCommand
    Invoker          -> KitchenQueue
    Receiver         -> Chef
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..domain.exceptions import KitchenQueueError
from ..domain.order import Order, OrderStatus
from ..domain.staff import Chef


class Command(ABC):
    """A reversible kitchen action."""

    @abstractmethod
    def execute(self) -> None:
        ...

    @abstractmethod
    def undo(self) -> None:
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        """Short label shown in the kitchen-queue history."""


class PrepareOrderCommand(Command):
    """Tell the chef to start preparing an order, and add it to the board."""

    def __init__(self, kitchen_queue: "KitchenQueue", chef: Chef, order: Order):
        self._queue = kitchen_queue
        self._chef = chef
        self._order = order
        self._previous_status: OrderStatus | None = None

    def execute(self) -> None:
        self._previous_status = self._order.status
        self._chef.prepare(self._order)             # Receiver does the work
        self._queue.add_to_board(self._order)

    def undo(self) -> None:
        self._queue.remove_from_board(self._order)
        if self._previous_status is not None:
            self._order.set_status(self._previous_status)

    @property
    def description(self) -> str:
        return f"Prepare {self._order.id} (table {self._order.table_number})"


class CancelOrderCommand(Command):
    """Cancel an order and remove it from the kitchen board."""

    def __init__(self, kitchen_queue: "KitchenQueue", chef: Chef, order: Order):
        self._queue = kitchen_queue
        self._chef = chef
        self._order = order
        self._previous_status: OrderStatus | None = None
        self._was_on_board = False

    def execute(self) -> None:
        self._previous_status = self._order.status
        self._was_on_board = self._order in self._queue.board
        self._chef.cancel(self._order)              # Receiver does the work
        self._queue.remove_from_board(self._order)

    def undo(self) -> None:
        if self._previous_status is not None:
            self._order.set_status(self._previous_status)
        if self._was_on_board:
            self._queue.add_to_board(self._order)

    @property
    def description(self) -> str:
        return f"Cancel {self._order.id} (table {self._order.table_number})"


class KitchenQueue:
    """Invoker. Runs commands and supports undo of the most recent one.

    Also keeps a "board" of orders currently in the kitchen so the UI can
    show the queue the chefs are working through.
    """

    def __init__(self) -> None:
        self._board: list[Order] = []
        self._history: list[Command] = []

    # --- invoker API --------------------------------------------------------
    def submit(self, command: Command) -> Command:
        """Execute a command and remember it for a possible undo."""
        command.execute()
        self._history.append(command)
        return command

    def undo_last(self) -> Command:
        """Undo the most recently executed command."""
        if not self._history:
            raise KitchenQueueError("There is nothing to undo")
        command = self._history.pop()
        command.undo()
        return command

    @property
    def can_undo(self) -> bool:
        return bool(self._history)

    @property
    def last_action(self) -> str | None:
        return self._history[-1].description if self._history else None

    # --- board management (used by the commands) ---------------------------
    def add_to_board(self, order: Order) -> None:
        if order not in self._board:
            self._board.append(order)

    def remove_from_board(self, order: Order) -> None:
        if order in self._board:
            self._board.remove(order)

    @property
    def board(self) -> tuple[Order, ...]:
        """Orders currently being worked on in the kitchen."""
        return tuple(self._board)

    @property
    def history(self) -> tuple[Command, ...]:
        return tuple(self._history)
