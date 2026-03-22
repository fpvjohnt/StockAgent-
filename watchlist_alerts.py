"""
watchlist_alerts.py — Scans all signal data and flags actionable alerts.

Alert types:
  NEAR TRIGGER   — NO SIGNAL ticker where confidence is 50-55% (approaching threshold)
                   OR vote_alignment == 3 but blocked by accuracy gate
  RSI EXTREME    — RSI > 70 (overbought) or RSI < 30 (oversold)
  HIGH CONVICTION — STRONG BUY/SELL with conviction score >= 72
  ACCURACY WATCH — Model accuracy < 40% on any ticker (very unreliable)
  CONFLICTED     — Ensemble and classifier pointing opposite directions on a high-conf ticker

Output: alerts.json  (consumed by dashboard_v2.py)
"""

import json
from datetime import datetime

TICKERS = [
    "AAPL", "TSLA", "NVDA", "MSFT", "AMZN", "META", "GOOGL", "AMD", "PLTR",
    "COP", "EQT", "VST", "CAT", "GEV", "PWR", "LLY", "UNH", "ISRG",
    "WMT", "COST", "PG", "XLU", "NEE", "VNQ"
]

SECTOR_MAP = {
    "AAPL": "Technology", "TSLA": "Technology", "NVDA": "Technology", "MSFT": "Technology",
    "AMZN": "Technology", "META": "Technology", "GOOGL": "Technology", "AMD": "Technology",
    "PLTR": "Technology", "COP": "Energy", "EQT": "Energy", "VST": "Energy",
    "CAT": "Industrials", "GEV": "Industrials", "PWR": "Industrials",
    "LLY": "Healthcare", "UNH": "Healthcare", "ISRG": "Healthcare",
    "WMT": "Defensive", "COST": "Defensive", "PG": "Defensive",
    "XLU": "Utilities", "NEE": "Utilities", "VNQ": "Real Estate"
}

# ── Load data sources ────────────────────────────────────────────────────────
with open("super_baseline.json") as f:
    baseline = json.load(f)

with open("confidence_signals.json") as f:
    signals = json.load(f)

try:
    with open("direction_predictions.json") as f:
        classifier = json.load(f)
except FileNotFoundError:
    classifier = {}

alerts = []

def add_alert(ticker, alert_type, priority, message, detail=None):
    alerts.append({
        "ticker":     ticker,
        "sector":     SECTOR_MAP.get(ticker, "Other"),
        "type":       alert_type,
        "priority":   priority,   # 1=high, 2=medium, 3=low
        "message":    message,
        "detail":     detail or "",
        "timestamp":  datetime.now().strftime("%Y-%m-%d %H:%M")
    })

# ── Scan each ticker ─────────────────────────────────────────────────────────
for ticker in TICKERS:
    sg = signals.get(ticker, {})
    fc = baseline.get(ticker, {})
    cl = classifier.get(ticker, {})

    signal          = sg.get("signal", "N/A")
    conf            = float(sg.get("classifier_confidence", 0) or 0)
    accuracy        = float(sg.get("model_accuracy", 0) or 0)
    vote_alignment  = int(sg.get("vote_alignment", 0) or 0)
    ensemble_dir    = sg.get("ensemble", "N/A")
    classifier_dir  = sg.get("classifier", "N/A")

    rsi             = float(fc.get("rsi", 50) or 50)
    rsi_signal      = fc.get("rsi_signal", "NEUTRAL")
    pct_change      = float(fc.get("pct_change", 0) or 0)
    predicted       = fc.get("predicted_price", "N/A")
    last_price      = fc.get("last_price", "N/A")
    lower           = fc.get("lower", "N/A")
    upper           = fc.get("upper", "N/A")

    # ── HIGH CONVICTION ──────────────────────────────────────────────────────
    if "STRONG BUY" in signal and conf >= 72:
        add_alert(
            ticker, "HIGH CONVICTION", 1,
            f"Strong Buy — conviction {conf:.1f}% | all 3 models aligned",
            f"Ensemble: {ensemble_dir} | Classifier: {classifier_dir} | "
            f"Predicted: ${predicted} ({pct_change:+.2f}%)"
        )
    elif "STRONG SELL" in signal and conf >= 72:
        add_alert(
            ticker, "HIGH CONVICTION SHORT", 1,
            f"Strong Sell — conviction {conf:.1f}% | all 3 models aligned bearish",
            f"Ensemble: {ensemble_dir} | Classifier: {classifier_dir} | "
            f"Predicted: ${predicted} ({pct_change:+.2f}%)"
        )

    # ── NEAR TRIGGER ────────────────────────────────────────────────────────
    if signal == "NO SIGNAL" and vote_alignment == 3 and accuracy >= 50:
        add_alert(
            ticker, "NEAR TRIGGER", 2,
            f"All 3 models aligned {ensemble_dir} but confidence {conf:.1f}% just below threshold",
            f"Raise to 58%+ confidence to unlock signal | Accuracy: {accuracy}%"
        )
    elif signal == "NO SIGNAL" and conf >= 52 and vote_alignment >= 2:
        add_alert(
            ticker, "NEAR TRIGGER", 2,
            f"2+ models aligned {ensemble_dir}, confidence {conf:.1f}% approaching 55% gate",
            f"Vote alignment: {vote_alignment}/3 | Accuracy: {accuracy}%"
        )

    # ── RSI EXTREMES ─────────────────────────────────────────────────────────
    if rsi > 72:
        add_alert(
            ticker, "RSI OVERBOUGHT", 2,
            f"RSI {rsi:.1f} — technically overbought, pullback risk elevated",
            f"Forecast: {ensemble_dir} {pct_change:+.2f}% | Signal: {signal}"
        )
    elif rsi < 28:
        add_alert(
            ticker, "RSI OVERSOLD", 2,
            f"RSI {rsi:.1f} — technically oversold, mean-reversion opportunity",
            f"Forecast: {ensemble_dir} {pct_change:+.2f}% | Signal: {signal}"
        )

    # ── ACCURACY WATCH ───────────────────────────────────────────────────────
    if accuracy < 40 and accuracy > 0:
        add_alert(
            ticker, "ACCURACY WATCH", 3,
            f"Model accuracy {accuracy}% — treat all signals with caution",
            f"Signal: {signal} | Confidence: {conf:.1f}%"
        )

    # ── CONFLICTED HIGH CONFIDENCE ───────────────────────────────────────────
    if signal == "CONFLICTED" and conf >= 70:
        add_alert(
            ticker, "CONFLICTED HIGH CONF", 2,
            f"Conflicted signal but classifier confidence {conf:.1f}% — worth watching for resolution",
            f"Ensemble: {ensemble_dir} vs Classifier: {classifier_dir} | "
            f"Accuracy: {accuracy}%"
        )

    # ── LARGE FORECAST MOVE ──────────────────────────────────────────────────
    if abs(pct_change) >= 5:
        direction_word = "bullish" if pct_change > 0 else "bearish"
        add_alert(
            ticker, "LARGE MOVE FORECAST", 2,
            f"Ensemble forecasts {pct_change:+.2f}% over 7 days — unusually large move",
            f"${last_price} → ${predicted} | Range: ${lower}–${upper} | Signal: {signal}"
        )

# ── Sort by priority then ticker ─────────────────────────────────────────────
alerts.sort(key=lambda a: (a["priority"], a["ticker"]))

# ── Save ─────────────────────────────────────────────────────────────────────
with open("alerts.json", "w") as f:
    json.dump(alerts, f, indent=2)

# ── Print summary ─────────────────────────────────────────────────────────────
priority_labels = {1: "[HIGH]", 2: "[MED] ", 3: "[LOW] "}
print(f"=== Watchlist Alerts === {datetime.now().strftime('%Y-%m-%d %H:%M')}\n")
print(f"{'Pri':<8} {'Ticker':<7} {'Type':<24} {'Message'}")
print("-" * 90)
for a in alerts:
    p = priority_labels.get(a["priority"], "      ")
    print(f"{p}  {a['ticker']:<7} {a['type']:<24} {a['message']}")

print(f"\nTotal alerts: {len(alerts)} "
      f"(High: {sum(1 for a in alerts if a['priority']==1)}, "
      f"Med: {sum(1 for a in alerts if a['priority']==2)}, "
      f"Low: {sum(1 for a in alerts if a['priority']==3)})")
print(f"Saved to alerts.json")
