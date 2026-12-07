import { FormEvent, useState } from "react";
import { api, fmt, parseDuration, todayIso } from "../api";
import { useApi, useToast } from "../hooks";
import { Card, Empty, Field, Loading, Modal, Page, Toast } from "../ui";

export default function FuelingPage() {
  const { data, reload } = useApi<any[]>("/api/fueling");
  const [open, setOpen] = useState<any | null>(null);
  const toast = useToast();
  return (
    <Page title="Fueling" subtitle="Practice race nutrition on long runs and rides. Change one thing at a time."
      actions={<button className="btn primary" onClick={() => setOpen({})}>+ Add entry</button>}>
      <Toast msg={toast.msg} />
      <Card title="Starting targets">
        <ul className="plain">
          <li><strong>Marathon:</strong> 30-60 g carbs per hour from about 30-45 min in (a gel is ~20-25 g). Drink to thirst, more in heat.</li>
          <li><strong>Ironman bike:</strong> build toward 60-90 g carbs per hour plus roughly 300-600+ mg sodium per hour (more if you're a salty sweater).</li>
          <li className="muted">Adjust to what your stomach tolerates. Stomach and energy: 1 = bad, 5 = great.</li>
        </ul>
      </Card>
      {!data ? <Loading /> : data.length === 0 ? <Empty>No entries yet.</Empty> : (
        <Card>
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Date</th><th>Session</th><th className="num">Mi</th><th className="num">Time</th><th>Before</th><th className="num">Carbs</th>
                <th className="num">g/hr</th><th className="num">Fluid oz</th><th className="num">Na mg</th><th>Products</th><th className="num">Stomach</th><th className="num">Energy</th><th /></tr></thead>
              <tbody>{data.map((f) => (
                <tr key={f.id}>
                  <td className="nowrap">{fmt.date(f.date, { month: "short", day: "numeric" })}</td><td>{f.session}</td>
                  <td className="num">{f.distance_mi ?? ""}</td><td className="num">{f.duration_min ? fmt.minutes(f.duration_min) : ""}</td>
                  <td>{f.pre_food}</td><td className="num">{f.carbs_g ?? ""}</td><td className="num"><strong>{f.carbs_per_hour ?? ""}</strong></td>
                  <td className="num">{f.fluids_oz ?? ""}</td><td className="num">{f.sodium_mg ?? ""}</td><td>{f.products}</td>
                  <td className="num">{f.stomach ?? ""}</td><td className="num">{f.energy ?? ""}</td>
                  <td><button className="btn ghost small" onClick={() => setOpen(f)}>Edit</button></td>
                </tr>))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
      {open && <FuelModal entry={open} onClose={() => setOpen(null)} onSaved={(m) => { setOpen(null); toast.ok(m); reload(); }} />}
    </Page>
  );
}

function FuelModal({ entry, onClose, onSaved }: { entry: any; onClose: () => void; onSaved: (m: string) => void }) {
  const s = (v: any) => (v === null || v === undefined ? "" : String(v));
  const [f, setF] = useState({ date: entry.date ?? todayIso(), session: entry.session ?? "Long run", distance_mi: s(entry.distance_mi),
    duration: s(entry.duration_min), pre_food: s(entry.pre_food), carbs_g: s(entry.carbs_g), fluids_oz: s(entry.fluids_oz),
    sodium_mg: s(entry.sodium_mg), products: s(entry.products), stomach: s(entry.stomach), energy: s(entry.energy), notes: s(entry.notes) });
  const [error, setError] = useState("");
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const n = (v: string) => (v.trim() ? Number(v) : null);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const duration = parseDuration(f.duration);
    if (Number.isNaN(duration)) return setError("Duration should be minutes or h:mm:ss.");
    const body = { date: f.date, session: f.session, distance_mi: n(f.distance_mi), duration_min: duration, pre_food: f.pre_food, carbs_g: n(f.carbs_g),
      fluids_oz: n(f.fluids_oz), sodium_mg: n(f.sodium_mg), products: f.products, stomach: n(f.stomach), energy: n(f.energy), notes: f.notes };
    try {
      await api(entry.id ? `/api/fueling/${entry.id}` : "/api/fueling", { method: entry.id ? "PUT" : "POST", body });
      onSaved("Saved.");
    } catch (err) { setError((err as Error).message); }
  };
  const del = async () => {
    if (!confirm("Delete this entry?")) return;
    await api(`/api/fueling/${entry.id}`, { method: "DELETE" });
    onSaved("Deleted.");
  };
  return (
    <Modal title={entry.id ? "Edit fueling entry" : "Add fueling entry"} onClose={onClose}>
      <form className="form-grid" onSubmit={submit}>
        <Field label="Date"><input type="date" required value={f.date} onChange={set("date")} /></Field>
        <Field label="Session"><select value={f.session} onChange={set("session")}>{["Long run", "Long ride", "Brick", "Race", "Other"].map((x) => <option key={x}>{x}</option>)}</select></Field>
        <Field label="Distance (mi)"><input inputMode="decimal" value={f.distance_mi} onChange={set("distance_mi")} /></Field>
        <Field label="Duration" hint="min or h:mm:ss"><input value={f.duration} onChange={set("duration")} /></Field>
        <Field label="Before (food & timing)" wide><input value={f.pre_food} onChange={set("pre_food")} placeholder="Toast + banana 90 min before" /></Field>
        <Field label="Carbs during (g)"><input inputMode="decimal" value={f.carbs_g} onChange={set("carbs_g")} /></Field>
        <Field label="Fluids (oz)"><input inputMode="decimal" value={f.fluids_oz} onChange={set("fluids_oz")} /></Field>
        <Field label="Sodium (mg)"><input inputMode="decimal" value={f.sodium_mg} onChange={set("sodium_mg")} /></Field>
        <Field label="Products" wide><input value={f.products} onChange={set("products")} placeholder="1 gel at 40 min" /></Field>
        <Field label="Stomach (1-5)"><input inputMode="numeric" value={f.stomach} onChange={set("stomach")} /></Field>
        <Field label="Energy (1-5)"><input inputMode="numeric" value={f.energy} onChange={set("energy")} /></Field>
        <Field label="Notes" wide><input value={f.notes} onChange={set("notes")} /></Field>
        {error && <div className="error-box wide">{error}</div>}
        <div className="form-actions wide">
          {entry.id && <button type="button" className="btn ghost danger" onClick={del}>Delete</button>}
          <button type="button" className="btn ghost" onClick={onClose}>Cancel</button><button className="btn primary">Save</button>
        </div>
      </form>
    </Modal>
  );
}
