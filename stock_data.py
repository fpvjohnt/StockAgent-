import yfinance as yf
import duckdb

# Pull stock data
ticker = "AAPL"
df = yf.download(ticker, period="1mo", interval="1d")
df = df.reset_index()
df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]

# Store in DuckDB
con = duckdb.connect("stocks.db")
con.execute("DROP TABLE IF EXISTS stock_prices")
con.execute("CREATE TABLE stock_prices AS SELECT * FROM df")

# Preview the data
result = con.execute("SELECT * FROM stock_prices LIMIT 5").fetchdf()
print(result)
con.close()
print("Done! Data saved to stocks.db")
