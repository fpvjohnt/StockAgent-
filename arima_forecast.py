import duckdb
import pandas as pd
from statsmodels.tsa.arima.model import ARIMA
import warnings
warnings.filterwarnings("ignore")

tickers = ["AAPL", "TSLA", "NVDA", "MSFT", "AMZN", "META", "GOOGL", "AMD", "PLTR"]

con = duckdb.connect("stocks.db")

print("=== ARIMA Forecast ===\n")

for ticker in tickers:
    df = con.execute(
        "SELECT Date as ds, Close as y FROM multi_stocks WHERE Ticker = ? ORDER BY Date",
        [ticker]
    ).fetchdf()

    df["ds"] = pd.to_datetime(df["ds"]).dt.tz_localize(None)
    df["y"] = df["y"].astype(float)

    model = ARIMA(df["y"], order=(5, 1, 0))
    fit = model.fit()

    forecast = fit.forecast(steps=7)
    predicted = round(float(forecast.iloc[-1]), 2)
    last_price = round(float(df["y"].iloc[-1]), 2)
    direction = "UP" if predicted > last_price else "DOWN"
    pct = round(((predicted - last_price) / last_price) * 100, 2)

    print(ticker + " — Current: $" + str(last_price) + " → Predicted: $" + str(predicted) + " (" + direction + " " + str(pct) + "%)")

con.close()
