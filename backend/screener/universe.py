"""S&P 500 constituents (ticker, name, GICS sector, sub-industry), cached to CSV."""
import time
from io import StringIO
from pathlib import Path

import pandas as pd
import requests

from .config import DATA_DIR

UNIVERSE_PATH = DATA_DIR / "universe.csv"
HEADERS = {"User-Agent": "stock-screener/0.1 (personal research tool)"}


def parse_constituents(html: str) -> pd.DataFrame:
    tables = pd.read_html(StringIO(html), attrs={"id": "constituents"})
    raw = tables[0]
    df = pd.DataFrame(
        {
            # Yahoo uses '-' where the S&P list uses '.', e.g. BRK.B -> BRK-B
            "symbol": raw["Symbol"].astype(str).str.strip().str.replace(".", "-", regex=False),
            "name": raw["Security"].astype(str).str.strip(),
            "sector": raw["GICS Sector"].astype(str).str.strip(),
            "sub_industry": raw["GICS Sub-Industry"].astype(str).str.strip(),
        }
    )
    return df.drop_duplicates("symbol").sort_values("symbol").reset_index(drop=True)


def load_universe(url: str, cache_days: int = 7, path: Path = UNIVERSE_PATH) -> pd.DataFrame:
    if path.exists() and (time.time() - path.stat().st_mtime) < cache_days * 86400:
        return pd.read_csv(path)
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        df = parse_constituents(resp.text)
    except Exception:
        if path.exists():  # stale cache beats no data
            return pd.read_csv(path)
        raise
    if len(df) < 450:
        raise ValueError(f"S&P 500 list looks wrong: only {len(df)} rows parsed")
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    return df
