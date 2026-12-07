import { FormEvent, useState } from "react";
import { api } from "../api";
import type { Me } from "../App";

export default function AuthPage({ onAuthed }: { onAuthed: (u: Me) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const u = await api<Me>(`/api/auth/${mode}`, { body: mode === "login" ? { email, password } : { email, password, name } });
      onAuthed(u);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth">
      <form className="auth-card" onSubmit={submit}>
        <div className="brand big"><span className="brand-mark">TH</span> Training Hub</div>
        <p className="muted">Marathon and Ironman training, WHOOP recovery, and gear in one place.</p>
        {mode === "register" && (
          <label className="field"><span className="field-label">Name</span>
            <input value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" /></label>
        )}
        <label className="field"><span className="field-label">Email</span>
          <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" /></label>
        <label className="field"><span className="field-label">Password</span>
          <input type="password" required minLength={mode === "register" ? 10 : undefined} value={password}
            onChange={(e) => setPassword(e.target.value)} autoComplete={mode === "login" ? "current-password" : "new-password"} />
          {mode === "register" && <span className="field-hint">At least 10 characters.</span>}
        </label>
        {error && <div className="error-box">{error}</div>}
        <button className="btn primary full" disabled={busy}>{busy ? "…" : mode === "login" ? "Sign in" : "Create account"}</button>
        <button type="button" className="btn ghost full" onClick={() => { setMode(mode === "login" ? "register" : "login"); setError(""); }}>
          {mode === "login" ? "New here? Create an account" : "Have an account? Sign in"}
        </button>
      </form>
    </div>
  );
}
