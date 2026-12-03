"""Daily OHLCV bars from yfinance, stored in long format (date, symbol, open, high, low, close, volume)."""
from pathlib import Path

import pandas as pd
import yfinance as yf

from .config import DATA_DIR

PRICES_PATH = DATA_DIR / "prices.parquet"
FIELDS = ["open", "high", "low", "close", "volume"]


def to_long(wide: pd.DataFrame, symbols: list[str]) -> pd.DataFrame:
    """Turn yfinance's (ticker, field) column layout into one row per date and symbol."""
    frames = []
    for sym in symbols:
        if sym not in wide.columns.get_level_values(0):
            continue
        part = wide[sym].rename(columns=str.lower)
        part = part[[c for c in FIELDS if c in part.columns]].dropna(subset=["close"])
        if part.empty:
            continue
        part = part.assign(symbol=sym)
        part.index.name = "date"
        frames.append(part.reset_index())
    if not frames:
        return pd.DataFrame(columns=["date", "symbol", *FIELDS])
    out = pd.concat(frames, ignore_index=True)
    out["date"] = pd.to_datetime(out["date"]).dt.tz_localize(None).dt.normalize()
    return out[["date", "symbol", *FIELDS]]


def fetch_prices(symbols: list[str], period: str | None = "2y", batch_size: int = 100, start: str | None = None) -> pd.DataFrame:
    """Pass `start` (YYYY-MM-DD) for a long history; otherwise `period` is used."""
    frames = []
    for i in range(0, len(symbols), batch_size):
        batch = symbols[i : i + batch_size]
        wide = yf.download(
            batch,
            period=None if start else period,
            start=start,
            interval="1d",
            auto_adjust=True,  # split- and dividend-adjusted prices
            group_by="ticker",
            threads=True,
            progress=False,
        )
        if not isinstance(wide.columns, pd.MultiIndex):  # single ticker comes back flat
            wide = pd.concat({batch[0]: wide}, axis=1)
        frames.append(to_long(wide, batch))
    return pd.concat(frames, ignore_index=True).sort_values(["symbol", "date"]).reset_index(drop=True)


def save_prices(df: pd.DataFrame, path: Path = PRICES_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)


def load_prices(path: Path = PRICES_PATH) -> pd.DataFrame:
    return pd.read_parquet(path)
