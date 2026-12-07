import { useState } from "react";
import { nf } from "../lib/format";
import type { Action, Coverage, GapRow, Group, KeywordData, Role, Topic } from "../types";
import { ROLE_NAME } from "./ReportParts";

const GROUPS: Group[] = ["short", "medium", "long"];
const GROUP_NAME: Record<Group, string> = { short: "Short (1-2 words)", medium: "Medium (3 words)", long: "Long (4+ words)" };
const TAB_NAME: Record<"all" | Group, string> = { all: "All", short: "Short (1-2 words)", medium: "Medium (3 words)", long: "Long (4+ words)" };
const IN_COPY = { yes: "Yes", partly: "Partly", no: "No" } as const;
const IN_COPY_CLS = { yes: "ok", partly: "warn", no: "bad" } as const;
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const COVERAGE: Record<Coverage, string> = { covered: "Covered", thin: "Thin", missing: "Missing" };
const COVERAGE_CLS: Record<Coverage, string> = { covered: "ok", thin: "warn", missing: "bad" };
const sim = (v: number | undefined) => (v == null ? "–" : v.toFixed(2));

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
  const meaning = !!kd.semantic?.available;
  const all: GapRow[] = (kd.gaps ?? []).filter((g) => tab === "all" || g.group === tab);
  // Near-duplicates (meaning matching) are folded under the bigger keyword.
  const variants = new Map<string, string[]>();
  for (const g of kd.gaps ?? []) if (g.variant_of) variants.set(g.variant_of, [...(variants.get(g.variant_of) ?? []), g.keyword]);
  const rows = meaning ? all.filter((g) => !g.variant_of || !(kd.gaps ?? []).some((h) => h.keyword === g.variant_of && (tab === "all" || h.group === tab))) : all;
  const folded = all.length - rows.length;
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
          {folded > 0 && <> · {nf(folded)} near-duplicate{folded === 1 ? "" : "s"} folded into the row above them</>}
          <br />{sum.advice}
        </>}
      </div>
      {rows.length > 0 && (
        <div className="tw"><table className="gaps">
          <thead><tr><th>Keyword</th><th className="num">Searches/mo</th><th className="num">Difficulty</th>
            <th className="num" title="Competitor's rank / your rank (– = not ranking in the top 100)"><span className="comp-t">Rank: competitor</span> / <span className="you-t">you</span></th>
            <th>In your copy?</th>
            {meaning && <th className="num" title="Similarity of the keyword with the closest section of each page (0 to 1)">Match: you / them</th>}
            <th>Intent</th></tr></thead>
          <tbody>{rows.slice(0, shown).map((g) => (
            <tr key={g.keyword}>
              <td className="kw">{g.keyword}
                {(tab === "all" || variants.has(g.keyword)) && <div className="variants" title={variants.get(g.keyword)?.join(", ")}>
                  {tab === "all" && cap(g.group)}{tab === "all" && variants.has(g.keyword) && " · "}
                  {variants.has(g.keyword) && `+ ${variants.get(g.keyword)!.join(", ")}`}</div>}
                {meaning && g.evidence && (
                  <div className="evidence" title={`${g.evidence.heading ? g.evidence.heading + ": " : ""}${g.evidence.text}`}>
                    <span className="lbl">Closest on your page:</span> {g.evidence.heading && <b>{g.evidence.heading}</b>} {g.evidence.text}
                  </div>)}</td>
              <td className="num">{nf(g.search_volume)}</td>
              <td className="num"><Difficulty v={g.difficulty} /></td>
              <td className="num">{g.competitor_rank ?? "–"} / {g.user_rank ?? <span className="no" title="Not ranking in the top 100">–</span>}</td>
              <td>{meaning && g.coverage
                ? <span className={`tag st-${COVERAGE_CLS[g.coverage]}`} title={g.exact ? "The exact phrase is on your page" : undefined}>{COVERAGE[g.coverage]}</span>
                : <span className={`tag st-${IN_COPY_CLS[g.in_copy]}`}>{IN_COPY[g.in_copy]}</span>}</td>
              {meaning && <td className="num mono">{sim(g.sim_user)} / {sim(g.sim_comp)}</td>}
              <td>{g.intent ? <span className={`tag it-${g.intent}`}>{cap(g.intent)}</span> : "–"}</td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
      <div className="tfoot">
        <span>
          Difficulty is DataForSEO's 0 (easy) to 100 (hard) estimate. Search intent is what the searcher wants: informational (learn),
          commercial (compare), transactional (buy) or navigational (a particular site). A gap is a search the competitor's page ranks for
          in the top 100 where yours doesn't rank, or ranks below position {kd.weak_rank ?? 20}. Rank – = not in the top 100.
          {meaning && <> In your copy? compares meaning, not just words: Covered = your closest section matches about as well as the
            competitor's (or the exact phrase is there), Thin = theirs matches clearly better, Missing = nothing on your page comes close.
            {kd.semantic?.provisional && " The cut-offs are provisional until they are calibrated on hand-labelled rows."}</>}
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

/** Topic clusters (meaning matching): each topic with both pages' coverage, a gap score and its action. */
export function TopicClusters({ kd, actions }: { kd: KeywordData; actions: Action[] }) {
  const topics = kd.semantic?.clusters ?? [];
  const groups = topics.filter((t) => !t.single);
  const singles = topics.filter((t) => t.single);
  const byTopic = new Map(actions.filter((a) => a.topic != null).map((a) => [a.topic!, a]));
  if (topics.length === 0) return <p className="small">No gap keywords to group.</p>;
  return (
    <div className="topics">
      {groups.map((t) => <TopicCard key={t.id} t={t} action={byTopic.get(t.id)} />)}
      {singles.length > 0 && (
        <div className="topic loose">
          <h3>Not grouped ({nf(singles.length)})</h3>
          <p className="small" style={{ margin: 0 }}>These match no topic closely enough, so they are not forced into one.</p>
          <div className="wchips sm">{singles.map((t) => (
            <span key={t.id} className="wchip" title={`Coverage ${t.user_coverage} vs ${t.competitor_coverage} · gap score ${t.gap_score}`}>
              {t.label}<small>{nf(t.volume)}</small></span>))}</div>
        </div>
      )}
    </div>
  );
}

function TopicCard({ t, action }: { t: Topic; action?: Action }) {
  const d = t.difficulty;
  const tone = t.gap_score >= 50 ? "hi" : t.gap_score >= 20 ? "mid" : "lo";
  return (
    <div className="topic">
      <div className="ttop">
        <div><h3>{cap(t.label)}</h3>
          <div className="small" style={{ margin: 0 }}>{nf(t.keywords.length)} keyword{t.keywords.length === 1 ? "" : "s"} · {nf(t.volume)} searches/mo
            {d ? ` · difficulty ${d[0] === d[1] ? d[0] : `${d[0]} to ${d[1]}`}` : ""}</div></div>
        <div className={`gapscore ${tone}`} title="Gap score: the competitor's coverage lead, weighted by searches and relevance to your keyword">
          <b>{t.gap_score}</b><span>gap score</span></div>
      </div>
      <div className="covbars">
        <div><span>Your page</span><i><em className="you" style={{ width: `${t.user_coverage}%` }} /></i><b>{t.user_coverage}</b></div>
        <div><span>Competitor</span><i><em className="comp" style={{ width: `${t.competitor_coverage}%` }} /></i><b>{t.competitor_coverage}</b></div>
      </div>
      <div className="wchips sm">{t.keywords.slice(0, 8).map((k) => (
        <span key={k} className={`wchip${t.missing_keywords.includes(k) ? " miss" : ""}`}>{k}</span>))}
        {t.keywords.length > 8 && <span className="small" style={{ margin: 0 }}>+{t.keywords.length - 8} more</span>}</div>
      <div className="tact">
        {action ? <><span className="pr">{action.priority} priority</span><b>{action.title}</b></>
          : <><span className="pr muted">{t.status === "covered" ? "No new section needed" : "Below the top actions"}</span>
            <b>{t.status === "covered" ? "Your page covers this about as well as the competitor." : `Suggested heading: "${t.suggested_heading}"`}</b></>}
      </div>
    </div>
  );
}
