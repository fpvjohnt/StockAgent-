import duckdb
import anthropic
from datetime import datetime

con = duckdb.connect("stocks.db")
portfolio = con.execute("SELECT * FROM portfolio_performance").fetchdf()
summary = con.execute("SELECT * FROM main.stock_summary").fetchdf()
trend = con.execute("SELECT * FROM main.stock_trend").fetchdf()
risk = con.execute("SELECT * FROM main.stock_risk").fetchdf()
con.close()

client = anthropic.Anthropic()
message = client.messages.create(
    model="claude-opus-4-5",
    max_tokens=512,
    messages=[
        {
            "role": "user",
            "content": "You are a financial advisor. Write a 2 sentence plain text portfolio summary. No markdown.\n\n" + portfolio.to_string(index=False)
        }
    ]
)
ai_text = message.content[0].text

total_invested = portfolio["invested"].sum()
total_value = portfolio["current_value"].sum()
total_gl = total_value - total_invested
total_pct = (total_gl / total_invested) * 100
total_color = "#2ecc71" if total_gl >= 0 else "#e74c3c"
date_str = datetime.now().strftime("%B %d, %Y %I:%M %p")

risk_map = {}
for _, r in risk.iterrows():
    risk_map[r["Ticker"]] = r["risk_label"]

trend_map = {}
for _, r in trend.iterrows():
    trend_map[r["Ticker"]] = r["trend"]

cards = ""
for _, r in portfolio.iterrows():
    gl_color = "#2ecc71" if r["gain_loss"] >= 0 else "#e74c3c"
    arrow = "▲" if r["gain_loss"] >= 0 else "▼"
    rl = risk_map.get(r["ticker"], "N/A")
    risk_color = "#e74c3c" if "HIGH" in rl else "#f39c12" if "MEDIUM" in rl else "#2ecc71"
    tr = trend_map.get(r["ticker"], "N/A")
    cards += "<div class='card'>"
    cards += "<div class='ticker'>" + r["ticker"] + "</div>"
    cards += "<div class='trend'>" + tr + "</div>"
    cards += "<div class='stat'>Invested: <strong>$" + "{:,.2f}".format(r["invested"]) + "</strong></div>"
    cards += "<div class='stat'>Value: <strong>$" + "{:,.2f}".format(r["current_value"]) + "</strong></div>"
    cards += "<div class='gain' style='color:" + gl_color + "'>" + arrow + " $" + "{:,.2f}".format(abs(r["gain_loss"])) + " (" + str(r["pct_change"]) + "%)</div>"
    cards += "<div class='risk' style='background:" + risk_color + "'>" + rl + "</div>"
    cards += "</div>"

stock_rows = ""
for _, r in summary.iterrows():
    stock_rows += "<tr>"
    stock_rows += "<td><strong>" + str(r["Ticker"]) + "</strong></td>"
    stock_rows += "<td>$" + "{:,.2f}".format(r["highest_close"]) + "</td>"
    stock_rows += "<td>$" + "{:,.2f}".format(r["lowest_close"]) + "</td>"
    stock_rows += "<td>$" + "{:,.2f}".format(r["avg_close"]) + "</td>"
    stock_rows += "<td>" + "{:,}".format(int(r["avg_volume"])) + "</td>"
    stock_rows += "</tr>"

html = "<!DOCTYPE html><html><head><title>AI Stock Dashboard</title>"
html += "<meta http-equiv='refresh' content='300'>"
html += "<style>"
html += "* { box-sizing: border-box; margin: 0; padding: 0; }"
html += "body { font-family: Arial, sans-serif; background: #1a1a2e; color: #eee; padding: 30px; }"
html += "h1 { color: #00d4ff; font-size: 28px; margin-bottom: 6px; }"
html += "h2 { color: #00d4ff; font-size: 18px; margin: 30px 0 14px; }"
html += ".date { color: #888; font-size: 13px; margin-bottom: 24px; }"
html += ".summary { background: #16213e; border-radius: 12px; padding: 20px; margin-bottom: 30px; border-left: 4px solid #00d4ff; }"
html += ".summary .value { font-size: 36px; font-weight: bold; color: " + total_color + "; margin-top: 8px; }"
html += ".cards { display: flex; gap: 20px; flex-wrap: wrap; margin-bottom: 30px; }"
html += ".card { background: #16213e; border-radius: 12px; padding: 20px; flex: 1; min-width: 200px; border-top: 3px solid #00d4ff; }"
html += ".ticker { font-size: 28px; font-weight: bold; color: #00d4ff; margin-bottom: 8px; }"
html += ".trend { font-size: 13px; color: #aaa; margin-bottom: 12px; }"
html += ".stat { font-size: 14px; margin-bottom: 6px; color: #ccc; }"
html += ".gain { font-size: 18px; font-weight: bold; margin: 10px 0; }"
html += ".risk { display: inline-block; padding: 4px 12px; border-radius: 20px; font-size: 12px; font-weight: bold; color: white; margin-top: 8px; }"
html += "table { width: 100%; border-collapse: collapse; background: #16213e; border-radius: 12px; overflow: hidden; margin-bottom: 30px; }"
html += "th { background: #0f3460; color: #00d4ff; padding: 12px 16px; text-align: left; }"
html += "td { padding: 12px 16px; border-bottom: 1px solid #0f3460; color: #ccc; }"
html += ".ai-box { background: #16213e; border-radius: 12px; padding: 24px; border-left: 4px solid #00d4ff; line-height: 1.8; color: #ccc; }"
html += ".badge { display: inline-block; padding: 4px 12px; border-radius: 20px; font-size: 12px; font-weight: bold; background: #00d4ff; color: #1a1a2e; margin-bottom: 12px; }"
html += "</style></head><body>"
html += "<h1>AI Stock Dashboard</h1>"
html += "<div class='date'>Last updated: " + date_str + " (auto-refreshes every 5 min)</div>"
html += "<div class='summary'>"
html += "<div>Total Invested: <strong>$10,000.00</strong></div>"
html += "<div>Current Value: <strong>$" + "{:,.2f}".format(total_value) + "</strong></div>"
html += "<div class='value'>$" + "{:,.2f}".format(abs(total_gl)) + " (" + "{:.2f}".format(total_pct) + "%)</div>"
html += "</div>"
html += "<h2>Stock Cards</h2>"
html += "<div class='cards'>" + cards + "</div>"
html += "<h2>Market Summary</h2>"
html += "<table><tr><th>Ticker</th><th>Highest</th><th>Lowest</th><th>Average</th><th>Avg Volume</th></tr>"
html += stock_rows + "</table>"
html += "<h2>AI Advisory</h2>"
html += "<div class='ai-box'><div class='badge'>Claude AI</div><p>" + ai_text + "</p></div>"
html += "</body></html>"

with open("dashboard.html", "w") as f:
    f.write(html)

print("Dashboard saved to dashboard.html!")
