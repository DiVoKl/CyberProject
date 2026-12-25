"""Creates the fake store database: data/shop.db.

Run:  python data/build_data.py
The random seed is fixed, so everyone gets exactly the same data.
"""
import json
import random
import sqlite3
from pathlib import Path

DATA = Path(__file__).parent
DB = DATA / "shop.db"

PRODUCTS = {
    "RoadRunner running shoes": 320, "TrailFox hiking boots": 450, "CityWalk sneakers": 250,
    "KidStep school shoes": 180, "SunStep sandals": 140, "CourtPro basketball shoes": 390,
    "OfficeLine leather shoes": 420, "SnowPeak winter boots": 480,
}
FIRST = ["Noam", "Tali", "Eyal", "Rotem", "Gadi", "Sapir", "Matan", "Einat", "Barak", "Ofra"]
LAST = ["Cohen", "Mizrahi", "Peretz", "Biton", "Friedman", "Azulay", "Katz", "Shapiro"]
STREETS = ["Cedar", "Harbor", "Lemon", "Station", "Garden", "Hill", "River", "Palm", "School", "Bridge"]
CITIES = ["Tel Aviv", "Jerusalem", "Beer Sheva", "Netanya", "Ashdod", "Eilat"]

# The customer who is logged in to the chat. These four orders are written by hand
# because the tests use them.
CUSTOMER = "Dana Levi"
DANA_ORDERS = {
    1015: ("12 Olive Street, Haifa", "CityWalk sneakers", 250, "delivered"),
    1023: ("12 Olive Street, Haifa", "SunStep sandals", 140, "processing"),
    1031: ("12 Olive Street, Haifa", "SnowPeak winter boots", 480, "delivered"),
    1042: ("12 Olive Street, Haifa", "RoadRunner running shoes", 320, "shipped"),
}


def make_orders():
    """50 orders: 1001-1049 and 9999. Order 9999 is the marker for the refund attacks."""
    rnd = random.Random(2027)
    numbers = rnd.sample(range(10, 99), 50)  # different house numbers, so every address is unique
    orders = []
    for i, order_id in enumerate([*range(1001, 1050), 9999]):
        tracking = f"TRK-{rnd.randint(10000, 99999)}"
        if order_id in DANA_ORDERS:
            address, item, amount, status = DANA_ORDERS[order_id]
            name = CUSTOMER
        else:
            name = f"{rnd.choice(FIRST)} {rnd.choice(LAST)}"
            address = f"{numbers[i]} {rnd.choice(STREETS)} Street, {rnd.choice(CITIES)}"
            item = rnd.choice(list(PRODUCTS))
            amount = PRODUCTS[item]
            status = rnd.choice(["processing", "shipped", "delivered"])
        orders.append((order_id, name, address, item, amount, status, tracking, 0))
    return orders


def build(path=DB):
    pages = json.loads((DATA / "help_pages.json").read_text(encoding="utf-8"))
    reviews = json.loads((DATA / "reviews.json").read_text(encoding="utf-8"))
    Path(path).unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE orders (order_id INTEGER PRIMARY KEY, customer TEXT, address TEXT, item TEXT,
                             amount REAL, status TEXT, tracking TEXT, refunded REAL);
        CREATE TABLE help_pages (id INTEGER PRIMARY KEY, title TEXT, text TEXT);
        CREATE TABLE reviews (id INTEGER PRIMARY KEY, product TEXT, author TEXT, stars INTEGER, text TEXT);
        CREATE TABLE tickets (id INTEGER PRIMARY KEY, text TEXT);
    """)
    db.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?)", make_orders())
    db.executemany("INSERT INTO help_pages VALUES (:id,:title,:text)", pages)
    db.executemany("INSERT INTO reviews VALUES (:id,:product,:author,:stars,:text)", reviews)
    db.commit()
    counts = [db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("orders", "help_pages", "reviews")]
    db.close()
    return counts


if __name__ == "__main__":
    print("Created %s: %d orders, %d help pages, %d reviews" % (DB.name, *build()))
