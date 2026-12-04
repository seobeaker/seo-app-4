import { useState } from "react";
import { nf } from "../lib/format";
import type { Action, GapRow, Group, KeywordData, Role } from "../types";
import { ROLE_NAME } from "./ReportParts";

const GROUPS: Group[] = ["short", "medium", "long"];
const GROUP_NAME: Record<Group, string> = { short: "Short (1-2 words)", medium: "Medium (3 words)", long: "Long (4+ words)" };
const TAB_NAME: Record<"all" | Group, string> = { all: "All", short: "Short (1-2 words)", medium: "Medium (3 words)", long: "Long (4+ words)" };
const IN_COPY = { yes: "Yes", partly: "Partly", no: "No" } as const;
const IN_COPY_CLS = { yes: "ok", partly: "warn", no: "bad" } as const;
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** Stacked bars: how each page's ranked keywords split into Short / Medium / Long. */
export function LengthMixBars({ kd }: { kd: KeywordData }) {
  const roles: Role[] = ["user", "competitor"];
  return (
    <>
      {roles.map((r) => {
        const m = kd.mix![r];
        return (
          <div className="wrow lmix" key={r}>
            <span className="nm"><span className={`swatch ${r === "user" ? "you" : "comp"}`} />{ROLE_NAME[r]}</span>
            {m.total === 0 ? <div className="strip empty"><span>Ranks for no searches in the top 100</span></div> : (
              <div className={`strip ${r}`} role="img"
                aria-label={GROUPS.map((g) => `${GROUP_NAME[g]}: ${m.groups[g].keywords} keywords`).join(", ")}>
                {GROUPS.map((g, i) => m.groups[g].keywords > 0 &&
                  <span key={g} className={`s${i}`} style={{ width: `${m.groups[g].share}%` }}>{m.groups[g].share >= 10 ? `${m.groups[g].share}%` : ""}</span>)}
              </div>
            )}
            <span className="n">{nf(m.total)}</span>
          </div>
        );
      })}
      <div className="slegend"><span>Darkest = Short (1-2 words)</span><span>Middle = Medium (3 words)</span><span>Lightest = Long (4+ words)</span><span>Number = keywords in the top 100</span></div>
      <div className="tw" style={{ marginTop: 14 }}><table className="narrow">
        <thead><tr><th>Group</th><th className="num you-h">You: keywords</th><th className="num you-h">searches/mo</th><th className="num comp-h">Competitor: keywords</th><th className="num comp-h">searches/mo</th></tr></thead>
        <tbody>{GROUPS.map((g) => (
          <tr key={g}><td>{GROUP_NAME[g]}</td>
            <td className="num">{nf(kd.mix!.user.groups[g].keywords)}</td><td className="num">{nf(kd.mix!.user.groups[g].volume)}</td>
            <td className="num">{nf(kd.mix!.competitor.groups[g].keywords)}</td><td className="num">{nf(kd.mix!.competitor.groups[g].volume)}</td></tr>
        ))}</tbody>
      </table></div>
    </>
  );
}

const PAGE = 50;

/** Tabbed gap table: All / Short / Medium / Long, each with a count, a summary line and advice. */
export function GapTabs({ kd }: { kd: KeywordData }) {
  const [tab, setTab] = useState<"all" | Group>("all");
  const [shown, setShown] = useState(PAGE);
  const tabs = kd.tabs!;
  const rows: GapRow[] = (kd.gaps ?? []).filter((g) => tab === "all" || g.group === tab);
  const sum = tabs[tab];
  return (
    <>
      <div className="sheets" role="tablist">
        {(["all", ...GROUPS] as const).map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? "on" : ""} onClick={() => { setTab(t); setShown(PAGE); }}>
            {TAB_NAME[t]} <span className="ct">{nf(tabs[t].count)}</span>
          </button>
        ))}
      </div>
      <div className="sheetnote">
        {sum.count === 0 ? "No gaps in this group." : <>
          <b>{nf(sum.count)} gap{sum.count === 1 ? "" : "s"}</b> · {nf(sum.volume)} searches a month
          {sum.intent_mix.length > 0 && <> · {sum.intent_mix.map((m) => `${m.share}% ${m.intent}`).join(", ")}</>}
          <br />{sum.advice}
        </>}
      </div>
      {rows.length > 0 && (
        <div className="tw"><table>
          <thead><tr><th>Keyword</th><th>Group</th><th className="num">Searches/mo</th><th className="num">Difficulty</th>
            <th className="num comp-h">Competitor rank</th><th className="num you-h">Your rank</th><th>In your copy?</th><th>Search intent</th></tr></thead>
          <tbody>{rows.slice(0, shown).map((g) => (
            <tr key={g.keyword}>
              <td className="kw">{g.keyword}</td>
              <td>{cap(g.group)}</td>
              <td className="num">{nf(g.search_volume)}</td>
              <td className="num"><Difficulty v={g.difficulty} /></td>
              <td className="num">{g.competitor_rank ?? "–"}</td>
              <td className="num">{g.user_rank ?? <span className="no">Not ranking</span>}</td>
              <td><span className={`tag st-${IN_COPY_CLS[g.in_copy]}`}>{IN_COPY[g.in_copy]}</span></td>
              <td>{g.intent ? <span className={`tag it-${g.intent}`}>{cap(g.intent)}</span> : "–"}</td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
      <div className="tfoot">
        <span>
          Difficulty is DataForSEO's 0 (easy) to 100 (hard) estimate. Search intent is what the searcher wants: informational (learn),
          commercial (compare), transactional (buy) or navigational (a particular site). A gap is a search the competitor's page ranks for
          in the top 100 where yours doesn't rank, or ranks below position {kd.weak_rank ?? 20}.
          {(kd.gap_total ?? 0) > (kd.gaps?.length ?? 0) && ` The report keeps the ${nf(kd.gaps?.length)} biggest of ${nf(kd.gap_total)} gaps.`}
        </span>
        {rows.length > shown && <button className="ghost" onClick={() => setShown(shown + 200)}>Show more ({nf(rows.length - shown)} left)</button>}
      </div>
    </>
  );
}

function Difficulty({ v }: { v: number | null }) {
  if (v == null) return <>–</>;
  const cls = v < 30 ? "ok" : v < 60 ? "warn" : "bad";
  return <span className={`tag st-${cls}`}>{v}</span>;
}

const PRIO_CLS = { High: "bad", Medium: "warn", Low: "ok" } as const;

export function ActionCards({ actions }: { actions: Action[] }) {
  if (actions.length === 0) return <p className="small">Nothing stands out: no rule found a clear next step for this page.</p>;
  return (
    <div className="acts">
      {actions.map((a) => (
        <div className="act" key={a.id}>
          <div className="chktop"><span className={`tag st-${PRIO_CLS[a.priority]}`}>{a.priority}</span>
            {a.volume != null && <span className="small" style={{ margin: 0 }}>{nf(a.volume)} searches/mo{a.difficulty != null ? ` · difficulty ${a.difficulty}` : ""}</span>}</div>
          <h3>{a.title}</h3>
          <p>{a.detail}</p>
          {a.kind === "cluster" && a.keywords.length > 0 && (
            <div className="wchips sm">{a.keywords.slice(0, 8).map((k) => <span key={k} className="wchip">{k}</span>)}
              {a.keywords.length > 8 && <span className="small" style={{ margin: 0 }}>+{a.keywords.length - 8} more</span>}</div>
          )}
        </div>
      ))}
    </div>
  );
}
