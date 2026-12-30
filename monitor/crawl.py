"""Walk every listing page, then every product page."""

import hashlib
from pathlib import Path

import pandas as pd

from . import parse

START = "https://books.toscrape.com/catalogue/page-1.html"
COLUMNS = ["upc", "title", "category", "price", "currency", "stock", "rating", "url", "list_price"]


class Saved:
    """Keep every page on disk, so parsing can be repeated without asking the site again."""

    def __init__(self, folder, fetcher=None):
        self.folder, self.fetcher = Path(folder), fetcher
        self.folder.mkdir(parents=True, exist_ok=True)

    def get(self, url):
        path = self.folder / (hashlib.sha1(url.encode()).hexdigest()[:16] + ".html")
        if not path.exists():
            if self.fetcher is None:
                raise FileNotFoundError(url)
            path.write_bytes(self.fetcher.get(url))
        return path.read_bytes()


def crawl(get, start=START, progress=None):
    """Return (table, total the site states). `get` is any function from url to page bytes."""
    cards, url, stated, seen = [], start, None, set()
    while url and url not in seen:
        seen.add(url)
        found, following, total = parse.listing(get(url), url)
        cards, stated, url = cards + found, stated or total, following
    rows = []
    for i, card in enumerate(cards):
        if card["url"]:
            rows.append(parse.product(get(card["url"]), card["url"]) | {"list_price": card["list_price"]})
        if progress and i % 200 == 199:
            progress(f"{i + 1} of {len(cards)} products")
    return pd.DataFrame(rows, columns=COLUMNS), stated
