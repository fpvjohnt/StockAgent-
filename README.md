# Stock forecasting and portfolio analytics

A Python pipeline that combines market history, portfolio calculations, price forecasts and directional classifications in an HTML dashboard. It keeps model outputs in separate files so each stage can be inspected independently.

## Follow one run

1. [Market ingestion](multi_stock.py) loads historical prices into DuckDB. [Portfolio tracking](portfolio_tracker.py) computes performance from the configured holdings.
2. [Ensemble forecasting](super_ensemble.py) estimates prices. A separate [direction model](direction_model.py) uses random forest and XGBoost classifiers.
3. [Signal filtering](confidence_filter.py) combines model outputs and sentiment. [Dashboard generation](dashboard_v2.py) renders the results.

## Run locally

Use a Python virtual environment. Review the [pipeline runner](run_all.py) and configure the inputs with fictional holdings before testing. Check the provider settings for external data and AI calls, which may require credentials and incur charges.

```sh
python -m pip install -r requirements.txt
python run_all.py --help
```

| Command | Purpose |
| --- | --- |
| `python run_all.py` | Run the full workflow and regenerate the dashboard |
| `python run_all.py --skip-news` | Reuse cached sentiment instead of requesting fresh news |
| `python run_all.py --dash-only` | Rebuild from an existing local database and cached model outputs |

Runs update local files. For an example of how predictions can be checked against later observations, see [forecast validation](validate_forecast.py). This is an experimental modeling project. Forecasts and confidence scores have no guaranteed predictive accuracy.
