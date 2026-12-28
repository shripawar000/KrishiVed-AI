import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Database, Eye, FileText, LogIn, Printer, Trash2 } from "lucide-react";
import { useApp } from "../context/AppContext";
import { apiFetch, extractApiError } from "../utils/api";
import { pickLang } from "../i18n";
import { getCropDisplayName } from "../i18n/cropNames";
import PageHeader from "../components/PageHeader";
import { EmptyState, ErrorBanner, LoadingCard } from "../components/StatusState";
import ConfirmDialog from "../components/ConfirmDialog";

export default function SavedReportsPage() {
  const { language, t, authStatus, user, advisoryData, activeCropKey, allCrops, showToast } = useApp();

  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [cropFilter, setCropFilter] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [selectedReport, setSelectedReport] = useState(null);
  const [confirmDeleteReport, setConfirmDeleteReport] = useState(null);

  const fetchReports = useCallback(async () => {
    if (!authStatus.authEnabled || !user) return;
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      if (cropFilter) params.set("crop_key", cropFilter);
      if (fromDate) params.set("from_date", fromDate);
      if (toDate) params.set("to_date", toDate);
      const res = await apiFetch(`/api/reports?${params.toString()}`);
      if (!res.ok) throw new Error(await extractApiError(res, t("common.error")));
      const d = await res.json();
      setReports(d.reports || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [authStatus.authEnabled, user, cropFilter, fromDate, toDate, t]);

  useEffect(() => {
    fetchReports();
  }, [fetchReports]);

  const handleOpen = async (reportId) => {
    const res = await apiFetch(`/api/reports/${reportId}`);
    if (res.ok) {
      const data = await res.json();
      setSelectedReport(data.report);
    }
  };

  const handleDelete = async (reportId) => {
    const res = await apiFetch(`/api/reports/${reportId}`, { method: "DELETE" });
    setConfirmDeleteReport(null);
    if (res.ok) {
      if (selectedReport?.id === reportId) setSelectedReport(null);
      await fetchReports();
      showToast("success", t("reports.deletedToast"));
    } else {
      setError(await extractApiError(res, t("common.error")));
    }
  };

  // Guest / Unconfigured Mode
  if (!authStatus.authEnabled || !user) {
    return (
      <div className="main-container">
        <PageHeader
          icon={FileText}
          title={t("reports.title")}
          subtitle={t("reports.subtitle")}
          badges={<span className="pill-badge earth">{t("profile.guestModeBadge")}</span>}
        />

        <div className="earth-callout" role="note" style={{ display: "flex", gap: "0.65rem", alignItems: "flex-start" }}>
          <Database size={18} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
          <span>{t("reports.persistenceNotice")}</span>
        </div>

        {advisoryData ? (
          <section className="card">
            <div className="section-heading">
              <div>
                <h2>{t("reports.currentSessionReport")}</h2>
                <p className="section-subtitle">
                  {getCropDisplayName(advisoryData.crop_key, advisoryData.name, language)} · {t("dashboard.suitability")}:{" "}
                  {advisoryData.suitability_analysis?.recommendation_fit_score ?? advisoryData.suitability_analysis?.suitability_pct} / 100
                </p>
              </div>
              <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                <Link to={`/advisory/${advisoryData.crop_key}`} className="btn btn-secondary">
                  <span>{t("dashboard.viewAdvisory")}</span>
                  <ArrowRight size={15} aria-hidden="true" />
                </Link>
                <button type="button" className="btn btn-outline no-print" onClick={() => window.print()}>
                  <Printer size={15} aria-hidden="true" />
                  <span>{t("reports.printBtn")}</span>
                </button>
              </div>
            </div>
            <p style={{ margin: 0, fontSize: "0.88rem", color: "var(--slate-700)" }}>{t("reports.sessionHint")}</p>
          </section>
        ) : (
          <EmptyState
            icon={LogIn}
            title={t("reports.emptyTitle")}
            description={t("reports.emptyDesc")}
            action={
              <Link to={authStatus.authEnabled ? "/login" : `/advisory/${activeCropKey || "soybean"}`} className="btn btn-primary">
                <span>{authStatus.authEnabled ? t("auth.signInBtn") : t("reports.openAnalysisBtn")}</span>
                <ArrowRight size={15} aria-hidden="true" />
              </Link>
            }
          />
        )}
      </div>
    );
  }

  return (
    <div className="main-container">
      <PageHeader
        icon={FileText}
        title={t("reports.title")}
        subtitle={t("reports.subtitle")}
        actions={
          <Link to="/analysis" className="btn btn-secondary">
            <span>{t("reports.openAnalysisBtn")}</span>
            <ArrowRight size={15} aria-hidden="true" />
          </Link>
        }
      />

      {error && (
        <ErrorBanner title={t("common.error")} message={error} onRetry={fetchReports} retryLabel={t("common.retry")} />
      )}

      {/* Filters */}
      <section className="card no-print">
        <div className="fields-grid">
          <div className="field">
            <label htmlFor="rep-crop">{t("market.cropCol")}</label>
            <select id="rep-crop" value={cropFilter} onChange={(e) => setCropFilter(e.target.value)}>
              <option value="">{t("schemes.allCategories")}</option>
              {allCrops.map((c) => (
                <option key={c.crop_key} value={c.crop_key}>{getCropDisplayName(c.crop_key, c.name, language)}</option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="rep-from">{t("reports.fromDate")}</label>
            <input id="rep-from" type="date" value={fromDate} onChange={(e) => setFromDate(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="rep-to">{t("reports.toDate")}</label>
            <input id="rep-to" type="date" value={toDate} onChange={(e) => setToDate(e.target.value)} />
          </div>
        </div>
      </section>

      {selectedReport && (
        <section className="card">
          <div className="section-heading">
            <div>
              <h2>{selectedReport.title}</h2>
              <p className="section-subtitle tabular-nums">
                {getCropDisplayName(selectedReport.crop_key, selectedReport.crop_name, language)} · {new Date(selectedReport.created_at).toLocaleString()} · {selectedReport.schema_version}
              </p>
            </div>
            <div className="no-print" style={{ display: "flex", gap: "0.5rem" }}>
              <button type="button" className="btn btn-secondary" onClick={() => window.print()}>
                <Printer size={15} aria-hidden="true" />
                <span>{t("reports.printBtn")}</span>
              </button>
              <button type="button" className="btn btn-outline" onClick={() => setSelectedReport(null)}>
                {t("common.dismiss")}
              </button>
            </div>
          </div>
          <div className="metrics-grid tabular-nums">
            <div className="metric-box">
              <div className="metric-label">{t("dashboard.suitability")}</div>
              <div className="metric-value">{selectedReport.result_snapshot?.crop_suitability?.recommendation_fit_score ?? selectedReport.result_snapshot?.crop_suitability?.suitability_pct ?? "—"} / 100</div>
            </div>
            <div className="metric-box">
              <div className="metric-label">{t("input.district")}</div>
              <div className="metric-value" style={{ fontSize: "1rem" }}>{selectedReport.input_snapshot?.district || "—"}</div>
            </div>
            <div className="metric-box">
              <div className="metric-label">{t("input.season")}</div>
              <div className="metric-value" style={{ fontSize: "1rem" }}>{selectedReport.input_snapshot?.season || "—"}</div>
            </div>
            <div className="metric-box">
              <div className="metric-label">{t("input.soilType")}</div>
              <div className="metric-value" style={{ fontSize: "1rem" }}>{selectedReport.input_snapshot?.soil_type || "—"}</div>
            </div>
          </div>
        </section>
      )}

      {loading ? (
        <LoadingCard lines={4} />
      ) : reports.length === 0 ? (
        <EmptyState icon={FileText} title={t("reports.noSavedYet")} description={t("reports.noSavedDesc")} />
      ) : (
        <div className="table-wrapper" tabIndex={0} role="region" aria-label={t("reports.title")}>
          <table className="data-table">
            <thead>
              <tr>
                <th>{t("reports.reportTitleCol")}</th>
                <th>{t("market.cropCol")}</th>
                <th>{t("dashboard.suitability")}</th>
                <th>{t("weather.dateCol")}</th>
                <th className="no-print">{t("market.actionCol")}</th>
              </tr>
            </thead>
            <tbody className="tabular-nums">
              {reports.map((r) => (
                <tr key={r.id}>
                  <th scope="row">{r.title}</th>
                  <td>{getCropDisplayName(r.crop_key, r.crop_name, language)}</td>
                  <td>{(r.recommendation_fit_score ?? r.suitability_pct) != null ? `${r.recommendation_fit_score ?? r.suitability_pct} / 100` : "—"}</td>
                  <td>{new Date(r.created_at).toLocaleDateString()}</td>
                  <td className="no-print">
                    <div style={{ display: "flex", gap: "0.4rem" }}>
                      <button type="button" className="btn btn-secondary" onClick={() => handleOpen(r.id)} style={{ minBlockSize: "32px", padding: "0.24rem 0.6rem", fontSize: "0.78rem" }}>
                        <Eye size={13} aria-hidden="true" />
                        <span>{t("reports.openBtn")}</span>
                      </button>
                      <button
                        type="button"
                        className="btn btn-outline"
                        aria-label={t("reports.deleteReportLabel")}
                        onClick={() => setConfirmDeleteReport(r)}
                        style={{ minBlockSize: "32px", padding: "0.24rem 0.6rem", color: "var(--crimson-700)" }}
                      >
                        <Trash2 size={13} aria-hidden="true" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(confirmDeleteReport)}
        title={t("reports.confirmDeleteTitle")}
        message={confirmDeleteReport ? `${t("reports.confirmDeleteMsg")} (${confirmDeleteReport.title})` : ""}
        confirmLabel={t("common.delete")}
        cancelLabel={t("common.cancel")}
        onConfirm={() => confirmDeleteReport && handleDelete(confirmDeleteReport.id)}
        onCancel={() => setConfirmDeleteReport(null)}
      />
    </div>
  );
}
