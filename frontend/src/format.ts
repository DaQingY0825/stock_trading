export const money = (x: number | null | undefined) =>
  x == null ? "—" : "$" + x.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export const pct = (x: number | null | undefined, digits = 1, sign = true) =>
  x == null ? "—" : `${sign && x > 0 ? "+" : ""}${(x * 100).toFixed(digits)}%`;

export const num = (x: number | null | undefined, digits = 0) => (x == null ? "—" : x.toFixed(digits));

export const bigMoney = (x: number | null | undefined) => {
  if (x == null) return "—";
  if (x >= 1e9) return `$${(x / 1e9).toFixed(1)}B`;
  if (x >= 1e6) return `$${(x / 1e6).toFixed(0)}M`;
  return money(x);
};

export const tone = (x: number | null | undefined) => (x == null ? "" : x >= 0 ? "up" : "dn");

/** Regular US session in New York time, Mon–Fri 9:30–16:00 (holidays not handled). */
export function marketOpen(now = new Date()): boolean {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York", weekday: "short", hour: "numeric", minute: "numeric", hour12: false,
  }).formatToParts(now);
  const get = (t: string) => parts.find((p) => p.type === t)?.value ?? "";
  if (["Sat", "Sun"].includes(get("weekday"))) return false;
  const mins = (Number(get("hour")) % 24) * 60 + Number(get("minute"));
  return mins >= 570 && mins < 960;
}

export const fmtDate = (iso: string) =>
  new Date(iso + "T12:00:00").toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", year: "numeric" });
