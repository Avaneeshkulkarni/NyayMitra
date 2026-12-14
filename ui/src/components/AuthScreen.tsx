"use client";

import { useState } from "react";
import { Moon, Scale, ShieldCheck, Sun } from "lucide-react";
import { loginUser, signupLawyer, type AuthUser } from "../lib/api";

interface Props {
  theme: "light" | "dark";
  onToggleTheme: () => void;
  onLogin: (token: string, user: AuthUser) => void;
}

export function AuthScreen({ theme, onToggleTheme, onLogin }: Props) {
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [barId, setBarId] = useState("");
  const [stateBar, setStateBar] = useState("Bar Council of Maharashtra & Goa");
  const [designation, setDesignation] = useState("Advocate");
  const [specialization, setSpecialization] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSignIn(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await loginUser(email, password);
      onLogin(res.access_token, res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign in failed");
    } finally {
      setLoading(false);
    }
  }

  async function handleSignUp(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await signupLawyer({
        full_name: fullName,
        email,
        password,
        bar_council_id: barId,
        state_bar_council: stateBar,
        designation,
        specialization,
      });
      onLogin(res.access_token, res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign up failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        flexDirection: "column",
        justifyContent: "center",
        alignItems: "center",
        padding: "1.5rem",
        background: "var(--bg)",
        position: "relative",
      }}
    >
      <button
        type="button"
        onClick={onToggleTheme}
        className="nm-btn nm-btn-secondary"
        style={{ position: "absolute", top: "1.25rem", right: "1.25rem" }}
        aria-label="Toggle theme"
      >
        {theme === "light" ? <Moon size={16} /> : <Sun size={16} />}
        <span>{theme === "light" ? "Dark" : "Light"}</span>
      </button>

      <div
        className="nm-card"
        style={{
          width: "100%",
          maxWidth: 480,
          padding: "2rem",
          boxShadow: "var(--shadow-lg)",
          display: "grid",
          gap: "1.35rem",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
          <div
            style={{
              width: 40,
              height: 40,
              borderRadius: 10,
              background: "var(--accent)",
              color: "var(--accent-text)",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            <Scale size={20} />
          </div>
          <div>
            <h1 style={{ margin: 0, fontSize: "1.35rem", letterSpacing: "-0.02em" }}>NyayaMitra</h1>
            <p style={{ margin: 0, fontSize: "0.82rem", color: "var(--text-muted)" }}>
              Legal Workflow &amp; Intelligence Platform
            </p>
          </div>
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: "0.35rem",
            padding: "0.25rem",
            background: "var(--surface-alt)",
            borderRadius: 10,
            border: "1px solid var(--border)",
          }}
        >
          <button
            type="button"
            onClick={() => {
              setMode("signin");
              setError(null);
            }}
            className="nm-btn"
            style={{
              background: mode === "signin" ? "var(--surface)" : "transparent",
              color: mode === "signin" ? "var(--text)" : "var(--text-muted)",
              boxShadow: mode === "signin" ? "var(--shadow-sm)" : "none",
            }}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("signup");
              setError(null);
            }}
            className="nm-btn"
            style={{
              background: mode === "signup" ? "var(--surface)" : "transparent",
              color: mode === "signup" ? "var(--text)" : "var(--text-muted)",
              boxShadow: mode === "signup" ? "var(--shadow-sm)" : "none",
            }}
          >
            Sign Up
          </button>
        </div>

        {error && (
          <div
            style={{
              padding: "0.7rem 0.85rem",
              borderRadius: 8,
              background: "var(--danger-bg)",
              color: "var(--danger-text)",
              border: "1px solid var(--danger-border)",
              fontSize: "0.84rem",
            }}
          >
            {error}
          </div>
        )}

        {mode === "signin" ? (
          <form onSubmit={handleSignIn} style={{ display: "grid", gap: "0.85rem" }}>
            <label style={{ display: "grid", gap: "0.35rem", fontSize: "0.82rem", fontWeight: 500 }}>
              Email Address
              <input
                type="email"
                required
                placeholder="advocate@chambers.in"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </label>
            <label style={{ display: "grid", gap: "0.35rem", fontSize: "0.82rem", fontWeight: 500 }}>
              Password
              <input
                type="password"
                required
                placeholder="Enter your password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </label>
            <button type="submit" disabled={loading} className="nm-btn nm-btn-primary" style={{ marginTop: "0.25rem", padding: "0.65rem" }}>
              {loading ? "Signing in..." : "Sign In to Workspace"}
            </button>
          </form>
        ) : (
          <form onSubmit={handleSignUp} style={{ display: "grid", gap: "0.75rem" }}>
            <label style={{ display: "grid", gap: "0.3rem", fontSize: "0.82rem", fontWeight: 500 }}>
              Full Name
              <input
                type="text"
                required
                placeholder="Adv. Priya Deshmukh"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
              />
            </label>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.6rem" }}>
              <label style={{ display: "grid", gap: "0.3rem", fontSize: "0.82rem", fontWeight: 500 }}>
                Designation
                <input
                  type="text"
                  placeholder="Advocate / Partner"
                  value={designation}
                  onChange={(e) => setDesignation(e.target.value)}
                />
              </label>
              <label style={{ display: "grid", gap: "0.3rem", fontSize: "0.82rem", fontWeight: 500 }}>
                Bar Council ID (Optional)
                <input
                  type="text"
                  placeholder="MAH/1234/2020"
                  value={barId}
                  onChange={(e) => setBarId(e.target.value)}
                />
              </label>
            </div>
            <label style={{ display: "grid", gap: "0.3rem", fontSize: "0.82rem", fontWeight: 500 }}>
              State Bar Council
              <select value={stateBar} onChange={(e) => setStateBar(e.target.value)}>
                <option>Bar Council of Maharashtra &amp; Goa</option>
                <option>Bar Council of Delhi</option>
                <option>Bar Council of Karnataka</option>
                <option>Bar Council of Tamil Nadu &amp; Puducherry</option>
                <option>Bar Council of Uttar Pradesh</option>
                <option>Bar Council of India</option>
              </select>
            </label>
            <label style={{ display: "grid", gap: "0.3rem", fontSize: "0.82rem", fontWeight: 500 }}>
              Practice Specialization (Optional)
              <input
                type="text"
                placeholder="Civil Litigation, Corporate, Data Privacy"
                value={specialization}
                onChange={(e) => setSpecialization(e.target.value)}
              />
            </label>
            <label style={{ display: "grid", gap: "0.3rem", fontSize: "0.82rem", fontWeight: 500 }}>
              Work Email
              <input
                type="email"
                required
                placeholder="priya@chambers.in"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </label>
            <label style={{ display: "grid", gap: "0.3rem", fontSize: "0.82rem", fontWeight: 500 }}>
              Password (min 8 characters)
              <input
                type="password"
                required
                minLength={8}
                placeholder="Create a strong password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </label>
            <button type="submit" disabled={loading} className="nm-btn nm-btn-primary" style={{ marginTop: "0.25rem", padding: "0.65rem" }}>
              {loading ? "Creating account..." : "Create Lawyer Account"}
            </button>
          </form>
        )}

        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "0.5rem",
            paddingTop: "0.75rem",
            borderTop: "1px solid var(--border)",
            fontSize: "0.78rem",
            color: "var(--text-muted)",
          }}
        >
          <ShieldCheck size={15} color="var(--accent)" />
          <span>Private, isolated legal workspace · Grounded in Indian Statutes &amp; Case Law</span>
        </div>
      </div>
    </div>
  );
}
