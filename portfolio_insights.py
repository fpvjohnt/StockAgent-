import duckdb
import anthropic

con = duckdb.connect("stocks.db")
portfolio = con.execute("SELECT * FROM portfolio_performance").fetchdf()
con.close()

data_text = portfolio.to_string(index=False)

client = anthropic.Anthropic()
message = client.messages.create(
    model="claude-opus-4-5",
    max_tokens=1024,
    messages=[
        {
            "role": "user",
            "content": "You are a friendly personal financial advisor. I have a $10,000 simulated portfolio. Based on this data, give me a short daily update in plain English. Tell me how each stock is doing, whether I should be worried, and one action tip for today.\n\n" + data_text
        }
    ]
)

print("=== AI Portfolio Advisory ===\n")
print(message.content[0].text)
