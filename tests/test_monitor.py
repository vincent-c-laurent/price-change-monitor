import random
import re
from pathlib import Path

import pandas as pd
import pytest
import requests

from monitor import parse
from monitor.changes import detect
from monitor.crawl import crawl
from monitor.fetch import Fetcher
from monitor.simulate import PLAN, score, simulate
from monitor.validate import PublishBlocked, check, publish
from site_copy import build

FIXTURES = Path(__file__).parent / "fixtures"
DATA = Path(__file__).parents[1] / "data"


@pytest.fixture
def shop():
    return build()


@pytest.fixture
def snapshot(shop):
    return crawl(shop.__getitem__)


# Parsing, on pages saved from the real site
def test_real_product_page():
    p = parse.product((FIXTURES / "product.html").read_bytes(), "u")
    assert p == {
        "upc": "a897fe39b1053632",
        "title": "A Light in the Attic",
        "category": "Poetry",
        "price": 51.77,
        "currency": "GBP",
        "stock": 22,
        "rating": 3,
        "url": "u",
    }


def test_real_listing_page():
    cards, nxt, total = parse.listing(
        (FIXTURES / "listing.html").read_bytes(), "https://books.toscrape.com/catalogue/page-1.html"
    )
    assert len(cards) == 20 and total == 1000 and nxt.endswith("/catalogue/page-2.html")
    assert cards[0] == {
        "url": "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html",
        "list_price": 51.77,
    }


@pytest.mark.parametrize(
    "raw,want",
    [
        ("£51.77", ("GBP", 51.77)),
        ("£1,051.70", ("GBP", 1051.70)),
        ("€5.00", ("EUR", 5.0)),
        ("From £5.00", (None, None)),
        ("£5", (None, None)),
        ("", (None, None)),
        (None, (None, None)),
    ],
)
def test_money_is_read_exactly_or_not_at_all(raw, want):
    assert parse.money(raw) == want


# Collecting
def test_crawl_reads_every_page(snapshot):
    df, stated = snapshot
    assert len(df) == stated == 60 and df.upc.is_unique and "café" in df.title[0]


class FakeSession:
    def __init__(self, answers):
        self.answers, self.headers, self.calls = list(answers), {}, 0

    def get(self, url, timeout):
        self.calls += 1
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        r = requests.Response()
        r.status_code, r._content = a, b"page"
        return r


def test_retries_then_succeeds():
    waits = []
    f = Fetcher(gap=0, session=FakeSession([503, requests.ConnectionError("x"), 200]), sleep=waits.append)
    assert f.get("u") == b"page" and f.retries == 2 and [w for w in waits if w] == [2, 4]


def test_missing_page_is_not_retried_and_failures_are_loud():
    f = Fetcher(gap=0, session=FakeSession([404]), sleep=lambda s: None)
    with pytest.raises(RuntimeError, match="404"):
        f.get("u")
    assert f.requests == 1


def test_requests_keep_the_agreed_gap():
    now = [0.0]
    f = Fetcher(
        gap=0.25,
        session=FakeSession([200] * 5),
        sleep=lambda s: now.__setitem__(0, now[0] + s),
        clock=lambda: now[0],
    )
    for _ in range(5):
        f.get("u")
    assert now[0] == pytest.approx(1.0)


def test_user_agent_has_no_contact_details():
    agent = Fetcher(session=FakeSession([])).session.headers["User-Agent"]
    assert "@" not in agent and "http" not in agent


# The guard
LAYOUT_BREAKS = {
    "price style renamed": lambda h: h.replace(b"price_color", b"amount"),
    "next link removed": lambda h: h.replace(b'class="next"', b'class="more"'),
    "card renamed": lambda h: h.replace(b"product_pod", b"tile"),
    "euro": lambda h: h.replace("£".encode(), "€".encode()),
    "extra word in price": lambda h: h.replace("£".encode(), "From £".encode()),
    "code row renamed": lambda h: h.replace(b"UPC", b"Item code"),
    "stock wording": lambda h: h.replace(b"In stock", b"Ready to ship"),
    "placeholder price": lambda h: re.sub("£[0-9.]+".encode(), "£9.99".encode(), h),
}


@pytest.mark.parametrize("name", LAYOUT_BREAKS)
def test_guard_blocks_layout_change_and_keeps_last_good_file(name, shop, tmp_path):
    good = tmp_path / "prices.csv"
    df, stated = crawl(shop.__getitem__)
    publish(df, stated, good)
    before = good.read_bytes()
    broken, total = crawl(lambda u: LAYOUT_BREAKS[name](shop[u]))
    with pytest.raises(PublishBlocked):
        publish(broken, total, good)
    assert good.read_bytes() == before and [p.name for p in tmp_path.iterdir()] == ["prices.csv"]


def test_guard_blocks_one_bad_row(snapshot, tmp_path):
    df, stated = snapshot
    df.loc[5, "price"] = None
    with pytest.raises(PublishBlocked, match="price: 1 empty"):
        publish(df, stated, tmp_path / "x.csv")


def test_guard_blocks_duplicates(snapshot, tmp_path):
    df, stated = snapshot
    df.loc[5] = df.loc[4]
    with pytest.raises(PublishBlocked, match="twice"):
        publish(df, stated, tmp_path / "x.csv")


def test_guard_blocks_unbelievable_moves(snapshot):
    df, stated = snapshot
    dearer = df.assign(price=df.price * 1.1, list_price=df.list_price * 1.1)
    assert [n for n, ok, _ in check(dearer, stated, previous=df) if not ok] == [
        "Share of prices that moved is believable"
    ]


# Change detection
@pytest.fixture(scope="module")
def real():
    return pd.read_csv(DATA / "snapshot_1.csv")


def test_same_snapshot_gives_no_alerts(real):
    assert detect(real, real).empty


def test_noise_gives_no_alerts(real):
    noisy, key = simulate(real, plan={k: 0 for k in PLAN})
    assert key.empty and not noisy.title.equals(real.title) and detect(real, noisy).empty


def test_every_simulated_change_is_found_for_many_random_sets(real):
    rng = random.Random(1)
    for seed in range(100):
        plan = {k: rng.randint(0, 25) for k in PLAN}
        new, key = simulate(real, seed, plan)
        s = score(detect(real, new), key)
        assert s["found"] == s["made"] and s["missed"] == s["false_alerts"] == 0, (seed, s)


def test_scoring_notices_a_faulty_detector(real):
    new, key = simulate(real)
    alerts = detect(real, new)
    assert score(alerts.iloc[1:], key)["missed"] == 1
    assert score(pd.concat([alerts, alerts.iloc[:1]]), key)["false_alerts"] == 1
    wrong = alerts.copy()
    wrong["new"] = wrong["new"].astype(object)
    wrong.loc[wrong.change == "Price up", "new"] = 0
    assert score(wrong, key)["missed"] == (key.change == "Price up").sum()


def test_back_in_stock(real):
    sold_out = real.assign(stock=[0] + list(real.stock[1:]))
    assert detect(sold_out, real).change.tolist() == ["Back in stock"]


def test_detector_refuses_ambiguous_codes(real):
    with pytest.raises(ValueError):
        detect(real, pd.concat([real, real.iloc[:1]]))
