"""python build.py [<page folder> [<second live crawl csv>]]

Without arguments it works from data/snapshot_1.csv, so nobody has to crawl the site again to check the results.
"""

import html
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import guard_demo
from monitor.changes import detect
from monitor.simulate import score, simulate
from monitor.validate import check

HERE = Path(__file__).parent
DATA, OUT = HERE / "data", HERE / "sample-output"
SITE = "https://books.toscrape.com"


def sheet(wb, name, df, widths, money=(), pct=()):
    ws = wb.create_sheet(name)
    ws.append(list(df.columns))
    for row in df.astype(object).where(df.notna(), None).itertuples(index=False):
        ws.append(list(row))
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1B1F4B")
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for col, fmt in [(c, "£#,##0.00") for c in money] + [(c, '0.0"%"') for c in pct]:
        k = list(df.columns).index(col) + 1
        for r in range(2, ws.max_row + 1):
            ws.cell(r, k).number_format = fmt
    ws.freeze_panes, ws.auto_filter.ref = "A2", ws.dimensions
    return ws


def main(pages=None, second_crawl=None):
    OUT.mkdir(exist_ok=True)
    one = pd.read_csv(DATA / "snapshot_1.csv")
    if pages:
        guard_demo.main(pages, DATA / "snapshot_1.csv", DATA / "guard_results.csv")
    if second_crawl:
        again = pd.read_csv(second_crawl)
        (DATA / "second_live_crawl.json").write_text(
            json.dumps({"rows": len(again), "alerts": len(detect(one, again))})
        )
    live = json.loads((DATA / "second_live_crawl.json").read_text())
    guard = pd.read_csv(DATA / "guard_results.csv")

    two, key = simulate(one)
    two.to_csv(DATA / "snapshot_2_simulated.csv", index=False)
    key.to_csv(DATA / "answer_key.csv", index=False)
    two = pd.read_csv(DATA / "snapshot_2_simulated.csv")  # read back, as a real run would
    alerts = detect(one, two)
    result = score(alerts, key) | {
        "products": len(one),
        "categories": int(one.category.nunique()),
        "min_price": one.price.min(),
        "max_price": one.price.max(),
        "repeated_titles": sorted(one.title[one.title.duplicated()]),
        "layout_breaks": int((guard.layout_change != "No change (control)").sum()),
        "layout_breaks_blocked": int((guard.result == "blocked").sum()),
        "second_live_crawl": live,
    }
    checks = pd.DataFrame(check(one, 1000), columns=["check", "passed", "detail"])
    checks["passed"] = checks.passed.map({True: "pass", False: "FAIL"})
    by_type = (
        pd.DataFrame({"made": key.change.value_counts(), "found": alerts.change.value_counts()})
        .fillna(0)
        .astype(int)
        .rename_axis("change")
        .reset_index()
    )
    alerts.to_csv(OUT / "changes.csv", index=False, encoding="utf-8-sig")
    clean = one.drop(columns="list_price")
    clean.to_csv(OUT / "products.csv", index=False, encoding="utf-8-sig")
    (DATA / "result.json").write_text(json.dumps(result, indent=1))

    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    for line in [
        ("Price monitor: sample project, made with public data. Not client work.",),
        (),
        ("Source", f"{SITE} (a public sandbox made for scraping practice)"),
        ("Products collected", len(one)),
        ("Categories", result["categories"]),
        ("Lowest price", result["min_price"]),
        ("Highest price", result["max_price"]),
        (),
        (
            "The second snapshot is SIMULATED. The practice site does not change, so known changes were made to a copy.",
        ),
        ("Changes made", result["made"]),
        ("Changes found", result["found"]),
        ("Changes missed", result["missed"]),
        ("False alerts", result["false_alerts"]),
        (),
        ("Change type", "Made", "Found"),
    ] + list(by_type.itertuples(index=False, name=None)):
        ws.append(line)
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 30, 14
    ws["A1"].font = ws["A9"].font = Font(bold=True)
    for c in ws[15]:
        c.font = Font(bold=True)
    for r in (6, 7):
        ws.cell(r, 2).number_format = "£#,##0.00"
    for r in range(3, 8):
        ws.cell(r, 2).alignment = Alignment(horizontal="left")
    sheet(wb, "Products", clean, [19, 52, 20, 10, 10, 8, 8, 60], money=["price"])
    ws = sheet(wb, "Changes (simulated)", alerts, [18, 19, 52, 16, 16, 15], pct=["difference_pct"])
    for r in range(2, ws.max_row + 1):
        if ws.cell(r, 1).value.startswith(("Price", "New", "Removed")):
            ws.cell(r, 4).number_format = ws.cell(r, 5).number_format = "£#,##0.00"
    sheet(wb, "Answer key", key, [18, 19, 24, 24])
    sheet(wb, "Data checks", checks, [56, 10, 40])
    sheet(wb, "Layout guard test", guard, [48, 11, 12, 16, 110])
    wb.save(OUT / "price-monitor.xlsx")
    report(result, by_type, alerts, checks, guard)
    print(json.dumps(result, indent=1))
    print(by_type.to_string())


def table(df, cls=""):
    e = lambda v: "" if v is None or v != v else html.escape(str(v))
    return (
        f'<table class="{cls}"><tr>'
        + "".join(f"<th>{e(c)}</th>" for c in df)
        + "</tr>"
        + "".join(
            "<tr>" + "".join(f"<td>{e(v)}</td>" for v in r) + "</tr>" for r in df.itertuples(index=False)
        )
        + "</table>"
    )


def report(res, by_type, alerts, checks, guard):
    a = alerts.copy()
    is_price = a.change.str.startswith(("Price", "New", "Removed"))
    for c in ("old", "new"):
        a[c] = [
            ("" if v != v or v is None else f"£{float(v):.2f}") if p else v for v, p in zip(a[c], is_price)
        ]
    a["difference_pct"] = [f"{v:+.1f}%" if v == v and v is not None else "" for v in a.difference_pct]
    a = a.rename(
        columns={
            "change": "Change",
            "upc": "Product code",
            "title": "Title",
            "old": "Old",
            "new": "New",
            "difference_pct": "Difference",
        }
    )
    g = guard.assign(reason=guard.reason.fillna("")).rename(
        columns={
            "layout_change": "Layout change",
            "rows_read": "Rows read",
            "result": "Result",
            "reason": "Why",
        }
    )[["Layout change", "Rows read", "Result", "Why"]]
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>Price change report</title><style>
@page{{size:A4;margin:16mm}}body{{font:10pt/1.45 Arial,sans-serif;color:#1b1f4b;margin:0 auto;max-width:180mm}}h1{{font-size:19pt;margin:0 0 2mm}}h2{{font-size:13pt;margin:7mm 0 2mm;break-after:avoid}}
table{{border-collapse:collapse;width:100%;font-size:8.5pt}}th,td{{text-align:left;padding:1mm 2mm 1mm 0;border-bottom:1px solid #d5dcea;vertical-align:top;overflow-wrap:break-word}}tr{{break-inside:avoid}}tr:nth-child(-n+2){{break-after:avoid}}
.a td:nth-child(2){{font-family:monospace;font-size:7.5pt;width:32mm}}.a td:nth-child(1){{width:25mm}}.a td:nth-child(n+4){{width:21mm}}.note{{background:#cbe8f4;padding:3mm}}</style>
<h1>{res["found"]} changes found between two price lists</h1><p>Sample project, made with public data. Not client work.</p>
<p class="note"><b>The second price list is simulated.</b> The source, {SITE}, is a practice site for scraping and its prices do not change. So {res["made"]} known changes were made to a copy of the real list. The detector was then run without seeing the answer key.</p>
<p>Changes made: {res["made"]}. Found: {res["found"]}. Missed: {res["missed"]}. False alerts: {res["false_alerts"]}. The copy also held changes that must not raise an alert: a new row order, 40 titles with extra spaces and 20 changed links.</p>
<p>The live site was collected a second time as well. That real pair of lists gave {res["second_live_crawl"]["alerts"]} alerts on {res["second_live_crawl"]["rows"]:,} products.</p>
<h2>Changes by type</h2>{table(by_type.rename(columns=str.capitalize))}
<h2>Checks on the collected data</h2>{table(checks.rename(columns=str.capitalize))}
<h2>What happens when the site changes its layout</h2><p>Saved pages were altered in {res["layout_breaks"]} ways and read again. A blocked run leaves the last good file in place.</p>{table(g)}
<h2>Every change found</h2>{table(a, "a")}</html>"""
    src = DATA / "change-report.html"
    src.write_text(page)
    subprocess.run(
        [
            "google-chrome",
            "--headless",
            "--no-sandbox",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={OUT / 'change-report.pdf'}",
            src.as_uri(),
        ],
        check=True,
        capture_output=True,
    )


if __name__ == "__main__":
    main(*sys.argv[1:])
