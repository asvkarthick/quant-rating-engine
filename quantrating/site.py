"""Static website generator: reads outputs/<market>/ and history/<market>/ and writes site/."""
import glob
import json
import math
import os
import shutil
from datetime import datetime

import pandas as pd

from . import config as C
from .data import log
from .engine import HISTORY_ROOT, OUT_ROOT

ASSETS = os.path.join(C.PKG_DIR, "site_assets")


def _num(v, nd=4):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if math.isnan(f):
        return None
    if math.isinf(f):
        return "neg" if f > 0 else None
    return round(f, nd)


def load_history(market, days=365, history_root=None):
    files = sorted(glob.glob(os.path.join(history_root or HISTORY_ROOT, market, "*.csv")))[-days:]
    frames = {}
    for fp in files:
        d = os.path.splitext(os.path.basename(fp))[0]
        frames[d] = pd.read_csv(fp, index_col=0)
    return frames


def days_at_rating(ticker, rating, hist, dates):
    """Consecutive history days (newest first) with the same rating."""
    n = 0
    for d in reversed(dates):
        df = hist[d]
        if ticker in df.index and df.at[ticker, "quant_rating"] == rating:
            n += 1
        else:
            break
    return n


def market_payload(market, out_root=None, history_root=None, days=365):
    od = os.path.join(out_root or OUT_ROOT, market)
    if not os.path.exists(os.path.join(od, "latest_ratings.csv")):
        return None
    res = pd.read_csv(os.path.join(od, "latest_ratings.csv"), index_col=0)
    mt = pd.read_csv(os.path.join(od, "latest_metrics.csv"), index_col=0)
    pct = pd.read_csv(os.path.join(od, "latest_percentiles.csv"), index_col=0)
    with open(os.path.join(od, "meta.json")) as f:
        meta = json.load(f)
    hist = load_history(market, days, history_root)
    dates = sorted(hist)
    prev_date = next((d for d in reversed(dates) if d < meta["as_of"]), None)
    prev = hist.get(prev_date) if prev_date else None

    rows = []
    for tk, r in res.iterrows():
        rating = r["quant_rating"] if isinstance(r["quant_rating"], str) else "Not Rated"
        p_score = p_rating = None
        if prev is not None and tk in prev.index:
            p_score = _num(prev.at[tk, "quant_score"], 2)
            p_rating = prev.at[tk, "quant_rating"] if isinstance(prev.at[tk, "quant_rating"], str) else None
        rows.append({
            "t": tk, "n": str(r["name"]), "s": str(r["sector"]),
            "i": "" if pd.isna(r.get("industry")) else str(r.get("industry")),
            "px": _num(r["price"], 2), "mc": _num(r["market_cap"], 0),
            "sc": _num(r["quant_score"], 2), "r": rating,
            "g": [str(r[f + "_grade"]) if isinstance(r[f + "_grade"], str) else "NA"
                  for f in C.FACTOR_NAMES],
            "fp": [_num(r[f], 1) for f in C.FACTOR_NAMES],
            "cap": str(r["cap_reason"]) if bool(r["capped"]) and isinstance(r["cap_reason"], str) else "",
            "ps": p_score, "pr": p_rating,
            "d": days_at_rating(tk, rating, hist, dates) if dates else 0,
            "m": [_num(mt.at[tk, m]) if tk in mt.index else None for m in C.ALL_METRICS],
            "mp": [_num(pct.at[tk, m], 0) if tk in pct.index else None for m in C.ALL_METRICS],
        })
    scores = {tk: [] for tk in res.index}
    for d in dates:
        df = hist[d]
        for tk in scores:
            scores[tk].append(_num(df.at[tk, "quant_score"], 2) if tk in df.index else None)
    mk = C.MARKETS[market]
    meta.update({"name": mk["name"], "benchmark": mk["benchmark_name"],
                 "currency": mk["currency"], "prev_date": prev_date})
    return {"meta": meta, "factors": C.FACTOR_NAMES, "metrics": C.ALL_METRICS,
            "metric_factor": [f for f, ms in C.FACTORS.items() for _ in ms],
            "rows": rows, "hist": {"dates": dates, "scores": scores}}


def build_site(out_dir="site", markets=("us", "in"), days=365, out_root=None,
               history_root=None, base_url=""):
    os.makedirs(os.path.join(out_dir, "data"), exist_ok=True)
    built = []
    for m in markets:
        payload = market_payload(m, out_root, history_root, days)
        if payload is None:
            log(f"[site] no outputs for market '{m}' - run `nightly --market {m}` first")
            continue
        with open(os.path.join(out_dir, "data", f"{m}.js"), "w") as f:
            f.write("window.QR=window.QR||{};window.QR[%s]=" % json.dumps(m))
            json.dump(payload, f, separators=(",", ":"))
            f.write(";\n")
        built.append(m)
        log(f"[site] {m}: {len(payload['rows'])} stocks, {len(payload['hist']['dates'])} history day(s)")
    for name in os.listdir(ASSETS):
        shutil.copy(os.path.join(ASSETS, name), os.path.join(out_dir, name))
    with open(os.path.join(out_dir, "data", "markets.js"), "w") as f:
        f.write("window.QR_MARKETS=%s;window.QR_BUILT=%s;\n"
                % (json.dumps(built), json.dumps(datetime.now().strftime("%Y-%m-%d %H:%M"))))
    open(os.path.join(out_dir, ".nojekyll"), "w").close()
    log(f"[site] written to {out_dir}/ (open index.html)")
    return built
