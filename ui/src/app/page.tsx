"use client";

import { useEffect, useState } from "react";
import { AuthPortal } from "../components/AuthPortal";
import { CalendarPanel } from "../components/CalendarPanel";
import { ChatPanel } from "../components/ChatPanel";
import { LawyerDashboard } from "../components/LawyerDashboard";
import { MattersHub } from "../components/MattersHub";
import { MultiCompliancePanel } from "../components/MultiCompliancePanel";
import { RedlinePanel } from "../components/RedlinePanel";
import { SchemePanel } from "../components/SchemePanel";
import { SettingsFaqPanel } from "../components/SettingsFaqPanel";
import type { AuthUser } from "../lib/api";

type TabKey =
  | "research"
  | "dashboard"
  | "matters"
  | "compliance"
  | "redline"
  | "calendar"
  | "schemes"
  | "portal"
  | "settings";

export default function HomePage() {
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [tab, setTab] = useState<TabKey>("research");
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [activeMatterId, setActiveMatterId] = useState<string | null>(null);

  useEffect(() => {
    const savedTheme = localStorage.getItem("nyaya_theme");
    if (savedTheme === "dark" || savedTheme === "light") {
      setTheme(savedTheme);
    }
    const savedTok = localStorage.getItem("nyaya_token");
    const savedUser = localStorage.getItem("nyaya_user");
    if (savedTok && savedUser) {
      setToken(savedTok);
      try {
        setUser(JSON.parse(savedUser) as AuthUser);
      } catch {
        // ignore invalid stored json
      }
    }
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
    setTab(newUser.role === "admin" ? "portal" : "dashboard");
  }

  function handleLogout() {
    setToken(null);
    setUser(null);
    localStorage.removeItem("nyaya_token");
    localStorage.removeItem("nyaya_user");
    setTab("portal");
  }

  const isVerifiedPractitioner = Boolean(
    token && user && (user.role === "admin" || user.verification_status === "approved")
  );

  const navItems: [TabKey, string, boolean][] = [
    ["research", "AI Deep Research", false],
    ["dashboard", "Lawyer Dashboard", true],
    ["matters", "Matters & Intake", true],
    ["compliance", "Multi-Sector Compliance", false],
    ["redline", "Smart Redlining", false],
    ["calendar", "Court Calendar", true],
    ["schemes", "Scheme Eligibility", false],
    ["portal", user ? (user.role === "admin" ? "Admin Queue" : "Account") : "Lawyer / Admin Login", false],
    ["settings", "Settings & FAQs", false],
  ];

  return (
    <main style={{ maxWidth: 1080, margin: "1.5rem auto", padding: "0 1.25rem" }}>
      <header
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "0.75rem",
          borderBottom: "1px solid var(--border)",
          paddingBottom: "1rem",
          marginBottom: "1rem",
        }}
      >
        <div>
          <h1 style={{ margin: 0, fontSize: "1.75rem" }}>NyayaMitra</h1>
          <p style={{ color: "var(--text-muted)", margin: "0.25rem 0 0 0", fontSize: "0.92rem" }}>
            Grounded Legal Research, Case Workflow Hub, Compliance &amp; Scheme Intelligence
          </p>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
          <span
            style={{
              padding: "0.3rem 0.65rem",
              borderRadius: 999,
              fontSize: "0.78rem",
              background: isVerifiedPractitioner ? "var(--ok-bg)" : "var(--surface-alt)",
              color: isVerifiedPractitioner ? "var(--ok-text)" : "var(--text-muted)",
              border: "1px solid var(--border)",
              fontWeight: 600,
            }}
          >
            {user
              ? user.role === "admin"
                ? "Admin Reviewer"
                : `✓ ${user.full_name}`
              : "Citizen / Guest Mode"}
          </span>
          <button
            onClick={() => setTheme((t) => (t === "light" ? "dark" : "light"))}
            style={{
              padding: "0.4rem 0.85rem",
              borderRadius: 6,
              border: "1px solid var(--border)",
              background: "var(--surface-alt)",
              color: "var(--text)",
              cursor: "pointer",
              fontSize: "0.84rem",
            }}
          >
            {theme === "light" ? "🌙 Dark Mode" : "☀️ Light Mode"}
          </button>
        </div>
      </header>

      <nav style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap", marginBottom: "1.15rem" }}>
        {navItems
          .filter(([, , requiresAuth]) => !requiresAuth || isVerifiedPractitioner)
          .map(([key, label]) => (
            <button
              key={key}
              onClick={() => setTab(key)}
              style={{
                padding: "0.48rem 0.85rem",
                borderRadius: 6,
                border: "1px solid var(--border)",
                background: tab === key ? "var(--accent)" : "var(--surface)",
                color: tab === key ? "var(--accent-text)" : "var(--text)",
                fontWeight: 600,
                fontSize: "0.85rem",
                cursor: "pointer",
              }}
            >
              {label}
            </button>
          ))}
      </nav>

      <section
        style={{
          background: "var(--surface)",
          padding: "1.25rem",
          borderRadius: 10,
          border: "1px solid var(--border)",
        }}
      >
        {tab === "research" && <ChatPanel />}
        {tab === "dashboard" && token && (
          <LawyerDashboard
            token={token}
            onSelectMatter={(mid) => {
              setActiveMatterId(mid);
              setTab("matters");
            }}
          />
        )}
        {tab === "matters" && token && (
          <MattersHub token={token} initialMatterId={activeMatterId} />
        )}
        {tab === "compliance" && <MultiCompliancePanel />}
        {tab === "redline" && <RedlinePanel />}
        {tab === "calendar" && token && <CalendarPanel token={token} />}
        {tab === "schemes" && <SchemePanel />}
        {tab === "portal" && (
          <AuthPortal
            token={token}
            user={user}
            onLogin={handleLogin}
            onLogout={handleLogout}
          />
        )}
        {tab === "settings" && (
          <SettingsFaqPanel
            token={token}
            user={user}
            onUserUpdate={(u) => {
              setUser(u);
              localStorage.setItem("nyaya_user", JSON.stringify(u));
            }}
          />
        )}
      </section>

      <footer style={{ marginTop: "1rem", fontSize: "0.82rem", color: "var(--text-muted)", textAlign: "center" }}>
        <strong>Disclaimer:</strong> Informational only. Not legal advice. Always consult a qualified advocate for legal representation.
      </footer>
    </main>
  );
}
