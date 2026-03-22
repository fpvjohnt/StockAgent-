import duckdb
import pandas as pd
import pandas_ta as ta
import numpy as np
from xgboost import XGBClassifier
from sklearn.ensemble import RandomForestClassifier, VotingClassifier
from sklearn.metrics import accuracy_score
import json
import warnings
from datetime import datetime
warnings.filterwarnings("ignore")

tickers = ["AAPL", "TSLA", "NVDA", "MSFT", "AMZN", "META", "GOOGL", "AMD", "PLTR",
           "COP", "EQT", "VST", "CAT", "GEV", "PWR", "LLY", "UNH", "ISRG",
           "WMT", "COST", "PG", "XLU", "NEE", "VNQ"]

con = duckdb.connect("stocks.db")
results = {}

print("=== UP/DOWN Direction Classifier (RF + XGBoost Ensemble) ===\n")

for ticker in tickers:
    df = con.execute(
        "SELECT Date as date, Open as open, High as high, Low as low, Close as close, Volume as volume FROM multi_stocks WHERE Ticker = ? ORDER BY Date",
        [ticker]
    ).fetchdf()

    df["date"] = pd.to_datetime(df["date"])
    df["close"] = df["close"].astype(float)
    df["high"] = df["high"].astype(float)
    df["low"] = df["low"].astype(float)
    df["open"] = df["open"].astype(float)
    df["volume"] = df["volume"].astype(float)

    # Original features
    df["return_1d"] = df["close"].pct_change(1)
    df["return_3d"] = df["close"].pct_change(3)
    df["return_5d"] = df["close"].pct_change(5)
    df["return_10d"] = df["close"].pct_change(10)
    df["volatility_7d"] = df["return_1d"].rolling(7).std()
    df["volatility_14d"] = df["return_1d"].rolling(14).std()
    df["volatility_21d"] = df["return_1d"].rolling(21).std()
    df["volume_mean_30d"] = df["volume"].rolling(30).mean()
    df["volume_delta"] = df["volume"] / df["volume_mean_30d"]
    df["volume_zscore"] = (df["volume"] - df["volume_mean_30d"]) / (df["volume"].rolling(30).std() + 1e-9)
    df["ma_7"] = df["close"].rolling(7).mean()
    df["ma_21"] = df["close"].rolling(21).mean()
    df["ma_50"] = df["close"].rolling(50).mean()
    df["ma_cross_7_21"] = df["ma_7"] - df["ma_21"]
    df["ma_cross_21_50"] = df["ma_21"] - df["ma_50"]

    # Enhanced features
    macd = ta.macd(df["close"])
    df["macd_hist"] = macd["MACDh_12_26_9"]
    df["macd_cross"] = macd["MACD_12_26_9"] - macd["MACDs_12_26_9"]
    df["cci_20"] = ta.cci(df["high"], df["low"], df["close"], length=20)
    stoch = ta.stoch(df["high"], df["low"], df["close"])
    df["stoch_k"] = stoch["STOCHk_14_3_3"]
    df["williams_r"] = ta.willr(df["high"], df["low"], df["close"], length=14)
    df["vol_regime"] = df["close"].pct_change().rolling(10).std()
    df["vol_vs_avg"] = df["vol_regime"] / (df["close"].pct_change().rolling(30).std() + 1e-9)
    df["price_vs_52wk_high"] = df["close"] / (df["close"].rolling(60).max() + 1e-9)
    df["price_vs_20d_high"] = df["close"] / (df["close"].rolling(20).max() + 1e-9)
    bb = ta.bbands(df["close"])
    bb_cols = [c for c in bb.columns if "BBP" in c]
    df["bb_position"] = bb[bb_cols[0]] if bb_cols else 0.5

    # Target
    df["target"] = (df["close"].shift(-1) > df["close"]).astype(int)
    df = df.dropna()

    if len(df) < 20:
        print(ticker + " — Not enough data\n")
        continue

    features = [
        "return_1d", "return_3d", "return_5d", "return_10d",
        "volatility_7d", "volatility_14d", "volatility_21d",
        "volume_delta", "volume_zscore",
        "ma_cross_7_21", "ma_cross_21_50",
        "macd_hist", "macd_cross",
        "cci_20", "stoch_k", "williams_r",
        "vol_regime", "vol_vs_avg",
        "price_vs_52wk_high", "price_vs_20d_high",
        "bb_position"
    ]

    X = df[features]
    y = df["target"]

    split = len(df) - 20
    X_train, X_test = X.iloc[:split], X.iloc[split:]
    y_train, y_test = y.iloc[:split], y.iloc[split:]

    # RF + XGBoost voting ensemble
    rf = RandomForestClassifier(
        n_estimators=200,
        max_depth=8,
        random_state=42
    )
    xgb = XGBClassifier(
        n_estimators=200,
        max_depth=6,
        learning_rate=0.05,
        use_label_encoder=False,
        eval_metric="logloss"
    )
    model = VotingClassifier(
        estimators=[("rf", rf), ("xgb", xgb)],
        voting="soft"
    )
    model.fit(X_train, y_train)

    y_pred = model.predict(X_test)
    accuracy = round(float(accuracy_score(y_test, y_pred) * 100), 1)

    latest_features = X.iloc[-1:].values
    tomorrow_direction = model.predict(latest_features)[0]
    tomorrow_prob = model.predict_proba(latest_features)[0]
    direction_label = "UP" if tomorrow_direction == 1 else "DOWN"
    confidence = round(float(max(tomorrow_prob) * 100), 1)

    results[ticker] = {
        "direction": direction_label,
        "confidence": confidence,
        "accuracy": accuracy
    }

    print(ticker + " — Predicted: " + direction_label + " (confidence: " + str(confidence) + "%) | Model accuracy: " + str(accuracy) + "%")

con.close()

# Save to JSON
with open("direction_predictions.json", "w") as f:
    json.dump(results, f, indent=2)

# Save to DuckDB
con2 = duckdb.connect("stocks.db")
con2.execute("""
    CREATE TABLE IF NOT EXISTS direction_history (
        ticker VARCHAR,
        prediction_date DATE,
        direction VARCHAR,
        confidence DOUBLE,
        model_accuracy DOUBLE
    )
""")
for ticker, r in results.items():
    con2.execute("""
        INSERT INTO direction_history VALUES (?, ?, ?, ?, ?)
    """, [ticker, datetime.now().strftime("%Y-%m-%d"),
          r["direction"], r["confidence"], r["accuracy"]])
con2.close()

print("\nDirection predictions saved!")
print("\n=== Summary ===")
for ticker, r in results.items():
    bar = "🟢" if r["direction"] == "UP" else "🔴"
    print(bar + " " + ticker + " — " + r["direction"] + " " + str(r["confidence"]) + "% confidence (model accuracy: " + str(r["accuracy"]) + "%)")
