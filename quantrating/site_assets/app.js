/* Quant Ratings static site – vanilla JS, no dependencies. */
(function () {
  "use strict";
  var RC = {"Strong Buy": "var(--sb)", "Buy": "var(--b)", "Hold": "var(--h)", "Sell": "var(--s)",
            "Strong Sell": "var(--ss)", "Not Rated": "var(--nr)"};
  var RATINGS = ["Strong Buy", "Buy", "Hold", "Sell", "Strong Sell"];
  var GRADES = ["F", "D-", "D", "D+", "C-", "C", "C+", "B-", "B", "B+", "A-", "A", "A+"];
  var FNAMES = {value: "Value", growth: "Growth", profitability: "Profitability",
                momentum: "Momentum", revisions: "EPS Revisions",
                /* NEW: ETF factors */
                expenses: "Expenses", dividends: "Dividends", risk: "Risk", liquidity: "Liquidity",
                holdings: "Holdings quant"};
  var MLABEL = {
    pe_fwd: "P/E (forward)", pe_ttm: "P/E (TTM)", peg: "PEG ratio", ev_ebitda: "EV / EBITDA",
    ev_sales: "EV / Sales", ps_ttm: "Price / Sales", pb: "Price / Book", p_fcf: "Price / FCF",
    rev_growth_yoy: "Revenue growth YoY", eps_growth_yoy: "EPS growth YoY",
    rev_growth_fwd: "Revenue growth (next FY est.)", eps_growth_fwd: "EPS growth (next FY est.)",
    rev_cagr_3y: "Revenue CAGR 3y", ebitda_growth_yoy: "EBITDA growth YoY",
    gross_margin: "Gross margin", ebitda_margin: "EBITDA margin", op_margin: "Operating margin",
    net_margin: "Net margin", roe: "Return on equity", roa: "Return on assets", fcf_margin: "FCF margin",
    ret_1m: "1M return vs index", ret_3m: "3M return vs index", ret_6m: "6M return vs index",
    ret_9m: "9M return vs index", ret_12m: "12M return vs index", ret_12m_ex1m: "12-1M return vs index",
    px_vs_sma50: "Price vs 50-day avg", px_vs_sma200: "Price vs 200-day avg",
    eps_up_down_30d: "Net EPS revisions (30d)", eps_chg_fy1_90d: "FY1 EPS est. change (90d)",
    eps_chg_fy2_90d: "FY2 EPS est. change (90d)", eps_chg_q1_30d: "Qtr EPS est. change (30d)",
    rev_chg_fy1: "Revenue growth acceleration (est.)",
    /* NEW: ETF metrics */
    expense_ratio: "Expense ratio", div_yield: "Distribution yield", vol_1y: "Volatility (1y)",
    max_dd_1y: "Max drawdown (1y)", beta_3y: "Beta (3y)", log_aum: "Assets (log10 $)",
    log_dollar_volume: "Avg daily $ volume (log10)", holdings_score: "Holdings avg quant score"
  };
  /* NEW: table columns for stocks and for ETFs */
  var COLS = {
    stocks: [["t", "Stock"], ["s", "Sector", "hide-sm"], ["px", "Price", "num hide-sm"], ["sc", "Score", "num"],
             ["r", "Rating"], ["dlt", "Δ 1d", "num hide-sm"], ["d", "Days", "num hide-sm"],
             ["g0", "Val", "gh", "Value"], ["g1", "Gro", "gh", "Growth"], ["g2", "Pro", "gh", "Profitability"],
             ["g3", "Mom", "gh", "Momentum"], ["g4", "Rev", "gh", "EPS Revisions"]],
    etfs: [["t", "ETF"], ["c", "Category", "hide-sm"], ["px", "Price", "num hide-sm"], ["sc", "Score", "num"],
           ["r", "Rating"], ["dlt", "Δ 1d", "num hide-sm"], ["er", "Exp.", "num hide-sm"], ["dy", "Yield", "num hide-sm"],
           ["g0", "Mom", "gh", "Momentum"], ["g1", "Exp", "gh", "Expenses"], ["g2", "Div", "gh", "Dividends"],
           ["g3", "Risk", "gh", "Risk"], ["g4", "Liq", "gh", "Liquidity"], ["g5", "Hold", "gh", "Holdings quant score"]]
  };
  var PAGE = 100;
  var S = {market: null, kind: "stocks", index: "", tab: "all", q: "", sector: "", rating: "", sortK: "sc", asc: false, shown: PAGE};

  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
    return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]; }); }
  function gcol(g) { var i = GRADES.indexOf(g); return i < 0 ? "#b8c0c8" : "hsl(" + Math.round(i / 12 * 130) + ",55%,40%)"; }
  function chip(g) { return '<span class="g" style="background:' + gcol(g) + '">' + esc(g) + "</span>"; }
  function badge(r) { return '<span class="badge" style="background:' + (RC[r] || RC["Not Rated"]) + '">' + esc(r) + "</span>"; }
  function fmtNum(v, d) { return v == null ? "–" : Number(v).toLocaleString(undefined, {minimumFractionDigits: d, maximumFractionDigits: d}); }
  function fmtCap(v, cur) {
    if (v == null) return "–";
    if (cur === "INR") { return "₹" + fmtNum(v / 1e7, 0) + " Cr"; }
    var u = [[1e12, "T"], [1e9, "B"], [1e6, "M"]];
    for (var i = 0; i < u.length; i++) if (v >= u[i][0]) return "$" + (v / u[i][0]).toFixed(1) + u[i][1];
    return "$" + fmtNum(v, 0);
  }
  function fmtMetric(k, v, f) {
    if (v === "neg") return "negative";
    if (v == null) return "–";
    if (f === "value") return Number(v).toFixed(1) + "x";
    if (k === "eps_up_down_30d" || k === "beta_3y" || k === "log_aum" || k === "log_dollar_volume" || k === "holdings_score") return Number(v).toFixed(2);
    if (k === "expense_ratio") return (v * 100).toFixed(2) + "%";
    return (v * 100).toFixed(1) + "%";
  }
  function key() { return S.kind === "etfs" ? S.market + "_etf" : S.market; }   /* NEW */
  function data() { return window.QR && window.QR[key()]; }                     /* CHANGED */
  function hasEtf(m) { return (window.QR_ETF || []).indexOf(m) >= 0; }

  /* ---------- loading ---------- */
  function loadMarket(m, cb) {
    if (window.QR && window.QR[m]) return cb();
    var s = document.createElement("script");
    s.src = "data/" + m + ".js?v=" + encodeURIComponent(window.QR_BUILT || "");
    s.onload = cb;
    s.onerror = function () { $("asof").textContent = "Could not load data for " + m + "."; };
    document.body.appendChild(s);
  }

  function setMarket(m, kind) {                                       /* CHANGED: stocks or ETFs */
    S.market = m; S.sector = ""; S.rating = ""; S.index = ""; S.shown = PAGE;
    S.kind = (kind === "etfs" && hasEtf(m)) ? "etfs" : "stocks";
    if (S.kind === "etfs" && S.sortK[0] === "g") S.sortK = "sc";
    Array.prototype.forEach.call($("markets").children, function (b) { b.classList.toggle("on", b.dataset.m === m); });
    Array.prototype.forEach.call($("kinds").children, function (b) {
      b.classList.toggle("on", b.dataset.k === S.kind);
      b.disabled = b.dataset.k === "etfs" && !hasEtf(m);
    });
    buildHead();
    loadMarket(key(), function () { initMarket(); render(); openFromHash(); });
  }

  function buildHead() {                                              /* NEW */
    $("thead").innerHTML = COLS[S.kind].map(function (c) {
      return '<th data-k="' + c[0] + '"' + (c[2] ? ' class="' + c[2] + '"' : "") + (c[3] ? ' title="' + c[3] + '"' : "") + ">" + c[1] + "</th>";
    }).join("");
    Array.prototype.forEach.call(document.querySelectorAll("#tbl th"), function (th) {
      th.onclick = function () { var k = th.dataset.k; if (S.sortK === k) S.asc = !S.asc; else { S.sortK = k; S.asc = (k === "t" || k === "s" || k === "c" || k === "er"); } render(); };
    });
  }

  function initMarket() {
    var d = data(), meta = d.meta;
    var etf = S.kind === "etfs";                                         /* CHANGED: ETF view */
    $("title").textContent = "Quant Ratings · " + meta.name + (etf ? " · ETFs" : "");
    $("asof").innerHTML = "Data as of <b>" + esc(meta.as_of) + "</b> · " + d.rows.length + (etf ? " ETFs" : " stocks") + " · momentum vs " +
      esc(meta.benchmark) + " · source: " + esc(meta.source);
    var secs = {}; d.rows.forEach(function (r) { secs[etf ? r.c : r.s] = 1; });
    $("sector").innerHTML = '<option value="">' + (etf ? "All categories" : "All sectors") + "</option>" + Object.keys(secs).sort().map(function (s) {
      return "<option>" + esc(s) + "</option>"; }).join("");
    var tags = {}; if (!etf) d.rows.forEach(function (r) { (r.x || "").split(";").forEach(function (x) { if (x) tags[x] = (tags[x] || 0) + 1; }); });
    var names = window.QR_INDEX_NAMES || {};
    $("index").innerHTML = '<option value="">All indices</option>' + Object.keys(tags).sort().map(function (x) {
      return '<option value="' + esc(x) + '">' + esc(names[x] || x) + " (" + tags[x] + ")</option>"; }).join("");
    $("index").style.display = Object.keys(tags).length > 1 ? "" : "none";
    $("tabs").children[0].textContent = etf ? "All ETFs" : "All stocks";
    $("rating").value = "";
    d.rows.forEach(function (r) { r.dlt = (r.sc != null && r.ps != null) ? +(r.sc - r.ps).toFixed(2) : null; });
    var cnt = {}; d.rows.forEach(function (r) { cnt[r.r] = (cnt[r.r] || 0) + 1; });
    $("dist").innerHTML = RATINGS.map(function (r) {
      return '<button data-r="' + r + '" style="background:' + RC[r] + '"><b>' + (cnt[r] || 0) + "</b>" + r + "</button>"; }).join("");
    Array.prototype.forEach.call($("dist").children, function (b) {
      b.onclick = function () { S.rating = S.rating === b.dataset.r ? "" : b.dataset.r; $("rating").value = S.rating; S.shown = PAGE; render(); };
    });
  }

  /* ---------- table ---------- */
  function rowsForView() {
    var d = data(), q = S.q.toLowerCase();
    var rows = d.rows.filter(function (r) {
      if (S.sector && (S.kind === "etfs" ? r.c : r.s) !== S.sector) return false;     /* CHANGED */
      if (S.index && (r.x || "").split(";").indexOf(S.index) < 0) return false;      /* NEW */
      if (S.rating && r.r !== S.rating) return false;
      if (q && r.t.toLowerCase().indexOf(q) < 0 && r.n.toLowerCase().indexOf(q) < 0 &&
          (r.c || "").toLowerCase().indexOf(q) < 0) return false;
      if (S.tab === "top") return r.r === "Strong Buy";
      if (S.tab === "changes") return r.pr && r.pr !== r.r;
      return true;
    });
    var k = S.sortK, dir = S.asc ? 1 : -1;
    rows.sort(function (a, b) {
      var va, vb;
      if (k[0] === "g" && k.length === 2) { va = GRADES.indexOf(a.g[+k[1]]); vb = GRADES.indexOf(b.g[+k[1]]); }
      else if (k === "r") { va = -RATINGS.indexOf(a.r); vb = -RATINGS.indexOf(b.r); if (a.r === "Not Rated") va = -99; if (b.r === "Not Rated") vb = -99; }
      else { va = a[k]; vb = b[k]; }
      if (va == null && vb == null) return 0; if (va == null) return 1; if (vb == null) return -1;
      if (typeof va === "string") return dir * va.localeCompare(vb);
      return dir * (va - vb);
    });
    return rows;
  }

  function render() {
    var d = data(); if (!d) return;
    var rows = rowsForView(), cur = d.meta.currency;
    $("count").textContent = rows.length + " stock" + (rows.length === 1 ? "" : "s");
    var html = rows.slice(0, S.shown).map(function (r) {
      var dl = r.dlt == null ? "–" : '<span class="' + (r.dlt > 0 ? "up" : r.dlt < 0 ? "down" : "") + '">' + (r.dlt > 0 ? "+" : "") + r.dlt.toFixed(2) + "</span>";
      var ch = (r.pr && r.pr !== r.r) ? ' <small>from ' + esc(r.pr) + "</small>" : "";
      if (S.kind === "etfs") {                                          /* NEW: ETF row */
        return '<tr data-t="' + esc(r.t) + '"><td><span class="tk">' + esc(r.t.replace(/\.NS$/, "")) + '</span><span class="nm">' + esc(r.n) + "</span></td>" +
          '<td class="hide-sm">' + esc(r.c) + '</td><td class="num hide-sm">' + (cur === "INR" ? "₹" : "$") + fmtNum(r.px, 2) + "</td>" +
          '<td class="num"><b>' + (r.sc == null ? "–" : r.sc.toFixed(2)) + "</b></td><td>" + badge(r.r) + ch + "</td>" +
          '<td class="num hide-sm">' + dl + '</td><td class="num hide-sm">' + (r.er == null ? "–" : (r.er * 100).toFixed(2) + "%") +
          '</td><td class="num hide-sm">' + (r.dy == null ? "–" : (r.dy * 100).toFixed(2) + "%") + "</td>" +
          r.g.map(function (g) { return '<td class="gc">' + chip(g) + "</td>"; }).join("") + "</tr>";
      }
      var ix = (r.x || "").indexOf("NDX100") >= 0 ? '<span class="ix" title="Nasdaq-100 member">NDX</span>' : "";
      return '<tr data-t="' + esc(r.t) + '"><td><span class="tk">' + esc(r.t.replace(/\.NS$/, "")) + "</span>" + ix + '<span class="nm">' + esc(r.n) + "</span></td>" +
        '<td class="hide-sm">' + esc(r.s) + '</td><td class="num hide-sm">' + (cur === "INR" ? "₹" : "$") + fmtNum(r.px, 2) + "</td>" +
        '<td class="num"><b>' + (r.sc == null ? "–" : r.sc.toFixed(2)) + "</b></td><td>" + badge(r.r) + ch + "</td>" +
        '<td class="num hide-sm">' + dl + '</td><td class="num hide-sm">' + (r.d || "–") + "</td>" +
        r.g.map(function (g) { return '<td class="gc">' + chip(g) + "</td>"; }).join("") + "</tr>";
    }).join("");
    document.querySelector("#tbl tbody").innerHTML = html || '<tr><td colspan="14" class="empty">Nothing matches.</td></tr>';
    $("more").parentNode.style.display = rows.length > S.shown ? "" : "none";
    Array.prototype.forEach.call(document.querySelectorAll("#tbl th"), function (th) {
      th.classList.toggle("sorted", th.dataset.k === S.sortK); th.classList.toggle("asc", th.dataset.k === S.sortK && S.asc);
    });
    Array.prototype.forEach.call(document.querySelectorAll("#dist button"), function (b) {
      b.classList.toggle("dim", !!S.rating && S.rating !== b.dataset.r);
    });
  }

  /* ---------- detail drawer ---------- */
  function sparkline(dates, vals) {
    var pts = []; vals.forEach(function (v, i) { if (v != null) pts.push([i, v]); });
    if (pts.length < 2) return '<p class="sub">Score history appears after two or more daily runs.</p>';
    var W = 580, H = 150, P = 26, n = Math.max(vals.length - 1, 1);
    function x(i) { return P + (W - 2 * P) * i / n; } function y(v) { return H - P - (H - 2 * P) * (v - 1) / 4; }
    var bands = [[4.5, 5, "--sb"], [3.5, 4.5, "--b"], [2.5, 3.5, "--h"], [1.5, 2.5, "--s"], [1, 1.5, "--ss"]].map(function (b) {
      return '<rect x="' + P + '" y="' + y(b[1]) + '" width="' + (W - 2 * P) + '" height="' + (y(b[0]) - y(b[1])) + '" fill="var(' + b[2] + ')" opacity=".08"/>'; }).join("");
    var path = pts.map(function (p, i) { return (i ? "L" : "M") + x(p[0]).toFixed(1) + "," + y(p[1]).toFixed(1); }).join("");
    var last = pts[pts.length - 1];
    return '<svg class="chart" viewBox="0 0 ' + W + " " + H + '" width="100%">' + bands +
      [1, 2, 3, 4, 5].map(function (v) { return '<text x="4" y="' + (y(v) + 4) + '" font-size="10" fill="#5d6b78">' + v + "</text>"; }).join("") +
      '<path d="' + path + '" fill="none" stroke="#0b6e4f" stroke-width="2"/>' +
      '<circle cx="' + x(last[0]) + '" cy="' + y(last[1]) + '" r="3.5" fill="#0b6e4f"/>' +
      '<text x="' + P + '" y="' + (H - 6) + '" font-size="10" fill="#5d6b78">' + esc(dates[0]) + "</text>" +
      '<text x="' + (W - P) + '" y="' + (H - 6) + '" font-size="10" fill="#5d6b78" text-anchor="end">' + esc(dates[dates.length - 1]) + "</text></svg>";
  }

  function openDetail(t) {
    var d = data(); if (!d) return;
    var r = d.rows.filter(function (x) { return x.t === t; })[0]; if (!r) return;
    if (S.kind === "etfs") return openEtfDetail(d, r);                  /* NEW */
    var cur = d.meta.currency, fs = d.factors;
    var fcards = fs.map(function (f, i) {
      var p = r.fp[i];
      return '<div class="fcard"><div class="lbl">' + FNAMES[f] + "</div>" + chip(r.g[i]) +
        '<div class="pbar"><i style="width:' + (p == null ? 0 : p) + '%"></i></div><small>' + (p == null ? "–" : Math.round(p) + " pct") + "</small></div>";
    }).join("");
    var mrows = "", lastF = "";
    d.metrics.forEach(function (m, i) {
      var f = d.metric_factor[i];
      if (f !== lastF) { mrows += '<tr class="fh"><td colspan="3">' + FNAMES[f] + " " + chip(r.g[fs.indexOf(f)]) + "</td></tr>"; lastF = f; }
      var p = r.mp[i];
      mrows += "<tr><td>" + esc(MLABEL[m] || m) + "</td><td>" + fmtMetric(m, r.m[i], f) + "</td><td>" +
        (p == null ? "–" : '<span class="pbar"><i style="width:' + p + '%"></i></span> ' + p) + "</td></tr>";
    });
    var prev = r.ps == null ? "" : ' <span class="sub">prev ' + r.ps.toFixed(2) + (r.pr && r.pr !== r.r ? " (" + esc(r.pr) + ")" : "") + "</span>";
    $("detail").innerHTML =
      '<div class="d-head"><h2>' + esc(r.t) + " · " + esc(r.n) + '</h2><div class="meta">' + esc(r.s) + (r.i ? " · " + esc(r.i) : "") +
      " · price " + (cur === "INR" ? "₹" : "$") + fmtNum(r.px, 2) + " · mkt cap " + fmtCap(r.mc, cur) + "</div></div>" +
      '<div class="d-score"><span class="big">' + (r.sc == null ? "–" : r.sc.toFixed(2)) + "</span>" + badge(r.r) + prev +
      (r.d ? ' <span class="sub">· ' + r.d + " day(s) at this rating</span>" : "") + "</div>" +
      (r.cap ? '<div class="capnote">Held at Hold by the weakest-link rule: <b>' + esc(r.cap) + "</b>.</div>" : "") +
      '<div class="fgrid">' + fcards + "</div>" +
      "<h3>Score history</h3>" + sparkline(d.hist.dates, d.hist.scores[r.t] || []) +
      "<h3>Metrics</h3><p class=\"sub\">Percentile = 75% vs. sector peers + 25% vs. the whole market (100 = best).</p>" +
      '<table class="mt"><tr><th>Metric</th><th>Value</th><th>Percentile</th></tr>' + mrows + "</table>";
    showDrawer(t);
  }

  function showDrawer(t) {                                             /* NEW (shared) */
    $("drawer").classList.add("open"); $("shade").classList.add("open"); $("drawer").setAttribute("aria-hidden", "false");
    var h = "#" + hashKey() + "/" + t;
    if (location.hash !== h) history.replaceState(null, "", h);
  }
  function hashKey() { return S.kind === "etfs" ? S.market + "-etf" : S.market; }   /* NEW */

  function openEtfDetail(d, r) {                                       /* NEW: ETF drawer */
    var cur = d.meta.currency, fs = d.factors;
    var fcards = fs.map(function (f, i) {
      var p = r.fp[i];
      return '<div class="fcard"><div class="lbl">' + FNAMES[f] + "</div>" + chip(r.g[i]) +
        '<div class="pbar"><i style="width:' + (p == null ? 0 : p) + '%"></i></div><small>' + (p == null ? "–" : Math.round(p) + " pct") + "</small></div>";
    }).join("");
    var hrows = (r.h || []).map(function (x) {
      var mk = /\.(NS|BO)$/.test(x[0]) ? "in" : "us";
      return '<tr class="go" data-m="' + mk + '" data-t="' + esc(x[0]) + '"><td><b>' + esc(x[0].replace(/\.NS$/, "")) + "</b></td><td>" +
        (x[1] * 100).toFixed(2) + "%</td><td>" + (x[2] == null ? "–" : x[2].toFixed(2)) + "</td><td>" + (x[3] ? badge(x[3]) : '<span class="sub">not rated</span>') + "</td></tr>";
    }).join("");
    var mrows = "", lastF = "";
    d.metrics.forEach(function (m, i) {
      var f = d.metric_factor[i];
      if (f !== lastF) { mrows += '<tr class="fh"><td colspan="3">' + FNAMES[f] + " " + chip(r.g[fs.indexOf(f)]) + "</td></tr>"; lastF = f; }
      var p = r.mp[i];
      mrows += "<tr><td>" + esc(MLABEL[m] || m) + "</td><td>" + fmtMetric(m, r.m[i], f) + "</td><td>" +
        (p == null ? "–" : '<span class="pbar"><i style="width:' + p + '%"></i></span> ' + p) + "</td></tr>";
    });
    var rule = {none: "no stock holdings", yahoo: "top holdings reported by Yahoo Finance"}[r.hr] || r.hr;
    $("detail").innerHTML =
      '<div class="d-head"><h2>' + esc(r.t) + " · " + esc(r.n) + '</h2><div class="meta">' + esc(r.c) +
      " · price " + (cur === "INR" ? "₹" : "$") + fmtNum(r.px, 2) + " · assets " + fmtCap(r.aum, cur) +
      " · expense " + (r.er == null ? "–" : (r.er * 100).toFixed(2) + "%") + " · yield " + (r.dy == null ? "–" : (r.dy * 100).toFixed(2) + "%") + "</div></div>" +
      '<div class="d-score"><span class="big">' + (r.sc == null ? "–" : r.sc.toFixed(2)) + "</span>" + badge(r.r) +
      (r.ps == null ? "" : ' <span class="sub">prev ' + r.ps.toFixed(2) + "</span>") + "</div>" +
      '<div class="fgrid" style="grid-template-columns:repeat(6,1fr)">' + fcards + "</div>" +
      "<h3>Holdings quant</h3><p class=\"sub\">Weighted average Quant Score of the holdings: <b>" + (r.hs == null ? "–" : r.hs.toFixed(2)) +
      "</b> · " + (r.hc == null ? 0 : Math.round(r.hc * 100)) + "% of weight rated · " + r.hn + " holdings (" + esc(rule) + "). Click a holding to open its rating.</p>" +
      (hrows ? '<table class="ht"><tr><th>Holding</th><th>Weight</th><th>Score</th><th>Rating</th></tr>' + hrows + "</table>" : "") +
      "<h3>Score history</h3>" + sparkline(d.hist.dates, d.hist.scores[r.t] || []) +
      "<h3>Metrics</h3><p class=\"sub\">Percentile vs. the other ETFs of this market (100 = best).</p>" +
      '<table class="mt"><tr><th>Metric</th><th>Value</th><th>Percentile</th></tr>' + mrows + "</table>";
    Array.prototype.forEach.call(document.querySelectorAll("#detail tr.go"), function (tr) {
      tr.onclick = function () {
        var m = tr.dataset.m, t = tr.dataset.t;
        if ((window.QR_MARKETS || []).indexOf(m) < 0) return;
        history.replaceState(null, "", "#" + m + "/" + t);
        closeDrawerOnly(); setMarket(m, "stocks");
      };
    });
    showDrawer(r.t);
  }
  function closeDrawerOnly() { $("drawer").classList.remove("open"); $("shade").classList.remove("open"); }
  function closeDetail() {
    $("drawer").classList.remove("open"); $("shade").classList.remove("open"); $("drawer").setAttribute("aria-hidden", "true");
    history.replaceState(null, "", "#" + hashKey());
  }
  function openFromHash() {
    var h = location.hash.replace("#", "").split("/");
    if (h[1]) openDetail(decodeURIComponent(h[1]));
  }
  function parseHash() {                                               /* NEW: #us, #us-etf, #in-etf/NIFTYBEES.NS */
    var h = location.hash.replace("#", "").split("/")[0].split("-");
    return {m: h[0], kind: h[1] === "etf" ? "etfs" : "stocks"};
  }

  /* ---------- wiring ---------- */
  function init() {
    var ms = window.QR_MARKETS || [];
    var NAMES = {us: "🇺🇸 US", "in": "🇮🇳 India"};
    $("markets").innerHTML = ms.map(function (m) { return '<button data-m="' + m + '">' + (NAMES[m] || m) + "</button>"; }).join("");
    Array.prototype.forEach.call($("markets").children, function (b) { b.onclick = function () { history.replaceState(null, "", "#" + b.dataset.m + (S.kind === "etfs" && hasEtf(b.dataset.m) ? "-etf" : "")); setMarket(b.dataset.m, S.kind); }; });
    Array.prototype.forEach.call($("kinds").children, function (b) {     /* NEW */
      b.onclick = function () { if (b.disabled) return; history.replaceState(null, "", "#" + S.market + (b.dataset.k === "etfs" ? "-etf" : "")); setMarket(S.market, b.dataset.k); };
    });
    $("index").onchange = function () { S.index = this.value; S.shown = PAGE; render(); };   /* NEW */
    $("built").textContent = window.QR_BUILT ? "Site built " + window.QR_BUILT : "";
    $("q").oninput = function () { S.q = this.value; S.shown = PAGE; render(); };
    $("sector").onchange = function () { S.sector = this.value; S.shown = PAGE; render(); };
    $("rating").onchange = function () { S.rating = this.value; S.shown = PAGE; render(); };
    $("more").onclick = function () { S.shown += PAGE; render(); };
    Array.prototype.forEach.call($("tabs").children, function (b) {
      b.onclick = function () { S.tab = b.dataset.tab; S.shown = PAGE;
        Array.prototype.forEach.call($("tabs").children, function (x) { x.classList.toggle("on", x === b); }); render(); };
    });
    document.querySelector("#tbl tbody").onclick = function (e) { var tr = e.target.closest("tr[data-t]"); if (tr) openDetail(tr.dataset.t); };
    $("close").onclick = closeDetail; $("shade").onclick = closeDetail;
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") closeDetail(); });
    if (!ms.length) { $("asof").textContent = "No data yet – run the nightly job."; return; }
    var ph = parseHash();                                                /* CHANGED */
    setMarket(ms.indexOf(ph.m) >= 0 ? ph.m : ms[0], ph.kind);
  }
  document.addEventListener("DOMContentLoaded", init);
})();
