import copy

import pandas as pd
import pytest

from screener.backtest import simulate, stats
from screener.config import load_config
from screener.signals import classify

CFG = load_config()

BASE = dict(close=110.0, sma_slow=100.0, trend_ok=True, mom_pct=90.0, rsi=40.0, macd_hist=-0.1,
            macd_turning_up=True, macd_crossed_down=False, eligible=True)


def label(**over):
    row = pd.DataFrame([{**BASE, **over}])
    return classify(row, CFG).iloc[0], classify(row, CFG, use_macd=False).iloc[0]


def test_signal_rules():
    assert label() == ("buy", "buy")
    assert label(macd_turning_up=False) == ("watch", "buy")         # MACD only matters in the MACD variant
    assert label(rsi=60, macd_hist=0.2)[0] == "strong"
    assert label(rsi=60, macd_hist=-0.2)[0] == "neutral"
    assert label(rsi=75, macd_hist=0.2)[0] == "ext"
    assert label(close=95)[0] == "avoid"                             # below SMA200
    assert label(mom_pct=40)[0] == "avoid"                           # weak momentum
    assert label(rsi=75, macd_hist=-0.1, macd_crossed_down=True)[0] == "avoid"
    assert label(mom_pct=70)[0] == "neutral"                         # not a leader, not weak
    assert label(eligible=False)[0] == "neutral"                     # illiquid: never a buy
    assert label(mom_pct=float("nan"))[0] == "neutral"               # new listing


def panel(signals, lows=None, opens=(10, 11, 12, 13, 14)):
    d = pd.bdate_range("2024-01-01", periods=len(signals))
    lows = lows or [o - 0.5 for o in opens]
    return pd.DataFrame({"date": d, "symbol": "X", "open": opens, "high": [o + 0.5 for o in opens], "low": lows,
                         "close": list(opens), "atr": 1.0, "mom_pct": 90.0, "sig": signals})


def cfg(cost_bps=0):
    c = copy.deepcopy(CFG)
    c["backtest"].update(max_positions=1, cost_bps_per_side=cost_bps)
    c["metrics"]["atr_stop_multiple"] = 2
    return c


def test_enters_next_open_and_exits_on_avoid():
    eq, tr = simulate(panel(["buy", "neutral", "neutral", "avoid", "neutral"]), "sig", cfg(), "2024-01-01")
    assert len(tr) == 1
    t = tr.iloc[0]
    assert t["entry"] == pd.Timestamp("2024-01-02") and t["exit"] == pd.Timestamp("2024-01-05")
    assert t["ret"] == pytest.approx(14 / 11 - 1) and t["reason"] == "signal"
    assert eq.iloc[0] == 1 and eq.iloc[-1] == pytest.approx(14 / 11)


def test_stop_loss():
    # entry at 11, stop = 11 - 2 x 1 = 9; day 3 trades down to 8.5
    p = panel(["buy", "neutral", "neutral", "neutral", "neutral"], lows=[9.5, 10.5, 8.5, 12.5, 13.5])
    _, tr = simulate(p, "sig", cfg(), "2024-01-01")
    assert tr.iloc[0]["reason"] == "stop" and tr.iloc[0]["ret"] == pytest.approx(9 / 11 - 1)


def test_costs_both_sides():
    _, tr = simulate(panel(["buy", "neutral", "neutral", "avoid", "neutral"]), "sig", cfg(10), "2024-01-01")
    assert tr.iloc[0]["ret"] == pytest.approx(14 * 0.999 / (11 * 1.001) - 1)


def test_open_position_marked_at_end():
    _, tr = simulate(panel(["buy", "neutral", "neutral", "neutral", "neutral"]), "sig", cfg(), "2024-01-01")
    assert tr.iloc[0]["reason"] == "open" and tr.iloc[0]["ret"] == pytest.approx(14 / 11 - 1)


def test_regime_filter_blocks_new_buys():
    p = panel(["buy", "buy", "neutral", "neutral", "neutral"])
    off = pd.Series(False, index=pd.bdate_range("2024-01-01", periods=5))
    _, tr = simulate(p, "sig", cfg(), "2024-01-01", regime=off)
    assert tr.empty
    on_day2 = off.copy()
    on_day2.iloc[1] = True                                       # filter allows buys from day 2's close
    _, tr = simulate(p, "sig", cfg(), "2024-01-01", regime=on_day2)
    assert tr.iloc[0]["entry"] == pd.Timestamp("2024-01-03")


def test_delisted_position_is_closed_at_last_price():
    p = panel(["buy", "neutral", "neutral", "neutral", "neutral"])
    p = p[p["date"] < "2024-01-04"]                              # X stops trading after day 3
    other = panel(["neutral"] * 5).assign(symbol="Y")
    _, tr = simulate(pd.concat([p, other]), "sig", cfg(), "2024-01-01")
    t = tr[tr.symbol == "X"].iloc[0]
    assert t["reason"] == "delisted" and t["ret"] == pytest.approx(12 / 11 - 1)


def test_membership_mask_and_renames():
    from screener.membership import member_mask, parse_membership
    mem = parse_membership("ticker,start_date,end_date\nFB,2013-12-23,2022-06-09\nMETA,2022-06-09,\nOLD,2014-01-01,2014-01-03\n")
    assert set(mem.symbol) == {"META", "OLD"}                   # FB history filed under META
    d = pd.DatetimeIndex(["2013-12-20", "2014-01-02", "2014-01-03", "2022-06-09"])
    m = member_mask(mem, d, ["META", "OLD", "ZZZ"])
    assert m["META"].tolist() == [False, True, True, True]
    assert m["OLD"].tolist() == [False, True, False, False]      # end date is exclusive
    assert not m["ZZZ"].any()


def test_non_members_are_not_ranked_or_bought():
    from screener.backtest import add_signals, build_panel
    n = 300
    d = pd.bdate_range("2023-01-02", periods=n)
    mk = lambda sym, a, b: pd.DataFrame({"date": d, "symbol": sym, "open": 0.0, "high": 0.0, "low": 0.0, "close": 0.0, "volume": 1e6}).assign(
        close=pd.Series(range(n)).map(lambda i: a + (b - a) * i / n).to_numpy()).assign(
        open=lambda x: x.close, high=lambda x: x.close * 1.01, low=lambda x: x.close * 0.99)
    prices = pd.concat([mk("IN", 50, 100), mk("IN2", 50, 80), mk("OUT", 50, 200)])
    member = pd.DataFrame({"IN": True, "IN2": True, "OUT": False}, index=d)
    p = add_signals(build_panel(prices, CFG, member), CFG)
    last = p[p.date == d[-1]].set_index("symbol")
    # OUT has the best momentum but is not a member, so IN ranks first
    assert last.loc["IN", "mom_pct"] == 100 and last.loc["IN2", "mom_pct"] == 0
    assert pd.isna(last.loc["OUT", "mom_pct"])
    assert last.loc["OUT", "signal_no_macd"] == "avoid" and not last.loc["OUT", "eligible"]


def test_stats_on_known_curve():
    idx = pd.bdate_range("2020-01-01", periods=4)
    s = stats(pd.Series([1.0, 1.2, 0.9, 1.1], index=idx))
    assert s["max_drawdown"] == pytest.approx(0.9 / 1.2 - 1)
    assert s["total_return"] == pytest.approx(0.1)
