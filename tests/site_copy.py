"""A tiny copy of the shop, held in memory, that uses the same page structure as the real one."""

PAGE = "https://books.toscrape.com/catalogue/page-{}.html"


def listing_page(items, page, pages, total):
    cards = "".join(
        f'<article class="product_pod"><h3><a href="{i["slug"]}/index.html" title="x">x</a></h3>'
        f'<p class="price_color">£{i["price"]:.2f}</p></article>'
        for i in items
    )
    nxt = f'<ul><li class="next"><a href="page-{page + 1}.html">next</a></li></ul>' if page < pages else ""
    return f'<form class="form-horizontal"><strong>{total}</strong> results</form>{cards}{nxt}'


def product_page(i):
    stock = f"In stock ({i['stock']} available)" if i["stock"] else "Out of stock"
    return (
        f'<ul class="breadcrumb"><li>Home</li><li>Books</li><li>{i["category"]}</li><li>{i["title"]}</li></ul>'
        f'<div class="product_main"><h1>{i["title"]}</h1><p class="price_color">£{i["price"]:.2f}</p>'
        f'<p class="instock availability">\n   {stock}\n </p><p class="star-rating Three"></p></div>'
        f'<table class="table table-striped"><tr><th>UPC</th><td>{i["upc"]}</td></tr></table>'
    )


def build(n=60, per_page=20):
    items = [
        {
            "slug": f"book-{k}",
            "upc": f"code{k:04d}",
            "title": f"Book {k} café",
            "category": ["Poetry", "Travel", "Art"][k % 3],
            "price": 10 + k * 0.37,
            "stock": k % 9 + 1,
        }
        for k in range(n)
    ]
    pages = -(-n // per_page)
    site = {
        PAGE.format(p): listing_page(items[(p - 1) * per_page : p * per_page], p, pages, n)
        for p in range(1, pages + 1)
    }
    site |= {f"https://books.toscrape.com/catalogue/{i['slug']}/index.html": product_page(i) for i in items}
    return {u: h.encode() for u, h in site.items()}
