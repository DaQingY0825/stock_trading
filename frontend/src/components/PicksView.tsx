import { useMemo, useState } from "react";
import { bigMoney, money, num, pct, tone } from "../format";
import { useQuotes } from "../hooks";
import type { Picks, Quote, SignalKey, Stock } from "../types";

type SortKey = "signal" | "sym" | "close" | "chg" | "mom" | "pct" | "vsSma200" | "rsi" | "macdHist" | "stop" | "dollarVol";
const PAGE = 60;

export const macdText = (s: Stock) =>
  s.macdHist == null ? "—" : s.macdUp ? (s.macdHist > 0 ? "Rising" : "Turning up") : s.macdHist > 0 ? "Fading" : "Falling";

export function livePrice(s: Stock, q?: Quote) {
  if (!q) return { price: s.close, chg: s.chg, live: false };
  return { price: q.price, chg: q.prevClose ? q.price / q.prevClose - 1 : s.chg, live: true };
}

export function Badge({ k, labels }: { k: SignalKey; labels: Picks["labels"] }) {
  return <span className={`badge b-${k}`}>{labels[k]}</span>;
}

export default function PicksView({ picks, onOpen }: { picks: Picks; onOpen: (sym: string) => void }) {
  const [sector, setSector] = useState("All");
  const [sig, setSig] = useState<SignalKey | "all">("all");
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: "signal", desc: false });
  const [limit, setLimit] = useState(PAGE);
  const rank = (k: SignalKey) => picks.order.indexOf(k);

  const inSector = useMemo(
    () => picks.stocks.filter((s) => sector === "All" || s.sector === sector),
    [picks, sector],
  );
  const bySignal = (a: Stock, b: Stock) => rank(a.signal) - rank(b.signal) || (b.pct ?? -1) - (a.pct ?? -1);

  const top = useMemo(
    () => inSector.filter((s) => s.signal !== "avoid" && s.signal !== "neutral").sort(bySignal).slice(0, 3),
    [inSector],
  );

  const rows = useMemo(() => {
    const qq = q.trim().toUpperCase();
    const r = inSector.filter(
      (s) => (sig === "all" || s.signal === sig) && (!qq || s.sym.includes(qq) || s.name.toUpperCase().includes(qq)),
    );
    const { key, desc } = sort;
    if (key === "signal") r.sort(bySignal);
    else if (key === "sym") r.sort((a, b) => a.sym.localeCompare(b.sym));
    else r.sort((a, b) => ((a[key] as number | null) ?? -Infinity) - ((b[key] as number | null) ?? -Infinity));
    if (desc) r.reverse();
    return r;
  }, [inSector, sig, q, sort]);

  const shown = rows.slice(0, limit);
  const { quotes, live } = useQuotes([...top, ...shown.slice(0, 30)].map((s) => s.sym));

  const all = picks.stocks;
  const allMedian = median(all.map((s) => s.pct).filter((x): x is number => x != null));
  const counts = (list: Stock[]) =>
    Object.fromEntries(picks.order.map((k) => [k, list.filter((s) => s.signal === k).length])) as Record<SignalKey, number>;
  const sigCounts = counts(inSector);

  const head = (key: SortKey, label: string, cls = "") => (
    <th className={`${cls} ${sort.key === key ? "sorted" : ""}`}>
      <button onClick={() => setSort((s) => ({ key, desc: s.key === key ? !s.desc : key !== "signal" && key !== "sym" }))}>
        {label}{sort.key === key ? (sort.desc ? " ↓" : " ↑") : ""}
      </button>
    </th>
  );

  return (
    <main>
      <section className="band">
        <div className="wrap top">
          <div>
            <h2>Sector momentum</h2>
            <p className="sub">Median 12-1 momentum percentile of each sector's stocks, and how many are in an uptrend. Click to filter.</p>
            <div className="sec">
              <button className={sector === "All" ? "on" : ""} onClick={() => { setSector("All"); setLimit(PAGE); }}>
                <span>All sectors</span>
                <span className="trk"><i style={{ width: `${allMedian}%` }} /></span>
                <span className="num">{num(allMedian)}</span>
                <span className="cnt">{Math.round(100 * all.filter((s) => s.trendOk).length / all.length)}% up</span>
              </button>
              {picks.sectors.map((x) => (
                <button key={x.name} className={sector === x.name ? "on" : ""} onClick={() => { setSector(x.name); setLimit(PAGE); }}>
                  <span>{x.name}</span>
                  <span className="trk"><i style={{ width: `${x.medianPct ?? 0}%` }} /></span>
                  <span className="num">{num(x.medianPct)}</span>
                  <span className="cnt">{Math.round(100 * (x.pctTrendOk ?? 0))}% up</span>
                </button>
              ))}
            </div>
          </div>
          <div>
            <h2>{sector === "All" ? "Top setups, all sectors" : `Top setups in ${sector}`}</h2>
            <p className="sub">Best label first, then highest momentum percentile.</p>
            <div className="cards">
              {top.length === 0 && <div className="empty">No stock in this sector passes the trend and momentum filters today.</div>}
              {top.map((s) => {
                const p = livePrice(s, quotes[s.sym]);
                return (
                  <button className="card" key={s.sym} onClick={() => onOpen(s.sym)}>
                    <div style={{ display: "flex", justifyContent: "space-between", gap: 8, alignItems: "start", width: "100%" }}>
                      <span className="tk">{s.sym}</span>
                      <Badge k={s.signal} labels={picks.labels} />
                    </div>
                    <div className="nm">{s.name} · {s.industry}</div>
                    <div className="kv" style={{ width: "100%" }}>
                      <span>Price</span><span>{money(p.price)}{p.live && <span className="live">LIVE</span>}</span>
                      <span>12-1 return</span><span className={tone(s.mom)}>{pct(s.mom, 0)}</span>
                      <span>Momentum pct</span><span>{num(s.pct)}</span>
                      <span>RSI 14</span><span>{num(s.rsi)}</span>
                      <span>MACD</span><span>{macdText(s)}</span>
                    </div>
                    <div className="why">{pct(s.vsSma200, 0)} vs. SMA200 · {picks.stopMultiple}×ATR stop {money(s.stop)}</div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </section>

      <section className="band" style={{ paddingTop: 0 }}>
        <div className="wrap">
          <div className="bar">
            <select aria-label="Sector" value={sector} onChange={(e) => { setSector(e.target.value); setLimit(PAGE); }}>
              <option value="All">All sectors</option>
              {picks.sectors.map((x) => <option key={x.name} value={x.name}>{x.name}</option>)}
            </select>
            <input className="search" type="search" placeholder="Search ticker or name" aria-label="Search" value={q}
              onChange={(e) => { setQ(e.target.value); setLimit(PAGE); }} />
            <span className="note" style={{ margin: 0 }}>{live ? "Live prices on" : ""}</span>
          </div>
          <div className="chips" style={{ marginBottom: 12 }}>
            <button className={`chip ${sig === "all" ? "on" : ""}`} onClick={() => setSig("all")}>All<small>{inSector.length}</small></button>
            {picks.order.map((k) => (
              <button key={k} className={`chip ${sig === k ? "on" : ""}`} onClick={() => setSig(k)}>
                {picks.labels[k]}<small>{sigCounts[k]}</small>
              </button>
            ))}
          </div>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {head("sym", "Ticker", "l")}{head("signal", "Label", "l")}{head("close", "Price")}{head("chg", "Day")}
                  {head("mom", "12-1 ret")}{head("pct", "Mom pct")}{head("vsSma200", "vs SMA200")}{head("rsi", "RSI 14")}
                  {head("macdHist", "MACD", "l")}{head("stop", `${picks.stopMultiple}×ATR stop`)}{head("dollarVol", "$ vol 20d")}
                </tr>
              </thead>
              <tbody>
                {shown.length === 0 && <tr><td colSpan={11} className="empty">No matches. Try another sector or label.</td></tr>}
                {shown.map((s) => {
                  const p = livePrice(s, quotes[s.sym]);
                  return (
                    <tr key={s.sym} tabIndex={0} onClick={() => onOpen(s.sym)} onKeyDown={(e) => e.key === "Enter" && onOpen(s.sym)}>
                      <td className="l"><b>{s.sym}</b> <span className="nm">{sector === "All" ? s.sector : s.industry}</span></td>
                      <td className="l"><Badge k={s.signal} labels={picks.labels} /></td>
                      <td>{money(p.price)}{p.live && <span className="live">●</span>}</td>
                      <td className={tone(p.chg)}>{pct(p.chg)}</td>
                      <td className={tone(s.mom)}>{pct(s.mom, 0)}</td>
                      <td>{num(s.pct)}</td>
                      <td className={tone(s.vsSma200)}>{pct(s.vsSma200, 0)}</td>
                      <td>{num(s.rsi)}</td>
                      <td className="l">{macdText(s)}</td>
                      <td>{money(s.stop)}</td>
                      <td>{bigMoney(s.dollarVol)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {rows.length > shown.length && (
            <button className="chip more" onClick={() => setLimit((l) => l + 200)}>Show more ({rows.length - shown.length} left)</button>
          )}
        </div>
      </section>
    </main>
  );
}

function median(a: number[]) {
  if (!a.length) return 0;
  const b = [...a].sort((x, y) => x - y), m = b.length >> 1;
  return b.length % 2 ? b[m] : (b[m - 1] + b[m]) / 2;
}
