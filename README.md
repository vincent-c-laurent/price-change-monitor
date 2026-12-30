# Price monitor that would rather stop than publish a bad file

Scrapers often fail quietly. The shop changes its layout, the script reads the wrong box, and you get a full table of wrong prices.

This one checks each run first. If rows are missing, a field is empty, or more than 30% of prices moved in one day, it stops and leaves the last good file in place. Nine broken layouts were tried, and all nine were blocked.

![Changes found](docs/preview.png)

## What it was tested on

[Books to Scrape](https://books.toscrape.com) is a practice shop with 1,000 products, and its prices never change. **So the second price list is simulated**: 109 known changes, plus new row order, extra spaces and changed links that must not raise an alert. The detector found all 109 and nothing else.

Files: [spreadsheet](sample-output/price-monitor.xlsx), [report](sample-output/change-report.pdf), [products](sample-output/products.csv), [changes](sample-output/changes.csv).

## Run it

    pip install -r requirements.txt
    python -m pytest     # no network needed
    python build.py      # works from the saved list, needs Chrome for the PDF

To collect the live site again, about 5 minutes with one request at a time:

    mkdir -p tmp
    python crawl_once.py tmp/pages tmp/snapshot.csv
    python build.py tmp/pages tmp/snapshot.csv

## Using it on a real shop

Read the shop's terms and robots.txt first. Then rewrite `monitor/parse.py` and set the limits in `monitor/validate.py`. A real sale can move more than 30% of prices, and then a person has to allow the run.

It has no login, no way past bot protection and no browser. It also cannot see one wrong price that is shown the same way on both pages.

Sample project, not client work. Built with AI agents. [Interactive version](https://vincent-laurent.cv/work/price-monitor/)
