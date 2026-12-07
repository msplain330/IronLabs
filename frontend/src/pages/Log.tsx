import { useState } from "react";
import { api, fmt, SPORTS } from "../api";
import ActivityForm, { Activity } from "../components/ActivityForm";
import { useApi, useToast } from "../hooks";
import { Card, Empty, ErrorBox, Loading, Modal, Page, Toast } from "../ui";

type Row = Activity & { id: number; shoe_name: string; pace: string; source: string; whoop_strain: number | null };

export default function LogPage() {
  const [sport, setSport] = useState("");
  const { data, error, reload } = useApi<Row[]>(`/api/activities?limit=300${sport ? `&sport=${sport}` : ""}`);
  const dash = useApi<{ default_shoe_id: number | null }>("/api/dashboard");
  const [edit, setEdit] = useState<Partial<Row> | null>(null);
  const toast = useToast();

  const remove = async (r: Row) => {
    if (!confirm(`Delete ${r.sport} on ${fmt.date(r.date)}?`)) return;
    try {
      await api(`/api/activities/${r.id}`, { method: "DELETE" });
      toast.ok("Deleted.");
      reload();
    } catch (e) { toast.err((e as Error).message); }
  };

  return (
    <Page title="Training log" actions={<button className="btn primary" onClick={() => setEdit({})}>+ Log session</button>}>
      <Toast msg={toast.msg} />
      <div className="filters">
        {["", ...SPORTS].map((s) => (
          <button key={s} className={`chip-btn ${sport === s ? "on" : ""}`} onClick={() => setSport(s)}>{s || "All"}</button>
        ))}
      </div>
      <ErrorBox error={error} />
      {!data ? <Loading /> : data.length === 0 ? <Empty>No sessions yet. Log one, connect Strava/WHOOP, or import your Google Sheet in Settings.</Empty> : (
        <Card>
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Date</th><th>Sport</th><th>Type</th><th className="num">Miles</th><th className="num">Time</th><th className="num">Pace</th>
                <th className="hide-sm">Shoe</th><th className="num hide-sm">HR</th><th className="num hide-sm">Legs</th><th className="num hide-sm">Strain</th><th className="hide-sm">Notes</th><th /></tr></thead>
              <tbody>
                {data.map((r) => (
                  <tr key={r.id}>
                    <td>{fmt.date(r.date, { month: "short", day: "numeric" })}</td>
                    <td>{r.sport}{r.source !== "manual" && <span className="src">{r.source}</span>}</td>
                    <td>{r.workout_type}</td>
                    <td className="num">{r.distance_mi !== null ? fmt.num(r.distance_mi, 2) : ""}</td>
                    <td className="num">{r.duration_min !== null ? fmt.minutes(r.duration_min) : ""}</td>
                    <td className="num">{r.pace}</td>
                    <td className="hide-sm">{r.shoe_name}</td>
                    <td className="num hide-sm">{r.avg_hr ?? ""}</td>
                    <td className="num hide-sm">{r.legs ?? ""}</td>
                    <td className="num hide-sm">{r.whoop_strain ?? ""}</td>
                    <td className="hide-sm notes-cell">{r.notes}</td>
                    <td className="row-actions">
                      <button className="btn ghost small" onClick={() => setEdit(r)}>Edit</button>
                      <button className="btn ghost small danger" onClick={() => remove(r)}>Delete</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
      {edit && (
        <Modal title={edit.id ? "Edit session" : "Log a session"} onClose={() => setEdit(null)}>
          <ActivityForm initial={edit} defaultShoe={dash.data?.default_shoe_id} onCancel={() => setEdit(null)}
            onSaved={(m) => { setEdit(null); toast.ok(m); reload(); }} />
        </Modal>
      )}
    </Page>
  );
}
