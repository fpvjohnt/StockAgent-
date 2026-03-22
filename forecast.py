import duckdb
import pandas as pd
from prophet import Prophet
import anthropic

tickers = ["AAPL", "TSLA", "NVDA", "MSFT", "AMZN", "META", "GOOGL", "AMD", "PLTR"]

con = duckdb.connect("stocks.db")
forecasts = []

print("=== 7-Day Stock Forecast ===\n")

for ticker in tickers:
    df = con.execute(
        "SELECT Date as ds, Close as y FROM multi_stocks WHERE Ticker = ? ORDER BY Date",
        [ticker]
    ).fetchdf()

    df["ds"] = pd.to_datetime(df["ds"]).dt.tz_localize(None)

    model = Prophet(daily_seasonality=False, weekly_seasonality=True)
    model.fit(df)

    future = model.make_future_dataframe(periods=7)
    forecast = model.predict(future)

    last_price = df["y"].iloc[-1]
    next_7 = forecast[["ds", "yhat", "yhat_lower", "yhat_upper"]].tail(7)
    predicted_price = round(next_7["yhat"].iloc[-1], 2)
    direction = "UP" if predicted_price > last_price else "DOWN"

    forecasts.append({
        "ticker": ticker,
        "last_price": round(last_price, 2),
        "predicted_price": predicted_price,
        "direction": direction,
        "change": round(predicted_price - last_price, 2),
        "pct_change": round(((predicted_price - last_price) / last_price) * 100, 2)
    })

    print(ticker + " — Current: $" + str(round(last_price, 2)) + " → Predicted: $" + str(predicted_price) + " (" + direction + ")")

con.close()

# Get AI commentary
client = anthropic.Anthropic()
forecast_text = "\n".join([
    r["ticker"] + ": $" + str(r["last_price"]) + " → $" + str(r["predicted_price"]) + " (" + r["direction"] + " " + str(r["pct_change"]) + "%)"
    for r in forecasts
])

message = client.messages.create(
    model="claude-opus-4-5",
    max_tokens=1024,
    messages=[
        {
            "role": "user",
            "content": "You are a financial analyst. Based on these 7-day price forecasts, give me a brief plain text commentary on which stocks look most promising and which to watch carefully. No markdown.\n\n" + forecast_text
        }
    ]
)

print("\n=== AI Forecast Commentary ===\n")
print(message.content[0].text)
