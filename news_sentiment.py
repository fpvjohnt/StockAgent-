import requests
import json
import anthropic
import time
from datetime import datetime

with open("config.json") as f:
    config = json.load(f)

API_KEY = config["alpha_vantage_key"]

tickers = ["AAPL", "TSLA", "NVDA", "MSFT", "AMZN", "META", "GOOGL", "AMD", "PLTR",
           "COP", "EQT", "VST", "CAT", "GEV", "PWR", "LLY", "UNH", "ISRG",
           "WMT", "COST", "PG", "XLU", "NEE", "VNQ"]

sentiment_results = {}

print("=== News Sentiment Analysis (24 Stocks) ===\n")
print("Fetching news with 15 second delay between each...\n")

for ticker in tickers:
    url = f"https://www.alphavantage.co/query?function=NEWS_SENTIMENT&tickers={ticker}&limit=10&apikey={API_KEY}"
    response = requests.get(url)
    data = response.json()

    articles = data.get("feed", [])
    if not articles:
        print(ticker + " — No news found\n")
        time.sleep(15)
        continue

    scores = []
    headlines = []

    for article in articles:
        for ts in article.get("ticker_sentiment", []):
            if ts["ticker"] == ticker:
                score = float(ts["ticker_sentiment_score"])
                scores.append(score)
                headlines.append(article["title"])
                break

    if scores:
        avg_score = round(sum(scores) / len(scores), 4)
        if avg_score >= 0.35:
            label = "BULLISH"
        elif avg_score >= 0.15:
            label = "SOMEWHAT-BULLISH"
        elif avg_score <= -0.35:
            label = "BEARISH"
        elif avg_score <= -0.15:
            label = "SOMEWHAT-BEARISH"
        else:
            label = "NEUTRAL"

        sentiment_results[ticker] = {
            "avg_score": avg_score,
            "label": label,
            "article_count": len(scores),
            "headlines": headlines[:3]
        }

        print(ticker + " — " + label + " (score: " + str(avg_score) + ", articles: " + str(len(scores)) + ")")
        for h in headlines[:2]:
            print("  • " + h[:80])
        print()

    time.sleep(15)

with open("news_sentiment.json", "w") as f:
    json.dump(sentiment_results, f, indent=2)

# AI commentary
client = anthropic.Anthropic()
sentiment_text = "\n".join([
    ticker + ": " + v["label"] + " (score: " + str(v["avg_score"]) + ", " + str(v["article_count"]) + " articles)"
    for ticker, v in sentiment_results.items()
])

message = client.messages.create(
    model="claude-sonnet-4-20250514",
    max_tokens=1024,
    messages=[
        {
            "role": "user",
            "content": "You are a financial analyst. Based on these news sentiment scores across tech, energy, healthcare, industrial, defensive and utility stocks, give me a plain text assessment of market sentiment by sector. Flag any strong bullish or bearish signals. No markdown.\n\n" + sentiment_text
        }
    ]
)

print("=== AI News Sentiment Commentary ===\n")
print(message.content[0].text)
