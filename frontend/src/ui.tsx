import { ReactNode, useEffect } from "react";
import { Icon } from "./icons";

export function Card({ title, actions, children, className = "" }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <header className="card-head">
          {title && <h2>{title}</h2>}
          {actions && <div className="card-actions">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

export function Page({ title, subtitle, actions, children }: { title: string; subtitle?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  useEffect(() => { document.title = `${title} · Training Hub`; }, [title]);
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>{title}</h1>
          {subtitle && <p className="muted">{subtitle}</p>}
        </div>
        {actions && <div className="page-actions">{actions}</div>}
      </div>
      {children}
    </div>
  );
}

export function Field({ label, hint, children, wide }: { label: string; hint?: ReactNode; children: ReactNode; wide?: boolean }) {
  return (
    <label className={`field ${wide ? "wide" : ""}`}>
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  );
}

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={title}>
        <div className="grabber" aria-hidden="true" />
        <header className="modal-head">
          <h2>{title}</h2>
          <button className="btn icon round" onClick={onClose} aria-label="Close"><Icon name="close" size={16} /></button>
        </header>
        {children}
      </div>
    </div>
  );
}

const CHIP: Record<string, string> = {
  Done: "good", OK: "good", Good: "good", green: "good",
  Partial: "warn", "Replace soon": "warn", "Check soon": "warn", "Over plan": "warn", yellow: "warn",
  Missed: "bad", Retire: "bad", Replace: "bad", red: "bad", Retired: "muted",
};

export function Chip({ text, kind }: { text: string; kind?: string }) {
  if (!text) return null;
  const k = kind ?? CHIP[text] ?? (text.startsWith("Caution") ? "warn" : text.startsWith("High") ? "bad" : "neutral");
  return <span className={`chip ${k}`}>{text}</span>;
}

export function Bar({ value, max, kind }: { value: number; max: number; kind?: string }) {
  const pct = max > 0 ? Math.min(100, (value / max) * 100) : 0;
  const k = kind ?? (pct >= 100 ? "bad" : pct >= 80 ? "warn" : "good");
  return (
    <div className="bar" role="progressbar" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100}>
      <div className={`bar-fill ${k}`} style={{ width: `${pct}%` }} />
    </div>
  );
}

export function Toast({ msg }: { msg: { text: string; kind: "ok" | "err" } | null }) {
  if (!msg) return null;
  return <div className={`toast ${msg.kind}`} role="status">{msg.text}</div>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}

export function Stat({ label, value, sub }: { label: string; value: ReactNode; sub?: ReactNode }) {
  return (
    <div className="stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {sub && <div className="stat-sub">{sub}</div>}
    </div>
  );
}

export function Loading() {
  return <div className="loading" aria-label="Loading"><span /><span /><span /></div>;
}

export function ErrorBox({ error }: { error: string }) {
  return error ? <div className="error-box">{error}</div> : null;
}

/** Apple Fitness-style progress ring. Past 100% it laps once, like Activity rings. */
export function Ring({ value, max, color = "var(--ring-move)", size = 96, stroke = 12, children, label }: {
  value: number; max: number; color?: string; size?: number; stroke?: number; children?: ReactNode; label: string;
}) {
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const frac = max > 0 ? Math.max(0, value / max) : 0;
  const shown = Math.min(frac, 1.999);
  const arc = (len: number, extra = {}) => (
    <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeWidth={stroke} strokeLinecap="round"
      strokeDasharray={`${len * c} ${c}`} transform={`rotate(-90 ${size / 2} ${size / 2})`} {...extra} />
  );
  return (
    <div className="ring" style={{ width: size, height: size }} role="img" aria-label={`${label}: ${Math.round(frac * 100)}%`}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`}>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeOpacity={0.2} strokeWidth={stroke} />
        {shown > 0 && arc(Math.min(shown, 1), { className: "ring-arc" })}
        {shown > 1 && arc(shown - 1, { style: { filter: "brightness(1.2)" } })}
      </svg>
      {children && <div className="ring-center">{children}</div>}
    </div>
  );
}
