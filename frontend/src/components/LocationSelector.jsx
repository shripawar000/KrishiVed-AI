import React, { useEffect, useState } from "react";
import { Check, Compass, Info, MapPin, Navigation } from "lucide-react";
import { useApp } from "../context/AppContext";
import { pickLang } from "../i18n";

/**
 * Reusable Location Selector supporting:
 * - Browser GPS detection with explicit accuracy & reverse-geocode transparency
 * - Full hierarchy: State -> District -> Taluka -> Village/Town/Locality
 * - Honest GPS vs Manual source distinction
 * - Account persistence for signed-in users, session-only notice for guests
 */
export default function LocationSelector({ compact = false, onConfirmed = null }) {
  const {
    language,
    t,
    user,
    locationMode,
    gpsStatus,
    farmerInput,
    weatherMeta,
    districts,
    loadingWeather,
    detectGpsLocation,
    confirmLocation,
  } = useApp();

  const [stateName, setStateName] = useState(weatherMeta.locationHierarchy?.state || "Maharashtra");
  const [district, setDistrict] = useState(farmerInput.district || "");
  const [taluka, setTaluka] = useState(weatherMeta.locationHierarchy?.taluka || "");
  const [locality, setLocality] = useState(weatherMeta.locationHierarchy?.locality || "");
  const [confirming, setConfirming] = useState(false);
  const [locError, setLocError] = useState(null);

  useEffect(() => {
    setDistrict(farmerInput.district || "");
  }, [farmerInput.district]);

  useEffect(() => {
    if (weatherMeta.locationHierarchy?.state) setStateName(weatherMeta.locationHierarchy.state);
    if (weatherMeta.locationHierarchy?.taluka != null) setTaluka(weatherMeta.locationHierarchy.taluka || "");
    if (weatherMeta.locationHierarchy?.locality != null) setLocality(weatherMeta.locationHierarchy.locality || "");
  }, [weatherMeta.locationHierarchy]);

  const handleConfirm = async (e) => {
    e.preventDefault();
    setLocError(null);
    if (!district) return;
    if (!taluka.trim()) {
      setLocError(t("location.talukaRequired"));
      return;
    }
    if (!locality.trim()) {
      setLocError(t("location.localityRequired"));
      return;
    }
    setConfirming(true);
    try {
      const result = await confirmLocation({
        state: stateName.trim() || "Maharashtra",
        district,
        taluka: taluka.trim(),
        locality: locality.trim(),
        source: "manual",
      });
      if (onConfirmed && result) onConfirmed(result);
    } finally {
      setConfirming(false);
    }
  };

  const isCoarseGps = locationMode === "gps" && weatherMeta.gpsCoarseWarning;
  const revFailed =
    locationMode === "gps" &&
    (weatherMeta.reverseGeocodeStatus === "failed" || weatherMeta.reverseGeocodeStatus === "mismatch");
  const locationDisplay = pickLang(weatherMeta.locationLabel, language) || farmerInput.district;

  return (
    <section className={compact ? "" : "card"} aria-label={t("location.selectorTitle")}>
      {!compact && (
        <div className="section-heading" style={{ marginBlockEnd: "0.75rem" }}>
          <div>
            <h2 style={{ fontSize: "1.05rem" }}>
              <MapPin size={18} color="#39e879" aria-hidden="true" />
              <span>{t("location.selectorTitle")}</span>
            </h2>
            <p className="section-subtitle">{t("location.selectorSub")}</p>
          </div>
          <span className={`pill-badge ${locationMode === "gps" && !isCoarseGps && !revFailed ? "good" : "earth"}`}>
            {locationMode === "gps" ? <Navigation size={12} aria-hidden="true" /> : <Compass size={12} aria-hidden="true" />}
            <span>
              {locationMode === "gps"
                ? isCoarseGps
                  ? t("location.sourceGpsCoarse")
                  : t("location.sourceGps")
                : t("location.sourceManual")}
            </span>
          </span>
        </div>
      )}

      {/* GPS Feedback Banners */}
      {(gpsStatus === "denied" || gpsStatus === "unavailable" || gpsStatus === "timeout") && (
        <div className="smart-alert warning" role="alert" style={{ marginBlockEnd: "0.85rem" }}>
          <Info size={18} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
          <div style={{ display: "grid", gap: "0.2rem" }}>
            <span>
              {gpsStatus === "denied"
                ? t("weather.gpsDenied")
                : gpsStatus === "timeout"
                ? t("weather.gpsTimeout")
                : t("weather.gpsUnavailable")}
            </span>
            {gpsStatus === "denied" && (
              <span style={{ fontSize: "0.8rem" }}>{t("location.permissionHelp")}</span>
            )}
          </div>
        </div>
      )}

      {isCoarseGps && (
        <div className="smart-alert warning" role="alert" style={{ marginBlockEnd: "0.85rem" }}>
          <MapPin size={18} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
          <span>{t("weather.gpsCoarseWarning")}</span>
        </div>
      )}

      {revFailed && (
        <div className="smart-alert warning" role="alert" style={{ marginBlockEnd: "0.85rem" }}>
          <MapPin size={18} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
          <span>
            {weatherMeta.reverseGeocodeStatus === "mismatch"
              ? t("weather.reverseGeocodeMismatch")
              : t("weather.reverseGeocodeFailed")}{" "}
            <strong className="tabular-nums">
              ({Number(farmerInput.latitude).toFixed(4)}°N, {Number(farmerInput.longitude).toFixed(4)}°E)
            </strong>
          </span>
        </div>
      )}

      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.55rem", alignItems: "center", marginBlockEnd: "0.85rem" }}>
        <button
          type="button"
          className="btn btn-secondary"
          onClick={detectGpsLocation}
          disabled={loadingWeather || gpsStatus === "locating"}
        >
          <Navigation size={15} aria-hidden="true" />
          <span>{gpsStatus === "locating" ? t("weather.gpsLocating") : t("location.useCurrentBtn")}</span>
        </button>
        <span className="pill-badge tabular-nums">
          <Compass size={12} aria-hidden="true" />
          <span>
            {locationDisplay} ({Number(farmerInput.latitude).toFixed(4)}°N, {Number(farmerInput.longitude).toFixed(4)}°E
            {locationMode === "gps" && weatherMeta.gpsAccuracyM != null
              ? ` · ±${
                  weatherMeta.gpsAccuracyM >= 1000
                    ? `${(weatherMeta.gpsAccuracyM / 1000).toFixed(1)} ${t("common.km")}`
                    : `${weatherMeta.gpsAccuracyM} m`
                }`
              : ""}
            )
          </span>
        </span>
      </div>

      {/* Resolved Hierarchy Strip */}
      {weatherMeta.locationHierarchy &&
        Object.values(weatherMeta.locationHierarchy).some(Boolean) && (
          <div
            className="info-callout"
            style={{ marginBlockEnd: "0.85rem", fontSize: "0.8rem", display: "flex", flexWrap: "wrap", gap: "0.55rem" }}
          >
            <strong>{t("location.hierarchyTitle")}:</strong>
            {[
              weatherMeta.locationHierarchy.locality,
              weatherMeta.locationHierarchy.town_city,
              weatherMeta.locationHierarchy.taluka,
              weatherMeta.locationHierarchy.district,
              weatherMeta.locationHierarchy.state,
              weatherMeta.locationHierarchy.country,
            ]
              .filter(Boolean)
              .map((part, idx) => (
                <span key={`${part}-${idx}`}>{part}</span>
              ))}
          </div>
        )}

      <form onSubmit={handleConfirm} style={{ display: "grid", gap: "0.75rem" }}>
        <div className="fields-grid">
          <div className="field">
            <label htmlFor="loc-state">{t("location.stateLabel")}</label>
            <input
              id="loc-state"
              type="text"
              value={stateName}
              onChange={(e) => setStateName(e.target.value)}
            />
          </div>

          <div className="field">
            <label htmlFor="loc-district">{t("location.districtLabel")}</label>
            <select
              id="loc-district"
              value={district}
              onChange={(e) => setDistrict(e.target.value)}
              required
            >
              {(districts.length
                ? districts
                : [{ district: farmerInput.district || "Pune", district_mr: weatherMeta.districtMr || "पुणे" }]
              ).map((d) => (
                <option key={d.district} value={d.district}>
                  {language === "en" ? d.district : `${d.district_mr} (${d.district})`}
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label htmlFor="loc-taluka">{t("location.talukaLabel")} *</label>
            <input
              id="loc-taluka"
              type="text"
              required
              minLength={2}
              value={taluka}
              onChange={(e) => { setTaluka(e.target.value); if (locError) setLocError(null); }}
              placeholder={t("location.talukaPlaceholder")}
            />
          </div>

          <div className="field">
            <label htmlFor="loc-locality">{t("location.localityLabel")} *</label>
            <input
              id="loc-locality"
              type="text"
              required
              minLength={2}
              value={locality}
              onChange={(e) => { setLocality(e.target.value); if (locError) setLocError(null); }}
              placeholder={t("location.villagePlaceholder")}
            />
          </div>
        </div>

        {locError && (
          <div className="smart-alert warning" role="alert">
            <Info size={16} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
            <span>{locError}</span>
          </div>
        )}

        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: "0.6rem" }}>
          <span style={{ fontSize: "0.78rem", color: "var(--slate-600)" }}>
            {user ? t("location.savedAccountNote") : t("location.guestSessionNote")}
          </span>
          <button type="submit" className="btn btn-primary" disabled={confirming || loadingWeather}>
            <Check size={15} aria-hidden="true" />
            <span>{t("location.confirmBtn")}</span>
          </button>
        </div>
      </form>
    </section>
  );
}
