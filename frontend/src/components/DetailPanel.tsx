import { useEffect, useRef, useState } from "react";
import { bigMoney, money, num, pct, tone } from "../format";
import { useJson, useQuotes } from "../hooks";
import type { ChartData, Picks, Stock } from "../types";
import { Badge, livePrice, macdText } from "./PicksView";
import PriceChart from "./PriceChart";

const RANGES = [["3M", 63], ["6M", 126], ["1Y", 252]] as const;

export default function DetailPanel({ stock: s, picks, onClose }: { stock: Stock; picks: Picks; onClose: () => void }) {
  const { data, error } = useJson<ChartData>(`data/stocks/${encodeURIComponent(s.sym)}.json`);
  const { quotes } = useQuotes([s.sym]);
  const [bars, setBars] = useState(126);
  const close = useRef<HTMLButtonElement>(null);
  const r = picks.rules;
  const p = livePrice(s, quotes[s.sym]);

  useEffect(() => {
    close.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const checks: [boolean, string, string][] = [
    [s.trendOk, "Trend: close above SMA200 and SMA50 above SMA200", pct(s.vsSma200, 0) + " vs SMA200"],
    [(s.pct ?? 0) >= r.momentum_pct_min, `Momentum: 12-1 return in the top ${100 - r.momentum_pct_min}%`, s.pct == null ? "no 12-month history" : `${num(s.pct)}th pct`],
    [s.rsi != null && s.rsi >= r.rsi_pullback_low && s.rsi <= r.rsi_pullback_high, `RSI 14 in the pullback zone (${r.rsi_pullback_low}–${r.rsi_pullback_high})`, num(s.rsi)],
    [s.macdUp, "MACD histogram rising or a recent bullish cross", macdText(s)],
    [s.eligible, "Liquid: price over $5 and over $20M traded a day", bigMoney(s.dollarVol)],
  ];

  return (
    <>
      <div className="shade" onClick={onClose} />
      <aside className="dp" aria-label={`${s.sym} detail`}>
        <div className="dh">
          <div>
            <div className="tk">{s.sym}</div>
            <div className="nm">{s.name} · {s.sector} · {s.industry}</div>
            <div style={{ marginTop: 8, display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
              <b style={{ fontSize: 22 }}>{money(p.price)}</b>
              <span className={tone(p.chg)}>{pct(p.chg)}</span>
              {p.live && <span className="live">LIVE</span>}
              <Badge k={s.signal} labels={picks.labels} />
            </div>
          </div>
          <button className="x" ref={close} onClick={onClose} aria-label="Close">×</button>
        </div>

        <div style={{ marginTop: 16, display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
          <h2 style={{ margin: 0 }}>Chart</h2>
          <div className="seg" role="group" aria-label="Range">
            {RANGES.map(([l, b]) => <button key={l} className={bars === b ? "on" : ""} onClick={() => setBars(b)}>{l}</button>)}
          </div>
        </div>
        {error && <p className="err">Chart data missing ({error}).</p>}
        {data ? <PriceChart data={data} bars={bars} /> : !error && <div className="fig" />}

        <h2 style={{ marginTop: 16 }}>Why it has this label</h2>
        <ul className="ck">
          {checks.map(([ok, text, val]) => (
            <li key={text}><span className={ok ? "ok" : "no"}>{ok ? "✓" : "✗"}</span><span>{text}</span><span className="num">{val}</span></li>
          ))}
        </ul>

        <div className="grid2">
          <div>12-1 return<b className={tone(s.mom)}>{pct(s.mom, 0)}</b></div>
          <div>ATR 14<b>{money(s.atr)}</b></div>
          <div>{picks.stopMultiple}×ATR stop level<b>{money(s.stop)}</b></div>
          <div>Last close<b>{money(s.close)}</b></div>
        </div>
        <p className="note" style={{ marginTop: 16 }}>
          The stop level is price minus {picks.stopMultiple}×ATR, a reference for how far a normal swing goes. Labels come from
          the last close; live prices don't change them. Research only, not investment advice.
        </p>
      </aside>
    </>
  );
}
