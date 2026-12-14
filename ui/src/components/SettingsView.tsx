"use client";

import { useEffect, useState } from "react";
import { HelpCircle, LifeBuoy, Moon, Sun } from "lucide-react";
import { getFaqs, submitSupport, updateProfile, type AuthUser } from "../lib/api";

interface Props {
  token: string;
  user: AuthUser;
  theme: "light" | "dark";
  onSetTheme: (theme: "light" | "dark") => void;
  onUserUpdate: (user: AuthUser) => void;
  onToast: (type: "success" | "error" | "info", message: string) => void;
}

export function SettingsView({ token, user, theme, onSetTheme, onUserUpdate, onToast }: Props) {
  const prefs = (user.preferences ?? {}) as Record<string, unknown>;
  const [emailReminders, setEmailReminders] = useState<boolean>(
    prefs.email_reminders !== undefined ? Boolean(prefs.email_reminders) : true
  );
  const [leadHours, setLeadHours] = useState<number>(Number(prefs.reminder_lead_hours ?? 24));
  const [faqs, setFaqs] = useState<{ q: string; a: string }[]>([]);
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");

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

  async function savePreferences(nextTheme?: "light" | "dark") {
    try {
      const res = await updateProfile(token, {
        preferences: {
          theme: nextTheme ?? theme,
          email_reminders: emailReminders,
          reminder_lead_hours: leadHours,
        },
      });
      onUserUpdate(res.user);
      onToast("success", "Settings saved.");
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to save settings");
    }
  }

  async function handleSupport(e: React.FormEvent) {
    e.preventDefault();
    try {
      await submitSupport(token, subject, message);
      setSubject("");
      setMessage("");
      onToast("success", "Support ticket submitted.");
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to submit ticket");
    }
  }

  return (
    <div style={{ display: "grid", gap: "1.1rem", maxWidth: 900 }}>
      {/* Appearance & Theme */}
      <div className="nm-card" style={{ padding: "1.2rem", display: "grid", gap: "0.85rem" }}>
        <h3 style={{ margin: 0, fontSize: "1rem" }}>Appearance &amp; Theme</h3>
        <div style={{ display: "flex", gap: "0.65rem", flexWrap: "wrap" }}>
          <button
            type="button"
            className={`nm-btn ${theme === "light" ? "nm-btn-primary" : "nm-btn-secondary"}`}
            onClick={() => {
              onSetTheme("light");
              void savePreferences("light");
            }}
          >
            <Sun size={15} /> Light Mode
          </button>
          <button
            type="button"
            className={`nm-btn ${theme === "dark" ? "nm-btn-primary" : "nm-btn-secondary"}`}
            onClick={() => {
              onSetTheme("dark");
              void savePreferences("dark");
            }}
          >
            <Moon size={15} /> Dark Mode
          </button>
        </div>
      </div>

      {/* Notification Preferences */}
      <div className="nm-card" style={{ padding: "1.2rem", display: "grid", gap: "0.85rem" }}>
        <h3 style={{ margin: 0, fontSize: "1rem" }}>Hearing &amp; Deadline Notifications</h3>
        <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "0.88rem", cursor: "pointer" }}>
          <input
            type="checkbox"
            checked={emailReminders}
            onChange={(e) => setEmailReminders(e.target.checked)}
          />
          Auto-draft reminder emails for upcoming court hearings and filing deadlines
        </label>
        <label style={{ display: "grid", gap: 4, fontSize: "0.82rem", maxWidth: 280 }}>
          Urgent Alert Lead Time
          <select value={leadHours} onChange={(e) => setLeadHours(Number(e.target.value))}>
            <option value={24}>24 hours before</option>
            <option value={48}>48 hours before</option>
            <option value={72}>72 hours before</option>
          </select>
        </label>
        <div>
          <button type="button" className="nm-btn nm-btn-primary" onClick={() => void savePreferences()}>
            Save Preferences
          </button>
        </div>
      </div>

      {/* Support & FAQs */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(290px, 1fr))", gap: "1rem" }}>
        <form onSubmit={handleSupport} className="nm-card" style={{ padding: "1.2rem", display: "grid", gap: "0.7rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.45rem" }}>
            <LifeBuoy size={17} color="var(--accent)" />
            <h3 style={{ margin: 0, fontSize: "1rem" }}>Contact Support</h3>
          </div>
          <input required placeholder="Subject" value={subject} onChange={(e) => setSubject(e.target.value)} />
          <textarea required rows={3} placeholder="Describe your question or technical issue..." value={message} onChange={(e) => setMessage(e.target.value)} />
          <button type="submit" className="nm-btn nm-btn-primary" style={{ width: "fit-content" }}>
            Submit Support Inquiry
          </button>
        </form>

        <div className="nm-card" style={{ padding: "1.2rem", display: "grid", gap: "0.65rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.45rem" }}>
            <HelpCircle size={17} color="var(--accent)" />
            <h3 style={{ margin: 0, fontSize: "1rem" }}>Platform FAQs</h3>
          </div>
          {faqs.map((f, i) => (
            <details key={i} style={{ padding: "0.65rem", borderRadius: 8, background: "var(--surface-alt)", border: "1px solid var(--border)" }}>
              <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: "0.84rem" }}>{f.q}</summary>
              <p style={{ margin: "0.45rem 0 0", fontSize: "0.82rem", color: "var(--text-secondary)", lineHeight: 1.5 }}>{f.a}</p>
            </details>
          ))}
        </div>
      </div>
    </div>
  );
}
