"""
validate_forecast.py — Rolling backtest for the super ensemble forecast.

How it works:
  - Compares the most recent predicted_price in super_baseline.json to today's
    actual close price, records the error and direction correctness.
  - Accumulates results in the forecast_accuracy DuckDB table over time.
  - On each run it adds one new row per ticker — run it daily for a rolling record.
  - Prints a full per-ticker rolling accuracy table and overall direction accuracy.

Note: snapshot-based 7-day-ahead validation will improve as snapshots/ accumulates.
"""

import duckdb
import json
import anthropic
from datetime import datetime

# ── Load forecast baseline ──────────────────────────────────────────────────
with open("super_baseline.json") as f:
    baseline = json.load(f)

con = duckdb.connect("stocks.db")

# ── Ensure table exists (safe to run any time) ──────────────────────────────
con.execute("""
    CREATE TABLE IF NOT EXISTS forecast_accuracy (
        ticker              VARCHAR,
        forecast_date       DATE,
        predicted_price     DOUBLE,
        actual_price        DOUBLE,
        abs_pct_error       DOUBLE,
        direction_predicted VARCHAR,
        direction_actual    VARCHAR,
        direction_correct   BOOLEAN,
        accuracy_label      VARCHAR
    )
""")

today = datetime.now().strftime("%Y-%m-%d")

# ── Avoid duplicate entries for the same date ───────────────────────────────
already_logged = set(
    row[0] for row in con.execute(
        "SELECT ticker FROM forecast_accuracy WHERE forecast_date = ?", [today]
    ).fetchall()
)

results = []

print("=== Forecast Validation === " + today + "\n")
print(f"{'Ticker':<8} {'Predicted':>10} {'Actual':>10} {'Error%':>8}  {'Dir?':<6} {'Label'}")
print("-" * 55)

for ticker, data in baseline.items():
    actual_row = con.execute(
        "SELECT Close FROM multi_stocks WHERE Ticker = ? ORDER BY Date DESC LIMIT 1",
        [ticker]
    ).fetchone()

    if not actual_row:
        continue

    actual_price     = round(float(actual_row[0]), 2)
    predicted        = data["predicted_price"]
    last_price       = data["last_price"]
    diff             = round(actual_price - predicted, 2)
    abs_pct_error    = round(abs(diff) / max(predicted, 0.01) * 100, 2)
    accuracy_label   = "EXACT" if abs_pct_error < 1 else "CLOSE" if abs_pct_error < 3 else "OFF"

    direction_predicted = data.get("direction", "N/A")
    direction_actual    = "UP" if actual_price > last_price else "DOWN"
    direction_correct   = direction_predicted == direction_actual
    dir_icon            = "Y" if direction_correct else "N"

    results.append({
        "ticker":               ticker,
        "predicted":            predicted,
        "actual":               actual_price,
        "abs_pct_error":        abs_pct_error,
        "accuracy_label":       accuracy_label,
        "direction_predicted":  direction_predicted,
        "direction_actual":     direction_actual,
        "direction_correct":    direction_correct,
    })

    print(
        f"{ticker:<8} ${predicted:>9.2f} ${actual_price:>9.2f} "
        f"{abs_pct_error:>7.2f}%  {dir_icon:<6} {accuracy_label}"
    )

    # Only insert if we haven't logged today yet
    if ticker not in already_logged:
        con.execute("""
            INSERT INTO forecast_accuracy
            (ticker, forecast_date, predicted_price, actual_price,
             abs_pct_error, direction_predicted, direction_actual,
             direction_correct, accuracy_label)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, [
            ticker, today, predicted, actual_price,
            abs_pct_error, direction_predicted, direction_actual,
            direction_correct, accuracy_label
        ])

# ── Today's summary ─────────────────────────────────────────────────────────
if results:
    correct_dirs  = sum(1 for r in results if r["direction_correct"])
    total         = len(results)
    dir_acc       = round(correct_dirs / total * 100, 1)
    avg_err       = round(sum(r["abs_pct_error"] for r in results) / total, 2)
    exact         = sum(1 for r in results if r["accuracy_label"] == "EXACT")
    close         = sum(1 for r in results if r["accuracy_label"] == "CLOSE")
    off           = sum(1 for r in results if r["accuracy_label"] == "OFF")

    print(f"\n{'-'*55}")
    print(f"Today   Direction accuracy: {correct_dirs}/{total} ({dir_acc}%)")
    print(f"Today   Avg price error:    {avg_err}%")
    print(f"Today   EXACT(<1%): {exact}  CLOSE(<3%): {close}  OFF: {off}")

# ── Rolling accuracy from accumulated history ────────────────────────────────
rolling = con.execute("""
    SELECT
        ticker,
        COUNT(*)                                                    AS days,
        ROUND(AVG(abs_pct_error), 2)                               AS avg_err_pct,
        ROUND(SUM(CASE WHEN direction_correct THEN 1 ELSE 0 END)
              * 100.0 / COUNT(*), 1)                               AS dir_acc_pct,
        SUM(CASE WHEN accuracy_label = 'EXACT' THEN 1 ELSE 0 END) AS exact,
        SUM(CASE WHEN accuracy_label = 'CLOSE' THEN 1 ELSE 0 END) AS close,
        SUM(CASE WHEN accuracy_label = 'OFF'   THEN 1 ELSE 0 END) AS off
    FROM forecast_accuracy
    GROUP BY ticker
    ORDER BY dir_acc_pct DESC, avg_err_pct ASC
""").fetchdf()

overall = con.execute("""
    SELECT
        COUNT(*)                                                     AS total_obs,
        ROUND(AVG(abs_pct_error), 2)                                AS avg_err,
        ROUND(SUM(CASE WHEN direction_correct THEN 1 ELSE 0 END)
              * 100.0 / COUNT(*), 1)                                AS dir_acc,
        SUM(CASE WHEN accuracy_label = 'EXACT' THEN 1 ELSE 0 END)  AS exact,
        SUM(CASE WHEN accuracy_label = 'CLOSE' THEN 1 ELSE 0 END)  AS close
    FROM forecast_accuracy
""").fetchone()

con.close()

print(f"\n{'='*65}")
print("  ROLLING BACKTEST - ALL TIME")
print(f"{'='*65}")
print(rolling.to_string(index=False))
print(f"\n  Overall ({overall[0]} obs): "
      f"Dir accuracy={overall[2]}%  "
      f"Avg error={overall[1]}%  "
      f"EXACT={overall[3]}  CLOSE={overall[4]}")
print(f"{'='*65}")

# ── AI assessment ────────────────────────────────────────────────────────────
result_text = "\n".join([
    f"{r['ticker']}: pred=${r['predicted']} actual=${r['actual']} "
    f"error={r['abs_pct_error']}% {r['accuracy_label']} dir={r['direction_correct']}"
    for r in results
])

try:
    client = anthropic.Anthropic()
    message = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=400,
        messages=[{
            "role": "user",
            "content": (
                "You are a quant analyst reviewing model validation results. "
                "Give a 3-sentence plain-text assessment: overall accuracy level, "
                "which tickers the model handles best vs worst, and one practical "
                "improvement suggestion. No markdown.\n\n" + result_text
            )
        }]
    )
    print("\n=== AI Validation Assessment ===\n")
    print(message.content[0].text)
except Exception as e:
    print(f"\nAI assessment unavailable: {e}")
