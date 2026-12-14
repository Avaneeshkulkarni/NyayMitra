"use client";

import { useEffect, useState } from "react";
import {
  Calendar as CalendarIcon,
  ChevronLeft,
  ChevronRight,
  Clock,
  Edit3,
  MapPin,
  Plus,
  Trash2,
  Video,
} from "lucide-react";
import {
  createCalendarEvent,
  deleteCalendarEvent,
  listCalendarEvents,
  listMatters,
  updateCalendarEvent,
  type CalendarEventRecord,
  type MatterRecord,
} from "../lib/api";
import { ConfirmDialog, StatusBadge } from "./AppUI";

const EVENT_COLORS: Record<string, { bg: string; border: string; text: string; label: string }> = {
  hearing: { bg: "var(--info-bg)", border: "var(--info-border)", text: "var(--info-text)", label: "Court Hearing" },
  deadline: { bg: "var(--danger-bg)", border: "var(--danger-border)", text: "var(--danger-text)", label: "Deadline" },
  client_meeting: { bg: "var(--ok-bg)", border: "var(--ok-border)", text: "var(--ok-text)", label: "Client Meeting" },
  consultation: { bg: "var(--accent-soft)", border: "var(--accent)", text: "var(--accent)", label: "Consultation" },
  filing: { bg: "var(--warn-bg)", border: "var(--warn-border)", text: "var(--warn-text)", label: "Filing" },
  other: { bg: "var(--surface-alt)", border: "var(--border-strong)", text: "var(--text-secondary)", label: "Other" },
};

interface Props {
  token: string;
  onToast: (type: "success" | "error" | "info", message: string) => void;
}

export function ScheduleView({ token, onToast }: Props) {
  const [events, setEvents] = useState<CalendarEventRecord[]>([]);
  const [matters, setMatters] = useState<MatterRecord[]>([]);
  const [viewMode, setViewMode] = useState<"month" | "week" | "day">("month");
  const [typeFilter, setTypeFilter] = useState("all");
  const [cursorDate, setCursorDate] = useState<Date>(() => new Date());

  // Event modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<CalendarEventRecord | null>(null);

  const [fTitle, setFTitle] = useState("");
  const [fType, setFType] = useState("hearing");
  const [fDate, setFDate] = useState("");
  const [fMatterId, setFMatterId] = useState("");
  const [fLocation, setFLocation] = useState("");
  const [fLink, setFLink] = useState("");
  const [fDesc, setFDesc] = useState("");
  const [fReminder, setFReminder] = useState(60);

  async function refresh() {
    try {
      const [evRes, matRes] = await Promise.all([
        listCalendarEvents(token, typeFilter),
        listMatters(token),
      ]);
      setEvents(evRes.events);
      setMatters(matRes.matters);
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to load schedule");
    }
  }

  useEffect(() => {
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, typeFilter]);

  function openNew(defaultDay?: Date) {
    const base = defaultDay || cursorDate;
    const isoLocal = new Date(base.getTime() - base.getTimezoneOffset() * 60000)
      .toISOString()
      .slice(0, 16);
    setEditingId(null);
    setFTitle("");
    setFType("hearing");
    setFDate(isoLocal);
    setFMatterId("");
    setFLocation("");
    setFLink("");
    setFDesc("");
    setFReminder(60);
    setModalOpen(true);
  }

  function openEdit(ev: CalendarEventRecord) {
    const dt = new Date(ev.event_date);
    const isoLocal = new Date(dt.getTime() - dt.getTimezoneOffset() * 60000)
      .toISOString()
      .slice(0, 16);
    setEditingId(ev.id);
    setFTitle(ev.title);
    setFType(ev.event_type);
    setFDate(isoLocal);
    setFMatterId(ev.matter_id || "");
    setFLocation(ev.court_or_location || "");
    setFLink(ev.meeting_link || "");
    setFDesc(ev.description || "");
    setFReminder(ev.reminder_minutes ?? 60);
    setModalOpen(true);
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    const payload = {
      title: fTitle,
      event_type: fType,
      event_date: new Date(fDate).toISOString(),
      matter_id: fMatterId || null,
      court_or_location: fLocation,
      meeting_link: fLink,
      description: fDesc,
      reminder_minutes: fReminder,
    };
    try {
      if (editingId) {
        await updateCalendarEvent(token, editingId, { ...payload, matter_id: fMatterId });
        onToast("success", "Event updated.");
      } else {
        await createCalendarEvent(token, payload);
        onToast("success", "Event scheduled.");
      }
      setModalOpen(false);
      await refresh();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to save event");
    }
  }

  async function confirmDelete() {
    if (!deleteTarget) return;
    try {
      await deleteCalendarEvent(token, deleteTarget.id);
      setDeleteTarget(null);
      onToast("success", "Event deleted.");
      await refresh();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Delete failed");
    }
  }

  function shiftDate(step: number) {
    const d = new Date(cursorDate);
    if (viewMode === "month") d.setMonth(d.getMonth() + step);
    else if (viewMode === "week") d.setDate(d.getDate() + step * 7);
    else d.setDate(d.getDate() + step);
    setCursorDate(d);
  }

  function sameYMD(a: Date, b: Date) {
    return (
      a.getFullYear() === b.getFullYear() &&
      a.getMonth() === b.getMonth() &&
      a.getDate() === b.getDate()
    );
  }

  // Month grid cells
  const year = cursorDate.getFullYear();
  const month = cursorDate.getMonth();
  const firstDay = new Date(year, month, 1);
  const startOffset = firstDay.getDay();
  const monthCells = Array.from({ length: 42 }, (_, i) => new Date(year, month, 1 - startOffset + i));

  // Week grid days
  const weekStart = new Date(cursorDate);
  weekStart.setDate(cursorDate.getDate() - cursorDate.getDay());
  const weekDays = Array.from({ length: 7 }, (_, i) => new Date(weekStart.getFullYear(), weekStart.getMonth(), weekStart.getDate() + i));

  const dayEvents = events.filter((e) => sameYMD(new Date(e.event_date), cursorDate));

  return (
    <div style={{ display: "grid", gap: "1rem" }}>
      {/* Top Toolbar */}
      <div className="nm-card" style={{ padding: "0.95rem 1.1rem", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" }}>
          <button type="button" className="nm-btn nm-btn-secondary" onClick={() => shiftDate(-1)} aria-label="Previous">
            <ChevronLeft size={16} />
          </button>
          <button type="button" className="nm-btn nm-btn-secondary" onClick={() => setCursorDate(new Date())}>
            Today
          </button>
          <button type="button" className="nm-btn nm-btn-secondary" onClick={() => shiftDate(1)} aria-label="Next">
            <ChevronRight size={16} />
          </button>
          <strong style={{ marginLeft: "0.4rem", fontSize: "1rem" }}>
            {viewMode === "day"
              ? cursorDate.toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long", year: "numeric" })
              : cursorDate.toLocaleDateString(undefined, { month: "long", year: "numeric" })}
          </strong>
        </div>

        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
          <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
            <option value="all">All Event Types</option>
            {Object.entries(EVENT_COLORS).map(([k, v]) => (
              <option key={k} value={k}>{v.label}</option>
            ))}
          </select>

          <div style={{ display: "inline-flex", border: "1px solid var(--border)", borderRadius: 8, overflow: "hidden" }}>
            {(["month", "week", "day"] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setViewMode(m)}
                style={{
                  padding: "0.42rem 0.75rem",
                  border: "none",
                  background: viewMode === m ? "var(--accent)" : "var(--surface)",
                  color: viewMode === m ? "var(--accent-text)" : "var(--text)",
                  fontSize: "0.8rem",
                  fontWeight: 600,
                  cursor: "pointer",
                  textTransform: "capitalize",
                }}
              >
                {m}
              </button>
            ))}
          </div>

          <button type="button" className="nm-btn nm-btn-primary" onClick={() => openNew()}>
            <Plus size={15} /> Schedule Event
          </button>
        </div>
      </div>

      {/* Legend */}
      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
        {Object.entries(EVENT_COLORS).map(([key, c]) => (
          <span key={key} className="nm-badge" style={{ background: c.bg, color: c.text, borderColor: c.border }}>
            {c.label}
          </span>
        ))}
      </div>

      {/* Monthly Calendar */}
      {viewMode === "month" && (
        <div className="nm-card" style={{ padding: "0.75rem", overflowX: "auto" }}>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(7, minmax(110px, 1fr))", gap: 4, minWidth: 740 }}>
            {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((d) => (
              <div key={d} style={{ padding: "0.4rem", fontSize: "0.76rem", fontWeight: 600, color: "var(--text-muted)", textAlign: "center" }}>
                {d}
              </div>
            ))}
            {monthCells.map((cell, idx) => {
              const inMonth = cell.getMonth() === month;
              const isToday = sameYMD(cell, new Date());
              const cellEvents = events.filter((e) => sameYMD(new Date(e.event_date), cell));
              return (
                <div
                  key={idx}
                  onClick={() => {
                    setCursorDate(cell);
                    if (cellEvents.length === 0) openNew(cell);
                  }}
                  style={{
                    minHeight: 96,
                    padding: "0.4rem",
                    borderRadius: 8,
                    border: `1px solid ${isToday ? "var(--accent)" : "var(--border)"}`,
                    background: inMonth ? "var(--surface)" : "var(--surface-alt)",
                    opacity: inMonth ? 1 : 0.55,
                    display: "grid",
                    alignContent: "start",
                    gap: 4,
                    cursor: "pointer",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span style={{ fontSize: "0.76rem", fontWeight: isToday ? 700 : 500, color: isToday ? "var(--accent)" : "var(--text)" }}>
                      {cell.getDate()}
                    </span>
                  </div>
                  {cellEvents.slice(0, 3).map((ev) => {
                    const style = EVENT_COLORS[ev.event_type] || EVENT_COLORS.other;
                    return (
                      <div
                        key={ev.id}
                        onClick={(e) => {
                          e.stopPropagation();
                          openEdit(ev);
                        }}
                        style={{
                          padding: "2px 5px",
                          borderRadius: 4,
                          background: style.bg,
                          color: style.text,
                          borderLeft: `3px solid ${style.border}`,
                          fontSize: "0.7rem",
                          fontWeight: 600,
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                          whiteSpace: "nowrap",
                        }}
                      >
                        {ev.title}
                      </div>
                    );
                  })}
                  {cellEvents.length > 3 && (
                    <span style={{ fontSize: "0.68rem", color: "var(--text-muted)" }}>+{cellEvents.length - 3} more</span>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Weekly Calendar */}
      {viewMode === "week" && (
        <div className="nm-card" style={{ padding: "0.85rem", overflowX: "auto" }}>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(7, minmax(130px, 1fr))", gap: "0.5rem", minWidth: 820 }}>
            {weekDays.map((day) => {
              const evs = events.filter((e) => sameYMD(new Date(e.event_date), day));
              const isToday = sameYMD(day, new Date());
              return (
                <div key={day.toISOString()} style={{ padding: "0.65rem", borderRadius: 8, border: `1px solid ${isToday ? "var(--accent)" : "var(--border)"}`, background: "var(--surface-alt)", minHeight: 240, display: "grid", alignContent: "start", gap: "0.5rem" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <strong style={{ fontSize: "0.82rem", color: isToday ? "var(--accent)" : "var(--text)" }}>
                      {day.toLocaleDateString(undefined, { weekday: "short", day: "numeric" })}
                    </strong>
                    <button type="button" onClick={() => openNew(day)} style={{ background: "none", border: "none", color: "var(--accent)", cursor: "pointer" }}>
                      <Plus size={14} />
                    </button>
                  </div>
                  {evs.map((ev) => {
                    const style = EVENT_COLORS[ev.event_type] || EVENT_COLORS.other;
                    return (
                      <div key={ev.id} onClick={() => openEdit(ev)} style={{ padding: "0.45rem", borderRadius: 6, background: style.bg, color: style.text, border: `1px solid ${style.border}`, fontSize: "0.76rem", cursor: "pointer" }}>
                        <div style={{ fontWeight: 700 }}>{ev.title}</div>
                        <div>{new Date(ev.event_date).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</div>
                      </div>
                    );
                  })}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Daily View */}
      {viewMode === "day" && (
        <div className="nm-card" style={{ padding: "1.1rem", display: "grid", gap: "0.75rem" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <h3 style={{ margin: 0, fontSize: "0.98rem" }}>
              Schedule for {cursorDate.toLocaleDateString()} ({dayEvents.length} events)
            </h3>
            <button type="button" className="nm-btn nm-btn-secondary" onClick={() => openNew(cursorDate)}>
              <Plus size={14} /> Add on This Day
            </button>
          </div>
          {dayEvents.length === 0 ? (
            <p style={{ margin: 0, fontSize: "0.85rem", color: "var(--text-muted)" }}>No events scheduled for this date.</p>
          ) : (
            dayEvents.map((ev) => {
              const style = EVENT_COLORS[ev.event_type] || EVENT_COLORS.other;
              return (
                <div key={ev.id} style={{ padding: "0.85rem", borderRadius: 10, border: `1px solid ${style.border}`, background: style.bg, display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.75rem" }}>
                  <div>
                    <strong style={{ color: style.text }}>{ev.title}</strong>
                    <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)", marginTop: 3 }}>
                      {new Date(ev.event_date).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })} · {ev.matter_title}
                      {ev.court_or_location ? ` · ${ev.court_or_location}` : ""}
                    </div>
                  </div>
                  <div style={{ display: "flex", gap: "0.4rem" }}>
                    <button type="button" className="nm-btn nm-btn-secondary" onClick={() => openEdit(ev)}><Edit3 size={14} /></button>
                    <button type="button" className="nm-btn nm-btn-danger" onClick={() => setDeleteTarget(ev)}><Trash2 size={14} /></button>
                  </div>
                </div>
              );
            })
          )}
        </div>
      )}

      {/* Upcoming Events List */}
      <div className="nm-card" style={{ padding: "1.1rem", display: "grid", gap: "0.75rem" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
          <CalendarIcon size={17} color="var(--accent)" />
          <h3 style={{ margin: 0, fontSize: "0.98rem" }}>All Scheduled Hearings, Meetings &amp; Deadlines ({events.length})</h3>
        </div>
        {events.length === 0 ? (
          <p style={{ margin: 0, fontSize: "0.85rem", color: "var(--text-muted)" }}>
            No events scheduled yet. Click &ldquo;Schedule Event&rdquo; to add a court hearing, meeting, consultation, or deadline.
          </p>
        ) : (
          <div style={{ display: "grid", gap: "0.6rem" }}>
            {events.map((ev) => {
              const style = EVENT_COLORS[ev.event_type] || EVENT_COLORS.other;
              return (
                <div key={ev.id} style={{ padding: "0.85rem 1rem", borderRadius: 10, border: "1px solid var(--border)", background: "var(--surface-alt)", display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "0.75rem" }}>
                  <div style={{ display: "grid", gap: "0.3rem" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" }}>
                      <strong style={{ fontSize: "0.92rem" }}>{ev.title}</strong>
                      <span className="nm-badge" style={{ background: style.bg, color: style.text, borderColor: style.border }}>
                        {style.label}
                      </span>
                      {ev.is_urgent_deadline && <StatusBadge status="high" />}
                    </div>
                    <div style={{ display: "flex", gap: "0.85rem", flexWrap: "wrap", fontSize: "0.8rem", color: "var(--text-muted)" }}>
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                        <Clock size={13} /> {new Date(ev.event_date).toLocaleString()}
                      </span>
                      <span>Case: <strong>{ev.matter_title}</strong></span>
                      {ev.court_or_location && (
                        <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                          <MapPin size={13} /> {ev.court_or_location}
                        </span>
                      )}
                      {ev.meeting_link && (
                        <a href={ev.meeting_link} target="_blank" rel="noreferrer" style={{ display: "inline-flex", alignItems: "center", gap: 4, color: "var(--accent)" }}>
                          <Video size={13} /> Meeting Link
                        </a>
                      )}
                    </div>
                    {ev.description && <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)" }}>{ev.description}</div>}
                    {ev.auto_drafted_email && (
                      <details style={{ marginTop: 4 }}>
                        <summary style={{ cursor: "pointer", fontSize: "0.78rem", fontWeight: 600, color: "var(--accent)" }}>
                          Auto-Drafted Deadline Reminder Email
                        </summary>
                        <pre style={{ marginTop: 6, padding: "0.65rem", borderRadius: 6, background: "var(--surface)", border: "1px solid var(--border)", whiteSpace: "pre-wrap", fontSize: "0.78rem" }}>
                          {ev.auto_drafted_email}
                        </pre>
                      </details>
                    )}
                  </div>
                  <div style={{ display: "flex", gap: "0.4rem" }}>
                    <button type="button" className="nm-btn nm-btn-secondary" onClick={() => openEdit(ev)}><Edit3 size={14} /></button>
                    <button type="button" className="nm-btn nm-btn-danger" onClick={() => setDeleteTarget(ev)}><Trash2 size={14} /></button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Add / Edit Event Modal */}
      {modalOpen && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(9,13,22,0.55)", display: "flex", alignItems: "center", justifyContent: "center", padding: "1rem", zIndex: 60 }}>
          <form onSubmit={handleSave} className="nm-card" style={{ width: "100%", maxWidth: 540, padding: "1.35rem", display: "grid", gap: "0.75rem", boxShadow: "var(--shadow-lg)" }}>
            <h3 style={{ margin: 0 }}>{editingId ? "Edit Scheduled Event" : "Schedule Appointment / Hearing"}</h3>
            <input required placeholder="Event Title" value={fTitle} onChange={(e) => setFTitle(e.target.value)} />
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.6rem" }}>
              <select value={fType} onChange={(e) => setFType(e.target.value)}>
                <option value="hearing">Court Hearing</option>
                <option value="client_meeting">Client Meeting</option>
                <option value="consultation">Consultation</option>
                <option value="deadline">Filing Deadline</option>
                <option value="filing">Filing</option>
                <option value="other">Other</option>
              </select>
              <input type="datetime-local" required value={fDate} onChange={(e) => setFDate(e.target.value)} />
            </div>
            <select value={fMatterId} onChange={(e) => setFMatterId(e.target.value)}>
              <option value="">General Schedule (No Linked Case)</option>
              {matters.map((m) => (
                <option key={m.id} value={m.id}>{m.title} ({m.case_number || "No #"})</option>
              ))}
            </select>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.6rem" }}>
              <input placeholder="Court Hall / Office Address" value={fLocation} onChange={(e) => setFLocation(e.target.value)} />
              <input placeholder="Video Meeting Link (Optional)" value={fLink} onChange={(e) => setFLink(e.target.value)} />
            </div>
            <label style={{ display: "grid", gap: 4, fontSize: "0.78rem", color: "var(--text-muted)" }}>
              Reminder Lead Time
              <select value={fReminder} onChange={(e) => setFReminder(Number(e.target.value))}>
                <option value={15}>15 minutes before</option>
                <option value={60}>1 hour before</option>
                <option value={1440}>1 day before</option>
                <option value={4320}>3 days before</option>
              </select>
            </label>
            <textarea rows={3} placeholder="Agenda, preparation notes, or judge/bench details..." value={fDesc} onChange={(e) => setFDesc(e.target.value)} />
            <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.55rem" }}>
              <button type="button" className="nm-btn nm-btn-secondary" onClick={() => setModalOpen(false)}>Cancel</button>
              <button type="submit" className="nm-btn nm-btn-primary">{editingId ? "Save Changes" : "Schedule Event"}</button>
            </div>
          </form>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Scheduled Event"
        message={`Remove "${deleteTarget?.title || ""}" from your calendar?`}
        confirmLabel="Delete Event"
        onConfirm={() => void confirmDelete()}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
