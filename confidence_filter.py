import json

tickers = [
    "AAPL", "TSLA", "NVDA", "MSFT", "AMZN", "META", "GOOGL", "AMD", "PLTR",
    "COP", "EQT", "VST", "CAT", "GEV", "PWR", "LLY", "UNH", "ISRG",
    "WMT", "COST", "PG", "XLU", "NEE", "VNQ"
]

with open("super_baseline.json") as f:
    ensemble = json.load(f)

with open("direction_predictions.json") as f:
    classifier = json.load(f)

with open("news_sentiment.json") as f:
    news = json.load(f)

print("=== Confidence Filter — Accuracy-Aware Signals ===\n")
print(f"{'Ticker':<8} {'Ens':<6} {'Cls':<14} {'Acc':<8} {'News':<14} {'Align':<6} {'Signal'}")
print("-" * 95)

results = {}

for ticker in tickers:
    fc = ensemble.get(ticker, {})
    ensemble_dir = fc.get("direction", "N/A")

    cl = classifier.get(ticker, {})
    classifier_dir = cl.get("direction", "N/A")
    classifier_conf = round(float(cl.get("confidence", 0) or 0), 1)
    model_accuracy = round(float(cl.get("accuracy", 0) or 0), 1)

    nw = news.get(ticker, {})
    news_score = round(float(nw.get("avg_score", 0) or 0), 3)

    if news_score >= 0.15:
        news_dir = "UP"
    elif news_score <= -0.15:
        news_dir = "DOWN"
    else:
        news_dir = "NEUTRAL"

    up_count = 0
    down_count = 0

    if ensemble_dir == "UP":
        up_count += 1
    elif ensemble_dir == "DOWN":
        down_count += 1

    if classifier_dir == "UP":
        up_count += 1
    elif classifier_dir == "DOWN":
        down_count += 1

    if news_dir == "UP":
        up_count += 1
    elif news_dir == "DOWN":
        down_count += 1

    # Net alignment: positive = bullish consensus, negative = bearish, 0 = split
    # abs() gives consensus strength 0-3 regardless of direction
    vote_alignment = abs(up_count - down_count)

    # Phase 1 gating rules
    if model_accuracy < 50:
        signal = "LOW CONFIDENCE"
        signal_icon = "🟡"
    elif ensemble_dir in ["UP", "DOWN"] and classifier_dir in ["UP", "DOWN"] and ensemble_dir != classifier_dir:
        signal = "CONFLICTED"
        signal_icon = "⚠️"
    elif ensemble_dir == "UP" and classifier_dir == "UP" and news_dir == "UP" and classifier_conf >= 55:
        signal = "STRONG BUY"
        signal_icon = "🟢🟢"
    elif ensemble_dir == "DOWN" and classifier_dir == "DOWN" and news_dir == "DOWN" and classifier_conf >= 55:
        signal = "STRONG SELL"
        signal_icon = "🔴🔴"
    elif up_count >= 2 and classifier_conf >= 55:
        signal = "MODERATE BUY"
        signal_icon = "🟢"
    elif down_count >= 2 and classifier_conf >= 55:
        signal = "MODERATE SELL"
        signal_icon = "🔴"
    else:
        signal = "NO SIGNAL"
        signal_icon = "⚪"

    results[ticker] = {
        "ensemble": ensemble_dir,
        "classifier": classifier_dir,
        "classifier_confidence": classifier_conf,
        "model_accuracy": model_accuracy,
        "news": news_dir,
        "news_score": news_score,
        "vote_alignment": vote_alignment,
        "signal": signal
    }

    cls_text = f"{classifier_dir} {classifier_conf}%"
    acc_text = f"{model_accuracy}%"
    news_text = f"{news_dir} {news_score}"

    print(
        ticker.ljust(8) +
        ensemble_dir.ljust(6) +
        cls_text.ljust(14) +
        acc_text.ljust(8) +
        news_text.ljust(14) +
        str(vote_alignment).ljust(6) +
        signal_icon + " " + signal
    )

with open("confidence_signals.json", "w") as f:
    json.dump(results, f, indent=2)

print("\nSaved to confidence_signals.json")
print("Tickers written:", len(results))
