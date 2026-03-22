import duckdb
import pandas as pd
from prophet import Prophet
import json
from datetime import datetime

tickers = ["AAPL", "TSLA", "NVDA", "MSFT", "AMZN", "META", "GOOGL", "AMD", "PLTR"]

con = duckdb.connect("stocks.db")
forecasts = {}

print("Saving forecast baseline...\n")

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

    last_price = round(float(df["y"].iloc[-1]), 2)
    predicted_price = round(float(forecast["yhat"].iloc[-1]), 2)

    forecasts[ticker] = {
        "last_price": last_price,
        "predicted_price": predicted_price,
        "forecast_date": datetime.now().strftime("%Y-%m-%d"),
        "direction": "UP" if predicted_price > last_price else "DOWN"
    }

    print(ticker + " saved — $" + str(last_price) + " → $" + str(predicted_price))

con.close()

with open("forecast_baseline.json", "w") as f:
    json.dump(forecasts, f, indent=2)

print("\nBaseline saved to forecast_baseline.json!")
