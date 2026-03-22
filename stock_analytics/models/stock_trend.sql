WITH first_last AS (
    SELECT
        Ticker,
        FIRST(Close ORDER BY Date ASC) AS first_close,
        LAST(Close ORDER BY Date ASC) AS last_close
    FROM multi_stocks
    GROUP BY Ticker
)
SELECT
    Ticker,
    ROUND(first_close, 2) AS start_price,
    ROUND(last_close, 2) AS end_price,
    ROUND(last_close - first_close, 2) AS price_change,
    CASE
        WHEN last_close > first_close THEN '📈 UP'
        ELSE '📉 DOWN'
    END AS trend
FROM first_last
ORDER BY Ticker
