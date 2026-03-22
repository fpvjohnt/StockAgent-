SELECT
    Ticker,
    Date,
    ROUND(Close, 2) AS close_price,
    ROUND(Volume, 0) AS volume
FROM multi_stocks
WHERE Ticker = '{{ var("ticker", "AAPL") }}'
ORDER BY Date
