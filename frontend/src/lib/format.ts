export const nf = (n: number | null | undefined) => (n == null ? "–" : Math.round(n).toLocaleString("en-AU"));

export const usd = (n: number | null | undefined, digits = 4) => (n == null ? "–" : `$${n.toFixed(digits)}`);

export function fmtTime(iso: string | null | undefined): string {
  if (!iso) return "–";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-AU", { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" });
}

export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return "–";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString("en-AU", { day: "numeric", month: "short", year: "numeric" });
}

/** "https://www.shop.com/a/b?x=1" -> "shop.com/a/b" */
export function shortUrl(url: string): string {
  try {
    const u = new URL(url);
    const path = u.pathname === "/" ? "" : u.pathname.replace(/\/$/, "");
    return u.hostname.replace(/^www\./, "") + path;
  } catch {
    return url;
  }
}

/** Position (0..1) of a value on a gauge whose zones are [min, low, high, max]. Values outside are clamped. */
export function gaugePos(value: number | null, min: number, max: number): number | null {
  if (value == null || Number.isNaN(value)) return null;
  return Math.max(0, Math.min(1, (value - min) / (max - min)));
}

/** Log-scale ticks (1, 10, 100, ...) up to max. */
export function logTicks(max: number): number[] {
  const out = [];
  for (let t = 1; t <= Math.max(1, max); t *= 10) out.push(t);
  return out;
}

export const yesNo = (v: boolean | null | undefined) => (v == null ? "n/a" : v ? "Yes" : "No");

export const methodLabel: Record<string, string> = {
  http: "normal fetch",
  dataforseo: "DataForSEO page fetch",
  paste: "pasted text",
};

export function statusClass(s: string): string {
  if (s === "OK") return "ok";
  if (s === "Phase 2") return "muted";
  if (s.startsWith("Fix") || s === "Off" || s === "Low" || s === "High") return "warn";
  return "bad";
}
