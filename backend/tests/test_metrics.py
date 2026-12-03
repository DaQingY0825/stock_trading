import numpy as np
import pandas as pd
import pytest

from screener import metrics as M
from screener.config import load_config
from screener.prices import to_long
from screener.universe import parse_constituents


def s(values):
    return pd.Series(values, index=pd.bdate_range("2024-01-01", periods=len(values)), dtype=float)


def test_sma():
    out = M.sma(s([1, 2, 3, 4, 5]), 3)
    assert out.iloc[:2].isna().all()
    assert out.iloc[2:].tolist() == [2, 3, 4]


def test_ema_hand_computed():
    # span 3 -> alpha 0.5, seeded with the first value
    assert M.ema(s([1, 2, 3]), 3).tolist() == [1, 1.5, 2.25]


def test_wilder_seed_and_recursion():
    out = M.wilder(s([np.nan, 2, 4, 6, 8]), 3)
    assert out.iloc[:3].isna().all()
    assert out.iloc[3] == pytest.approx(4)                  # mean(2, 4, 6)
    assert out.iloc[4] == pytest.approx((4 * 2 + 8) / 3)


def test_rsi_hand_computed():
    # diffs: +1, -0.5, +1, -0.5, +1 ; period 3
    out = M.rsi(s([10, 11, 10.5, 11.5, 11, 12]), 3)
    assert out.iloc[:3].isna().all()
    assert out.iloc[3] == pytest.approx(80.0)               # RS = 0.6667 / 0.1667 = 4
    assert out.iloc[4] == pytest.approx(100 - 100 / 2.6)    # RS = 1.6
    assert out.iloc[5] == pytest.approx(100 - 100 / 4.4)    # RS = 3.4


def test_rsi_edges():
    assert M.rsi(s(range(1, 40)), 14).iloc[-1] == 100
    assert M.rsi(s(range(40, 1, -1)), 14).iloc[-1] == pytest.approx(0)
    assert M.rsi(s([5] * 30), 14).iloc[-1] == 50


def test_momentum_12_1():
    close = s(range(1, 301))  # close[i] = i + 1
    out = M.momentum_12_1(close, 252, 21)
    assert out.iloc[-1] == pytest.approx(279 / 48 - 1)
    assert out.iloc[:252].isna().all()


def test_percentile_rank():
    out = M.percentile_rank(pd.Series([10, np.nan, 30, 20]))
    assert out.tolist()[0] == 0 and out.tolist()[2] == 100 and out.tolist()[3] == 50
    assert np.isnan(out.iloc[1])


def test_trend_flags():
    up = M.trend(s(np.linspace(10, 100, 260)), 50, 200).iloc[-1]
    down = M.trend(s(np.linspace(100, 10, 260)), 50, 200).iloc[-1]
    assert up["trend_ok"] and up["pct_vs_sma_slow"] > 0
    assert not down["trend_ok"] and down["pct_vs_sma_slow"] < 0


def test_macd():
    flat = M.macd(s([50] * 60))
    assert flat["macd"].abs().max() == 0 and flat["macd_hist"].abs().max() == 0
    # falling then rising: histogram must cross up and be flagged as turning up
    v = M.macd(s(list(np.linspace(100, 80, 60)) + list(np.linspace(80, 95, 15))))
    assert v["macd_hist"].iloc[50] < 0 and v["macd_hist"].iloc[-1] > 0
    pos = v.index.get_loc((v["macd_hist"] > 0).idxmax())   # first bullish cross
    assert pos >= 60                                        # only after the low at bar 59
    # flagged on the cross day and for the next 2 days via the 3-day lookback
    assert v["macd_turning_up"].iloc[pos : pos + 3].all()
    assert not flat["macd_turning_up"].any()


def test_atr_constant_range():
    n = 30
    close = s([100] * n)
    out = M.atr(close + 1, close - 1, close, 14)
    assert out.iloc[-1] == pytest.approx(2)


def _bars(sym, closes):
    d = pd.bdate_range("2023-01-02", periods=len(closes))
    c = np.array(closes, dtype=float)
    return pd.DataFrame({"date": d, "symbol": sym, "open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": 1_000_000})


def test_snapshot_end_to_end():
    cfg = load_config()
    n = 300
    prices = pd.concat([
        _bars("UP", np.linspace(50, 150, n)),
        _bars("FLAT", [80] * n),
        _bars("DOWN", np.linspace(150, 50, n)),
        _bars("CHEAP", np.linspace(2, 4, n)),
    ])
    uni = pd.DataFrame({"symbol": ["UP", "FLAT", "DOWN", "CHEAP"], "name": list("abcd"),
                        "sector": ["Tech", "Tech", "Energy", "Energy"], "sub_industry": list("wxyz")})
    snap = M.snapshot(prices, uni, cfg).set_index("symbol")
    assert snap.loc["UP", "mom_pct"] > snap.loc["FLAT", "mom_pct"] > snap.loc["DOWN", "mom_pct"]
    assert bool(snap.loc["UP", "trend_ok"]) and not bool(snap.loc["DOWN", "trend_ok"])
    assert not bool(snap.loc["CHEAP", "eligible"])              # price < $5
    assert bool(snap.loc["UP", "eligible"])                     # ~$150 x 1M shares
    assert snap.loc["UP", "sector"] == "Tech"


def test_to_long_from_yfinance_layout():
    idx = pd.DatetimeIndex(["2024-01-02", "2024-01-03"], name="Date")
    cols = pd.MultiIndex.from_product([["AAA", "BBB"], ["Open", "High", "Low", "Close", "Volume"]])
    wide = pd.DataFrame(np.arange(20, dtype=float).reshape(2, 10), index=idx, columns=cols)
    wide.loc["2024-01-03", ("BBB", "Close")] = np.nan       # missing bar is dropped
    out = to_long(wide, ["AAA", "BBB", "ZZZ"])
    assert list(out.columns) == ["date", "symbol", "open", "high", "low", "close", "volume"]
    assert len(out[out.symbol == "AAA"]) == 2 and len(out[out.symbol == "BBB"]) == 1


def test_parse_constituents():
    html = """<table id="constituents"><tr><th>Symbol</th><th>Security</th><th>GICS Sector</th>
    <th>GICS Sub-Industry</th></tr><tr><td>BRK.B</td><td>Berkshire Hathaway</td><td>Financials</td>
    <td>Multi-Sector Holdings</td></tr><tr><td>AAPL</td><td>Apple Inc.</td><td>Information Technology</td>
    <td>Technology Hardware</td></tr></table>"""
    df = parse_constituents(html)
    assert df["symbol"].tolist() == ["AAPL", "BRK-B"]
    assert df.set_index("symbol").loc["BRK-B", "sector"] == "Financials"
