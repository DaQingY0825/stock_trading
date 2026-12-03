import { useSize } from "../hooks";
import type { ChartData } from "../types";

type Col = (number | null)[];

/** Price + SMA50/200, RSI and MACD panes, drawn at real pixel size. */
export default function PriceChart({ data, bars }: { data: ChartData; bars: number }) {
  const [ref, { w: W, h: H }] = useSize<HTMLDivElement>();
  const n = Math.min(bars, data.d.length);
  const o = data.d.length - n;
  const win = (a: Col) => a.slice(o);

  let body = null;
  if (W > 0 && H > 0 && n > 1) {
    const L = 4, R = W < 520 ? 46 : 58, pw = W - L - R, B = 20;
    const P = { t: 18, h: (H - B) * 0.56 }, Q = { t: (H - B) * 0.62, h: (H - B) * 0.15 }, M = { t: (H - B) * 0.82, h: (H - B) * 0.18 };
    const x = (i: number) => L + (i / (n - 1)) * pw;
    const pv = [...win(data.c), ...win(data.sma50), ...win(data.sma200), ...win(data.h), ...win(data.l)].filter((v): v is number => v != null);
    const lo = Math.min(...pv), hi = Math.max(...pv);
    const yP = (v: number) => P.t + ((hi - v) / (hi - lo || 1)) * P.h;
    const yQ = (v: number) => Q.t + ((100 - v) / 100) * Q.h;
    const hv = win(data.hist), mv = [...hv, ...win(data.macd), ...win(data.signal)].filter((v): v is number => v != null);
    const hm = Math.max(...mv.map(Math.abs), 1e-9);
    const yM = (v: number) => M.t + M.h / 2 - (v / hm) * (M.h / 2);
    const path = (a: Col, fy: (v: number) => number) =>
      a.map((v, i) => (v == null ? "" : `${i && a[i - 1] != null ? "L" : "M"}${x(i).toFixed(1)},${fy(v).toFixed(1)}`)).join("");
    const ticks = [lo, (lo + hi) / 2, hi];
    const bw = Math.max(1, pw / n - 1);
    const dates = win(data.d as unknown as Col) as unknown as string[];
    const months: { i: number; label: string }[] = [];
    dates.forEach((d, i) => {
      if (i && d.slice(5, 7) !== dates[i - 1].slice(5, 7)) {
        const m = Number(d.slice(5, 7));
        if (n <= 140 || m % 2 === 1) months.push({ i, label: m === 1 ? d.slice(0, 4) : new Date(d + "T12:00:00").toLocaleString("en-US", { month: "short" }) });
      }
    });
    body = (
      <svg role="img" aria-label="Price, RSI and MACD chart">
        {ticks.map((v, k) => (
          <g key={k}>
            <line x1={L} x2={L + pw} y1={yP(v)} y2={yP(v)} stroke="var(--rule)" />
            <text x={W - 4} y={yP(v) + 4} textAnchor="end">{v >= 1000 ? v.toFixed(0) : v.toFixed(v < 20 ? 2 : 0)}</text>
          </g>
        ))}
        {months.map((m) => (
          <g key={m.i}>
            <line x1={x(m.i)} x2={x(m.i)} y1={P.t} y2={H - B} stroke="var(--rule)" strokeDasharray="2 4" />
            <text x={x(m.i)} y={H - 4} textAnchor="middle">{m.label}</text>
          </g>
        ))}
        <path d={path(win(data.sma200), yP)} fill="none" stroke="var(--ext)" strokeWidth={1.5} />
        <path d={path(win(data.sma50), yP)} fill="none" stroke="var(--watch)" strokeWidth={1.5} />
        <path d={path(win(data.c), yP)} fill="none" stroke="var(--acc)" strokeWidth={2} />
        <text x={L + 4} y={12} style={{ fill: "var(--acc)" }}>Price</text>
        <text x={L + 46} y={12} style={{ fill: "var(--watch)" }}>SMA50</text>
        <text x={L + 100} y={12} style={{ fill: "var(--ext)" }}>SMA200</text>

        <rect x={L} y={yQ(70)} width={pw} height={yQ(30) - yQ(70)} fill="var(--panel)" />
        {[30, 70].map((v) => (
          <g key={v}>
            <line x1={L} x2={L + pw} y1={yQ(v)} y2={yQ(v)} stroke="var(--rule)" />
            <text x={W - 4} y={yQ(v) + 4} textAnchor="end">{v}</text>
          </g>
        ))}
        <path d={path(win(data.rsi), yQ)} fill="none" stroke="var(--ink)" strokeWidth={1.5} />
        <text x={L + 4} y={Q.t + 12}>RSI 14</text>

        {hv.map((v, i) =>
          v == null ? null : (
            <rect key={i} x={x(i) - bw / 2} y={Math.min(yM(v), yM(0))} width={bw} height={Math.max(0.5, Math.abs(yM(v) - yM(0)))}
              fill={v >= 0 ? "var(--buy)" : "var(--avoid)"} opacity={0.6} />
          ),
        )}
        <path d={path(win(data.macd), yM)} fill="none" stroke="var(--acc)" strokeWidth={1.2} />
        <path d={path(win(data.signal), yM)} fill="none" stroke="var(--ext)" strokeWidth={1.2} />
        <line x1={L} x2={L + pw} y1={yM(0)} y2={yM(0)} stroke="var(--rule)" />
        <text x={L + 4} y={M.t + 12}>MACD 12, 26, 9</text>
      </svg>
    );
  }
  return <div className="fig" ref={ref}>{body}</div>;
}
