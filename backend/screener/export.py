"""Write the JSON files the website reads.

  frontend/public/data/picks.json        today's metrics + label for every stock, sector summary
  frontend/public/data/stocks/<SYM>.json last ~1 year of prices and indicators for the chart
  frontend/public/data/backtest.json     copied from backend/data/backtest.json if present

Usage (from backend/):  python -m screener.export
Run after screener.run_metrics (it reads data/snapshot.csv and data/prices.parquet).
"""
import json
import math
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from .config import BACKEND_DIR, DATA_DIR, load_config
from .metrics import compute_indicators
from .prices import load_prices
from .signals import LABELS, SIGNALS

OUT_DIR = BACKEND_DIR.parent / "frontend" / "public" / "data"
CHART_DAYS = 260


def num(x, nd=4):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    return round(float(x), nd)


def build_picks(snap: pd.DataFrame, cfg: dict) -> dict:
    stocks = []
    for r in snap.itertuples():
        stocks.append({
            "sym": r.symbol, "name": r.name, "sector": r.sector, "industry": r.sub_industry,
            "close": num(r.close, 2), "chg": num(r.change_1d), "mom": num(r.mom_12_1), "pct": num(r.mom_pct, 1),
            "vsSma200": num(r.pct_vs_sma_slow), "trendOk": bool(r.trend_ok), "rsi": num(r.rsi, 1),
            "macdHist": num(r.macd_hist), "macdUp": bool(r.macd_turning_up), "atr": num(r.atr, 2),
            "stop": num(r.atr_stop, 2), "dollarVol": num(r.dollar_volume, 0), "eligible": bool(r.eligible),
            "signal": r.signal,
        })
    sectors = []
    for name, g in snap.groupby("sector"):
        sectors.append({
            "name": name, "count": int(len(g)), "medianPct": num(g["mom_pct"].median(), 1),
            "medianMom": num(g["mom_12_1"].median()), "pctTrendOk": num(g["trend_ok"].mean(), 3),
            "signals": {k: int((g["signal"] == k).sum()) for k in SIGNALS},
        })
    sectors.sort(key=lambda s: -(s["medianPct"] or 0))
    return {
        "asOf": pd.Timestamp(snap["date"].max()).strftime("%Y-%m-%d"),
        "generated": pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%dT%H:%MZ"),
        "labels": LABELS, "order": SIGNALS, "rules": cfg["signals"],
        "stopMultiple": cfg["metrics"]["atr_stop_multiple"],
        "sectors": sectors, "stocks": stocks,
    }


def build_chart(bars: pd.DataFrame, cfg: dict) -> dict:
    ind = compute_indicators(bars, cfg).tail(CHART_DAYS)
    cols = {"o": "open", "h": "high", "l": "low", "c": "close", "sma50": "sma_fast", "sma200": "sma_slow",
            "rsi": "rsi", "macd": "macd", "signal": "macd_signal", "hist": "macd_hist"}
    out = {"d": [d.strftime("%Y-%m-%d") for d in ind.index]}
    for k, col in cols.items():
        out[k] = [num(v, 2 if k in ("o", "h", "l", "c", "sma50", "sma200", "rsi") else 4) for v in ind[col]]
    return out


def main() -> None:
    cfg = load_config()
    snap = pd.read_csv(DATA_DIR / "snapshot.csv", parse_dates=["date"])
    prices = load_prices()
    stocks_dir = OUT_DIR / "stocks"
    if stocks_dir.exists():
        shutil.rmtree(stocks_dir)
    stocks_dir.mkdir(parents=True)

    picks = build_picks(snap, cfg)
    (OUT_DIR / "picks.json").write_text(json.dumps(picks, separators=(",", ":")), encoding="utf-8")
    for sym, bars in prices.groupby("symbol"):
        if sym in set(snap["symbol"]):
            (stocks_dir / f"{sym}.json").write_text(json.dumps(build_chart(bars, cfg), separators=(",", ":")), encoding="utf-8")
    bt = DATA_DIR / "backtest.json"
    if bt.exists():
        shutil.copy(bt, OUT_DIR / "backtest.json")
    size = sum(f.stat().st_size for f in OUT_DIR.rglob("*.json")) / 1e6
    print(f"Exported {len(picks['stocks'])} stocks, {len(picks['sectors'])} sectors, as of {picks['asOf']} -> {OUT_DIR} ({size:.1f} MB)")


if __name__ == "__main__":
    main()
