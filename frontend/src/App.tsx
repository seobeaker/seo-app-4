import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { Flask, Gear, History as HistoryIcon, Plus, Sun } from "./components/Icons";
import SettingsPage from "./components/SettingsPage";
import { usd } from "./lib/format";
import HistoryPage from "./pages/History";
import NewAudit from "./pages/NewAudit";
import ReportPage from "./pages/Report";
import type { CredStatus, Health, Usage } from "./types";

type Route = { view: "new" } | { view: "report"; id: number } | { view: "history" } | { view: "settings" };

function parseHash(): Route {
  const h = window.location.hash.slice(1);
  const m = h.match(/^report\/(\d+)$/);
  if (m) return { view: "report", id: Number(m[1]) };
  if (h === "history") return { view: "history" };
  if (h === "settings") return { view: "settings" };
  return { view: "new" };
}

function initialTheme(): "light" | "dark" {
  try {
    const t = localStorage.getItem("sl-theme");
    if (t === "light" || t === "dark") return t;
  } catch { /* storage blocked */ }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export default function App() {
  const [route, setRoute] = useState<Route>(parseHash);
  const [theme, setTheme] = useState(initialTheme);
  const [health, setHealth] = useState<Health | null>(null);
  const [creds, setCreds] = useState<CredStatus | null>(null);
  const [usage, setUsage] = useState<Usage | null>(null);

  useEffect(() => {
    const on = () => { setRoute(parseHash()); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem("sl-theme", theme); } catch { /* ignore */ }
  }, [theme]);

  const refreshStatus = useCallback(() => {
    api.health().then(setHealth).catch(() => setHealth(null));
    api.settings().then(setCreds).catch(() => setCreds(null));
    api.usage().then(setUsage).catch(() => setUsage(null));
  }, []);
  useEffect(() => { refreshStatus(); }, [refreshStatus]);

  const on = (v: Route["view"]) => (route.view === v || (v === "new" && route.view === "report") ? "on" : "");
  return (
    <div className="app">
      <nav className="rail" aria-label="Main">
        <div className="logo" title="Search Lab"><Flask /></div>
        <a href="#new" className={on("new")} data-tip="New audit" aria-label="New audit"><Plus /></a>
        <a href="#history" className={on("history")} data-tip="Saved audits" aria-label="Saved audits"><HistoryIcon /></a>
        <a href="#settings" className={on("settings")} data-tip="DataForSEO settings" aria-label="DataForSEO settings"><Gear /></a>
        <div className="spacer" />
        <button onClick={() => setTheme(theme === "dark" ? "light" : "dark")} aria-label="Switch light or dark theme" title="Light / dark"><Sun /></button>
        <div className="avatar">D</div>
      </nav>
      <div className="main">
        <header className="top">
          <div className="brand">SEARCH LAB</div>
          <div className="top-r">
            {health?.mock && <span className="chip mock" title="DATAFORSEO_MOCK=true in .env">Sample data mode</span>}
            {usage && (
              <span className="chip hide-sm" title="DataForSEO spend today (UTC) and the daily cap from .env">
                Spent today {usd(usage.spent_today_usd, 3)}{usage.cap_usd > 0 ? ` of $${usage.cap_usd.toFixed(2)}` : ""}
              </span>
            )}
          </div>
        </header>
        {route.view === "new" && <NewAudit health={health} creds={creds} />}
        {route.view === "report" && <ReportPage key={route.id} id={route.id} health={health} creds={creds} onSpend={refreshStatus} />}
        {route.view === "history" && <HistoryPage />}
        {route.view === "settings" && <SettingsPage creds={creds} onChange={(c) => { setCreds(c); refreshStatus(); }} />}
      </div>
    </div>
  );
}
