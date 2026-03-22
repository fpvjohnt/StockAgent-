SELECT
    ticker,
    ROUND(MAX(highest_close), 2) AS highest_close,
    ROUND(MIN(lowest_close), 2) AS lowest_close,
    ROUND(AVG(close_price), 2) AS avg_close,
    ROUND(AVG(moving_avg_7day), 2) AS avg_7day_ma,
    ROUND(MAX(highest_close) - MIN(lowest_close), 2) AS price_range,
    CASE
        WHEN MAX(highest_close) - MIN(lowest_close) > 30 THEN 'HIGH RISK'
        WHEN MAX(highest_close) - MIN(lowest_close) > 15 THEN 'MEDIUM RISK'
        ELSE 'LOW RISK'
    END AS risk_label,
    CASE
        WHEN MAX(close_price) > MIN(close_price) THEN 'UP'
        ELSE 'DOWN'
    END AS trend
FROM {{ ref('int_stock_metrics') }}
GROUP BY ticker
ORDER BY ticker
