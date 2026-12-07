// SF Symbols-style line icons (24px grid, 1.8 stroke, currentColor).
const PATHS: Record<string, string> = {
  today: "M12 3v2.2M12 18.8V21M3 12h2.2M18.8 12H21M5.6 5.6l1.6 1.6M16.8 16.8l1.6 1.6M5.6 18.4l1.6-1.6M16.8 7.2l1.6-1.6M12 8a4 4 0 1 1 0 8a4 4 0 0 1 0-8z",
  log: "M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01",
  plan: "M4 7a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2zM4 10h16M8 3v4M16 3v4M8 14h2M14 14h2M8 17h2",
  progress: "M3 17l5.5-5.5 4 4L21 7M15 7h6v6",
  weekly: "M5 20V11M10 20V5M15 20v-7M20 20V9",
  recovery: "M12 20s-7.5-4.6-7.5-10.1A4.4 4.4 0 0 1 12 7.2a4.4 4.4 0 0 1 7.5 2.7C19.5 15.4 12 20 12 20zM7 12h2.5l1.5-2.5 2 5 1.5-2.5H17",
  strength: "M3 10v4M6 7.5v9M18 7.5v9M21 10v4M6 12h12",
  gear: "M3.5 16.5c0-1 .6-1.6 1.6-1.9l4.4-1.4 2.1-5.7c.4-1 1.4-1.3 2.2-.7l1.4 1c.5.4 1.1.5 1.7.4l2.4-.5c1.1-.2 1.7.4 1.7 1.4v5.3c0 1.2-1 2.1-2.2 2.1H5.6c-1.2 0-2.1-.4-2.1-1zM3.5 16.5h17M9.5 13.2l1.7.9M10.3 11l1.7.9",
  fueling: "M12 3.5s-6 6.6-6 10.6a6 6 0 0 0 12 0c0-4-6-10.6-6-10.6zM9.5 15a2.6 2.6 0 0 0 2.5 2.4",
  settings: "M12 9a3 3 0 1 1 0 6a3 3 0 0 1 0-6zM19.4 13.5l1.6 1.2-1.8 3.2-1.9-.7a7.6 7.6 0 0 1-2.1 1.2L15 20.4h-3.6l-.3-2a7.6 7.6 0 0 1-2.1-1.2l-1.9.7-1.8-3.2 1.6-1.2a7.7 7.7 0 0 1 0-2.4L3.3 9.9l1.8-3.2 1.9.7A7.6 7.6 0 0 1 9.1 6.2l.3-2H13l.3 2a7.6 7.6 0 0 1 2.1 1.2l1.9-.7 1.8 3.2-1.6 1.2a7.7 7.7 0 0 1 0 2.4z",
  more: "M5.5 12h.01M12 12h.01M18.5 12h.01",
  signout: "M14 4h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4M10 16l-4-4 4-4M6 12h10",
  close: "M6 6l12 12M18 6L6 18",
  plus: "M12 5v14M5 12h14",
  chevron: "M9 5l7 7-7 7",
  warning: "M12 4l9 16H3zM12 10v4.5M12 17.5h.01",
};

export type IconName = keyof typeof PATHS;

export function Icon({ name, size = 22, className = "" }: { name: IconName; size?: number; className?: string }) {
  const heavy = name === "more" || name === "log";
  return (
    <svg className={`icon ${className}`} width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth={heavy ? 2.6 : 1.8} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      <path d={PATHS[name]} />
    </svg>
  );
}
