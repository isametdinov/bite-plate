"""AppState - the in-memory working set, mirrored to SQLite.

This object is created once when the server starts. It holds the live domain
objects (tables, the order service, the kitchen queue and the singleton
history log) and is the source of truth while the server runs. Every change is
written through to the database via the :class:`Repository`, so nothing is lost
on restart.
"""

from __future__ import annotations

from ..domain.order import OrderStatus
from ..domain.staff import Chef
from ..patterns.history import OrderHistoryLog
from ..patterns.pricing import (
    HappyHourPricing,
    LoyaltyCardPricing,
    PricingStrategy,
    StandardPricing,
)
from ..persistence.repository import Repository
from ..sample_data import build_menu, build_staff, build_tables
from ..services.order_service import OrderService

# Pricing strategies the user can switch between at runtime (Strategy pattern).
STRATEGIES: dict[str, type[PricingStrategy]] = {
    "standard": StandardPricing,
    "happy": HappyHourPricing,
    "loyalty": LoyaltyCardPricing,
}


class AppState:
    def __init__(self, db_path: str = "biteplate.db"):
        self.repo = Repository(db_path)

        # --- static configuration kept in memory --------------------------
        self.menu = build_menu()
        self.menu_by_id = {str(i): item for i, item in enumerate(self.menu)}
        self.staff = {member.staff_id: member for member in build_staff()}
        self.chef: Chef = next(m for m in self.staff.values() if isinstance(m, Chef))

        # --- current UI selections ----------------------------------------
        self.current_waiter_id = next(
            m.staff_id for m in self.staff.values() if m.role == "Waiter"
        )
        self.current_strategy_key = "standard"

        # --- tables: seed once, then load ---------------------------------
        self.repo.seed_tables(build_tables())
        self.tables = {t.number: t for t in self.repo.load_tables()}

        # --- history log (Singleton): start clean, then load from DB ------
        OrderHistoryLog.reset()
        self.history = OrderHistoryLog()
        self.history.load_records(self.repo.load_history())

        # --- order service: restore any orders from DB --------------------
        self.service = OrderService(history=self.history)
        for order in self.repo.load_orders():
            self.service.restore_order(order)
            if order.status is OrderStatus.IN_PREP:
                self.service.kitchen.add_to_board(order)

        # Remember which pricing strategy each order was confirmed with, so the
        # bill always matches what was charged (and logged), not whatever is
        # currently selected in the UI.
        self.order_strategy: dict[str, str] = self.repo.order_strategies()

    # --- convenience accessors -------------------------------------------
    @property
    def current_waiter(self):
        return self.staff[self.current_waiter_id]

    def build_strategy(self) -> PricingStrategy:
        """Instantiate the currently selected pricing strategy."""
        return STRATEGIES[self.current_strategy_key]()

    def menu_item(self, menu_id: str):
        return self.menu_by_id.get(menu_id)

    def sorted_tables(self):
        return [self.tables[n] for n in sorted(self.tables)]
