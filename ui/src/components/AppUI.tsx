"use client";

import type { ReactNode } from "react";
import { AlertTriangle, CheckCircle2, Info, X } from "lucide-react";

export interface ToastItem {
  id: string;
  type: "success" | "error" | "info";
  message: string;
}

export function ToastStack({
  toasts,
  onDismiss,
}: {
  toasts: ToastItem[];
  onDismiss: (id: string) => void;
}) {
  if (toasts.length === 0) return null;
  return (
    <div
      style={{
        position: "fixed",
        bottom: "1.25rem",
        right: "1.25rem",
        zIndex: 80,
        display: "grid",
        gap: "0.5rem",
        maxWidth: 360,
      }}
    >
      {toasts.map((t) => {
        const bg =
          t.type === "error"
            ? "var(--danger-bg)"
            : t.type === "success"
            ? "var(--ok-bg)"
            : "var(--info-bg)";
        const color =
          t.type === "error"
            ? "var(--danger-text)"
            : t.type === "success"
            ? "var(--ok-text)"
            : "var(--info-text)";
        const border =
          t.type === "error"
            ? "var(--danger-border)"
            : t.type === "success"
            ? "var(--ok-border)"
            : "var(--info-border)";
        return (
          <div
            key={t.id}
            style={{
              display: "flex",
              alignItems: "center",
              gap: "0.6rem",
              padding: "0.75rem 0.9rem",
              borderRadius: 10,
              background: bg,
              color,
              border: `1px solid ${border}`,
              boxShadow: "var(--shadow-md)",
              fontSize: "0.85rem",
              fontWeight: 500,
            }}
          >
            {t.type === "error" ? (
              <AlertTriangle size={16} />
            ) : t.type === "success" ? (
              <CheckCircle2 size={16} />
            ) : (
              <Info size={16} />
            )}
            <span style={{ flex: 1 }}>{t.message}</span>
            <button
              onClick={() => onDismiss(t.id)}
              style={{ background: "none", border: "none", color, cursor: "pointer", padding: 2 }}
              aria-label="Dismiss notification"
            >
              <X size={14} />
            </button>
          </div>
        );
      })}
    </div>
  );
}

export function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel = "Delete",
  danger = true,
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  message: string;
  confirmLabel?: string;
  danger?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  if (!open) return null;
  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(9, 13, 22, 0.55)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "1rem",
        zIndex: 70,
      }}
    >
      <div className="nm-card" style={{ maxWidth: 420, width: "100%", padding: "1.25rem", boxShadow: "var(--shadow-lg)" }}>
        <h3 style={{ margin: "0 0 0.45rem", fontSize: "1.05rem" }}>{title}</h3>
        <p style={{ margin: "0 0 1.2rem", color: "var(--text-muted)", fontSize: "0.88rem", lineHeight: 1.5 }}>
          {message}
        </p>
        <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.6rem" }}>
          <button type="button" className="nm-btn nm-btn-secondary" onClick={onCancel}>
            Cancel
          </button>
          <button
            type="button"
            className={`nm-btn ${danger ? "nm-btn-danger" : "nm-btn-primary"}`}
            onClick={onConfirm}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const s = status.toLowerCase();
  let bg = "var(--surface-alt)";
  let color = "var(--text-secondary)";
  let border = "var(--border)";

  if (["active", "compliant", "approved", "low", "completed"].includes(s)) {
    bg = "var(--ok-bg)";
    color = "var(--ok-text)";
    border = "var(--ok-border)";
  } else if (["high", "critical", "non-compliant", "non_compliant", "rejected"].includes(s)) {
    bg = "var(--danger-bg)";
    color = "var(--danger-text)";
    border = "var(--danger-border)";
  } else if (["pending", "pending_review", "intake", "medium", "partially compliant", "moderate"].includes(s)) {
    bg = "var(--warn-bg)";
    color = "var(--warn-text)";
    border = "var(--warn-border)";
  } else if (["requires further review", "closed", "info"].includes(s)) {
    bg = "var(--info-bg)";
    color = "var(--info-text)";
    border = "var(--info-border)";
  }

  return (
    <span className="nm-badge" style={{ background: bg, color, borderColor: border }}>
      {status.replace(/_/g, " ")}
    </span>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div
      className="nm-card"
      style={{
        padding: "2.5rem 1.5rem",
        textAlign: "center",
        display: "grid",
        justifyItems: "center",
        gap: "0.65rem",
      }}
    >
      <div
        style={{
          width: 44,
          height: 44,
          borderRadius: 10,
          background: "var(--accent-soft)",
          color: "var(--accent)",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        {icon}
      </div>
      <h4 style={{ margin: 0, fontSize: "1rem" }}>{title}</h4>
      <p style={{ margin: 0, maxWidth: 420, fontSize: "0.86rem", color: "var(--text-muted)", lineHeight: 1.5 }}>
        {description}
      </p>
      {action ? <div style={{ marginTop: "0.35rem" }}>{action}</div> : null}
    </div>
  );
}

export function SkeletonCards({ count = 4 }: { count?: number }) {
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: "0.85rem" }}>
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="nm-card" style={{ padding: "1rem", display: "grid", gap: "0.6rem" }}>
          <div className="nm-skeleton" style={{ height: 14, width: "55%" }} />
          <div className="nm-skeleton" style={{ height: 28, width: "40%" }} />
          <div className="nm-skeleton" style={{ height: 12, width: "75%" }} />
        </div>
      ))}
    </div>
  );
}
