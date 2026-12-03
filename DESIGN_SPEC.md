# Stock Screener — Design Spec v0.3

A research **screener**: it ranks S&P 500 stocks and sectors by 4 metrics and labels each stock's setup on a hosted website. The backtest (section 7) showed no trading edge, so the labels describe the setup; they are not buy or sell calls. Educational tool, not financial advice.

## 1. Metrics

| # | Metric | Role |
|---|---|---|
| 1 | **12-1 month momentum** (percentile rank vs. universe) | Is it a leader? |
| 2 | **Trend filter**: close > SMA200 and SMA50 > SMA200 | Is the long-term trend up? |
| 3 | **RSI(14)** | Is now a pullback or overextended? |
| 4 | **MACD(12, 26, 9)**: MACD line, signal line, histogram | Is short-term momentum turning up or down? |

Display only: ATR(14), shown as a 2×ATR stop distance.

## 2. Signal rules

Eligible: price > $5 and 20-day average dollar volume > $20M.

**MACD turning up** means the histogram rose versus the prior day, or the MACD line crossed above the signal line in the last 3 days.

| Label | Rule |
|---|---|
| Pullback, MACD up | Trend OK, momentum ≥ 80th pct, RSI 30–45, **MACD turning up** |
| Pullback | Same, but MACD not turning up yet |
| Strong trend | Trend OK, momentum ≥ 80th pct, RSI 45–70, MACD line > signal line |
| Overbought | Trend OK, RSI > 70 |
| Weak / downtrend | Close < SMA200, momentum < 50th pct, or MACD crossed below signal while RSI > 70 |
| Neutral | Everything else |

Sorted by momentum within each group. All thresholds live in `config.yaml`.

**Validation gate:** backtest from 2015 to today, both **with and without the MACD condition**, vs. SPY (CAGR, Sharpe, max drawdown, win rate, trade count). Keep MACD only if it improves the risk-adjusted results.

## 3. Data (free)

| Need | Source |
|---|---|
| Daily history (all metrics) | yfinance, nightly batch (Alpaca daily bars as fallback) |
| Live prices (picks + watchlist, ~30 symbols) | Alpaca IEX snapshot API, one call covers all symbols |
| Universe | S&P 500 list, cached CSV, refreshed weekly |

Signals are computed once a day after the close. Intraday values are marked *provisional*.

## 4. Hosted architecture ($0, no server to maintain)

Your computer doesn't need to be on. The heavy work runs on a schedule in the cloud. The website is static files plus one tiny function for live prices.

```
GitHub Actions (cron, weekdays ~5:30pm ET)
   └─ Python: fetch → metrics → signals → export JSON
        (picks.json, stocks/<SYM>.json; backtest.json is committed, refreshed by hand)
   └─ npm run build → wrangler pages deploy   (data is never committed to git)
                              │
Cloudflare Pages ◀────────────┘  React site reads the JSON files
      │
      └─ Pages Function /api/quotes  (holds the Alpaca key, caches 30s)
             └─ Alpaca snapshot API → browser polls every 30s during market hours
```

| Piece | Service | Free tier |
|---|---|---|
| Code + nightly job | GitHub (private repo) + GitHub Actions | 2,000 Actions min/month (needs about 150) |
| Website + live price function | Cloudflare Pages (direct upload) + Pages Functions | Unlimited bandwidth; 100k function calls/day |

Stack: Python 3.12, pandas, our own indicator code (batch job); React + Vite + TypeScript with hand-drawn SVG charts (site). This **replaces** FastAPI, SQLite and APScheduler from v0.1. The same Python code runs locally for development.

## 5. Hosting setup (one-time, about 30 min)

1. **GitHub:** create a free account and an empty **private** repo named `stock_trading`. Claude pushes the project.
2. **Cloudflare:** create a free account. Copy your **Account ID** (shown on the Workers & Pages overview page). Then create an **API token**: My Profile → API Tokens → Create Token → template "Edit Cloudflare Workers", or a custom token with *Account › Cloudflare Pages › Edit*.
3. **GitHub secrets:** go to repo → Settings → Secrets and variables → Actions, and add `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`.
4. **First deploy:** go to GitHub → Actions → "Nightly update" → *Run workflow*. It creates the Pages project `stock-screener` and publishes `https://stock-screener.pages.dev`.
5. **Live prices (optional):** sign up at alpaca.markets (free paper account) and copy the API key ID and secret. In Cloudflare → Workers & Pages → stock-screener → Settings → Variables and Secrets, add `ALPACA_KEY_ID` and `ALPACA_SECRET` as *encrypted* secrets. Without them, the site shows the last close.

After that, it updates itself every weekday. You just open the URL from any device. Anyone with the link can view it.

Keys never go in the code or the browser. They live only in GitHub and Cloudflare secrets.

## 6. Screens

Clickable mockup: `mockup/screener_mockup.html` (sample data).

1. **Picks:**
   - **Sector momentum:** each sector (GICS, from the S&P 500 list) ranked by the median momentum percentile of its stocks. Click a sector to query it.
   - **Top 3 picks** for the selected sector, ranked by signal, then by momentum.
   - A table filtered by sector, signal and ticker search, showing all metrics (including the MACD state).
2. **Stock detail:** candlestick chart with SMA50/200, an RSI pane, a MACD pane, and why it got its signal.
3. **Backtest:** equity curve vs. SPY and the stats table (with vs. without MACD).
4. **Status bar:** last update time, and whether the market is open or closed.

## 7. Phases

1. Data fetch + 4 metrics + unit tests (local) — **done.** Indicators are written in our own code instead of pandas-ta, so they're tested and have one less dependency.
2. Signal engine + backtest → **review results together** — done. The rules **did not pass** the validation gate, even after the fixes below.

   The backtest now uses **point-in-time S&P 500 membership** (github.com/fja05680/sp500): each day only that day's members can be bought, and a stock leaving the index is sold. Prices cover 91% of member-days; Yahoo has no data for many acquired companies.

   | 2015 – Dec 2026, bias-corrected | CAGR | Vol | Sharpe | Max DD |
   |---|---|---|---|---|
   | Rules with MACD | 5.8% | 22% | 0.37 | −39.6% |
   | Rules without MACD | 8.2% | 27% | 0.43 | −41.8% |
   | Without MACD + market filter (SPY > SMA200) | 1.2% | 21% | 0.17 | −52.6% |
   | Without MACD + 20 positions | 7.4% | 23% | 0.42 | −35.4% |
   | Without MACD + filter + 20 positions | 6.0% | 20% | 0.39 | −36.4% |
   | SPY buy & hold | 13.2% | 18% | 0.79 | −33.7% |
   | S&P 500 members, equal weight | 11.9% | 18% | 0.71 | −39.8% |

   - The first run, which used only today's members, showed 17.6–22.1% a year. Almost all of that was survivorship bias.
   - MACD hurt. The market filter hurt the most: it skipped the buys right after sell-offs. 20 positions lowered drawdowns a little but not enough.
   - All variants trail SPY in both halves (2015–2020 and 2021–2026), so this isn't one bad period.
3. Nightly job writes JSON + GitHub Actions workflow — **done** (`backend/screener/export.py`, `.github/workflows/nightly.yml`). Not run on GitHub yet.
4. React front end (Picks → Detail → Backtest), run locally — **done** (`frontend/`). Live prices via `frontend/functions/api/quotes.js` are untested until deployed with Alpaca keys.
5. Cloudflare Pages deploy + Worker for live quotes + Access login

## 8. Known limits

- yfinance is unofficial, and Yahoo sometimes blocks cloud IPs like GitHub Actions. If that happens, we fall back to Alpaca daily bars.
- The IEX feed has accurate prices but only partial volume.
- Live prices refresh by polling every 30s, not by tick-by-tick streaming.
- The backtest is missing prices for about 9% of member-days (acquired companies that Yahoo no longer has).
- GitHub may pause scheduled jobs after 60 days with no repo activity. Re-enable with one click.

## 9. Decisions

- [x] 4 metrics and thresholds approved (including the MACD rules)
- [x] Hosting approved: GitHub Actions + Cloudflare Pages/Workers ($0)
- [x] No Cloudflare Access login lock
- [x] Front-end layout approved (`mockup/screener_mockup.html`)
