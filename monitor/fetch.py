"""Polite HTTP: one connection, a fixed gap between requests, retries with growing waits."""

import time

import requests

USER_AGENT = "price-monitor-sample/1.0 (scraping practice)"
RETRY_STATUS = {429, 500, 502, 503, 504}


class Fetcher:
    def __init__(self, gap=0.25, tries=4, session=None, sleep=time.sleep, clock=time.monotonic):
        self.gap, self.tries, self.sleep, self.clock = gap, tries, sleep, clock
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.last = None
        self.requests = self.retries = 0

    def get(self, url):
        """Return the page bytes. Raise after the last failed try, or at once for errors a retry cannot fix."""
        problem = None
        for attempt in range(self.tries):
            if attempt:
                self.retries += 1
                self.sleep(2**attempt)
            if self.last is not None:
                self.sleep(max(0.0, self.gap - (self.clock() - self.last)))
            self.last = self.clock()
            self.requests += 1
            try:
                r = self.session.get(url, timeout=30)
            except requests.RequestException as err:
                problem = err
                continue
            if r.status_code == 200:
                return r.content
            problem = RuntimeError(f"HTTP {r.status_code}")
            if r.status_code not in RETRY_STATUS:
                break
        raise RuntimeError(f"could not fetch {url}: {problem}")
