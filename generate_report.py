"""
generate_report.py — Full analyst HTML report.

Sections:
  1. Portfolio P&L summary
  2. Signal quality table (from confidence_signals.json)
  3. Forecast accuracy / backtest stats (from forecast_accuracy DuckDB table)
  4. Sector breakdown
  5. Watchlist alerts (from alerts.json)
  6. AI advisory brief

Output: report.html
"""

import duckdb
import json
import anthropic
from datetime import datetime
from html import escape

SECTOR_MAP = {
    "AAPL": "Technology", "TSLA": "Technology", "NVDA": "Technology", "MSFT": "Technology",
    "AMZN": "Technology", "META": "Technology", "GOOGL": "Technology", "AMD": "Technology",
    "PLTR": "Technology", "COP": "Energy", "EQT": "Energy", "VST": "Energy",
    "CAT": "Industrials", "GEV": "Industrials", "PWR": "Industrials",
    "LLY": "Healthcare", "UNH": "Healthcare", "ISRG": "Healthcare",
    "WMT": "Defensive", "COST": "Defensive", "PG": "Defensive",
    "XLU": "Utilities", "NEE": "Utilities", "VNQ": "Real Estate"
}

# ── Load data ─────────────────────────────────────────────────────────────────
con = duckdb.connect("stocks.db")
portfolio = con.execute("SELECT * FROM portfolio_performance ORDER BY pct_change DESC").fetchdf()

accuracy_df = con.execute("""
    SELECT ticker,
           COUNT(*)                                                        AS days,
           ROUND(AVG(abs_pct_error),2)                                     AS avg_err,
           ROUND(SUM(CASE WHEN direction_correct THEN 1 ELSE 0 END)
                 * 100.0 / COUNT(*), 1)                                    AS dir_acc,
           SUM(CASE WHEN accuracy_label='EXACT' THEN 1 ELSE 0 END)         AS exact,
           SUM(CASE WHEN accuracy_label='CLOSE' THEN 1 ELSE 0 END)         AS close_cnt,
           SUM(CASE WHEN accuracy_label='OFF'   THEN 1 ELSE 0 END)         AS off_cnt
    FROM forecast_accuracy
    GROUP BY ticker
    ORDER BY dir_acc DESC, avg_err ASC
""").fetchdf()

overall = con.execute("""
    SELECT COUNT(*),
           ROUND(AVG(abs_pct_error),2),
           ROUND(SUM(CASE WHEN direction_correct THEN 1 ELSE 0 END)*100.0/COUNT(*),1)
    FROM forecast_accuracy
""").fetchone()

con.close()

with open("confidence_signals.json") as f:
    signals = json.load(f)

with open("super_baseline.json") as f:
    baseline = json.load(f)

try:
    with open("alerts.json") as f:
        alerts = json.load(f)
except FileNotFoundError:
    alerts = []

# ── Portfolio totals ──────────────────────────────────────────────────────────
total_invested = portfolio["invested"].sum()
total_value    = portfolio["current_value"].sum()
total_gl       = total_value - total_invested
total_pct      = (total_gl / total_invested) * 100 if total_invested else 0
gl_color       = "#16a34a" if total_gl >= 0 else "#dc2626"
date_str       = datetime.now().strftime("%B %d, %Y %I:%M %p")

# ── Sector breakdown ──────────────────────────────────────────────────────────
sector_stats = {}
for ticker, sg in signals.items():
    sec = SECTOR_MAP.get(ticker, "Other")
    if sec not in sector_stats:
        sector_stats[sec] = {"tickers": [], "strong_buy": 0, "moderate_buy": 0,
                              "sell": 0, "conflicted": 0, "weak": 0}
    sector_stats[sec]["tickers"].append(ticker)
    s = sg.get("signal", "")
    if "STRONG BUY"    in s: sector_stats[sec]["strong_buy"]    += 1
    elif "MODERATE BUY" in s: sector_stats[sec]["moderate_buy"] += 1
    elif "SELL"         in s: sector_stats[sec]["sell"]         += 1
    elif "CONFLICTED"   in s: sector_stats[sec]["conflicted"]   += 1
    else:                     sector_stats[sec]["weak"]          += 1

# ── AI advisory ───────────────────────────────────────────────────────────────
top_buys      = [t for t, sg in signals.items() if "BUY"       in sg.get("signal","")]
top_sells     = [t for t, sg in signals.items() if "SELL"      in sg.get("signal","")]
conflicted    = [t for t, sg in signals.items() if "CONFLICTED" in sg.get("signal","")]
low_conf      = [t for t, sg in signals.items() if "LOW CONFIDENCE" in sg.get("signal","")]
high_alerts   = [a for a in alerts if a["priority"] == 1]

prompt_text = (
    f"Portfolio: ${total_invested:,.0f} invested, ${total_value:,.0f} current value, "
    f"${abs(total_gl):,.2f} {'gain' if total_gl >= 0 else 'loss'} ({total_pct:.2f}%)\n"
    f"Strong Buys: {', '.join(top_buys) or 'none'}\n"
    f"Sells: {', '.join(top_sells) or 'none'}\n"
    f"Conflicted: {', '.join(conflicted) or 'none'}\n"
    f"Low Confidence: {', '.join(low_conf) or 'none'}\n"
    f"High-priority alerts: {', '.join(a['ticker']+' ('+a['type']+')' for a in high_alerts) or 'none'}\n"
    f"Overall forecast direction accuracy: {overall[2] if overall else 'N/A'}%\n"
)

try:
    client = anthropic.Anthropic()
    msg = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=600,
        messages=[{
            "role": "user",
            "content": (
                "You are a portfolio manager writing a concise internal advisory for a daily report. "
                "Cover: portfolio P&L context, strongest aligned opportunities, names to avoid or watch, "
                "and one key risk flag. Use analyst language. Plain text, no markdown, 3 paragraphs max.\n\n"
                + prompt_text
            )
        }]
    )
    ai_text = msg.content[0].text
except Exception as e:
    ai_text = f"AI advisory unavailable: {e}"

# ── Build HTML ────────────────────────────────────────────────────────────────
def sig_badge(signal):
    color_map = {
        "STRONG BUY":    ("#16a34a", "#fff"),
        "MODERATE BUY":  ("#86efac", "#0f172a"),
        "STRONG SELL":   ("#dc2626", "#fff"),
        "MODERATE SELL": ("#fca5a5", "#0f172a"),
        "CONFLICTED":    ("#f59e0b", "#0f172a"),
        "LOW CONFIDENCE":("#fde047", "#0f172a"),
        "NO SIGNAL":     ("#64748b", "#fff"),
    }
    bg, fg = color_map.get(signal, ("#94a3b8", "#0f172a"))
    return f'<span style="background:{bg};color:{fg};padding:3px 9px;border-radius:999px;font-size:11px;font-weight:bold;">{escape(signal)}</span>'

def acc_badge(acc):
    if acc >= 65: bg, fg = "#16a34a", "#fff"
    elif acc >= 50: bg, fg = "#f59e0b", "#0f172a"
    else: bg, fg = "#dc2626", "#fff"
    return f'<span style="background:{bg};color:{fg};padding:3px 8px;border-radius:999px;font-size:11px;font-weight:bold;">{acc}%</span>'

# Portfolio rows
port_rows = ""
for _, r in portfolio.iterrows():
    gl_c = "#16a34a" if r["gain_loss"] >= 0 else "#dc2626"
    arrow = "▲" if r["gain_loss"] >= 0 else "▼"
    sg   = signals.get(r["ticker"], {})
    sig  = sg.get("signal", "N/A")
    acc  = sg.get("model_accuracy", 0)
    fc   = baseline.get(r["ticker"], {})
    port_rows += f"""
    <tr>
      <td><strong>{escape(str(r['ticker']))}</strong></td>
      <td>{escape(SECTOR_MAP.get(str(r['ticker']), 'Other'))}</td>
      <td>${r['invested']:,.2f}</td>
      <td>${r['current_value']:,.2f}</td>
      <td style="color:{gl_c}">{arrow} ${abs(r['gain_loss']):,.2f} ({r['pct_change']}%)</td>
      <td>{sig_badge(sig)}</td>
      <td>{acc_badge(acc)}</td>
      <td style="color:#94a3b8;font-size:12px;">${fc.get('lower','?')} – ${fc.get('upper','?')}</td>
    </tr>"""

# Backtest accuracy rows
acc_rows = ""
for _, r in accuracy_df.iterrows():
    dir_color = "#16a34a" if r["dir_acc"] >= 60 else "#f59e0b" if r["dir_acc"] >= 50 else "#dc2626"
    err_color = "#16a34a" if r["avg_err"] < 1.5 else "#f59e0b" if r["avg_err"] < 3 else "#dc2626"
    acc_rows += f"""
    <tr>
      <td><strong>{escape(str(r['ticker']))}</strong></td>
      <td style="color:#94a3b8">{int(r['days'])}</td>
      <td style="color:{err_color};font-weight:bold">{r['avg_err']}%</td>
      <td style="color:{dir_color};font-weight:bold">{r['dir_acc']}%</td>
      <td style="color:#16a34a">{int(r['exact'])}</td>
      <td style="color:#f59e0b">{int(r['close_cnt'])}</td>
      <td style="color:#dc2626">{int(r['off_cnt'])}</td>
    </tr>"""

# Sector summary rows
sector_rows = ""
for sec, s in sorted(sector_stats.items()):
    n = len(s["tickers"])
    sector_rows += f"""
    <tr>
      <td><strong>{escape(sec)}</strong></td>
      <td style="color:#94a3b8">{', '.join(s['tickers'])}</td>
      <td style="color:#16a34a;font-weight:bold">{s['strong_buy']}</td>
      <td style="color:#86efac">{s['moderate_buy']}</td>
      <td style="color:#f59e0b">{s['conflicted']}</td>
      <td style="color:#94a3b8">{s['weak']}</td>
    </tr>"""

# Alert rows
alert_rows = ""
priority_icon = {1: "🔴", 2: "🟡", 3: "⚪"}
for a in alerts[:20]:  # cap at 20 in report
    alert_rows += f"""
    <tr>
      <td>{priority_icon.get(a['priority'],'')}</td>
      <td><strong>{escape(a['ticker'])}</strong></td>
      <td><span style="font-size:11px;color:#94a3b8">{escape(a['type'])}</span></td>
      <td>{escape(a['message'])}</td>
      <td style="font-size:11px;color:#64748b">{escape(a.get('detail',''))}</td>
    </tr>"""

if not alert_rows:
    alert_rows = '<tr><td colspan="5" style="color:#64748b;text-align:center">No alerts</td></tr>'

html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>AI Stock Report — {date_str}</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ font-family: Arial, sans-serif; background: #0f172a; color: #e5e7eb;
           padding: 32px; max-width: 1200px; margin: 0 auto; }}
    h1   {{ color: #38bdf8; font-size: 26px; margin-bottom: 4px; }}
    h2   {{ color: #38bdf8; font-size: 18px; margin: 36px 0 14px; border-bottom: 1px solid #1e3a5f; padding-bottom: 6px; }}
    .date {{ color: #64748b; font-size: 13px; margin-bottom: 28px; }}
    .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px,1fr)); gap: 16px; margin-bottom: 32px; }}
    .kpi {{ background: #111827; border: 1px solid #1f2937; border-radius: 10px; padding: 18px; }}
    .kpi-label {{ font-size: 12px; color: #94a3b8; margin-bottom: 4px; }}
    .kpi-value {{ font-size: 24px; font-weight: bold; }}
    table  {{ width: 100%; border-collapse: collapse; font-size: 13px; margin-bottom: 8px; }}
    th     {{ background: #1e3a5f; color: #38bdf8; padding: 10px 10px; text-align: left; font-size: 12px; }}
    td     {{ padding: 9px 10px; border-bottom: 1px solid #1f2937; vertical-align: middle; }}
    tr:hover td {{ background: #0b1220; }}
    .table-wrap {{ background: #111827; border: 1px solid #1f2937; border-radius: 10px;
                  padding: 14px; overflow-x: auto; margin-bottom: 8px; }}
    .ai-box {{ background: #111827; border: 1px solid #1f2937; border-radius: 10px;
               padding: 22px; line-height: 1.8; color: #cbd5e1; white-space: pre-wrap; }}
    .overall {{ background: #0b1220; border-radius: 8px; padding: 10px 14px;
                font-size: 13px; color: #94a3b8; margin-top: 10px; }}
  </style>
</head>
<body>
  <h1>AI Stock Report</h1>
  <div class="date">Generated: {escape(date_str)}</div>

  <div class="kpi-grid">
    <div class="kpi">
      <div class="kpi-label">Total Invested</div>
      <div class="kpi-value">${total_invested:,.2f}</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Current Value</div>
      <div class="kpi-value">${total_value:,.2f}</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Total Gain / Loss</div>
      <div class="kpi-value" style="color:{gl_color}">${abs(total_gl):,.2f} ({total_pct:.2f}%)</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Forecast Dir. Accuracy</div>
      <div class="kpi-value">{overall[2] if overall else '–'}%</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Active Alerts</div>
      <div class="kpi-value" style="color:#f59e0b">{len(alerts)}</div>
    </div>
  </div>

  <h2>Portfolio Performance + Signals</h2>
  <div class="table-wrap">
    <table>
      <thead><tr>
        <th>Ticker</th><th>Sector</th><th>Invested</th>
        <th>Current Value</th><th>Gain / Loss</th>
        <th>Signal</th><th>Model Acc</th><th>7-Day Range</th>
      </tr></thead>
      <tbody>{port_rows}</tbody>
    </table>
  </div>

  <h2>Sector Breakdown</h2>
  <div class="table-wrap">
    <table>
      <thead><tr>
        <th>Sector</th><th>Tickers</th>
        <th>Strong Buy</th><th>Mod Buy</th><th>Conflicted</th><th>Weak / No Signal</th>
      </tr></thead>
      <tbody>{sector_rows}</tbody>
    </table>
  </div>

  <h2>Forecast Backtest Accuracy</h2>
  <div class="table-wrap">
    <table>
      <thead><tr>
        <th>Ticker</th><th>Obs</th><th>Avg Price Err</th>
        <th>Dir Accuracy</th><th>EXACT</th><th>CLOSE</th><th>OFF</th>
      </tr></thead>
      <tbody>{acc_rows}</tbody>
    </table>
    <div class="overall">
      Overall ({overall[0] if overall else 0} observations):
      Direction accuracy = <strong>{overall[2] if overall else '–'}%</strong> |
      Avg price error = <strong>{overall[1] if overall else '–'}%</strong>
    </div>
  </div>

  <h2>Watchlist Alerts ({len(alerts)})</h2>
  <div class="table-wrap">
    <table>
      <thead><tr><th>Pri</th><th>Ticker</th><th>Type</th><th>Message</th><th>Detail</th></tr></thead>
      <tbody>{alert_rows}</tbody>
    </table>
  </div>

  <h2>AI Advisory</h2>
  <div class="ai-box">{escape(ai_text)}</div>

</body>
</html>"""

with open("report.html", "w", encoding="utf-8") as f:
    f.write(html)

print(f"Report saved to report.html  ({len(portfolio)} holdings, {len(alerts)} alerts)")
