// Cloudflare Pages Function: GET /api/quotes?symbols=AAPL,MSFT,BRK-B
// Holds the Alpaca keys (set as encrypted secrets in the Pages project) so the browser never sees them.
// Responses are cached for 30 seconds at the edge.

const MAX_SYMBOLS = 50;

export async function onRequestGet({ request, env, waitUntil }) {
  const url = new URL(request.url);
  const symbols = (url.searchParams.get("symbols") || "")
    .split(",")
    .map((s) => s.trim().toUpperCase())
    .filter((s) => /^[A-Z.\-]{1,10}$/.test(s))
    .slice(0, MAX_SYMBOLS);
  if (!symbols.length) return json({ live: false, quotes: {}, error: "no symbols" }, 400);
  if (!env.ALPACA_KEY_ID || !env.ALPACA_SECRET) return json({ live: false, quotes: {} });

  const cacheKey = new Request(`${url.origin}/api/quotes?symbols=${[...symbols].sort().join(",")}`);
  const cache = caches.default;
  const hit = await cache.match(cacheKey);
  if (hit) return hit;

  // Alpaca uses '.' for share classes (BRK.B); the site uses Yahoo's '-' (BRK-B)
  const alp = symbols.map((s) => s.replace("-", "."));
  const r = await fetch(`https://data.alpaca.markets/v2/stocks/snapshots?feed=iex&symbols=${alp.join(",")}`, {
    headers: { "APCA-API-KEY-ID": env.ALPACA_KEY_ID, "APCA-API-SECRET-KEY": env.ALPACA_SECRET },
  });
  if (!r.ok) return json({ live: false, quotes: {}, error: `alpaca ${r.status}` }, 502);
  const snaps = await r.json();

  const quotes = {};
  for (const [sym, s] of Object.entries(snaps)) {
    const price = s?.latestTrade?.p ?? s?.minuteBar?.c;
    if (price == null) continue;
    quotes[sym.replace(".", "-")] = { price, prevClose: s?.prevDailyBar?.c ?? null, time: s?.latestTrade?.t ?? null };
  }
  const res = json({ live: true, quotes }, 200, { "Cache-Control": "public, max-age=30" });
  waitUntil(cache.put(cacheKey, res.clone()));
  return res;
}

function json(body, status = 200, headers = {}) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });
}
