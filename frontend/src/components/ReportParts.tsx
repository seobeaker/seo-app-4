import type { ReactNode } from "react";
import { bankTakeaway, GRADE_WORD, gaugePos, logTicks, nf } from "../lib/format";
import type { CheckCard, PageView, PhraseRow, Role, Score } from "../types";

export const ROLE_NAME: Record<Role, string> = { user: "Your page", competitor: "Competitor" };

/** Score box on the verdict: number, a plain word ("Needs work", "Good") and a meter. */
export function ScoreBox({ role, score, word }: { role: Role; score: Score; word?: string }) {
  return (
    <div className={`sbox ${role}`}>
      <span className="k"><span className={`swatch ${role === "user" ? "you" : "comp"}`} />{ROLE_NAME[role]}</span>
      <span className="v">{score.score}</span>
      <span className="w">{word ?? GRADE_WORD[score.grade] ?? `Grade ${score.grade}`}</span>
      <div className="meter" role="img" aria-label={`${score.score} out of 100`}><i style={{ width: `${Math.max(0, Math.min(100, score.score))}%` }} /></div>
      <span className="s">out of 100 · Grade {score.grade}</span>
    </div>
  );
}

const PILL: Record<string, string> = { Ahead: "ok", "On par": "warn", Behind: "bad" };

export function CheckCards({ cards }: { cards: CheckCard[] }) {
  return (
    <div className="checks">
      {cards.map((k) => (
        <div className="chk" key={k.key}>
          <div className="chktop"><h3>{k.title}</h3><span className={`tag st-${PILL[k.status] ?? "muted"}`}>{k.status}</span></div>
          <div className="fig2">
            <div className="y"><b>{k.user.value}</b><span>{k.user.caption}</span></div>
            <div className="c"><b>{k.competitor.value}</b><span>{k.competitor.caption}</span></div>
          </div>
          <p className="do"><b>{k.do.lead}</b> {k.do.text}</p>
        </div>
      ))}
    </div>
  );
}

function Strip({ role, bank }: { role: Role; bank: NonNullable<PageView["bank"]> }) {
  const parts = [bank.top_share, bank.next_share, bank.rest_share];
  return (
    <div className="wrow">
      <span className="nm"><span className={`swatch ${role === "user" ? "you" : "comp"}`} />{ROLE_NAME[role]}</span>
      <div className={`strip ${role}`} role="img" aria-label={`Top words ${parts[0]}%, next words ${parts[1]}%, every other word ${parts[2]}%`}>
        {parts.map((p, i) => <span key={i} className={`s${i}`} style={{ width: `${p}%` }}>{p >= 8 ? `${p}%` : ""}</span>)}
      </div>
      <span />
    </div>
  );
}

function Chips({ page, hot }: { page: PageView; hot: Map<string, number> }) {
  const words = page.bank?.top_words ?? [];
  const max = Math.max(1, ...words.map((w) => w.count));
  return (
    <div className="wchips">
      {words.map((w) => {
        const m = hot.get(w.word);
        return <span key={w.word} className={`wchip${m ? " hot" : ""}`} style={{ fontSize: `${14 + Math.round((8 * w.count) / max)}px` }}>
          {w.word}<small>{w.count}{m ? ` · ${m}x` : ""}</small></span>;
      })}
    </div>
  );
}

/** "Word bank": replaces the log-log chart for everyday readers. The chart itself moves under Show the maths. */
export function WordBank({ user, comp, topN, nextN }: { user: PageView; comp: PageView; topN: number; nextN: number }) {
  const uu = user.metrics.unique_words, cu = comp.metrics.unique_words;
  const max = Math.max(1, uu, cu), diff = uu - cu;
  const hot = new Map(user.overused.method === "other_page" ? user.overused.words.map((w) => [w.word, w.multiple]) : []);
  const anyHot = (user.bank?.top_words ?? []).some((w) => hot.has(w.word));
  const theirs = comp.overused.method === "other_page" ? comp.overused.words.slice(0, 3).map((w) => `"${w.word}"`) : [];
  return (
    <>
      <div className="bank">
        <div>
          <h3>Different words used</h3>
          {(["user", "competitor"] as Role[]).map((r) => {
            const n = r === "user" ? uu : cu;
            return <div className="wrow" key={r}>
              <span className="nm"><span className={`swatch ${r === "user" ? "you" : "comp"}`} />{ROLE_NAME[r]}</span>
              <div className="track"><i className={r === "user" ? "fill-you" : "fill-comp"} style={{ width: `${(100 * n) / max}%` }} /></div>
              <span className="n">{nf(n)}</span>
            </div>;
          })}
          <p className="small">{diff === 0 ? "Both pages use the same number of different words."
            : `${diff > 0 ? "Your page" : "The competitor"} uses ${nf(Math.abs(diff))} more different words.`}</p>
        </div>
        <div>
          <h3>How much of the page its top words take up</h3>
          {user.bank && comp.bank ? <>
            <Strip role="user" bank={user.bank} />
            <Strip role="competitor" bank={comp.bank} />
            <div className="slegend"><span>Darkest = top {topN} words</span><span>Middle = next {nextN} words</span><span>Lightest = every other word</span></div>
          </> : <p className="small">Run this audit again to see this part. It was saved before the Word bank was added.</p>}
        </div>
      </div>
      {user.bank && comp.bank && (
        <p className="take"><b>In short:</b> {bankTakeaway({ unique: uu, top: user.bank.top_share }, { unique: cu, top: comp.bank.top_share }, topN)}</p>
      )}
      {user.bank && comp.bank && (
        <div className="grid2 eq" style={{ marginTop: 20 }}>
          <div>
            <h3 className="hrow"><span className="swatch you" />Words your page repeats most</h3>
            <Chips page={user} hot={hot} />
            <p className="small">{anyHot ? "Outlined words are used far more than on the competitor (3x = three times as often, as a share of all words)."
              : "None of these is used far more than on the competitor."} Common words like "the" and "and" are left out.</p>
          </div>
          <div>
            <h3 className="hrow"><span className="swatch comp" />Words the competitor repeats most</h3>
            <Chips page={comp} hot={new Map()} />
            {theirs.length > 0 && <p className="small">The competitor leans more on {theirs.join(", ")}, which your page uses much less.</p>}
          </div>
        </div>
      )}
    </>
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
