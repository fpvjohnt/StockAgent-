import yfinance as yf
import duckdb
import pandas as pd

tickers = ["AAPL", "TSLA", "NVDA", "MSFT", "AMZN", "META", "GOOGL", "AMD", "PLTR",
           "COP", "EQT", "VST", "CAT", "GEV", "PWR", "LLY", "UNH", "ISRG",
           "WMT", "COST", "PG", "XLU", "NEE", "VNQ"]

all_data = []

print("=== Fetching Stock Data (6 Months) ===\n")

for ticker in tickers:
    df = yf.download(ticker, period="6mo", interval="1d", auto_adjust=True)
    df = df.reset_index()
    df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]
    df["Ticker"] = ticker
    all_data.append(df)
    print("Fetched: " + ticker)

combined = pd.concat(all_data, ignore_index=True)
combined = combined[["Ticker", "Date", "Open", "High", "Low", "Close", "Volume"]]
combined["Date"] = combined["Date"].dt.tz_localize(None)

con = duckdb.connect("stocks.db")
con.execute("DROP TABLE IF EXISTS multi_stocks")
con.execute("CREATE TABLE multi_stocks AS SELECT * FROM combined")
con.close()

print("\n=== Summary ===")
print("Total tickers: " + str(len(tickers)))
print("Total rows: " + str(len(combined)))
print("Saved to stocks.db!")

print("\n=== Market Summary ===")
con = duckdb.connect("stocks.db")
summary = con.execute("""
    SELECT
        Ticker,
        ROUND(MAX(Close), 2) AS Highest,
        ROUND(MIN(Close), 2) AS Lowest,
        ROUND(AVG(Close), 2) AS Average,
        ROUND(AVG(Volume), 0) AS Avg_Volume
    FROM multi_stocks
    GROUP BY Ticker
    ORDER BY Ticker
""").fetchdf()
con.close()

print(summary.to_string(index=False))
