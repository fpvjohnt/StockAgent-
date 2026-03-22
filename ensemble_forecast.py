# DEPRECATED — superseded by super_ensemble.py (canonical forecast script).
# super_ensemble.py adds: confidence intervals, archiving, richer output fields,
# and is the single source of truth for super_baseline.json.
# This file is kept for reference only. Do not run it.

import duckdb
import pandas as pd
import pandas_ta as ta
from prophet import Prophet
from statsmodels.tsa.arima.model import ARIMA
import json
from datetime import datetime
import warnings

warnings.filterwarnings("ignore")

tickers = [
    "AAPL", "TSLA", "NVDA", "MSFT", "AMZN", "META", "GOOGL", "AMD", "PLTR",
    "COP", "EQT", "VST", "CAT", "GEV", "PWR", "LLY", "UNH", "ISRG",
    "WMT", "COST", "PG", "XLU", "NEE", "VNQ"
]

def rsi_signal_label(rsi_value: float) -> str:
    if rsi_value >= 70:
        return "OVERBOUGHT"
    if rsi_value <= 30:
        return "OVERSOLD"
    return "NEUTRAL"

con = duckdb.connect("stocks.db")
baseline = {}

print("=== Ensemble Forecast -> super_baseline.json ===\n")

for ticker in tickers:
    df = con.execute(
        """
        SELECT
            Date as ds,
            High,
            Low,
            Close as y,
            Volume
        FROM multi_stocks
        WHERE Ticker = ?
        ORDER BY Date
        """,
        [ticker]
    ).fetchdf()

    if df.empty or len(df) < 60:
        print(ticker + " — Not enough data\n")
        continue

    df["ds"] = pd.to_datetime(df["ds"]).dt.tz_localize(None)
    df["y"] = df["y"].astype(float)
    df["High"] = df["High"].astype(float)
    df["Low"] = df["Low"].astype(float)
    df["Volume"] = df["Volume"].astype(float)

    # Technical indicators
    df["rsi"] = ta.rsi(df["y"], length=14)
    df["atr"] = ta.atr(df["High"], df["Low"], df["y"], length=14)
    df["obv"] = ta.obv(df["y"], df["Volume"])

    # Normalized regressors for signal-enhanced Prophet
    df["rsi_norm"] = df["rsi"] / 100.0
    df["atr_norm"] = df["atr"] / (df["y"] + 1e-9)
    df["obv_norm"] = (df["obv"] - df["obv"].mean()) / (df["obv"].std() + 1e-9)

    df2 = df.dropna().copy()

    if df2.empty or len(df2) < 30:
        print(ticker + " — Not enough signal data\n")
        continue

    # Model 1: base Prophet
    m1 = Prophet(
        changepoint_prior_scale=0.3,
        seasonality_prior_scale=10,
        seasonality_mode="multiplicative",
        yearly_seasonality=True,
        weekly_seasonality=True,
        daily_seasonality=False
    )
    m1.add_country_holidays(country_name="US")
    m1.fit(df[["ds", "y"]])

    future1 = m1.make_future_dataframe(periods=7)
    f1 = m1.predict(future1)
    pred1 = round(float(f1["yhat"].iloc[-1]), 2)

    # Model 2: signal-enhanced Prophet
    m2 = Prophet(
        changepoint_prior_scale=0.3,
        seasonality_prior_scale=10,
        seasonality_mode="multiplicative",
        yearly_seasonality=True,
        weekly_seasonality=True,
        daily_seasonality=False
    )
    m2.add_country_holidays(country_name="US")
    m2.add_regressor("rsi_norm")
    m2.add_regressor("atr_norm")
    m2.add_regressor("obv_norm")
    m2.fit(df2[["ds", "y", "rsi_norm", "atr_norm", "obv_norm"]])

    future2 = m2.make_future_dataframe(periods=7)
    future2["rsi_norm"] = float(df2["rsi_norm"].iloc[-1])
    future2["atr_norm"] = float(df2["atr_norm"].iloc[-1])
    future2["obv_norm"] = float(df2["obv_norm"].iloc[-1])

    f2 = m2.predict(future2)
    pred2 = round(float(f2["yhat"].iloc[-1]), 2)

    # Model 3: ARIMA
    arima = ARIMA(df["y"], order=(5, 1, 0)).fit()
    pred3 = round(float(arima.forecast(steps=7).iloc[-1]), 2)

    # Ensemble forecast
    predicted_price = round((pred1 * 0.35) + (pred2 * 0.35) + (pred3 * 0.30), 2)
    last_price = round(float(df["y"].iloc[-1]), 2)
    direction = "UP" if predicted_price > last_price else "DOWN"
    pct_change = round(((predicted_price - last_price) / last_price) * 100, 2)

    current_rsi = round(float(df2["rsi"].iloc[-1]), 1)
    current_atr = round(float(df2["atr"].iloc[-1]), 4)
    current_obv = round(float(df2["obv"].iloc[-1]), 2)
    current_rsi_signal = rsi_signal_label(current_rsi)

    baseline[ticker] = {
        "last_price": last_price,
        "predicted_price": predicted_price,
        "forecast_date": datetime.now().strftime("%Y-%m-%d"),
        "direction": direction,
        "pct_change": pct_change,
        "rsi": current_rsi,
        "rsi_signal": current_rsi_signal,
        "atr": current_atr,
        "obv": current_obv,
        "pred_tuned_prophet": pred1,
        "pred_signal_prophet": pred2,
        "pred_arima": pred3
    }

    print(
        ticker
        + " — Current: $" + str(last_price)
        + " | Predicted: $" + str(predicted_price)
        + " | " + direction
        + " " + str(pct_change) + "%"
        + " | RSI=" + str(current_rsi) + " " + current_rsi_signal
        + " | ATR=" + str(current_atr)
    )

con.close()

with open("super_baseline.json", "w") as f:
    json.dump(baseline, f, indent=2)

print("\nSaved to super_baseline.json")
print("Tickers written:", len(baseline))
