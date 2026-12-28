import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, MapPin, Search, Store, TrendingDown, TrendingUp } from "lucide-react";
import { extractApiError, useApp } from "../context/AppContext";
import { pickLang } from "../i18n";
import { cropMatchesQuery, getCropDisplayName } from "../i18n/cropNames";
import PageHeader from "../components/PageHeader";
import { EmptyState, ErrorBanner, LoadingCard } from "../components/StatusState";
import CropIllustration from "../components/CropIllustration";

function fmtInr(n) {
  return `₹${Number(n).toLocaleString("en-IN")}`;
}

export default function MarketPricesPage() {
  const { language, t, farmerInput } = useApp();
  const [mandis, setMandis] = useState([]);
  const [selectedMandiId, setSelectedMandiId] = useState("");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [query, setQuery] = useState("");

  useEffect(() => {
    fetch("/api/market/mandis")
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d?.mandis?.length) setMandis(d.mandis);
      })
      .catch(() => {});
  }, []);

  const loadMarket = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      if (selectedMandiId) {
        params.set("mandi_id", selectedMandiId);
      } else if (farmerInput.district) {
        params.set("district", farmerInput.district);
      }
      if (farmerInput.latitude != null) params.set("lat", String(farmerInput.latitude));
      if (farmerInput.longitude != null) params.set("lon", String(farmerInput.longitude));
      const res = await fetch(`/api/market/prices?${params.toString()}`);
      if (!res.ok) throw new Error(await extractApiError(res, t("common.error")));
      const json = await res.json();
      setData(json);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [selectedMandiId, farmerInput.district, farmerInput.latitude, farmerInput.longitude, t]);

  useEffect(() => {
    loadMarket();
  }, [loadMarket]);

  const filtered = useMemo(() => {
    const list = data?.prices || [];
    const q = query.trim();
    if (!q) return list;
    return list.filter((item) => cropMatchesQuery(item.crop_key, item.name, q));
  }, [data, query]);

  return (
    <div className="main-container">
      <PageHeader
        icon={Store}
        title={t("market.title")}
        subtitle={t("market.subtitle")}
        badges={
          data?.mandi && (
            <>
              <span className="pill-badge" style={{ background: "rgba(255,255,255,0.16)", color: "#ffffff" }}>
                <MapPin size={13} aria-hidden="true" />
                {pickLang(data.mandi.name, language)} · {data.mandi.distance_km} {t("common.km")}
              </span>
              <span className="pill-badge earth">{t("dashboard.syntheticBadge")}</span>
            </>
          )
        }
      />

      {data?.disclaimer && (
        <div className="earth-callout" role="note">
          {pickLang(data.disclaimer, language)}
        </div>
      )}

      {error && (
        <ErrorBanner
          title={t("common.error")}
          message={error}
          onRetry={loadMarket}
          retryLabel={t("common.retry")}
        />
      )}

      <section className="card">
        <div className="section-heading">
          <div>
            <h2>{t("market.tableTitle")}</h2>
            <p className="section-subtitle">{t("market.tableSub")}</p>
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.55rem", alignItems: "center" }}>
            {mandis.length > 0 && (
              <select
                className="search-input"
                aria-label={t("market.mandiFilterLabel")}
                value={selectedMandiId}
                onChange={(e) => setSelectedMandiId(e.target.value)}
              >
                <option value="">{t("market.nearestMandiOption")}</option>
                {mandis.map((m) => (
                  <option key={m.id} value={m.id}>
                    {pickLang(m.name, language)} ({pickLang(m.district, language)})
                  </option>
                ))}
              </select>
            )}
            <div style={{ position: "relative", minInlineSize: "min(100%, 230px)" }}>
              <Search
                size={15}
                color="#55685d"
                aria-hidden="true"
                style={{ position: "absolute", insetInlineStart: 12, insetBlockStart: "50%", transform: "translateY(-50%)" }}
              />
              <input
                type="search"
                className="search-input"
                aria-label={t("market.searchPlaceholder")}
                placeholder={t("market.searchPlaceholder")}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                style={{ width: "100%", paddingInlineStart: "2.15rem" }}
              />
            </div>
          </div>
        </div>

        {loading ? (
          <LoadingCard lines={5} />
        ) : error ? null : filtered.length === 0 ? (
          <EmptyState icon={Store} title={t("market.emptyState")} />
        ) : (
          <div className="table-wrapper" tabIndex={0} role="region" aria-label={t("market.tableTitle")}>
            <table className="data-table market-table">
              <thead>
                <tr>
                  <th>{t("market.cropCol")}</th>
                  <th>{t("market.modalCol")}</th>
                  <th>{t("market.rangeCol")}</th>
                  <th>{t("market.trendCol")}</th>
                  <th>{t("market.forecastCol")}</th>
                  <th>{t("advisory.bestMonths")}</th>
                  <th>{t("market.actionCol")}</th>
                </tr>
              </thead>
              <tbody className="tabular-nums">
                {filtered.map((row) => (
                  <tr key={row.crop_key}>
                    <th scope="row">
                      <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", minWidth: 132 }}>
                        <CropIllustration cropKey={row.crop_key} color={row.color} size={34} />
                        <div>
                          <div>{getCropDisplayName(row.crop_key, row.name, language)}</div>
                          <div style={{ fontSize: "0.73rem", fontWeight: 500, color: "var(--slate-600)" }}>
                            {row.latest_date} · {t("market.syntheticShort")}
                          </div>
                        </div>
                      </div>
                    </th>
                    <td style={{ fontWeight: 800, color: "var(--forest-800)" }}>
                      {fmtInr(row.modal_price_inr)}/{t("common.quintal")}
                    </td>
                    <td>
                      {fmtInr(row.min_price_inr)} – {fmtInr(row.max_price_inr)}
                    </td>
                    <td>
                      {row.quarter_change_pct > 0 ? (
                        <span className="trend-up" style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                          <TrendingUp size={14} aria-hidden="true" />+{row.quarter_change_pct}%
                        </span>
                      ) : row.quarter_change_pct < 0 ? (
                        <span className="trend-down" style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                          <TrendingDown size={14} aria-hidden="true" />{row.quarter_change_pct}%
                        </span>
                      ) : (
                        <span className="trend-flat">0.0%</span>
                      )}
                    </td>
                    <td>
                      <div>{fmtInr(row.forecast_low_inr)} – {fmtInr(row.forecast_high_inr)}</div>
                      {row.forecast_target_period && (
                        <div style={{ fontSize: "0.72rem", color: "var(--slate-600)" }}>
                          {t("market.forecastTargetPrefix")} {row.forecast_target_period}
                        </div>
                      )}
                    </td>
                    <td style={{ maxWidth: 118, whiteSpace: "normal", lineHeight: 1.3 }}>
                      {pickLang(row.best_selling_months, language).join(", ")}
                    </td>
                    <td>
                      <Link
                        to={`/analysis?crop=${row.crop_key}`}
                        className="btn btn-secondary"
                        style={{ minBlockSize: "34px", padding: "0.28rem 0.65rem", fontSize: "0.79rem", whiteSpace: "nowrap" }}
                      >
                        <span>{t("market.analyzeBtn")}</span>
                        <ArrowRight size={13} aria-hidden="true" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
