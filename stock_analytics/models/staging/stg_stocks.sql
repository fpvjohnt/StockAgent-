SELECT
    Ticker AS ticker,
    Date AS date,
    ROUND(Open, 2) AS open_price,
    ROUND(High, 2) AS high_price,
    ROUND(Low, 2) AS low_price,
    ROUND(Close, 2) AS close_price,
    ROUND(Volume, 0) AS volume
FROM multi_stocks
