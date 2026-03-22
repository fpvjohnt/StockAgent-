WITH half_periods AS (
    SELECT
        Ticker,
        CASE
            WHEN ROW_NUMBER() OVER (PARTITION BY Ticker ORDER BY Date) <= 10
            THEN 'first_half'
            ELSE 'second_half'
        END AS period,
        Close
    FROM multi_stocks
)
SELECT
    Ticker,
    ROUND(AVG(CASE WHEN period = 'first_half' THEN Close END), 2) AS first_half_avg,
    ROUND(AVG(CASE WHEN period = 'second_half' THEN Close END), 2) AS second_half_avg,
    ROUND(
        AVG(CASE WHEN period = 'second_half' THEN Close END) -
        AVG(CASE WHEN period = 'first_half' THEN Close END), 2
    ) AS price_change,
    CASE
        WHEN AVG(CASE WHEN period = 'second_half' THEN Close END) >
             AVG(CASE WHEN period = 'first_half' THEN Close END)
        THEN '📈 UP'
        ELSE '📉 DOWN'
    END AS trend
FROM half_periods
GROUP BY Ticker
ORDER BY Ticker
