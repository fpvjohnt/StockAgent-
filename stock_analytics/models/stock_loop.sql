{% set tickers = ["AAPL", "NVDA", "TSLA"] %}

SELECT
    Ticker,
    ROUND(AVG(Close), 2) AS avg_close,
    ROUND(MIN(Close), 2) AS lowest_close,
    ROUND(MAX(Close), 2) AS highest_close,
    CASE
        {% for ticker in tickers %}
        WHEN Ticker = '{{ ticker }}' THEN '{{ ticker }} analyzed'
        {% endfor %}
    END AS analysis_label
FROM multi_stocks
GROUP BY Ticker
ORDER BY Ticker
