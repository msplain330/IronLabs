import { useEffect, useState } from "react";
import { api, fmt, parseDuration, todayIso } from "../api";
import { useApi, useToast } from "../hooks";
import { Card, ErrorBox, Field, Loading, Page, Toast } from "../ui";

type Ex = { exercise: string; sets: number; reps: string; last_weight: number | null; last_date: string | null };
type Row = Ex & { weight: string; reps_done: string; notes: string; include: boolean };

const GUIDE = [
  ["Foundation", "Weeks 1-5", "Tue A, Thu B · 2-3 sets, moderate weight, finish with 2-3 reps left."],
  ["Strength", "Weeks 6-10", "3 sets, heavier (6-8 reps on main lifts). Add pogo hops to A."],
  ["Taper", "Weeks 11-12", "Tuesday only, 2 sets, lighter. Nothing in the last 4 days."],
];

export default function StrengthPage() {
  const [workout, setWorkout] = useState<"A" | "B" | null>(null);
  const tpl = useApi<{ workout: "A" | "B"; exercises: Ex[] }>(`/api/strength/template${workout ? `?workout=${workout}` : ""}`);
  const hist = useApi<any[]>("/api/strength?limit=60");
  const [rows, setRows] = useState<Row[]>([]);
  const [date, setDate] = useState(todayIso());
  const [duration, setDuration] = useState("");
  const [busy, setBusy] = useState(false);
  const toast = useToast();

  useEffect(() => {
    if (tpl.data) setRows(tpl.data.exercises.map((e) => ({ ...e, weight: e.last_weight?.toString() ?? "", reps_done: "", notes: "", include: true })));
  }, [tpl.data]);

  const upd = (i: number, k: keyof Row, v: string | boolean) => setRows(rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)));
  const save = async () => {
    const dur = parseDuration(duration);
    if (Number.isNaN(dur)) return toast.err("Duration should be minutes or h:mm:ss.");
    const exercises = rows.filter((r) => r.include).map((r) => ({
      exercise: r.exercise, weight_lb: r.weight.trim() ? Number(r.weight) : null, sets: r.sets, reps: r.reps_done.trim() || r.reps, notes: r.notes,
    }));
    if (!exercises.length) return toast.err("Tick at least one exercise.");
    if (exercises.some((e) => e.weight_lb !== null && Number.isNaN(e.weight_lb))) return toast.err("Weights must be numbers.");
    setBusy(true);
    try {
      const r = await api<{ next_workout: "A" | "B"; saved: number }>("/api/strength", { body: { date, workout: tpl.data!.workout, duration_min: dur, exercises } });
      toast.ok(`Saved ${r.saved} exercises. Next up: Workout ${r.next_workout}.`);
      setWorkout(r.next_workout);
      setDuration("");
      hist.reload();
    } catch (e) { toast.err((e as Error).message); } finally { setBusy(false); }
  };

  const cur = tpl.data?.workout;
  return (
    <Page title="Strength" subtitle="Single-leg stability, calves, hips and core so you hold form late in races."
      actions={<div className="seg">
        <button className={cur === "A" ? "on" : ""} onClick={() => setWorkout("A")}>Workout A</button>
        <button className={cur === "B" ? "on" : ""} onClick={() => setWorkout("B")}>Workout B</button>
      </div>}>
      <Toast msg={toast.msg} />
      <ErrorBox error={tpl.error} />
      <Card title={cur ? `Workout ${cur}${cur === "A" ? " · Tuesday · single-leg strength" : " · Thursday · posterior chain & upper body"}` : "Workout"}>
        {!tpl.data ? <Loading /> : (
          <>
            <div className="form-grid compact">
              <Field label="Date"><input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></Field>
              <Field label="Duration" hint="optional"><input value={duration} onChange={(e) => setDuration(e.target.value)} placeholder="40" /></Field>
            </div>
            <div className="table-wrap">
              <table className="table">
                <thead><tr><th /><th>Exercise</th><th>Target</th><th className="num">Last (lb)</th><th>Weight today</th><th>Reps done</th><th className="hide-sm">Notes</th></tr></thead>
                <tbody>
                  {rows.map((r, i) => (
                    <tr key={r.exercise} className={r.include ? "" : "rest"}>
                      <td><input type="checkbox" checked={r.include} onChange={(e) => upd(i, "include", e.target.checked)} aria-label={`Include ${r.exercise}`} /></td>
                      <td>{r.exercise}</td>
                      <td className="nowrap">{r.sets} × {r.reps}</td>
                      <td className="num">{r.last_weight ?? "–"}</td>
                      <td><input className="mini" inputMode="decimal" value={r.weight} onChange={(e) => upd(i, "weight", e.target.value)} placeholder="BW" /></td>
                      <td><input className="mini" value={r.reps_done} onChange={(e) => upd(i, "reps_done", e.target.value)} placeholder={r.reps} /></td>
                      <td className="hide-sm"><input value={r.notes} onChange={(e) => upd(i, "notes", e.target.value)} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="muted small">Hit the top of the rep range on every set with clean form? Add about 5 lb next time. Untick anything you skipped.</p>
            <div className="form-actions"><button className="btn primary" disabled={busy} onClick={save}>Save workout</button></div>
          </>
        )}
      </Card>
      <div className="grid two">
        <Card title="Schedule by phase">
          <ul className="plain">{GUIDE.map(([p, w, t]) => <li key={p}><strong>{p}</strong> <span className="muted">{w}</span><br />{t}</li>)}</ul>
          <p className="muted small">Warm-up: 5 min easy cardio, leg swings, 10 glute bridges, 6 walking lunges per leg.</p>
        </Card>
        <Card title="Recent sets">
          {!hist.data ? <Loading /> : hist.data.length === 0 ? <p className="muted">Nothing logged yet.</p> : (
            <ul className="plain dense">
              {hist.data.slice(0, 16).map((s) => (
                <li key={s.id}><span className="muted">{fmt.date(s.date, { month: "short", day: "numeric" })}</span> {s.exercise}: {s.weight_lb ?? "BW"} lb · {s.sets ?? ""}×{s.reps}</li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </Page>
  );
}
