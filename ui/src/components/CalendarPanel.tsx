"use client";

import { useEffect, useState } from "react";
import { getCalendarAll } from "../lib/api";

export function CalendarPanel({ token }: { token: string }) {
  const [events, setEvents] = useState<Record<string, unknown>[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const res = await getCalendarAll(token);
        setEvents(res.events);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load calendar");
      }
    })();
  }, [token]);

  if (error) return <p style={{ color: "var(--danger-text)" }}>{error}</p>;

  return (
    <section style={{ display: "grid", gap: "0.85rem" }}>
      <h2 style={{ margin: 0, fontSize: "1.15rem" }}>Centralized Court Calendar &amp; Deadlines</h2>
      {events.length === 0 ? (
        <p style={{ color: "var(--text-muted)" }}>No court hearings or deadlines scheduled yet. Schedule events inside any Matter.</p>
      ) : (
        events.map((ev) => (
          <div key={String(ev.id)} style={{ padding: "0.85rem", borderRadius: 8, border: "1px solid var(--border)", background: "var(--surface-alt)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem" }}>
              <strong>{String(ev.title)} — {String(ev.matter_title)}</strong>
              {ev.is_urgent_deadline ? (
                <span style={{ padding: "0.2rem 0.6rem", borderRadius: 999, background: "var(--danger-bg)", color: "var(--danger-text)", fontSize: "0.78rem", fontWeight: 700 }}>
                  URGENT ({String(ev.hours_remaining)}h left)
                </span>
              ) : (
                <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>{String(ev.event_type)}</span>
              )}
            </div>
            <div style={{ fontSize: "0.84rem", color: "var(--text-muted)", marginTop: 4 }}>
              Date: {String(ev.event_date)} | Venue: {String(ev.court_or_location || "TBD")}
            </div>
            {ev.auto_drafted_email ? (
              <details style={{ marginTop: "0.5rem" }}>
                <summary style={{ cursor: "pointer", fontSize: "0.84rem", fontWeight: 600 }}>
                  View Auto-Drafted Deadline Reminder Email
                </summary>
                <pre style={{ marginTop: "0.4rem", padding: "0.65rem", background: "var(--surface)", borderRadius: 6, whiteSpace: "pre-wrap", fontSize: "0.8rem" }}>
                  {String(ev.auto_drafted_email)}
                </pre>
              </details>
            ) : null}
          </div>
        ))
      )}
    </section>
  );
}
