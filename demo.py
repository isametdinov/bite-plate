"""End-to-end smoke test / demonstration of the BitePlate domain.

Run from the ``code`` folder:  python demo.py

It exercises the full flow without any UI so we can confirm the model and the
three patterns work together before wiring up Flask.
"""

from biteplate.patterns.history import OrderHistoryLog
from biteplate.patterns.pricing import HappyHourPricing, LoyaltyCardPricing
from biteplate.sample_data import build_menu, build_staff, build_tables
from biteplate.services.order_service import OrderService


def main() -> None:
    OrderHistoryLog.reset()  # start from a clean log for a repeatable demo

    menu = {item.name: item for item in build_menu()}
    waiter, chef, _cashier, _manager = build_staff()
    tables = build_tables()
    service = OrderService()

    # 1. Seat a customer ----------------------------------------------------
    table = tables[1]            # table 2
    table.seat()
    print(f"Seated guests at table {table.number} -> {table.status.value}")

    # 2. Take an order ------------------------------------------------------
    order = service.start_order(table, waiter)
    service.add_item(order, menu["BitePlate Burger"], quantity=2)
    service.add_item(order, menu["Soft Drink"], quantity=2)
    service.add_item(order, menu["New York Cheesecake"])
    print(f"\n{order.id} for table {order.table_number}, taken by {waiter.name}:")
    for line in order.items:
        print(f"  - {line.quantity} x {line.menu_item.name}  (${line.subtotal:.2f})")
    print(f"  Raw subtotal: ${order.subtotal:.2f}")

    # 3. Confirm: Strategy + Command + Singleton in one call ----------------
    total = service.confirm_order(order, chef, HappyHourPricing())
    print(f"\nConfirmed with Happy Hour pricing -> charge ${total:.2f}")
    print(f"Order status is now: {order.status.value}")

    # 4. View the kitchen queue --------------------------------------------
    print("\nKitchen board:")
    for o in service.kitchen.board:
        print(f"  - {o.id} (table {o.table_number}) [{o.status.value}]")
    print(f"Last kitchen action: {service.kitchen.last_action}")

    # 5. Undo the last kitchen action (Command undo) -----------------------
    undone = service.undo_last_kitchen_action()
    print(f"\nUndid: {undone}")
    print(f"Order status reverted to: {order.status.value}")
    print(f"Kitchen board now has {len(service.kitchen.board)} order(s)")

    # Re-send it to the kitchen so we can bill it.
    from biteplate.patterns.commands import PrepareOrderCommand
    service.kitchen.submit(PrepareOrderCommand(service.kitchen, chef, order))

    # 6. Generate a bill ----------------------------------------------------
    bill = service.generate_bill(order, HappyHourPricing())
    print(f"\n--- BILL {bill.order_id} (table {bill.table_number}) ---")
    for line in bill.lines:
        print(f"  {line.quantity} x {line.description:<22} ${line.line_total:.2f}")
    print(f"  Gross subtotal : ${bill.gross_subtotal:.2f}")
    print(f"  Discount ({bill.strategy_name}): -${bill.discount:.2f}")
    print(f"  Tax            : ${bill.tax:.2f}")
    bill.set_tip("5.00")
    print(f"  Tip            : ${bill.tip:.2f}")
    print(f"  TOTAL          : ${bill.total:.2f}")
    print(f"  Split 2 ways   : ${bill.split(2):.2f} each")

    # 7. Clear the table ----------------------------------------------------
    table.request_bill()
    table.clear()
    print(f"\nTable {table.number} -> {table.status.value}")

    # 8. Manager queries the Singleton history log -------------------------
    history = OrderHistoryLog()
    print(f"\nHistory log holds {len(history)} record(s) (same instance? "
          f"{history is service.history}).")
    print(f"Most frequent item: {history.most_frequent_item()}")
    print(f"Total revenue logged: ${history.total_revenue():.2f}")


if __name__ == "__main__":
    main()
