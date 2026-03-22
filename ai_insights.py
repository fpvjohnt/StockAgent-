import duckdb
import anthropic

# Get stock summary data
con = duckdb.connect("stocks.db")
summary = con.execute("SELECT * FROM main.stock_summary").fetchdf()
trend = con.execute("SELECT * FROM main.stock_trend").fetchdf()
yoy = con.execute("SELECT * FROM main.stock_yoy").fetchdf()
con.close()

# Build the data prompt
data_text = f"""
Stock Summary:
{summary.to_string(index=False)}

Stock Trends:
{trend.to_string(index=False)}

Period Comparison:
{yoy.to_string(index=False)}
"""

# Ask Claude for insights
client = anthropic.Anthropic()
message = client.messages.create(
    model="claude-opus-4-5",
    max_tokens=1024,
    messages=[
        {
            "role": "user",
            "content": f"You are a stock market analyst. Based on this data, give me 3 clear insights and a brief recommendation for each stock:\n{data_text}"
        }
    ]
)

print("=== AI Stock Insights ===\n")
print(message.content[0].text)
