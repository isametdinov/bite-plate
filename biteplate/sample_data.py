"""Seed data for demos, screenshots and the Flask UI.

Kept in one place so the menu, staff and tables are consistent everywhere.
None of this is sensitive - there are no passwords or secrets hard-coded in
the project (a secure-coding requirement of the brief).
"""

from __future__ import annotations

from .domain.menu import Beverage, ComboMeal, Dessert, MainCourse, MenuItem, Starter
from .domain.staff import Cashier, Chef, Manager, Staff, Waiter
from .domain.table import Table


def build_menu() -> list[MenuItem]:
    """Return the standing BitePlate menu (incl. one combo deal)."""
    bruschetta = Starter("Tomato Bruschetta", "5.50", allergens=["gluten"])
    wings = Starter("Buffalo Wings", "6.90")
    burger = MainCourse("BitePlate Burger", "11.50", allergens=["gluten", "egg"])
    salmon = MainCourse("Grilled Salmon", "15.00", allergens=["fish"])
    pasta = MainCourse("Veggie Pasta", "10.00", allergens=["gluten"])
    cheesecake = Dessert("New York Cheesecake", "6.00", allergens=["gluten", "dairy"])
    brownie = Dessert("Chocolate Brownie", "5.50", allergens=["egg", "dairy"])
    cola = Beverage("Soft Drink", "2.50")
    coffee = Beverage("Espresso", "3.00")
    juice = Beverage("Fresh Orange Juice", "3.50")

    lunch_combo = ComboMeal(
        "Lunch Deal",
        items=[burger, cola, brownie],
        price="16.00",  # cheaper than buying separately
    )

    return [
        bruschetta, wings,
        burger, salmon, pasta,
        cheesecake, brownie,
        cola, coffee, juice,
        lunch_combo,
    ]


def build_staff() -> list[Staff]:
    return [
        Waiter("W-01", "Aziz"),
        Chef("C-01", "Marco"),
        Cashier("K-01", "Lola"),
        Manager("M-01", "Dilnoza"),
    ]


def build_tables() -> list[Table]:
    return [
        Table(1, seats=2),
        Table(2, seats=4),
        Table(3, seats=4),
        Table(4, seats=6),
    ]
