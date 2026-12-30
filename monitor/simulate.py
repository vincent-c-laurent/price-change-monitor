"""Make a second snapshot with a known list of changes. SIMULATED: the practice site itself never changes.

Returns the new table and the answer key. The key is written while the changes are made. The detector never sees it.
"""

import random
from numbers import Number

import pandas as pd

PLAN = {
    "Price down": 24,
    "Price up": 18,
    "One penny": 2,
    "Out of stock": 12,
    "Stock level": 15,
    "Title edited": 5,
    "Category edited": 3,
    "Rating edited": 6,
    "Removed": 7,
    "New product": 9,
    "Price and stock": 4,
}


def simulate(df, seed=7, plan=PLAN):
    rng = random.Random(seed)
    t = {r["upc"]: r for r in df.to_dict("records")}
    order = sorted(t)
    rng.shuffle(order)
    key = []
    take = lambda n: [order.pop() for _ in range(n)]

    def edit(upc, field, new, change):
        key.append((change, upc, t[upc][field], new))
        t[upc][field] = new

    def reprice(upc, factor, change):
        old = t[upc]["price"]
        new = round(old * factor, 2)
        if new == old:
            new = round(old + (0.01 if factor > 1 else -0.01), 2)
        edit(upc, "price", new, change)

    for u in take(plan["Price down"]):
        reprice(u, rng.uniform(0.70, 0.98), "Price down")
    for u in take(plan["Price up"]):
        reprice(u, rng.uniform(1.02, 1.30), "Price up")
    for u in take(plan["One penny"]):
        edit(u, "price", round(t[u]["price"] + 0.01, 2), "Price up")
    for u in take(plan["Out of stock"]):
        edit(u, "stock", 0, "Out of stock")
    for u in take(plan["Stock level"]):
        edit(u, "stock", t[u]["stock"] + rng.randint(1, 9), "Stock level")
    for u in take(plan["Title edited"]):
        edit(u, "title", t[u]["title"] + " (New edition)", "Title edited")
    categories = sorted({r["category"] for r in t.values()})
    for u in take(plan["Category edited"]):
        edit(u, "category", rng.choice([c for c in categories if c != t[u]["category"]]), "Category edited")
    for u in take(plan["Rating edited"]):
        edit(u, "rating", rng.choice([k for k in range(1, 6) if k != t[u]["rating"]]), "Rating edited")
    for u in take(plan["Price and stock"]):  # two changes on one product must give two alerts
        reprice(u, rng.uniform(0.75, 0.95), "Price down")
        edit(u, "stock", 0, "Out of stock")
    for u in take(plan["Removed"]):
        key.append(("Removed", u, t[u]["price"], None))
        del t[u]
    for i in range(plan["New product"]):
        u, price = f"simulated{i + 1:07d}", round(rng.uniform(10, 60), 2)
        t[u] = {
            "upc": u,
            "title": f"Simulated new book {i + 1}",
            "category": rng.choice(categories),
            "price": price,
            "currency": "GBP",
            "stock": rng.randint(1, 20),
            "rating": rng.randint(1, 5),
            "url": f"https://books.toscrape.com/catalogue/simulated-{i + 1}/index.html",
        }
        key.append(("New product", u, None, price))

    # Noise that must NOT raise an alert: new row order, stray spaces, a changed link.
    rows = list(t.values())
    rng.shuffle(rows)
    for r in rows[:40]:
        r["title"] = "  " + r["title"].replace(" ", "  ", 1)
    for r in rows[40:60]:
        r["url"] = r["url"].replace("/index.html", "-moved/index.html")
    for r in rows:
        r["list_price"] = r["price"]
    return pd.DataFrame(rows, columns=df.columns), pd.DataFrame(key, columns=["change", "upc", "old", "new"])


def score(found, key):
    """Compare alerts with the answer key, including the old and new values."""
    norm = lambda v: None if v is None or v != v else f"{v:.2f}" if isinstance(v, Number) else str(v)
    as_set = lambda d: {(r.change, r.upc, norm(r.old), norm(r.new)) for r in d.itertuples()}
    f, k = as_set(found), as_set(key)
    return {
        "made": len(k),
        "found": len(f & k),
        "missed": len(k - f),
        "false_alerts": len(f - k) + len(found) - len(f),
    }
