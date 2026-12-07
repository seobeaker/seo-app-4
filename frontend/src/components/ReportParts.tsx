import type { ReactNode } from "react";
import { bankTakeaway, GRADE_WORD, gaugePos, logTicks, nf, statusClass } from "../lib/format";
import type { CheckCard, MetricRow, PageView, PhraseRow, Role, Score } from "../types";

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

const GROUP_NAME = { length: "Length and depth", reading: "How it reads", keyword: "Keyword and basics" } as const;
const GROUP_ASK = { length: "Is there enough on the page?", reading: "Does it read like connected writing?", keyword: "Is the keyword where Google looks?" } as const;

/** "4 behind, 1 quick fix" for a group header; "All on par" when nothing needs work. */
function groupCount(rs: MetricRow[]): string {
  const behind = rs.filter((r) => r.status === "Behind").length, fix = rs.filter((r) => r.status === "Quick fix").length;
  const parts = [behind && `${behind} behind`, fix && `${fix} quick fix${fix > 1 ? "es" : ""}`].filter(Boolean);
  return parts.length ? parts.join(", ") : "Nothing to fix";
}

/** One comparison table in three groups (the verdict's check cards merged in): numbers, one status, what to do. */
export function CompareTable({ rows }: { rows: MetricRow[] }) {
  const groups = (["length", "reading", "keyword"] as const).map((g) => [g, rows.filter((r) => r.group === g)] as const);
  const val = (v: MetricRow["user"]) => (v == null ? "–" : typeof v === "number" ? nf(v) : v);
  return (
    <div className="tw"><table className="cmp">
      <thead><tr><th>What we checked</th><th className="num you-h">You</th><th className="num comp-h">Competitor</th><th>Status</th><th>What to do</th></tr></thead>
      {groups.filter(([, rs]) => rs.length > 0).map(([g, rs], i) => (
        <tbody key={g} className={`g-${g}`}>
          {i > 0 && <tr className="gap" aria-hidden="true"><td colSpan={5} /></tr>}
          <tr className="grp"><th colSpan={5} scope="colgroup">
            <span className="gname">{i + 1}. {GROUP_NAME[g]}</span><span className="gask">{GROUP_ASK[g]}</span>
            <span className="gcount">{groupCount(rs)}</span></th></tr>
          {rs.map((m) => (
            <tr key={m.key}>
              <td className="kw"><span title={m.meaning}>{m.label}</span>
                {m.key === "variety" && <button type="button" className="info" title={m.meaning} aria-label={`What "${m.label}" measures: ${m.meaning}`}>i</button>}</td>
              <td className="num you-v">{val(m.user)}</td>
              <td className="num comp-v">{val(m.competitor)}</td>
              <td><span className={`tag st-${statusClass(m.status)}`}>{m.status}</span></td>
              <td className={`wrap todo${m.do === "Nothing to do." ? " none" : ""}`}>{m.do}</td>
            </tr>
          ))}
        </tbody>
      ))}
    </table></div>
  );
}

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
          {k.scale && <VarietyScale scale={k.scale} />}
          <p className="do"><b>{k.do.lead}</b> {k.do.text}</p>
          {k.rough && <p className="small rough">Short pages and product grids often score low here, so treat this as rough.</p>}
        </div>
      ))}
    </div>
  );
}

/** Small scale for the Word variety card: natural band, a tick at 1 (the target) and a dot for each page. */
function VarietyScale({ scale }: { scale: NonNullable<CheckCard["scale"]> }) {
  const pos = (v: number) => `${100 * (gaugePos(v, scale.min, scale.max) ?? 0)}%`;
  const width = `${100 * ((scale.high - scale.low) / (scale.max - scale.min))}%`;
  return (
    <div className="vscale">
      <div className="vtrack" role="img"
        aria-label={`Natural range ${scale.low} to ${scale.high}. You ${scale.user?.toFixed(2) ?? "not enough text"}, competitor ${scale.competitor?.toFixed(2) ?? "not enough text"}.`}>
        <span className="band" style={{ left: pos(scale.low), width }} />
        <span className="one" style={{ left: pos(1) }} />
        {scale.competitor != null && <span className="dot comp" style={{ left: pos(scale.competitor) }} />}
        {scale.user != null && <span className="dot you" style={{ left: pos(scale.user) }} />}
      </div>
      <div className="vticks"><span>Too scattered</span><span style={{ left: pos(1) }} className="mid">1</span><span>Repeats a lot</span></div>
      <p className="vguide">Closer to 1 = more natural writing. Below {scale.low} reads like a list, above {scale.high} repeats a few words a lot.</p>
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

function Chips({ page, hot, extra = [] }: { page: PageView; hot: Map<string, number>; extra?: { word: string; count: number }[] }) {
  // Top words, plus any over-used word that isn't among them, so none is left out.
  const top = page.bank?.top_words ?? [];
  const seen = new Set(top.map((w) => w.word));
  const words = [...top, ...extra.filter((w) => !seen.has(w.word))];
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
  const anyHot = hot.size > 0;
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
            <Chips page={user} hot={hot} extra={user.overused.method === "other_page" ? user.overused.words : []} />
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
