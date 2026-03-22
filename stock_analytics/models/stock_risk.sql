SELECT
    Ticker,
    ROUND(AVG(Close), 2) AS avg_close,
    ROUND(MAX(Close) - MIN(Close), 2) AS price_range,
    CASE
        WHEN MAX(Close) - MIN(Close) >
            {% if var("high_risk_threshold", 30) %}
                {{ var("high_risk_threshold", 30) }}
            {% else %}
                30
            {% endif %}
        THEN 'HIGH RISK'
        WHEN MAX(Close) - MIN(Close) > {{ var("med_risk_threshold", 15) }}
        THEN 'MEDIUM RISK'
        ELSE 'LOW RISK'
    END AS risk_label
FROM multi_stocks
GROUP BY Ticker
ORDER BY Ticker
