"""Phase 1 entry point: fetch universe + prices, compute metrics, write data/snapshot.csv.

Usage (from backend/):  python -m screener.run_metrics [--no-fetch] [--limit N]
"""
import argparse
import time

from .config import DATA_DIR, load_config
from .metrics import snapshot
from .prices import PRICES_PATH, fetch_prices, load_prices, save_prices
from .signals import LABELS, SIGNALS, classify
from .universe import load_universe

SNAPSHOT_PATH = DATA_DIR / "snapshot.csv"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-fetch", action="store_true", help="reuse data/prices.parquet")
    ap.add_argument("--limit", type=int, default=0, help="only the first N symbols (for quick tests)")
    args = ap.parse_args()
    cfg = load_config()

    t0 = time.time()
    uni = load_universe(cfg["universe"]["source_url"], cfg["universe"]["cache_days"])
    symbols = uni["symbol"].tolist()
    if args.limit:
        symbols = symbols[: args.limit]
        uni = uni[uni["symbol"].isin(symbols)]
    print(f"Universe: {len(symbols)} symbols, {uni['sector'].nunique()} sectors")

    if args.no_fetch and PRICES_PATH.exists():
        prices = load_prices()
        prices = prices[prices["symbol"].isin(symbols)]
    else:
        prices = fetch_prices(symbols, cfg["history"]["period"], cfg["history"]["batch_size"])
        save_prices(prices)
    got = prices["symbol"].nunique()
    print(f"Prices: {len(prices):,} bars for {got} symbols ({prices['date'].min():%Y-%m-%d} to {prices['date'].max():%Y-%m-%d})")
    missing = sorted(set(symbols) - set(prices["symbol"]))
    if missing:
        print(f"  No data for {len(missing)}: {', '.join(missing[:20])}{' ...' if len(missing) > 20 else ''}")

    snap = snapshot(prices, uni, cfg)
    snap.insert(4, "signal", classify(snap, cfg))
    SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
    snap.to_csv(SNAPSHOT_PATH, index=False, float_format="%.6g")
    print(f"Snapshot: {len(snap)} rows -> {SNAPSHOT_PATH}  ({time.time() - t0:.0f}s)")
    counts = snap["signal"].value_counts()
    print("Signals: " + ", ".join(f"{LABELS[k]} {counts.get(k, 0)}" for k in SIGNALS))


if __name__ == "__main__":
    main()
