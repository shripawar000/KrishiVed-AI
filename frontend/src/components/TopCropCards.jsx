import React from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ArrowRight, Award, BookOpenCheck, CheckCircle2, Cpu, Info } from "lucide-react";
import { useApp } from "../context/AppContext";
import { pickLang } from "../i18n";
import { getCropDisplayName } from "../i18n/cropNames";
import CropIllustration from "./CropIllustration";
import OodWarningBanner from "./OodWarningBanner";

function fmtInr(n) {
  return `₹${Number(n).toLocaleString("en-IN")}`;
}

export default function TopCropCards() {
  const { language, t, recommendation, loadingRec } = useApp();
  const crops = recommendation?.top_crops || [];

  return (
    <section className="card" id="top5-results" aria-labelledby="top5-heading">
      <div className="section-heading">
        <div>
          <h2 id="top5-heading">
            <Award size={20} color="#39e879" aria-hidden="true" />
            <span>{t("dashboard.top5Title")}</span>
          </h2>
          <p className="section-subtitle">{t("dashboard.top5Subtitle")}</p>
        </div>
        {recommendation?.model_info && (
          <span className="pill-badge tabular-nums">
            <Cpu size={14} aria-hidden="true" />
            <span>
              {t("dashboard.mlBadge")} · {recommendation.model_info.test_accuracy_pct}%
            </span>
          </span>
        )}
      </div>

      <div
        className="info-callout"
        role="note"
        style={{ marginBlockEnd: "0.95rem", fontSize: "0.8rem", display: "flex", gap: "0.5rem", alignItems: "flex-start" }}
      >
        <Info size={16} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
        <span>{t("dashboard.scoreGuaranteeNote")}</span>
      </div>

      <OodWarningBanner oodWarning={recommendation?.ood_warning} />

      {loadingRec && !crops.length ? (
        <div style={{ display: "grid", gap: "0.75rem" }}>
          {[1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="crop-rank-card">
              <div className="skeleton-line" style={{ width: 64, height: 28 }} />
              <div className="skeleton-line" style={{ width: 56, height: 56, borderRadius: 12 }} />
              <div style={{ display: "grid", gap: 6 }}>
                <div className="skeleton-line" style={{ width: "45%" }} />
                <div className="skeleton-line" style={{ width: "80%" }} />
              </div>
              <div className="skeleton-line" style={{ width: 120, height: 34 }} />
            </div>
          ))}
        </div>
      ) : (
        <div className="top5-list">
          {crops.map((crop) => {
            const cropLabel = getCropDisplayName(crop.crop_key, crop.name, language);
            const supporting = crop.supporting_factors || [];
            const cautions = crop.cautions || [];
            return (
              <article
                key={crop.crop_key}
                className="crop-rank-card"
                style={{ cursor: "default", textDecoration: "none", alignItems: "flex-start" }}
              >
                <span className={`rank-badge ${crop.rank === 1 ? "rank-1" : ""}`}>
                  {t("dashboard.rank")} {crop.rank}
                </span>

                <CropIllustration cropKey={crop.crop_key} color={crop.color} size={56} />

                <div className="crop-rank-card-body" style={{ minInlineSize: 0, display: "grid", gap: "0.38rem" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.45rem", flexWrap: "wrap" }}>
                    <span style={{ fontSize: "1.08rem", fontWeight: 800, color: "var(--slate-900)" }}>
                      {cropLabel}
                    </span>
                    <span className={`suitability-pill tabular-nums ${crop.rank <= 3 ? "high" : "mid"}`}>
                      {t("dashboard.suitability")}: {crop.recommendation_fit_score ?? crop.suitability_pct} / 100
                    </span>
                    <span className="pill-badge tabular-nums">
                      {t("dashboard.mlScoreShort")}: {crop.ml_probability_pct}%
                    </span>
                    <span className="pill-badge tabular-nums">
                      {t("dashboard.contextScoreShort")}: {crop.context_score_pct}%
                    </span>
                    <span className="pill-badge tabular-nums" style={{ background: "var(--bg-surface-muted)" }}>
                      {crop.duration_days_min}–{crop.duration_days_max} {t("dashboard.table.days")} · {fmtInr(crop.revenue_min_inr)}–{fmtInr(crop.revenue_max_inr)}
                    </span>
                  </div>

                  <p style={{ margin: 0, fontSize: "0.86rem", color: "var(--slate-700)" }}>
                    {pickLang(crop.short_reason, language)}
                  </p>

                  {supporting.length > 0 && (
                    <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem", fontSize: "0.77rem", color: "var(--forest-800)" }}>
                      <CheckCircle2 size={13} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
                      <span>
                        <strong>{t("dashboard.supportingFactorsLabel")}:</strong>{" "}
                        {supporting.slice(0, 2).map((s) => pickLang(s, language)).join(" · ")}
                      </span>
                    </div>
                  )}

                  {cautions.length > 0 && (
                    <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem", fontSize: "0.77rem", color: "var(--amber-700)" }}>
                      <AlertTriangle size={13} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
                      <span>
                        <strong>{t("dashboard.cautionsLabel")}:</strong>{" "}
                        {cautions.slice(0, 2).map((c) => pickLang(c, language)).join(" · ")}
                      </span>
                    </div>
                  )}
                </div>

                <div
                  className="crop-rank-card-action"
                  style={{ display: "flex", flexDirection: "column", gap: "0.45rem", alignItems: "stretch", minInlineSize: "170px" }}
                >
                  <Link
                    to={`/analysis?crop=${encodeURIComponent(crop.crop_key)}&from_top5=1`}
                    className="btn btn-primary"
                    style={{ minBlockSize: "34px", padding: "0.3rem 0.7rem", fontSize: "0.8rem", justifyContent: "center" }}
                  >
                    <BookOpenCheck size={14} aria-hidden="true" />
                    <span>{t("dashboard.analyzeThisCropBtn")}</span>
                  </Link>
                  <Link
                    to={`/advisory/${crop.crop_key}`}
                    className="btn btn-outline"
                    style={{ minBlockSize: "32px", padding: "0.25rem 0.65rem", fontSize: "0.78rem", justifyContent: "center" }}
                  >
                    <span>{t("dashboard.viewAdvisory")}</span>
                    <ArrowRight size={13} aria-hidden="true" />
                  </Link>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
