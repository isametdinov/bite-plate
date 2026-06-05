"""SQLite-backed repository (the Repository pattern).

The repository is the single gateway between the in-memory domain objects and
the database. It can:

* create the schema and seed the dining tables on first run,
* persist table-status changes, orders, order lines and history records,
* rebuild those objects when the server restarts.

Only stdlib :mod:`sqlite3` is used - no third-party dependency.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Iterable

from ..domain.menu import restore_menu_item
from ..domain.order import Order, OrderItem, OrderStatus
from ..domain.table import Table, TableStatus
from ..patterns.history import OrderRecord

_ISO = "%Y-%m-%dT%H:%M:%S.%f"


def _parse_dt(text: str) -> datetime:
    try:
        return datetime.strptime(text, _ISO)
    except ValueError:
        # tolerate timestamps stored without microseconds
        return datetime.fromisoformat(text)


_SCHEMA = """
CREATE TABLE IF NOT EXISTS tables (
    number  INTEGER PRIMARY KEY,
    seats   INTEGER NOT NULL,
    status  TEXT    NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
    id            TEXT PRIMARY KEY,
    table_number  INTEGER NOT NULL,
    waiter_id     TEXT NOT NULL,
    status        TEXT NOT NULL,
    strategy      TEXT,
    total         TEXT,
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS order_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id    TEXT NOT NULL,
    name        TEXT NOT NULL,
    category    TEXT NOT NULL,
    unit_price  TEXT NOT NULL,
    quantity    INTEGER NOT NULL,
    notes       TEXT,
    FOREIGN KEY (order_id) REFERENCES orders (id)
);
CREATE TABLE IF NOT EXISTS order_history (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id      TEXT NOT NULL,
    table_number  INTEGER NOT NULL,
    staff_id      TEXT NOT NULL,
    items         TEXT NOT NULL,
    total         TEXT NOT NULL,
    timestamp     TEXT NOT NULL
);
"""


class Repository:
    """Read/write gateway to the SQLite database."""

    def __init__(self, db_path: str | Path = "biteplate.db"):
        self._path = str(db_path)
        # check_same_thread=False lets Flask's threaded dev server share it.
        self._conn = sqlite3.connect(self._path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    # --- tables -------------------------------------------------------------
    def seed_tables(self, tables: Iterable[Table]) -> None:
        """Insert the dining tables only if the table list is currently empty."""
        cur = self._conn.execute("SELECT COUNT(*) AS n FROM tables")
        if cur.fetchone()["n"]:
            return
        self._conn.executemany(
            "INSERT INTO tables (number, seats, status) VALUES (?, ?, ?)",
            [(t.number, t.seats, t.status.name) for t in tables],
        )
        self._conn.commit()

    def load_tables(self) -> list[Table]:
        rows = self._conn.execute(
            "SELECT number, seats, status FROM tables ORDER BY number"
        ).fetchall()
        tables: list[Table] = []
        for row in rows:
            table = Table(row["number"], row["seats"])
            table.restore_status(TableStatus[row["status"]])
            tables.append(table)
        return tables

    def save_table(self, table: Table) -> None:
        self._conn.execute(
            "UPDATE tables SET status = ? WHERE number = ?",
            (table.status.name, table.number),
        )
        self._conn.commit()

    # --- orders -------------------------------------------------------------
    def insert_order(self, order: Order, strategy: str | None, total: Decimal | None) -> None:
        self._conn.execute(
            """INSERT INTO orders (id, table_number, waiter_id, status, strategy, total, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                order.id,
                order.table_number,
                order.waiter_id,
                order.status.name,
                strategy,
                str(total) if total is not None else None,
                order.created_at.strftime(_ISO),
            ),
        )
        self._conn.executemany(
            """INSERT INTO order_items (order_id, name, category, unit_price, quantity, notes)
                   VALUES (?, ?, ?, ?, ?, ?)""",
            [
                (
                    order.id,
                    line.menu_item.name,
                    line.menu_item.category.name,
                    str(line.menu_item.price),
                    line.quantity,
                    line.notes,
                )
                for line in order.items
            ],
        )
        self._conn.commit()

    def update_order(self, order: Order, strategy: str | None = None, total: Decimal | None = None) -> None:
        self._conn.execute(
            "UPDATE orders SET status = ?, strategy = COALESCE(?, strategy), total = COALESCE(?, total) WHERE id = ?",
            (
                order.status.name,
                strategy,
                str(total) if total is not None else None,
                order.id,
            ),
        )
        self._conn.commit()

    def order_strategies(self) -> dict[str, str]:
        """Return {order_id: strategy_key} for orders that were priced."""
        rows = self._conn.execute(
            "SELECT id, strategy FROM orders WHERE strategy IS NOT NULL"
        ).fetchall()
        return {row["id"]: row["strategy"] for row in rows}

    def load_orders(self) -> list[Order]:
        order_rows = self._conn.execute(
            "SELECT id, table_number, waiter_id, status, created_at FROM orders ORDER BY id"
        ).fetchall()
        orders: list[Order] = []
        for row in order_rows:
            order = Order.restore(
                order_id=row["id"],
                table_number=row["table_number"],
                waiter_id=row["waiter_id"],
                status=OrderStatus[row["status"]],
                created_at=_parse_dt(row["created_at"]),
            )
            item_rows = self._conn.execute(
                "SELECT name, category, unit_price, quantity, notes FROM order_items WHERE order_id = ?",
                (row["id"],),
            ).fetchall()
            for item in item_rows:
                menu_item = restore_menu_item(item["name"], item["unit_price"], item["category"])
                order.restore_item(OrderItem(menu_item, item["quantity"], item["notes"] or ""))
            orders.append(order)
        return orders

    # --- history ------------------------------------------------------------
    def insert_history(self, record: OrderRecord) -> None:
        self._conn.execute(
            """INSERT INTO order_history (order_id, table_number, staff_id, items, total, timestamp)
                   VALUES (?, ?, ?, ?, ?, ?)""",
            (
                record.order_id,
                record.table_number,
                record.staff_id,
                "|".join(record.items),
                str(record.total),
                record.timestamp.strftime(_ISO),
            ),
        )
        self._conn.commit()

    def load_history(self) -> list[OrderRecord]:
        rows = self._conn.execute(
            "SELECT order_id, table_number, staff_id, items, total, timestamp FROM order_history ORDER BY id"
        ).fetchall()
        return [
            OrderRecord(
                order_id=row["order_id"],
                table_number=row["table_number"],
                staff_id=row["staff_id"],
                items=tuple(row["items"].split("|")) if row["items"] else (),
                total=Decimal(row["total"]),
                timestamp=_parse_dt(row["timestamp"]),
            )
            for row in rows
        ]
