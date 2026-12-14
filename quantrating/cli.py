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
from .data import build_universe, index_members, load_etf_universe, load_universe, log
from .engine import (OUT_ROOT, compare_with_sa, rate_etf_list, rate_market, run_nightly,
                     write_report)
from .site import build_site
from .charts import build_charts                                     # NEW v2.2


def cmd_rate(a):
    tickers = list(a.tickers)
    if a.index:                                   # NEW: rate every member of an index
        m = a.market or ("in" if a.index.upper() == "NIFTY" else "us")
        members = index_members(load_universe(m), a.index.upper())
        if not members:
            sys.exit(f"no members for index {a.index} (known: {', '.join(C.INDEX_NAMES)})")
        log(f"Rating all {len(members)} members of {C.INDEX_NAMES.get(a.index.upper(), a.index)}")
        tickers += members
    if not tickers:
        sys.exit("give at least one ticker, e.g.  python -m quantrating rate AAPL RELIANCE.NS")
    by_market, etf_targets = {}, {}
    for t in tickers:
        m = a.market or C.market_of(t)
        t = C.normalize_ticker(t, m)
        if a.etf or t in load_etf_universe(m).index:      # NEW: ETFs go to the ETF model
            etf_targets.setdefault(m, []).append(t)
        else:
            by_market.setdefault(m, []).append(t)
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
    etf_results = []                                   # NEW: ETF ratings
    ecols = ["category", "quant_rating", "quant_score", "expense_ratio", "div_yield",
             "holdings_score", "holdings_coverage"] + [f + "_grade" for f in C.ETF_FACTOR_NAMES]
    for m, targets in etf_targets.items():
        res, mt, pct, holdings, source = rate_etf_list(m, targets, offline=a.offline,
                                                       max_age_days=a.max_age)
        found = [t for t in dict.fromkeys(targets) if t in res.index]
        print(f"\n=== ETFs - {C.MARKETS[m]['name']} ({len(res)} ETFs compared, data: {source}) ===")
        with pd.option_context("display.width", 240, "display.max_columns", 30,
                               "display.float_format", "{:.4g}".format):
            print(res.loc[found, ecols].to_string())
        for t in found:
            h = holdings[t]
            if h["top"]:
                print(f"  {t} holdings ({h['rule']}, {h['n']} names, {h['coverage']:.0%} of weight rated): "
                      + ", ".join(f"{x[0]} {x[1]:.1%} {x[3] or 'NR'}" for x in h["top"][:8]))
        res.loc[found].to_csv(os.path.join(out, f"etf_ratings_{m}.csv"))
        etf_results.append((m, res, mt, pct, found, source, holdings))
    cmp_ = stats = None
    if a.compare and all_res:
        cmp_, stats = compare_with_sa(pd.concat(all_res), a.compare)  # noqa
        if not cmp_.empty:
            print("\nComparison with Seeking Alpha:")
            print(cmp_[["sa_rating", "sa_score", "our_rating", "our_score"]].to_string())
            print(json.dumps(stats, indent=2))
            cmp_.to_csv(os.path.join(out, "sa_comparison.csv"))
    report = os.path.join(out, "report.html")
    write_report(results, report, cmp_, stats, etf_results=etf_results)
    print(f"\nReport: {report}")


def cmd_nightly(a):
    for m in a.market:
        run_nightly(m, offline=a.offline, as_of=a.as_of, universe_path=a.universe,
                    limit=a.limit, max_age_days=a.max_age, light=a.light, etfs=not a.no_etfs)


def cmd_site(a):
    build_site(a.out, markets=a.market, days=a.days)


def cmd_charts(a):                                                  # NEW v2.2
    for m in a.market:
        build_charts(m, a.out, offline=a.offline, limit=a.limit)


def cmd_universe(a):
    build_universe(a.market, source=a.source, out=a.out, per_industry=a.per_industry)


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m quantrating",
                                description="Seeking Alpha-style quant ratings for US and Indian stocks")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("rate", help="rate one or more tickers")
    r.add_argument("tickers", nargs="*", help="e.g. AAPL MSFT RELIANCE.NS TCS.NS")
    r.add_argument("--market", choices=list(C.MARKETS), help="force market (default: from suffix)")
    r.add_argument("--index", help="NEW: rate all members of an index: NDX100 (QQQ), SP500, NIFTY")
    r.add_argument("--etf", action="store_true", help="NEW: treat the tickers as ETFs")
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
    n.add_argument("--no-etfs", action="store_true", help="NEW: skip the ETF ratings")
    n.set_defaults(func=cmd_nightly)

    s = sub.add_parser("site", help="build the static website")
    s.add_argument("--out", default="site")
    s.add_argument("--market", nargs="+", default=["us", "in"], choices=list(C.MARKETS))
    s.add_argument("--days", type=int, default=365, help="days of score history to publish")
    s.set_defaults(func=cmd_site)

    ch = sub.add_parser("charts", help="NEW: price-chart data + key statistics for the website")
    ch.add_argument("--market", nargs="+", default=["us", "in"], choices=list(C.MARKETS))
    ch.add_argument("--out", default=os.path.join("site", "data", "charts"),
                    help="output folder (default site/data/charts; run after `site`)")
    ch.add_argument("--offline", action="store_true", help="synthetic prices (demo)")
    ch.add_argument("--limit", type=int, help="only the first N stocks (testing)")
    ch.set_defaults(func=cmd_charts)

    u = sub.add_parser("universe", help="refresh a universe file")
    u.add_argument("--market", required=True, choices=list(C.MARKETS))
    u.add_argument("--source", choices=["index", "ndx100", "yahoo"], default="index",
                   help="index = S&P 500 / Nifty 500 list; ndx100 = Nasdaq-100 (NEW); "
                        "yahoo = top companies of every Yahoo industry")
    u.add_argument("--out", help="output CSV (default: the market's universe file)")
    u.add_argument("--per-industry", type=int, default=25)
    u.set_defaults(func=cmd_universe)

    a = p.parse_args(argv)
    a.func(a)


if __name__ == "__main__":
    main()
