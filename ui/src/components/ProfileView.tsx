"use client";

import { useEffect, useState } from "react";
import { Camera, KeyRound, Save, ShieldCheck } from "lucide-react";
import {
  API_BASE,
  changePassword,
  listLawyersAdmin,
  updateProfile,
  uploadAvatar,
  verifyLawyerAdmin,
  type AuthUser,
} from "../lib/api";

interface Props {
  token: string;
  user: AuthUser;
  onUserUpdate: (user: AuthUser) => void;
  onToast: (type: "success" | "error" | "info", message: string) => void;
}

export function ProfileView({ token, user, onUserUpdate, onToast }: Props) {
  const [fullName, setFullName] = useState(user.full_name || "");
  const [email, setEmail] = useState(user.email || "");
  const [phone, setPhone] = useState(user.phone || "");
  const [designation, setDesignation] = useState(user.designation || "Advocate");
  const [barId, setBarId] = useState(user.bar_council_id || "");
  const [stateBar, setStateBar] = useState(user.state_bar_council || "");
  const [yearsExp, setYearsExp] = useState<string>(
    user.years_experience !== null && user.years_experience !== undefined ? String(user.years_experience) : ""
  );
  const [specialization, setSpecialization] = useState(user.specialization || "");
  const [officeAddress, setOfficeAddress] = useState(user.office_address || "");
  const [bio, setBio] = useState(user.bio || "");
  const [saving, setSaving] = useState(false);

  const [currPass, setCurrPass] = useState("");
  const [newPass, setNewPass] = useState("");
  const [confirmPass, setConfirmPass] = useState("");

  const [pendingLawyers, setPendingLawyers] = useState<Record<string, unknown>[]>([]);

  useEffect(() => {
    if (user.role === "admin") {
      void (async () => {
        try {
          const res = await listLawyersAdmin(token);
          setPendingLawyers(res.lawyers);
        } catch {
          // ignore
        }
      })();
    }
  }, [token, user.role]);

  async function handleSaveProfile(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const res = await updateProfile(token, {
        full_name: fullName,
        email,
        phone,
        designation,
        bar_council_id: barId,
        state_bar_council: stateBar,
        years_experience: yearsExp ? Number(yearsExp) : null,
        specialization,
        office_address: officeAddress,
        bio,
      });
      onUserUpdate(res.user);
      onToast("success", "Professional profile saved.");
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Profile update failed");
    } finally {
      setSaving(false);
    }
  }

  async function handleAvatarChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const res = await uploadAvatar(token, file);
      onUserUpdate(res.user);
      onToast("success", "Profile picture updated.");
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Avatar upload failed");
    }
  }

  async function handlePasswordUpdate(e: React.FormEvent) {
    e.preventDefault();
    if (newPass !== confirmPass) {
      onToast("error", "New passwords do not match.");
      return;
    }
    try {
      await changePassword(token, currPass, newPass);
      setCurrPass("");
      setNewPass("");
      setConfirmPass("");
      onToast("success", "Password changed successfully.");
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Password change failed");
    }
  }

  const avatarSrc = user.avatar_url ? `${API_BASE}${user.avatar_url}` : null;

  return (
    <div style={{ display: "grid", gap: "1.15rem", maxWidth: 920 }}>
      {/* Avatar & Header Card */}
      <div className="nm-card" style={{ padding: "1.25rem", display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: "1rem" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "1rem" }}>
          <div style={{ width: 72, height: 72, borderRadius: 16, background: "var(--accent-soft)", color: "var(--accent)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: "1.5rem", fontWeight: 700, overflow: "hidden", border: "1px solid var(--border)" }}>
            {avatarSrc ? (
              <img src={avatarSrc} alt={user.full_name} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
            ) : (
              user.full_name.slice(0, 2).toUpperCase()
            )}
          </div>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
              <h2 style={{ margin: 0, fontSize: "1.2rem" }}>{user.full_name}</h2>
              {user.verified_badge && (
                <span className="nm-badge" style={{ background: "var(--ok-bg)", color: "var(--ok-text)", borderColor: "var(--ok-border)" }}>
                  <ShieldCheck size={12} /> Verified Practitioner
                </span>
              )}
            </div>
            <p style={{ margin: "0.2rem 0 0", fontSize: "0.84rem", color: "var(--text-muted)" }}>
              {user.designation || "Advocate"} · {user.email}
            </p>
          </div>
        </div>

        <label className="nm-btn nm-btn-secondary" style={{ cursor: "pointer" }}>
          <Camera size={15} /> Change Photo
          <input type="file" accept=".png,.jpg,.jpeg,.webp" onChange={(e) => void handleAvatarChange(e)} style={{ display: "none" }} />
        </label>
      </div>

      {/* Professional Details Form */}
      <form onSubmit={handleSaveProfile} className="nm-card" style={{ padding: "1.25rem", display: "grid", gap: "0.85rem" }}>
        <h3 style={{ margin: 0, fontSize: "1rem" }}>Professional Profile &amp; Bar Council Registration</h3>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "0.75rem" }}>
          <label style={{ display: "grid", gap: 4, fontSize: "0.8rem", fontWeight: 500 }}>
            Full Name
            <input required value={fullName} onChange={(e) => setFullName(e.target.value)} />
          </label>
          <label style={{ display: "grid", gap: 4, fontSize: "0.8rem", fontWeight: 500 }}>
            Email Address
            <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label style={{ display: "grid", gap: 4, fontSize: "0.8rem", fontWeight: 500 }}>
            Phone Number
            <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+91 98XXXXXXXX" />
          </label>
          <label style={{ display: "grid", gap: 4, fontSize: "0.8rem", fontWeight: 500 }}>
            Professional Designation
            <input value={designation} onChange={(e) => setDesignation(e.target.value)} placeholder="Advocate / Senior Partner" />
          </label>
          <label style={{ display: "grid", gap: 4, fontSize: "0.8rem", fontWeight: 500 }}>
            Bar Council Enrollment ID
            <input value={barId} onChange={(e) => setBarId(e.target.value)} placeholder="MAH/1234/2018" />
          </label>
          <label style={{ display: "grid", gap: 4, fontSize: "0.8rem", fontWeight: 500 }}>
            State Bar Council
            <input value={stateBar} onChange={(e) => setStateBar(e.target.value)} placeholder="Bar Council of Maharashtra & Goa" />
          </label>
          <label style={{ display: "grid", gap: 4, fontSize: "0.8rem", fontWeight: 500 }}>
            Years of Experience
            <input type="number" min={0} max={75} value={yearsExp} onChange={(e) => setYearsExp(e.target.value)} />
          </label>
          <label style={{ display: "grid", gap: 4, fontSize: "0.8rem", fontWeight: 500 }}>
            Specialization
            <input value={specialization} onChange={(e) => setSpecialization(e.target.value)} placeholder="Civil, Corporate, Arbitration" />
          </label>
        </div>

        <label style={{ display: "grid", gap: 4, fontSize: "0.8rem", fontWeight: 500 }}>
          Office / Chamber Address
          <input value={officeAddress} onChange={(e) => setOfficeAddress(e.target.value)} placeholder="Chamber No., High Court / City" />
        </label>

        <label style={{ display: "grid", gap: 4, fontSize: "0.8rem", fontWeight: 500 }}>
          Professional Biography
          <textarea rows={3} value={bio} onChange={(e) => setBio(e.target.value)} placeholder="Brief summary of your practice areas, courts appeared before, and experience..." />
        </label>

        <div>
          <button type="submit" disabled={saving} className="nm-btn nm-btn-primary">
            <Save size={15} /> {saving ? "Saving..." : "Save Profile Changes"}
          </button>
        </div>
      </form>

      {/* Password Management */}
      <form onSubmit={handlePasswordUpdate} className="nm-card" style={{ padding: "1.25rem", display: "grid", gap: "0.75rem" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
          <KeyRound size={17} color="var(--accent)" />
          <h3 style={{ margin: 0, fontSize: "1rem" }}>Password &amp; Security</h3>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: "0.75rem" }}>
          <input type="password" required placeholder="Current Password" value={currPass} onChange={(e) => setCurrPass(e.target.value)} />
          <input type="password" required minLength={8} placeholder="New Password (min 8 chars)" value={newPass} onChange={(e) => setNewPass(e.target.value)} />
          <input type="password" required minLength={8} placeholder="Confirm New Password" value={confirmPass} onChange={(e) => setConfirmPass(e.target.value)} />
        </div>
        <div>
          <button type="submit" className="nm-btn nm-btn-secondary">Update Password</button>
        </div>
      </form>

      {/* Admin Verification Queue if role === admin */}
      {user.role === "admin" && (
        <div className="nm-card" style={{ padding: "1.25rem", display: "grid", gap: "0.75rem" }}>
          <h3 style={{ margin: 0, fontSize: "1rem" }}>Admin Bar Council Verification Queue</h3>
          {pendingLawyers.length === 0 ? (
            <p style={{ margin: 0, fontSize: "0.84rem", color: "var(--text-muted)" }}>No lawyer onboarding requests queued.</p>
          ) : (
            pendingLawyers.map((lw) => (
              <div key={String(lw.id)} style={{ padding: "0.75rem", borderRadius: 8, border: "1px solid var(--border)", background: "var(--surface-alt)", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
                <div>
                  <strong>{String(lw.full_name)}</strong> ({String(lw.email)})
                  <div style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                    Bar ID: {String(lw.bar_council_id || "N/A")} · Status: <strong>{String(lw.verification_status)}</strong>
                  </div>
                </div>
                <div style={{ display: "flex", gap: "0.45rem" }}>
                  <button
                    type="button"
                    className="nm-btn nm-btn-primary"
                    onClick={async () => {
                      await verifyLawyerAdmin(token, String(lw.id), "approved");
                      const res = await listLawyersAdmin(token);
                      setPendingLawyers(res.lawyers);
                      onToast("success", "Lawyer approved.");
                    }}
                  >
                    Approve
                  </button>
                  <button
                    type="button"
                    className="nm-btn nm-btn-danger"
                    onClick={async () => {
                      await verifyLawyerAdmin(token, String(lw.id), "rejected");
                      const res = await listLawyersAdmin(token);
                      setPendingLawyers(res.lawyers);
                      onToast("info", "Lawyer rejected.");
                    }}
                  >
                    Reject
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}
