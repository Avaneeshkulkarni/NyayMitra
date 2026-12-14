"use client";

import { useEffect, useState } from "react";
import { Building2, Edit3, Mail, MapPin, Phone, Plus, Search, Trash2, Users } from "lucide-react";
import {
  createContact,
  deleteContact,
  listContacts,
  listMatters,
  updateContact,
  type ContactRecord,
  type MatterRecord,
} from "../lib/api";
import { ConfirmDialog, EmptyState, StatusBadge } from "./AppUI";

const CONTACT_TYPES = [
  "Client",
  "Opposing Counsel",
  "Advocate",
  "Court Official",
  "Witness",
  "Expert",
  "Other",
];

interface Props {
  token: string;
  onToast: (type: "success" | "error" | "info", message: string) => void;
}

export function ContactsView({ token, onToast }: Props) {
  const [contacts, setContacts] = useState<ContactRecord[]>([]);
  const [matters, setMatters] = useState<MatterRecord[]>([]);
  const [searchQ, setSearchQ] = useState("");
  const [typeFilter, setTypeFilter] = useState("all");
  const [selected, setSelected] = useState<ContactRecord | null>(null);

  const [modalOpen, setModalOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<ContactRecord | null>(null);

  const [fName, setFName] = useState("");
  const [fEmail, setFEmail] = useState("");
  const [fPhone, setFPhone] = useState("");
  const [fAddress, setFAddress] = useState("");
  const [fOrg, setFOrg] = useState("");
  const [fType, setFType] = useState("Client");
  const [fNotes, setFNotes] = useState("");
  const [fMatterIds, setFMatterIds] = useState<string[]>([]);

  async function refresh() {
    try {
      const [cRes, mRes] = await Promise.all([
        listContacts(token, searchQ, typeFilter),
        listMatters(token),
      ]);
      setContacts(cRes.contacts);
      setMatters(mRes.matters);
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to load contacts");
    }
  }

  useEffect(() => {
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, typeFilter]);

  function openNew() {
    setEditingId(null);
    setFName("");
    setFEmail("");
    setFPhone("");
    setFAddress("");
    setFOrg("");
    setFType("Client");
    setFNotes("");
    setFMatterIds([]);
    setModalOpen(true);
  }

  function openEdit(c: ContactRecord) {
    setEditingId(c.id);
    setFName(c.full_name);
    setFEmail(c.email);
    setFPhone(c.phone);
    setFAddress(c.address);
    setFOrg(c.organization);
    setFType(c.contact_type);
    setFNotes(c.notes);
    setFMatterIds(c.associated_matter_ids || []);
    setModalOpen(true);
  }

  function toggleMatterId(mid: string) {
    setFMatterIds((prev) => (prev.includes(mid) ? prev.filter((id) => id !== mid) : [...prev, mid]));
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    const payload = {
      full_name: fName,
      email: fEmail,
      phone: fPhone,
      address: fAddress,
      organization: fOrg,
      contact_type: fType,
      associated_matter_ids: fMatterIds,
      notes: fNotes,
    };
    try {
      if (editingId) {
        const res = await updateContact(token, editingId, payload);
        setSelected(res.contact);
        onToast("success", "Contact updated.");
      } else {
        const res = await createContact(token, payload);
        setSelected(res.contact);
        onToast("success", "Contact added.");
      }
      setModalOpen(false);
      await refresh();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to save contact");
    }
  }

  async function confirmDelete() {
    if (!deleteTarget) return;
    try {
      await deleteContact(token, deleteTarget.id);
      if (selected?.id === deleteTarget.id) setSelected(null);
      setDeleteTarget(null);
      onToast("success", "Contact deleted.");
      await refresh();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Delete failed");
    }
  }

  return (
    <div style={{ display: "grid", gap: "1rem" }}>
      <div className="nm-card" style={{ padding: "0.95rem 1.1rem", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flex: 1, minWidth: 220 }}>
          <Search size={16} color="var(--text-muted)" />
          <input
            placeholder="Search contacts by name, email, phone, organization..."
            value={searchQ}
            onChange={(e) => setSearchQ(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && void refresh()}
            style={{ flex: 1 }}
          />
          <button type="button" className="nm-btn nm-btn-secondary" onClick={() => void refresh()}>
            Search
          </button>
        </div>

        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
          <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
            <option value="all">All Contact Types</option>
            {CONTACT_TYPES.map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
          <button type="button" className="nm-btn nm-btn-primary" onClick={openNew}>
            <Plus size={15} /> Add Contact
          </button>
        </div>
      </div>

      {contacts.length === 0 ? (
        <EmptyState
          icon={<Users size={22} />}
          title="No professional contacts yet"
          description="Keep clients, opposing counsel, advocates, and court officials organized and linked to your cases."
          action={
            <button type="button" className="nm-btn nm-btn-primary" onClick={openNew}>
              <Plus size={15} /> Add First Contact
            </button>
          }
        />
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "minmax(260px, 340px) 1fr", gap: "1rem", alignItems: "start" }}>
          <div className="nm-card" style={{ padding: "0.75rem", display: "grid", gap: "0.45rem", maxHeight: "75vh", overflowY: "auto" }}>
            {contacts.map((c) => {
              const active = selected?.id === c.id;
              return (
                <div
                  key={c.id}
                  onClick={() => setSelected(c)}
                  style={{
                    padding: "0.75rem",
                    borderRadius: 9,
                    border: `1px solid ${active ? "var(--accent)" : "var(--border)"}`,
                    background: active ? "var(--accent-soft)" : "var(--surface-alt)",
                    cursor: "pointer",
                    display: "grid",
                    gap: "0.25rem",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                    <strong style={{ fontSize: "0.88rem" }}>{c.full_name}</strong>
                    <StatusBadge status={c.contact_type} />
                  </div>
                  <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>
                    {c.organization || c.email || c.phone || "No contact info"}
                  </div>
                </div>
              );
            })}
          </div>

          {selected ? (
            <div className="nm-card" style={{ padding: "1.25rem", display: "grid", gap: "0.95rem" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "0.75rem", borderBottom: "1px solid var(--border)", paddingBottom: "0.85rem" }}>
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                    <h3 style={{ margin: 0 }}>{selected.full_name}</h3>
                    <StatusBadge status={selected.contact_type} />
                  </div>
                  {selected.organization && (
                    <div style={{ display: "flex", alignItems: "center", gap: 5, fontSize: "0.82rem", color: "var(--text-muted)", marginTop: 4 }}>
                      <Building2 size={14} /> {selected.organization}
                    </div>
                  )}
                </div>
                <div style={{ display: "flex", gap: "0.45rem" }}>
                  <button type="button" className="nm-btn nm-btn-secondary" onClick={() => openEdit(selected)}>
                    <Edit3 size={14} /> Edit
                  </button>
                  <button type="button" className="nm-btn nm-btn-danger" onClick={() => setDeleteTarget(selected)}>
                    <Trash2 size={14} /> Delete
                  </button>
                </div>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: "0.75rem" }}>
                <div style={{ padding: "0.75rem", borderRadius: 8, background: "var(--surface-alt)", border: "1px solid var(--border)", fontSize: "0.84rem" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 5, color: "var(--text-muted)", fontSize: "0.75rem" }}>
                    <Mail size={13} /> Email
                  </div>
                  <div style={{ marginTop: 3 }}>{selected.email || "Not provided"}</div>
                </div>
                <div style={{ padding: "0.75rem", borderRadius: 8, background: "var(--surface-alt)", border: "1px solid var(--border)", fontSize: "0.84rem" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 5, color: "var(--text-muted)", fontSize: "0.75rem" }}>
                    <Phone size={13} /> Phone
                  </div>
                  <div style={{ marginTop: 3 }}>{selected.phone || "Not provided"}</div>
                </div>
                <div style={{ padding: "0.75rem", borderRadius: 8, background: "var(--surface-alt)", border: "1px solid var(--border)", fontSize: "0.84rem" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 5, color: "var(--text-muted)", fontSize: "0.75rem" }}>
                    <MapPin size={13} /> Address
                  </div>
                  <div style={{ marginTop: 3 }}>{selected.address || "Not provided"}</div>
                </div>
              </div>

              <div>
                <h4 style={{ margin: "0 0 0.4rem", fontSize: "0.86rem" }}>Associated Cases</h4>
                {selected.associated_cases.length === 0 ? (
                  <p style={{ margin: 0, fontSize: "0.82rem", color: "var(--text-muted)" }}>No linked cases.</p>
                ) : (
                  <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap" }}>
                    {selected.associated_cases.map((c) => (
                      <span key={c.id} className="nm-badge" style={{ background: "var(--accent-soft)", color: "var(--accent)", borderColor: "var(--info-border)" }}>
                        {c.title}
                      </span>
                    ))}
                  </div>
                )}
              </div>

              <div>
                <h4 style={{ margin: "0 0 0.35rem", fontSize: "0.86rem" }}>Notes</h4>
                <p style={{ margin: 0, fontSize: "0.85rem", color: "var(--text-secondary)", whiteSpace: "pre-wrap" }}>
                  {selected.notes || "No additional notes recorded."}
                </p>
              </div>
            </div>
          ) : (
            <EmptyState
              icon={<Users size={22} />}
              title="Select a contact"
              description="Click any contact on the left to view full details, linked cases, and notes."
            />
          )}
        </div>
      )}

      {/* Add / Edit Contact Modal */}
      {modalOpen && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(9,13,22,0.55)", display: "flex", alignItems: "center", justifyContent: "center", padding: "1rem", zIndex: 60 }}>
          <form onSubmit={handleSave} className="nm-card" style={{ width: "100%", maxWidth: 560, maxHeight: "90vh", overflowY: "auto", padding: "1.35rem", display: "grid", gap: "0.75rem", boxShadow: "var(--shadow-lg)" }}>
            <h3 style={{ margin: 0 }}>{editingId ? "Edit Contact" : "Add Legal Contact"}</h3>
            <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr", gap: "0.6rem" }}>
              <input required placeholder="Full Name" value={fName} onChange={(e) => setFName(e.target.value)} />
              <select value={fType} onChange={(e) => setFType(e.target.value)}>
                {CONTACT_TYPES.map((t) => (
                  <option key={t} value={t}>{t}</option>
                ))}
              </select>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.6rem" }}>
              <input type="email" placeholder="Email Address" value={fEmail} onChange={(e) => setFEmail(e.target.value)} />
              <input placeholder="Phone Number" value={fPhone} onChange={(e) => setFPhone(e.target.value)} />
            </div>
            <input placeholder="Firm / Organization / Court" value={fOrg} onChange={(e) => setFOrg(e.target.value)} />
            <input placeholder="Office / Residential Address" value={fAddress} onChange={(e) => setFAddress(e.target.value)} />

            {matters.length > 0 && (
              <div style={{ display: "grid", gap: "0.35rem" }}>
                <span style={{ fontSize: "0.8rem", fontWeight: 600 }}>Associated Cases</span>
                <div style={{ maxHeight: 120, overflowY: "auto", padding: "0.5rem", borderRadius: 8, border: "1px solid var(--border)", background: "var(--surface-alt)", display: "grid", gap: "0.3rem" }}>
                  {matters.map((m) => (
                    <label key={m.id} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: "0.82rem", cursor: "pointer" }}>
                      <input type="checkbox" checked={fMatterIds.includes(m.id)} onChange={() => toggleMatterId(m.id)} />
                      {m.title} ({m.case_number || "No #"})
                    </label>
                  ))}
                </div>
              </div>
            )}

            <textarea rows={3} placeholder="Additional notes..." value={fNotes} onChange={(e) => setFNotes(e.target.value)} />
            <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.55rem" }}>
              <button type="button" className="nm-btn nm-btn-secondary" onClick={() => setModalOpen(false)}>Cancel</button>
              <button type="submit" className="nm-btn nm-btn-primary">{editingId ? "Save Contact" : "Create Contact"}</button>
            </div>
          </form>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Contact"
        message={`Remove "${deleteTarget?.full_name || ""}" from your contacts directory?`}
        confirmLabel="Delete Contact"
        onConfirm={() => void confirmDelete()}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
