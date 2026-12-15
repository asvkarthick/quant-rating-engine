"""Tests for the quantrating package.  Run:  python -m pytest -v"""
import json
import math
import os

import numpy as np
import pandas as pd
import pytest

from quantrating import config as C
from quantrating import data as D
from quantrating import engine as E
from quantrating import metrics as M
from quantrating import scoring as S
from quantrating import site as W
from quantrating.cli import main as cli

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ---------------------------------------------------------------- grades/ratings
def test_grade_boundaries():
    assert S.to_grade(97) == "A+" and S.to_grade(96.9) == "A"
    assert S.to_grade(50) == "C+" and S.to_grade(2.9) == "F"
    assert S.to_grade(float("nan")) == "NA"


def test_rating_bands():
    assert S.to_rating(4.5) == "Strong Buy" and S.to_rating(4.49) == "Buy"
    assert S.to_rating(3.49) == "Hold" and S.to_rating(1.49) == "Strong Sell"
    assert S.to_rating(float("nan")) == "Not Rated"


# ---------------------------------------------------------------- percentiles
def _df(vals, sectors, col="pe_fwd"):
    return pd.DataFrame({col: vals, "sector": sectors}, index=[f"T{i}" for i in range(len(vals))])


def test_sector_percentile_direction_and_groups():
    df = _df([10, 20, 30, 5, 50], ["a", "a", "a", "b", "b"])
    p = S.sector_percentile(df, "pe_fwd", -1)
    assert p["T0"] == 100 and p["T2"] == 0 and p["T3"] == 100 and p["T4"] == 0


def test_negative_multiple_is_worst():
    p = S.sector_percentile(_df([-5, 10, 30], ["s"] * 3), "pe_fwd", -1)
    assert p["T0"] == 0 and p["T1"] == 100


def test_blend_small_sector_leans_on_market():
    # sector "x" has 2 stocks; the better of the two must not get 100 when it is
    # mediocre versus the whole market.
    vals = list(range(1, 21)) + [10, 11]
    df = _df(vals, ["big"] * 20 + ["x"] * 2, col="roe")
    p = S.blended_percentile(df, "roe", +1, sector_weight=0.75)
    assert 40 < p["T21"] < 80
    # big sector (>= MIN_SECTOR_SIZE) uses the full 75/25 blend
    sp = S.sector_percentile(df, "roe", +1)["T19"]
    mp = S.market_percentile(df, "roe", +1)["T19"]
    assert p["T19"] == pytest.approx(0.75 * sp + 0.25 * mp)


def test_pure_sector_weight():
    df = _df(list(range(30)), ["a"] * 15 + ["b"] * 15, col="roe")
    p = S.blended_percentile(df, "roe", +1, sector_weight=1.0)
    assert p["T14"] == 100 and p["T15"] == 0


# ---------------------------------------------------------------- metrics
def test_price_metrics():
    idx = pd.bdate_range("2024-01-01", periods=300)
    s = pd.Series(np.linspace(100, 200, 300), index=idx)
    m = M.price_metrics(s)
    assert m["ret_1m"] == pytest.approx(s.iloc[-1] / s.iloc[-22] - 1)
    assert m["ret_12m_ex1m"] == pytest.approx(s.iloc[-22] / s.iloc[-253] - 1)
    assert m["px_vs_sma200"] > 0
    assert M.price_metrics(s, bench=s)["ret_6m"] == pytest.approx(0.0)


def test_revision_metrics():
    rec = {"info": {"numberOfAnalystOpinions": 10},
           "eps_revisions": {"0y": {"upLast30days": 6, "downLast30days": 1}},
           "eps_trend": {"0y": {"current": 11.0, "90daysAgo": 10.0},
                         "+1y": {"current": 9.0, "90daysAgo": 10.0}},
           "revenue_estimate": {"0y": {"growth": 0.05}, "+1y": {"growth": 0.08}}}
    m = M.revision_metrics(rec)
    assert m["eps_up_down_30d"] == pytest.approx(0.5)
    assert m["eps_chg_fy1_90d"] == pytest.approx(0.10)
    assert m["eps_chg_fy2_90d"] == pytest.approx(-0.10)
    assert m["rev_chg_fy1"] == pytest.approx(0.03)
    assert math.isnan(M.revision_metrics({"info": {}})["eps_up_down_30d"])


def test_fundamental_metrics_edge_cases():
    m = M.fundamental_metrics({"info": {"forwardPE": "Infinity", "marketCap": 100,
                                        "freeCashflow": 10, "totalRevenue": 50,
                                        "grossMargins": 0, "priceToBook": -3}})
    assert math.isnan(m["pe_fwd"]) and math.isnan(m["gross_margin"]) and math.isnan(m["pb"])
    assert m["p_fcf"] == pytest.approx(10) and m["fcf_margin"] == pytest.approx(0.2)


# ---------------------------------------------------------------- markets/universes
def test_market_detection_and_normalisation():
    assert C.market_of("RELIANCE.NS") == "in" and C.market_of("TCS.BO") == "in"
    assert C.market_of("AAPL") == "us"
    assert C.normalize_ticker("brk.b") == "BRK-B"
    assert C.normalize_ticker("infy", "in") == "INFY.NS"


def test_universe_files():
    us = D.load_universe("us")
    ind = D.load_universe("in")
    assert len(us) > 450 and "AAPL" in us.index
    assert len(ind) > 100 and "RELIANCE.NS" in ind.index
    assert set(us["sector"]) <= set(C.SECTORS)
    assert set(ind["sector"]) <= set(C.SECTORS)


def test_sector_mapping_from_yahoo():
    assert M.sector_for({"ticker": "X", "info": {"sectorKey": "technology"}}) == "Information Technology"
    assert M.sector_for({"ticker": "X", "info": {"sector": "Consumer Cyclical"}}) == "Consumer Discretionary"


# ---------------------------------------------------------------- scoring end to end
def _scored(market="us", n=120, drop_revisions=False):
    uni = D.load_universe(market).iloc[:n]
    raw = D.synthetic_market(uni, C.MARKETS[market]["benchmark"])
    if drop_revisions:
        for rec in raw.values():
            rec["eps_revisions"], rec["eps_trend"], rec["revenue_estimate"] = {}, {}, {}
    mt = M.build_metric_table(raw, C.MARKETS[market]["benchmark"], uni)
    return S.score_universe(mt, require_analysts=C.MARKETS[market]["require_analysts"])


def test_scores_caps_and_distribution():
    res, _ = _scored()
    sc = res["quant_score"].dropna()
    assert sc.between(1, 5).all() and len(sc) > 100
    assert (res.loc[res["capped"], "quant_score"] <= C.HOLD_CAP).all()
    weak = res[res["momentum_grade"].isin(["D+", "D", "D-", "F"])]
    assert not weak["quant_rating"].isin(["Buy", "Strong Buy"]).any()
    share_sb = (res["quant_rating"] == "Strong Buy").mean()
    assert 0.02 < share_sb < 0.2


def test_missing_factor_reweights_instead_of_failing():
    res, _ = _scored("in", n=60, drop_revisions=True)
    assert (res["revisions_grade"] == "NA").all()
    assert res["quant_score"].notna().all()          # still rated on 4 factors


# ---------------------------------------------------------------- comparison
def test_compare_with_sa(tmp_path):
    res, _ = _scored()
    csv = tmp_path / "sa.csv"
    tk = list(res.index[:3])
    pd.DataFrame({"ticker": tk, "sa_rating": ["Hold", "Buy", "Sell"], "sa_score": [3.2, 3.8, 2.0],
                  "sa_value": ["D", "C", "B"]}).to_csv(csv, index=False)
    cmp_, stats = E.compare_with_sa(res, str(csv))
    assert stats["n"] == 3 and "value_grade_within_2_steps" in stats


def test_cap_rule_matches_real_seeking_alpha_grades():
    sa = pd.read_csv(os.path.join(ROOT, "data", "sa_quant_ratings_2026-12-11.csv"))
    for _, r in sa.iterrows():
        hit = any(S.grade_rank(r[f"sa_{f}"]) <= S.grade_rank(w) for f, w in C.CAP_RULES.items())
        if r["sa_rating"] == "Strong Buy":
            assert not hit, r["ticker"]
        if hit:
            assert r["sa_score"] <= C.HOLD_CAP, r["ticker"]


# ---------------------------------------------------------------- nightly + site
def test_nightly_history_and_site(tmp_path):
    out, hist, site = tmp_path / "out", tmp_path / "hist", tmp_path / "site"
    for d in ("2026-12-09", "2026-12-10", "2026-12-11"):
        E.run_nightly("in", offline=True, as_of=d, limit=40, out_root=str(out), history_root=str(hist))
    assert len(os.listdir(hist / "in")) == 3
    payload = W.market_payload("in", str(out), str(hist))
    assert payload["meta"]["prev_date"] == "2026-12-10"
    assert len(payload["hist"]["dates"]) == 3
    row = payload["rows"][0]
    assert 1 <= row["d"] <= 3 and len(row["m"]) == len(C.ALL_METRICS)
    built = W.build_site(str(site), markets=["in", "us"], out_root=str(out), history_root=str(hist))
    assert built == ["in"]
    for f in ("index.html", "app.js", "style.css", "methodology.html", ".nojekyll", "data/in.js"):
        assert (site / f).exists(), f
    js = (site / "data" / "in.js").read_text()
    assert js.startswith("window.QR=window.QR||{};window.QR[\"in\"]=")
    json.loads(js.split("=", 2)[2].rstrip(";\n"))          # valid JSON payload


def test_cli_rate_offline_and_snapshot(tmp_path):
    snap = tmp_path / "snap.json"
    cli(["rate", "--offline", "AAPL", "INFY.NS", "--save-snapshot", str(snap), "--out", str(tmp_path)])
    assert (tmp_path / "ratings_us.csv").exists() and (tmp_path / "ratings_in.csv").exists()
    a = pd.read_csv(tmp_path / "ratings_us.csv", index_col=0)["quant_score"]
    cli(["rate", "AAPL", "--snapshot", str(tmp_path / "snap_us.json"), "--out", str(tmp_path / "b")])
    b = pd.read_csv(tmp_path / "b" / "ratings_us.csv", index_col=0)["quant_score"]
    pd.testing.assert_series_equal(a, b)


# ================================================================ NEW in v2.1
from quantrating import etf as X


def test_us_universe_includes_nasdaq100_with_index_tags():
    u = D.load_universe("us")
    ndx = D.index_members(u, "NDX100")
    assert len(ndx) >= 95                                   # ~101 members incl. GOOG/GOOGL
    assert {"ASML", "MELI", "SHOP"} <= set(ndx)            # non-S&P 500 members are included
    assert "SP500;NDX100" in set(u["indices"])             # overlap tagged with both
    assert len(D.index_members(u, "SP500")) > 450
    assert set(u["sector"]) <= set(C.SECTORS)


def test_custom_universe_path_still_works(tmp_path):
    p = tmp_path / "u.csv"
    pd.DataFrame({"ticker": ["AAPL", "MSFT"], "name": ["A", "M"],
                  "sector": ["Information Technology"] * 2}).to_csv(p, index=False)
    u = D.load_universe("us", str(p))
    assert list(u.index) == ["AAPL", "MSFT"] and set(u["indices"]) == {"CUSTOM"}


def test_etf_unit_handling():
    assert X.expense_ratio({"expense": 0.002}) == pytest.approx(0.002)
    assert X.expense_ratio({"info": {"netExpenseRatio": 0.2}}) == pytest.approx(0.002)   # percent
    assert X.dividend_yield({"info": {"yield": 0.013}}) == pytest.approx(0.013)
    assert X.dividend_yield({"info": {"dividendYield": 1.3}}) == pytest.approx(0.013)
    idx = pd.bdate_range("2025-01-01", periods=260)
    s = pd.Series(np.r_[np.linspace(100, 120, 130), np.linspace(120, 90, 130)], index=idx)
    assert X.max_drawdown(s) == pytest.approx(90 / 120 - 1)


def _stock_res():
    return {"us": pd.DataFrame({
        "quant_score": [4.0, 2.0, 3.0, np.nan], "quant_rating": ["Buy", "Sell", "Hold", "Not Rated"],
        "market_cap": [300.0, 100.0, 100.0, 100.0],
        "sector": ["Information Technology", "Information Technology", "Energy", "Energy"],
        "indices": ["SP500;NDX100", "NDX100", "SP500", "SP500"]}, index=["A", "B", "C", "D"])}


def test_holdings_rules():
    sr = _stock_res()
    h = X.holdings_score("index:NDX100:cap", {}, sr)           # A 75%, B 25%
    assert h["score"] == pytest.approx(0.75 * 4 + 0.25 * 2) and h["coverage"] == pytest.approx(1)
    h = X.holdings_score("index:SP500:equal", {}, sr)          # D unrated -> 2/3 covered
    assert h["score"] == pytest.approx((4 + 3) / 2) and h["coverage"] == pytest.approx(2 / 3)
    h = X.holdings_score("sector:us:Energy", {}, sr)
    assert h["score"] == pytest.approx(3.0) and h["n"] == 2
    h = X.holdings_score("top:us:2", {}, sr)
    assert h["n"] == 2 and h["top"][0][0] == "A"
    h = X.holdings_score("yahoo", {"holdings": {"A": 0.3, "B": 0.1, "ZZZ": 0.2}}, sr)
    assert h["coverage"] == pytest.approx(0.4)                 # share of the whole fund rated
    assert h["score"] == pytest.approx((0.3 * 4 + 0.1 * 2) / 0.4)
    assert math.isnan(X.holdings_score("none", {}, sr)["score"])


def test_etf_scoring_offline():
    uni = D.load_universe("us")
    raw_s = D.synthetic_market(uni.iloc[:150], "SPY")
    res_s, _ = S.score_universe(M.build_metric_table(raw_s, "SPY", uni))
    etfs = D.load_etf_universe("us")
    assert {"QQQ", "VOO", "SMH", "SPY"} <= set(etfs.index)
    raw = D.synthetic_etf_market(etfs, "SPY", uni.iloc[:150])
    mt, holdings = X.build_etf_table(raw, "SPY", etfs, {"us": res_s})
    res, pct = X.score_etfs(mt)
    assert len(res) == len(etfs) and res["quant_score"].between(1, 5).all()
    assert res.at["GLD", "holdings_grade"] == "NA"             # gold ETF has no stock holdings
    assert res.at["QQQ", "holdings_grade"] != "NA"
    assert res["quant_rating"].isin(C.RATINGS).all()


def test_nightly_writes_etf_outputs_and_site(tmp_path):
    out, hist, site = tmp_path / "out", tmp_path / "hist", tmp_path / "site"
    for d in ("2026-12-10", "2026-12-11"):
        E.run_nightly("in", offline=True, as_of=d, out_root=str(out), history_root=str(hist))
    assert (out / "in" / "etf_ratings.csv").exists() and len(os.listdir(hist / "in_etf")) == 2
    p = W.etf_payload("in", str(out), str(hist))
    row = {r["t"]: r for r in p["rows"]}["NIFTYBEES.NS"]
    assert len(row["g"]) == len(C.ETF_FACTOR_NAMES) and row["hn"] == 50 and row["ps"] is not None
    W.build_site(str(site), markets=["in"], out_root=str(out), history_root=str(hist))
    assert (site / "data" / "in_etf.js").exists()
    assert "QR_ETF=[\"in\"]" in (site / "data" / "markets.js").read_text()


def test_cli_rate_index_and_etf_offline(tmp_path):
    cli(["rate", "--offline", "--index", "NDX100", "--out", str(tmp_path)])
    r = pd.read_csv(tmp_path / "ratings_us.csv", index_col=0)
    assert len(r) >= 95 and "ASML" in r.index
    cli(["rate", "--offline", "QQQ", "SMH", "VOO", "--out", str(tmp_path / "e")])
    e = pd.read_csv(tmp_path / "e" / "etf_ratings_us.csv", index_col=0)
    assert list(e.index) == ["QQQ", "SMH", "VOO"]


# ================================================================ NEW in v2.2: charts + key stats
from quantrating import charts as CHT


def test_safe_name_matches_js_rule():
    assert CHT.safe_name("M&M.NS") == "M_M.NS"
    assert CHT.safe_name("BRK-B") == "BRK-B" and CHT.safe_name("AAPL") == "AAPL"


def test_daily_encoding_round_trip():
    idx = pd.bdate_range("2025-12-20", periods=30)
    s = pd.Series(np.linspace(100, 130, 30), index=idx)
    enc = CHT.encode_daily(s)
    assert enc["s"] == "2025-12-22" and enc["g"][0] == 0 and 3 in enc["g"]      # weekend gap
    back = CHT.decode_daily(enc)
    assert list(back.index) == list(idx) and back.iloc[-1] == pytest.approx(130)


def test_intraday_encoding_and_prev_close():
    daily, monthly, intr = CHT.synthetic_frames("AAPL", 200.0, CHT.TZ["us"], as_of="2026-12-11")
    enc = CHT.encode_intraday(intr, daily["Close"], CHT.TZ["us"])
    assert len(enc["days"]) == 5 and enc["days"][-1]["d"] == "2026-12-11"
    last = enc["days"][-1]
    assert last["m"][0] == 570                                    # 09:30 New York
    assert last["pc"] == pytest.approx(round(float(daily["Close"].iloc[-2]), 2))
    assert daily["Close"].iloc[-1] == pytest.approx(200.0)


def test_key_stats_stock_and_etf():
    daily, _, intr = CHT.synthetic_frames("KO", 70.0, CHT.TZ["us"], as_of="2026-12-11")
    daily["Dividends"] = 0.0
    q = daily.index[-1:-300:-63]
    daily.loc[q, "Dividends"] = 0.5
    divs = CHT.dividend_list(daily)
    info = {"marketCap": 3.0e11, "trailingPE": 25.0, "dividendRate": 2.0, "exDividendDate": 1765000000,
            "fiftyTwoWeekHigh": 80.0, "fiftyTwoWeekLow": 60.0, "targetMeanPrice": 77.0}
    st = {s["h"]: dict(s["rows"]) for s in CHT.compute_stats("stock", info, daily, intr, divs, "USD")}
    assert st["Trading"]["52-week range"] == "$60.00 – $80.00"
    assert st["Trading"]["Position in 52-week range"] == "50%"
    assert st["Valuation"]["Market cap"] == "$300.00B"
    assert st["Dividends"]["Dividend yield"] == "2.86%"              # 2.00 / 70
    assert st["Dividends"]["Frequency"] == "Quarterly"
    assert st["Analysts"]["Upside to target"] == "10.0%"
    et = {s["h"]: dict(s["rows"]) for s in CHT.compute_stats(
        "etf", {"totalAssets": 4e11}, daily, intr, divs, "USD", {"category": "US Large Growth",
                                                                  "expense_ratio": 0.002, "div_yield": 0.005})}
    assert et["Fund"]["Expense ratio"] == "0.20%" and et["Fund"]["Net assets (AUM)"] == "$400.00B"
    assert et["Dividends"]["Dividend yield"] == "0.50%"
    inr = CHT._money(2.5e12, "INR", big=True)
    assert inr == "₹250,000 Cr"


def test_build_charts_offline(tmp_path):
    out, hist = tmp_path / "out", tmp_path / "hist"
    E.run_nightly("in", offline=True, as_of="2026-12-11", limit=20, out_root=str(out), history_root=str(hist))
    n = CHT.build_charts("in", str(tmp_path / "charts"), offline=True, limit=20, out_root=str(out))
    assert n >= 20
    js = (tmp_path / "charts" / "in" / "M_M.NS.js").read_text() if (tmp_path / "charts" / "in" / "M_M.NS.js").exists() \
        else (tmp_path / "charts" / "in" / "HDFCBANK.NS.js").read_text()
    assert js.startswith("window.QR_CHART=window.QR_CHART||{};window.QR_CHART[")
    p = json.loads(js.split("=", 2)[2].rstrip(";\n"))
    assert {"daily", "monthly", "intraday", "stats", "divs"} <= set(p)
    assert p["asof"] == "2026-12-11" and p["cur"] == "INR"
    assert [s["h"] for s in p["stats"]] == ["Trading", "Valuation", "Dividends", "Analysts"]
    assert p["intraday"]["days"][-1]["m"][0] == 555                # 09:15 IST
    etf_files = list((tmp_path / "charts" / "in").glob("*BEES*.js"))
    assert etf_files, "ETF chart files are written too"


# ================================================================ NEW in v2.3: rating history
from quantrating import history as HI


def _write_hist(root, key, rows_by_date, factors):
    d = root / key
    d.mkdir(parents=True, exist_ok=True)
    for date_, rows in rows_by_date.items():
        pd.DataFrame([dict(ticker=t, quant_score=s, quant_rating=r,
                           **{f"{f}_grade": g for f, g in zip(factors, gr)}) for t, s, r, gr in rows]
                     ).to_csv(d / f"{date_}.csv", index=False)


@pytest.fixture()
def hist_root(tmp_path):
    F = C.FACTOR_NAMES
    _write_hist(tmp_path, "us", {
        "2026-12-01": [("AAPL", 3.40, "Hold", "C,C,A,B,B".split(",")), ("MSFT", 4.60, "Strong Buy", "C,B,A,A,A".split(","))],
        "2026-12-02": [("AAPL", 3.60, "Buy", "C,C,A,A-,B".split(",")), ("MSFT", 4.40, "Buy", "C,B,A,A,A".split(","))],
        "2026-12-03": [("AAPL", 3.55, "Buy", "C,C,A,A-,B".split(",")), ("MSFT", 4.40, "Buy", "C,B,A,A,A".split(",")),
                       ("NVDA", 3.0, "Hold", "B,A,A,D,C".split(","))],
        "2026-12-10": [("AAPL", 3.10, "Hold", "C,C,A,C,B".split(","))],
    }, F)
    _write_hist(tmp_path, "us_etf", {
        "2026-12-02": [("QQQ", 2.0, "Sell", ["C"] * 6)], "2026-12-03": [("QQQ", 2.6, "Hold", ["B"] + ["C"] * 5)]},
        C.ETF_FACTOR_NAMES)
    return tmp_path


def test_ticker_history_events_and_grade_changes(hist_root):
    df, market, etf, t = HI.ticker_history("AAPL", history_root=str(hist_root))
    assert (market, etf, t) == ("us", False, "AAPL")
    assert list(df.index) == ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-10"]
    assert list(df["event"]) == ["First rating", "Upgrade", "", "Downgrade"]
    assert df.at["2026-12-02", "changed_grades"] == "momentum B->A-"
    assert df.at["2026-12-02", "score_change"] == pytest.approx(0.2)
    df7, *_ = HI.ticker_history("AAPL", days=7, history_root=str(hist_root))     # window from latest date
    assert list(df7.index) == ["2026-12-03", "2026-12-10"]
    dfs, *_ = HI.ticker_history("AAPL", since="2026-12-02", until="2026-12-03", history_root=str(hist_root))
    assert list(dfs.index) == ["2026-12-02", "2026-12-03"]


def test_etf_history_detected(hist_root):
    df, market, etf, t = HI.ticker_history("QQQ", history_root=str(hist_root))
    assert etf and list(df["event"]) == ["First rating", "Upgrade"]
    assert "holdings_grade" in df.columns and df.iloc[1]["changed_grades"] == "momentum C->B"


def test_rating_changes_and_summary(hist_root):
    ch = HI.rating_changes("us", days=None, history_root=str(hist_root))
    got = {(r.date, r.ticker, r.event) for r in ch.itertuples()}
    assert got == {("2026-12-02", "AAPL", "Upgrade"), ("2026-12-02", "MSFT", "Downgrade"),
                   ("2026-12-10", "AAPL", "Downgrade")}
    assert list(ch["date"])[0] == "2026-12-10"                               # newest first
    summ = HI.rating_summary("us", history_root=str(hist_root))
    assert summ.loc["2026-12-03", "Buy"] == 2 and summ.loc["2026-12-03", "Hold"] == 1


def test_site_history_files(hist_root, tmp_path):
    out = tmp_path / "site_hist"
    assert HI.write_site_history("us", False, str(out), history_root=str(hist_root)) == 3
    js = (out / "us" / "AAPL.js").read_text()
    assert js.startswith('window.QR_HIST=window.QR_HIST||{};window.QR_HIST["us:AAPL"]=')
    p = json.loads(js.split("=", 2)[2].rstrip(";\n"))
    assert p["dates"] == ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-10"]
    assert p["r"] == ["Hold", "Buy", "Buy", "Hold"] and p["g"][1] == "C,C,A,A-,B"
    n = json.loads((out / "us" / "NVDA.js").read_text().split("=", 2)[2].rstrip(";\n"))
    assert n["sc"] == [None, None, 3.0, None]                               # gaps stay aligned to dates
    assert HI.write_site_history("us", True, str(out), history_root=str(hist_root)) == 1


def test_cli_history(hist_root, capsys, monkeypatch):
    monkeypatch.setattr(HI, "default_root", lambda: str(hist_root))
    cli(["history", "AAPL", "--all", "--changes-only"])
    out = capsys.readouterr().out
    assert "AAPL (United States stock)" in out and "Upgrade" in out and "Downgrade" in out
    assert "1 upgrade(s), 1 downgrade(s)" in out
    cli(["history", "--market", "us", "--all"])
    out = capsys.readouterr().out
    assert "1 upgrade(s), 2 downgrade(s)" in out and "MSFT" in out
    cli(["history", "--market", "us", "--summary", "--all"])
    assert "avg_score" in capsys.readouterr().out


def test_build_site_writes_history_files(tmp_path):
    out, hist, site = tmp_path / "out", tmp_path / "hist", tmp_path / "site"
    for d in ("2026-12-10", "2026-12-11"):
        E.run_nightly("in", offline=True, as_of=d, limit=15, out_root=str(out), history_root=str(hist))
    W.build_site(str(site), markets=["in"], out_root=str(out), history_root=str(hist))
    files = list((site / "data" / "hist" / "in").glob("*.js"))
    assert len(files) >= 15 and (site / "data" / "hist" / "in_etf").exists()
