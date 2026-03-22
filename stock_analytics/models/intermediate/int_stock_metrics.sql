SELECT
    ticker,
    date,
    close_price,
    volume,
    ROUND(AVG(close_price) OVER (
        PARTITION BY ticker
        ORDER BY date
        ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ), 2) AS moving_avg_7day,
    ROUND(MAX(close_price) OVER (
        PARTITION BY ticker
    ), 2) AS highest_close,
    ROUND(MIN(close_price) OVER (
        PARTITION BY ticker
    ), 2) AS lowest_close,
    ROUND(close_price - LAG(close_price) OVER (
        PARTITION BY ticker
        ORDER BY date
    ), 2) AS daily_change
FROM {{ ref('stg_stocks') }}
ORDER BY ticker, date
