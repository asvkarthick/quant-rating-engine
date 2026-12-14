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
