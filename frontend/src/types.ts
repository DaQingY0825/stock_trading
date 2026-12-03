export type SignalKey = "buy" | "watch" | "strong" | "ext" | "neutral" | "avoid";

export interface Stock {
  sym: string;
  name: string;
  sector: string;
  industry: string;
  close: number;
  chg: number | null;
  mom: number | null;
  pct: number | null;
  vsSma200: number | null;
  trendOk: boolean;
  rsi: number | null;
  macdHist: number | null;
  macdUp: boolean;
  atr: number | null;
  stop: number | null;
  dollarVol: number | null;
  eligible: boolean;
  signal: SignalKey;
}

export interface Sector {
  name: string;
  count: number;
  medianPct: number | null;
  medianMom: number | null;
  pctTrendOk: number | null;
  signals: Record<SignalKey, number>;
}

export interface Rules {
  momentum_pct_min: number;
  avoid_momentum_pct_below: number;
  rsi_pullback_low: number;
  rsi_pullback_high: number;
  rsi_extended: number;
}

export interface Picks {
  asOf: string;
  generated: string;
  labels: Record<SignalKey, string>;
  order: SignalKey[];
  rules: Rules;
  stopMultiple: number;
  sectors: Sector[];
  stocks: Stock[];
}

type Col = (number | null)[];
export interface ChartData {
  d: string[];
  o: Col; h: Col; l: Col; c: Col;
  sma50: Col; sma200: Col; rsi: Col;
  macd: Col; signal: Col; hist: Col;
}

export interface PeriodStats {
  start: string; end: string; total_return: number; cagr: number; volatility: number;
  sharpe: number; sortino: number; max_drawdown: number; calmar: number;
  trades?: number; win_rate?: number; avg_win?: number; avg_loss?: number;
  profit_factor?: number; avg_days_held?: number;
}

export interface Backtest {
  generated: string;
  survivorship_corrected: boolean;
  price_coverage: number | null;
  config: Record<string, string>;
  names: Record<string, string>;
  stats: Record<string, Record<"full" | "before_split" | "after_split", PeriodStats>>;
  yearly: Record<string, Record<string, number>>;
  curves: { dates: string[] } & Record<string, number[] | string[]>;
}

export interface Quote { price: number; prevClose: number | null; time: string }
