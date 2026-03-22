import duckdb
import json
import pandas as pd

with open("portfolio.json") as f:
    data = json.load(f)

con = duckdb.connect("stocks.db")

def get_latest_price(ticker):
    row = con.execute(
        """
        SELECT Close
        FROM multi_stocks
        WHERE Ticker = ?
        ORDER BY Date DESC
        LIMIT 1
        """,
        [ticker]
    ).fetchone()
    return round(float(row[0]), 2) if row else None

all_rows = []
portfolio_summaries = []

for portfolio_name, portfolio in data["portfolios"].items():
    print("=== " + portfolio_name.upper() + " PORTFOLIO ===\n")

    total_invested = 0
    total_value = 0

    for ticker, holding in portfolio["holdings"].items():
        current_price = get_latest_price(ticker)

        if current_price is None:
            print(ticker + " — No price data found\n")
            continue

        invested = float(holding["invested"])
        shares = float(holding["shares"])
        current_value = round(current_price * shares, 2)
        gain_loss = round(current_value - invested, 2)
        pct_change = round((gain_loss / invested) * 100, 2)
        direction = "UP" if gain_loss >= 0 else "DOWN"

        total_invested += invested
        total_value += current_value

        all_rows.append({
            "portfolio_name": portfolio_name,
            "ticker": ticker,
            "invested": invested,
            "shares": shares,
            "current_price": current_price,
            "current_value": current_value,
            "gain_loss": gain_loss,
            "pct_change": pct_change,
            "direction": direction
        })

        print(ticker + " " + direction)
        print("  Invested:      $" + str(round(invested, 2)))
        print("  Shares:        " + str(shares))
        print("  Current Price: $" + str(current_price))
        print("  Current Value: $" + str(current_value))
        print("  Gain/Loss:     $" + str(gain_loss) + " (" + str(pct_change) + "%)\n")

    total_gl = round(total_value - total_invested, 2)
    total_pct = round((total_gl / total_invested) * 100, 2)

    portfolio_summaries.append({
        "portfolio_name": portfolio_name,
        "total_invested": round(total_invested, 2),
        "total_value": round(total_value, 2),
        "total_gain_loss": total_gl,
        "total_pct": total_pct
    })

    print("=== " + portfolio_name.upper() + " SUMMARY ===")
    print("Total Invested:  $" + str(round(total_invested, 2)))
    print("Current Value:   $" + str(round(total_value, 2)))
    print("Total Gain/Loss: $" + str(total_gl) + " (" + str(total_pct) + "%)\n")

# Save detailed portfolio rows
portfolio_df = pd.DataFrame(all_rows)

con.execute("DROP TABLE IF EXISTS portfolio_performance")
con.register("portfolio_df", portfolio_df)
con.execute("CREATE TABLE portfolio_performance AS SELECT * FROM portfolio_df")

# Save summary table too
summary_df = pd.DataFrame(portfolio_summaries)
con.execute("DROP TABLE IF EXISTS portfolio_summary")
con.register("summary_df", summary_df)
con.execute("CREATE TABLE portfolio_summary AS SELECT * FROM summary_df")

con.close()

print("Saved portfolio_performance to stocks.db")
print("Saved portfolio_summary to stocks.db")
print("Total holdings saved: " + str(len(all_rows)))
