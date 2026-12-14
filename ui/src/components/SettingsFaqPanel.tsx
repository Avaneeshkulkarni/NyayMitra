"use client";

import { useEffect, useState } from "react";
import { getFaqs, submitSupport, updateProfile, type AuthUser } from "../lib/api";

interface Props {
  token: string | null;
  user: AuthUser | null;
  onUserUpdate: (user: AuthUser) => void;
}

export function SettingsFaqPanel({ token, user, onUserUpdate }: Props) {
  const [faqs, setFaqs] = useState<{ q: string; a: string }[]>([]);
  const [email, setEmail] = useState(user?.email ?? "");
  const [newPassword, setNewPassword] = useState("");
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const res = await getFaqs();
        setFaqs(res.faqs);
      } catch {
        // ignore
      }
    })();
  }, []);

  async function handleProfileSave(e: React.FormEvent) {
    e.preventDefault();
    if (!token) return;
    const res = await updateProfile(token, {
      email: email || undefined,
      new_password: newPassword || undefined,
    });
    onUserUpdate(res.user);
    setNewPassword("");
    setNotice("Profile updated.");
  }

  async function handleSupport(e: React.FormEvent) {
    e.preventDefault();
    if (!token) return;
    await submitSupport(token, subject, message);
    setSubject("");
    setMessage("");
    setNotice("Support inquiry submitted.");
  }

  return (
    <section style={{ display: "grid", gap: "1.25rem" }}>
      {notice && (
        <div style={{ padding: "0.65rem", borderRadius: 6, background: "var(--ok-bg)", color: "var(--ok-text)" }}>
          {notice}
        </div>
      )}

      {token && user ? (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: "1rem" }}>
          <form onSubmit={handleProfileSave} style={{ display: "grid", gap: "0.6rem", padding: "1rem", borderRadius: 8, border: "1px solid var(--border)" }}>
            <h3 style={{ margin: 0 }}>Account Settings</h3>
            <input type="email" placeholder="Update Email" value={email} onChange={(e) => setEmail(e.target.value)} />
            <input type="password" minLength={8} placeholder="New Password (optional)" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
            <button type="submit" style={{ padding: "0.5rem 1rem", borderRadius: 6, border: "none", background: "var(--accent)", color: "#fff", cursor: "pointer" }}>
              Update Account
            </button>
          </form>

          <form onSubmit={handleSupport} style={{ display: "grid", gap: "0.6rem", padding: "1rem", borderRadius: 8, border: "1px solid var(--border)" }}>
            <h3 style={{ margin: 0 }}>Support Contact</h3>
            <input required placeholder="Subject" value={subject} onChange={(e) => setSubject(e.target.value)} />
            <textarea rows={3} required placeholder="Describe your question or issue..." value={message} onChange={(e) => setMessage(e.target.value)} />
            <button type="submit" style={{ padding: "0.5rem 1rem", borderRadius: 6, border: "none", background: "var(--accent)", color: "#fff", cursor: "pointer" }}>
              Send Support Request
            </button>
          </form>
        </div>
      ) : (
        <p style={{ color: "var(--text-muted)" }}>Sign in via the Portal Login tab to edit account settings or send support tickets.</p>
      )}

      <div style={{ display: "grid", gap: "0.5rem" }}>
        <h3 style={{ margin: 0 }}>Frequently Asked Questions</h3>
        {faqs.map((item, idx) => (
          <details key={idx} style={{ padding: "0.75rem", borderRadius: 8, border: "1px solid var(--border)", background: "var(--surface-alt)" }}>
            <summary style={{ cursor: "pointer", fontWeight: 600 }}>{item.q}</summary>
            <p style={{ margin: "0.5rem 0 0 0", fontSize: "0.9rem", color: "var(--text-muted)" }}>{item.a}</p>
          </details>
        ))}
      </div>
    </section>
  );
}
