"use client";

import { useEffect, useState } from "react";
import { getDashboard } from "../lib/api";

interface Props {
  token: string;
  onSelectMatter: (matterId: string) => void;
}

export function LawyerDashboard({ token, onSelectMatter }: Props) {
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        setData(await getDashboard(token));
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load dashboard");
      }
    })();
  }, [token]);

  if (error) return <p style={{ color: "var(--danger-text)" }}>{error}</p>;
  if (!data) return <p style={{ color: "var(--text-muted)" }}>Loading practitioner dashboard...</p>;

  const lawyer = (data.lawyer ?? {}) as Record<string, unknown>;
  const metrics = (data.metrics ?? {}) as Record<string, number>;
  const recentDocs = (data.recent_documents ?? []) as Record<string, unknown>[];
  const matters = (data.matters ?? []) as Record<string, unknown>[];

  return (
    <section style={{ display: "grid", gap: "1.25rem" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
        <div>
          <h2 style={{ margin: 0 }}>{String(lawyer.full_name || "Practitioner")}</h2>
          <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
            {String(lawyer.bar_council_id || "")} | {String(lawyer.state_bar_council || "")}
          </span>
        </div>
        {lawyer.verified_badge ? (
          <span style={{ padding: "0.35rem 0.75rem", borderRadius: 999, background: "var(--ok-bg)", color: "var(--ok-text)", fontWeight: 600, fontSize: "0.82rem" }}>
            ✓ Verified Legal Practitioner
          </span>
        ) : null}
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: "0.75rem" }}>
        {[
          ["Active Matters", metrics.active_matters ?? 0],
          ["Pending Reviews", metrics.pending_reviews ?? 0],
          ["Upcoming Deadlines (7d)", metrics.upcoming_deadlines ?? 0],
          ["High-Priority Actions", metrics.high_priority_actions ?? 0],
        ].map(([label, val]) => (
          <div key={String(label)} style={{ padding: "1rem", borderRadius: 8, border: "1px solid var(--border)", background: "var(--surface-alt)" }}>
            <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>{label}</div>
            <div style={{ fontSize: "1.65rem", fontWeight: 700, marginTop: "0.25rem" }}>{val}</div>
          </div>
        ))}
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: "1rem" }}>
        <div style={{ padding: "1rem", borderRadius: 8, border: "1px solid var(--border)" }}>
          <h3 style={{ marginTop: 0, fontSize: "1rem" }}>Recent Matter Files</h3>
          {matters.length === 0 ? (
            <p style={{ color: "var(--text-muted)", fontSize: "0.9rem" }}>No matters yet. Create one in Matters &amp; Intake.</p>
          ) : (
            <div style={{ display: "grid", gap: "0.5rem" }}>
              {matters.slice(0, 5).map((m) => (
                <button
                  key={String(m.id)}
                  onClick={() => onSelectMatter(String(m.id))}
                  style={{ textAlign: "left", padding: "0.65rem", borderRadius: 6, border: "1px solid var(--border)", background: "var(--surface-alt)", color: "var(--text)", cursor: "pointer" }}
                >
                  <strong>{String(m.title)}</strong>
                  <div style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                    {String(m.status)} | {String(m.priority)} priority | via {String(m.source_channel)}
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        <div style={{ padding: "1rem", borderRadius: 8, border: "1px solid var(--border)" }}>
          <h3 style={{ marginTop: 0, fontSize: "1rem" }}>Recent Analyzed Documents</h3>
          {recentDocs.length === 0 ? (
            <p style={{ color: "var(--text-muted)", fontSize: "0.9rem" }}>No documents uploaded to matters yet.</p>
          ) : (
            <div style={{ display: "grid", gap: "0.5rem" }}>
              {recentDocs.map((d) => (
                <div key={String(d.id)} style={{ padding: "0.65rem", borderRadius: 6, border: "1px solid var(--border)", background: "var(--surface-alt)", fontSize: "0.85rem" }}>
                  <strong>{String(d.filename)}</strong>
                  <div style={{ color: "var(--text-muted)" }}>Risk: {String(d.overall_risk)}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
