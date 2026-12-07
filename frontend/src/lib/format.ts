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

/** Colour for a status pill. Plain words (Ahead / On par / Behind ...) plus the older ones in saved reports. */
export function statusClass(s: string): string {
  if (s === "Ahead" || s === "Good" || s === "OK") return "ok";
  if (s === "Phase 2" || s === "Not available" || s === "On par") return "muted";
  if (s === "Quick fix" || s === "Too rare" || s.startsWith("Add to") || s.startsWith("Fix") || s === "Off" || s === "Low" || s === "High") return "warn";
  return "bad";
}

/** Word next to a score. Older saved reports have no score words, so it falls back to the grade. */
export const GRADE_WORD: Record<string, string> = { A: "Strong", B: "Good", C: "Fair", D: "Needs work" };

/** One-line takeaway under the Word bank: vocabulary size, then how much the top words take up. */
export function bankTakeaway(u: { unique: number; top: number }, c: { unique: number; top: number }, topN: number): string {
  const bigger = u.unique >= c.unique * 1.1, smaller = u.unique <= c.unique * 0.9;
  const vocab = bigger ? "a bigger vocabulary than the competitor" : smaller ? "a smaller vocabulary than the competitor" : "about the same vocabulary as the competitor";
  const diff = u.top - c.top;
  const leansMore = diff >= 5, leansLess = diff <= -5;
  // "but" when the two halves point different ways (good news then bad, or bad then good).
  const good1 = !smaller, good2 = !leansMore;
  const join = (bigger || smaller) && (leansMore || leansLess) && good1 !== good2 ? "but" : "and";
  const rep = leansMore ? "it leans harder on a handful of words" : leansLess ? "it spreads its words more evenly" : "it leans on its top words about as much";
  return `Your page has ${vocab}, ${join} ${rep}. ${u.top}% of everything it says is just ${topN} words, against ${c.top}% on the page that ranks.`;
}
