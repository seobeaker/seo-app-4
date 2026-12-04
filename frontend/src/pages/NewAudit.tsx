import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { Alert, Arrow, Info } from "../components/Icons";
import type { CredStatus, Health, Market } from "../types";

const DRAFT_KEY = "zipf-audit-draft";

function loadDraft() {
  try { return JSON.parse(localStorage.getItem(DRAFT_KEY) || "{}"); } catch { return {}; }
}

export default function NewAudit({ health, creds }: { health: Health | null; creds: CredStatus | null }) {
  const d = loadDraft();
  const [userUrl, setUserUrl] = useState<string>(d.user_url ?? "");
  const [keyword, setKeyword] = useState<string>(d.keyword ?? "");
  const [compUrl, setCompUrl] = useState<string>(d.competitor_url ?? "");
  const [project, setProject] = useState<string>(d.project ?? "");
  const [notes, setNotes] = useState("");
  const [markets, setMarkets] = useState<Market[]>([]);
  const [country, setCountry] = useState<number | null>(d.location_code ?? null);
  const [language, setLanguage] = useState<string>(d.language_code ?? "en");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api.markets().then((m) => {
      setMarkets(m.markets);
      if (country == null && m.default) { setCountry(m.default.location_code); setLanguage(m.default.language_code); }
    }).catch((e) => setError(`Couldn't load the country list: ${(e as Error).message}`));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const countries = useMemo(() => {
    const seen = new Map<number, string>();
    for (const m of markets) if (!seen.has(m.location_code)) seen.set(m.location_code, m.location_name);
    return [...seen.entries()].sort((a, b) => a[1].localeCompare(b[1]));
  }, [markets]);
  const languages = markets.filter((m) => m.location_code === country);

  useEffect(() => {
    if (languages.length && !languages.some((l) => l.language_code === language)) setLanguage(languages[0].language_code);
  }, [country]); // eslint-disable-line react-hooks/exhaustive-deps

  const viaDfs = health?.read_via === "dataforseo";
  const needsLogin = viaDfs && !creds?.password_set && !health?.mock;
  const pageUsd = health?.fallback_page_usd ?? 0.003;
  const ready = userUrl.trim() && compUrl.trim() && keyword.trim() && country != null && !needsLogin;

  const run = async () => {
    setBusy(true); setError("");
    const body = { user_url: userUrl.trim(), keyword: keyword.trim(), competitor_url: compUrl.trim(),
      location_code: country ?? 2036, language_code: language, project: project.trim(), notes: notes.trim() };
    try { localStorage.setItem(DRAFT_KEY, JSON.stringify(body)); } catch { /* ignore */ }
    try {
      const r = await api.createRun(body);
      window.location.hash = `report/${r.id}`;
    } catch (e) { setError((e as Error).message); setBusy(false); }
  };

  return (
    <main className="page">
      <section className="card hero">
        <p className="eyebrow">Zipf content gap audit</p>
        <h1>Why is your page thinner than the one that ranks?</h1>
        <p className="lede">Compare your page with a competitor page that already ranks for your keyword. The app reads both pages and
          explains, in plain English, how their depth and writing differ.</p>
        <form className="form" onSubmit={(e) => { e.preventDefault(); if (ready && !busy) void run(); }}>
          <div className="f c6">
            <label htmlFor="userUrl"><span className="swatch you" />Your URL</label>
            <input className="in" id="userUrl" value={userUrl} onChange={(e) => setUserUrl(e.target.value)}
              placeholder="https://yourstore.com.au/collections/midi-dresses" inputMode="url" autoComplete="off" />
          </div>
          <div className="f c6">
            <label htmlFor="compUrl"><span className="swatch comp" />Competitor URL <span className="hint">· a page that ranks for the keyword</span></label>
            <input className="in" id="compUrl" value={compUrl} onChange={(e) => setCompUrl(e.target.value)}
              placeholder="https://rivalshop.com.au/dresses/midi" inputMode="url" autoComplete="off" />
          </div>
          <div className="f c4">
            <label htmlFor="kw">Target keyword</label>
            <input className="in" id="kw" value={keyword} onChange={(e) => setKeyword(e.target.value)} placeholder="midi dress" />
          </div>
          <div className="f c4">
            <label htmlFor="country">Country</label>
            <select className="sel" id="country" value={country ?? ""} onChange={(e) => setCountry(Number(e.target.value))}>
              {countries.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
            </select>
          </div>
          <div className="f c4">
            <label htmlFor="lang">Language</label>
            <select className="sel" id="lang" value={language} onChange={(e) => setLanguage(e.target.value)}>
              {languages.map((l) => <option key={l.language_code} value={l.language_code}>{l.language_name}</option>)}
            </select>
          </div>
          <div className="f c4">
            <label htmlFor="proj">Project or client <span className="hint">· optional</span></label>
            <input className="in" id="proj" value={project} onChange={(e) => setProject(e.target.value)} placeholder="Groups audits in History" />
          </div>
          <div className="f c8">
            <label htmlFor="notes">Notes <span className="hint">· optional</span></label>
            <input className="in" id="notes" value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="For example: before the copy rewrite" />
          </div>
        </form>
        {needsLogin && <div className="alert info" style={{ marginTop: 18 }}><Info /><div>The app reads both pages through DataForSEO, so it needs your API login first. Add it on <a className="link" href="#settings">Settings</a>.</div></div>}
        {error && <div className="alert err" style={{ marginTop: 18 }}><Alert /><div>{error}</div></div>}
        <div className="formfoot">
          <div className="left">
            <span className="status">
              {health?.mock ? <><span className="dot mock" />Sample data mode, nothing is charged</>
                : creds?.password_set ? <><span className="dot" />DataForSEO login saved</>
                : <><span className="dot off" />No DataForSEO login yet</>}
              {" · "}<a className="link" href="#settings">Settings</a>
            </span>
            <span className="status"><Info />{costLine(health, viaDfs, pageUsd)}</span>
          </div>
          <button className={`pill${busy ? " busy" : ""}`} onClick={() => void run()} disabled={!ready || busy}>
            {busy ? <><span className="spin" />Starting…</> : <>Run audit <Arrow /></>}
          </button>
        </div>
      </section>
    </main>
  );
}

function costLine(health: Health | null, viaDfs: boolean, pageUsd: number): string {
  if (health?.mock) return "Sample data mode: nothing is charged, and the keyword data is made-up sample data.";
  const kw = health?.keyword_data !== false;
  const kwMin = 2 * (health?.keywords_page_usd ?? 0.012), kwMax = health?.keywords_max_usd ?? 0.144;
  const read = viaDfs ? 2 * pageUsd : 0;
  if (!kw) return viaDfs ? `Estimated cost about $${read.toFixed(3)}: both pages are read through DataForSEO.` : "Estimated cost $0.00: both pages are read directly.";
  return `Estimated cost $${(read + kwMin).toFixed(3)} to $${(read + kwMax).toFixed(2)}, usually a few cents: ${viaDfs ? "reading both pages and " : ""}the searches each page ranks for (DataForSEO charges per keyword returned).`;
}

