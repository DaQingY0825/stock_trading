import { useEffect, useState } from "react";
import BacktestView from "./components/BacktestView";
import DetailPanel from "./components/DetailPanel";
import PicksView from "./components/PicksView";
import { fmtDate, marketOpen } from "./format";
import { LIVE_QUOTES, useJson } from "./hooks";
import type { Picks } from "./types";

type Route = "picks" | "backtest";
const readRoute = (): Route => (location.hash === "#backtest" ? "backtest" : "picks");

export default function App() {
  const { data: picks, error } = useJson<Picks>("data/picks.json");
  const [route, setRoute] = useState<Route>(readRoute);
  const [open, setOpen] = useState<string | null>(null);
  const [isOpen, setIsOpen] = useState(marketOpen());

  useEffect(() => {
    const onHash = () => setRoute(readRoute());
    window.addEventListener("hashchange", onHash);
    const id = setInterval(() => setIsOpen(marketOpen()), 60_000);
    return () => { window.removeEventListener("hashchange", onHash); clearInterval(id); };
  }, []);

  const stock = picks?.stocks.find((s) => s.sym === open) ?? null;

  return (
    <>
      <header className="band">
        <div className="wrap">
          <div className="hd">
            <h1>Momentum Screener</h1>
            <div className="status">
              <span><span className={`dot ${isOpen ? "on" : ""}`} />Market {isOpen ? "open" : "closed"}</span>
              {picks && <span>Labels from the {fmtDate(picks.asOf)} close</span>}
              <span>{isOpen && LIVE_QUOTES ? "Prices refresh every 30s" : "Prices are from the last close"}</span>
            </div>
          </div>
          <nav>
            <a href="#picks" className={route === "picks" ? "on" : ""}>Screener</a>
            <a href="#backtest" className={route === "backtest" ? "on" : ""}>Backtest</a>
          </nav>
          <p className="note">
            S&amp;P 500 stocks ranked by 12-1 momentum, trend, RSI and MACD. Labels describe each stock's setup; a backtest
            found no trading edge in them. Research only, not investment advice.
          </p>
        </div>
      </header>

      {error && <p className="err band">Could not load today's data ({error}). Run the nightly job, then reload.</p>}
      {route === "picks" && picks && <PicksView picks={picks} onOpen={setOpen} />}
      {route === "backtest" && <BacktestView />}

      {stock && picks && <DetailPanel stock={stock} picks={picks} onClose={() => setOpen(null)} />}
    </>
  );
}
