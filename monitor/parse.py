"""Read the two page types. A field that cannot be read comes back as None. It is never guessed."""

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

RATINGS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}
CURRENCIES = {"£": "GBP", "€": "EUR", "$": "USD"}


def text(node):
    return re.sub(r"\s+", " ", node.get_text()).strip() or None if node else None


def money(s):
    """'£51.77' -> ('GBP', 51.77)"""
    m = re.fullmatch(r"([£€$])\s*(\d[\d,]*\.\d{2})", s or "")
    return (CURRENCIES[m[1]], float(m[2].replace(",", ""))) if m else (None, None)


def listing(html, url):
    """Return (product cards, next page url, total number of products the site says it has)."""
    soup = BeautifulSoup(html, "html.parser")
    cards = []
    for a in soup.select("article.product_pod"):
        link = a.select_one("h3 a[href]")
        cards.append(
            {
                "url": urljoin(url, link["href"]) if link else None,
                "list_price": money(text(a.select_one(".price_color")))[1],
            }
        )
    nxt = soup.select_one("li.next a[href]")
    total = soup.select_one("form.form-horizontal strong")
    total = text(total)
    return (
        cards,
        urljoin(url, nxt["href"]) if nxt else None,
        int(total) if total and total.isdigit() else None,
    )


def product(html, url):
    soup = BeautifulSoup(html, "html.parser")
    main = soup.select_one(".product_main")
    pick = lambda css: main.select_one(css) if main else None
    facts = {text(r.th): text(r.td) for r in soup.select("table.table-striped tr") if r.th and r.td}
    currency, price = money(text(pick(".price_color")))
    stock_text = text(pick(".availability")) or ""
    stock = re.fullmatch(r"In stock \((\d+) available\)", stock_text)
    stars = pick(".star-rating")
    crumbs = soup.select("ul.breadcrumb li")
    return {
        "upc": facts.get("UPC"),
        "title": text(pick("h1")),
        "category": text(crumbs[2]) if len(crumbs) == 4 else None,
        "price": price,
        "currency": currency,
        "stock": int(stock[1]) if stock else 0 if stock_text == "Out of stock" else None,
        "rating": next((RATINGS[c] for c in stars.get("class", []) if c in RATINGS), None) if stars else None,
        "url": url,
    }
