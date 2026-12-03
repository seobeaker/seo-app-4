import type { ReactNode } from "react";

const I = ({ children, cls = "i" }: { children: ReactNode; cls?: string }) => (
  <svg className={cls} viewBox="0 0 24 24" aria-hidden="true">{children}</svg>
);

export const Flask = () => (
  <svg className="i" style={{ width: 28, height: 28 }} viewBox="0 0 24 24" aria-hidden="true">
    <path d="M9 3h6M10 3v6.5L4.6 19a1.4 1.4 0 0 0 1.2 2h12.4a1.4 1.4 0 0 0 1.2-2L14 9.5V3" />
    <path d="M7.5 15h9" />
    <circle cx="11" cy="17.5" r=".5" />
    <circle cx="13.5" cy="12.5" r=".4" />
  </svg>
);
export const Grid = () => (
  <I><rect x="4" y="4" width="6.5" height="6.5" rx="1.5" /><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5" />
    <rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5" /><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5" /></I>
);
export const FileIcon = () => <I><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" /><path d="M14 3v5h5M9 13h6M9 17h6" /></I>;
export const Gear = () => (
  <I><circle cx="12" cy="12" r="3" />
    <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" /></I>
);
export const Sun = () => <I><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></I>;
export const Arrow = () => <I cls="i sm"><path d="M5 12h14M13 6l6 6-6 6" /></I>;
export const Download = () => <I cls="i sm"><path d="M12 3v12M7 10l5 5 5-5M5 21h14" /></I>;
export const List = () => <I><path d="M4 6h16M4 12h16M4 18h10" /></I>;
export const Trend = () => <I><path d="m3 17 6-6 4 4 8-8" /><path d="M15 7h6v6" /></I>;
export const Search = () => <I><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></I>;
export const Dollar = () => <I><path d="M12 2v20M17 6H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6" /></I>;
export const Clock = () => <I><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></I>;
export const Info = () => <I><circle cx="12" cy="12" r="9" /><path d="M12 8h.01M11 12h1v5h1" /></I>;
export const Check = () => <I><circle cx="12" cy="12" r="9" /><path d="m8 12 3 3 5-6" /></I>;
export const Alert = () => <I><circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16h.01" /></I>;
export const Lock = () => <I cls="i sm"><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></I>;
export const Plus = () => <I><path d="M12 5v14M5 12h14" /></I>;
export const History = () => <I><path d="M3 12a9 9 0 1 0 3-6.7L3 8" /><path d="M3 3v5h5M12 7v5l3 2" /></I>;
export const Refresh = () => <I cls="i sm"><path d="M20 11a8 8 0 0 0-14.9-3M4 5v4h4M4 13a8 8 0 0 0 14.9 3M20 19v-4h-4" /></I>;
export const Trash = () => <I cls="i sm"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" /></I>;
export const Doc = () => <I cls="i sm"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" /><path d="M14 3v5h5" /></I>;
