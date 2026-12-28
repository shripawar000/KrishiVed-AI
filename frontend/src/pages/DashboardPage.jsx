import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  BookOpenCheck,
  CloudRain,
  Cpu,
  FileText,
  IndianRupee,
  LayoutDashboard,
  LogIn,
  MapPin,
  Sprout,
  Star,
  Tractor,
} from "lucide-react";
import { useApp } from "../context/AppContext";
import { apiFetch } from "../utils/api";
import { pickLang } from "../i18n";
import { getCropDisplayName } from "../i18n/cropNames";
import PageHeader from "../components/PageHeader";
import { ErrorBanner } from "../components/StatusState";
import FarmerInputPanel from "../components/FarmerInputPanel";
import TopCropCards from "../components/TopCropCards";
import QuickComparisonChart from "../components/QuickComparisonChart";

function fmtInr(n) {
  return `₹${Number(n).toLocaleString("en-IN")}`;
}

export default function DashboardPage() {
  const {
    language,
    t,
    user,
    authStatus,
    savedFarms,
    farmerInput,
    weatherMeta,
    locationMode,
    recommendation,
    activeCropKey,
    errorMsg,
    runRecommendation,
  } = useApp();

  const [recentReports, setRecentReports] = useState([]);
  const [reportsLoaded, setReportsLoaded] = useState(false);

  useEffect(() => {
    let active = true;
    if (!authStatus.authEnabled || !user) {
      setRecentReports([]);
      setReportsLoaded(false);
      return undefined;
    }
    (async () => {
      try {
        const res = await apiFetch("/api/reports");
        if (res.ok && active) {
          const data = await res.json();
          setRecentReports((data.reports || []).slice(0, 3));
        }
      } catch {
        // non-blocking dashboard summary
      } finally {
        if (active) setReportsLoaded(true);
      }
    })();
    return () => {
      active = false;
    };
  }, [authStatus.authEnabled, user]);

  const topCrop = recommendation?.top_crops?.[0];
  const comparison = recommendation?.model_info?.model_comparison;
  const locationDisplay = pickLang(weatherMeta.locationLabel, language) || farmerInput.district;
  const defaultFarm = savedFarms.find((f) => f.is_default) || savedFarms[0] || null;

  const greetingTitle = user
    ? `${t("dashboard.personalGreeting")} ${user.full_name}`
    : t("dashboard.welcomeTitle");

  return (
    <div className="main-container">
      <PageHeader
        icon={LayoutDashboard}
        title={greetingTitle}
        subtitle={t("dashboard.welcomeSubtitle")}
        actions={
          <>
            <a
              href="#farm-input-studio"
              className="btn btn-secondary"
              onClick={(e) => {
                e.preventDefault();
                document.getElementById("farm-input-studio")?.scrollIntoView({ behavior: "smooth" });
              }}
            >
              <Sprout size={16} aria-hidden="true" />
              <span>{t("dashboard.findBestCropsBtn")}</span>
            </a>
            <Link to="/analysis" className="btn btn-ghost-light">
              <BookOpenCheck size={15} aria-hidden="true" />
              <span>{t("dashboard.qaAnalyzeCrop")}</span>
            </Link>
          </>
        }
      />

      {errorMsg && (
        <ErrorBanner
          title={t("common.error")}
          message={errorMsg}
          onRetry={() => runRecommendation(farmerInput, false)}
          retryLabel={t("common.retry")}
        />
      )}

      {/* Authenticated Overview OR Honest Guest Account Banner */}
      {user ? (
        <section className="input-grid-two" aria-label={t("dashboard.personalOverviewAria")}>
          <div className="card" style={{ display: "grid", gap: "0.75rem" }}>
            <div className="section-heading" style={{ marginBlockEnd: "0.35rem", paddingBlockEnd: "0.55rem" }}>
              <div>
                <h2 style={{ fontSize: "1rem" }}>
                  <Tractor size={18} color="#39e879" aria-hidden="true" />
                  <span>{t("dashboard.defaultFarmTitle")}</span>
                </h2>
              </div>
              <Link to="/farms" className="pill-badge" style={{ textDecoration: "none" }}>
                <span>{t("dashboard.manageFarmsLink")}</span>
                <ArrowRight size={12} aria-hidden="true" />
              </Link>
            </div>
            {defaultFarm ? (
              <>
                <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" }}>
                  <strong style={{ fontSize: "1.05rem" }}>{defaultFarm.name}</strong>
                  <span className="pill-badge good"><Star size={12} aria-hidden="true" /> {t("farms.defaultBadge")}</span>
                </div>
                <div className="tabular-nums" style={{ fontSize: "0.86rem", color: "var(--slate-700)", display: "grid", gap: "0.2rem" }}>
                  <div>{defaultFarm.district} · {t(`input.seasons.${defaultFarm.season}`)}</div>
                  <div>{t(`input.soilTypes.${defaultFarm.soil_type}`)} · {t(`input.irrigationMethods.${defaultFarm.irrigation_method}`)} · {defaultFarm.land_area_acres ? `${defaultFarm.land_area_acres} ${t("common.acres")}` : "—"}</div>
                  <div>pH: <strong>{defaultFarm.ph ?? "—"}</strong> · NPK: <strong>{defaultFarm.nitrogen ?? "—"}/{defaultFarm.phosphorus ?? "—"}/{defaultFarm.potassium ?? "—"}</strong></div>
                </div>
              </>
            ) : (
              <div style={{ fontSize: "0.87rem", color: "var(--slate-600)" }}>
                {t("dashboard.noDefaultFarmHint")}{" "}
                <Link to="/farms" style={{ color: "var(--forest-800)", fontWeight: 700 }}>{t("farms.addFarmBtn")}</Link>
              </div>
            )}
          </div>

          <div className="card" style={{ display: "grid", gap: "0.75rem" }}>
            <div className="section-heading" style={{ marginBlockEnd: "0.35rem", paddingBlockEnd: "0.55rem" }}>
              <div>
                <h2 style={{ fontSize: "1rem" }}>
                  <FileText size={18} color="#39e879" aria-hidden="true" />
                  <span>{t("dashboard.recentReportsTitle")}</span>
                </h2>
              </div>
              <Link to="/reports" className="pill-badge" style={{ textDecoration: "none" }}>
                <span>{t("dashboard.viewAllReportsLink")}</span>
                <ArrowRight size={12} aria-hidden="true" />
              </Link>
            </div>
            {!reportsLoaded ? (
              <div style={{ fontSize: "0.86rem", color: "var(--slate-600)" }}>{t("common.loading")}</div>
            ) : recentReports.length === 0 ? (
              <div style={{ fontSize: "0.87rem", color: "var(--slate-600)" }}>
                {t("dashboard.noRecentReportsHint")}{" "}
                <Link to="/analysis" style={{ color: "var(--forest-800)", fontWeight: 700 }}>{t("dashboard.qaAnalyzeCrop")}</Link>
              </div>
            ) : (
              <div style={{ display: "grid", gap: "0.45rem" }}>
                {recentReports.map((r) => (
                  <Link
                    key={r.id}
                    to="/reports"
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: "0.5rem",
                      padding: "0.5rem 0.7rem",
                      borderRadius: "var(--radius-sm)",
                      background: "var(--bg-surface-muted)",
                      border: "1px solid var(--border-hairline)",
                      textDecoration: "none",
                      fontSize: "0.84rem",
                    }}
                  >
                    <span style={{ fontWeight: 600 }}>{getCropDisplayName(r.crop_key, r.crop_name, language)}</span>
                    <span className="pill-badge good tabular-nums">
                      {(r.recommendation_fit_score ?? r.suitability_pct) != null ? `${r.recommendation_fit_score ?? r.suitability_pct} / 100` : "—"}
                    </span>
                  </Link>
                ))}
              </div>
            )}
          </div>
        </section>
      ) : (
        <div className="earth-callout" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.8rem", flexWrap: "wrap" }}>
          <span>{t("dashboard.guestNotice")}</span>
          {authStatus.authEnabled && (
            <Link to="/login" className="btn btn-primary" style={{ minBlockSize: "34px", padding: "0.28rem 0.75rem", fontSize: "0.82rem" }}>
              <LogIn size={14} aria-hidden="true" />
              <span>{t("auth.signInBtn")}</span>
            </Link>
          )}
        </div>
      )}

      {/* 4 KPI Summary Strip */}
      <section className="kpi-grid" aria-label="Key Agricultural Metrics">
        <div className="kpi-card">
          <div className="kpi-top">
            <span>{t("dashboard.kpiLocation")}</span>
            <MapPin size={15} color="#39e879" aria-hidden="true" />
          </div>
          <div className="kpi-value">{locationDisplay}</div>
          <div className="kpi-meta tabular-nums">
            {locationMode === "gps" ? t("weather.gpsMode") : t("weather.districtMode")} ·{" "}
            {farmerInput.land_area_acres} {t("common.acres")}
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-top">
            <span>{t("dashboard.kpiTopCrop")}</span>
            <Sprout size={15} color="#39e879" aria-hidden="true" />
          </div>
          <div className="kpi-value">{topCrop ? getCropDisplayName(topCrop.crop_key, topCrop.name, language) : "—"}</div>
          <div className="kpi-meta tabular-nums">
            {topCrop ? `${t("dashboard.suitability")}: ${topCrop.recommendation_fit_score ?? topCrop.suitability_pct} / 100` : t("common.loading")}
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-top">
            <span>{t("dashboard.kpiEstRevenue")}</span>
            <IndianRupee size={15} color="#39e879" aria-hidden="true" />
          </div>
          <div className="kpi-value tabular-nums">
            {topCrop ? `${fmtInr(topCrop.revenue_min_inr)} – ${fmtInr(topCrop.revenue_max_inr)}` : "—"}
          </div>
          <div className="kpi-meta">{t(`input.seasons.${farmerInput.season}`)} · {t("dashboard.referenceEstLabel")}</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-top">
            <span>{t("dashboard.kpiRainWindow")}</span>
            <CloudRain size={15} color="#38bdf8" aria-hidden="true" />
          </div>
          <div className="kpi-value" style={{ fontSize: "1.02rem" }}>
            {pickLang(weatherMeta.rainWindowBilingual, language)}
          </div>
          <div className="kpi-meta tabular-nums">
            {t("input.rainProb5d")}: {farmerInput.rain_probability_next_5d}%
          </div>
        </div>
      </section>

      <FarmerInputPanel />
      <TopCropCards />
      <QuickComparisonChart />

      {comparison && (
        <section className="card" aria-label={t("dashboard.benchmarkTitle")}>
          <div className="section-heading">
            <div>
              <h2>
                <Cpu size={19} color="#39e879" aria-hidden="true" />
                <span>{t("dashboard.benchmarkTitle")}</span>
              </h2>
              <p className="section-subtitle">{t("dashboard.syntheticDisclosure")}</p>
            </div>
            <span className="pill-badge earth">{t("dashboard.syntheticBadge")}</span>
          </div>
          <div className="kpi-grid tabular-nums">
            {Object.entries(comparison).map(([modelName, scores]) => (
              <div
                key={modelName}
                className="metric-box"
                style={
                  modelName === "Random Forest"
                    ? { background: "rgba(57, 232, 121, 0.08)", borderColor: "rgba(57, 232, 121, 0.35)" }
                    : undefined
                }
              >
                <div className="metric-label">{modelName}</div>
                <div className="metric-value">{scores.test_accuracy}%</div>
                <div style={{ fontSize: "0.78rem", color: "var(--slate-600)" }}>
                  {t("dashboard.cvLabel")}: {scores.cv_5fold_accuracy}%
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
