import { FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import { api, fmt, parseDuration } from "../api";
import ActivityForm from "../components/ActivityForm";
import { useApi, useToast } from "../hooks";
import { Card, Chip, ErrorBox, Field, Loading, Modal, Page, Ring, Stat, Toast } from "../ui";
import { Icon } from "../icons";

const LEVEL_COLOR: Record<string, string> = { green: "var(--sys-green)", yellow: "var(--warn-ring)", red: "var(--sys-red)" };

type Day = { id: number; date: string; plan: string; week: number; phase: string; session: string; run_miles: number;
  swim_yd: number; bike_min: number; details: string; strength: string; focus: string };
type Rec = { date: string; recovery: number | null; hrv: number | null; resting_hr: number | null; sleep_hours: number | null;
  sleep_performance: number | null; strain: number | null; call: { level: string; text: string } | null; trend: string };
type Dash = {
  today: string; plan: string; today_session: Day | null; plan_starts: string | null; logged_today: any[];
  recovery_today: Rec | null; baselines: { hrv: number | null; resting_hr: number | null; sleep_hours: number | null };
  this_week: any; upcoming: Day[]; recent: any[]; days_to_marathon: number | null; days_to_ironman: number | null;
  paces: Record<string, string>; default_shoe_id: number | null; next_strength_workout: string; has_dates: boolean;
};

export default function TodayPage() {
  const { data: d, error, reload } = useApi<Dash>("/api/dashboard");
  const toast = useToast();
  const [logOpen, setLogOpen] = useState(false);

  if (error) return <Page title="Today"><ErrorBox error={error} /></Page>;
  if (!d) return <Page title="Today"><Loading /></Page>;
  const t = d.today_session;
  const w = d.this_week;

  return (
    <Page title="Today" subtitle={fmt.date(d.today, { weekday: "long", month: "long", day: "numeric" })}
      actions={<button className="btn primary" onClick={() => setLogOpen(true)}><Icon name="plus" size={18} />Log session</button>}>
      <Toast msg={toast.msg} />
      {!d.has_dates && (
        <Card className="callout">
          <strong>Set your race dates to build your plan.</strong>{" "}
          <Link to="/settings">Go to Settings</Link> to add your marathon and Ironman dates, or import your Google Sheet.
        </Card>
      )}
      <div className="grid two">
        <Card title={t ? `${t.plan === "marathon" ? "Marathon" : "Ironman"} · week ${t.week} · ${t.phase}` : "Today's session"}>
          {t ? (
            <>
              <div className="session-title">{t.session}{t.run_miles > 0 && <span className="pill">{fmt.num(t.run_miles)} mi</span>}</div>
              <p>{t.details}</p>
              {t.strength && <p className="muted">Strength: {t.strength}</p>}
              {t.focus && <p className="muted">Week focus: {t.focus}</p>}
              {d.logged_today.length > 0 && (
                <p className="logged-line">Logged: {d.logged_today.map((a) => `${a.sport}${a.distance_mi ? ` ${fmt.num(a.distance_mi, 2)} mi` : ""}`).join(", ")}</p>
              )}
              {(t.run_miles > 0 || /\d+(\.\d+)? mi/.test(t.details)) && (
                <PlannedRunForm planned={t.run_miles} defaultShoe={d.default_shoe_id}
                  onDone={(m) => { toast.ok(m); reload(); }} onError={toast.err} />
              )}
            </>
          ) : (
            <>
              {d.plan_starts ? <p>Your plan starts {fmt.date(d.plan_starts, { weekday: "long", month: "short", day: "numeric" })}.</p>
                : <p className="muted">Nothing planned today.</p>}
              {d.logged_today.length > 0 && (
                <p className="logged-line">Logged today: {d.logged_today.map((a) => `${a.sport}${a.distance_mi ? ` ${fmt.num(a.distance_mi, 2)} mi` : ""}`).join(", ")}</p>
              )}
            </>
          )}
        </Card>

        <Card title="Recovery" actions={<Link to="/recovery" className="small">History →</Link>}>
          {d.recovery_today ? (
            <>
              <div className="ring-row">
                <Ring value={d.recovery_today.recovery ?? 0} max={100} size={104} stroke={13} label="Recovery"
                  color={LEVEL_COLOR[d.recovery_today.call?.level ?? ""] ?? "var(--accent)"}>
                  <span className="ring-num">{fmt.num(d.recovery_today.recovery, 0)}<small>%</small></span>
                </Ring>
                <div className={`call ${d.recovery_today.call?.level ?? ""}`}>
                  <span className="call-label">Recovery</span>
                  <span>{d.recovery_today.call?.text}</span>
                </div>
              </div>
              <div className="stats">
                <Stat label="HRV" value={`${fmt.num(d.recovery_today.hrv, 0)} ms`} sub={d.baselines.hrv ? `30-day ${fmt.num(d.baselines.hrv, 0)}` : undefined} />
                <Stat label="Resting HR" value={fmt.num(d.recovery_today.resting_hr, 0)} sub={d.baselines.resting_hr ? `30-day ${fmt.num(d.baselines.resting_hr, 0)}` : undefined} />
                <Stat label="Sleep" value={`${fmt.num(d.recovery_today.sleep_hours)} h`} sub={d.recovery_today.sleep_performance ? `${fmt.num(d.recovery_today.sleep_performance, 0)}% perf.` : undefined} />
              </div>
              {d.recovery_today.trend && <p className="trend"><Icon name="warning" size={16} /> {d.recovery_today.trend}</p>}
            </>
          ) : <p className="muted">No recovery data for today. Connect WHOOP in <Link to="/settings">Settings</Link> or add it on the <Link to="/recovery">Recovery</Link> page.</p>}
        </Card>

        <Card title={w ? `This week (week ${w.week})` : "This week"} actions={<Link to="/weekly" className="small">All weeks →</Link>}>
          {w ? (
            <>
              <WeekRings w={w} marathon={d.plan === "marathon"} />
              <div className="stats">
                <Stat label="Strength" value={w.strength_sessions} />
                <Stat label="Load" value={<Chip text={w.load_check || "—"} />} />
              </div>
            </>
          ) : <p className="muted">No plan week in progress.</p>}
        </Card>

        <Card title="Countdown & paces">
          {(d.days_to_marathon !== null || d.days_to_ironman !== null) && (
            <div className="countdown">
              {d.days_to_marathon !== null && <div><span className="count-num move">{d.days_to_marathon}</span><span className="count-label">days to marathon</span></div>}
              {d.days_to_ironman !== null && <div><span className="count-num stand">{d.days_to_ironman}</span><span className="count-label">days to Ironman</span></div>}
            </div>
          )}
          <div className="paces">
            <div><span className="pace-label">Easy</span><span className="pace-val">{d.paces.easy}</span></div>
            <div><span className="pace-label">Long</span><span className="pace-val">{d.paces.long}</span></div>
            <div><span className="pace-label">Marathon</span><span className="pace-val">{d.paces.marathon_pace}</span></div>
            <div><span className="pace-label">Tempo</span><span className="pace-val">{d.paces.tempo}</span></div>
          </div>
          <p className="muted small">Per mile, from your {d.paces.basis_source}. Next strength: Workout {d.next_strength_workout} · <Link to="/strength">open</Link></p>
        </Card>
      </div>

      <Card title="Next 7 days" actions={<Link to="/plan" className="small">Full plan →</Link>}>
        {d.upcoming.length ? (
          <ul className="day-list">
            {d.upcoming.map((u) => (
              <li key={u.id} className={u.session === "Rest" ? "rest" : ""}>
                <span className="day-date">{fmt.date(u.date)}</span>
                <span className="day-session">{u.session}{u.run_miles > 0 && u.plan === "marathon" ? ` · ${fmt.num(u.run_miles)} mi` : ""}</span>
                <span className="day-details muted">{u.details}</span>
              </li>
            ))}
          </ul>
        ) : <p className="muted">Nothing scheduled.</p>}
      </Card>

      {logOpen && (
        <Modal title="Log a session" onClose={() => setLogOpen(false)}>
          <ActivityForm defaultShoe={d.default_shoe_id} onCancel={() => setLogOpen(false)}
            onSaved={(m) => { setLogOpen(false); toast.ok(m); reload(); }} />
        </Modal>
      )}
    </Page>
  );
}

function PlannedRunForm({ planned, defaultShoe, onDone, onError }: { planned: number; defaultShoe: number | null;
  onDone: (m: string) => void; onError: (m: string) => void }) {
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ distance: "", duration: "", avg_hr: "", legs: "", rpe: "" });
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  if (!open) return <button className="btn primary" onClick={() => setOpen(true)}>Log this run</button>;
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const duration = parseDuration(f.duration);
    if (Number.isNaN(duration)) return onError("Enter the time as minutes or h:mm:ss.");
    setBusy(true);
    try {
      const n = (s: string) => (s.trim() ? Number(s) : null);
      const r = await api<{ activity: { distance_mi: number }; duplicate_warning: boolean }>("/api/log-planned-run", {
        body: { distance_mi: n(f.distance), duration_min: duration, avg_hr: n(f.avg_hr), legs: n(f.legs), rpe: n(f.rpe), shoe_id: defaultShoe },
      });
      onDone(`Logged ${fmt.num(r.activity.distance_mi, 2)} mi.` + (r.duplicate_warning ? " You already had a run today." : ""));
      setOpen(false);
    } catch (err) {
      onError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <form className="form-grid compact" onSubmit={submit}>
      <Field label="Miles" hint={`Plan: ${fmt.num(planned)}`}><input inputMode="decimal" value={f.distance} onChange={set("distance")} placeholder={String(planned || "")} /></Field>
      <Field label="Time" hint="min or h:mm:ss"><input value={f.duration} onChange={set("duration")} placeholder="58:00" /></Field>
      <Field label="Avg HR"><input inputMode="numeric" value={f.avg_hr} onChange={set("avg_hr")} /></Field>
      <Field label="Legs 1-5"><input inputMode="numeric" value={f.legs} onChange={set("legs")} /></Field>
      <Field label="Effort 1-10"><input inputMode="numeric" value={f.rpe} onChange={set("rpe")} /></Field>
      <div className="form-actions wide">
        <button type="button" className="btn ghost" onClick={() => setOpen(false)}>Cancel</button>
        <button className="btn primary" disabled={busy}>Save run</button>
      </div>
    </form>
  );
}

function WeekRings({ w, marathon }: { w: any; marathon: boolean }) {
  const [done, plan, unit] = marathon ? [w.run_mi, w.planned_run_mi, "mi"] : [w.hours, w.planned_hours, "h"];
  return (
    <div className="ring-row">
      <div className="ring-stack">
        <Ring value={done} max={plan} size={104} stroke={13} color="var(--ring-move)" label={marathon ? "Run miles" : "Hours"} />
        <div className="ring-inner"><Ring value={w.longest_run_mi} max={w.planned_long_mi} size={74} stroke={13} color="var(--ring-exercise)" label="Long run" /></div>
      </div>
      <dl className="ring-legend">
        <div><dt><i className="dot move" />{marathon ? "Run" : "Training"}</dt><dd className="move">{fmt.num(done)}<span>/{fmt.num(plan)} {unit}</span></dd></div>
        <div><dt><i className="dot exercise" />Long run</dt><dd className="exercise">{fmt.num(w.longest_run_mi)}<span>/{fmt.num(w.planned_long_mi)} mi</span></dd></div>
      </dl>
    </div>
  );
}
