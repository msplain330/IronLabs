import { FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import { api, fmt, todayIso } from "../api";
import { useApi, useToast } from "../hooks";
import { Card, Empty, Field, Loading, Modal, Page, Stat, Toast } from "../ui";

export default function RecoveryPage() {
  const { data, reload } = useApi<{ rows: any[]; baselines: any }>("/api/recovery?days=120");
  const [open, setOpen] = useState(false);
  const toast = useToast();
  return (
    <Page title="Recovery" subtitle="Green 67%+: train as planned · Yellow 34-66%: keep easy days easy · Red: swap hard sessions for easy or rest."
      actions={<button className="btn" onClick={() => setOpen(true)}>+ Add manually</button>}>
      <Toast msg={toast.msg} />
      {data && (
        <Card title="30-day baselines">
          <div className="stats">
            <Stat label="HRV" value={`${fmt.num(data.baselines.hrv, 0)} ms`} />
            <Stat label="Resting HR" value={fmt.num(data.baselines.resting_hr, 0)} />
            <Stat label="Sleep" value={`${fmt.num(data.baselines.sleep_hours)} h`} />
          </div>
        </Card>
      )}
      {!data ? <Loading /> : data.rows.length === 0 ? (
        <Empty>No recovery data yet. Connect WHOOP in <Link to="/settings">Settings</Link>, or add days manually.</Empty>
      ) : (
        <Card>
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Date</th><th className="num">Recovery</th><th className="num">HRV</th><th className="num">RHR</th><th className="num">Sleep h</th>
                <th className="num hide-sm">Need h</th><th className="num hide-sm">Sleep %</th><th className="num">Strain</th><th className="num hide-sm">HRV 7d</th><th className="num hide-sm">RHR 7d</th><th>Call</th><th className="hide-sm">Trend</th></tr></thead>
              <tbody>{data.rows.map((r) => (
                <tr key={r.id}>
                  <td className="nowrap">{fmt.date(r.date)}</td>
                  <td className={`num rec ${r.call?.level ?? ""}`}>{r.recovery !== null ? `${Math.round(r.recovery)}%` : ""}</td>
                  <td className="num">{r.hrv ?? ""}</td><td className="num">{r.resting_hr ?? ""}</td><td className="num">{r.sleep_hours ?? ""}</td>
                  <td className="num hide-sm">{r.sleep_need_hours ?? ""}</td><td className="num hide-sm">{r.sleep_performance ?? ""}</td>
                  <td className="num">{r.strain ?? ""}</td><td className="num hide-sm">{r.hrv_7d ?? ""}</td><td className="num hide-sm">{r.rhr_7d ?? ""}</td>
                  <td className="small">{r.call?.text.split(":")[0]}</td><td className="small trend-cell hide-sm">{r.trend}</td>
                </tr>))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
      {open && <RecoveryModal onClose={() => setOpen(false)} onSaved={() => { setOpen(false); toast.ok("Saved."); reload(); }} />}
    </Page>
  );
}

function RecoveryModal({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState({ date: todayIso(), recovery: "", hrv: "", resting_hr: "", sleep_hours: "", strain: "" });
  const [error, setError] = useState("");
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const n = (v: string) => (v.trim() ? Number(v) : null);
    try {
      await api("/api/recovery", { method: "PUT", body: { date: f.date, recovery: n(f.recovery), hrv: n(f.hrv), resting_hr: n(f.resting_hr), sleep_hours: n(f.sleep_hours), strain: n(f.strain) } });
      onSaved();
    } catch (err) { setError((err as Error).message); }
  };
  return (
    <Modal title="Add recovery day" onClose={onClose}>
      <form className="form-grid" onSubmit={submit}>
        <Field label="Date"><input type="date" required value={f.date} onChange={set("date")} /></Field>
        <Field label="Recovery %"><input inputMode="decimal" value={f.recovery} onChange={set("recovery")} /></Field>
        <Field label="HRV (ms)"><input inputMode="decimal" value={f.hrv} onChange={set("hrv")} /></Field>
        <Field label="Resting HR"><input inputMode="decimal" value={f.resting_hr} onChange={set("resting_hr")} /></Field>
        <Field label="Hours asleep"><input inputMode="decimal" value={f.sleep_hours} onChange={set("sleep_hours")} /></Field>
        <Field label="Day strain"><input inputMode="decimal" value={f.strain} onChange={set("strain")} /></Field>
        {error && <div className="error-box wide">{error}</div>}
        <div className="form-actions wide"><button type="button" className="btn ghost" onClick={onClose}>Cancel</button><button className="btn primary">Save</button></div>
      </form>
    </Modal>
  );
}
