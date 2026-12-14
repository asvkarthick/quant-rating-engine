"""Command line interface:  python -m quantrating <command> ...

  rate      rate one or more tickers (US and/or India) against their sector universe
  nightly   rate a whole market universe and append to history/ (used by GitHub Actions)
  site      build the static website from outputs/ and history/
  universe  refresh a universe file (S&P 500, Nifty 500 or Yahoo industries)
"""
import argparse
import json
import os
import sys

import pandas as pd

from . import config as C
from .data import build_universe, log
from .engine import OUT_ROOT, compare_with_sa, rate_market, run_nightly, write_report
from .site import build_site


def cmd_rate(a):
    tickers = a.tickers
    if not tickers:
        sys.exit("give at least one ticker, e.g.  python -m quantrating rate AAPL RELIANCE.NS")
    by_market = {}
    for t in tickers:
        m = a.market or C.market_of(t)
        by_market.setdefault(m, []).append(C.normalize_ticker(t, m))
    out = a.out or os.path.join(OUT_ROOT, "rate")
    os.makedirs(out, exist_ok=True)
    results, all_res = [], []
    cols = ["sector", "quant_rating", "quant_score"] + [f + "_grade" for f in C.FACTOR_NAMES] + ["cap_reason"]
    for m, targets in by_market.items():
        snap = a.save_snapshot.replace(".json", f"_{m}.json") if a.save_snapshot else None
        snap_in = a.snapshot.replace(".json", f"_{m}.json") if a.snapshot and len(by_market) > 1 else a.snapshot
        res, mt, pct, source = rate_market(m, targets, scope=a.scope, offline=a.offline,
                                           snapshot=snap_in, save_snap=snap,
                                           universe_path=a.universe, max_age_days=a.max_age,
                                           light=a.light, sector_weight=a.sector_weight)
        found = [t for t in targets if t in res.index]
        for t in set(targets) - set(found):
            log(f"  {t}: no data (check the ticker; Indian stocks need .NS or .BO)")
        print(f"\n=== {C.MARKETS[m]['name']} ({len(res)} stocks compared, data: {source}) ===")
        with pd.option_context("display.width", 220, "display.max_columns", 30):
            print(res.loc[found, cols].to_string())
        res.loc[found].to_csv(os.path.join(out, f"ratings_{m}.csv"))
        results.append((m, res, mt, pct, found, source))
        all_res.append(res)
    cmp_ = stats = None
    if a.compare:
        cmp_, stats = compare_with_sa(pd.concat(all_res), a.compare)
        if not cmp_.empty:
            print("\nComparison with Seeking Alpha:")
            print(cmp_[["sa_rating", "sa_score", "our_rating", "our_score"]].to_string())
            print(json.dumps(stats, indent=2))
            cmp_.to_csv(os.path.join(out, "sa_comparison.csv"))
    report = os.path.join(out, "report.html")
    write_report(results, report, cmp_, stats)
    print(f"\nReport: {report}")


def cmd_nightly(a):
    for m in a.market:
        run_nightly(m, offline=a.offline, as_of=a.as_of, universe_path=a.universe,
                    limit=a.limit, max_age_days=a.max_age, light=a.light)


def cmd_site(a):
    build_site(a.out, markets=a.market, days=a.days)


def cmd_universe(a):
    build_universe(a.market, source=a.source, out=a.out, per_industry=a.per_industry)


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m quantrating",
                                description="Seeking Alpha-style quant ratings for US and Indian stocks")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("rate", help="rate one or more tickers")
    r.add_argument("tickers", nargs="*", help="e.g. AAPL MSFT RELIANCE.NS TCS.NS")
    r.add_argument("--market", choices=list(C.MARKETS), help="force market (default: from suffix)")
    r.add_argument("--scope", choices=["sector", "market"], default="sector",
                   help="compare with the target sectors only (fast, default) or the whole universe")
    r.add_argument("--universe", help="custom universe CSV (ticker,name,sector)")
    r.add_argument("--sector-weight", type=float, help=f"sector vs market blend (default {C.SECTOR_WEIGHT})")
    r.add_argument("--compare", help="Seeking Alpha ratings CSV to compare with")
    r.add_argument("--offline", action="store_true", help="synthetic data, no network")
    r.add_argument("--snapshot", help="read raw data from a snapshot JSON")
    r.add_argument("--save-snapshot", help="save raw data to a snapshot JSON")
    r.add_argument("--max-age", type=float, default=1.0, help="re-use cached fundamentals up to N days")
    r.add_argument("--light", action="store_true", help="skip income statements (faster)")
    r.add_argument("--out", help="output directory (default outputs/rate)")
    r.set_defaults(func=cmd_rate)

    n = sub.add_parser("nightly", help="rate whole markets and append to history/")
    n.add_argument("--market", nargs="+", default=["us", "in"], choices=list(C.MARKETS))
    n.add_argument("--offline", action="store_true", help="synthetic demo data")
    n.add_argument("--as-of", help="override the as-of date (YYYY-MM-DD)")
    n.add_argument("--universe", help="custom universe CSV")
    n.add_argument("--limit", type=int, help="only the first N stocks (testing)")
    n.add_argument("--max-age", type=float, default=1.0, help="re-use cached fundamentals up to N days")
    n.add_argument("--light", action="store_true", help="skip income statements (faster)")
    n.set_defaults(func=cmd_nightly)

    s = sub.add_parser("site", help="build the static website")
    s.add_argument("--out", default="site")
    s.add_argument("--market", nargs="+", default=["us", "in"], choices=list(C.MARKETS))
    s.add_argument("--days", type=int, default=365, help="days of score history to publish")
    s.set_defaults(func=cmd_site)

    u = sub.add_parser("universe", help="refresh a universe file")
    u.add_argument("--market", required=True, choices=list(C.MARKETS))
    u.add_argument("--source", choices=["index", "yahoo"], default="index",
                   help="index = S&P 500 / Nifty 500 list; yahoo = top companies of every Yahoo industry")
    u.add_argument("--out", help="output CSV (default: the market's universe file)")
    u.add_argument("--per-industry", type=int, default=25)
    u.set_defaults(func=cmd_universe)

    a = p.parse_args(argv)
    a.func(a)


if __name__ == "__main__":
    main()
