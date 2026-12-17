"use client";

import { useEffect, useState } from "react";
import {
  AlertCircle,
  Bell,
  Briefcase,
  CalendarPlus,
  CheckCircle2,
  Clock,
  FileText,
  FileUp,
  FolderKanban,
  Plus,
  Sparkles,
} from "lucide-react";
import { API_BASE, getDashboard, type AuthUser } from "../lib/api";
import { SkeletonCards, StatusBadge } from "./AppUI";

export type NavSection =
  | "dashboard"
  | "cases"
  | "assistant"
  | "compliance"
  | "analyzer"
  | "schedule"
  | "contacts"
  | "profile"
  | "settings"
  | "faq";

interface Props {
  token: string;
  user: AuthUser;
  onNavigate: (section: NavSection, matterId?: string) => void;
}

export function DashboardView({ token, user, onNavigate }: Props) {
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

  if (error) {
    return (
      <div className="nm-card" style={{ padding: "1.25rem", color: "var(--danger-text)", borderColor: "var(--danger-border)" }}>
        {error}
      </div>
    );
  }
  if (!data) return <SkeletonCards count={4} />;

  const lawyer = (data.lawyer ?? {}) as Record<string, unknown>;
  const metrics = (data.metrics ?? {}) as Record<string, number>;
  const charts = (data.charts ?? {}) as {
    status_distribution?: { label: string; value: number; key: string }[];
    category_distribution?: { label: string; value: number }[];
    monthly_activity?: { month: string; cases: number; events: number }[];
  };
  const upcomingEvents = (data.upcoming_events ?? []) as Record<string, unknown>[];
  const recentActivities = (data.recent_activities ?? []) as Record<string, unknown>[];
  const recentDocs = (data.recent_documents ?? []) as Record<string, unknown>[];
  const notifications = (data.notifications ?? []) as Record<string, unknown>[];

  const statusDist = charts.status_distribution ?? [];
  const totalStatus = Math.max(
    1,
    statusDist.reduce((acc, s) => acc + (s.value || 0), 0)
  );
  const categoryDist = charts.category_distribution ?? [];
  const maxCat = Math.max(1, ...categoryDist.map((c) => c.value || 0));
  const monthly = charts.monthly_activity ?? [];
  const maxMonth = Math.max(1, ...monthly.map((m) => Math.max(m.cases || 0, m.events || 0)));

  const statusColors: Record<string, string> = {
    active: "#2563eb",
    pending: "#d97706",
    completed: "#059669",
  };

  // Compute SVG donut arc segments
  let cumulativePct = 0;
  const donutSegments = statusDist.map((item) => {
    const pct = (item.value || 0) / totalStatus;
    const startPct = cumulativePct;
    cumulativePct += pct;
    return { ...item, pct, startPct };
  });

  const kpis = [
    { label: "Total Cases", val: metrics.total_cases ?? 0, icon: <Briefcase size={18} />, accent: "var(--accent)" },
    { label: "Active Cases", val: metrics.active_cases ?? 0, icon: <FolderKanban size={18} />, accent: "#2563eb" },
    { label: "Pending Cases", val: metrics.pending_cases ?? 0, icon: <Clock size={18} />, accent: "#d97706" },
    { label: "Completed Cases", val: metrics.completed_cases ?? 0, icon: <CheckCircle2 size={18} />, accent: "#059669" },
  ];

  const avatarSrc = user.avatar_url ? `${API_BASE}${user.avatar_url}` : null;

  return (
    <div style={{ display: "grid", gap: "1.25rem" }}>
      {/* Welcome & Lawyer Profile Summary */}
      <div
        className="nm-card"
        style={{
          padding: "1.25rem 1.4rem",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "1rem",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "0.95rem" }}>
          <div
            style={{
              width: 50,
              height: 50,
              borderRadius: 12,
              background: "var(--accent-soft)",
              color: "var(--accent)",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              fontWeight: 700,
              fontSize: "1.1rem",
              overflow: "hidden",
              border: "1px solid var(--border)",
            }}
          >
            {avatarSrc ? (
              <img src={avatarSrc} alt={user.full_name} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
            ) : (
              user.full_name.slice(0, 2).toUpperCase()
            )}
          </div>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" }}>
              <h2 style={{ margin: 0, fontSize: "1.25rem", letterSpacing: "-0.02em" }}>
                Welcome back, {String(lawyer.full_name || user.full_name)}
              </h2>
              {lawyer.verified_badge ? (
                <span className="nm-badge" style={{ background: "var(--ok-bg)", color: "var(--ok-text)", borderColor: "var(--ok-border)" }}>
                  Verified Practitioner
                </span>
              ) : null}
            </div>
            <p style={{ margin: "0.25rem 0 0", fontSize: "0.84rem", color: "var(--text-muted)" }}>
              {String(lawyer.designation || user.designation || "Advocate")}
              {lawyer.bar_council_id ? ` · Bar ID: ${String(lawyer.bar_council_id)}` : ""}
              {lawyer.state_bar_council ? ` · ${String(lawyer.state_bar_council)}` : ""}
              {lawyer.specialization ? ` · ${String(lawyer.specialization)}` : ""}
            </p>
          </div>
        </div>

        {/* Quick Actions */}
        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
          <button className="nm-btn nm-btn-primary" onClick={() => onNavigate("cases")}>
            <Plus size={15} /> New Case
          </button>
          <button className="nm-btn nm-btn-secondary" onClick={() => onNavigate("analyzer")}>
            <FileUp size={15} /> Upload Document
          </button>
          <button className="nm-btn nm-btn-secondary" onClick={() => onNavigate("schedule")}>
            <CalendarPlus size={15} /> Schedule Appointment
          </button>
          <button className="nm-btn nm-btn-secondary" onClick={() => onNavigate("assistant")}>
            <Sparkles size={15} /> Ask AI Assistant
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: "0.9rem" }}>
        {kpis.map((k) => (
          <div key={k.label} className="nm-card" style={{ padding: "1.05rem 1.15rem", display: "grid", gap: "0.4rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", color: "var(--text-muted)", fontSize: "0.82rem", fontWeight: 500 }}>
              <span>{k.label}</span>
              <span style={{ color: k.accent }}>{k.icon}</span>
            </div>
            <div style={{ fontSize: "1.75rem", fontWeight: 700, letterSpacing: "-0.02em" }}>{k.val}</div>
            <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>
              {k.label === "Active Cases"
                ? `${metrics.high_priority_actions ?? 0} high priority`
                : k.label === "Total Cases"
                ? `${metrics.total_contacts ?? 0} contacts · ${metrics.total_documents ?? 0} docs`
                : k.label === "Pending Cases"
                ? `${metrics.upcoming_deadlines ?? 0} deadlines in 7d`
                : "Closed & resolved matters"}
            </div>
          </div>
        ))}
      </div>

      {/* Charts Row */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: "1rem" }}>
        {/* Case Status Distribution Donut */}
        <div className="nm-card" style={{ padding: "1.1rem", display: "grid", gap: "0.85rem" }}>
          <h3 style={{ margin: 0, fontSize: "0.95rem" }}>Case Status Overview</h3>
          <div style={{ display: "flex", alignItems: "center", gap: "1.25rem", flexWrap: "wrap" }}>
            <svg width="116" height="116" viewBox="0 0 36 36">
              <circle cx="18" cy="18" r="14" fill="none" stroke="var(--surface-alt)" strokeWidth="4.5" />
              {metrics.total_cases > 0 &&
                donutSegments.map((seg) => {
                  const dash = seg.pct * 87.96;
                  const offset = -seg.startPct * 87.96;
                  return (
                    <circle
                      key={seg.key}
                      cx="18"
                      cy="18"
                      r="14"
                      fill="none"
                      stroke={statusColors[seg.key] || "#64748b"}
                      strokeWidth="4.5"
                      strokeDasharray={`${dash} 87.96`}
                      strokeDashoffset={offset}
                      transform="rotate(-90 18 18)"
                    />
                  );
                })}
              <text x="18" y="19.5" textAnchor="middle" fill="var(--text)" fontSize="6.5" fontWeight="700">
                {metrics.total_cases ?? 0}
              </text>
            </svg>
            <div style={{ display: "grid", gap: "0.45rem", flex: 1 }}>
              {statusDist.map((s) => (
                <div key={s.key} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: "0.84rem" }}>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 7 }}>
                    <span style={{ width: 9, height: 9, borderRadius: 2, background: statusColors[s.key] || "#64748b" }} />
                    {s.label}
                  </span>
                  <strong>{s.value}</strong>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Category Breakdown */}
        <div className="nm-card" style={{ padding: "1.1rem", display: "grid", gap: "0.75rem" }}>
          <h3 style={{ margin: 0, fontSize: "0.95rem" }}>Cases by Practice Category</h3>
          {categoryDist.length === 0 ? (
            <p style={{ margin: 0, fontSize: "0.84rem", color: "var(--text-muted)" }}>
              Create cases to visualize practice area distribution.
            </p>
          ) : (
            <div style={{ display: "grid", gap: "0.55rem" }}>
              {categoryDist.map((cat) => (
                <div key={cat.label} style={{ display: "grid", gap: "0.25rem" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.8rem" }}>
                    <span>{cat.label}</span>
                    <strong>{cat.value}</strong>
                  </div>
                  <div style={{ height: 7, borderRadius: 999, background: "var(--surface-alt)", overflow: "hidden" }}>
                    <div
                      style={{
                        height: "100%",
                        width: `${Math.round((cat.value / maxCat) * 100)}%`,
                        background: "var(--accent)",
                        borderRadius: 999,
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* 6-Month Activity Bar Chart */}
        <div className="nm-card" style={{ padding: "1.1rem", display: "grid", gap: "0.75rem" }}>
          <h3 style={{ margin: 0, fontSize: "0.95rem" }}>6-Month Cases &amp; Schedule Activity</h3>
          <div style={{ display: "flex", alignItems: "flex-end", gap: "0.55rem", height: 112, paddingTop: "0.5rem" }}>
            {monthly.map((m) => (
              <div key={m.month} style={{ flex: 1, display: "grid", justifyItems: "center", gap: 4 }}>
                <div style={{ display: "flex", alignItems: "flex-end", gap: 3, height: 78 }}>
                  <div
                    title={`${m.cases} cases`}
                    style={{
                      width: 10,
                      height: `${Math.max(4, Math.round((m.cases / maxMonth) * 76))}px`,
                      background: "var(--accent)",
                      borderRadius: "3px 3px 0 0",
                    }}
                  />
                  <div
                    title={`${m.events} events`}
                    style={{
                      width: 10,
                      height: `${Math.max(4, Math.round((m.events / maxMonth) * 76))}px`,
                      background: "#10b981",
                      borderRadius: "3px 3px 0 0",
                    }}
                  />
                </div>
                <span style={{ fontSize: "0.68rem", color: "var(--text-muted)" }}>{m.month.split(" ")[0]}</span>
              </div>
            ))}
          </div>
          <div style={{ display: "flex", gap: "1rem", fontSize: "0.75rem", color: "var(--text-muted)" }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
              <span style={{ width: 8, height: 8, borderRadius: 2, background: "var(--accent)" }} /> Cases Opened
            </span>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
              <span style={{ width: 8, height: 8, borderRadius: 2, background: "#10b981" }} /> Scheduled Events
            </span>
          </div>
        </div>
      </div>

      {/* Bottom Operational Panels */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: "1rem" }}>
        {/* Upcoming Hearings & Appointments */}
        <div className="nm-card" style={{ padding: "1.1rem", display: "grid", gap: "0.75rem", alignContent: "start" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <h3 style={{ margin: 0, fontSize: "0.95rem" }}>Upcoming Hearings &amp; Appointments</h3>
            <button className="nm-btn nm-btn-secondary" style={{ padding: "0.28rem 0.6rem", fontSize: "0.76rem" }} onClick={() => onNavigate("schedule")}>
              View Calendar
            </button>
          </div>
          {upcomingEvents.length === 0 ? (
            <p style={{ margin: 0, fontSize: "0.84rem", color: "var(--text-muted)" }}>
              No upcoming hearings or appointments scheduled.
            </p>
          ) : (
            <div style={{ display: "grid", gap: "0.5rem" }}>
              {upcomingEvents.slice(0, 5).map((ev) => (
                <div
                  key={String(ev.id)}
                  style={{
                    padding: "0.65rem 0.75rem",
                    borderRadius: 8,
                    border: "1px solid var(--border)",
                    background: "var(--surface-alt)",
                    display: "flex",
                    justifyContent: "space-between",
                    gap: "0.5rem",
                    alignItems: "center",
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontWeight: 600, fontSize: "0.85rem", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {String(ev.title)}
                    </div>
                    <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>
                      {String(ev.matter_title)} · {new Date(String(ev.event_date)).toLocaleString()}
                    </div>
                  </div>
                  <StatusBadge status={ev.is_urgent ? "high" : String(ev.event_type)} />
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Notifications & Reminders */}
        <div className="nm-card" style={{ padding: "1.1rem", display: "grid", gap: "0.75rem", alignContent: "start" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.45rem" }}>
            <Bell size={16} color="var(--accent)" />
            <h3 style={{ margin: 0, fontSize: "0.95rem" }}>Notifications &amp; Reminders</h3>
          </div>
          {notifications.length === 0 ? (
            <p style={{ margin: 0, fontSize: "0.84rem", color: "var(--text-muted)" }}>
              All caught up. No urgent reminders within the next 72 hours.
            </p>
          ) : (
            <div style={{ display: "grid", gap: "0.5rem" }}>
              {notifications.slice(0, 5).map((n) => (
                <div
                  key={String(n.id)}
                  onClick={() => n.matter_id && onNavigate("cases", String(n.matter_id))}
                  style={{
                    padding: "0.65rem 0.75rem",
                    borderRadius: 8,
                    border: "1px solid var(--border)",
                    background: n.severity === "high" ? "var(--danger-bg)" : "var(--warn-bg)",
                    color: n.severity === "high" ? "var(--danger-text)" : "var(--warn-text)",
                    cursor: n.matter_id ? "pointer" : "default",
                    display: "flex",
                    gap: "0.55rem",
                    alignItems: "flex-start",
                  }}
                >
                  <AlertCircle size={15} style={{ marginTop: 2, flexShrink: 0 }} />
                  <div>
                    <div style={{ fontWeight: 600, fontSize: "0.83rem" }}>{String(n.title)}</div>
                    <div style={{ fontSize: "0.76rem", opacity: 0.9 }}>{String(n.detail)}</div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Recent Case Activities */}
        <div className="nm-card" style={{ padding: "1.1rem", display: "grid", gap: "0.75rem", alignContent: "start" }}>
          <h3 style={{ margin: 0, fontSize: "0.95rem" }}>Recent Case Activities</h3>
          {recentActivities.length === 0 ? (
            <p style={{ margin: 0, fontSize: "0.84rem", color: "var(--text-muted)" }}>
              Case updates, uploads, and milestones will appear here.
            </p>
          ) : (
            <div style={{ display: "grid", gap: "0.5rem" }}>
              {recentActivities.slice(0, 6).map((act) => (
                <div
                  key={String(act.id)}
                  onClick={() => onNavigate("cases", String(act.matter_id))}
                  style={{
                    padding: "0.55rem 0.7rem",
                    borderLeft: "3px solid var(--accent)",
                    background: "var(--surface-alt)",
                    borderRadius: "0 8px 8px 0",
                    cursor: "pointer",
                  }}
                >
                  <div style={{ fontSize: "0.83rem", fontWeight: 600 }}>
                    {String(act.event_title)} · <span style={{ color: "var(--text-muted)", fontWeight: 500 }}>{String(act.matter_title)}</span>
                  </div>
                  <div style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>{String(act.detail)}</div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Recently Uploaded Documents */}
        <div className="nm-card" style={{ padding: "1.1rem", display: "grid", gap: "0.75rem", alignContent: "start" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <h3 style={{ margin: 0, fontSize: "0.95rem" }}>Recently Uploaded Documents</h3>
            <button className="nm-btn nm-btn-secondary" style={{ padding: "0.28rem 0.6rem", fontSize: "0.76rem" }} onClick={() => onNavigate("analyzer")}>
              Analyzer
            </button>
          </div>
          {recentDocs.length === 0 ? (
            <p style={{ margin: 0, fontSize: "0.84rem", color: "var(--text-muted)" }}>
              No documents uploaded yet.
            </p>
          ) : (
            <div style={{ display: "grid", gap: "0.5rem" }}>
              {recentDocs.slice(0, 5).map((doc) => (
                <div
                  key={String(doc.id)}
                  style={{
                    padding: "0.6rem 0.75rem",
                    borderRadius: 8,
                    border: "1px solid var(--border)",
                    background: "var(--surface-alt)",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: "0.5rem",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", minWidth: 0 }}>
                    <FileText size={15} color="var(--accent)" />
                    <span style={{ fontSize: "0.84rem", fontWeight: 500, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {String(doc.filename)}
                    </span>
                  </div>
                  <StatusBadge status={String(doc.overall_risk || "analyzed")} />
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
