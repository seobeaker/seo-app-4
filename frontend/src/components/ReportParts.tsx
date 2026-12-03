import type { ReactNode } from "react";
import { gaugePos, logTicks, nf } from "../lib/format";
import type { PageView, PhraseRow, Role, Score } from "../types";

export const ROLE_NAME: Record<Role, string> = { user: "Your page", competitor: "Competitor" };

export function ScoreTile({ role, score }: { role: Role; score: Score }) {
  return (
    <div className={`card score ${role}`}>
      <span className="k"><span className={`swatch ${role === "user" ? "you" : "comp"}`} />{ROLE_NAME[role]}</span>
      <span className="v">{score.score}</span>
      <span className="s">out of 100 · Grade {score.grade}{score.partial ? " · content-only" : ""}</span>
    </div>
  );
}

type Zone = { from: number; to: number; label: string; tone: "good" | "warn" | "bad" };

/** A horizontal three-zone gauge with a marker for each page. */
export function Gauge({ min, max, zones, marks, fmt }: {
  min: number; max: number; zones: Zone[];
  marks: { role: Role; value: number | null }[]; fmt: (v: number) => string;
}) {
  const W = 600, X0 = 8, X1 = W - 8, BAR_Y = 34, BAR_H = 16;
  const x = (v: number) => X0 + (gaugePos(v, min, max) ?? 0) * (X1 - X0);
  return (
    <svg className="gauge" viewBox={`0 0 ${W} 104`} role="img"
      aria-label={marks.map((m) => `${ROLE_NAME[m.role]}: ${m.value == null ? "not enough text" : fmt(m.value)}`).join(". ")}>
      {zones.map((z, i) => (
        <g key={z.label}>
          <rect x={x(z.from)} y={BAR_Y} width={Math.max(0, x(z.to) - x(z.from))} height={BAR_H}
            className={`zone ${z.tone}`} rx={i === 0 || i === zones.length - 1 ? 8 : 0} />
          <text x={(x(z.from) + x(z.to)) / 2} y={BAR_Y + BAR_H + 22} textAnchor="middle" className="zl">{z.label}</text>
        </g>
      ))}
      {marks.map((m) => {
        if (m.value == null) return null;
        const mx = x(m.value), up = m.role === "user";
        return (
          <g key={m.role} className={`mark ${m.role}`}>
            <line x1={mx} x2={mx} y1={BAR_Y - 6} y2={BAR_Y + BAR_H + 6} />
            <circle cx={mx} cy={up ? BAR_Y - 10 : BAR_Y + BAR_H + 10} r={5} />
            {up && <text x={Math.min(Math.max(mx, 40), W - 40)} y={BAR_Y - 20} textAnchor="middle">{`You · ${fmt(m.value)}`}</text>}
            {!up && <text x={Math.min(Math.max(mx, 60), W - 60)} y={100} textAnchor="middle">{`Competitor · ${fmt(m.value)}`}</text>}
          </g>
        );
      })}
    </svg>
  );
}

/** Log-log chart of word rank against count for both pages. */
export function VocabChart({ user, comp }: { user: PageView; comp: PageView }) {
  const W = 680, H = 320, L = 52, R = 20, T = 16, B = 46;
  const u = user.zipf.chart.points, c = comp.zipf.chart.points;
  const maxRank = Math.max(10, ...u.map((p) => p[0]), ...c.map((p) => p[0]));
  const maxCount = Math.max(10, ...u.map((p) => p[1]), ...c.map((p) => p[1]));
  const lx = (r: number) => L + (Math.log10(r) / Math.log10(maxRank)) * (W - L - R);
  const ly = (n: number) => H - B - (Math.log10(n) / Math.log10(maxCount)) * (H - T - B);
  const path = (pts: [number, number][]) => pts.map((p, i) => `${i ? "L" : "M"}${lx(p[0]).toFixed(1)},${ly(p[1]).toFixed(1)}`).join("");
  const uEnd = u.length ? u[u.length - 1][0] : 0, cEnd = c.length ? c[c.length - 1][0] : 0;
  return (
    <div className="vocab">
      <svg viewBox={`0 0 ${W} ${H}`} role="img"
        aria-label={`Your page uses ${nf(uEnd)} different words, the competitor ${nf(cEnd)}.`}>
        {logTicks(maxRank).map((t) => (
          <g key={`x${t}`}><line className="grid" x1={lx(t)} x2={lx(t)} y1={T} y2={H - B} />
            <text className="tick" x={lx(t)} y={H - B + 18} textAnchor="middle">{nf(t)}</text></g>
        ))}
        {logTicks(maxCount).map((t) => (
          <g key={`y${t}`}><line className="grid" x1={L} x2={W - R} y1={ly(t)} y2={ly(t)} />
            <text className="tick" x={L - 8} y={ly(t) + 4} textAnchor="end">{nf(t)}</text></g>
        ))}
        <text className="axis" x={(L + W - R) / 2} y={H - 6} textAnchor="middle">Word rank (most-used word = 1, log scale)</text>
        <text className="axis" transform={`translate(14 ${(T + H - B) / 2}) rotate(-90)`} textAnchor="middle">Times used (log scale)</text>
        <path className="line comp" d={path(c)} />
        <path className="line user" d={path(u)} />
        {uEnd > 0 && <circle className="end user" cx={lx(uEnd)} cy={ly(u[u.length - 1][1])} r={4} />}
        {cEnd > 0 && <circle className="end comp" cx={lx(cEnd)} cy={ly(c[c.length - 1][1])} r={4} />}
      </svg>
      <div className="legend2">
        <span><i className="ln user" />Your page · {nf(uEnd)} different words</span>
        <span><i className="ln comp" />Competitor · {nf(cEnd)} different words</span>
      </div>
    </div>
  );
}

export function PhraseBars({ title, rows, max, role }: { title: ReactNode; rows: PhraseRow[]; max: number; role: Role }) {
  return (
    <div className="phr">
      <h3>{title}</h3>
      {rows.length === 0 ? <p className="small">No phrase is repeated on this page.</p> : (
        <div className="buckets">
          {rows.map((r) => (
            <div className="brow" key={r.phrase}>
              <span className="lbl">{r.phrase}</span>
              <div className="bar"><i className={role === "user" ? "fill-you" : "fill-comp"} style={{ width: `${(100 * r.count) / Math.max(1, max)}%` }} /></div>
              <span className="n"><b>{r.count}</b></span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function Placeholder({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="card pad placeholder">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h2>{title}</h2><span className="tag b4">Phase 2</span>
      </div>
      <p className="small">{children}</p>
    </section>
  );
}
