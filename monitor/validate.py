"""Checks on one snapshot, and the guard that decides if it may be published."""

import os
from pathlib import Path

REQUIRED = ["upc", "title", "category", "price", "currency", "stock", "rating", "url"]
MAX_SHARE_CHANGED = 0.30  # more than this in one day looks like a broken scrape, not a sale
MAX_SHARE_REMOVED = 0.10


class PublishBlocked(Exception):
    pass


def check(df, stated_total, previous=None, currency="GBP"):
    """Return a list of (check, passed, detail)."""
    n = len(df)
    if n == 0:
        return [("Row count matches the total the site states", False, f"0 rows, site states {stated_total}")]
    missing = {c: int(df[c].isna().sum()) for c in REQUIRED}
    missing = {c: k for c, k in missing.items() if k}
    bad_currency = int((df.currency != currency).sum())
    dup = int(df.upc.dropna().duplicated().sum()) + int(df.url.dropna().duplicated().sum())
    price = df.price.astype(float)
    out_of_range = int(((price <= 0) | (price > 1000)).sum())
    differ = int((price.sub(df.list_price.astype(float)).abs() > 0.004).sum() + df.list_price.isna().sum())
    checks = [
        (
            "Row count matches the total the site states",
            stated_total is not None and n == stated_total,
            f"{n} rows, site states {stated_total}",
        ),
        (
            "No required field is empty",
            not missing,
            ", ".join(f"{c}: {k} empty" for c, k in missing.items()) or f"0 empty in {len(REQUIRED)} fields",
        ),
        (f"Every price is in {currency}", bad_currency == 0, f"{bad_currency} rows not in {currency}"),
        ("No product appears twice", dup == 0, f"{dup} repeated product codes or links"),
        ("Prices are between 0 and 1,000", out_of_range == 0, f"{out_of_range} outside"),
        ("Price on the list page equals price on the product page", differ == 0, f"{differ} differ"),
        (
            "Prices are not all the same",
            price.nunique() > max(1, n // 50),
            f"{price.nunique()} different prices",
        ),
    ]
    if previous is not None and len(previous):
        old = previous.set_index("upc").price.astype(float)
        now = df.dropna(subset=["upc"]).drop_duplicates("upc").set_index("upc").price.astype(float)
        both = old.index.intersection(now.index)
        moved = (old[both].sub(now[both]).abs() > 0.004).mean() if len(both) else 1.0
        lost = 1 - len(both) / len(old)
        checks += [
            (
                "Share of prices that moved is believable",
                bool(moved <= MAX_SHARE_CHANGED),
                f"{moved:.1%}, limit {MAX_SHARE_CHANGED:.0%}",
            ),
            (
                "Share of products that vanished is believable",
                bool(lost <= MAX_SHARE_REMOVED),
                f"{lost:.1%}, limit {MAX_SHARE_REMOVED:.0%}",
            ),
        ]
    return [(a, bool(b), c) for a, b, c in checks]


def publish(df, stated_total, path, previous=None):
    """Write the snapshot only if every check passes. Otherwise leave the last good file as it was."""
    checks = check(df, stated_total, previous)
    failed = [f"{name} ({detail})" for name, ok, detail in checks if not ok]
    if failed:
        raise PublishBlocked("; ".join(failed))
    path = Path(path)
    part = path.with_name(path.name + ".part")
    df.sort_values("upc").to_csv(part, index=False, encoding="utf-8")
    os.replace(part, path)
    return checks
