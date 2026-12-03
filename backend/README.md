# Backend (Python)

The Python environment lives at `%USERPROFILE%\.venvs\stock_trading`, outside OneDrive so its thousands of files don't sync.

Run these from `backend/`:

```powershell
# first time only
python -m venv $HOME\.venvs\stock_trading
& $HOME\.venvs\stock_trading\Scripts\python.exe -m pip install -r requirements.txt

# unit tests
& $HOME\.venvs\stock_trading\Scripts\python.exe -m pytest -q

# fetch S&P 500 data and compute metrics -> data/snapshot.csv
& $HOME\.venvs\stock_trading\Scripts\python.exe -m screener.run_metrics
#   --no-fetch   reuse the last downloaded prices
#   --limit 20   only the first 20 symbols (quick test)

# backtest 2015 -> today, with and without MACD, vs. SPY -> data/backtest.json
& $HOME\.venvs\stock_trading\Scripts\python.exe -m screener.run_backtest
#   --refetch    download the 2013 -> today history again
```

| File | What it does |
|---|---|
| `config.yaml` | Every tunable number (periods, thresholds) |
| `screener/universe.py` | S&P 500 list with GICS sector, cached for 7 days |
| `screener/prices.py` | Daily bars from yfinance (split- and dividend-adjusted) |
| `screener/metrics.py` | Momentum 12-1, trend filter, RSI, MACD, ATR, liquidity, snapshot |
| `screener/signals.py` | Turns metrics into signal labels (Pullback buy, Avoid, ...) |
| `screener/backtest.py` | Daily simulator: next-open fills, ATR stops, costs, stats |
| `screener/run_metrics.py` | Nightly entry point: today's metrics + signals |
| `screener/run_backtest.py` | Backtest entry point |
| `tests/` | Unit tests with hand-computed values |
