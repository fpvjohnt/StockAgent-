SELECT
    Ticker,
    ROUND(MAX(Close), 2) AS highest_close,
    ROUND(MIN(Close), 2) AS lowest_close,
    ROUND(AVG(Close), 2) AS avg_close,
    ROUND(AVG(Volume), 0) AS avg_volume
FROM multi_stocks
GROUP BY Ticker
ORDER BY Ticker
