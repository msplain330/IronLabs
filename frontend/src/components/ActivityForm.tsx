import { FormEvent, useState } from "react";
import { api, parseDuration, SPORTS, todayIso, WORKOUT_TYPES } from "../api";
import { useApi } from "../hooks";
import { Field } from "../ui";

export type Activity = {
  id?: number; date: string; sport: string; workout_type: string; distance_mi: number | null; duration_min: number | null;
  shoe_id: number | null; rpe: number | null; avg_hr: number | null; legs: number | null; notes: string;
};
type Shoe = { id: number; name: string; retired: boolean };

const numOrNull = (s: string) => (s.trim() === "" ? null : Number(s));
const dur = (m: number | null) => (m === null || m === undefined ? "" : String(Math.round(m * 10) / 10));

export default function ActivityForm({ initial, defaultShoe, onSaved, onCancel }: {
  initial?: Partial<Activity>; defaultShoe?: number | null; onSaved: (msg: string) => void; onCancel?: () => void;
}) {
  const shoes = useApi<Shoe[]>("/api/shoes");
  const [f, setF] = useState({
    date: initial?.date ?? todayIso(), sport: initial?.sport ?? "Run", workout_type: initial?.workout_type ?? "",
    distance_mi: initial?.distance_mi?.toString() ?? "", duration: dur(initial?.duration_min ?? null),
    shoe_id: (initial?.shoe_id ?? defaultShoe ?? "")?.toString(), rpe: initial?.rpe?.toString() ?? "",
    avg_hr: initial?.avg_hr?.toString() ?? "", legs: initial?.legs?.toString() ?? "", notes: initial?.notes ?? "",
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const duration = parseDuration(f.duration);
    if (Number.isNaN(duration)) return setError("Enter the time as minutes (52.5) or h:mm:ss (1:05:30).");
    const body = {
      date: f.date, sport: f.sport, workout_type: f.workout_type, distance_mi: numOrNull(f.distance_mi), duration_min: duration,
      shoe_id: f.sport === "Run" && f.shoe_id ? Number(f.shoe_id) : null, rpe: numOrNull(f.rpe), avg_hr: numOrNull(f.avg_hr),
      legs: numOrNull(f.legs), notes: f.notes,
    };
    setBusy(true);
    setError("");
    try {
      const r = initial?.id
        ? await api(`/api/activities/${initial.id}`, { method: "PUT", body })
        : await api<{ duplicate_warning: boolean }>("/api/activities", { body });
      onSaved(initial?.id ? "Saved." : `Logged ${f.sport}${body.distance_mi ? ` ${body.distance_mi} mi` : ""}.` +
        (r?.duplicate_warning ? " Note: you already had a matching session that day." : ""));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="form-grid">
      <Field label="Date"><input type="date" required value={f.date} onChange={set("date")} /></Field>
      <Field label="Sport">
        <select value={f.sport} onChange={set("sport")}>{SPORTS.map((s) => <option key={s}>{s}</option>)}</select>
      </Field>
      <Field label="Type">
        <select value={f.workout_type} onChange={set("workout_type")}>{WORKOUT_TYPES.map((s) => <option key={s} value={s}>{s || "—"}</option>)}</select>
      </Field>
      <Field label="Distance (mi)" hint={f.sport === "Swim" ? "1,000 yd = 0.57 mi" : undefined}>
        <input inputMode="decimal" value={f.distance_mi} onChange={set("distance_mi")} required={f.sport === "Run"} placeholder="3.1" />
      </Field>
      <Field label="Duration" hint="Minutes or h:mm:ss">
        <input value={f.duration} onChange={set("duration")} placeholder="38:45" />
      </Field>
      {f.sport === "Run" && (
        <Field label="Shoe">
          <select value={f.shoe_id} onChange={set("shoe_id")}>
            <option value="">—</option>
            {shoes.data?.filter((s) => !s.retired || String(s.id) === f.shoe_id).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </Field>
      )}
      <Field label="Effort (1-10)"><input inputMode="numeric" value={f.rpe} onChange={set("rpe")} placeholder="4" /></Field>
      <Field label="Avg HR"><input inputMode="numeric" value={f.avg_hr} onChange={set("avg_hr")} placeholder="bpm" /></Field>
      <Field label="Legs (1-5)" hint="1 dead · 5 fresh"><input inputMode="numeric" value={f.legs} onChange={set("legs")} /></Field>
      <Field label="Notes" wide><input value={f.notes} onChange={set("notes")} /></Field>
      {error && <div className="error-box wide">{error}</div>}
      <div className="form-actions wide">
        {onCancel && <button type="button" className="btn ghost" onClick={onCancel}>Cancel</button>}
        <button className="btn primary" disabled={busy}>{busy ? "Saving…" : initial?.id ? "Save" : "Log session"}</button>
      </div>
    </form>
  );
}
