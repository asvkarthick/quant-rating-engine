# Quant Rating Engine – US + India

Seeking Alpha-style quant ratings built with **yfinance**:

- **US:** every S&P 500 stock.
- **India:** Nifty stocks on the NSE.

Each stock is graded **A+ to F** on Value, Growth, Profitability, Momentum and EPS Revisions. Each grade blends **75% sector + 25% whole market**. The grades are combined into a **1–5 Quant Score**, and the result is one of Strong Buy, Buy, Hold, Sell or Strong Sell. A "weakest-link" cap applies: one very weak grade holds a stock at Hold.

A GitHub Actions workflow rates both markets every weekday night and publishes a static website on **GitHub Pages**.

> Full documentation is in [`docs/quant-rating-engine-v2.html`](docs/quant-rating-engine-v2.html): the algorithm, the CLI, and GitHub Pages hosting step by step.
> This is an educational project, not investment advice.

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -v                                      # 18 tests, no network needed

# rate stocks (US tickers, or NSE tickers with .NS)
python -m quantrating rate AAPL MSFT NVDA
python -m quantrating rate RELIANCE.NS TCS.NS HDFCBANK.NS
python -m quantrating rate AAPL MSFT NVDA INTC ORCL GOOGL META AMZN TSLA JPM XOM JNJ PFE KO \
       --compare data/sa_quant_ratings_2026-12-11.csv
# -> outputs/rate/report.html, ratings_us.csv, ratings_in.csv, sa_comparison.csv

# whole markets + website
python -m quantrating nightly --market us in
python -m quantrating site --out site
python -m http.server -d site 8000                       # http://localhost:8000
```

With no network, add `--offline` to `rate` or `nightly` to use synthetic data. A demo site built that way is in `examples/demo-site/index.html`. Delete `history/` and `outputs/` before a real run so demo data is never published.

## Publish on GitHub Pages (summary)

1. Create a **public** repo `quant-rating-engine` and push this folder to `main`.
2. Go to **Settings → Pages → Source: GitHub Actions**.
3. Go to **Settings → Actions → General → Workflow permissions: Read and write**.
4. Under **Actions → Nightly quant ratings → Run workflow**, tick *offline* for a quick test deploy.
5. Run it again without *offline* for live data. After that it runs every weekday at 02:17 UTC.
6. Optionally, run **Actions → Refresh universes** to switch to the official Nifty 500 list.

The site will be at `https://<user>.github.io/quant-rating-engine/`.

## Commands

| Command | Purpose |
|---|---|
| `python -m quantrating rate T1 T2 … [--scope sector\|market] [--compare CSV] [--offline]` | Rate tickers. A `.NS` or `.BO` suffix means India. |
| `python -m quantrating nightly --market us in [--max-age 3] [--offline]` | Rate whole universes and append to `history/` |
| `python -m quantrating site --out site [--days 365]` | Build the static website |
| `python -m quantrating universe --market us\|in [--source index\|yahoo]` | Refresh the S&P 500 or Nifty 500 list, or build a broad list from Yahoo industries |

## Layout

```
quantrating/     package: config, data, metrics, scoring, engine, site, cli, site_assets/
universes/       us_sp500.csv (503), in_nifty.csv (138; refresh to the Nifty 500)
history/         daily ratings, committed by the nightly workflow
outputs/         latest full results, committed by the nightly workflow
.github/workflows/nightly.yml, refresh-universe.yml
tests/, data/, docs/, examples/
```

Tuning constants (weights, sector/market blend, grade cut-offs, cap rules) are at the top of `quantrating/config.py`.

Data comes from Yahoo Finance through the unofficial yfinance library, for personal and educational use. Not affiliated with Yahoo or Seeking Alpha.
