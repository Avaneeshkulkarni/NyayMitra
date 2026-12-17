"use client";

import { useEffect, useState } from "react";
import { ArrowRight, ChevronDown, HelpCircle, Search } from "lucide-react";
import { getFaqs, type FaqItem } from "../lib/api";
import type { NavSection } from "./DashboardView";

interface Props {
  onNavigate: (section: NavSection) => void;
}

export function FaqView({ onNavigate }: Props) {
  const [faqs, setFaqs] = useState<FaqItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQ, setSearchQ] = useState("");
  const [activeCategory, setActiveCategory] = useState("All");
  const [openIndices, setOpenIndices] = useState<Record<number, boolean>>({ 0: true, 1: true });

  useEffect(() => {
    void (async () => {
      try {
        const res = await getFaqs();
        setFaqs(res.faqs);
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const categories = [
    "All",
    ...Array.from(new Set(faqs.map((f) => f.category || "General"))),
  ];

  const filtered = faqs.filter((f) => {
    if (activeCategory !== "All" && (f.category || "General") !== activeCategory) {
      return false;
    }
    if (searchQ.trim()) {
      const q = searchQ.toLowerCase();
      return (
        f.q.toLowerCase().includes(q) ||
        f.a.toLowerCase().includes(q) ||
        (f.category || "").toLowerCase().includes(q)
      );
    }
    return true;
  });

  function toggleAll(expand: boolean) {
    const next: Record<number, boolean> = {};
    filtered.forEach((_, idx) => {
      next[idx] = expand;
    });
    setOpenIndices(next);
  }

  return (
    <div style={{ display: "grid", gap: "1.1rem", maxWidth: 980 }}>
      {/* Header + Search */}
      <div className="nm-card" style={{ padding: "1.25rem", display: "grid", gap: "0.9rem" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "0.75rem" }}>
          <div>
            <h2 style={{ margin: 0, fontSize: "1.18rem", display: "flex", alignItems: "center", gap: "0.5rem" }}>
              <HelpCircle size={20} color="var(--accent)" /> NyayaMitra Feature Guide &amp; FAQs
            </h2>
            <p style={{ margin: "0.25rem 0 0", fontSize: "0.85rem", color: "var(--text-muted)" }}>
              Every module in NyayaMitra explained step-by-step through clear answers and direct feature shortcuts.
            </p>
          </div>
          <div style={{ display: "flex", gap: "0.45rem" }}>
            <button type="button" className="nm-btn nm-btn-secondary" onClick={() => toggleAll(true)}>
              Expand All
            </button>
            <button type="button" className="nm-btn nm-btn-secondary" onClick={() => toggleAll(false)}>
              Collapse All
            </button>
          </div>
        </div>

        <div style={{ position: "relative" }}>
          <input
            placeholder="Search any feature, workflow, AI citations, 5-color highlighting, calendar, or security..."
            value={searchQ}
            onChange={(e) => setSearchQ(e.target.value)}
            style={{ width: "100%", paddingLeft: "2.1rem" }}
          />
          <Search size={15} color="var(--text-muted)" style={{ position: "absolute", left: 11, top: "50%", transform: "translateY(-50%)" }} />
        </div>

        <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
          {categories.map((cat) => {
            const active = activeCategory === cat;
            return (
              <button
                key={cat}
                type="button"
                onClick={() => setActiveCategory(cat)}
                className={`nm-btn ${active ? "nm-btn-primary" : "nm-btn-secondary"}`}
                style={{ padding: "0.34rem 0.72rem", fontSize: "0.78rem" }}
              >
                {cat}
              </button>
            );
          })}
        </div>
      </div>

      {/* FAQ Accordion List */}
      {loading ? (
        <div className="nm-card" style={{ padding: "1.25rem", display: "grid", gap: "0.6rem" }}>
          <div className="nm-skeleton" style={{ height: 22, width: "60%" }} />
          <div className="nm-skeleton" style={{ height: 22, width: "80%" }} />
          <div className="nm-skeleton" style={{ height: 22, width: "70%" }} />
        </div>
      ) : filtered.length === 0 ? (
        <div className="nm-card" style={{ padding: "1.5rem", textAlign: "center", color: "var(--text-muted)", fontSize: "0.88rem" }}>
          No FAQs match &ldquo;{searchQ}&rdquo;.
        </div>
      ) : (
        <div style={{ display: "grid", gap: "0.65rem" }}>
          {filtered.map((item, idx) => {
            const isOpen = Boolean(openIndices[idx]);
            const targetSection = item.section as NavSection | undefined;
            return (
              <div key={`${item.q}-${idx}`} className="nm-card" style={{ overflow: "hidden" }}>
                <button
                  type="button"
                  onClick={() =>
                    setOpenIndices((prev) => ({ ...prev, [idx]: !prev[idx] }))
                  }
                  style={{
                    width: "100%",
                    padding: "0.95rem 1.15rem",
                    background: "transparent",
                    border: "none",
                    color: "var(--text)",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: "0.75rem",
                    textAlign: "left",
                    cursor: "pointer",
                  }}
                >
                  <div style={{ display: "grid", gap: "0.25rem" }}>
                    {item.category && (
                      <span style={{ fontSize: "0.72rem", fontWeight: 600, color: "var(--accent)", textTransform: "uppercase", letterSpacing: "0.04em" }}>
                        {item.category}
                      </span>
                    )}
                    <span style={{ fontSize: "0.93rem", fontWeight: 600 }}>{item.q}</span>
                  </div>
                  <ChevronDown
                    size={17}
                    color="var(--text-muted)"
                    style={{
                      flexShrink: 0,
                      transform: isOpen ? "rotate(180deg)" : "rotate(0deg)",
                      transition: "transform 0.16s ease",
                    }}
                  />
                </button>
                {isOpen && (
                  <div style={{ padding: "0 1.15rem 1rem", borderTop: "1px solid var(--border)", paddingTop: "0.8rem", display: "grid", gap: "0.65rem", background: "var(--surface-alt)" }}>
                    <p style={{ margin: 0, fontSize: "0.86rem", lineHeight: 1.62, color: "var(--text-secondary)" }}>
                      {item.a}
                    </p>
                    {targetSection && (
                      <div>
                        <button
                          type="button"
                          className="nm-btn nm-btn-secondary"
                          style={{ padding: "0.32rem 0.7rem", fontSize: "0.77rem" }}
                          onClick={() => onNavigate(targetSection)}
                        >
                          Open {item.category || targetSection} <ArrowRight size={13} />
                        </button>
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
