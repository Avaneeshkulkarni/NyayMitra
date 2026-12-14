"use client";

import { useEffect, useState } from "react";
import {
  listLawyersAdmin,
  loginUser,
  registerLawyer,
  verifyLawyerAdmin,
  type AuthUser,
} from "../lib/api";

interface Props {
  token: string | null;
  user: AuthUser | null;
  onLogin: (token: string, user: AuthUser) => void;
  onLogout: () => void;
}

export function AuthPortal({ token, user, onLogin, onLogout }: Props) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [barId, setBarId] = useState("");
  const [stateBar, setStateBar] = useState("Bar Council of Maharashtra & Goa");
  const [sanadFile, setSanadFile] = useState<File | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pendingLawyers, setPendingLawyers] = useState<Record<string, unknown>[]>([]);

  async function refreshAdminQueue() {
    if (!token || user?.role !== "admin") return;
    try {
      const res = await listLawyersAdmin(token);
      setPendingLawyers(res.lawyers);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load queue");
    }
  }

  useEffect(() => {
    void refreshAdminQueue();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, user?.role]);

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setStatusMsg(null);
    try {
      const res = await loginUser(email, password);
      onLogin(res.access_token, res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    }
  }

  async function handleRegister(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setStatusMsg(null);
    try {
      const fd = new FormData();
      fd.append("full_name", fullName);
      fd.append("bar_council_id", barId);
      fd.append("email", email);
      fd.append("state_bar_council", stateBar);
      fd.append("password", password);
      if (sanadFile) fd.append("sanad_file", sanadFile);
      const res = await registerLawyer(fd);
      setStatusMsg(res.message);
      setMode("login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed");
    }
  }

  async function handleDecision(uid: string, decision: "approved" | "rejected") {
    if (!token) return;
    await verifyLawyerAdmin(token, uid, decision);
    await refreshAdminQueue();
  }

  if (user && token) {
    return (
      <section style={{ display: "grid", gap: "1rem" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
          <div>
            <h2 style={{ margin: 0 }}>{user.full_name}</h2>
            <p style={{ margin: "0.25rem 0", color: "var(--text-muted)", fontSize: "0.9rem" }}>
              Role: <strong>{user.role.toUpperCase()}</strong> | Bar ID: {user.bar_council_id || "N/A"} | {user.state_bar_council}
            </p>
          </div>
          <button
            onClick={onLogout}
            style={{ padding: "0.5rem 1rem", borderRadius: 6, border: "1px solid var(--border)", background: "var(--surface-alt)", color: "var(--text)", cursor: "pointer" }}
          >
            Sign Out
          </button>
        </div>

        {user.role === "admin" && (
          <div style={{ borderTop: "1px solid var(--border)", paddingTop: "1rem" }}>
            <h3 style={{ marginTop: 0 }}>Admin Verification Queue (RBAC)</h3>
            {pendingLawyers.length === 0 ? (
              <p style={{ color: "var(--text-muted)" }}>No lawyer registrations found yet.</p>
            ) : (
              <div style={{ display: "grid", gap: "0.65rem" }}>
                {pendingLawyers.map((lw) => (
                  <div key={String(lw.id)} style={{ padding: "0.85rem", borderRadius: 8, border: "1px solid var(--border)", background: "var(--surface-alt)", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
                    <div>
                      <strong>{String(lw.full_name)}</strong> ({String(lw.email)})
                      <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                        Bar ID: {String(lw.bar_council_id)} | {String(lw.state_bar_council)} | Sanad: {String(lw.sanad_filename || "Not uploaded")} | Status: <strong>{String(lw.verification_status)}</strong>
                      </div>
                    </div>
                    <div style={{ display: "flex", gap: "0.5rem" }}>
                      <button
                        onClick={() => void handleDecision(String(lw.id), "approved")}
                        style={{ padding: "0.4rem 0.85rem", borderRadius: 6, border: "none", background: "#047857", color: "#fff", cursor: "pointer" }}
                      >
                        Approve
                      </button>
                      <button
                        onClick={() => void handleDecision(String(lw.id), "rejected")}
                        style={{ padding: "0.4rem 0.85rem", borderRadius: 6, border: "none", background: "#b91c1c", color: "#fff", cursor: "pointer" }}
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </section>
    );
  }

  return (
    <section style={{ maxWidth: 520, display: "grid", gap: "1rem" }}>
      <div style={{ display: "flex", gap: "0.5rem" }}>
        <button
          type="button"
          onClick={() => setMode("login")}
          style={{ padding: "0.45rem 1rem", borderRadius: 6, border: "1px solid var(--border)", background: mode === "login" ? "var(--accent)" : "var(--surface-alt)", color: mode === "login" ? "#fff" : "var(--text)", cursor: "pointer" }}
        >
          Login
        </button>
        <button
          type="button"
          onClick={() => setMode("register")}
          style={{ padding: "0.45rem 1rem", borderRadius: 6, border: "1px solid var(--border)", background: mode === "register" ? "var(--accent)" : "var(--surface-alt)", color: mode === "register" ? "#fff" : "var(--text)", cursor: "pointer" }}
        >
          Lawyer Onboarding
        </button>
      </div>

      {statusMsg && (
        <div style={{ padding: "0.75rem", borderRadius: 6, background: "var(--ok-bg)", color: "var(--ok-text)" }}>
          {statusMsg}
        </div>
      )}
      {error && (
        <div style={{ padding: "0.75rem", borderRadius: 6, background: "var(--danger-bg)", color: "var(--danger-text)" }}>
          {error}
        </div>
      )}

      {mode === "login" ? (
        <form onSubmit={handleLogin} style={{ display: "grid", gap: "0.75rem" }}>
          <input type="email" required placeholder="Email ID" value={email} onChange={(e) => setEmail(e.target.value)} />
          <input type="password" required placeholder="Password" value={password} onChange={(e) => setPassword(e.target.value)} />
          <button type="submit" style={{ padding: "0.6rem 1.2rem", borderRadius: 6, border: "none", background: "var(--accent)", color: "#fff", fontWeight: 600, cursor: "pointer" }}>
            Sign In to Portal
          </button>
        </form>
      ) : (
        <form onSubmit={handleRegister} style={{ display: "grid", gap: "0.75rem" }}>
          <input type="text" required placeholder="Full Name (e.g. Adv. Priya Deshmukh)" value={fullName} onChange={(e) => setFullName(e.target.value)} />
          <input type="text" required placeholder="Bar Council Enrollment ID (e.g. MAH/1234/2019)" value={barId} onChange={(e) => setBarId(e.target.value)} />
          <select value={stateBar} onChange={(e) => setStateBar(e.target.value)}>
            <option>Bar Council of Maharashtra &amp; Goa</option>
            <option>Bar Council of Delhi</option>
            <option>Bar Council of Uttar Pradesh</option>
            <option>Bar Council of Karnataka</option>
            <option>Bar Council of Tamil Nadu &amp; Puducherry</option>
            <option>Bar Council of India</option>
          </select>
          <input type="email" required placeholder="Official Email ID" value={email} onChange={(e) => setEmail(e.target.value)} />
          <input type="password" required minLength={8} placeholder="Password (min 8 chars)" value={password} onChange={(e) => setPassword(e.target.value)} />
          <label style={{ fontSize: "0.85rem", display: "grid", gap: 4 }}>
            Upload Sanad / Bar ID Proof (PDF or Image)
            <input type="file" accept=".pdf,image/*" onChange={(e) => setSanadFile(e.target.files?.[0] ?? null)} />
          </label>
          <button type="submit" style={{ padding: "0.6rem 1.2rem", borderRadius: 6, border: "none", background: "var(--accent)", color: "#fff", fontWeight: 600, cursor: "pointer" }}>
            Submit for Admin Verification
          </button>
        </form>
      )}
    </section>
  );
}
