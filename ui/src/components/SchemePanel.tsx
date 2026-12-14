"use client";

import { useState } from "react";
import { postSchemeEligibility } from "../lib/api";

interface EligibleScheme {
  scheme_id: string;
  name: string;
  state: string;
  ministry: string;
  benefits: string[];
  documents_required: string[];
  official_url: string;
}

export function SchemePanel() {
  const [age, setAge] = useState(28);
  const [income, setIncome] = useState(180000);
  const [state, setState] = useState("Maharashtra");
  const [category, setCategory] = useState("General");
  const [occupation, setOccupation] = useState("entrepreneur");
  const [gender, setGender] = useState("female");
  const [loading, setLoading] = useState(false);
  const [eligible, setEligible] = useState<EligibleScheme[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleCheck(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await postSchemeEligibility({
        age,
        income,
        state,
        category,
        occupation,
        gender,
      });
      setEligible((res.eligible_schemes as EligibleScheme[]) ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Eligibility check failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section>
      <form onSubmit={handleCheck} style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: "0.75rem" }}>
        <label style={{ display: "grid", gap: 4, fontSize: "0.85rem" }}>
          Age
          <input type="number" value={age} onChange={(e) => setAge(Number(e.target.value))} style={{ padding: "0.45rem", borderRadius: 6, border: "1px solid #cbd5e1" }} />
        </label>
        <label style={{ display: "grid", gap: 4, fontSize: "0.85rem" }}>
          Annual Income (INR)
          <input type="number" value={income} onChange={(e) => setIncome(Number(e.target.value))} style={{ padding: "0.45rem", borderRadius: 6, border: "1px solid #cbd5e1" }} />
        </label>
        <label style={{ display: "grid", gap: 4, fontSize: "0.85rem" }}>
          State
          <input type="text" value={state} onChange={(e) => setState(e.target.value)} style={{ padding: "0.45rem", borderRadius: 6, border: "1px solid #cbd5e1" }} />
        </label>
        <label style={{ display: "grid", gap: 4, fontSize: "0.85rem" }}>
          Category
          <select value={category} onChange={(e) => setCategory(e.target.value)} style={{ padding: "0.45rem", borderRadius: 6, border: "1px solid #cbd5e1" }}>
            <option value="General">General</option>
            <option value="EWS">EWS</option>
            <option value="OBC">OBC</option>
            <option value="SC">SC</option>
            <option value="ST">ST</option>
            <option value="BPL">BPL</option>
          </select>
        </label>
        <label style={{ display: "grid", gap: 4, fontSize: "0.85rem" }}>
          Occupation
          <input type="text" value={occupation} onChange={(e) => setOccupation(e.target.value)} style={{ padding: "0.45rem", borderRadius: 6, border: "1px solid #cbd5e1" }} />
        </label>
        <label style={{ display: "grid", gap: 4, fontSize: "0.85rem" }}>
          Gender
          <select value={gender} onChange={(e) => setGender(e.target.value)} style={{ padding: "0.45rem", borderRadius: 6, border: "1px solid #cbd5e1" }}>
            <option value="female">Female</option>
            <option value="male">Male</option>
            <option value="other">Other</option>
          </select>
        </label>
        <div style={{ display: "flex", alignItems: "end" }}>
          <button
            type="submit"
            disabled={loading}
            style={{
              padding: "0.55rem 1.25rem",
              borderRadius: 6,
              border: "none",
              background: "#7c3aed",
              color: "#fff",
              fontWeight: 600,
              cursor: "pointer",
            }}
          >
            {loading ? "Checking..." : "Check Eligibility"}
          </button>
        </div>
      </form>

      {error && <p style={{ color: "#b91c1c", marginTop: "1rem" }}>Error: {error}</p>}

      {eligible && (
        <div style={{ marginTop: "1rem", display: "grid", gap: "0.75rem" }}>
          <p style={{ margin: 0, fontWeight: 600 }}>Matched Schemes: {eligible.length}</p>
          {eligible.map((s) => (
            <div key={s.scheme_id} style={{ padding: "0.85rem", borderRadius: 8, border: "1px solid #e2e8f0", background: "#f8fafc" }}>
              <div style={{ fontWeight: 700 }}>{s.name}</div>
              <div style={{ fontSize: "0.82rem", color: "#475569" }}>{s.state} | {s.ministry}</div>
              <p style={{ margin: "0.4rem 0", fontSize: "0.9rem" }}>{s.benefits.join("; ")}</p>
              <div style={{ fontSize: "0.82rem", color: "#334155" }}>
                <strong>Documents:</strong> {s.documents_required.join(", ")}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
