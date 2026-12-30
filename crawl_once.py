"""python crawl_once.py <page folder> <output csv>   Collect the live site once."""

import json, sys, time
from monitor.crawl import Saved, crawl
from monitor.fetch import Fetcher
from monitor.validate import publish

f, t = Fetcher(), time.time()
df, stated = crawl(Saved(sys.argv[1], f).get, progress=lambda s: print(s, flush=True))
for name, ok, detail in publish(df, stated, sys.argv[2]):
    print("pass" if ok else "FAIL", "|", name, "|", detail)
print(
    json.dumps(
        {
            "rows": len(df),
            "stated": stated,
            "requests": f.requests,
            "retries": f.retries,
            "minutes": round((time.time() - t) / 60, 1),
        }
    )
)
