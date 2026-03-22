import duckdb
import json
import anthropic
from datetime import datetime
from html import escape

SECTOR_MAP = {
    "AAPL": "Technology", "TSLA": "Technology", "NVDA": "Technology", "MSFT": "Technology",
    "AMZN": "Technology", "META": "Technology", "GOOGL": "Technology", "AMD": "Technology", "PLTR": "Technology",
    "COP": "Energy", "EQT": "Energy", "VST": "Energy",
    "CAT": "Industrials", "GEV": "Industrials", "PWR": "Industrials",
    "LLY": "Healthcare", "UNH": "Healthcare", "ISRG": "Healthcare",
    "WMT": "Defensive", "COST": "Defensive", "PG": "Defensive",
    "XLU": "Utilities", "NEE": "Utilities", "VNQ": "Real Estate"
}

SECTOR_ORDER = ["Technology", "Energy", "Industrials", "Healthcare", "Defensive", "Utilities", "Real Estate"]

def safe_float(value, default=0.0):
    try:
        return float(value)
    except Exception:
        return default

def accuracy_class(acc):
    if acc >= 65:
        return "acc-good"
    if acc >= 50:
        return "acc-mid"
    return "acc-bad"

def signal_class(signal):
    if "STRONG BUY" in signal:
        return "sig-strong-buy"
    if "MODERATE BUY" in signal:
        return "sig-buy"
    if "STRONG SELL" in signal:
        return "sig-strong-sell"
    if "MODERATE SELL" in signal:
        return "sig-sell"
    if "CONFLICTED" in signal:
        return "sig-conflicted"
    if "LOW CONFIDENCE" in signal:
        return "sig-low"
    return "sig-neutral"

def row_class(signal):
    if signal == "STRONG BUY":
        return "row-strong-buy"
    if signal == "MODERATE BUY":
        return "row-buy"
    if signal == "STRONG SELL":
        return "row-strong-sell"
    if signal == "MODERATE SELL":
        return "row-sell"
    if signal == "CONFLICTED":
        return "row-conflicted"
    if signal == "LOW CONFIDENCE":
        return "row-low"
    return "row-neutral"

def news_dir_from_score(score):
    if score >= 0.15:
        return "UP"
    if score <= -0.15:
        return "DOWN"
    return "NEUTRAL"

def position_size(signal, conviction):
    """Translate signal + conviction into an actionable sizing label."""
    if "STRONG BUY" in signal:
        return "Strong Add" if conviction >= 70 else "Add"
    if "MODERATE BUY" in signal:
        return "Add" if conviction >= 65 else "Hold"
    if "STRONG SELL" in signal:
        return "Strong Cut"
    if "MODERATE SELL" in signal:
        return "Cut"
    if signal == "CONFLICTED":
        return "Review"
    if signal == "LOW CONFIDENCE":
        return "Hold"
    return "Neutral"

def position_size_class(label):
    return {
        "Strong Add": "pos-strong-add",
        "Add":        "pos-add",
        "Hold":       "pos-hold",
        "Review":     "pos-review",
        "Cut":        "pos-cut",
        "Strong Cut": "pos-strong-cut",
        "Neutral":    "pos-neutral",
    }.get(label, "pos-neutral")

def conviction_score(model_accuracy, classifier_confidence, vote_alignment, signal):
    base = (((model_accuracy / 100.0) * 0.4) +
            ((classifier_confidence / 100.0) * 0.4) +
            ((vote_alignment / 3.0) * 0.2)) * 100

    if signal == "LOW CONFIDENCE":
        return round(min(base, 39.9), 1)
    if signal == "CONFLICTED":
        return round(min(base, 59.9), 1)
    if signal == "NO SIGNAL":
        return round(min(base, 49.9), 1)

    return round(base, 1)

# Load portfolio table
con = duckdb.connect("stocks.db")
portfolio = con.execute("SELECT * FROM portfolio_performance").fetchdf()
con.close()

with open("super_baseline.json") as f:
    forecast = json.load(f)

with open("news_sentiment.json") as f:
    news = json.load(f)

with open("confidence_signals.json") as f:
    signals = json.load(f)

# Optional dividend layer
try:
    with open("dividend_snapshot.json") as f:
        dividends = json.load(f)
except FileNotFoundError:
    dividends = {}

# Optional alerts
try:
    with open("alerts.json") as f:
        alerts_data = json.load(f)
except FileNotFoundError:
    alerts_data = []

# Portfolio totals
total_invested = safe_float(portfolio["invested"].sum())
total_value = safe_float(portfolio["current_value"].sum())
total_gl = round(total_value - total_invested, 2)
total_pct = round((total_gl / total_invested) * 100, 2) if total_invested else 0.0
total_color = "#2ecc71" if total_gl >= 0 else "#e74c3c"
date_str = datetime.now().strftime("%B %d, %Y %I:%M %p")

records = []

for _, r in portfolio.iterrows():
    ticker = str(r["ticker"])
    sector = SECTOR_MAP.get(ticker, "Other")

    fc = forecast.get(ticker, {})
    sg = signals.get(ticker, {})
    nw = news.get(ticker, {})
    dv = dividends.get(ticker, {})

    ensemble_dir = fc.get("direction", "N/A")
    predicted_price = fc.get("predicted_price", "N/A")
    forecast_pct = safe_float(fc.get("pct_change", 0))
    rsi = fc.get("rsi", "N/A")
    rsi_signal = fc.get("rsi_signal", "N/A")
    atr = fc.get("atr", "N/A")
    lower = fc.get("lower", "N/A")
    upper = fc.get("upper", "N/A")

    classifier_dir = sg.get("classifier", "N/A")
    classifier_confidence = safe_float(sg.get("classifier_confidence", 0))
    model_accuracy = safe_float(sg.get("model_accuracy", 0))
    vote_alignment = int(sg.get("vote_alignment", 0) or 0)
    signal = sg.get("signal", "N/A")

    news_score = safe_float(nw.get("avg_score", 0))
    news_label = nw.get("label", news_dir_from_score(news_score))
    news_dir = sg.get("news", news_dir_from_score(news_score))

    gain_loss = safe_float(r["gain_loss"])
    pct_change = safe_float(r["pct_change"])
    current_value = safe_float(r["current_value"])
    invested = safe_float(r["invested"])
    current_price = safe_float(r["current_price"])

    record = {
        "ticker": ticker,
        "sector": sector,
        "invested": invested,
        "current_value": current_value,
        "gain_loss": gain_loss,
        "pct_change": pct_change,
        "current_price": current_price,
        "ensemble_dir": ensemble_dir,
        "predicted_price": predicted_price,
        "forecast_pct": forecast_pct,
        "rsi": rsi,
        "rsi_signal": rsi_signal,
        "atr": atr,
        "classifier_dir": classifier_dir,
        "classifier_confidence": classifier_confidence,
        "model_accuracy": model_accuracy,
        "vote_alignment": vote_alignment,
        "signal": signal,
        "news_label": news_label,
        "news_dir": news_dir,
        "news_score": news_score,
        "conviction_score": conviction_score(model_accuracy, classifier_confidence, vote_alignment, signal),
        "lower": lower,
        "upper": upper,
        "dividend_payer": dv.get("pays_dividend", "N/A"),
        "dividend_yield_pct": dv.get("dividend_yield_pct", "N/A")
    }
    record["position_size"] = position_size(record["signal"], record["conviction_score"])
    records.append(record)

ranked_records = sorted(records, key=lambda x: x["conviction_score"], reverse=True)

# Sector stats
sector_stats = {}
for sector in SECTOR_ORDER:
    sector_rows = [x for x in records if x["sector"] == sector]
    if not sector_rows:
        continue

    strong_buys = sum(1 for x in sector_rows if x["signal"] == "STRONG BUY")
    moderate_buys = sum(1 for x in sector_rows if x["signal"] == "MODERATE BUY")
    strong_sells = sum(1 for x in sector_rows if x["signal"] == "STRONG SELL")
    moderate_sells = sum(1 for x in sector_rows if x["signal"] == "MODERATE SELL")
    conflicted = sum(1 for x in sector_rows if x["signal"] == "CONFLICTED")
    low_conf = sum(1 for x in sector_rows if x["signal"] == "LOW CONFIDENCE")
    no_signal = sum(1 for x in sector_rows if x["signal"] == "NO SIGNAL")

    avg_acc = round(sum(x["model_accuracy"] for x in sector_rows) / len(sector_rows), 1)
    avg_conv = round(sum(x["conviction_score"] for x in sector_rows) / len(sector_rows), 1)

    sector_stats[sector] = {
        "count": len(sector_rows),
        "strong_buys": strong_buys,
        "moderate_buys": moderate_buys,
        "strong_sells": strong_sells,
        "moderate_sells": moderate_sells,
        "conflicted": conflicted,
        "low_conf": low_conf,
        "no_signal": no_signal,
        "avg_acc": avg_acc,
        "avg_conv": avg_conv
    }

# Analyst summary
top_bulls = [x for x in ranked_records if "BUY" in x["signal"]][:6]
top_conflicts = [x for x in ranked_records if x["signal"] == "CONFLICTED"][:6]
top_low_conf = [x for x in ranked_records if x["signal"] == "LOW CONFIDENCE"][:6]

sector_text = "\n".join([
    f"{sector}: avg_acc={v['avg_acc']} avg_conv={v['avg_conv']} strong_buys={v['strong_buys']} moderate_buys={v['moderate_buys']} conflicted={v['conflicted']} low_conf={v['low_conf']} no_signal={v['no_signal']}"
    for sector, v in sector_stats.items()
])

bull_text = "\n".join([
    f"{x['ticker']} sector={x['sector']} signal={x['signal']} acc={x['model_accuracy']} conf={x['classifier_confidence']} ensemble={x['ensemble_dir']} classifier={x['classifier_dir']} news={x['news_dir']} conviction={x['conviction_score']}"
    for x in top_bulls
])

conflict_text = "\n".join([
    f"{x['ticker']} sector={x['sector']} signal={x['signal']} acc={x['model_accuracy']} conf={x['classifier_confidence']} ensemble={x['ensemble_dir']} classifier={x['classifier_dir']} news={x['news_dir']}"
    for x in top_conflicts
])

low_conf_text = "\n".join([
    f"{x['ticker']} sector={x['sector']} signal={x['signal']} acc={x['model_accuracy']} conf={x['classifier_confidence']} ensemble={x['ensemble_dir']} classifier={x['classifier_dir']} news={x['news_dir']}"
    for x in top_low_conf
])

try:
    client = anthropic.Anthropic()
    message = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=700,
        messages=[{
            "role": "user",
            "content": (
                "You are an equity analyst writing a concise internal market brief for a dashboard. "
                "Use analyst language, not beginner language. Explain sector rotation, strongest aligned longs, "
                "conflicted names, weak-model names, and practical risk caveats. No markdown.\n\n"
                "Sector summary:\n" + sector_text +
                "\n\nTop bullish names:\n" + bull_text +
                "\n\nConflicted names:\n" + conflict_text +
                "\n\nLow-confidence names:\n" + low_conf_text
            )
        }]
    )
    ai_summary = message.content[0].text
except Exception:
    ai_summary = (
        "Analyst brief unavailable from Claude. "
        "Top aligned names are " +
        ", ".join([x["ticker"] for x in top_bulls[:5]]) +
        ". Key conflicted names are " +
        ", ".join([x["ticker"] for x in top_conflicts[:5]]) +
        ". Weak-model names are " +
        ", ".join([x["ticker"] for x in top_low_conf[:5]]) +
        "."
    )

# Sector summary cards
sector_cards = ""
for sector in SECTOR_ORDER:
    if sector not in sector_stats:
        continue
    s = sector_stats[sector]
    sector_cards += f"""
    <div class="sector-card">
        <div class="sector-title">{escape(sector)}</div>
        <div class="sector-stat">Avg Accuracy: <strong>{s['avg_acc']}%</strong></div>
        <div class="sector-stat">Avg Conviction: <strong>{s['avg_conv']}</strong></div>
        <div class="sector-stat">Strong Buys: <strong>{s['strong_buys']}</strong></div>
        <div class="sector-stat">Moderate Buys: <strong>{s['moderate_buys']}</strong></div>
        <div class="sector-stat">Conflicted: <strong>{s['conflicted']}</strong></div>
        <div class="sector-stat">Low Confidence: <strong>{s['low_conf']}</strong></div>
    </div>
    """

# Stock cards by sector
cards_html = ""
for sector in SECTOR_ORDER:
    rows = [x for x in records if x["sector"] == sector]
    if not rows:
        continue

    rows = sorted(rows, key=lambda x: x["conviction_score"], reverse=True)

    cards_html += f"<h2>{escape(sector)}</h2><div class='cards'>"
    for x in rows:
        gl_color = "#2ecc71" if x["gain_loss"] >= 0 else "#e74c3c"
        arrow = "▲" if x["gain_loss"] >= 0 else "▼"
        dir_color = "#2ecc71" if x["ensemble_dir"] == "UP" else "#e74c3c" if x["ensemble_dir"] == "DOWN" else "#888"
        news_color = "#2ecc71" if x["news_dir"] == "UP" else "#e74c3c" if x["news_dir"] == "DOWN" else "#f1c40f"
        rsi_color = "#e74c3c" if x["rsi_signal"] == "OVERBOUGHT" else "#2ecc71" if x["rsi_signal"] == "OVERSOLD" else "#f1c40f"

        cards_html += f"""
        <div class="card">
            <div class="card-top">
                <div class="ticker">{escape(x['ticker'])}</div>
                <div class="badges">
                    <span class="badge {signal_class(x['signal'])}">{escape(x['signal'])}</span>
                    <span class="badge {accuracy_class(x['model_accuracy'])}">Acc {x['model_accuracy']}%</span>
                </div>
            </div>

            <div class="stat">Invested: <strong>${x['invested']:,.2f}</strong></div>
            <div class="stat">Current Value: <strong>${x['current_value']:,.2f}</strong></div>
            <div class="gain" style="color:{gl_color}">{arrow} ${abs(x['gain_loss']):,.2f} ({x['pct_change']}%)</div>

            <hr>

            <div class="stat">Ensemble Forecast: <strong style="color:{dir_color}">{escape(str(x['ensemble_dir']))} ${x['predicted_price']}</strong></div>
            <div class="stat">7-Day Move: <strong>{x['forecast_pct']}%</strong></div>
            <div class="stat">Range: <strong>${x['lower']} – ${x['upper']}</strong></div>
            <div class="stat">Classifier: <strong>{escape(str(x['classifier_dir']))} {x['classifier_confidence']}%</strong></div>
            <div class="stat">Model Accuracy: <strong>{x['model_accuracy']}%</strong></div>
            <div class="stat">Vote Alignment: <strong>{x['vote_alignment']}/3</strong></div>
            <div class="stat">Conviction Score: <strong>{x['conviction_score']}</strong></div>
            <div class="stat">Position Size: <span class="badge {position_size_class(x['position_size'])}">{x['position_size']}</span></div>
            <div class="stat">RSI: <strong style="color:{rsi_color}">{x['rsi']} ({escape(str(x['rsi_signal']))})</strong></div>
            <div class="stat">ATR: <strong>{x['atr']}</strong></div>
            <div class="stat">News: <strong style="color:{news_color}">{escape(str(x['news_label']))} ({x['news_score']})</strong></div>
            <div class="stat">Dividend: <strong>{escape(str(x['dividend_payer']))}</strong></div>
            <div class="stat">Yield: <strong>{escape(str(x['dividend_yield_pct']))}%</strong></div>
        </div>
        """
    cards_html += "</div>"

# Alerts panel
priority_icon = {1: "🔴", 2: "🟡", 3: "⚪"}
alerts_html = ""
if alerts_data:
    high_alerts = [a for a in alerts_data if a["priority"] == 1]
    med_alerts  = [a for a in alerts_data if a["priority"] == 2]
    shown = (high_alerts + med_alerts)[:12]  # cap dashboard panel at 12
    rows = ""
    for a in shown:
        icon = priority_icon.get(a["priority"], "")
        rows += f"""
        <div class="alert-row">
            <span>{icon}</span>
            <span class="alert-ticker">{escape(a['ticker'])}</span>
            <span class="alert-type">{escape(a['type'])}</span>
            <span class="alert-msg">{escape(a['message'])}</span>
        </div>"""
    total_alerts = len(alerts_data)
    high_count   = len(high_alerts)
    med_count    = len(med_alerts)
    low_count    = total_alerts - high_count - med_count
    alerts_html = f"""
    <div class="alerts-box">
        <div class="alerts-title">⚡ Watchlist Alerts &nbsp;
            <span style="font-weight:normal;font-size:12px;color:#94a3b8">
                {total_alerts} total &mdash; 🔴 {high_count} high &nbsp; 🟡 {med_count} med &nbsp; ⚪ {low_count} low
            </span>
        </div>
        {rows}
    </div>"""
else:
    alerts_html = ""

# Ranked signal table
table_rows = ""
for x in ranked_records:
    table_rows += f"""
    <tr class="{row_class(x['signal'])}">
        <td><strong>{escape(x['ticker'])}</strong></td>
        <td>{escape(x['sector'])}</td>
        <td><span class="badge {signal_class(x['signal'])}">{escape(x['signal'])}</span></td>
        <td><span class="badge {position_size_class(x['position_size'])}">{x['position_size']}</span></td>
        <td><strong>{x['conviction_score']}</strong></td>
        <td><span class="badge {accuracy_class(x['model_accuracy'])}">{x['model_accuracy']}%</span></td>
        <td>{x['classifier_confidence']}%</td>
        <td>{x['vote_alignment']}</td>
        <td>{escape(x['ensemble_dir'])}</td>
        <td>{escape(x['classifier_dir'])}</td>
        <td>{escape(x['news_dir'])}</td>
        <td style="color:#64748b;font-size:11px;">${x['lower']} – ${x['upper']}</td>
    </tr>
    """

html = f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>AI Stock Dashboard v2</title>
    <meta http-equiv="refresh" content="300">
    <style>
        * {{ box-sizing: border-box; }}
        body {{
            font-family: Arial, sans-serif;
            background: #0f172a;
            color: #e5e7eb;
            padding: 24px;
            margin: 0;
        }}
        h1 {{
            color: #38bdf8;
            margin-bottom: 6px;
        }}
        h2 {{
            color: #38bdf8;
            margin-top: 32px;
            margin-bottom: 14px;
        }}
        .date {{
            color: #94a3b8;
            margin-bottom: 24px;
            font-size: 13px;
        }}
        .summary-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 16px;
            margin-bottom: 24px;
        }}
        .summary-box, .sector-card, .ai-box {{
            background: #111827;
            border: 1px solid #1f2937;
            border-radius: 12px;
            padding: 18px;
        }}
        .summary-value {{
            font-size: 28px;
            font-weight: bold;
            margin-top: 8px;
        }}
        .sector-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 16px;
            margin-bottom: 28px;
        }}
        .sector-title {{
            font-size: 18px;
            font-weight: bold;
            color: #f8fafc;
            margin-bottom: 10px;
        }}
        .sector-stat {{
            font-size: 13px;
            margin-bottom: 6px;
            color: #cbd5e1;
        }}
        .cards {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
            gap: 18px;
        }}
        .card {{
            background: #111827;
            border: 1px solid #1f2937;
            border-radius: 12px;
            padding: 18px;
        }}
        .card-top {{
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            gap: 10px;
            margin-bottom: 10px;
        }}
        .ticker {{
            font-size: 24px;
            font-weight: bold;
            color: #38bdf8;
        }}
        .badges {{
            display: flex;
            flex-wrap: wrap;
            justify-content: flex-end;
            gap: 6px;
        }}
        .badge {{
            display: inline-block;
            padding: 4px 8px;
            border-radius: 999px;
            font-size: 11px;
            font-weight: bold;
            color: #0f172a;
            white-space: nowrap;
        }}

        .pos-strong-add {{ background: #16a34a; color: #fff; }}
        .pos-add        {{ background: #86efac; color: #0f172a; }}
        .pos-hold       {{ background: #334155; color: #cbd5e1; }}
        .pos-review     {{ background: #f59e0b; color: #0f172a; }}
        .pos-cut        {{ background: #fca5a5; color: #0f172a; }}
        .pos-strong-cut {{ background: #ef4444; color: #fff; }}
        .pos-neutral    {{ background: #475569; color: #cbd5e1; }}

        .sig-strong-buy {{ background: #22c55e; }}
        .sig-buy {{ background: #86efac; }}
        .sig-strong-sell {{ background: #ef4444; color: #ffffff; }}
        .sig-sell {{ background: #fca5a5; }}
        .sig-conflicted {{ background: #f59e0b; }}
        .sig-low {{ background: #fde047; }}
        .sig-neutral {{ background: #cbd5e1; }}

        .acc-good {{ background: #22c55e; }}
        .acc-mid {{ background: #f59e0b; }}
        .acc-bad {{ background: #ef4444; color: #ffffff; }}

        .stat {{
            font-size: 13px;
            color: #cbd5e1;
            margin-bottom: 6px;
        }}
        .gain {{
            font-size: 16px;
            font-weight: bold;
            margin: 8px 0 10px 0;
        }}
        hr {{
            border: none;
            border-top: 1px solid #243041;
            margin: 12px 0;
        }}
        .ai-box {{
            line-height: 1.7;
            color: #d1d5db;
            white-space: pre-wrap;
        }}
        .table-wrap {{
            overflow-x: auto;
            background: #111827;
            border: 1px solid #1f2937;
            border-radius: 12px;
            padding: 12px;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
        }}
        th, td {{
            padding: 10px 8px;
            border-bottom: 1px solid #243041;
            text-align: left;
            vertical-align: middle;
        }}
        th {{
            color: #38bdf8;
            cursor: pointer;
        }}
        tbody tr:hover {{
            background: #0b1220;
        }}

        .row-strong-buy {{
            background: rgba(34, 197, 94, 0.08);
        }}
        .row-buy {{
            background: rgba(134, 239, 172, 0.05);
        }}
        .row-strong-sell {{
            background: rgba(239, 68, 68, 0.08);
        }}
        .row-sell {{
            background: rgba(252, 165, 165, 0.05);
        }}
        .row-conflicted {{
            background: rgba(245, 158, 11, 0.07);
        }}
        .row-low {{
            background: rgba(253, 224, 71, 0.07);
        }}
        .row-neutral {{
            background: transparent;
        }}

        .legend {{
            display: flex;
            gap: 18px;
            flex-wrap: wrap;
            font-size: 12px;
            color: #94a3b8;
            margin-bottom: 20px;
        }}
        .alerts-box {{
            background: #111827;
            border: 1px solid #1f2937;
            border-radius: 12px;
            padding: 16px 20px;
            margin-bottom: 24px;
        }}
        .alerts-title {{
            font-size: 14px;
            font-weight: bold;
            color: #f59e0b;
            margin-bottom: 10px;
        }}
        .alert-row {{
            display: flex;
            gap: 10px;
            align-items: baseline;
            padding: 5px 0;
            border-bottom: 1px solid #1f2937;
            font-size: 12px;
        }}
        .alert-row:last-child {{ border-bottom: none; }}
        .alert-ticker {{
            font-weight: bold;
            color: #38bdf8;
            min-width: 48px;
        }}
        .alert-type {{
            color: #94a3b8;
            min-width: 160px;
            font-size: 11px;
        }}
        .alert-msg {{ color: #cbd5e1; }}
    </style>
    <script>
        function sortTable(n) {{
            const table = document.getElementById("signalTable");
            let switching = true;
            let dir = "desc";
            let switchcount = 0;

            while (switching) {{
                switching = false;
                let rows = table.rows;

                for (let i = 1; i < (rows.length - 1); i++) {{
                    let shouldSwitch = false;
                    let x = rows[i].getElementsByTagName("TD")[n];
                    let y = rows[i + 1].getElementsByTagName("TD")[n];

                    let xv = x.textContent.trim().toLowerCase();
                    let yv = y.textContent.trim().toLowerCase();

                    let xnum = parseFloat(xv.replace('%', ''));
                    let ynum = parseFloat(yv.replace('%', ''));

                    if (!isNaN(xnum) && !isNaN(ynum)) {{
                        if (dir === "asc" && xnum > ynum) shouldSwitch = true;
                        if (dir === "desc" && xnum < ynum) shouldSwitch = true;
                    }} else {{
                        if (dir === "asc" && xv > yv) shouldSwitch = true;
                        if (dir === "desc" && xv < yv) shouldSwitch = true;
                    }}

                    if (shouldSwitch) {{
                        rows[i].parentNode.insertBefore(rows[i + 1], rows[i]);
                        switching = true;
                        switchcount++;
                        break;
                    }}
                }}

                if (!switching && switchcount === 0 && dir === "desc") {{
                    dir = "asc";
                    switching = true;
                }}
            }}
        }}
    </script>
</head>
<body>
    <h1>AI Stock Dashboard v2 — Analyst View</h1>
    <div class="date">Last updated: {escape(date_str)} (auto-refreshes every 5 minutes)</div>

    <div class="summary-grid">
        <div class="summary-box">
            <div>Total Invested</div>
            <div class="summary-value">${total_invested:,.2f}</div>
        </div>
        <div class="summary-box">
            <div>Current Value</div>
            <div class="summary-value">${total_value:,.2f}</div>
        </div>
        <div class="summary-box">
            <div>Total Gain / Loss</div>
            <div class="summary-value" style="color:{total_color}">${abs(total_gl):,.2f} ({total_pct}%)</div>
        </div>
    </div>

    <div class="legend">
        <div>Green rows/badges = aligned bullish setup</div>
        <div>Orange rows/badges = conflicted signal stack</div>
        <div>Yellow rows/badges = weak model quality</div>
        <div>Conviction score = accuracy + confidence + vote alignment</div>
    </div>

    {alerts_html}

    <h2>Sector Summary</h2>
    <div class="sector-grid">
        {sector_cards}
    </div>

    <h2>Ranked Signal Table</h2>
    <div class="table-wrap">
        <table id="signalTable">
            <thead>
                <tr>
                    <th onclick="sortTable(0)">Ticker</th>
                    <th onclick="sortTable(1)">Sector</th>
                    <th onclick="sortTable(2)">Signal</th>
                    <th onclick="sortTable(3)">Size</th>
                    <th onclick="sortTable(4)">Conviction</th>
                    <th onclick="sortTable(5)">Accuracy</th>
                    <th onclick="sortTable(6)">Confidence</th>
                    <th onclick="sortTable(7)">Align</th>
                    <th onclick="sortTable(8)">Ensemble</th>
                    <th onclick="sortTable(9)">Classifier</th>
                    <th onclick="sortTable(10)">News</th>
                    <th>7-Day Range</th>
                </tr>
            </thead>
            <tbody>
                {table_rows}
            </tbody>
        </table>
    </div>

    {cards_html}

    <h2>Analyst Brief</h2>
    <div class="ai-box">{escape(ai_summary)}</div>
</body>
</html>
"""

with open("dashboard_v2.html", "w", encoding="utf-8") as f:
    f.write(html)

print("Dashboard v2 saved to dashboard_v2.html!")
