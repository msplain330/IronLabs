import { FormEvent, useState } from "react";
import { api, fmt } from "../api";
import { useApi, useToast } from "../hooks";
import { Bar, Card, Chip, Empty, Field, Loading, Modal, Page, Toast } from "../ui";

type Shoe = { id: number; name: string; model: string; started_on: string | null; start_miles: number; retire_at: number; retired: boolean;
  total_miles: number; miles_left: number; status: string };
type Part = { id: number; component: string; model: string; installed_on: string | null; start_miles: number; replace_at: number | null;
  replace_by: string | null; notes: string; total_miles: number; miles_left: number | null; status: string };

export default function GearPage() {
  const shoes = useApi<Shoe[]>("/api/shoes");
  const parts = useApi<Part[]>("/api/bike-parts");
  const [shoeEdit, setShoeEdit] = useState<Partial<Shoe> | null>(null);
  const [partEdit, setPartEdit] = useState<Partial<Part> | null>(null);
  const toast = useToast();

  return (
    <Page title="Gear" subtitle="Miles add up automatically from your log. Name shoes like Strava does so imports land on them.">
      <Toast msg={toast.msg} />
      <Card title="Shoes" actions={<button className="btn small" onClick={() => setShoeEdit({ retire_at: 400, start_miles: 0 })}>+ Add shoe</button>}>
        {!shoes.data ? <Loading /> : shoes.data.length === 0 ? <Empty>No shoes yet.</Empty> : (
          <ul className="gear-list">
            {shoes.data.map((s) => (
              <li key={s.id} className={s.retired ? "rest" : ""}>
                <div className="row-between">
                  <div><strong>{s.name}</strong> <span className="muted small">{s.model !== s.name ? s.model : ""}</span></div>
                  <div className="row-gap"><Chip text={s.status} /><button className="btn ghost small" onClick={() => setShoeEdit(s)}>Edit</button></div>
                </div>
                <Bar value={s.total_miles} max={s.retire_at} />
                <div className="muted small">{fmt.num(s.total_miles)} of {s.retire_at} mi · {fmt.num(s.miles_left)} left</div>
              </li>
            ))}
          </ul>
        )}
      </Card>
      <Card title="Bike" actions={<button className="btn small" onClick={() => setPartEdit({ start_miles: 0 })}>+ Add part</button>}>
        <p className="muted small">Bike miles count from each part's install date. Set install dates when your bike arrives so gym rides don't count.</p>
        {!parts.data ? <Loading /> : (
          <ul className="gear-list">
            {parts.data.map((p) => (
              <li key={p.id}>
                <div className="row-between">
                  <div><strong>{p.component}</strong> <span className="muted small">{p.model}</span></div>
                  <div className="row-gap"><Chip text={p.status} /><button className="btn ghost small" onClick={() => setPartEdit(p)}>Edit</button></div>
                </div>
                {p.replace_at ? <><Bar value={p.total_miles} max={p.replace_at} />
                  <div className="muted small">{fmt.num(p.total_miles)} of {p.replace_at} mi{p.installed_on ? ` since ${fmt.date(p.installed_on, { month: "short", day: "numeric" })}` : ""}</div></>
                  : <div className="muted small">{p.replace_by ? `Replace by ${fmt.date(p.replace_by)}` : p.notes}</div>}
              </li>
            ))}
          </ul>
        )}
      </Card>
      {shoeEdit && <ShoeModal shoe={shoeEdit} onClose={() => setShoeEdit(null)} onSaved={(m) => { setShoeEdit(null); toast.ok(m); shoes.reload(); }} />}
      {partEdit && <PartModal part={partEdit} onClose={() => setPartEdit(null)} onSaved={(m) => { setPartEdit(null); toast.ok(m); parts.reload(); }} />}
    </Page>
  );
}

function ShoeModal({ shoe, onClose, onSaved }: { shoe: Partial<Shoe>; onClose: () => void; onSaved: (m: string) => void }) {
  const [f, setF] = useState({ name: shoe.name ?? "", model: shoe.model ?? "", started_on: shoe.started_on ?? "", start_miles: String(shoe.start_miles ?? 0),
    retire_at: String(shoe.retire_at ?? 400), retired: shoe.retired ?? false, make_default: !shoe.id });
  const [error, setError] = useState("");
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const body = { name: f.name, model: f.model, started_on: f.started_on || null, start_miles: Number(f.start_miles) || 0, retire_at: Number(f.retire_at), retired: f.retired };
    try {
      if (shoe.id) await api(`/api/shoes/${shoe.id}`, { method: "PUT", body });
      else await api(`/api/shoes?make_default=${f.make_default}`, { body });
      onSaved("Shoe saved.");
    } catch (err) { setError((err as Error).message); }
  };
  const del = async () => {
    if (!confirm(`Delete ${shoe.name}? Runs keep their miles but lose the shoe link.`)) return;
    await api(`/api/shoes/${shoe.id}`, { method: "DELETE" });
    onSaved("Shoe deleted.");
  };
  return (
    <Modal title={shoe.id ? "Edit shoe" : "Add shoe"} onClose={onClose}>
      <form className="form-grid" onSubmit={submit}>
        <Field label="Short name"><input required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="Pegasus blue" /></Field>
        <Field label="Brand & model" hint="Match the name in Strava"><input value={f.model} onChange={(e) => setF({ ...f, model: e.target.value })} /></Field>
        <Field label="Started on"><input type="date" value={f.started_on} onChange={(e) => setF({ ...f, started_on: e.target.value })} /></Field>
        <Field label="Miles already on them"><input inputMode="decimal" value={f.start_miles} onChange={(e) => setF({ ...f, start_miles: e.target.value })} /></Field>
        <Field label="Retire at (mi)" hint="300-500 is typical"><input inputMode="decimal" required value={f.retire_at} onChange={(e) => setF({ ...f, retire_at: e.target.value })} /></Field>
        <label className="check">{shoe.id
          ? <><input type="checkbox" checked={f.retired} onChange={(e) => setF({ ...f, retired: e.target.checked })} /> Retired</>
          : <><input type="checkbox" checked={f.make_default} onChange={(e) => setF({ ...f, make_default: e.target.checked })} /> Make default</>}</label>
        {error && <div className="error-box wide">{error}</div>}
        <div className="form-actions wide">
          {shoe.id && <button type="button" className="btn ghost danger" onClick={del}>Delete</button>}
          <button type="button" className="btn ghost" onClick={onClose}>Cancel</button><button className="btn primary">Save</button>
        </div>
      </form>
    </Modal>
  );
}

function PartModal({ part, onClose, onSaved }: { part: Partial<Part>; onClose: () => void; onSaved: (m: string) => void }) {
  const [f, setF] = useState({ component: part.component ?? "", model: part.model ?? "", installed_on: part.installed_on ?? "",
    start_miles: String(part.start_miles ?? 0), replace_at: part.replace_at?.toString() ?? "", replace_by: part.replace_by ?? "", notes: part.notes ?? "" });
  const [error, setError] = useState("");
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const body = { ...f, installed_on: f.installed_on || null, replace_by: f.replace_by || null, start_miles: Number(f.start_miles) || 0,
      replace_at: f.replace_at ? Number(f.replace_at) : null };
    try {
      await api(part.id ? `/api/bike-parts/${part.id}` : "/api/bike-parts", { method: part.id ? "PUT" : "POST", body });
      onSaved("Saved.");
    } catch (err) { setError((err as Error).message); }
  };
  const del = async () => {
    if (!confirm(`Delete ${part.component}?`)) return;
    await api(`/api/bike-parts/${part.id}`, { method: "DELETE" });
    onSaved("Deleted.");
  };
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  return (
    <Modal title={part.id ? `Edit ${part.component}` : "Add bike part"} onClose={onClose}>
      <form className="form-grid" onSubmit={submit}>
        <Field label="Component"><input required value={f.component} onChange={set("component")} /></Field>
        <Field label="Brand & model"><input value={f.model} onChange={set("model")} /></Field>
        <Field label="Installed on"><input type="date" value={f.installed_on} onChange={set("installed_on")} /></Field>
        <Field label="Starting miles"><input inputMode="decimal" value={f.start_miles} onChange={set("start_miles")} /></Field>
        <Field label="Replace at (mi)"><input inputMode="decimal" value={f.replace_at} onChange={set("replace_at")} /></Field>
        <Field label="Or replace by"><input type="date" value={f.replace_by} onChange={set("replace_by")} /></Field>
        <Field label="Notes" wide><input value={f.notes} onChange={set("notes")} /></Field>
        {error && <div className="error-box wide">{error}</div>}
        <div className="form-actions wide">
          {part.id && <button type="button" className="btn ghost danger" onClick={del}>Delete</button>}
          <button type="button" className="btn ghost" onClick={onClose}>Cancel</button><button className="btn primary">Save</button>
        </div>
      </form>
    </Modal>
  );
}
