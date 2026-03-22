"""
super_ensemble.py — Canonical 3-model ensemble forecast for all 24 tickers.
Supersedes ensemble_forecast.py (kept for reference but this is the source of truth).

Models:
  1. Tuned Prophet          (weight 0.35)
  2. Signal-Enhanced Prophet with RSI/ATR/OBV regressors (weight 0.35)
  3. ARIMA(5,1,0)           (weight 0.30)

Outputs:
  - super_baseline.json   (live forecast consumed by dashboard + confidence_filter)
  - snapshots/<date>.json (historical archive for backtest accuracy tracking)
"""

import duckdb
import pandas as pd
import pandas_ta as ta
from prophet import Prophet
from statsmodels.tsa.arima.model import ARIMA
import anthropic
import json
import os
from datetime import datetime
import warnings

warnings.filterwarnings("ignore")

TICKERS = [
    "AAPL", "TSLA", "NVDA", "MSFT", "AMZN", "META", "GOOGL", "AMD", "PLTR",
    "COP", "EQT", "VST", "CAT", "GEV", "PWR", "LLY", "UNH", "ISRG",
    "WMT", "COST", "PG", "XLU", "NEE", "VNQ"
]

WEIGHTS = {"tuned_prophet": 0.35, "signal_prophet": 0.35, "arima": 0.30}


def rsi_signal_label(rsi_value: float) -> str:
    if rsi_value >= 70:
        return "OVERBOUGHT"
    if rsi_value <= 30:
        return "OVERSOLD"
    return "NEUTRAL"


con = duckdb.connect("stocks.db")
baseline = {}

print("=== Super Ensemble Forecast (Tuned Prophet + Signal Prophet + ARIMA) ===\n")
print(f"{'Ticker':<8} {'Last':>8} {'Pred':>8} {'Dir':<5} {'Pct':>7} {'Lower':>8} {'Upper':>8} {'RSI':>6}")
print("-" * 70)

for ticker in TICKERS:
    df = con.execute(
        """
        SELECT Date as ds, High, Low, Close as y, Volume
        FROM multi_stocks
        WHERE Ticker = ?
        ORDER BY Date
        """,
        [ticker]
    ).fetchdf()

    if df.empty or len(df) < 60:
        print(f"{ticker:<8} — Not enough data (need 60+, got {len(df)})")
        continue

    df["ds"] = pd.to_datetime(df["ds"]).dt.tz_localize(None)
    df["y"]      = df["y"].astype(float)
    df["High"]   = df["High"].astype(float)
    df["Low"]    = df["Low"].astype(float)
    df["Volume"] = df["Volume"].astype(float)

    # ── Technical indicators ────────────────────────────────────────────────
    df["rsi"] = ta.rsi(df["y"], length=14)
    df["atr"] = ta.atr(df["High"], df["Low"], df["y"], length=14)   # fixed: proper H/L/C
    df["obv"] = ta.obv(df["y"], df["Volume"])

    # Normalized regressors (0-1 range for Prophet)
    df["rsi_norm"] = df["rsi"] / 100.0
    df["atr_norm"] = df["atr"] / (df["y"] + 1e-9)
    df["obv_norm"] = (df["obv"] - df["obv"].mean()) / (df["obv"].std() + 1e-9)

    df2 = df.dropna().copy()

    if df2.empty or len(df2) < 30:
        print(f"{ticker:<8} — Not enough data after indicator warmup")
        continue

    # ── Model 1: Tuned base Prophet ─────────────────────────────────────────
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
    pred1       = round(float(f1["yhat"].iloc[-1]), 2)
    lower1      = round(float(f1["yhat_lower"].iloc[-1]), 2)
    upper1      = round(float(f1["yhat_upper"].iloc[-1]), 2)

    # ── Model 2: Signal-Enhanced Prophet (RSI + ATR + OBV regressors) ───────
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
    pred2       = round(float(f2["yhat"].iloc[-1]), 2)
    lower2      = round(float(f2["yhat_lower"].iloc[-1]), 2)
    upper2      = round(float(f2["yhat_upper"].iloc[-1]), 2)

    # ── Model 3: ARIMA(5,1,0) ───────────────────────────────────────────────
    arima_model = ARIMA(df["y"], order=(5, 1, 0)).fit()
    pred3 = round(float(arima_model.forecast(steps=7).iloc[-1]), 2)
    # ARIMA doesn't give prediction intervals easily; use Prophet average for bounds
    lower3 = pred3
    upper3 = pred3

    # ── Weighted ensemble ───────────────────────────────────────────────────
    w = WEIGHTS
    predicted_price = round(
        (pred1 * w["tuned_prophet"]) +
        (pred2 * w["signal_prophet"]) +
        (pred3 * w["arima"]),
        2
    )
    # Confidence interval: weighted average of Prophet bounds (ARIMA holds at point estimate)
    lower = round(
        (lower1 * w["tuned_prophet"]) +
        (lower2 * w["signal_prophet"]) +
        (pred3  * w["arima"]),
        2
    )
    upper = round(
        (upper1 * w["tuned_prophet"]) +
        (upper2 * w["signal_prophet"]) +
        (pred3  * w["arima"]),
        2
    )

    last_price  = round(float(df["y"].iloc[-1]), 2)
    direction   = "UP" if predicted_price > last_price else "DOWN"
    pct_change  = round(((predicted_price - last_price) / last_price) * 100, 2)

    current_rsi        = round(float(df2["rsi"].iloc[-1]), 1)
    current_atr        = round(float(df2["atr"].iloc[-1]), 4)
    current_obv        = round(float(df2["obv"].iloc[-1]), 2)
    current_rsi_signal = rsi_signal_label(current_rsi)

    baseline[ticker] = {
        "last_price":         last_price,
        "predicted_price":    predicted_price,
        "lower":              lower,
        "upper":              upper,
        "forecast_date":      datetime.now().strftime("%Y-%m-%d"),
        "direction":          direction,
        "pct_change":         pct_change,
        "rsi":                current_rsi,
        "rsi_signal":         current_rsi_signal,
        "atr":                current_atr,
        "obv":                current_obv,
        "pred_tuned_prophet": pred1,
        "pred_signal_prophet":pred2,
        "pred_arima":         pred3
    }

    arrow = "▲" if direction == "UP" else "▼"
    print(
        f"{ticker:<8} ${last_price:>8.2f} ${predicted_price:>8.2f} "
        f"{arrow}{direction:<4} {pct_change:>+6.2f}% "
        f"${lower:>8.2f} ${upper:>8.2f} RSI={current_rsi}"
    )

con.close()

# ── Save live forecast ──────────────────────────────────────────────────────
with open("super_baseline.json", "w") as f:
    json.dump(baseline, f, indent=2)
print(f"\nSaved super_baseline.json  ({len(baseline)} tickers)")

# ── Archive snapshot for historical accuracy tracking ───────────────────────
snapshot_dir = "snapshots"
os.makedirs(snapshot_dir, exist_ok=True)
snapshot_path = os.path.join(snapshot_dir, datetime.now().strftime("%Y-%m-%d") + ".json")
with open(snapshot_path, "w") as f:
    json.dump(baseline, f, indent=2)
print(f"Archived snapshot → {snapshot_path}")

# ── AI commentary ───────────────────────────────────────────────────────────
forecast_text = "\n".join([
    f"{t}: ${v['last_price']} -> ${v['predicted_price']} "
    f"({v['direction']} {v['pct_change']:+.2f}%) "
    f"Range [${v['lower']} - ${v['upper']}] "
    f"RSI={v['rsi']} {v['rsi_signal']}"
    for t, v in baseline.items()
])

try:
    client = anthropic.Anthropic()
    message = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=1024,
        messages=[{
            "role": "user",
            "content": (
                "You are a financial analyst. Based on these 3-model ensemble forecasts "
                "(tuned Prophet + signal-enhanced Prophet + ARIMA), give a concise plain-text "
                "assessment: which names have the strongest directional conviction, any notable "
                "RSI extremes, and widest uncertainty ranges. No markdown.\n\n" + forecast_text
            )
        }]
    )
    print("\n=== AI Commentary ===\n")
    print(message.content[0].text)
except Exception as e:
    print(f"\nAI commentary unavailable: {e}")
