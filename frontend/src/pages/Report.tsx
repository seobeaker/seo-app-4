import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { Alert, Check, Doc, Download, Info, Refresh } from "../components/Icons";
import { CheckCards, Gauge, Placeholder, PhraseBars, ROLE_NAME, ScoreBox, VocabChart, WordBank } from "../components/ReportParts";
import { fmtDate, fmtTime, methodLabel, nf, shortUrl, statusClass, usd } from "../lib/format";
import type { CredStatus, Health, Report, Role, Run } from "../types";

const ROLES: Role[] = ["user", "competitor"];

export default function ReportPage({ id, health, creds, onSpend }: {
  id: number; health: Health | null; creds: CredStatus | null; onSpend: () => void;
}) {
  const [run, setRun] = useState<Run | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => api.run(id).then(setRun).catch((e) => setError((e as Error).message)), [id]);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    if (run?.status !== "running") return;
    const t = window.setTimeout(() => void load(), 900);
    return () => window.clearTimeout(t);
  }, [run, load]);

  if (error) return <main className="page"><div className="alert err"><Alert /><div>{error} <a className="link" href="#history">Saved audits</a></div></div></main>;
  if (!run) return <main className="page"><div className="card empty-state"><span className="spin dark" />Loading…</div></main>;

  if (run.status !== "done" || !run.report) {
    return (
      <main className="page">
        <RunHeader run={run} />
        {run.status === "running" && (
          <section className="card pad progress">
            <div className="row"><span className="spin dark" /><b>{run.progress.step}</b></div>
            <div className="bar"><i className="fill-comp" style={{ width: `${run.progress.pct}%` }} /></div>
          </section>
        )}
        {run.status === "failed" && (
          <div className="alert err"><Alert /><div><b>The audit stopped.</b> {run.progress.step}. {run.progress.error}
            {" "}<button className="link" onClick={() => void api.rerun(run.id).then((r) => { window.location.hash = `report/${r.id}`; })}>Run it again</button></div></div>
        )}
        {run.status === "needs_input" && ROLES.filter((r) => run.pages[r].status === "error").map((role) => (
          <FixPage key={role} run={run} role={role} health={health} creds={creds} onDone={(r) => { setRun(r); onSpend(); }} />
        ))}
      </main>
    );
  }
  return <ReportView run={run} report={run.report} onChange={setRun} />;
}

function RunHeader({ run, report }: { run: Run; report?: Report }) {
  const rerun = async () => { const r = await api.rerun(run.id); window.location.hash = `report/${r.id}`; };
  return (
    <section className="card hero rhead">
      <div className="rhead-top">
        <div>
          <p className="eyebrow">Zipf content gap audit</p>
          <h1>"{run.keyword}": your page vs the page that ranks</h1>
        </div>
        <div className="row">
          <button className="ghost" disabled title="Excel export arrives in Phase 2"><Download />Export Excel</button>
          <button className="ghost" disabled title="CSV export arrives in Phase 2"><Download />Export CSV</button>
          <button className="pill sm" onClick={() => void rerun()}><Refresh />Re-run</button>
        </div>
      </div>
      <div className="urls">
        {ROLES.map((r) => (
          <a key={r} className={`urlchip ${r}`} href={run.pages[r].url} target="_blank" rel="noopener noreferrer nofollow">
            <span className={`swatch ${r === "user" ? "you" : "comp"}`} /><b>{r === "user" ? "You" : "Competitor"}</b> · {shortUrl(run.pages[r].url)}
          </a>
        ))}
      </div>
      <p className="meta">
        Market: {run.location_name ?? run.inputs.location_name}, {run.language_name ?? run.inputs.language_name} · Run: {fmtTime(run.created_at)}
        {report && <> · Data: {report.sources.join(" + ")} · DataForSEO cost {usd(report.actual_cost, 4)}</>}
        {run.project && <> · Project: {run.project}</>}
      </p>
    </section>
  );
}

function FixPage({ run, role, health, creds, onDone }: {
  run: Run; role: Role; health: Health | null; creds: CredStatus | null; onDone: (r: Run) => void;
}) {
  const err = run.pages[role].error!;
  const [busy, setBusy] = useState<"" | "fetch" | "dataforseo" | "paste">("");
  const [text, setText] = useState("");
  const [paste, setPaste] = useState(false);
  const [msg, setMsg] = useState("");
  const canDfs = !!(health?.mock || creds?.password_set);
  const go = async (method: "fetch" | "dataforseo" | "paste") => {
    setBusy(method); setMsg("");
    try { onDone(await api.retry(run.id, role, method, text)); } catch (e) { setMsg((e as Error).message); } finally { setBusy(""); }
  };
  return (
    <section className="card pad fix">
      <div className="row"><span className={`swatch ${role === "user" ? "you" : "comp"}`} /><h3>{ROLE_NAME[role]} could not be read</h3></div>
      <p className="mono small">{run.pages[role].url}</p>
      <div className="alert info"><Info /><div><b>{err.message}</b> {err.hint}</div></div>
      {msg && <div className="alert err"><Alert /><div>{msg}</div></div>}
      <div className="row">
        <button className="ghost" onClick={() => void go("fetch")} disabled={!!busy}>{busy === "fetch" ? "Trying…" : "Try the normal fetch (free)"}</button>
        {canDfs
          ? <button className="pill sm" onClick={() => void go("dataforseo")} disabled={!!busy}>
              {busy === "dataforseo" ? <><span className="spin" />Fetching through DataForSEO…</> : <>{run.pages[role].error?.code === "dataforseo" ? "Try DataForSEO again" : "Use DataForSEO page fetch"} (about {usd(health?.fallback_page_usd ?? 0.003, 3)})</>}
            </button>
          : <span className="small">DataForSEO page fetch needs your login on <a className="link" href="#settings">Settings</a>.</span>}
        <button className="link" onClick={() => setPaste(!paste)}>{paste ? "Hide paste box" : "Paste the page text instead"}</button>
      </div>
      {paste && (
        <div className="stackf" style={{ marginTop: 16 }}>
          <label className="small" htmlFor={`paste-${role}`}>Open the page in your browser, select the main text (or view source and copy the HTML), and paste it here. Lines starting with # are read as headings.</label>
          <textarea id={`paste-${role}`} className="in area" value={text} onChange={(e) => setText(e.target.value)} rows={10} />
          <div><button className="pill sm" onClick={() => void go("paste")} disabled={!!busy || !text.trim()}>{busy === "paste" ? "Reading…" : "Use this text"}</button></div>
        </div>
      )}
    </section>
  );
}

function ReportView({ run, report, onChange }: { run: Run; report: Report; onChange: (r: Run) => void }) {
  const u = report.pages.user, c = report.pages.competitor;
  const [maths, setMaths] = useState(false);
  const [bankMaths, setBankMaths] = useState(false);
  const th = report.thresholds;
  const maxPhrase = Math.max(1, ...u.phrases.top.map((p) => p.count), ...c.phrases.top.map((p) => p.count));
  return (
    <main className="page">
      <RunHeader run={run} report={report} />

      {report.warnings.length > 0 && (
        <div className="alert info"><Info /><div>{report.warnings.map((w) => <div key={w}>{w}</div>)}</div></div>
      )}

      {/* Verdict: one plain sentence, four check cards, two scores with a word each */}
      <section className="card pad">
        <p className="eyebrow">Verdict</p>
        <div className="verdict2">
          <div>
            <p className="say">{report.headline
              ? report.headline.map((p, i) => p.em ? <em key={i}>{p.text}</em> : <span key={i}>{p.text}</span>)
              : report.verdict.join(" ")}</p>
            {report.checks ? <CheckCards cards={report.checks} /> : (
              <div className="hstats">
                {report.stats.map((s) => <div key={s.label}><span className="v">{s.value}</span><span className="s">{s.label}</span></div>)}
              </div>
            )}
          </div>
          <div className="sboxes">
            <ScoreBox role="user" score={report.scores.user} word={report.score_words?.user} />
            <ScoreBox role="competitor" score={report.scores.competitor} word={report.score_words?.competitor} />
            <p className="small span2">This score checks the writing only. Rankings also depend on links and site strength, so a lower
              score doesn't always mean a lower ranking.{report.scores.user.partial && " Points for the searches each page ranks for are added in Phase 2."}</p>
          </div>
        </div>
      </section>

      {/* Writing health */}
      <section className="card pad">
        <div className="sh0"><h2>Writing health, in plain English</h2>
          <p className="small">Two quick checks on how natural each page's text reads, compared with the page that ranks.</p></div>
        <div className="grid2 eq" style={{ marginTop: 18 }}>
          <div className="gcard">
            <h3>Word variety</h3><p className="small">Does the page keep repeating the same few words?</p>
            <Gauge min={0.4} max={1.6} fmt={(v) => v.toFixed(2)}
              zones={[{ from: 0.4, to: th.alpha.low, label: "Too scattered", tone: "warn" },
                { from: th.alpha.low, to: th.alpha.high, label: "Natural mix", tone: "good" },
                { from: th.alpha.high, to: 1.6, label: "Repeats a lot", tone: "warn" }]}
              marks={[{ role: "user", value: u.zipf.alpha }, { role: "competitor", value: c.zipf.alpha }]} />
            <ul className="plain">
              {(["user", "competitor"] as Role[]).map((r) => {
                const p = report.pages[r]; const z = p.labels.alpha.zone;
                return <li key={r}><b>{r === "user" ? "You" : "Competitor"}: {p.labels.alpha_short.toLowerCase()}.</b> {z ? `It ${report.sentences.alpha[z]}` : "Not enough text to tell."}
                  {r === "user" && z === "above" && p.overused.words.length > 0 && <> {p.overused.words.slice(0, 3).map((w) => `"${w.word}"`).join(", ")} stand out.</>}</li>;
              })}
            </ul>
          </div>
          <div className="gcard">
            <h3>Natural writing score</h3><p className="small">Does the text read like normal human writing?</p>
            <Gauge min={60} max={100} fmt={(v) => `${Math.round(v)}%`}
              zones={[{ from: 60, to: th.r2.mostly * 100, label: "Unusual pattern", tone: "bad" },
                { from: th.r2.mostly * 100, to: th.r2.natural * 100, label: "Mostly natural", tone: "warn" },
                { from: th.r2.natural * 100, to: 100, label: "Natural", tone: "good" }]}
              marks={[{ role: "user", value: u.zipf.r2 == null ? null : u.zipf.r2 * 100 }, { role: "competitor", value: c.zipf.r2 == null ? null : c.zipf.r2 * 100 }]} />
            <ul className="plain">
              {(["user", "competitor"] as Role[]).map((r) => {
                const p = report.pages[r]; const z = p.labels.r2.zone;
                return <li key={r}><b>{r === "user" ? "You" : "Competitor"}: {p.labels.r2_short.toLowerCase()}.</b> {z ? report.sentences.r2[z] : "Not enough text to tell."}</li>;
              })}
            </ul>
          </div>
        </div>
        <button className="link" style={{ marginTop: 18 }} onClick={() => setMaths(!maths)} aria-expanded={maths}>
          {maths ? "Hide the maths" : "Show the maths"}
        </button>
        {maths && (
          <div className="maths">
            <p className="small">For SEO colleagues who want the underlying numbers.</p>
            <div className="tw"><table>
              <thead><tr><th>Measure</th><th className="num">You</th><th className="num">Competitor</th><th>Typical natural range</th><th>Plain meaning</th></tr></thead>
              <tbody>
                <tr><td>Zipf slope (alpha)</td><td className="num">{u.zipf.alpha?.toFixed(2) ?? "–"}</td><td className="num">{c.zipf.alpha?.toFixed(2) ?? "–"}</td>
                  <td>about {th.alpha.low} to {th.alpha.high}</td><td className="wrap">How fast word counts fall from the most-used word down. Higher means a few words dominate.</td></tr>
                <tr><td>Zipf fit (R²)</td><td className="num">{u.zipf.r2?.toFixed(3) ?? "–"}</td><td className="num">{c.zipf.r2?.toFixed(3) ?? "–"}</td>
                  <td>{th.r2.natural.toFixed(2)} and above</td><td className="wrap">How closely the page follows that pattern. This is the natural writing score.</td></tr>
                <tr><td>Ranks used in the fit</td><td className="num">{nf(u.zipf.n_points)}</td><td className="num">{nf(c.zipf.n_points)}</td>
                  <td>–</td><td className="wrap">{th.zipf.trim_single_use_tail ? "Words used only once are left out of the fit (they form a flat tail that bends the slope), unless too few words would be left." : "All words are used in the fit."}</td></tr>
              </tbody>
            </table></div>
            <h3 style={{ marginTop: 20 }}>How the score is worked out</h3>
            <div className="tw"><table>
              <thead><tr><th>Part</th><th className="num">Weight</th><th className="num">You</th><th className="num">Competitor</th></tr></thead>
              <tbody>
                {report.scores.user.parts.map((p, i) => {
                  const cp = report.scores.competitor.parts[i];
                  return <tr key={p.key}><td>{p.label}</td><td className="num">{p.weight}</td>
                    <td className="num">{p.available ? p.points : "Phase 2"}</td><td className="num">{cp.available ? cp.points : "Phase 2"}</td></tr>;
                })}
                <tr className="tot"><td>Total</td><td className="num">{report.scores.user.possible}</td>
                  <td className="num">{report.scores.user.points} → {report.scores.user.score}/100</td>
                  <td className="num">{report.scores.competitor.points} → {report.scores.competitor.score}/100</td></tr>
              </tbody>
            </table></div>
            <p className="small">These ranges are rules of thumb from ordinary writing, not a Google target or ranking factor. Pages under about {th.zipf.low_sample_words} words give noisy results, so the app flags them. The strongest signal is the gap between your page and the one that ranks.</p>
          </div>
        )}
      </section>

      {/* Metrics table */}
      <section className="card">
        <div className="tbar"><div><h2>Side-by-side metrics</h2><p className="small">Depth, distribution and on-page basics for both URLs.</p></div></div>
        <div className="tw"><table>
          <thead><tr><th>What we checked</th><th className="num you-h">You</th><th className="num comp-h">Competitor</th><th>What it means</th><th>Status</th></tr></thead>
          <tbody>
            {report.metrics_table.map((m) => (
              <tr key={m.key}>
                <td className="kw">{m.label}</td>
                <td className="num">{m.user == null ? "–" : typeof m.user === "number" ? nf(m.user) : m.user}</td>
                <td className="num">{m.competitor == null ? "–" : typeof m.competitor === "number" ? nf(m.competitor) : m.competitor}</td>
                <td className="wrap">{m.meaning}</td>
                <td><span className={`tag st-${statusClass(m.status)}`}>{m.status}</span></td>
              </tr>
            ))}
          </tbody>
        </table></div>
      </section>

      {/* Word bank (replaces the log-log chart, which moves under Show the maths) */}
      <section className="card pad">
        <h2>Word bank: how many words each page has to work with</h2>
        <p className="small">A page that uses lots of different words usually covers more topics. A page whose top few words take up a big share is repeating itself.</p>
        <WordBank user={u} comp={c} topN={th.word_bank?.top_words ?? 10} nextN={th.word_bank?.next_words ?? 40} />
        <button className="link" style={{ marginTop: 18 }} onClick={() => setBankMaths(!bankMaths)} aria-expanded={bankMaths}>
          {bankMaths ? "Hide the maths" : "Show the maths"}
        </button>
        {bankMaths && (
          <div className="maths">
            <p className="small">For SEO readers: words lined up from most-used to least-used, on log scales (Zipf's law). A longer, gentler line means more
              different words. Word variety (alpha) is {u.zipf.alpha?.toFixed(2) ?? "–"} for you and {c.zipf.alpha?.toFixed(2) ?? "–"} for the competitor;
              the fit (R²) is {u.zipf.r2?.toFixed(3) ?? "–"} and {c.zipf.r2?.toFixed(3) ?? "–"}.</p>
            <VocabChart user={u} comp={c} />
          </div>
        )}
      </section>

      <Placeholder title="Short vs long phrases each page ranks for">
        The share of each page's ranked keywords that are short (1 to 2 words), medium (3 words) and long (4+ words) comes from DataForSEO in Phase 2.
      </Placeholder>
      <Placeholder title="Keyword gaps: the competitor ranks for them, you don't">
        The tabbed gap table (All, Short, Medium, Long) with searches per month, difficulty, ranks, search intent and whether each keyword is already in your copy arrives in Phase 2.
      </Placeholder>

      {/* Phrases */}
      <section className="card pad">
        <h2>Most-used phrases on each page</h2>
        <p className="small">Two- and three-word phrases pulled straight from each page's text. It shows what each page spends its words on.</p>
        <div className="grid2 eq" style={{ marginTop: 18 }}>
          <PhraseBars role="user" max={maxPhrase} rows={u.phrases.top} title={<><span className="swatch you" />You · {nf(u.metrics.words)} words</>} />
          <PhraseBars role="competitor" max={maxPhrase} rows={c.phrases.top} title={<><span className="swatch comp" />Competitor · {nf(c.metrics.words)} words</>} />
        </div>
        <p className="reading"><b>Reading it:</b> {report.phrases_reading}</p>
      </section>

      {/* Over-used words */}
      <section className="card pad">
        <h2>Over-used words on your page</h2>
        <p className="small">{u.overused.method === "other_page"
          ? `Words your page uses at least ${th.overused.min_multiple}x as often as the page that ranks (as a share of all words).`
          : `Words used at least ${th.overused.min_multiple}x more than your page's own word curve expects at their rank.`}</p>
        {u.overused.words.length === 0 ? <p className="ok-line"><Check /> No word on your page stands out as over-used.</p> : (
          <div className="tw"><table className="narrow">
            <thead><tr><th>Word</th><th className="num">Times used</th><th className="num">Expected</th><th className="num">Multiple</th>
              {u.overused.method === "other_page" && <th className="num">On competitor</th>}</tr></thead>
            <tbody>{u.overused.words.map((w) => (
              <tr key={w.word}><td className="kw">{w.word}</td><td className="num">{w.count}</td><td className="num">{w.expected}</td>
                <td className="num"><span className="tag st-bad">{w.multiple}x expected</span></td>
                {u.overused.method === "other_page" && <td className="num">{w.other_count}</td>}</tr>
            ))}</tbody>
          </table></div>
        )}
        <p className="small" style={{ marginTop: 12 }}>{report.overused_line}</p>
      </section>

      <Placeholder title="Recommended actions">
        Prioritised actions that name specific gap keywords, their search volume and difficulty are generated by rules in Phase 2.
      </Placeholder>

      <NotesCard run={run} onChange={onChange} />

      {/* Footer */}
      <footer className="card pad method">
        <h3>Method and data sources</h3>
        <ul className="list">
          {ROLES.map((r) => {
            const p = report.pages[r].page;
            return <li key={r}><b>{ROLE_NAME[r]}:</b><span>read by {methodLabel[p.fetch_method] ?? p.fetch_method} on {fmtTime(p.fetched_at)}
              {p.http_status ? ` (HTTP ${p.http_status})` : ""}, {p.extraction === "main" ? "main content kept" : p.extraction === "plain" ? "menus, header and footer removed" : "text as supplied"}. <TextSnapshot run={run} role={r} /></span></li>;
          })}
          <li><b>Words:</b><span>every word of 2+ letters in the main text. Common words (the, and, of) are kept for the word-pattern checks and left out of phrases and over-used words.</span></li>
          <li><b>Zipf's law</b><span>is used here as a diagnostic lens on writing patterns. It is not a Google ranking factor.</span></li>
          <li><b>Keyword data:</b><span>not used yet. Rankings, gaps and actions from DataForSEO arrive in Phase 2, with the date the data was pulled.</span></li>
        </ul>
        <p className="small">Report saved {fmtDate(report.created_at)}. Reopening it uses the saved data only: nothing is fetched again.</p>
      </footer>
    </main>
  );
}

function TextSnapshot({ run, role }: { run: Run; role: Role }) {
  const [text, setText] = useState<string | null>(null);
  if (text != null) return <details open className="snap"><summary>Text the app read</summary><pre>{text}</pre></details>;
  return <button className="link" onClick={() => void api.pageText(run.id, role).then((t) => setText(t.text))}>View the text the app read</button>;
}

function NotesCard({ run, onChange }: { run: Run; onChange: (r: Run) => void }) {
  const [notes, setNotes] = useState(run.notes);
  const [tags, setTags] = useState(run.tags.join(", "));
  const [project, setProject] = useState(run.project ?? "");
  const [saved, setSaved] = useState(false);
  const save = async () => {
    const r = await api.patch(run.id, { notes, tags: tags.split(",").map((t) => t.trim()).filter(Boolean), project });
    onChange(r); setSaved(true); window.setTimeout(() => setSaved(false), 2000);
  };
  return (
    <section className="card pad">
      <h2>Notes</h2>
      <div className="form" style={{ marginTop: 14 }}>
        <div className="f c4"><label htmlFor="n-proj">Project or client</label><input className="in" id="n-proj" value={project} onChange={(e) => setProject(e.target.value)} /></div>
        <div className="f c8"><label htmlFor="n-tags">Tags <span className="hint">· comma separated</span></label><input className="in" id="n-tags" value={tags} onChange={(e) => setTags(e.target.value)} /></div>
        <div className="f c12"><label htmlFor="n-notes">Notes</label><textarea className="in area" id="n-notes" rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} /></div>
      </div>
      <div className="row" style={{ marginTop: 14 }}>
        <button className="ghost" onClick={() => void save()}>Save notes</button>{saved && <span className="small"><Doc /> Saved</span>}
      </div>
    </section>
  );
}
