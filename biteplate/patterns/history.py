"""Singleton pattern - the global order history log.

Every confirmed order is appended here for audit and analytics. The class
guarantees a single shared instance via ``__new__`` so that every subsystem
(billing, reporting, the kitchen) sees the same log.

The log is also **iterable** (``__iter__``), giving the reporting code a
uniform way to traverse records regardless of how they are stored - a small
example of the Iterator pattern working alongside the Singleton.

NB (discussed further in EVALUATION.md): this ``__new__`` Singleton is not
thread-safe and makes unit tests harder because state leaks between them;
``reset()`` is provided so tests can start from a clean log.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Iterator

from ..domain.order import Order


@dataclass(frozen=True)
class OrderRecord:
    """An immutable snapshot of an order at the moment it was logged."""

    order_id: str
    table_number: int
    staff_id: str
    items: tuple[str, ...]
    total: Decimal
    timestamp: datetime = field(default_factory=datetime.now)


class OrderHistoryLog:
    """A process-wide, append-only log of every confirmed order."""

    _instance: "OrderHistoryLog | None" = None

    def __new__(cls) -> "OrderHistoryLog":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._records = []
        return cls._instance

    # --- writing ------------------------------------------------------------
    def record(self, order: Order, total: Decimal) -> OrderRecord:
        """Append a snapshot of ``order`` to the log and return it."""
        entry = OrderRecord(
            order_id=order.id,
            table_number=order.table_number,
            staff_id=order.waiter_id,
            items=tuple(item.menu_item.name for item in order.items),
            total=Decimal(str(total)).quantize(Decimal("0.01")),
        )
        self._records.append(entry)
        return entry

    # --- Iterator support ---------------------------------------------------
    def __iter__(self) -> Iterator[OrderRecord]:
        return iter(self._records)

    def __len__(self) -> int:
        return len(self._records)

    @property
    def records(self) -> tuple[OrderRecord, ...]:
        return tuple(self._records)

    # --- queries the manager needs -----------------------------------------
    def in_date_range(self, start: datetime, end: datetime) -> list[OrderRecord]:
        return [r for r in self._records if start <= r.timestamp <= end]

    def for_table(self, table_number: int) -> list[OrderRecord]:
        return [r for r in self._records if r.table_number == table_number]

    def most_frequent_item(self) -> str | None:
        counter: Counter[str] = Counter()
        for record in self._records:
            counter.update(record.items)
        if not counter:
            return None
        return counter.most_common(1)[0][0]

    def total_revenue(self) -> Decimal:
        return sum((r.total for r in self._records), Decimal("0.00"))

    def load_records(self, records: "list[OrderRecord]") -> None:
        """Persistence hook: pre-populate the log from stored rows."""
        self._records.extend(records)

    # --- test / demo helper -------------------------------------------------
    @classmethod
    def reset(cls) -> None:
        """Drop the singleton so a fresh log can be created (tests/demo only)."""
        cls._instance = None
