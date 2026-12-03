"""Backtest the rules from 2015 to today vs. SPY and an equal-weight index.

Survivorship bias is removed by default: each day only stocks that were S&P 500 members
that day can be ranked and bought, and a stock leaving the index is sold.
Also tests two tweaks decided in advance: a market-trend filter (new buys only while SPY
is above its 200-day average) and 20 positions instead of 10.

Usage (from backend/):  python -m screener.run_backtest [--refetch] [--current-members-only]
Writes data/backtest.json and prints a summary.
"""
import argparse
import copy
import json
import math
import time

import pandas as pd

from .backtest import add_signals, build_panel, buy_hold_curve, equal_weight_curve, exposure, regime_series, simulate, stats
from .config import DATA_DIR, load_config
from .membership import load_membership, member_mask, symbols_since
from .prices import fetch_prices, save_prices
from .universe import load_universe

HISTORY_PATH = DATA_DIR / "history.parquet"
REMOVED_PATH = DATA_DIR / "history_removed.parquet"
OUT_PATH = DATA_DIR / "backtest.json"

# (key, label, use_macd, market filter, positions)
VARIANTS = [
    ("macd", "Rules with MACD", True, False, 10),
    ("base", "Rules without MACD", False, False, 10),
    ("filter", "Without MACD + market filter", False, True, 10),
    ("pos20", "Without MACD + 20 positions", False, False, 20),
    ("filter_pos20", "Without MACD + filter + 20 positions", False, True, 20),
]
BENCHMARKS = {"spy": "SPY buy & hold", "equal_weight": "S&P 500 members, equal weight"}


def clean(x):
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, list):
        return [clean(v) for v in x]
    if isinstance(x, (float, int)) and not isinstance(x, bool):
        return None if isinstance(x, float) and math.isnan(x) else round(float(x), 6)
    if hasattr(x, "item"):  # numpy scalar
        return clean(x.item())
    return x


def periods(curve: pd.Series, trades, split) -> dict:
    split = pd.Timestamp(split)
    out = {}
    for key, part in (("full", curve), ("before_split", curve[curve.index < split]), ("after_split", curve[curve.index >= split])):
        t = None
        if trades is not None:
            t = trades[(trades["entry"] >= part.index[0]) & (trades["entry"] <= part.index[-1])]
        out[key] = stats(part, t)
    return out


def load_history(cfg, uni, mem, refetch: bool) -> pd.DataFrame:
    bt = cfg["backtest"]
    if refetch or not HISTORY_PATH.exists():
        save_prices(fetch_prices(uni["symbol"].tolist() + [bt["benchmark"]], start=str(bt["history_start"])), HISTORY_PATH)
    hist = pd.read_parquet(HISTORY_PATH)
    if mem is not None:
        if refetch or not REMOVED_PATH.exists():
            have = set(hist["symbol"])
            need = [s for s in symbols_since(mem, bt["history_start"]) if s not in have]
            save_prices(fetch_prices(need, start=str(bt["history_start"])), REMOVED_PATH)
        hist = pd.concat([hist, pd.read_parquet(REMOVED_PATH)], ignore_index=True)
    return hist


def coverage(mem: pd.DataFrame, member: pd.DataFrame, have: set, start) -> float:
    """Share of member-days since `start` for which we have prices."""
    m = member.loc[pd.Timestamp(start):]
    total = m.to_numpy().sum()
    covered = m[[c for c in m.columns if c in have]].to_numpy().sum()
    return covered / total if total else float("nan")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refetch", action="store_true", help="download history again")
    ap.add_argument("--current-members-only", action="store_true", help="old biased test: today's members only")
    args = ap.parse_args()
    cfg = load_config()
    bt = cfg["backtest"]
    t0 = time.time()

    uni = load_universe(cfg["universe"]["source_url"], cfg["universe"]["cache_days"])
    mem = None if args.current_members_only else load_membership()
    hist = load_history(cfg, uni, mem, args.refetch)
    bench = hist[hist["symbol"] == bt["benchmark"]].set_index("date")["close"].sort_index()
    stocks = hist[hist["symbol"] != bt["benchmark"]]
    dates = pd.DatetimeIndex(sorted(stocks["date"].unique()))

    if mem is None:
        stocks = stocks[stocks["symbol"].isin(uni["symbol"])]
        member, cov = None, None
    else:
        all_syms = sorted(set(mem["symbol"]) | set(stocks["symbol"]))
        member = member_mask(mem, dates, all_syms)
        cov = coverage(mem, member, set(stocks["symbol"]), bt["start"])
        member = member[[c for c in member.columns if c in set(stocks["symbol"])]]
    print(f"History: {stocks['symbol'].nunique()} stocks, {dates[0]:%Y-%m-%d} to {dates[-1]:%Y-%m-%d}"
          + ("" if cov is None else f"; prices cover {cov:.1%} of member-days since {bt['start']}"))

    panel = add_signals(build_panel(stocks, cfg, member), cfg)
    print(f"Indicators + signals: {len(panel):,} rows ({time.time() - t0:.0f}s)")

    start = pd.Timestamp(bt["start"])
    regime = regime_series(bench)
    curves, trades, names = {}, {}, {}
    for key, label, use_macd, use_filter, slots in VARIANTS:
        c = copy.deepcopy(cfg)
        c["backtest"]["max_positions"] = slots
        eq, tr = simulate(panel, "signal_macd" if use_macd else "signal_no_macd", c, start, regime if use_filter else None)
        curves[key], trades[key], names[key] = eq, tr, label
    idx = curves["base"].index
    curves["spy"] = buy_hold_curve(bench, start).reindex(idx).ffill()
    curves["equal_weight"] = equal_weight_curve(panel, start).reindex(idx).ffill()
    names.update(BENCHMARKS)
    print(f"Simulated {len(VARIANTS)} variants ({time.time() - t0:.0f}s)")

    result = {"generated": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M"), "config": {k: str(v) for k, v in bt.items()},
              "survivorship_corrected": mem is not None, "price_coverage": cov, "names": names,
              "stats": {}, "exposure": {}, "yearly": {}}
    for k, c in curves.items():
        result["stats"][k] = periods(c, trades.get(k), bt["split_date"])
        yearly = c.resample("YE").last()
        yearly = pd.concat([pd.Series([c.iloc[0]], index=[c.index[0]]), yearly]).pct_change().dropna()
        result["yearly"][k] = {str(d.year): v for d, v in yearly.items()}
    for k, t in trades.items():
        result["exposure"][k] = exposure(t, curves[k])
    weekly = pd.DataFrame(curves).resample("W-FRI").last().dropna()
    result["curves"] = {"dates": [d.strftime("%Y-%m-%d") for d in weekly.index], **{k: weekly[k].tolist() for k in curves}}
    last = trades["base"].sort_values("entry").tail(200)
    result["recent_trades"] = [
        {**r, "entry": r["entry"].strftime("%Y-%m-%d"), "exit": None if pd.isna(r["exit"]) else r["exit"].strftime("%Y-%m-%d")}
        for r in last.to_dict("records")
    ]
    OUT_PATH.write_text(json.dumps(clean(result)), encoding="utf-8")

    rows = []
    for k in curves:
        for p in ("full", "before_split", "after_split"):
            s = result["stats"][k][p]
            rows.append({"strategy": names[k], "period": f"{s['start'][:4]}-{s['end'][:4]}", "CAGR": s["cagr"],
                         "Vol": s["volatility"], "Sharpe": s["sharpe"], "MaxDD": s["max_drawdown"],
                         "Trades": s.get("trades"), "Win%": s.get("win_rate"), "PF": s.get("profit_factor")})
    df = pd.DataFrame(rows)
    fmt = {"CAGR": "{:.1%}", "Vol": "{:.0%}", "MaxDD": "{:.1%}", "Win%": "{:.0%}", "Sharpe": "{:.2f}", "PF": "{:.2f}"}
    for c, f in fmt.items():
        df[c] = df[c].map(lambda v, f=f: "" if v is None or pd.isna(v) else f.format(v))
    df["Trades"] = df["Trades"].map(lambda v: "" if v is None or pd.isna(v) else str(int(v)))
    print(df.to_string(index=False))
    print("Exposure:", {names[k]: f"{v:.0%}" for k, v in result["exposure"].items()})
    print(f"-> {OUT_PATH}  ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
