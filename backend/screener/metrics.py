"""The four screening metrics (momentum, trend, RSI, MACD) plus ATR and liquidity.

Every function takes pandas Series indexed by date (oldest first) and is pure,
so the same code serves the nightly snapshot and the Phase 2 backtest.
"""
import numpy as np
import pandas as pd


# ---------- building blocks ----------

def sma(close: pd.Series, n: int) -> pd.Series:
    return close.rolling(n, min_periods=n).mean()


def ema(close: pd.Series, span: int) -> pd.Series:
    """Standard EMA seeded with the first value (alpha = 2 / (span + 1))."""
    return close.ewm(span=span, adjust=False).mean()


def wilder(x: pd.Series, n: int) -> pd.Series:
    """Wilder smoothing: seed with the simple mean of the first n values, then
    avg_t = (avg_{t-1} * (n - 1) + x_t) / n. Leading NaNs are skipped."""
    v = x.to_numpy(dtype=float)
    out = np.full(len(v), np.nan)
    valid = np.flatnonzero(~np.isnan(v))
    if len(valid) < n:
        return pd.Series(out, index=x.index)
    start = valid[0]
    seed = start + n - 1
    out[seed] = v[start : seed + 1].mean()
    for i in range(seed + 1, len(v)):
        out[i] = (out[i - 1] * (n - 1) + v[i]) / n
    return pd.Series(out, index=x.index)


# ---------- metric 1: 12-1 momentum ----------

def momentum_12_1(close: pd.Series, lookback: int = 252, skip: int = 21) -> pd.Series:
    """Return from `lookback` trading days ago to `skip` days ago."""
    return close.shift(skip) / close.shift(lookback) - 1


def percentile_rank(values: pd.Series) -> pd.Series:
    """0 = weakest, 100 = strongest, across the universe on one date. NaNs stay NaN."""
    n = values.notna().sum()
    if n <= 1:
        return pd.Series(np.where(values.notna(), 100.0, np.nan), index=values.index)
    return (values.rank(method="average") - 1) / (n - 1) * 100


# ---------- metric 2: trend filter ----------

def trend(close: pd.Series, fast: int = 50, slow: int = 200) -> pd.DataFrame:
    s_fast, s_slow = sma(close, fast), sma(close, slow)
    return pd.DataFrame(
        {
            "sma_fast": s_fast,
            "sma_slow": s_slow,
            "pct_vs_sma_slow": close / s_slow - 1,
            "trend_ok": (close > s_slow) & (s_fast > s_slow),
        }
    )


# ---------- metric 3: RSI ----------

def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    diff = close.diff()
    gain = wilder(diff.clip(lower=0), n)
    loss = wilder(-diff.clip(upper=0), n)
    out = 100 - 100 / (1 + gain / loss)
    out = out.where(loss != 0, 100.0)                       # only gains
    out = out.where(~((gain == 0) & (loss == 0)), 50.0)     # flat
    return out.where(gain.notna())


# ---------- metric 4: MACD ----------

def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9, cross_lookback: int = 3) -> pd.DataFrame:
    line = ema(close, fast) - ema(close, slow)
    sig = ema(line, signal)
    hist = line - sig
    crossed_up = (hist > 0) & (hist.shift(1) <= 0)
    crossed_down = (hist < 0) & (hist.shift(1) >= 0)
    recent_cross_up = crossed_up.astype(int).rolling(cross_lookback, min_periods=1).max().astype(bool)
    return pd.DataFrame(
        {
            "macd": line,
            "macd_signal": sig,
            "macd_hist": hist,
            "macd_turning_up": (hist > hist.shift(1)) | recent_cross_up,
            "macd_crossed_down": crossed_down,
        }
    )


# ---------- supporting: ATR and liquidity ----------

def atr(high: pd.Series, low: pd.Series, close: pd.Series, n: int = 14) -> pd.Series:
    prev = close.shift(1)
    tr = pd.concat([high - low, (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
    return wilder(tr, n)


def avg_dollar_volume(close: pd.Series, volume: pd.Series, n: int = 20) -> pd.Series:
    return (close * volume).rolling(n, min_periods=n).mean()


# ---------- one table per symbol ----------

def compute_indicators(bars: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """bars: one symbol's rows with date, open, high, low, close, volume (oldest first)."""
    m = cfg["metrics"]
    b = bars.set_index("date").sort_index()
    c = b["close"]
    out = b[["open", "high", "low", "close"]].copy()
    out["change_1d"] = c.pct_change()
    out["mom_12_1"] = momentum_12_1(c, m["momentum_lookback"], m["momentum_skip"])
    out = out.join(trend(c, m["sma_fast"], m["sma_slow"]))
    out["rsi"] = rsi(c, m["rsi_period"])
    out = out.join(macd(c, m["macd_fast"], m["macd_slow"], m["macd_signal"], m["macd_cross_lookback"]))
    out["atr"] = atr(b["high"], b["low"], c, m["atr_period"])
    out["atr_stop"] = c - m["atr_stop_multiple"] * out["atr"]
    out["dollar_volume"] = avg_dollar_volume(c, b["volume"], cfg["eligibility"]["dollar_volume_window"])
    return out


def snapshot(prices: pd.DataFrame, universe: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Latest row of every symbol's indicators, plus the cross-sectional momentum percentile."""
    rows = []
    for sym, bars in prices.groupby("symbol", sort=True):
        ind = compute_indicators(bars, cfg)
        if ind.empty:
            continue
        last = ind.iloc[-1].copy()
        last["symbol"] = sym
        last["date"] = ind.index[-1]
        last["bars"] = len(ind)
        rows.append(last)
    snap = pd.DataFrame(rows).reset_index(drop=True)
    # rank only stocks that traded on the latest date, so stale symbols don't skew it
    latest = snap["date"].max()
    snap.loc[snap["date"] != latest, "mom_12_1"] = np.nan
    snap["mom_pct"] = percentile_rank(snap["mom_12_1"])
    e = cfg["eligibility"]
    snap["eligible"] = (snap["close"] > e["min_price"]) & (snap["dollar_volume"] > e["min_dollar_volume"])
    snap = snap.merge(universe, on="symbol", how="left")
    lead = ["symbol", "name", "sector", "sub_industry", "date", "close", "change_1d", "mom_12_1", "mom_pct"]
    return snap[lead + [c for c in snap.columns if c not in lead]]
