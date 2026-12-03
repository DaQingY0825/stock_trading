"""Point-in-time S&P 500 membership, used to remove survivorship bias from the backtest.

Source: github.com/fja05680/sp500 (sp500_ticker_start_end.csv): one row per ticker
and stint in the index, with start_date and end_date (blank = still a member).
Tickers there are the symbols used *at the time*. Yahoo files a renamed company's
whole history under its new symbol, so known renames are mapped to the new symbol.
"""
import time
from io import StringIO
from pathlib import Path

import pandas as pd
import requests

from .config import DATA_DIR

MEMBERSHIP_URL = "https://raw.githubusercontent.com/fja05680/sp500/master/sp500_ticker_start_end.csv"
MEMBERSHIP_PATH = DATA_DIR / "membership.csv"
HEADERS = {"User-Agent": "stock-screener/0.1 (personal research tool)"}

# Symbol changes where the same company stayed in the index. Each pair shows up in the
# dataset as old ticker leaving and new ticker joining on the same day.
RENAMES = {
    "ABC": "COR", "ANTM": "ELV", "BHGE": "BKR", "BK": "BNY", "BLL": "BALL", "FB": "META",
    "FLT": "CPAY", "HRS": "LHX", "JEC": "J", "MMC": "MRSH", "MYL": "VTRS", "NLOK": "GEN",
    "PKI": "RVTY", "RE": "EG", "TMK": "GL", "WLTW": "WTW", "FI": "FISV",
}


def parse_membership(text: str) -> pd.DataFrame:
    df = pd.read_csv(StringIO(text), parse_dates=["start_date", "end_date"])
    df["ticker"] = df["ticker"].astype(str).str.strip().str.replace(".", "-", regex=False)
    renames = {k.replace(".", "-"): v.replace(".", "-") for k, v in RENAMES.items()}
    df["symbol"] = df["ticker"].replace(renames)
    return df[["symbol", "ticker", "start_date", "end_date"]]


def load_membership(cache_days: int = 30, path: Path = MEMBERSHIP_PATH) -> pd.DataFrame:
    if not (path.exists() and time.time() - path.stat().st_mtime < cache_days * 86400):
        resp = requests.get(MEMBERSHIP_URL, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(resp.text, encoding="utf-8")
    return parse_membership(path.read_text(encoding="utf-8"))


def member_mask(membership: pd.DataFrame, dates: pd.DatetimeIndex, symbols) -> pd.DataFrame:
    """True where the symbol was in the index on that date (start <= date < end)."""
    mask = pd.DataFrame(False, index=dates, columns=pd.Index(symbols))
    for r in membership.itertuples():
        if r.symbol not in mask.columns:
            continue
        end = r.end_date if pd.notna(r.end_date) else pd.Timestamp.max
        rows = (dates >= r.start_date) & (dates < end)
        mask.loc[rows, r.symbol] = True
    return mask


def symbols_since(membership: pd.DataFrame, since) -> list[str]:
    """Every symbol that was a member at any time on or after `since`."""
    m = membership[membership["end_date"].isna() | (membership["end_date"] >= pd.Timestamp(since))]
    return sorted(m["symbol"].unique())
