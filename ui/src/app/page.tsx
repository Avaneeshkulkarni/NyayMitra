"use client";

import { useEffect, useState } from "react";
import {
  Briefcase,
  CalendarDays,
  FileSearch,
  HelpCircle,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Scale,
  Settings,
  ShieldCheck,
  Sparkles,
  Sun,
  UserCircle,
  Users,
  X,
} from "lucide-react";
import { ToastStack, type ToastItem } from "../components/AppUI";
import { AssistantView } from "../components/AssistantView";
import { AuthScreen } from "../components/AuthScreen";
import { CasesView } from "../components/CasesView";
import { ComplianceView } from "../components/ComplianceView";
import { ContactsView } from "../components/ContactsView";
import { DashboardView, type NavSection } from "../components/DashboardView";
import { DocumentAnalyzerView } from "../components/DocumentAnalyzerView";
import { FaqView } from "../components/FaqView";
import { ProfileView } from "../components/ProfileView";
import { ScheduleView } from "../components/ScheduleView";
import { SettingsView } from "../components/SettingsView";
import { API_BASE, getMe, logoutUser, type AuthUser } from "../lib/api";

const NAV_ITEMS: { key: NavSection; label: string; icon: React.ReactNode }[] = [
  { key: "dashboard", label: "Dashboard", icon: <LayoutDashboard size={17} /> },
  { key: "cases", label: "Cases", icon: <Briefcase size={17} /> },
  { key: "assistant", label: "AI Legal Assistant", icon: <Sparkles size={17} /> },
  { key: "compliance", label: "Compliance Checker", icon: <ShieldCheck size={17} /> },
  { key: "analyzer", label: "Document Analyzer", icon: <FileSearch size={17} /> },
  { key: "schedule", label: "Schedule", icon: <CalendarDays size={17} /> },
  { key: "contacts", label: "Contacts", icon: <Users size={17} /> },
  { key: "profile", label: "Profile", icon: <UserCircle size={17} /> },
  { key: "settings", label: "Settings", icon: <Settings size={17} /> },
  { key: "faq", label: "FAQ & Feature Guide", icon: <HelpCircle size={17} /> },
];

export default function HomePage() {
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [section, setSection] = useState<NavSection>("dashboard");
  const [activeMatterId, setActiveMatterId] = useState<string | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [hydrating, setHydrating] = useState(true);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  function addToast(type: "success" | "error" | "info", message: string) {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    setToasts((prev) => [...prev, { id, type, message }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4000);
  }

  useEffect(() => {
    const savedTheme = localStorage.getItem("nyaya_theme");
    if (savedTheme === "dark" || savedTheme === "light") {
      setTheme(savedTheme);
    }
    const savedTok = localStorage.getItem("nyaya_token");
    if (!savedTok) {
      setHydrating(false);
      return;
    }
    void (async () => {
      try {
        const res = await getMe(savedTok);
        setToken(savedTok);
        setUser(res.user);
        localStorage.setItem("nyaya_user", JSON.stringify(res.user));
        const prefTheme = res.user.preferences?.theme;
        if (prefTheme === "dark" || prefTheme === "light") {
          setTheme(prefTheme);
        }
      } catch {
        localStorage.removeItem("nyaya_token");
        localStorage.removeItem("nyaya_user");
      } finally {
        setHydrating(false);
      }
    })();
  }, []);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("nyaya_theme", theme);
  }, [theme]);

  function handleLogin(newTok: string, newUser: AuthUser) {
    setToken(newTok);
    setUser(newUser);
    localStorage.setItem("nyaya_token", newTok);
    localStorage.setItem("nyaya_user", JSON.stringify(newUser));
    setSection("dashboard");
    addToast("success", `Welcome, ${newUser.full_name}`);
  }

  async function handleLogout() {
    if (token) await logoutUser(token);
    setToken(null);
    setUser(null);
    localStorage.removeItem("nyaya_token");
    localStorage.removeItem("nyaya_user");
    setSection("dashboard");
    addToast("info", "Signed out cleanly.");
  }

  function handleNavigate(next: NavSection, matterId?: string) {
    setSection(next);
    if (matterId) setActiveMatterId(matterId);
    setMobileMenuOpen(false);
  }

  if (hydrating) {
    return (
      <div style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", background: "var(--bg)" }}>
        <div style={{ display: "grid", gap: "0.75rem", justifyItems: "center" }}>
          <Scale size={28} color="var(--accent)" />
          <span style={{ fontSize: "0.88rem", color: "var(--text-muted)" }}>Loading NyayaMitra Workspace...</span>
        </div>
      </div>
    );
  }

  if (!token || !user) {
    return (
      <>
        <AuthScreen
          theme={theme}
          onToggleTheme={() => setTheme((t) => (t === "light" ? "dark" : "light"))}
          onLogin={handleLogin}
        />
        <ToastStack toasts={toasts} onDismiss={(id) => setToasts((p) => p.filter((t) => t.id !== id))} />
      </>
    );
  }

  const currentNav = NAV_ITEMS.find((i) => i.key === section);
  const avatarSrc = user.avatar_url ? `${API_BASE}${user.avatar_url}` : null;

  return (
    <div className="nm-shell">
      {/* Sidebar */}
      <aside className={`nm-sidebar ${mobileMenuOpen ? "open" : ""}`}>
        <div style={{ padding: "1.1rem 1rem", borderBottom: "1px solid var(--border)", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
            <div style={{ width: 32, height: 32, borderRadius: 8, background: "var(--accent)", color: "var(--accent-text)", display: "flex", alignItems: "center", justifyContent: "center" }}>
              <Scale size={17} />
            </div>
            <div>
              <div style={{ fontWeight: 700, fontSize: "0.98rem", letterSpacing: "-0.02em" }}>NyayaMitra</div>
              <div style={{ fontSize: "0.7rem", color: "var(--text-muted)" }}>Legal Practice OS</div>
            </div>
          </div>
          <button
            type="button"
            className="nm-mobile-only nm-btn nm-btn-secondary"
            style={{ padding: "0.3rem" }}
            onClick={() => setMobileMenuOpen(false)}
            aria-label="Close navigation"
          >
            <X size={16} />
          </button>
        </div>

        <nav style={{ flex: 1, padding: "0.75rem 0.65rem", display: "grid", gap: "0.22rem", alignContent: "start", overflowY: "auto" }}>
          {NAV_ITEMS.map((item) => {
            const active = section === item.key;
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => handleNavigate(item.key)}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: "0.65rem",
                  padding: "0.55rem 0.75rem",
                  borderRadius: 8,
                  border: "none",
                  background: active ? "var(--accent-soft)" : "transparent",
                  color: active ? "var(--accent)" : "var(--text-secondary)",
                  fontWeight: active ? 600 : 500,
                  fontSize: "0.86rem",
                  cursor: "pointer",
                  textAlign: "left",
                  transition: "background 0.12s ease, color 0.12s ease",
                }}
              >
                {item.icon}
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div style={{ padding: "0.75rem", borderTop: "1px solid var(--border)", display: "grid", gap: "0.5rem" }}>
          <div
            onClick={() => handleNavigate("profile")}
            style={{ display: "flex", alignItems: "center", gap: "0.6rem", padding: "0.4rem", borderRadius: 8, cursor: "pointer" }}
          >
            <div style={{ width: 32, height: 32, borderRadius: 8, background: "var(--accent-soft)", color: "var(--accent)", display: "flex", alignItems: "center", justifyContent: "center", fontWeight: 700, fontSize: "0.78rem", overflow: "hidden", flexShrink: 0 }}>
              {avatarSrc ? <img src={avatarSrc} alt={user.full_name} style={{ width: "100%", height: "100%", objectFit: "cover" }} /> : user.full_name.slice(0, 2).toUpperCase()}
            </div>
            <div style={{ minWidth: 0 }}>
              <div style={{ fontSize: "0.82rem", fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{user.full_name}</div>
              <div style={{ fontSize: "0.72rem", color: "var(--text-muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {user.designation || user.role}
              </div>
            </div>
          </div>

          <button type="button" className="nm-btn nm-btn-secondary" style={{ width: "100%", justifyContent: "flex-start" }} onClick={() => void handleLogout()}>
            <LogOut size={15} /> Logout
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="nm-main">
        <header
          style={{
            height: 58,
            padding: "0 1.35rem",
            borderBottom: "1px solid var(--border)",
            background: "var(--surface)",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            position: "sticky",
            top: 0,
            zIndex: 20,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "0.65rem" }}>
            <button
              type="button"
              className="nm-mobile-only nm-btn nm-btn-secondary"
              style={{ padding: "0.35rem 0.5rem" }}
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Open navigation"
            >
              <Menu size={18} />
            </button>
            <h1 style={{ margin: 0, fontSize: "1.05rem", fontWeight: 600, letterSpacing: "-0.01em" }}>
              {currentNav?.label || "Dashboard"}
            </h1>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "0.55rem" }}>
            <button
              type="button"
              className="nm-btn nm-btn-secondary"
              onClick={() => setTheme((t) => (t === "light" ? "dark" : "light"))}
              aria-label="Toggle theme"
            >
              {theme === "light" ? <Moon size={15} /> : <Sun size={15} />}
              <span>{theme === "light" ? "Dark" : "Light"}</span>
            </button>
          </div>
        </header>

        <main style={{ flex: 1, padding: "1.35rem", maxWidth: 1360, width: "100%", margin: "0 auto" }}>
          {section === "dashboard" && <DashboardView token={token} user={user} onNavigate={handleNavigate} />}
          {section === "cases" && <CasesView token={token} initialMatterId={activeMatterId} onToast={addToast} />}
          {section === "assistant" && <AssistantView token={token} onToast={addToast} />}
          {section === "compliance" && <ComplianceView token={token} onToast={addToast} />}
          {section === "analyzer" && <DocumentAnalyzerView token={token} onToast={addToast} />}
          {section === "schedule" && <ScheduleView token={token} onToast={addToast} />}
          {section === "contacts" && <ContactsView token={token} onToast={addToast} />}
          {section === "profile" && (
            <ProfileView
              token={token}
              user={user}
              onUserUpdate={(u) => {
                setUser(u);
                localStorage.setItem("nyaya_user", JSON.stringify(u));
              }}
              onToast={addToast}
            />
          )}
          {section === "settings" && (
            <SettingsView
              token={token}
              user={user}
              theme={theme}
              onSetTheme={setTheme}
              onUserUpdate={(u) => {
                setUser(u);
                localStorage.setItem("nyaya_user", JSON.stringify(u));
              }}
              onToast={addToast}
            />
          )}
          {section === "faq" && <FaqView onNavigate={handleNavigate} />}
        </main>

        <footer style={{ padding: "0.85rem 1.35rem", borderTop: "1px solid var(--border)", fontSize: "0.76rem", color: "var(--text-muted)", textAlign: "center" }}>
          NyayaMitra Legal Workflow Platform · Informational AI research &amp; preliminary assessments only. Not formal legal advice or compliance certification.
        </footer>
      </div>

      <ToastStack toasts={toasts} onDismiss={(id) => setToasts((p) => p.filter((t) => t.id !== id))} />
    </div>
  );
}
