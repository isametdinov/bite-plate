"""Restaurant tables and their lifecycle.

The brief asks for a table to move through:
``Free -> Reserved -> Occupied -> Awaiting Bill -> Cleared``.

Rather than allow any status to be set at will, :class:`Table` keeps a map
of *legal* transitions and rejects illegal ones. This is a lightweight,
data-driven take on the State pattern and keeps the rules in one place.
"""

from __future__ import annotations

from enum import Enum

from .exceptions import InvalidTableTransition, ValidationError


class TableStatus(Enum):
    FREE = "Free"
    RESERVED = "Reserved"
    OCCUPIED = "Occupied"
    AWAITING_BILL = "Awaiting Bill"
    CLEARED = "Cleared"


# Which statuses may follow a given status.
_ALLOWED: dict[TableStatus, set[TableStatus]] = {
    TableStatus.FREE: {TableStatus.RESERVED, TableStatus.OCCUPIED},
    TableStatus.RESERVED: {TableStatus.OCCUPIED, TableStatus.FREE},
    TableStatus.OCCUPIED: {TableStatus.AWAITING_BILL},
    TableStatus.AWAITING_BILL: {TableStatus.CLEARED},
    TableStatus.CLEARED: {TableStatus.FREE},
}


class Table:
    """A single dining table."""

    def __init__(self, number: int, seats: int):
        try:
            number = int(number)
            seats = int(seats)
        except (TypeError, ValueError) as exc:
            raise ValidationError("Table number and seats must be whole numbers") from exc
        if number <= 0:
            raise ValidationError("Table number must be positive")
        if seats <= 0:
            raise ValidationError("A table must have at least one seat")
        self._number = number
        self._seats = seats
        self._status = TableStatus.FREE

    @property
    def number(self) -> int:
        return self._number

    @property
    def seats(self) -> int:
        return self._seats

    @property
    def status(self) -> TableStatus:
        return self._status

    @property
    def is_free(self) -> bool:
        return self._status is TableStatus.FREE

    def transition_to(self, new_status: TableStatus) -> None:
        """Move to ``new_status`` if the transition is legal, else raise."""
        if not isinstance(new_status, TableStatus):
            raise ValidationError("new_status must be a TableStatus")
        if new_status not in _ALLOWED[self._status]:
            raise InvalidTableTransition(
                f"Table {self._number} cannot go from {self._status.value} to {new_status.value}"
            )
        self._status = new_status

    # Convenience helpers that read naturally at the call site.
    def reserve(self) -> None:
        self.transition_to(TableStatus.RESERVED)

    def seat(self) -> None:
        self.transition_to(TableStatus.OCCUPIED)

    def request_bill(self) -> None:
        self.transition_to(TableStatus.AWAITING_BILL)

    def clear(self) -> None:
        self.transition_to(TableStatus.CLEARED)

    def reset(self) -> None:
        """Return a cleared table to service."""
        self.transition_to(TableStatus.FREE)

    def restore_status(self, status: TableStatus) -> None:
        """Persistence hook: set status directly when loading from storage."""
        if not isinstance(status, TableStatus):
            raise ValidationError("status must be a TableStatus")
        self._status = status

    def __repr__(self) -> str:
        return f"Table(number={self._number}, seats={self._seats}, status={self._status.value})"
