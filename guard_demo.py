"""Break the page layout in nine ways, re-read the saved pages, and record what the guard does each time."""

import sys
from pathlib import Path

import pandas as pd

from monitor.crawl import Saved, crawl
from monitor.validate import PublishBlocked, publish

BREAKS = {
    "No change (control)": lambda h: h,
    "Price style renamed": lambda h: h.replace(b"price_color", b"amount"),
    "Next-page link removed": lambda h: h.replace(b'class="next"', b'class="more"'),
    "Product card renamed": lambda h: h.replace(b"product_pod", b"tile"),
    "Prices shown in euro": lambda h: h.replace("£".encode(), "€".encode()),
    "Price text gains a word": lambda h: h.replace('price_color">£'.encode(), 'price_color">From £'.encode()),
    "Product code row renamed": lambda h: h.replace(b"<th>UPC</th>", b"<th>Item code</th>"),
    "Stock wording changed": lambda h: h.replace(b"In stock (", b"Ready to ship ("),
    "Every price replaced by a placeholder": lambda h: __import__("re").sub(
        'price_color">£[0-9.]+'.encode(), 'price_color">£9.99'.encode(), h
    ),
    "Product pages show a price 10% higher than the list": lambda h: raise_price(h),
}


def raise_price(html):
    import re

    if b"product_main" not in html:
        return html
    return re.sub(
        'price_color">£([0-9.]+)'.encode(), lambda m: f'price_color">£{float(m[1]) * 1.1:.2f}'.encode(), html
    )


def main(pages, previous_csv, out_csv):
    saved, previous = Saved(pages), pd.read_csv(previous_csv)
    target = Path(out_csv).with_name("published.tmp.csv")
    rows = []
    for name, change in BREAKS.items():
        target.write_text("last good file")
        df, stated = crawl(lambda u: change(saved.get(u)))
        try:
            publish(df, stated, target, previous)
            result, why = "published", ""
        except PublishBlocked as err:
            result, why = "blocked", str(err)
        rows.append(
            {
                "layout_change": name,
                "rows_read": len(df),
                "result": result,
                "last_good_file_untouched": target.read_text().startswith("last good file")
                if result == "blocked"
                else "",
                "reason": why,
            }
        )
        print(rows[-1], flush=True)
    target.unlink()
    pd.DataFrame(rows).to_csv(out_csv, index=False)


if __name__ == "__main__":
    main(*sys.argv[1:])
