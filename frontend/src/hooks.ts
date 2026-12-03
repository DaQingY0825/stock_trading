import { useEffect, useState } from "react";
import { marketOpen } from "./format";
import type { Quote } from "./types";

export function useJson<T>(url: string | null): { data: T | null; error: string | null } {
  const [state, setState] = useState<{ data: T | null; error: string | null }>({ data: null, error: null });
  useEffect(() => {
    if (!url) return;
    let alive = true;
    setState({ data: null, error: null });
    fetch(url)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`${r.status} ${r.statusText}`))))
      .then((d) => alive && setState({ data: d as T, error: null }))
      .catch((e) => alive && setState({ data: null, error: String(e.message ?? e) }));
    return () => { alive = false; };
  }, [url]);
  return state;
}

/** Element size, kept current with a ResizeObserver. Use the first value as a callback ref. */
export function useSize<E extends Element>() {
  const [el, setEl] = useState<E | null>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  useEffect(() => {
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setSize({ w: e.contentRect.width, h: e.contentRect.height }));
    ro.observe(el);
    return () => ro.disconnect();
  }, [el]);
  return [setEl, size] as const;
}

/**
 * Live prices from /api/quotes (Cloudflare Pages Function) every 30s during market hours.
 * Returns {} when the function is missing (local dev) or has no API keys.
 */
export function useQuotes(symbols: string[]): { quotes: Record<string, Quote>; live: boolean } {
  const [quotes, setQuotes] = useState<Record<string, Quote>>({});
  const [live, setLive] = useState(false);
  const key = [...new Set(symbols)].sort().join(",");
  useEffect(() => {
    if (!key) return;
    let alive = true;
    const load = async () => {
      if (!marketOpen()) { setLive(false); return; }
      try {
        const r = await fetch(`api/quotes?symbols=${encodeURIComponent(key)}`);
        if (!r.ok) throw new Error(String(r.status));
        const j = await r.json();
        if (alive && j.live) { setQuotes((q) => ({ ...q, ...j.quotes })); setLive(true); }
      } catch {
        if (alive) setLive(false);
      }
    };
    load();
    const id = setInterval(load, 30_000);
    return () => { alive = false; clearInterval(id); };
  }, [key]);
  return { quotes, live };
}
