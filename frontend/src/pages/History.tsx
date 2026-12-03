import { useEffect, useState } from "react";
import { api } from "../api";
import { Alert, Refresh, Search, Trash } from "../components/Icons";
import { fmtTime, shortUrl } from "../lib/format";
import type { RunListItem } from "../types";

const STATUS: Record<RunListItem["status"], string> = { done: "Done", running: "Running", needs_input: "Needs a page", failed: "Failed" };

export default function HistoryPage() {
  const [runs, setRuns] = useState<RunListItem[] | null>(null);
  const [projects, setProjects] = useState<string[]>([]);
  const [q, setQ] = useState("");
  const [project, setProject] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [confirm, setConfirm] = useState<number | null>(null);
  const [error, setError] = useState("");

  const load = () => {
    const params: Record<string, string> = {};
    if (q.trim()) params.q = q.trim();
    if (project) params.project = project;
    if (from) params.date_from = from;
    if (to) params.date_to = to;
    api.runs(params).then((r) => { setRuns(r.runs); setProjects(r.projects); setError(""); }).catch((e) => setError((e as Error).message));
  };
  useEffect(() => { const t = window.setTimeout(load, 200); return () => window.clearTimeout(t); }, [q, project, from, to]); // eslint-disable-line react-hooks/exhaustive-deps

  const remove = async (id: number) => { await api.remove(id); setConfirm(null); load(); };
  const rerun = async (id: number) => { const r = await api.rerun(id); window.location.hash = `report/${r.id}`; };

  return (
    <main className="page">
      <section className="card hero">
        <p className="eyebrow">Saved audits</p>
        <h1>Every audit is saved</h1>
        <p className="lede">Open any audit exactly as it was (nothing is fetched again), run it again with the same inputs, or delete it.</p>
        <div className="form">
          <div className="f c5"><label htmlFor="hq">Search</label>
            <input className="in" id="hq" value={q} onChange={(e) => setQ(e.target.value)} placeholder="URL, keyword, notes or tag" /></div>
          <div className="f c3"><label htmlFor="hp">Project or client</label>
            <select className="sel" id="hp" value={project} onChange={(e) => setProject(e.target.value)}>
              <option value="">All</option>{projects.map((p) => <option key={p}>{p}</option>)}
            </select></div>
          <div className="f c2"><label htmlFor="hf">From</label><input className="in" id="hf" type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></div>
          <div className="f c2"><label htmlFor="ht">To</label><input className="in" id="ht" type="date" value={to} onChange={(e) => setTo(e.target.value)} /></div>
        </div>
      </section>
      {error && <div className="alert err"><Alert /><div>{error}</div></div>}
      <section className="card">
        <div className="tw"><table>
          <thead><tr><th>Date</th><th>Keyword</th><th>Your page</th><th>Competitor</th><th>Project</th><th className="num">You</th><th className="num">Competitor</th><th>Status</th><th /></tr></thead>
          <tbody>
            {runs?.length === 0 && <tr><td className="empty" colSpan={9}><Search /> No saved audits match. <a className="link" href="#new">Run a new audit</a></td></tr>}
            {runs?.map((r) => (
              <tr key={r.id}>
                <td>{fmtTime(r.created_at)}</td>
                <td className="kw"><a className="link" href={`#report/${r.id}`}>{r.keyword}</a>
                  {r.tags.length > 0 && <div className="tags">{r.tags.map((t) => <span key={t} className="tag b5">{t}</span>)}</div>}</td>
                <td className="mono" title={r.user_url}>{shortUrl(r.user_url)}</td>
                <td className="mono" title={r.competitor_url}>{shortUrl(r.competitor_url)}</td>
                <td>{r.project ?? "–"}</td>
                <td className="num">{r.scores ? <b className="you-t">{r.scores.user.score} {r.scores.user.grade}</b> : "–"}</td>
                <td className="num">{r.scores ? <b className="comp-t">{r.scores.competitor.score} {r.scores.competitor.grade}</b> : "–"}</td>
                <td><span className={`tag ${r.status === "done" ? "st-ok" : r.status === "failed" ? "st-bad" : "st-warn"}`}>{STATUS[r.status]}</span></td>
                <td className="acts">
                  <a className="link" href={`#report/${r.id}`}>Open</a>
                  <button className="link" onClick={() => void rerun(r.id)} title="Run again with the same inputs"><Refresh />Re-run</button>
                  {confirm === r.id
                    ? <><button className="link danger" onClick={() => void remove(r.id)}>Delete for good</button><button className="link" onClick={() => setConfirm(null)}>Keep</button></>
                    : <button className="link danger" onClick={() => setConfirm(r.id)} aria-label={`Delete audit ${r.id}`}><Trash /></button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table></div>
        {runs === null && !error && <div className="empty-state"><span className="spin dark" /></div>}
      </section>
    </main>
  );
}
