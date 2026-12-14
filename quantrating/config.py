"""Model configuration: factors, weights, grade cut-offs, markets and sector maps."""
import os

PKG_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(PKG_DIR)
CACHE_DIR = os.environ.get("QR_CACHE_DIR", os.path.join(ROOT, ".cache"))
TD = 252

# ---------------------------------------------------------------------------
# Factors: metric -> +1 (higher is better) / -1 (lower is better)
# ---------------------------------------------------------------------------
FACTORS = {
    "value": {
        "pe_fwd": -1, "pe_ttm": -1, "peg": -1, "ev_ebitda": -1,
        "ev_sales": -1, "ps_ttm": -1, "pb": -1, "p_fcf": -1,
    },
    "growth": {
        "rev_growth_yoy": +1, "eps_growth_yoy": +1, "rev_growth_fwd": +1,
        "eps_growth_fwd": +1, "rev_cagr_3y": +1, "ebitda_growth_yoy": +1,
    },
    "profitability": {
        "gross_margin": +1, "ebitda_margin": +1, "op_margin": +1,
        "net_margin": +1, "roe": +1, "roa": +1, "fcf_margin": +1,
    },
    "momentum": {
        "ret_1m": +1, "ret_3m": +1, "ret_6m": +1, "ret_9m": +1,
        "ret_12m": +1, "ret_12m_ex1m": +1, "px_vs_sma50": +1, "px_vs_sma200": +1,
    },
    "revisions": {
        "eps_up_down_30d": +1, "eps_chg_fy1_90d": +1, "eps_chg_fy2_90d": +1,
        "eps_chg_q1_30d": +1, "rev_chg_fy1": +1,
    },
}
FACTOR_NAMES = list(FACTORS)
ALL_METRICS = [m for ms in FACTORS.values() for m in ms]
# Multiples where a value <= 0 means losses (worst), not "cheap".
NEG_IS_WORST = {"pe_fwd", "pe_ttm", "peg", "ev_ebitda", "p_fcf"}

WEIGHTS = {"value": 0.15, "growth": 0.15, "profitability": 0.20,
           "momentum": 0.25, "revisions": 0.25}

# Percentile of a metric = SECTOR_WEIGHT * sector percentile
#                        + (1 - SECTOR_WEIGHT) * whole-market percentile
SECTOR_WEIGHT = 0.75
MIN_SECTOR_SIZE = 8          # smaller sector groups lean on the market percentile
MIN_METRIC_SHARE = 0.4       # a factor needs >= 40% of its metrics
MIN_FACTORS = 3              # a stock needs >= 3 graded factors to be rated
RISK_PENALTY = 4.0           # composite points for the most volatile stock in its sector
SIZE_TILT = 2.0              # composite points for the largest stock in the market
SCORE_K = 0.78               # quant score = 3 + 2 * tanh(SCORE_K * z(composite))
                             # -> z >= 1.25 (top ~10%) is Strong Buy, |z| < 0.33 is Hold

GRADE_CUTS = [(97, "A+"), (90, "A"), (83, "A-"), (75, "B+"), (65, "B"),
              (55, "B-"), (45, "C+"), (35, "C"), (25, "C-"), (15, "D+"),
              (8, "D"), (3, "D-"), (0, "F")]
GRADE_ORDER = [g for _, g in GRADE_CUTS][::-1]          # F .. A+
# Seeking Alpha's published "weakest link" rule -> capped at Hold.
CAP_RULES = {"growth": "D+", "momentum": "D+", "revisions": "D+",
             "value": "D-", "profitability": "D-"}
HOLD_CAP = 3.49
RATING_BANDS = [(4.5, "Strong Buy"), (3.5, "Buy"), (2.5, "Hold"),
                (1.5, "Sell"), (0.0, "Strong Sell")]
RATINGS = ["Strong Buy", "Buy", "Hold", "Sell", "Strong Sell"]

# ---------------------------------------------------------------------------
# Markets
# ---------------------------------------------------------------------------
MARKETS = {
    "us": {
        "name": "United States", "benchmark": "SPY", "benchmark_name": "S&P 500 (SPY)",
        "universe": os.path.join(ROOT, "universes", "us_sp500.csv"),
        "currency": "USD", "require_analysts": True,
        "universe_url": "https://raw.githubusercontent.com/datasets/"
                        "s-and-p-500-companies/main/data/constituents.csv",
    },
    "in": {
        "name": "India (NSE)", "benchmark": "^NSEI", "benchmark_name": "Nifty 50",
        "universe": os.path.join(ROOT, "universes", "in_nifty.csv"),
        "currency": "INR", "require_analysts": False,
        "universe_url": "https://niftyindices.com/IndexConstituent/ind_nifty500list.csv",
    },
}

# Canonical 11 sectors (GICS names). Yahoo sector keys and NSE industries map here.
SECTORS = ["Communication Services", "Consumer Discretionary", "Consumer Staples",
           "Energy", "Financials", "Health Care", "Industrials",
           "Information Technology", "Materials", "Real Estate", "Utilities"]
YAHOO_SECTOR_MAP = {
    "technology": "Information Technology",
    "communication-services": "Communication Services",
    "consumer-cyclical": "Consumer Discretionary",
    "consumer-defensive": "Consumer Staples",
    "financial-services": "Financials",
    "healthcare": "Health Care",
    "industrials": "Industrials",
    "basic-materials": "Materials",
    "real-estate": "Real Estate",
    "utilities": "Utilities",
    "energy": "Energy",
}
NSE_INDUSTRY_MAP = {
    "Financial Services": "Financials",
    "Information Technology": "Information Technology",
    "Fast Moving Consumer Goods": "Consumer Staples",
    "Healthcare": "Health Care",
    "Automobile and Auto Components": "Consumer Discretionary",
    "Capital Goods": "Industrials",
    "Oil Gas & Consumable Fuels": "Energy",
    "Power": "Utilities",
    "Metals & Mining": "Materials",
    "Chemicals": "Materials",
    "Construction": "Industrials",
    "Construction Materials": "Materials",
    "Consumer Durables": "Consumer Discretionary",
    "Consumer Services": "Consumer Discretionary",
    "Realty": "Real Estate",
    "Telecommunication": "Communication Services",
    "Media Entertainment & Publication": "Communication Services",
    "Textiles": "Consumer Discretionary",
    "Services": "Industrials",
    "Diversified": "Industrials",
    "Forest Materials": "Materials",
}

INFO_KEYS = [
    "shortName", "longName", "quoteType", "sector", "sectorKey", "industry",
    "marketCap", "currentPrice", "currency", "forwardPE", "trailingPE", "pegRatio",
    "trailingPegRatio", "enterpriseToEbitda", "enterpriseToRevenue",
    "priceToSalesTrailing12Months", "priceToBook", "freeCashflow",
    "operatingCashflow", "totalRevenue", "ebitda", "revenueGrowth", "earningsGrowth",
    "earningsQuarterlyGrowth", "grossMargins", "ebitdaMargins", "operatingMargins",
    "profitMargins", "returnOnEquity", "returnOnAssets", "beta",
    "numberOfAnalystOpinions", "recommendationMean", "dividendYield",
]


def market_of(ticker):
    t = ticker.upper()
    return "in" if t.endswith(".NS") or t.endswith(".BO") else "us"


def normalize_ticker(ticker, market=None):
    t = ticker.strip().upper()
    if t.endswith(".NS") or t.endswith(".BO"):
        return t
    if market == "in":
        return t + ".NS"
    return t.replace(".", "-")           # BRK.B -> BRK-B (Yahoo style)
