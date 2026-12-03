import { useState } from "react";
import { num, pct, tone } from "../format";
import { useJson, useSize } from "../hooks";
import type { Backtest } from "../types";

type Period = "full" | "before_split" | "after_split";
const COLORS: Record<string, string> = {
  base: "var(--acc)", macd: "var(--watch)", filter: "var(--ext)", pos20: "var(--buy)",
  filter_pos20: "var(--avoid)", spy: "var(--ink)", equal_weight: "var(--neutral)",
};
const BENCH = new Set(["spy", "equal_weight"]);

export default function BacktestView() {
  const { data: bt, error } = useJson<Backtest>("data/backtest.json");
  const [period, setPeriod] = useState<Period>("full");
  const [on, setOn] = useState<Set<string>>(new Set(["base", "macd", "spy", "equal_weight"]));

  if (error) return <p className="err band">No backtest results yet ({error}). Run screener.run_backtest and the export.</p>;
  if (!bt) return null;
  const keys = Object.keys(bt.names);
  const strat = keys.filter((k) => !BENCH.has(k));
  const s0 = bt.stats[keys[0]][period];
  const spy = bt.stats.spy?.full;
  const best = strat.reduce((a, k) => (bt.stats[k].full.sharpe > bt.stats[a].full.sharpe ? k : a), strat[0]);
  const years = Object.keys(bt.yearly[keys[0]]);

  return (
    <main>
      <section className="band">
        <div className="wrap">
          <h2 style={{ fontSize: 26 }}>None of the rule sets beat simply holding SPY</h2>
          <div className="verdict">
            Best rule set: <b>{bt.names[best]}</b>, {pct(bt.stats[best].full.cagr, 1, false)} a year with a Sharpe of{" "}
            {num(bt.stats[best].full.sharpe, 2)}. SPY earned {pct(spy?.cagr, 1, false)} with a Sharpe of {num(spy?.sharpe, 2)}.
            That's why the screener's labels describe setups instead of recommending trades.
          </div>

          <div className="bar">
            <div className="seg" role="group" aria-label="Period">
              {([["full", "Whole period"], ["before_split", "First half"], ["after_split", "Second half"]] as const).map(([k, l]) => (
                <button key={k} className={period === k ? "on" : ""} onClick={() => setPeriod(k)}>{l}</button>
              ))}
            </div>
            <span className="note" style={{ margin: 0 }}>{s0.start} to {s0.end}</span>
          </div>

          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th className="l">Strategy</th><th>Annual return</th><th>Volatility</th><th>Sharpe</th><th>Worst drop</th>
                  <th>Trades</th><th>Win rate</th><th>Profit factor</th>
                </tr>
              </thead>
              <tbody>
                {keys.map((k) => {
                  const s = bt.stats[k][period];
                  return (
                    <tr key={k} style={{ cursor: "default" }}>
                      <td className="l"><span className="sw" style={{ background: COLORS[k], marginRight: 8 }} />{BENCH.has(k) ? <b>{bt.names[k]}</b> : bt.names[k]}</td>
                      <td className={tone(s.cagr)}>{pct(s.cagr)}</td>
                      <td>{pct(s.volatility, 0, false)}</td>
                      <td>{num(s.sharpe, 2)}</td>
                      <td className="dn">{pct(s.max_drawdown, 0)}</td>
                      <td>{s.trades ?? ""}</td>
                      <td>{s.win_rate == null ? "" : pct(s.win_rate, 0, false)}</td>
                      <td>{s.profit_factor == null ? "" : num(s.profit_factor, 2)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <h2 style={{ marginTop: 28 }}>Growth of $1 (log scale)</h2>
          <div className="legend">
            {keys.map((k) => (
              <label key={k}>
                <input type="checkbox" checked={on.has(k)} style={{ minHeight: 0 }}
                  onChange={() => setOn((s) => { const n = new Set(s); n.has(k) ? n.delete(k) : n.add(k); return n; })} />
                <span className="sw" style={{ background: COLORS[k] }} />{bt.names[k]}
              </label>
            ))}
          </div>
          <EquityChart bt={bt} keys={keys.filter((k) => on.has(k))} />

          <h2 style={{ marginTop: 28 }}>Year by year</h2>
          <div className="scroll">
            <table>
              <thead><tr><th className="l">Year</th>{keys.map((k) => <th key={k}>{bt.names[k]}</th>)}</tr></thead>
              <tbody>
                {years.map((y) => (
                  <tr key={y} style={{ cursor: "default" }}>
                    <td className="l">{y}</td>
                    {keys.map((k) => <td key={k} className={tone(bt.yearly[k][y])}>{pct(bt.yearly[k][y], 0)}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <h2 style={{ marginTop: 28 }}>How the test works</h2>
          <ul className="note" style={{ fontSize: 14, lineHeight: 1.6, maxWidth: "80ch" }}>
            <li>Decisions use each day's close; trades fill at the next day's open. {bt.config.cost_bps_per_side} basis points of cost on every buy and sell.</li>
            <li>Up to {bt.config.max_positions} equal positions (20 in the "20 positions" variants). Exit on a "Weak / downtrend" label, on a 2×ATR stop, or when a stock leaves the index.</li>
            <li>{bt.survivorship_corrected
              ? <>Only stocks in the S&amp;P 500 on each date can be bought, which removes survivorship bias. Prices cover {pct(bt.price_coverage, 0, false)} of member-days; Yahoo no longer has some acquired companies.</>
              : <>Warning: this run used today's members only, which overstates results.</>}</li>
            <li>"Market filter" variants only buy while SPY is above its 200-day average. First half: {bt.stats[keys[0]].before_split.start.slice(0, 4)}–{bt.stats[keys[0]].before_split.end.slice(0, 4)}; second half: {bt.stats[keys[0]].after_split.start.slice(0, 4)}–{bt.stats[keys[0]].after_split.end.slice(0, 4)}.</li>
            <li>Last run {bt.generated}. Past results don't predict future returns.</li>
          </ul>
        </div>
      </section>
    </main>
  );
}

function EquityChart({ bt, keys }: { bt: Backtest; keys: string[] }) {
  const [ref, { w: W, h: H }] = useSize<HTMLDivElement>();
  const dates = bt.curves.dates;
  let body = null;
  if (W > 0 && H > 0 && keys.length) {
    const L = 4, R = 52, T = 12, B = 22, pw = W - L - R, ph = H - T - B;
    const series = keys.map((k) => ({ k, v: bt.curves[k] as number[] }));
    const all = series.flatMap((s) => s.v).filter((v) => v > 0);
    const lo = Math.log(Math.min(...all)), hi = Math.log(Math.max(...all));
    const x = (i: number) => L + (i / (dates.length - 1)) * pw;
    const y = (v: number) => T + ((hi - Math.log(v)) / (hi - lo || 1)) * ph;
    const ticks = [0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 12].filter((t) => Math.log(t) >= lo && Math.log(t) <= hi);
    const yearIdx = dates.map((d, i) => (i && d.slice(0, 4) !== dates[i - 1].slice(0, 4) ? i : -1)).filter((i) => i > 0);
    body = (
      <svg role="img" aria-label="Growth of one dollar">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={L} x2={L + pw} y1={y(t)} y2={y(t)} stroke="var(--rule)" />
            <text x={W - 4} y={y(t) + 4} textAnchor="end">${t}</text>
          </g>
        ))}
        {yearIdx.filter((_, j) => W > 600 || j % 2 === 0).map((i) => (
          <text key={i} x={x(i)} y={H - 4} textAnchor="middle">{dates[i].slice(0, 4)}</text>
        ))}
        {series.map(({ k, v }) => (
          <path key={k} fill="none" stroke={COLORS[k]} strokeWidth={k === "base" || k === "spy" ? 2.2 : 1.4}
            strokeDasharray={k === "equal_weight" ? "5 4" : undefined}
            d={v.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p).toFixed(1)}`).join("")} />
        ))}
      </svg>
    );
  }
  return <div className="fig short" ref={ref}>{body}</div>;
}
