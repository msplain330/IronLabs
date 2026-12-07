import { useCallback, useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { api } from "./api";
import { Loading } from "./ui";
import { Icon, type IconName } from "./icons";
import AuthPage from "./pages/Auth";
import TodayPage from "./pages/Today";
import LogPage from "./pages/Log";
import PlanPage from "./pages/Plan";
import WeeklyPage from "./pages/Weekly";
import StrengthPage from "./pages/Strength";
import GearPage from "./pages/Gear";
import FuelingPage from "./pages/Fueling";
import RecoveryPage from "./pages/Recovery";
import ProgressPage from "./pages/Progress";
import SettingsPage from "./pages/Settings";

export type Me = { id: number; email: string; name: string };

const NAV: { to: string; label: string; icon: IconName; main?: boolean }[] = [
  { to: "/", label: "Today", icon: "today", main: true },
  { to: "/log", label: "Log", icon: "log", main: true },
  { to: "/plan", label: "Plan", icon: "plan", main: true },
  { to: "/progress", label: "Progress", icon: "progress", main: true },
  { to: "/weekly", label: "Weekly", icon: "weekly" },
  { to: "/recovery", label: "Recovery", icon: "recovery" },
  { to: "/strength", label: "Strength", icon: "strength" },
  { to: "/gear", label: "Gear", icon: "gear" },
  { to: "/fueling", label: "Fueling", icon: "fueling" },
  { to: "/settings", label: "Settings", icon: "settings" },
];

export default function App() {
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [moreOpen, setMoreOpen] = useState(false);
  const loc = useLocation();
  const nav = useNavigate();

  const loadMe = useCallback(() => api<Me>("/api/auth/me").then(setMe).catch(() => setMe(null)), []);
  useEffect(() => { loadMe(); }, [loadMe]);
  useEffect(() => {
    const h = () => setMe(null);
    window.addEventListener("th:unauthorized", h);
    return () => window.removeEventListener("th:unauthorized", h);
  }, []);
  useEffect(() => setMoreOpen(false), [loc.pathname]);

  if (me === undefined) return <div className="center-screen"><Loading /></div>;
  if (!me) {
    return (
      <Routes>
        <Route path="/login" element={<AuthPage onAuthed={(u) => { setMe(u); nav(new URLSearchParams(loc.search).get("next") || "/"); }} />} />
        <Route path="*" element={<Navigate to={`/login${loc.pathname !== "/" ? `?next=${encodeURIComponent(loc.pathname + loc.search)}` : ""}`} replace />} />
      </Routes>
    );
  }

  const logout = async () => {
    await api("/api/auth/logout", { method: "POST" }).catch(() => undefined);
    setMe(null);
    nav("/login");
  };

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand"><span className="brand-mark">TH</span> Training Hub</div>
        <nav>
          {NAV.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === "/"} className="side-link">
              <span className="nav-icon"><Icon name={n.icon} /></span>{n.label}
            </NavLink>
          ))}
        </nav>
        <div className="side-foot">
          <span className="avatar" aria-hidden>{(me.name || me.email).trim().charAt(0).toUpperCase()}</span>
          <div className="side-user">
            <div className="side-name">{me.name || me.email}</div>
            <button className="link small" onClick={logout}>Sign out</button>
          </div>
        </div>
      </aside>
      <main className="main">
        <Routes>
          <Route path="/" element={<TodayPage />} />
          <Route path="/log" element={<LogPage />} />
          <Route path="/plan" element={<PlanPage />} />
          <Route path="/weekly" element={<WeeklyPage />} />
          <Route path="/strength" element={<StrengthPage />} />
          <Route path="/gear" element={<GearPage />} />
          <Route path="/fueling" element={<FuelingPage />} />
          <Route path="/recovery" element={<RecoveryPage />} />
          <Route path="/progress" element={<ProgressPage />} />
          <Route path="/settings" element={<SettingsPage me={me} onMe={setMe} onLogout={logout} />} />
          <Route path="/login" element={<Navigate to="/" replace />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
      <nav className="tabbar" aria-label="Main">
        {NAV.filter((n) => n.main).map((n) => (
          <NavLink key={n.to} to={n.to} end={n.to === "/"} className="tab">
            <span className="nav-icon"><Icon name={n.icon} /></span>{n.label}
          </NavLink>
        ))}
        <button className={`tab ${moreOpen ? "active" : ""}`} onClick={() => setMoreOpen((o) => !o)} aria-expanded={moreOpen}>
          <span className="nav-icon"><Icon name="more" /></span>More
        </button>
      </nav>
      {moreOpen && (
        <div className="more-sheet" onClick={() => setMoreOpen(false)}>
          <div className="more-panel" onClick={(e) => e.stopPropagation()}>
            <div className="grabber" aria-hidden="true" />
            {NAV.filter((n) => !n.main).map((n) => (
              <NavLink key={n.to} to={n.to} className="more-link"><span className="nav-icon"><Icon name={n.icon} /></span>{n.label}</NavLink>
            ))}
            <button className="more-link" onClick={logout}><span className="nav-icon"><Icon name="signout" /></span>Sign out</button>
          </div>
        </div>
      )}
    </div>
  );
}
