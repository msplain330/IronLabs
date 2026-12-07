import { FormEvent, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, fmt, todayIso } from "../api";
import type { Me } from "../App";
import { useApi, useToast } from "../hooks";
import { Card, Field, Loading, Modal, Page, Stat, Toast } from "../ui";

type Integrations = {
  whoop: { enabled: boolean; connected: boolean; last_sync_at: string | null; last_error: string };
  strava: { enabled: boolean; connected: boolean; last_sync_at: string | null; last_error: string };
  email: { enabled: boolean; weekly_email: boolean; to: string }; calendar_url: string;
};

const TZS = ["America/Chicago", "America/New_York", "America/Denver", "America/Phoenix", "America/Los_Angeles", "America/Anchorage",
  "Pacific/Honolulu", "Europe/London", "Europe/Berlin", "Asia/Tokyo", "Australia/Sydney", "UTC"];

export default function SettingsPage({ me, onMe, onLogout }: { me: Me; onMe: (m: Me) => void; onLogout: () => void }) {
  const prof = useApi<any>("/api/profile");
  const integ = useApi<Integrations>("/api/integrations");
  const shoes = useApi<any[]>("/api/shoes");
  const [params, setParams] = useSearchParams();
  const toast = useToast();
  const [f, setF] = useState<any>(null);
  const [busy, setBusy] = useState("");
  const [preview, setPreview] = useState<{ subject: string; html: string } | null>(null);

  useEffect(() => {
    if (prof.data) {
      const p = prof.data;
      const s = (v: any) => (v === null || v === undefined ? "" : String(v));
      setF({ name: p.name, timezone: p.timezone, marathon_date: s(p.marathon_date), ironman_date: s(p.ironman_date), half_time_min: s(p.half_time_min),
        tuneup_distance_mi: s(p.tuneup_distance_mi), tuneup_time_min: s(p.tuneup_time_min), easy_hr_ceiling: s(p.easy_hr_ceiling),
        weekly_email: p.weekly_email, default_shoe_id: s(p.default_shoe_id) });
    }
  }, [prof.data]);

  useEffect(() => {
    const c = params.get("connected"), e = params.get("error");
    if (c) toast.ok(`${c === "whoop" ? "WHOOP" : "Strava"} connected. Your data is syncing.`);
    if (e) toast.err(`Connection failed (${e}). ${params.get("detail") ?? ""}`);
    if (c || e) setParams({}, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const saveProfile = async (ev: FormEvent) => {
    ev.preventDefault();
    const n = (v: string) => (v.trim() ? Number(v) : null);
    setBusy("profile");
    try {
      const p = await api("/api/profile", { method: "PUT", body: {
        name: f.name, timezone: f.timezone, marathon_date: f.marathon_date || null, ironman_date: f.ironman_date || null,
        half_time_min: n(f.half_time_min) ?? 150, tuneup_distance_mi: n(f.tuneup_distance_mi), tuneup_time_min: n(f.tuneup_time_min),
        easy_hr_ceiling: n(f.easy_hr_ceiling), weekly_email: f.weekly_email, default_shoe_id: n(f.default_shoe_id) } });
      prof.setData(p);
      onMe({ ...me, name: f.name });
      toast.ok("Saved. Your plan is up to date.");
    } catch (e) { toast.err((e as Error).message); } finally { setBusy(""); }
  };

  const act = async (key: string, fn: () => Promise<string>) => {
    setBusy(key);
    try { toast.ok(await fn()); } catch (e) { toast.err((e as Error).message); } finally { setBusy(""); integ.reload(); }
  };

  const importSheet = async (file: File) => act("import", async () => {
    const form = new FormData();
    form.append("file", file);
    const r = await api<{ imported: Record<string, number> }>("/api/import/sheet", { form });
    prof.reload(); shoes.reload();
    const parts = Object.entries(r.imported).filter(([k, v]) => v && k !== "profile").map(([k, v]) => `${v} ${k.replace(/_/g, " ")}`);
    return (r.imported.profile ? "Updated race dates and paces. " : "") + (parts.length ? `Imported ${parts.join(", ")}.` : "No new rows to import.");
  });

  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const p = prof.data;

  return (
    <Page title="Settings">
      <Toast msg={toast.msg} />
      {!f || !p ? <Loading /> : (
        <form onSubmit={saveProfile}>
          <Card title="Races & profile" actions={<button className="btn primary" disabled={busy === "profile"}>Save</button>}>
            <div className="form-grid">
              <Field label="Name"><input value={f.name} onChange={set("name")} /></Field>
              <Field label="Time zone"><select value={f.timezone} onChange={set("timezone")}>
                {[...new Set([f.timezone, ...TZS])].map((t) => <option key={t}>{t}</option>)}</select></Field>
              <Field label="Marathon date" hint="Your 12-week plan ends on this day."><input type="date" value={f.marathon_date} onChange={set("marathon_date")} /></Field>
              <Field label="Ironman date" hint="40-week plan; starts after the marathon."><input type="date" value={f.ironman_date} onChange={set("ironman_date")} /></Field>
              <Field label="Recent half marathon (minutes)" hint="2:30:00 = 150"><input inputMode="decimal" value={f.half_time_min} onChange={set("half_time_min")} /></Field>
              <Field label="Easy-run HR ceiling (bpm)" hint="Top of your WHOOP Zone 2"><input inputMode="numeric" value={f.easy_hr_ceiling} onChange={set("easy_hr_ceiling")} /></Field>
              <Field label="Tune-up race distance (mi)" hint="13.1 half · 6.2 10K"><input inputMode="decimal" value={f.tuneup_distance_mi} onChange={set("tuneup_distance_mi")} /></Field>
              <Field label="Tune-up race time (minutes)" hint="Paces switch to this result"><input inputMode="decimal" value={f.tuneup_time_min} onChange={set("tuneup_time_min")} /></Field>
              <Field label="Default shoe"><select value={f.default_shoe_id} onChange={set("default_shoe_id")}>
                <option value="">—</option>{shoes.data?.filter((s) => !s.retired).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Field>
              <label className="check"><input type="checkbox" checked={f.weekly_email} onChange={(e) => setF({ ...f, weekly_email: e.target.checked })} /> Weekly email on Sundays</label>
            </div>
            <div className="stats">
              <Stat label="Half pace" value={p.paces.half_pace} /><Stat label="Predicted marathon" value={p.paces.predicted_marathon} />
              <Stat label="Marathon pace" value={p.paces.marathon_pace} /><Stat label="Easy" value={p.paces.easy} />
            </div>
          </Card>
        </form>
      )}

      <Card title="Connections">
        {!integ.data ? <Loading /> : (["whoop", "strava"] as const).map((prov) => {
          const c = integ.data![prov];
          const name = prov === "whoop" ? "WHOOP" : "Strava";
          return (
            <div key={prov} className="conn">
              <div>
                <strong>{name}</strong>{" "}
                <span className="muted small">{prov === "whoop" ? "Recovery, HRV, sleep, strain and workouts" : "Runs, rides and swims, with shoes"}</span>
                <div className="small">
                  {!c.enabled ? <span className="muted">Not set up on this server yet (see README).</span>
                    : c.connected ? <span className="ok-text">Connected{c.last_sync_at ? ` · synced ${new Date(c.last_sync_at).toLocaleString()}` : ""}</span>
                    : <span className="muted">Not connected</span>}
                  {c.last_error && <div className="error-text">{c.last_error}</div>}
                </div>
              </div>
              <div className="row-gap">
                {c.enabled && !c.connected && <a className="btn primary small" href={`/api/integrations/${prov}/connect`}>Connect {name}</a>}
                {c.connected && <>
                  <button className="btn small" disabled={!!busy} onClick={() => act(prov, async () => (await api<{ messages: string[] }>(`/api/integrations/${prov}/sync`, { method: "POST" })).messages.join(" · ") || "Synced.")}>Sync now</button>
                  <button className="btn ghost small danger" onClick={() => confirm(`Disconnect ${name}? Imported data stays.`) && act(prov, async () => { await api(`/api/integrations/${prov}`, { method: "DELETE" }); return `${name} disconnected.`; })}>Disconnect</button>
                </>}
              </div>
            </div>
          );
        })}
        <p className="muted small">Syncs every hour automatically. Strava requires a Strava subscription for API apps; WHOOP alone also adds your workouts.</p>
      </Card>

      {integ.data && (
        <div className="grid two">
          <Card title="Weekly email">
            <p className="small">{integ.data.email.enabled ? `Sundays at 7 PM your time, to ${integ.data.email.to}.` : "Email isn't set up on this server yet (SMTP settings in README)."}</p>
            <div className="row-gap">
              <button className="btn small" onClick={async () => setPreview(await api("/api/email/preview"))}>Preview</button>
              {integ.data.email.enabled && <button className="btn small" disabled={!!busy} onClick={() => act("email", async () => { await api("/api/email/test", { method: "POST" }); return "Sent. Check your inbox."; })}>Send now</button>}
            </div>
          </Card>
          <Card title="Calendar">
            <p className="small">Subscribe to your plan in Google Calendar (Other calendars → + → From URL) or Apple Calendar (File → New Calendar Subscription):</p>
            <div className="copy-row">
              <input readOnly value={integ.data.calendar_url} onFocus={(e) => e.target.select()} aria-label="Calendar feed URL" />
              <button className="btn small" onClick={() => navigator.clipboard.writeText(integ.data!.calendar_url).then(() => toast.ok("Copied."))}>Copy</button>
            </div>
            <p className="muted small">Anyone with this link can see your plan. <button className="link" onClick={() => act("cal", async () => { await api("/api/calendar/rotate", { method: "POST" }); return "New link created; update your calendar subscription."; })}>Make a new link</button></p>
          </Card>
        </div>
      )}

      <Card title="Import from your Google Sheet">
        <p className="small">In the Training Tracker sheet: File → Download → Microsoft Excel (.xlsx). Then choose that file here. It brings over race dates, paces, shoes, the training log, strength, recovery, fueling and bike gear. Running it twice won't duplicate sessions.</p>
        <input type="file" accept=".xlsx" disabled={busy === "import"} onChange={(e) => e.target.files?.[0] && importSheet(e.target.files[0])} />
      </Card>

      <Account me={me} onLogout={onLogout} toast={toast} />
      {preview && (
        <Modal title={preview.subject} onClose={() => setPreview(null)}>
          <iframe title="Email preview" className="email-preview" sandbox="" srcDoc={preview.html} />
        </Modal>
      )}
      <p className="muted small center">Signed in as {me.email} · {fmt.date(todayIso(), { year: "numeric", month: "short", day: "numeric" })}</p>
    </Page>
  );
}

function Account({ me, onLogout, toast }: { me: Me; onLogout: () => void; toast: ReturnType<typeof useToast> }) {
  const [cur, setCur] = useState("");
  const [next, setNext] = useState("");
  const change = async (e: FormEvent) => {
    e.preventDefault();
    try { await api("/api/auth/password", { body: { current_password: cur, new_password: next } }); setCur(""); setNext(""); toast.ok("Password changed."); }
    catch (err) { toast.err((err as Error).message); }
  };
  const del = async () => {
    if (prompt(`This deletes your account and all your data. Type ${me.email} to confirm.`) !== me.email) return;
    await api("/api/auth/account", { method: "DELETE" });
    onLogout();
  };
  return (
    <Card title="Account">
      <form className="form-grid compact" onSubmit={change}>
        <Field label="Current password"><input type="password" value={cur} onChange={(e) => setCur(e.target.value)} autoComplete="current-password" /></Field>
        <Field label="New password" hint="10+ characters"><input type="password" minLength={10} value={next} onChange={(e) => setNext(e.target.value)} autoComplete="new-password" /></Field>
        <div className="form-actions wide">
          <button type="button" className="btn ghost danger" onClick={del}>Delete account</button>
          <button type="button" className="btn ghost" onClick={onLogout}>Sign out</button>
          <button className="btn" disabled={!cur || next.length < 10}>Change password</button>
        </div>
      </form>
    </Card>
  );
}
