export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function messageFrom(body: unknown, status: number): string {
  const d = (body as { detail?: unknown })?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d.length) {
    const first = d[0] as { loc?: string[]; msg?: string };
    const field = first.loc?.slice(-1)[0]?.replace(/_/g, " ");
    return `${field ? field + ": " : ""}${first.msg ?? "Invalid value"}`;
  }
  return `Request failed (${status})`;
}

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown; form?: FormData } = {}): Promise<T> {
  const headers: Record<string, string> = { "X-Requested-With": "TrainingHub" };
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  const res = await fetch(path, { method: opts.method ?? (body ? "POST" : "GET"), headers, body, credentials: "same-origin" });
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/api/auth/")) window.dispatchEvent(new Event("th:unauthorized"));
    throw new ApiError(res.status, messageFrom(data, res.status));
  }
  return data as T;
}

export const fmt = {
  date: (iso: string, opts: Intl.DateTimeFormatOptions = { weekday: "short", month: "short", day: "numeric" }) =>
    new Date(iso + "T12:00:00").toLocaleDateString(undefined, opts),
  num: (n: number | null | undefined, d = 1) => (n === null || n === undefined ? "–" : Number(n.toFixed(d)).toString()),
  pace: (minPerMile: number | null | undefined) => {
    if (!minPerMile) return "–";
    const s = Math.round(minPerMile * 60);
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  },
  minutes: (m: number | null | undefined) => {
    if (m === null || m === undefined) return "–";
    const h = Math.floor(m / 60), mm = Math.round(m % 60);
    return h ? `${h}h ${mm}m` : `${mm} min`;
  },
};

/** Minutes from "52.5", "38:45" (mm:ss) or "1:05:30" (h:mm:ss). Returns null for blank, NaN for invalid. */
export function parseDuration(s: string): number | null {
  s = s.trim();
  if (!s) return null;
  if (s.includes(":")) {
    const p = s.split(":").map(Number);
    if (p.some((x) => Number.isNaN(x))) return NaN;
    if (p.length === 2) return p[0] + p[1] / 60;
    if (p.length === 3) return p[0] * 60 + p[1] + p[2] / 60;
    return NaN;
  }
  const n = Number(s);
  return Number.isNaN(n) || n < 0 ? NaN : n;
}

export const todayIso = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

export const SPORTS = ["Run", "Bike", "Swim", "Strength", "Cross-train", "Rest"] as const;
export const WORKOUT_TYPES = ["", "Easy", "Long", "Tempo", "Marathon pace", "Strides", "Recovery", "Race", "Brick", "Workout A", "Workout B", "Other"];
