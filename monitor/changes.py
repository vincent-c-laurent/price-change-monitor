"""Compare two snapshots. Products are matched by product code, so row order, links and spacing do not matter."""

import pandas as pd

FIELDS = ["price", "stock", "title", "category", "rating"]
COLUMNS = ["change", "upc", "title", "old", "new", "difference_pct"]


def tidy(value):
    return " ".join(value.split()) if isinstance(value, str) else value


def label(field, old, new):
    if field == "price":
        return "Price down" if new < old else "Price up"
    if field == "stock":
        return "Out of stock" if new == 0 else "Back in stock" if old == 0 else "Stock level"
    return f"{field.capitalize()} edited"


def detect(old, new):
    for name, df in (("old", old), ("new", new)):
        if df.upc.isna().any() or df.upc.duplicated().any():
            raise ValueError(f"the {name} snapshot needs one unique product code per row")
    a, b = old.set_index("upc"), new.set_index("upc")
    rows = [
        ("Removed", u, a.at[u, "title"], a.at[u, "price"], None, None) for u in a.index.difference(b.index)
    ]
    rows += [
        ("New product", u, b.at[u, "title"], None, b.at[u, "price"], None)
        for u in b.index.difference(a.index)
    ]
    for u in a.index.intersection(b.index):
        for f in FIELDS:
            x, y = tidy(a.at[u, f]), tidy(b.at[u, f])
            if f == "price":
                x, y = round(float(x), 2), round(float(y), 2)
            if x != y:
                rows.append(
                    (
                        label(f, x, y),
                        u,
                        tidy(b.at[u, "title"]),
                        x,
                        y,
                        round((y / x - 1) * 100, 1) if f == "price" else None,
                    )
                )
    return pd.DataFrame(rows, columns=COLUMNS).sort_values(["change", "upc"], ignore_index=True)
