export interface Market {
  location_code: number;
  location_name: string;
  language_code: string;
  language_name: string;
  country_iso_code: string | null;
}

export interface Health {
  ok: boolean; mock: boolean; credentials_set: boolean; phase: number; fallback_page_usd: number; read_via: "auto" | "dataforseo";
  keyword_data?: boolean; keywords_page_usd?: number; keywords_max_usd?: number;
}
export interface Usage { spent_today_usd: number; spent_total_usd: number; cap_usd: number }
export interface CredStatus { login: string; password_set: boolean; source: "app" | "env" | "none"; mock: boolean }

export interface AuditInput {
  user_url: string;
  keyword: string;
  competitor_url: string;
  location_code: number;
  language_code: string;
  project: string;
  notes: string;
}

export type Role = "user" | "competitor";
export interface PageError { code: string; message: string; hint: string; http_status: number | null }
export interface PageState { url: string; status: "pending" | "ok" | "error"; error: PageError | null; fetch_method: string | null; word_count: number | null }

export interface Run {
  id: number;
  created_at: string;
  updated_at: string;
  keyword: string;
  location_name: string | null;
  language_code: string | null;
  language_name: string | null;
  status: "running" | "needs_input" | "done" | "failed";
  progress: { step: string; pct: number; error?: string };
  inputs: AuditInput & { location_name: string; language_name: string; tags?: string[] };
  scores: Record<Role, { score: number; grade: string }> | null;
  report: Report | null;
  actual_cost: number;
  notes: string;
  tags: string[];
  project: string | null;
  pages: Record<Role, PageState>;
}

export interface RunListItem {
  id: number;
  created_at: string;
  keyword: string;
  location_name: string | null;
  status: Run["status"];
  scores: Run["scores"];
  user_url: string;
  competitor_url: string;
  notes: string;
  tags: string[];
  project: string | null;
  actual_cost: number;
}

export interface Band { zone: string | null; label: string; percent?: number | null }
export interface PhraseRow { phrase: string; count: number; words: number }
export interface OverusedRow { word: string; count: number; expected: number; multiple: number; other_count?: number }

export interface PageView {
  page: {
    role: Role; url: string; final_url: string; fetch_method: string; http_status: number | null; fetched_at: string;
    title: string; meta_description: string; lang: string; headings: { level: number; text: string }[];
    extraction: string; title_available: boolean; word_preview: string;
  };
  zipf: { alpha: number | null; r2: number | null; n_points: number; trimmed: boolean; low_sample: boolean; words: number;
    chart: { points: [number, number][]; fit_line: [number, number][] } };
  overused: { words: OverusedRow[]; total: number; method: "other_page" | "zipf_curve" };
  phrases: { top: PhraseRow[]; long_phrases: number; long_phrase_examples: string[] };
  metrics: {
    words: number; unique_words: number; keyword_occurrences: number; keyword_density: number; subheadings: number;
    in_title: boolean | null; in_h1: boolean; in_meta: boolean | null; blocks: Record<string, boolean>;
    images: { total: number; with_alt: number }; links: { internal: number; external: number };
  };
  labels: { alpha: Band; r2: Band; alpha_short: string; r2_short: string };
  /** Missing on reports saved before the plain-English report (version 1). */
  bank?: { top_share: number; next_share: number; rest_share: number; top_words: { word: string; count: number }[] };
}

export type CheckStatus = "Ahead" | "On par" | "Behind";
export interface CheckCard {
  /** "questions" only on reports saved before the Word variety card replaced it. */
  key: "length" | "repetition" | "natural" | "variety" | "questions";
  title: string;
  status: CheckStatus;
  user: { value: string; caption: string };
  competitor: { value: string; caption: string };
  do: { lead: string; text: string };
  /** Word variety card: where each page sits on the 0.4 to 1.6 scale, natural band low to high. */
  scale?: { user: number | null; competitor: number | null; low: number; high: number; min: number; max: number };
  /** Short page or product grid: treat the card as rough. */
  rough?: boolean;
}

export interface ScorePart { key: string; label: string; weight: number; points: number | null; available: boolean }
export interface Score { score: number; grade: string; parts: ScorePart[]; partial: boolean; points: number; possible: number }

export interface MetricRow {
  key: string; label: string; user: string | number | null; competitor: string | number | null; meaning: string; status: string;
  /** Grouped comparison table (merged with the verdict cards): group and one thing to do. */
  group?: "length" | "reading" | "keyword"; do?: string;
}

export interface Report {
  version: number;
  created_at: string;
  inputs: Run["inputs"];
  pages: Record<Role, PageView>;
  scores: Record<Role, Score>;
  verdict: string[];
  /** Plain-English verdict and check cards (version 2+; older saved reports fall back to verdict and stats). */
  headline?: { text: string; em: boolean }[];
  checks?: CheckCard[];
  score_words?: Record<Role, string>;
  stats: { value: string; label: string }[];
  metrics_table: MetricRow[];
  phrases_reading: string;
  overused_line: string;
  warnings: string[];
  keyword_data: KeywordData;
  /** Rule-based actions (version 3+). */
  actions?: Action[];
  thresholds: {
    alpha: { low: number; high: number }; r2: { natural: number; mostly: number };
    density: { ideal_low: number; ideal_high: number }; overused: { min_multiple: number; method: string };
    zipf: { trim_single_use_tail: boolean; low_sample_words: number };
    word_bank?: { top_words: number; next_words: number };
  };
  sentences: { alpha: Record<string, string>; r2: Record<string, string> };
  sources: string[];
  actual_cost: number;
}

export type Group = "short" | "medium" | "long";
export interface GapRow {
  keyword: string; words: number; group: Group; search_volume: number | null; difficulty: number | null;
  intent: string | null; competitor_rank: number | null; user_rank: number | null; in_copy: "yes" | "partly" | "no";
  /** Meaning matching (report version 4+, when it ran). */
  coverage?: Coverage; sim_user?: number; sim_comp?: number; evidence?: Evidence | null; comp_evidence?: Evidence | null;
  relevance?: number; exact?: boolean; variant_of?: string | null; topic?: number | null;
  /** Phase 3d: how close the keyword is to the page's purpose, and an intent check that never replaces `intent`. */
  fit?: number; fit_label?: FitLabel; intent_check?: string | null; intent_guess?: string | null;
}
export type FitLabel = "good" | "weak" | "poor";
export type Coverage = "covered" | "thin" | "missing";
export interface Evidence { kind: string; heading: string; text: string; similarity: number }
export interface Topic {
  id: number; label: string; keywords: string[]; primary_keywords: string[]; single: boolean; volume: number;
  difficulty: [number, number] | null; user_coverage: number; competitor_coverage: number; relevance: number;
  gap_score: number; status: Coverage; missing_keywords: string[]; suggested_heading: string;
  heading_from_competitor: boolean; your_section: string | null;
  fit?: number; fit_label?: FitLabel; better_elsewhere?: boolean;
}
export interface MissingSection {
  heading: string; words: number; text: string; match: number; relevance: number;
  closest: { heading: string; text: string; similarity: number } | null; keywords: string[]; volume: number;
}
export interface Repeat { similarity: number; a: { heading: string; text: string }; b: { heading: string; text: string } }
export interface SemanticData {
  available: boolean; note?: string; model?: string; provisional?: boolean;
  thresholds?: Record<string, number>; counts?: Record<Coverage, number>; clusters?: Topic[];
  missing_sections?: MissingSection[]; repeats?: Repeat[]; page_purpose?: string;
  fit_counts?: Record<FitLabel, number>; intent_checks?: number;
}
export interface TabSummary { count: number; volume: number; intent_mix: { intent: string; share: number }[]; advice: string }
export interface LengthMix { total: number; groups: Record<Group, { keywords: number; volume: number; share: number }> }
export interface KeywordData {
  available: boolean;
  note?: string;
  fetched_at?: string | null;
  cost?: number;
  weak_rank?: number;
  ranked?: Record<Role, number>;
  ranked_volume?: Record<Role, number>;
  mix?: Record<Role, LengthMix>;
  tabs?: Record<"all" | Group, TabSummary>;
  gaps?: GapRow[];
  gap_total?: number;
  coverage?: { keywords: number; user: number | null; competitor: number | null; method?: string };
  semantic?: SemanticData;
}
export interface Action {
  id: number; kind: string; priority: "High" | "Medium" | "Low"; title: string; detail: string;
  keywords: string[]; volume: number | null; difficulty: number | null;
  topic?: number; heading?: string | null; gap_score?: number; topics?: number[];
}
