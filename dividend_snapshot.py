import json
from datetime import datetime
import yfinance as yf

tickers = [
    "AAPL", "TSLA", "NVDA", "MSFT", "AMZN", "META", "GOOGL", "AMD", "PLTR",
    "COP", "EQT", "VST", "CAT", "GEV", "PWR", "LLY", "UNH", "ISRG",
    "WMT", "COST", "PG", "XLU", "NEE", "VNQ"
]

# Optional user settings: CASH / DRIP / UNSET
try:
    with open("dividend_settings.json") as f:
        dividend_settings = json.load(f)
except FileNotFoundError:
    dividend_settings = {}

results = {}

print("=== Dividend Snapshot ===\n")
print(f"{'Ticker':<8} {'Type':<8} {'Pays?':<8} {'Yield %':>8} {'Rate':>10} {'Reinvest':>10}")
print("-" * 60)

for ticker in tickers:
    try:
        t = yf.Ticker(ticker)
        info = t.info

        quote_type = info.get("quoteType", "UNKNOWN")
        dividend_rate = info.get("dividendRate", 0) or 0
        dividend_yield = info.get("dividendYield", 0) or 0
        payout_ratio = info.get("payoutRatio", None)
        ex_dividend = info.get("exDividendDate", None)

        # yfinance usually returns dividendYield as decimal like 0.0123
        if dividend_yield and dividend_yield <= 1:
            dividend_yield_pct = round(dividend_yield * 100, 2)
        else:
            dividend_yield_pct = round(float(dividend_yield), 2) if dividend_yield else 0.0

        pays_dividend = "YES" if (dividend_rate > 0 or dividend_yield_pct > 0) else "NO"

        # Convert Unix timestamp if needed
        if isinstance(ex_dividend, (int, float)):
            ex_dividend_str = datetime.fromtimestamp(ex_dividend).strftime("%Y-%m-%d")
        elif ex_dividend:
            ex_dividend_str = str(ex_dividend)
        else:
            ex_dividend_str = "N/A"

        reinvestment_choice = dividend_settings.get(ticker, "UNSET")

        results[ticker] = {
            "quote_type": quote_type,
            "pays_dividend": pays_dividend,
            "dividend_yield_pct": dividend_yield_pct,
            "dividend_rate": round(float(dividend_rate), 4) if dividend_rate else 0.0,
            "payout_ratio": round(float(payout_ratio), 4) if payout_ratio is not None else None,
            "ex_dividend_date": ex_dividend_str,
            "reinvestment_choice": reinvestment_choice
        }

        print(
            ticker.ljust(8) +
            str(quote_type).ljust(8) +
            pays_dividend.ljust(8) +
            str(dividend_yield_pct).rjust(8) +
            str(round(float(dividend_rate), 4) if dividend_rate else 0.0).rjust(10) +
            str(reinvestment_choice).rjust(10)
        )

    except Exception as e:
        results[ticker] = {
            "quote_type": "ERROR",
            "pays_dividend": "UNKNOWN",
            "dividend_yield_pct": 0.0,
            "dividend_rate": 0.0,
            "payout_ratio": None,
            "ex_dividend_date": "N/A",
            "reinvestment_choice": dividend_settings.get(ticker, "UNSET"),
            "error": str(e)
        }

        print(
            ticker.ljust(8) +
            "ERROR".ljust(8) +
            "UNKNOWN".ljust(8) +
            "0.0".rjust(8) +
            "0.0".rjust(10) +
            str(dividend_settings.get(ticker, "UNSET")).rjust(10)
        )

with open("dividend_snapshot.json", "w") as f:
    json.dump(results, f, indent=2)

print("\nSaved to dividend_snapshot.json")
