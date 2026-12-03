"""Signal engine: turns metric columns into one label per stock (spec section 2)."""
import numpy as np
import pandas as pd

# display order: best opportunity first
SIGNALS = ["buy", "watch", "strong", "ext", "neutral", "avoid"]
# Neutral, descriptive labels: the backtest did not show an edge, so nothing says "buy".
LABELS = {
    "buy": "Pullback, MACD up",
    "watch": "Pullback",
    "strong": "Strong trend",
    "ext": "Overbought",
    "neutral": "Neutral",
    "avoid": "Weak / downtrend",
}


def classify(df: pd.DataFrame, cfg: dict, use_macd: bool = True) -> pd.Series:
    """df needs: close, sma_slow, trend_ok, mom_pct, rsi, macd_hist, macd_turning_up,
    macd_crossed_down, and optionally eligible. Works on any number of rows.

    use_macd=False is the backtest variant without the MACD condition:
    every pullback counts as a buy.
    """
    s = cfg["signals"]
    rsi = df["rsi"]
    mp = df["mom_pct"]
    trend_ok = df["trend_ok"].fillna(False).astype(bool)
    eligible = df["eligible"].fillna(False).astype(bool) if "eligible" in df else True
    turning_up = df["macd_turning_up"].fillna(False).astype(bool)
    crossed_down = df["macd_crossed_down"].fillna(False).astype(bool)

    avoid = (df["close"] < df["sma_slow"]) | (mp < s["avoid_momentum_pct_below"]) | (crossed_down & (rsi > s["rsi_extended"]))
    leader = trend_ok & (mp >= s["momentum_pct_min"])
    pullback = leader & eligible & (rsi >= s["rsi_pullback_low"]) & (rsi <= s["rsi_pullback_high"])
    buy = pullback & (turning_up if use_macd else True)
    watch = pullback & ~buy
    strong = leader & (rsi > s["rsi_pullback_high"]) & (rsi <= s["rsi_extended"]) & (df["macd_hist"] > 0)
    ext = trend_ok & (rsi > s["rsi_extended"])

    out = np.select([avoid, buy, watch, strong, ext], ["avoid", "buy", "watch", "strong", "ext"], "neutral")
    return pd.Series(out, index=df.index, name="signal")
