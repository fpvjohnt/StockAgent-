"""
run_all.py — Full pipeline orchestrator for the AI Stock Agent.

Execution order (each step depends on the previous):
  1. multi_stock.py        — fetch & store latest OHLCV data into stocks.db
  2. portfolio_tracker.py  — compute P&L from portfolio.json → portfolio_performance table
  3. super_ensemble.py     — 3-model price forecast → super_baseline.json + snapshots/
  4. direction_model.py    — RF+XGBoost direction classifier → direction_predictions.json
  5. news_sentiment.py     — Alpha Vantage news → news_sentiment.json
  6. confidence_filter.py  — combine all signals → confidence_signals.json
  7. dividend_snapshot.py  — yfinance dividend data → dividend_snapshot.json  (optional)
  8. dashboard_v2.py       — generate dashboard_v2.html

Usage:
  python run_all.py              # full pipeline
  python run_all.py --skip-news  # skip news (saves API rate-limit time)
  python run_all.py --dash-only  # regenerate dashboard from cached data only
"""

import subprocess
import sys
import time
import argparse
from datetime import datetime

PYTHON = sys.executable  # use the same venv Python that's running this script

STEPS = [
    ("Fetch stock data",         "multi_stock.py",        False),
    ("Portfolio tracker",        "portfolio_tracker.py",  False),
    ("Super ensemble forecast",  "super_ensemble.py",     False),
    ("Direction classifier",     "direction_model.py",    False),
    ("News sentiment",           "news_sentiment.py",     True),   # True = skippable with --skip-news
    ("Confidence filter",        "confidence_filter.py",  False),
    ("Dividend snapshot",        "dividend_snapshot.py",  True),   # optional, won't block if it fails
    ("Watchlist alerts",         "watchlist_alerts.py",   False),
    ("Forecast validation",      "validate_forecast.py",  True),   # optional — adds to backtest history
    ("Dashboard generator",      "dashboard_v2.py",       False),
    ("Full report",              "generate_report.py",    True),   # optional — generates report.html
]

DASH_ONLY_STEPS = {"Watchlist alerts", "Dashboard generator"}


def run_step(label: str, script: str, optional: bool, verbose: bool = True) -> bool:
    """Run a single pipeline step. Returns True on success, False on failure."""
    t0 = time.time()
    print(f"\n{'='*60}")
    print(f"  [{label}]  →  {script}")
    print(f"{'='*60}")

    result = subprocess.run(
        [PYTHON, script],
        capture_output=not verbose,
        text=True
    )

    elapsed = round(time.time() - t0, 1)

    if result.returncode == 0:
        print(f"  ✓  Done in {elapsed}s")
        return True
    else:
        print(f"  ✗  FAILED (exit {result.returncode}) after {elapsed}s")
        if not verbose and result.stderr:
            print(result.stderr[-2000:])
        if optional:
            print("     (optional step — continuing pipeline)")
            return True
        return False


def main():
    parser = argparse.ArgumentParser(description="AI Stock Agent pipeline")
    parser.add_argument("--skip-news",  action="store_true", help="Skip news_sentiment.py (saves API calls)")
    parser.add_argument("--dash-only",  action="store_true", help="Only regenerate dashboard from cached data")
    parser.add_argument("--quiet",      action="store_true", help="Suppress per-step output")
    args = parser.parse_args()

    start = datetime.now()
    print(f"\n🚀  AI Stock Agent — Full Pipeline")
    print(f"    Started: {start.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"    Python:  {PYTHON}\n")

    failed = []

    for label, script, skippable in STEPS:
        # --dash-only: only run the dashboard step
        if args.dash_only and label not in DASH_ONLY_STEPS:
            print(f"  ─  Skipping [{label}]  (--dash-only mode)")
            continue

        # --skip-news: skip news_sentiment
        if args.skip_news and "news" in script.lower():
            print(f"  ─  Skipping [{label}]  (--skip-news)")
            continue

        ok = run_step(label, script, optional=skippable, verbose=not args.quiet)
        if not ok:
            failed.append(label)
            print(f"\n❌  Pipeline aborted at [{label}]. Fix the error and re-run.")
            sys.exit(1)

    elapsed_total = round((datetime.now() - start).total_seconds(), 1)
    print(f"\n{'='*60}")
    if failed:
        print(f"  ⚠  Pipeline finished with {len(failed)} failure(s): {', '.join(failed)}")
    else:
        print(f"  ✅  All steps completed successfully in {elapsed_total}s")
        print(f"      Dashboard  → dashboard_v2.html")
        print(f"      Report     → report.html")
        print(f"      Alerts     → alerts.json")
        print(f"      Snapshot   → snapshots/{start.strftime('%Y-%m-%d')}.json")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    main()
