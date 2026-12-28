import React, { useEffect, useState } from "react";
import { ExternalLink, FileCheck2, Landmark } from "lucide-react";
import { extractApiError, useApp } from "../context/AppContext";
import { pickLang } from "../i18n";
import PageHeader from "../components/PageHeader";
import { EmptyState, ErrorBanner, LoadingCard } from "../components/StatusState";

export default function SchemesPage() {
  const { language, t } = useApp();
  const [schemes, setSchemes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [selectedCat, setSelectedCat] = useState("ALL");

  const loadSchemes = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/schemes");
      if (!res.ok) throw new Error(await extractApiError(res, t("common.error")));
      const d = await res.json();
      setSchemes(d.schemes || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSchemes();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const categories = ["ALL", ...Array.from(new Set(schemes.map((s) => s.category.en)))];
  const filtered = selectedCat === "ALL" ? schemes : schemes.filter((s) => s.category.en === selectedCat);

  return (
    <div className="main-container">
      <PageHeader icon={Landmark} title={t("schemes.title")} subtitle={t("schemes.subtitle")} />

      <div className="info-callout" role="note">
        {t("schemes.verificationDisclaimer")}
      </div>

      {error && (
        <ErrorBanner
          title={t("common.error")}
          message={error}
          onRetry={loadSchemes}
          retryLabel={t("common.retry")}
        />
      )}

      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
        {categories.map((cat) => {
          const sample = schemes.find((s) => s.category.en === cat);
          const label = cat === "ALL" ? t("schemes.allCategories") : pickLang(sample?.category, language);
          return (
            <button
              key={cat}
              type="button"
              className={`btn ${selectedCat === cat ? "btn-primary" : "btn-outline"}`}
              style={{ minBlockSize: "38px" }}
              onClick={() => setSelectedCat(cat)}
            >
              {label}
            </button>
          );
        })}
      </div>

      {loading ? (
        <LoadingCard lines={4} />
      ) : error ? null : filtered.length === 0 ? (
        <EmptyState icon={Landmark} title={t("schemes.emptyState")} />
      ) : (
        <div style={{ display: "grid", gap: "1.15rem" }}>
          {filtered.map((s) => (
            <article key={s.id} className="card">
              <div className="section-heading">
                <div>
                  <span className="pill-badge" style={{ marginBlockEnd: "0.4rem" }}>
                    {s.code} · {pickLang(s.category, language)}
                  </span>
                  <h3>{pickLang(s.name, language)}</h3>
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
                  <a
                    href={s.portal_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn btn-primary"
                  >
                    <span>{pickLang(s.portal_label, language)}</span>
                    <ExternalLink size={15} aria-hidden="true" />
                  </a>
                  {s.secondary_portal_url && (
                    <a
                      href={s.secondary_portal_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="btn btn-outline"
                    >
                      <span>{pickLang(s.secondary_portal_label, language)}</span>
                      <ExternalLink size={15} aria-hidden="true" />
                    </a>
                  )}
                </div>
              </div>

              <p style={{ margin: "0 0 1rem", color: "var(--slate-700)", fontSize: "0.93rem" }}>
                {pickLang(s.description, language)}
              </p>

              <div className="input-grid-two">
                <div className="metric-box">
                  <div style={{ fontWeight: 700, color: "var(--slate-900)", marginBlockEnd: "0.45rem" }}>
                    {t("schemes.eligibility")}
                  </div>
                  <ul
                    style={{
                      margin: 0,
                      paddingInlineStart: "1.15rem",
                      fontSize: "0.87rem",
                      display: "grid",
                      gap: "0.35rem",
                      color: "var(--slate-700)",
                    }}
                  >
                    {pickLang(s.eligibility, language).map((item, i) => (
                      <li key={i}>{item}</li>
                    ))}
                  </ul>
                </div>

                <div style={{ display: "grid", gap: "0.8rem" }}>
                  <div className="metric-box" style={{ background: "rgba(57, 232, 121, 0.08)", borderColor: "rgba(57, 232, 121, 0.28)" }}>
                    <div style={{ fontWeight: 700, color: "var(--forest-800)", marginBlockEnd: "0.3rem" }}>
                      {t("schemes.benefits")}
                    </div>
                    <div style={{ fontSize: "0.89rem", color: "var(--forest-900)" }}>
                      {pickLang(s.benefits, language)}
                    </div>
                  </div>

                  <div className="metric-box">
                    <div style={{ fontWeight: 700, color: "var(--slate-900)", marginBlockEnd: "0.35rem" }}>
                      <FileCheck2 size={15} style={{ verticalAlign: "text-bottom" }} aria-hidden="true" />{" "}
                      {t("schemes.documents")}
                    </div>
                    <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem" }}>
                      {pickLang(s.documents, language).map((doc, i) => (
                        <span key={i} className="pill-badge">
                          {doc}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
