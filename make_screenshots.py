"""Developer utility: capture BitePlate UI screenshots for the portfolio.

This is NOT part of the application - it just drives a running server with a
headless Edge browser and saves full-page PNGs into docs/screenshots/.

Usage (with the app already running on PORT):
    python make_screenshots.py [base_url]
"""

from __future__ import annotations

import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.edge.options import Options

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5060"
OUT = Path(__file__).resolve().parent.parent / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)


def post(path: str, **data) -> None:
    body = urllib.parse.urlencode(data).encode()
    urllib.request.urlopen(urllib.request.Request(BASE + path, data=body))


def get(path: str) -> str:
    return urllib.request.urlopen(BASE + path).read().decode("utf-8", "replace")


def order_id_on(path: str) -> str:
    import re
    m = re.search(r"Order <b>(ORD-\d+)</b>", get(path))
    return m.group(1)


def seed() -> str:
    """Create a realistic floor state. Returns a confirmed order id for the bill."""
    post("/tables/1/reserve")

    # Table 2 -> confirmed (Happy Hour) -> kitchen
    post("/tables/2/seat")
    o2 = order_id_on("/tables/2/order")
    post(f"/orders/{o2}/add", menu_id="2", quantity="2")   # burger x2
    post(f"/orders/{o2}/add", menu_id="9", quantity="1")   # juice
    post(f"/orders/{o2}/add", menu_id="5", quantity="1")   # cheesecake
    post("/settings", strategy="happy")
    post(f"/orders/{o2}/confirm")

    # Table 3 -> confirmed (Loyalty) -> kitchen
    post("/tables/3/seat")
    o3 = order_id_on("/tables/3/order")
    post(f"/orders/{o3}/add", menu_id="3", quantity="1")   # salmon
    post(f"/orders/{o3}/add", menu_id="1", quantity="1")   # wings
    post("/settings", strategy="loyalty")
    post(f"/orders/{o3}/confirm")

    # Table 4 -> draft in progress (for the order screen)
    post("/tables/4/seat")
    o4 = order_id_on("/tables/4/order")
    post(f"/orders/{o4}/add", menu_id="10", quantity="1")  # lunch combo
    post(f"/orders/{o4}/add", menu_id="0", quantity="2")   # bruschetta x2
    post("/settings", strategy="standard")
    return o2


def shoot(driver, path: str, name: str) -> None:
    driver.get(BASE + path)
    time.sleep(0.5)
    # grow the window to the full document height for a full-page capture
    height = driver.execute_script(
        "return Math.max(document.body.scrollHeight, document.documentElement.scrollHeight)"
    )
    driver.set_window_size(1280, max(900, height + 120))
    time.sleep(0.4)
    file = OUT / name
    driver.save_screenshot(str(file))
    print(f"saved {file.name}")


def main() -> None:
    confirmed = seed()

    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1280,1000")
    options.add_argument("--force-device-scale-factor=1")
    driver = webdriver.Edge(options=options)
    try:
        shoot(driver, "/", "01_floor_dashboard.png")
        shoot(driver, "/tables/4/order", "02_take_order.png")
        shoot(driver, "/kitchen", "03_kitchen_queue.png")
        shoot(driver, f"/orders/{confirmed}/bill", "04_bill.png")
        shoot(driver, "/history", "05_history_analytics.png")
    finally:
        driver.quit()
    print("done")


if __name__ == "__main__":
    main()
