"""HTTP routes for the BitePlate POS.

Each view does three things: read the request, call the service/domain layer
inside a try/except (so any :class:`BitePlateError` becomes a friendly flash
message rather than a 500), then write the change through to SQLite.
"""

from __future__ import annotations

from decimal import Decimal

from flask import Flask, flash, redirect, render_template, request, url_for

from ..domain.exceptions import BitePlateError
from ..domain.order import OrderStatus
from ..domain.table import TableStatus
from .state import STRATEGIES, AppState


def register_routes(app: Flask, state: AppState) -> None:

    # ------------------------------------------------------------------ helpers
    def draft_for_table(number: int):
        """Return the open draft order for a table, or None."""
        for order in state.service.orders:
            if order.table_number == number and order.status is OrderStatus.DRAFT:
                return order
        return None

    # ------------------------------------------------------------------ dashboard
    @app.route("/")
    def dashboard():
        return render_template(
            "dashboard.html",
            tables=state.sorted_tables(),
            kitchen=state.service.kitchen,
            waiter=state.current_waiter,
            staff=state.staff.values(),
            strategies=STRATEGIES,
            current_strategy=state.current_strategy_key,
            history=state.history,
            TableStatus=TableStatus,
        )

    @app.post("/settings")
    def settings():
        waiter_id = request.form.get("waiter_id", "")
        strategy = request.form.get("strategy", "")
        if waiter_id in state.staff:
            state.current_waiter_id = waiter_id
        if strategy in STRATEGIES:
            state.current_strategy_key = strategy
        return redirect(request.referrer or url_for("dashboard"))

    # ------------------------------------------------------------------ tables
    @app.post("/tables/<int:number>/seat")
    def seat_table(number: int):
        table = state.tables.get(number)
        try:
            if table is None:
                raise BitePlateError(f"No table {number}")
            table.seat()
            state.repo.save_table(table)
            flash(f"Guests seated at table {number}.", "success")
        except BitePlateError as exc:
            flash(str(exc), "error")
        return redirect(url_for("dashboard"))

    @app.post("/tables/<int:number>/reserve")
    def reserve_table(number: int):
        table = state.tables.get(number)
        try:
            if table is None:
                raise BitePlateError(f"No table {number}")
            table.reserve()
            state.repo.save_table(table)
            flash(f"Table {number} reserved.", "success")
        except BitePlateError as exc:
            flash(str(exc), "error")
        return redirect(url_for("dashboard"))

    @app.post("/tables/<int:number>/clear")
    def clear_table(number: int):
        table = state.tables.get(number)
        try:
            if table is None:
                raise BitePlateError(f"No table {number}")
            # Move through Awaiting Bill -> Cleared -> Free if needed.
            if table.status is TableStatus.OCCUPIED:
                table.request_bill()
            if table.status is TableStatus.AWAITING_BILL:
                table.clear()
            if table.status is TableStatus.CLEARED:
                table.reset()
            state.repo.save_table(table)
            flash(f"Table {number} cleared and free.", "success")
        except BitePlateError as exc:
            flash(str(exc), "error")
        return redirect(url_for("dashboard"))

    # ------------------------------------------------------------------ ordering
    @app.get("/tables/<int:number>/order")
    def order_screen(number: int):
        table = state.tables.get(number)
        if table is None:
            flash(f"No table {number}", "error")
            return redirect(url_for("dashboard"))
        try:
            order = draft_for_table(number) or state.service.start_order(
                table, state.current_waiter
            )
        except BitePlateError as exc:
            flash(str(exc), "error")
            return redirect(url_for("dashboard"))
        return render_template(
            "order.html",
            table=table,
            order=order,
            menu=state.menu_by_id,
            waiter=state.current_waiter,
            strategies=STRATEGIES,
            current_strategy=state.current_strategy_key,
            preview_total=state.build_strategy().calculate_total(order),
        )

    @app.post("/orders/<order_id>/add")
    def add_item(order_id: str):
        try:
            order = state.service.get_order(order_id)
            item = state.menu_item(request.form.get("menu_id", ""))
            if item is None:
                raise BitePlateError("Please pick a menu item")
            quantity = request.form.get("quantity", "1")
            state.service.add_item(order, item, quantity)
            flash(f"Added {item.name}.", "success")
        except BitePlateError as exc:
            flash(str(exc), "error")
        return redirect(url_for("order_screen", number=_table_of(order_id)))

    @app.post("/orders/<order_id>/remove")
    def remove_item(order_id: str):
        try:
            order = state.service.get_order(order_id)
            index = int(request.form.get("index", "-1"))
            order.remove_item(index)
            flash("Item removed.", "success")
        except (BitePlateError, ValueError) as exc:
            flash(str(exc), "error")
        return redirect(url_for("order_screen", number=_table_of(order_id)))

    @app.post("/orders/<order_id>/confirm")
    def confirm_order(order_id: str):
        try:
            order = state.service.get_order(order_id)
            strategy = state.build_strategy()
            total = state.service.confirm_order(order, state.chef, strategy)
            # Remember the strategy this order was charged with, then write
            # everything through to the database.
            state.order_strategy[order.id] = state.current_strategy_key
            state.repo.insert_order(order, state.current_strategy_key, total)
            state.repo.insert_history(state.history.records[-1])
            flash(
                f"{order.id} confirmed: {strategy.name} -> ${total:.2f}. Sent to kitchen.",
                "success",
            )
        except BitePlateError as exc:
            flash(str(exc), "error")
            return redirect(url_for("order_screen", number=_table_of(order_id)))
        return redirect(url_for("kitchen"))

    @app.post("/orders/<order_id>/cancel")
    def cancel_order(order_id: str):
        try:
            order = state.service.get_order(order_id)
            state.service.cancel_order(order, state.chef)
            state.repo.update_order(order)
            flash(f"{order.id} cancelled.", "success")
        except BitePlateError as exc:
            flash(str(exc), "error")
        return redirect(url_for("kitchen"))

    # ------------------------------------------------------------------ kitchen
    @app.get("/kitchen")
    def kitchen():
        return render_template(
            "kitchen.html",
            kitchen=state.service.kitchen,
            orders=state.service.orders,
            OrderStatus=OrderStatus,
        )

    @app.post("/kitchen/undo")
    def kitchen_undo():
        try:
            description = state.service.undo_last_kitchen_action()
            # Persist the new status of every active order after the undo.
            for order in state.service.orders:
                state.repo.update_order(order)
            flash(f"Undone: {description}", "success")
        except BitePlateError as exc:
            flash(str(exc), "error")
        return redirect(url_for("kitchen"))

    # ------------------------------------------------------------------ billing
    @app.route("/orders/<order_id>/bill", methods=["GET", "POST"])
    def bill(order_id: str):
        try:
            order = state.service.get_order(order_id)
            # Bill with the strategy the order was confirmed with (not the
            # currently selected one), so it matches the audit log.
            key = state.order_strategy.get(order_id, state.current_strategy_key)
            strategy = STRATEGIES.get(key, STRATEGIES[state.current_strategy_key])()
            the_bill = state.service.generate_bill(order, strategy)
        except BitePlateError as exc:
            flash(str(exc), "error")
            return redirect(url_for("dashboard"))

        split = 1
        if request.method == "POST":
            try:
                if request.form.get("tip"):
                    the_bill.set_tip(request.form.get("tip"))
                split = int(request.form.get("split", "1"))
            except (BitePlateError, ValueError) as exc:
                flash(str(exc), "error")
                split = 1

        return render_template(
            "bill.html",
            bill=the_bill,
            order=order,
            split=split,
            per_guest=the_bill.split(split) if split > 1 else None,
        )

    # ------------------------------------------------------------------ history
    @app.get("/history")
    def history():
        return render_template(
            "history.html",
            records=list(state.history),
            most_frequent=state.history.most_frequent_item(),
            revenue=state.history.total_revenue(),
        )

    # ------------------------------------------------------------------ utility
    def _table_of(order_id: str) -> int:
        try:
            return state.service.get_order(order_id).table_number
        except BitePlateError:
            return 0
