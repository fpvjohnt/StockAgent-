import duckdb
import pandas as pd
from prophet import Prophet
import anthropic
import json
from datetime import datetime

tickers = ["AAPL", "TSLA", "NVDA", "MSFT", "AMZN", "META", "GOOGL", "AMD", "PLTR"]

con = duckdb.connect("stocks.db")
results = []

print("=== Tuned Prophet Forecast ===\n")

for ticker in tickers:
    df = con.execute(
        "SELECT Date as ds, Close as y FROM multi_stocks WHERE Ticker = ? ORDER BY Date",
        [ticker]
    ).fetchdf()

    df["ds"] = pd.to_datetime(df["ds"]).dt.tz_localize(None)

    # Tuned Prophet model
    m = Prophet(
        changepoint_prior_scale=0.3,
        seasonality_prior_scale=10,
        seasonality_mode="multiplicative",
        yearly_seasonality=True,
        weekly_seasonality=True,
        daily_seasonality=False
    )
    m.add_country_holidays(country_name="US")
    m.fit(df)

    future = m.make_future_dataframe(periods=7)
    forecast = m.predict(future)

    last_price = round(float(df["y"].iloc[-1]), 2)
    predicted = round(float(forecast["yhat"].iloc[-1]), 2)
    lower = round(float(forecast["yhat_lower"].iloc[-1]), 2)
    upper = round(float(forecast["yhat_upper"].iloc[-1]), 2)
    direction = "UP" if predicted > last_price else "DOWN"
    change = round(predicted - last_price, 2)
    pct = round((change / last_price) * 100, 2)

    results.append({
        "ticker": ticker,
        "last_price": last_price,
        "predicted": predicted,
        "lower": lower,
        "upper": upper,
        "direction": direction,
        "pct_change": pct
    })

    print(ticker + " — Current: $" + str(last_price))
    print("  Predicted:  $" + str(predicted) + " (" + direction + " " + str(pct) + "%)")
    print("  Range:      $" + str(lower) + " to $" + str(upper) + "\n")

con.close()

# Save tuned baseline
baseline = {}
for r in results:
    baseline[r["ticker"]] = {
        "last_price": r["last_price"],
        "predicted_price": r["predicted"],
        "lower": r["lower"],
        "upper": r["upper"],
        "forecast_date": datetime.now().strftime("%Y-%m-%d"),
        "direction": r["direction"]
    }

with open("tuned_baseline.json", "w") as f:
    json.dump(baseline, f, indent=2)

# AI commentary
client = anthropic.Anthropic()
forecast_text = "\n".join([
    r["ticker"] + ": $" + str(r["last_price"]) + " -> $" + str(r["predicted"]) +
    " (" + r["direction"] + " " + str(r["pct_change"]) + "%) range $" +
    str(r["lower"]) + " to $" + str(r["upper"])
    for r in results
])

message = client.messages.create(
    model="claude-opus-4-5",
    max_tokens=1024,
    messages=[
        {
            "role": "user",
            "content": "You are a financial analyst. Based on these tuned Prophet forecasts with confidence ranges, give me a plain text assessment of each stock including the risk range. No markdown.\n\n" + forecast_text
        }
    ]
)

print("=== AI Tuned Forecast Commentary ===\n")
print(message.content[0].text)
