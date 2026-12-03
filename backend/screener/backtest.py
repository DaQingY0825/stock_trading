"""Daily backtest of the signal rules.

Trading rules (no look-ahead: decisions use day t's close, orders fill on day t+1):
  - Entry: signal == "buy" at the close -> buy at the next open. Up to `max_positions`
    equal-weight slots (equity / max_positions each); when there are more candidates
    than free slots, the highest momentum percentiles win.
  - Exit: signal == "avoid" at the close -> sell at the next open.
  - Stop: entry price - atr_stop_multiple x ATR. If a day's low touches it, sell at the
    stop (or at the open if the stock gaps below it).
  - Costs: cost_bps_per_side on every buy and every sell. Idle cash earns nothing.
"""
import numpy as np
import pandas as pd

from .metrics import compute_indicators
from .signals import classify


def build_panel(prices: pd.DataFrame, cfg: dict, member: pd.DataFrame | None = None) -> pd.DataFrame:
    """Indicators for every symbol and day, plus the momentum percentile across symbols each day.

    member: optional date x symbol bool table of index membership. When given, momentum is
    ranked among members only and only members are eligible to buy.
    """
    frames = []
    for sym, bars in prices.groupby("symbol", sort=True):
        if len(bars) < 30:
            continue
        ind = compute_indicators(bars, cfg)
        ind["symbol"] = sym
        frames.append(ind)
    panel = pd.concat(frames).reset_index()
    if member is not None:
        m = member.rename_axis(index="date", columns="symbol").stack().rename("member").reset_index()
        panel = panel.merge(m, on=["date", "symbol"], how="left")
        panel["member"] = panel["member"].fillna(False).astype(bool)
    else:
        panel["member"] = True
    mom = panel.assign(m=panel["mom_12_1"].where(panel["member"])).pivot(index="date", columns="symbol", values="m")
    n = mom.notna().sum(axis=1)
    pct = (mom.rank(axis=1) - 1).div((n - 1).where(n > 1), axis=0) * 100
    pct = pct.stack().rename("mom_pct").reset_index()
    panel = panel.merge(pct, on=["date", "symbol"], how="left")
    e = cfg["eligibility"]
    panel["eligible"] = panel["member"] & (panel["close"] > e["min_price"]) & (panel["dollar_volume"] > e["min_dollar_volume"])
    return panel


def add_signals(panel: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Signals with and without the MACD condition. A stock that leaves the index is an exit."""
    panel = panel.copy()
    for col, use_macd in (("signal_macd", True), ("signal_no_macd", False)):
        sig = classify(panel, cfg, use_macd=use_macd).to_numpy()
        panel[col] = np.where(panel["member"], sig, "avoid")
    return panel


def regime_series(bench_close: pd.Series, n: int = 200) -> pd.Series:
    """True on days the benchmark closed above its n-day average (new buys allowed)."""
    c = bench_close.sort_index()
    return c > c.rolling(n, min_periods=n).mean()


def simulate(panel: pd.DataFrame, signal_col: str, cfg: dict, start, regime: pd.Series | None = None) -> tuple[pd.Series, pd.DataFrame]:
    """regime: optional date-indexed bool Series; new buys are only placed on True days."""
    bt, mult = cfg["backtest"], cfg["metrics"]["atr_stop_multiple"]
    cost, slots = bt["cost_bps_per_side"] / 1e4, bt["max_positions"]
    start = pd.Timestamp(start)

    def wide(col):
        return panel.pivot(index="date", columns="symbol", values=col).sort_index()

    close_w = wide("close")
    keep = close_w.index >= start
    dts, syms = close_w.index[keep], close_w.columns
    O, H, L = (wide(c).reindex(columns=syms).to_numpy()[keep] for c in ("open", "high", "low"))
    C = close_w.to_numpy()[keep]
    Cf = close_w.ffill().to_numpy()[keep]
    A = wide("atr").reindex(columns=syms).to_numpy()[keep]
    P = wide("mom_pct").reindex(columns=syms).to_numpy()[keep]
    S = wide(signal_col).reindex(columns=syms).to_numpy()[keep]
    R = np.ones(len(dts), bool) if regime is None else regime.astype(bool).reindex(dts, fill_value=False).to_numpy()

    cash, pos, trades = 1.0, {}, []
    pending_in, pending_out = [], set()
    equity = np.empty(len(dts))

    def sell(j, px, i, reason):
        nonlocal cash
        p = pos.pop(j)
        proceeds = p["shares"] * px * (1 - cost)
        cash += proceeds
        trades.append({"symbol": syms[j], "entry": dts[p["i"]], "exit": dts[i], "days": i - p["i"],
                       "ret": proceeds / p["basis"] - 1, "reason": reason})

    for i in range(len(dts)):
        for j in list(pending_out):                       # 1. signal exits at the open
            if j in pos:
                sell(j, O[i, j] if not np.isnan(O[i, j]) else Cf[i, j], i, "signal")
        pending_out.clear()
        for j in list(pos):                               # no bar today: delisted / acquired
            if np.isnan(C[i, j]) and i > pos[j]["i"]:
                sell(j, Cf[i, j], i, "delisted")

        for j, alloc in pending_in:                       # 2. entries at the open
            px = O[i, j]
            spend = min(alloc, cash)
            if np.isnan(px) or j in pos or spend <= 1e-9:
                continue
            cash -= spend
            pos[j] = {"shares": spend / (px * (1 + cost)), "basis": spend, "i": i,
                      "stop": px - mult * A[i - 1, j]}
        pending_in = []

        for j in list(pos):                               # 3. stops during the day
            stop, lo, op = pos[j]["stop"], L[i, j], O[i, j]
            if not np.isnan(lo) and lo <= stop:
                sell(j, min(op, stop) if not np.isnan(op) else stop, i, "stop")

        eq = cash + sum(p["shares"] * Cf[i, j] for j, p in pos.items())  # 4. mark to market
        equity[i] = eq

        for j in pos:                                     # 5. decide tomorrow's orders
            if S[i, j] == "avoid":
                pending_out.add(j)
        free = slots - (len(pos) - len(pending_out))
        if free > 0 and R[i]:
            cand = [j for j in np.flatnonzero(S[i] == "buy") if j not in pos and not np.isnan(A[i, j])]
            cand.sort(key=lambda j: -P[i, j])
            pending_in = [(j, eq / slots) for j in cand[:free]]

    for j in list(pos):                                   # still open at the end: mark at last close
        p = pos[j]
        trades.append({"symbol": syms[j], "entry": dts[p["i"]], "exit": pd.NaT, "days": len(dts) - 1 - p["i"],
                       "ret": p["shares"] * Cf[-1, j] / p["basis"] - 1, "reason": "open"})
    return pd.Series(equity, index=dts, name=signal_col), pd.DataFrame(trades)


def equal_weight_curve(panel: pd.DataFrame, start) -> pd.Series:
    """Every index member, equal weight, rebalanced daily (no costs). A day's return counts
    for stocks that were members at the previous close."""
    c = panel.pivot(index="date", columns="symbol", values="close").sort_index()
    held = (panel.pivot(index="date", columns="symbol", values="member").reindex(index=c.index, columns=c.columns)
            .astype(float).fillna(0).astype(bool).shift(1, fill_value=False))
    r = c.pct_change(fill_method=None).where(held).loc[pd.Timestamp(start):].mean(axis=1).fillna(0)
    r.iloc[0] = 0
    return (1 + r).cumprod().rename("equal_weight")


def buy_hold_curve(close: pd.Series, start) -> pd.Series:
    c = close.sort_index().loc[pd.Timestamp(start):]
    return (c / c.iloc[0]).rename("buy_hold")


def stats(equity: pd.Series, trades: pd.DataFrame | None = None) -> dict:
    eq = equity.dropna()
    r = eq.pct_change().dropna()
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    cagr = (eq.iloc[-1] / eq.iloc[0]) ** (1 / years) - 1 if years > 0 else np.nan
    sd = r.std()
    downside = np.sqrt((np.minimum(r, 0) ** 2).mean())
    dd = eq / eq.cummax() - 1
    out = {
        "start": eq.index[0].strftime("%Y-%m-%d"),
        "end": eq.index[-1].strftime("%Y-%m-%d"),
        "total_return": eq.iloc[-1] / eq.iloc[0] - 1,
        "cagr": cagr,
        "volatility": sd * np.sqrt(252),
        "sharpe": r.mean() / sd * np.sqrt(252) if sd > 0 else np.nan,
        "sortino": r.mean() / downside * np.sqrt(252) if downside > 0 else np.nan,
        "max_drawdown": dd.min(),
        "calmar": cagr / abs(dd.min()) if dd.min() < 0 else np.nan,
    }
    if trades is not None:
        t = trades[trades["reason"] != "open"]
        wins, losses = t.loc[t["ret"] > 0, "ret"], t.loc[t["ret"] <= 0, "ret"]
        out.update({
            "trades": int(len(t)),
            "win_rate": len(wins) / len(t) if len(t) else np.nan,
            "avg_win": wins.mean() if len(wins) else np.nan,
            "avg_loss": losses.mean() if len(losses) else np.nan,
            "profit_factor": wins.sum() / -losses.sum() if losses.sum() < 0 else np.nan,
            "avg_days_held": t["days"].mean() if len(t) else np.nan,
            "stop_exits": int((t["reason"] == "stop").sum()),
        })
    return out


def exposure(trades: pd.DataFrame, equity: pd.Series) -> float:
    """Share of days with at least one open position."""
    held = pd.Series(False, index=equity.index)
    for _, t in trades.iterrows():
        end = t["exit"] if pd.notna(t["exit"]) else equity.index[-1]
        held.loc[t["entry"]:end] = True
    return float(held.mean())
