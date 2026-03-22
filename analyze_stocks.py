import duckdb

con = duckdb.connect("stocks.db")

print("=== AAPL Stock Analysis (Last Month) ===\n")

# Highest closing price
high = con.execute("SELECT MAX(Close) FROM stock_prices").fetchone()[0]
print(f"Highest Close:  ${high:.2f}")

# Lowest closing price
low = con.execute("SELECT MIN(Close) FROM stock_prices").fetchone()[0]
print(f"Lowest Close:   ${low:.2f}")

# Average closing price
avg = con.execute("SELECT AVG(Close) FROM stock_prices").fetchone()[0]
print(f"Average Close:  ${avg:.2f}")

# Average volume
vol = con.execute("SELECT AVG(Volume) FROM stock_prices").fetchone()[0]
print(f"Average Volume: {vol:,.0f}")

# Trend: first vs last close
first = con.execute("SELECT Close FROM stock_prices ORDER BY Date ASC LIMIT 1").fetchone()[0]
last = con.execute("SELECT Close FROM stock_prices ORDER BY Date DESC LIMIT 1").fetchone()[0]
trend = "📈 UP" if last > first else "📉 DOWN"
print(f"\nTrend: {trend} (${first:.2f} → ${last:.2f})")

con.close()
