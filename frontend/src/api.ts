import type { AuditInput, CredStatus, Health, Market, Role, Run, RunListItem, Usage } from "./types";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    try {
      const body = await r.json();
      if (body?.detail) {
        msg = typeof body.detail === "string"
          ? body.detail
          : (body.detail as { msg?: string; loc?: string[] }[]).map((d) => (d.msg ?? JSON.stringify(d)).replace(/^Value error, /, "")).join("; ");
      }
    } catch { /* not json */ }
    throw new Error(msg);
  }
  return r.json() as Promise<T>;
}

const send = (method: string, body: unknown) => ({ method, body: JSON.stringify(body) });

export const api = {
  health: () => req<Health>("/api/health"),
  usage: () => req<Usage>("/api/usage"),
  markets: () => req<{ markets: Market[]; default: Market | null }>("/api/markets"),
  settings: () => req<CredStatus>("/api/settings"),
  saveSettings: (login: string, password: string) => req<CredStatus>("/api/settings", send("PUT", { login, password })),
  clearSettings: () => req<CredStatus>("/api/settings", { method: "DELETE" }),
  testSettings: (login: string, password: string) =>
    req<{ ok: boolean; login: string; balance_usd: number | null; mock: boolean }>("/api/settings/test", send("POST", { login, password })),
  createRun: (p: AuditInput) => req<Run>("/api/runs", send("POST", p)),
  run: (id: number) => req<Run>(`/api/runs/${id}`),
  runs: (q: Record<string, string> = {}) =>
    req<{ runs: RunListItem[]; projects: string[] }>(`/api/runs?${new URLSearchParams(q).toString()}`),
  retry: (id: number, role: Role, method: "fetch" | "dataforseo" | "paste", text = "") =>
    req<Run>(`/api/runs/${id}/pages/${role}/retry`, send("POST", { method, text })),
  rerun: (id: number) => req<Run>(`/api/runs/${id}/rerun`, { method: "POST" }),
  patch: (id: number, body: { notes?: string; tags?: string[]; project?: string }) => req<Run>(`/api/runs/${id}`, send("PATCH", body)),
  remove: (id: number) => req<{ ok: boolean }>(`/api/runs/${id}`, { method: "DELETE" }),
  pageText: (id: number, role: Role) => req<{ url: string; fetched_at: string; fetch_method: string; text: string }>(`/api/runs/${id}/pages/${role}/text`),
};
