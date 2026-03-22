SELECT
    Ticker,
    Date,
    ROUND(Close, 2) AS close_price,
    ROUND(AVG(Close) OVER (
        PARTITION BY Ticker
        ORDER BY Date
        ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ), 2) AS moving_avg_7day
FROM multi_stocks
ORDER BY Ticker, Date
