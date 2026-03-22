import duckdb
import pandas as pd
import pandas_ta as ta
from prophet import Prophet
import anthropic
import json
from datetime import datetime

tickers = ["AAPL", "TSLA", "NVDA", "MSFT", "AMZN", "META", "GOOGL", "AMD", "PLTR"]

con = duckdb.connect("stocks.db")
results = []

print("=== Signal-Enhanced Forecast (OBV + RSI + ATR) ===\n")

for ticker in tickers:
    df = con.execute(
        "SELECT Date as ds, High, Low, Close as y, Volume FROM multi_stocks WHERE Ticker = ? ORDER BY Date",
        [ticker]
    ).fetchdf()

    df["ds"] = pd.to_datetime(df["ds"]).dt.tz_localize(None)
    df["y"] = df["y"].astype(float)
    df["High"] = df["High"].astype(float)
    df["Low"] = df["Low"].astype(float)
    df["Volume"] = df["Volume"].astype(float)

    # Calculate signals
    df["rsi"] = ta.rsi(df["y"], length=14)
    df["atr"] = ta.atr(df["High"], df["Low"], df["y"], length=14)
    df["obv"] = ta.obv(df["y"], df["Volume"])

    # Normalize signals
    df["rsi_norm"] = df["rsi"] / 100
    df["atr_norm"] = df["atr"] / df["y"]
    df["obv_norm"] = (df["obv"] - df["obv"].mean()) / (df["obv"].std() + 1e-9)

    # Drop NaN rows
    df = df.dropna()

    # Build tuned Prophet with regressors
    m = Prophet(
        changepoint_prior_scale=0.3,
        seasonality_prior_scale=10,
        seasonality_mode="multiplicative",
        yearly_seasonality=True,
        weekly_seasonality=True,
        daily_seasonality=False
    )
    m.add_country_holidays(country_name="US")
    m.add_regressor("rsi_norm")
    m.add_regressor("atr_norm")
    m.add_regressor("obv_norm")
    m.fit(df[["ds", "y", "rsi_norm", "atr_norm", "obv_norm"]])

    # Build future dataframe with forward-filled signals
    future = m.make_future_dataframe(periods=7)
    last_rsi = df["rsi_norm"].iloc[-1]
    last_atr = df["atr_norm"].iloc[-1]
    last_obv = df["obv_norm"].iloc[-1]
    future["rsi_norm"] = last_rsi
    future["atr_norm"] = last_atr
    future["obv_norm"] = last_obv

    forecast = m.predict(future)

    last_price = round(float(df["y"].iloc[-1]), 2)
    predicted = round(float(forecast["yhat"].iloc[-1]), 2)
    lower = round(float(forecast["yhat_lower"].iloc[-1]), 2)
    upper = round(float(forecast["yhat_upper"].iloc[-1]), 2)
    direction = "UP" if predicted > last_price else "DOWN"
    pct = round(((predicted - last_price) / last_price) * 100, 2)

    # Current signal readings
    current_rsi = round(float(df["rsi"].iloc[-1]), 1)
    rsi_signal = "OVERBOUGHT" if current_rsi > 70 else "OVERSOLD" if current_rsi < 30 else "NEUTRAL"

    results.append({
        "ticker": ticker,
        "last_price": last_price,
        "predicted": predicted,
        "lower": lower,
        "upper": upper,
        "direction": direction,
        "pct_change": pct,
        "rsi": current_rsi,
        "rsi_signal": rsi_signal
    })

    print(ticker + " — Current: $" + str(last_price))
    print("  Predicted:  $" + str(predicted) + " (" + direction + " " + str(pct) + "%)")
    print("  Range:      $" + str(lower) + " to $" + str(upper))
    print("  RSI:        " + str(current_rsi) + " (" + rsi_signal + ")\n")

con.close()

# Save baseline
baseline = {}
for r in results:
    baseline[r["ticker"]] = {
        "last_price": r["last_price"],
        "predicted_price": r["predicted"],
        "lower": r["lower"],
        "upper": r["upper"],
        "forecast_date": datetime.now().strftime("%Y-%m-%d"),
        "direction": r["direction"],
        "rsi": r["rsi"],
        "rsi_signal": r["rsi_signal"]
    }

with open("signal_baseline.json", "w") as f:
    json.dump(baseline, f, indent=2)

# AI commentary
client = anthropic.Anthropic()
forecast_text = "\n".join([
    r["ticker"] + ": $" + str(r["last_price"]) + " -> $" + str(r["predicted"]) +
    " (" + r["direction"] + " " + str(r["pct_change"]) + "%) RSI=" +
    str(r["rsi"]) + " " + r["rsi_signal"]
    for r in results
])

message = client.messages.create(
    model="claude-opus-4-5",
    max_tokens=1024,
    messages=[
        {
            "role": "user",
            "content": "You are a financial analyst. Based on these signal-enhanced forecasts including RSI momentum indicators, give me a plain text assessment of each stock. Flag any overbought or oversold conditions. No markdown.\n\n" + forecast_text
        }
    ]
)

print("=== AI Signal-Enhanced Commentary ===\n")
print(message.content[0].text)
