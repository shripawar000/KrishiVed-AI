import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BookOpenCheck,
  BrainCircuit,
  CalendarRange,
  CheckCircle2,
  ChevronDown,
  CloudRain,
  CloudSun,
  Compass,
  Droplets,
  ExternalLink,
  FlaskConical,
  GitCompareArrows,
  Landmark,
  ListChecks,
  Printer,
  Save,
  Search,
  Sparkles,
  Store,
  TestTube2,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { extractApiError, useApp } from "../context/AppContext";
import { apiFetch } from "../utils/api";
import { pickLang } from "../i18n";
import { cropMatchesQuery, getCropDisplayName } from "../i18n/cropNames";
import PageHeader from "../components/PageHeader";
import CropIllustration from "../components/CropIllustration";
import OodWarningBanner from "../components/OodWarningBanner";
import TermLabel from "../components/TermLabel";
import { EmptyState, ErrorBanner, LoadingCard } from "../components/StatusState";

function fmtInr(n) {
  return `₹${Number(n).toLocaleString("en-IN")}`;
}

function parseOptionalNumber(raw) {
  if (raw === "" || raw === null || raw === undefined) return null;
  const num = Number(raw);
  return Number.isFinite(num) ? num : null;
}

export default function CropAnalysisPage() {
  const { language, t, farmerInput, districts, authStatus, user, savedFarms, showToast } = useApp();
  const [searchParams] = useSearchParams();

  const [mode, setMode] = useState(searchParams.get("mode") === "compare" ? "compare" : "analyze"); // "analyze" | "compare"
  const [step, setStep] = useState(1); // 1=Select Crop, 2=Farm Details, 3=Analyze/Report
  const [crops, setCrops] = useState([]);
  const [loadingCrops, setLoadingCrops] = useState(true);
  const [cropsError, setCropsError] = useState(null);

  const [searchQuery, setSearchQuery] = useState("");
  const [highlightedIdx, setHighlightedIdx] = useState(0);
  const [selectedCropKey, setSelectedCropKey] = useState(searchParams.get("crop") || "");
  const searchInputRef = useRef(null);

  // Farm details — optional fields intentionally default to empty strings so values are never fabricated
  const [form, setForm] = useState({
    district: farmerInput.district || "Pune",
    season: farmerInput.season || "Kharif",
    soil_type: farmerInput.soil_type || "Medium Black",
    water_availability: farmerInput.water_availability || "Moderate",
    irrigation_method: farmerInput.irrigation_method || "Drip",
    land_area_acres: "",
    ph: "",
    nitrogen: "",
    phosphorus: "",
    potassium: "",
  });
  const [validationErr, setValidationErr] = useState(null);

  // Single analysis state
  const [analyzing, setAnalyzing] = useState(false);
  const [analysisErr, setAnalysisErr] = useState(null);
  const [report, setReport] = useState(null);
  const [selectedFarmId, setSelectedFarmId] = useState("");
  const [savingReport, setSavingReport] = useState(false);

  // Compare state
  const [compareKeys, setCompareKeys] = useState([]);
  const [comparing, setComparing] = useState(false);
  const [compareErr, setCompareErr] = useState(null);
  const [compareResult, setCompareResult] = useState(null);

  const loadCropCatalog = useCallback(async () => {
    setLoadingCrops(true);
    setCropsError(null);
    try {
      const res = await fetch("/api/v1/crops");
      if (!res.ok) throw new Error(await extractApiError(res, t("common.error")));
      const json = await res.json();
      setCrops(json.crops || []);
    } catch (err) {
      setCropsError(err.message);
    } finally {
      setLoadingCrops(false);
    }
  }, [t]);

  useEffect(() => {
    loadCropCatalog();
  }, [loadCropCatalog]);

  // Client-side instant filter (mirrors backend fuzzy catalog across all 22 crops in EN/MR/HI)
  const filteredCrops = useMemo(() => {
    const q = searchQuery.trim();
    if (!q) return crops;
    return crops.filter((c) => cropMatchesQuery(c.crop_key, c.name, q));
  }, [crops, searchQuery]);

  // Support seamless "Analyze This Crop" handoff from Top 5 recommendations
  const top5HandoffRanRef = useRef(false);
  useEffect(() => {
    const cropParam = searchParams.get("crop");
    const fromTop5 = searchParams.get("from_top5") === "1";
    if (!cropParam || !fromTop5 || top5HandoffRanRef.current) return;
    top5HandoffRanRef.current = true;
    const prefilledForm = {
      district: farmerInput.district || "Pune",
      season: farmerInput.season || "Kharif",
      soil_type: farmerInput.soil_type || "Medium Black",
      water_availability: farmerInput.water_availability || "Moderate",
      irrigation_method: farmerInput.irrigation_method || "Drip",
      land_area_acres: farmerInput.land_area_acres != null ? String(farmerInput.land_area_acres) : "",
      ph: farmerInput.ph != null ? String(farmerInput.ph) : "",
      nitrogen: farmerInput.nitrogen != null ? String(farmerInput.nitrogen) : "",
      phosphorus: farmerInput.phosphorus != null ? String(farmerInput.phosphorus) : "",
      potassium: farmerInput.potassium != null ? String(farmerInput.potassium) : "",
    };
    setSelectedCropKey(cropParam);
    setForm(prefilledForm);
    setMode("analyze");
    setStep(3);
    (async () => {
      setAnalyzing(true);
      setAnalysisErr(null);
      try {
        const res = await fetch("/api/v1/analysis", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            crop_key: cropParam,
            district: prefilledForm.district || null,
            latitude: farmerInput.latitude ?? null,
            longitude: farmerInput.longitude ?? null,
            season: prefilledForm.season,
            soil_type: prefilledForm.soil_type,
            water_availability: prefilledForm.water_availability,
            irrigation_method: prefilledForm.irrigation_method,
            land_area_acres: parseOptionalNumber(prefilledForm.land_area_acres),
            ph: parseOptionalNumber(prefilledForm.ph),
            nitrogen: parseOptionalNumber(prefilledForm.nitrogen),
            phosphorus: parseOptionalNumber(prefilledForm.phosphorus),
            potassium: parseOptionalNumber(prefilledForm.potassium),
          }),
        });
        if (!res.ok) throw new Error(await extractApiError(res, t("common.error")));
        const data = await res.json();
        setReport(data);
      } catch (err) {
        setAnalysisErr(err.message);
      } finally {
        setAnalyzing(false);
      }
    })();
  }, [searchParams, farmerInput, t]);

  useEffect(() => {
    setHighlightedIdx(0);
  }, [searchQuery]);

  const selectedCrop = useMemo(
    () => crops.find((c) => c.crop_key === selectedCropKey) || null,
    [crops, selectedCropKey]
  );

  const handleLoadFromSession = () => {
    setForm({
      district: farmerInput.district || "Pune",
      season: farmerInput.season || "Kharif",
      soil_type: farmerInput.soil_type || "Medium Black",
      water_availability: farmerInput.water_availability || "Moderate",
      irrigation_method: farmerInput.irrigation_method || "Drip",
      land_area_acres: farmerInput.land_area_acres != null ? String(farmerInput.land_area_acres) : "",
      ph: farmerInput.ph != null ? String(farmerInput.ph) : "",
      nitrogen: farmerInput.nitrogen != null ? String(farmerInput.nitrogen) : "",
      phosphorus: farmerInput.phosphorus != null ? String(farmerInput.phosphorus) : "",
      potassium: farmerInput.potassium != null ? String(farmerInput.potassium) : "",
    });
    setValidationErr(null);
  };

  const handleCropKeyDown = (e) => {
    if (!filteredCrops.length) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setHighlightedIdx((prev) => Math.min(filteredCrops.length - 1, prev + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setHighlightedIdx((prev) => Math.max(0, prev - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const target = filteredCrops[highlightedIdx];
      if (target) setSelectedCropKey(target.crop_key);
    } else if (e.key === "Escape") {
      setSearchQuery("");
    }
  };

  const validateFormFields = () => {
    const area = parseOptionalNumber(form.land_area_acres);
    const ph = parseOptionalNumber(form.ph);
    const n = parseOptionalNumber(form.nitrogen);
    const p = parseOptionalNumber(form.phosphorus);
    const k = parseOptionalNumber(form.potassium);
    if (area !== null && (area <= 0 || area > 500)) return t("input.validationError");
    if (ph !== null && (ph < 3.5 || ph > 9.5)) return t("input.validationPh");
    if ((n !== null && (n < 0 || n > 300)) || (p !== null && (p < 0 || p > 200)) || (k !== null && (k < 0 || k > 300))) {
      return t("input.validationNpk");
    }
    return null;
  };

  const buildPayloadBase = () => ({
    district: form.district || null,
    season: form.season,
    soil_type: form.soil_type,
    water_availability: form.water_availability,
    irrigation_method: form.irrigation_method,
    ph: parseOptionalNumber(form.ph),
    nitrogen: parseOptionalNumber(form.nitrogen),
    phosphorus: parseOptionalNumber(form.phosphorus),
    potassium: parseOptionalNumber(form.potassium),
  });

  const handleAnalyze = async () => {
    if (!selectedCropKey) {
      setValidationErr(t("analysis.selectCropRequired"));
      setStep(1);
      return;
    }
    const err = validateFormFields();
    if (err) {
      setValidationErr(err);
      return;
    }
    setValidationErr(null);
    setAnalysisErr(null);
    setAnalyzing(true);
    setStep(3);
    try {
      const payload = {
        crop_key: selectedCropKey,
        ...buildPayloadBase(),
        land_area_acres: parseOptionalNumber(form.land_area_acres),
      };
      const res = await fetch("/api/v1/analysis", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error(await extractApiError(res, t("common.error")));
      const data = await res.json();
      setReport(data);
    } catch (e) {
      setAnalysisErr(e.message);
    } finally {
      setAnalyzing(false);
    }
  };

  const toggleCompareCrop = (key) => {
    setCompareErr(null);
    setCompareKeys((prev) => {
      if (prev.includes(key)) return prev.filter((k) => k !== key);
      if (prev.length >= 3) return prev;
      return [...prev, key];
    });
  };

  const handleRunCompare = async () => {
    if (compareKeys.length < 2) {
      setCompareErr(t("analysis.compareMinError"));
      return;
    }
    const err = validateFormFields();
    if (err) {
      setCompareErr(err);
      return;
    }
    setCompareErr(null);
    setComparing(true);
    try {
      const res = await fetch("/api/v1/compare", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          crop_keys: compareKeys,
          ...buildPayloadBase(),
        }),
      });
      if (!res.ok) throw new Error(await extractApiError(res, t("common.error")));
      setCompareResult(await res.json());
    } catch (e) {
      setCompareErr(e.message);
    } finally {
      setComparing(false);
    }
  };

  const handleSaveReport = async () => {
    if (!report || !user) return;
    setSavingReport(true);
    try {
      const res = await apiFetch("/api/reports", {
        method: "POST",
        body: JSON.stringify({
          farm_id: selectedFarmId || null,
          crop_key: report.crop_overview.crop_key,
          crop_name_en: report.crop_overview.name.en,
          crop_name_mr: report.crop_overview.name.mr,
          schema_version: report.api_version || "v1",
          input_snapshot: buildPayloadBase(),
          result_snapshot: report,
        }),
      });
      if (!res.ok) throw new Error(await extractApiError(res, t("common.error")));
      showToast("success", t("reports.savedSuccessToast"));
    } catch (err) {
      showToast("error", err.message);
    } finally {
      setSavingReport(false);
    }
  };

  const handleLoadSavedFarm = (farmId) => {
    setSelectedFarmId(farmId);
    const f = savedFarms.find((item) => item.id === farmId);
    if (!f) return;
    setForm({
      district: f.district,
      season: f.season,
      soil_type: f.soil_type,
      water_availability: f.water_availability,
      irrigation_method: f.irrigation_method,
      land_area_acres: f.land_area_acres != null ? String(f.land_area_acres) : "",
      ph: f.ph != null ? String(f.ph) : "",
      nitrogen: f.nitrogen != null ? String(f.nitrogen) : "",
      phosphorus: f.phosphorus != null ? String(f.phosphorus) : "",
      potassium: f.potassium != null ? String(f.potassium) : "",
    });
    setValidationErr(null);
  };

  const soilTypes = Object.keys(t("input.soilTypes"));
  const waterLevels = Object.keys(t("input.waterLevels"));
  const irrigationMethods = Object.keys(t("input.irrigationMethods"));
  const seasons = Object.keys(t("input.seasons"));

  const statusBadgeClass = (st) => {
    if (st === "adequate" || st === "optimal" || st === "high") return "good";
    if (st === "low" || st === "missing" || st === "caution") return "warn";
    return "earth";
  };

  return (
    <div className="main-container">
      <PageHeader
        icon={BookOpenCheck}
        title={t("analysis.pageTitle")}
        subtitle={t("analysis.pageSubtitle")}
        actions={
          <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap" }}>
            <button
              type="button"
              className={`btn ${mode === "analyze" ? "btn-secondary" : "btn-ghost-light"}`}
              onClick={() => setMode("analyze")}
            >
              <Sparkles size={15} aria-hidden="true" />
              <span>{t("analysis.modeAnalyze")}</span>
            </button>
            <button
              type="button"
              className={`btn ${mode === "compare" ? "btn-secondary" : "btn-ghost-light"}`}
              onClick={() => setMode("compare")}
            >
              <GitCompareArrows size={15} aria-hidden="true" />
              <span>{t("analysis.modeCompare")}</span>
            </button>
          </div>
        }
      />

      {cropsError && (
        <ErrorBanner
          title={t("common.error")}
          message={cropsError}
          onRetry={loadCropCatalog}
          retryLabel={t("common.retry")}
        />
      )}

      {/* ==================== SINGLE CROP GUIDED WORKFLOW ==================== */}
      {mode === "analyze" && (
        <>
          {/* Guided Step Indicator */}
          <nav className="stepper-bar no-print" aria-label={t("analysis.stepperAria")}>
            {[
              { num: 1, label: t("analysis.step1") },
              { num: 2, label: t("analysis.step2") },
              { num: 3, label: t("analysis.step3") },
            ].map((s) => (
              <button
                key={s.num}
                type="button"
                className={`stepper-item ${step === s.num ? "active" : step > s.num ? "done" : ""}`}
                onClick={() => {
                  if (s.num === 1 || (s.num === 2 && selectedCropKey) || (s.num === 3 && report)) {
                    setStep(s.num);
                  }
                }}
              >
                <span className="stepper-num tabular-nums">{s.num}</span>
                <span>{s.label}</span>
              </button>
            ))}
          </nav>

          {/* STEP 1: Searchable 22-Crop Picker */}
          {step === 1 && (
            <section className="card" aria-labelledby="step1-heading">
              <div className="section-heading">
                <div>
                  <h2 id="step1-heading">
                    <Search size={19} color="#39e879" aria-hidden="true" />
                    <span>{t("analysis.step1Title")}</span>
                  </h2>
                  <p className="section-subtitle">{t("analysis.step1Sub")}</p>
                </div>
                <span className="pill-badge tabular-nums">
                  {loadingCrops
                    ? t("common.loading")
                    : `${filteredCrops.length} / ${crops.length} ${t("analysis.cropsAvailable")}`}
                </span>
              </div>

              <div style={{ position: "relative", marginBlockEnd: "1rem" }}>
                <Search
                  size={16}
                  color="#55685d"
                  aria-hidden="true"
                  style={{ position: "absolute", insetInlineStart: 12, insetBlockStart: "50%", transform: "translateY(-50%)" }}
                />
                <input
                  ref={searchInputRef}
                  type="search"
                  className="search-input"
                  aria-label={t("analysis.searchPlaceholder")}
                  placeholder={t("analysis.searchPlaceholder")}
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  onKeyDown={handleCropKeyDown}
                  style={{ width: "100%", paddingInlineStart: "2.2rem" }}
                />
              </div>

              {loadingCrops ? (
                <LoadingCard lines={4} />
              ) : filteredCrops.length === 0 ? (
                <EmptyState icon={Search} title={t("market.emptyState")} />
              ) : (
                <div className="crop-picker-grid" role="listbox" aria-label={t("analysis.step1Title")}>
                  {filteredCrops.map((crop, idx) => {
                    const isSelected = selectedCropKey === crop.crop_key;
                    const isActive = idx === highlightedIdx;
                    return (
                      <button
                        key={crop.crop_key}
                        type="button"
                        role="option"
                        aria-selected={isSelected}
                        className={`crop-picker-card ${isSelected ? "selected" : ""} ${isActive ? "keyboard-active" : ""}`}
                        onClick={() => {
                          setSelectedCropKey(crop.crop_key);
                          setHighlightedIdx(idx);
                          setValidationErr(null);
                        }}
                      >
                        <CropIllustration cropKey={crop.crop_key} color={crop.color} size={46} />
                        <div style={{ minInlineSize: 0, textAlign: "start" }}>
                          <div style={{ fontWeight: 800, fontSize: "0.94rem", color: "var(--slate-900)" }}>
                            {getCropDisplayName(crop.crop_key, crop.name, language)}
                          </div>
                          <div style={{ fontSize: "0.75rem", color: "var(--slate-600)" }}>
                            {crop.duration_days[0]}–{crop.duration_days[1]} {t("advisory.days")} · {crop.water_mm[0]}–{crop.water_mm[1]} mm
                          </div>
                        </div>
                      </button>
                    );
                  })}
                </div>
              )}

              {selectedCrop && (
                <div className="selected-crop-banner" style={{ marginBlockStart: "1.1rem" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.85rem", minInlineSize: 0 }}>
                    <CropIllustration cropKey={selectedCrop.crop_key} color={selectedCrop.color} size={52} />
                    <div>
                      <div style={{ fontSize: "0.75rem", fontWeight: 700, color: "var(--forest-800)", textTransform: "uppercase" }}>
                        {t("analysis.selectedCropLabel")}
                      </div>
                      <div style={{ fontSize: "1.08rem", fontWeight: 800, color: "var(--slate-900)" }}>
                        {getCropDisplayName(selectedCrop.crop_key, selectedCrop.name, language)}
                      </div>
                      <div style={{ fontSize: "0.83rem", color: "var(--slate-600)" }}>
                        {pickLang(selectedCrop.description, language)}
                      </div>
                    </div>
                  </div>
                  <button type="button" className="btn btn-primary" onClick={() => setStep(2)}>
                    <span>{t("analysis.nextFarmDetails")}</span>
                    <ArrowRight size={16} aria-hidden="true" />
                  </button>
                </div>
              )}
            </section>
          )}

          {/* STEP 2: Farm Details (Required vs Optional, never fabricates blanks) */}
          {step === 2 && (
            <section className="card" aria-labelledby="step2-heading">
              <div className="section-heading">
                <div>
                  <h2 id="step2-heading">
                    <Compass size={19} color="#39e879" aria-hidden="true" />
                    <span>{t("analysis.step2Title")}</span>
                  </h2>
                  <p className="section-subtitle">
                    {selectedCrop ? `${t("analysis.selectedCropLabel")}: ${getCropDisplayName(selectedCrop.crop_key, selectedCrop.name, language)}` : t("analysis.step2Sub")}
                  </p>
                </div>
                <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                  {user && savedFarms.length > 0 && (
                    <select
                      className="search-input"
                      aria-label={t("farms.useSavedFarmLabel")}
                      value={selectedFarmId}
                      onChange={(e) => handleLoadSavedFarm(e.target.value)}
                    >
                      <option value="">{t("farms.useSavedFarmLabel")}</option>
                      {savedFarms.map((f) => (
                        <option key={f.id} value={f.id}>{f.name} ({f.district})</option>
                      ))}
                    </select>
                  )}
                  <button type="button" className="btn btn-outline" onClick={handleLoadFromSession}>
                    <span>{t("analysis.loadSessionBtn")}</span>
                  </button>
                </div>
              </div>

              <div className="info-callout" style={{ marginBlockEnd: "1rem" }}>
                {t("analysis.optionalFieldsNote")}
              </div>

              {validationErr && (
                <div className="smart-alert error" role="alert" style={{ marginBlockEnd: "1rem" }}>
                  <span>{validationErr}</span>
                </div>
              )}

              <div className="input-grid-two">
                <fieldset className="fieldset-panel">
                  <legend>
                    {t("analysis.requiredGroup")} <span className="pill-badge good">{t("analysis.requiredBadge")}</span>
                  </legend>
                  <div className="fields-grid">
                    <div className="field">
                      <label htmlFor="an-district">{t("input.district")}</label>
                      <select
                        id="an-district"
                        value={form.district}
                        onChange={(e) => setForm((prev) => ({ ...prev, district: e.target.value }))}
                      >
                        {(districts.length ? districts : [{ district: "Pune", district_mr: "पुणे" }]).map((d) => (
                          <option key={d.district} value={d.district}>
                            {language === "en" ? d.district : `${d.district_mr} (${d.district})`}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="field">
                      <label htmlFor="an-season">{t("input.season")}</label>
                      <select
                        id="an-season"
                        value={form.season}
                        onChange={(e) => setForm((prev) => ({ ...prev, season: e.target.value }))}
                      >
                        {seasons.map((s) => (
                          <option key={s} value={s}>{t(`input.seasons.${s}`)}</option>
                        ))}
                      </select>
                    </div>
                    <div className="field">
                      <label htmlFor="an-soil">{t("input.soilType")}</label>
                      <select
                        id="an-soil"
                        value={form.soil_type}
                        onChange={(e) => setForm((prev) => ({ ...prev, soil_type: e.target.value }))}
                      >
                        {soilTypes.map((st) => (
                          <option key={st} value={st}>{t(`input.soilTypes.${st}`)}</option>
                        ))}
                      </select>
                    </div>
                    <div className="field">
                      <label htmlFor="an-water">{t("input.waterAvailability")}</label>
                      <select
                        id="an-water"
                        value={form.water_availability}
                        onChange={(e) => setForm((prev) => ({ ...prev, water_availability: e.target.value }))}
                      >
                        {waterLevels.map((w) => (
                          <option key={w} value={w}>{t(`input.waterLevels.${w}`)}</option>
                        ))}
                      </select>
                    </div>
                    <div className="field">
                      <label htmlFor="an-irr">{t("input.irrigationMethod")}</label>
                      <select
                        id="an-irr"
                        value={form.irrigation_method}
                        onChange={(e) => setForm((prev) => ({ ...prev, irrigation_method: e.target.value }))}
                      >
                        {irrigationMethods.map((im) => (
                          <option key={im} value={im}>{t(`input.irrigationMethods.${im}`)}</option>
                        ))}
                      </select>
                    </div>
                  </div>
                </fieldset>

                <fieldset className="fieldset-panel">
                  <legend>
                    {t("analysis.optionalGroup")} <span className="pill-badge earth">{t("analysis.optionalBadge")}</span>
                  </legend>
                  <div className="fields-grid">
                    <div className="field">
                      <label htmlFor="an-area">{t("input.landArea")}</label>
                      <input
                        id="an-area"
                        type="number"
                        step="0.25"
                        min="0.25"
                        max="500"
                        placeholder={t("analysis.leaveBlankHint")}
                        value={form.land_area_acres}
                        onChange={(e) => setForm((prev) => ({ ...prev, land_area_acres: e.target.value }))}
                      />
                    </div>
                    <div className="field">
                      <label htmlFor="an-ph">
                        <TermLabel termKey="soil_ph" lang={language} showDesc={language !== "en"} fallbackLabel={t("input.soilPh")} />
                      </label>
                      <input
                        id="an-ph"
                        type="number"
                        step="0.1"
                        min="3.5"
                        max="9.5"
                        placeholder="e.g. 6.8"
                        value={form.ph}
                        onChange={(e) => setForm((prev) => ({ ...prev, ph: e.target.value }))}
                      />
                    </div>
                    <div className="field">
                      <label htmlFor="an-n">
                        <TermLabel termKey="nitrogen" lang={language} showDesc={language !== "en"} fallbackLabel={`${t("input.nitrogen")} (${t("input.unitKgAcre")})`} />
                      </label>
                      <input
                        id="an-n"
                        type="number"
                        step="1"
                        min="0"
                        max="300"
                        placeholder={t("analysis.leaveBlankHint")}
                        value={form.nitrogen}
                        onChange={(e) => setForm((prev) => ({ ...prev, nitrogen: e.target.value }))}
                      />
                    </div>
                    <div className="field">
                      <label htmlFor="an-p">
                        <TermLabel termKey="phosphorus" lang={language} showDesc={language !== "en"} fallbackLabel={`${t("input.phosphorus")} (${t("input.unitKgAcre")})`} />
                      </label>
                      <input
                        id="an-p"
                        type="number"
                        step="1"
                        min="0"
                        max="200"
                        placeholder={t("analysis.leaveBlankHint")}
                        value={form.phosphorus}
                        onChange={(e) => setForm((prev) => ({ ...prev, phosphorus: e.target.value }))}
                      />
                    </div>
                    <div className="field">
                      <label htmlFor="an-k">
                        <TermLabel termKey="potassium" lang={language} showDesc={language !== "en"} fallbackLabel={`${t("input.potassium")} (${t("input.unitKgAcre")})`} />
                      </label>
                      <input
                        id="an-k"
                        type="number"
                        step="1"
                        min="0"
                        max="300"
                        placeholder={t("analysis.leaveBlankHint")}
                        value={form.potassium}
                        onChange={(e) => setForm((prev) => ({ ...prev, potassium: e.target.value }))}
                      />
                    </div>
                  </div>
                </fieldset>
              </div>

              <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.65rem", marginBlockStart: "1.15rem" }}>
                <button type="button" className="btn btn-outline" onClick={() => setStep(1)}>
                  <ArrowLeft size={16} aria-hidden="true" />
                  <span>{t("analysis.backBtn")}</span>
                </button>
                <button type="button" className="btn btn-primary" onClick={handleAnalyze} disabled={analyzing}>
                  <Sparkles size={16} aria-hidden="true" />
                  <span>{analyzing ? t("analysis.analyzingBtn") : t("analysis.runAnalysisBtn")}</span>
                </button>
              </div>
            </section>
          )}

          {/* STEP 3: Unified 9-Section Analysis Report */}
          {step === 3 && (
            <>
              <div className="no-print" style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem" }}>
                <button type="button" className="btn btn-outline" onClick={() => setStep(2)}>
                  <ArrowLeft size={15} aria-hidden="true" />
                  <span>{t("analysis.editDetailsBtn")}</span>
                </button>
                {report && (
                  <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                    {authStatus.authEnabled && user && (
                      <button type="button" className="btn btn-primary" onClick={handleSaveReport} disabled={savingReport}>
                        <Save size={15} aria-hidden="true" />
                        <span>{savingReport ? t("input.syncing") : t("reports.saveReportBtn")}</span>
                      </button>
                    )}
                    <button type="button" className="btn btn-secondary" onClick={() => window.print()}>
                      <Printer size={15} aria-hidden="true" />
                      <span>{t("reports.printBtn")}</span>
                    </button>
                  </div>
                )}
              </div>

              {analyzing && <LoadingCard lines={6} />}

              {analysisErr && (
                <ErrorBanner
                  title={t("common.error")}
                  message={analysisErr}
                  onRetry={handleAnalyze}
                  retryLabel={t("common.retry")}
                />
              )}

              {!analyzing && report && (
                <AnalysisReportView report={report} language={language} t={t} statusBadgeClass={statusBadgeClass} />
              )}
            </>
          )}
        </>
      )}

      {/* ==================== CROP COMPARISON (2-3 CROPS) ==================== */}
      {mode === "compare" && (
        <section className="card" aria-labelledby="compare-heading">
          <div className="section-heading">
            <div>
              <h2 id="compare-heading">
                <GitCompareArrows size={19} color="#39e879" aria-hidden="true" />
                <span>{t("analysis.compareTitle")}</span>
              </h2>
              <p className="section-subtitle">{t("analysis.compareSub")}</p>
            </div>
            <span className="pill-badge tabular-nums">
              {compareKeys.length} / 3 {t("analysis.selectedCount")}
            </span>
          </div>

          {compareErr && (
            <div className="smart-alert error" role="alert" style={{ marginBlockEnd: "1rem" }}>
              <span>{compareErr}</span>
            </div>
          )}

          <div className="crop-picker-grid" style={{ marginBlockEnd: "1rem" }}>
            {crops.map((crop) => {
              const chosen = compareKeys.includes(crop.crop_key);
              const disabled = !chosen && compareKeys.length >= 3;
              return (
                <button
                  key={crop.crop_key}
                  type="button"
                  disabled={disabled}
                  className={`crop-picker-card ${chosen ? "selected" : ""}`}
                  style={{ opacity: disabled ? 0.52 : 1 }}
                  onClick={() => toggleCompareCrop(crop.crop_key)}
                >
                  <CropIllustration cropKey={crop.crop_key} color={crop.color} size={40} />
                  <div style={{ textAlign: "start" }}>
                    <div style={{ fontWeight: 700, fontSize: "0.9rem" }}>{getCropDisplayName(crop.crop_key, crop.name, language)}</div>
                    <div style={{ fontSize: "0.73rem", color: "var(--slate-600)" }}>
                      {crop.water_mm[0]}–{crop.water_mm[1]} mm
                    </div>
                  </div>
                </button>
              );
            })}
          </div>

          <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap", marginBlockEnd: "1.2rem" }}>
            <button type="button" className="btn btn-primary" onClick={handleRunCompare} disabled={comparing || compareKeys.length < 2}>
              <GitCompareArrows size={15} aria-hidden="true" />
              <span>{comparing ? t("analysis.analyzingBtn") : t("analysis.runCompareBtn")}</span>
            </button>
            {compareKeys.length > 0 && (
              <button type="button" className="btn btn-outline" onClick={() => { setCompareKeys([]); setCompareResult(null); }}>
                {t("analysis.clearCompareBtn")}
              </button>
            )}
          </div>

          {compareResult && (
            <>
              <div className="earth-callout" style={{ marginBlockEnd: "1rem" }}>
                {pickLang(compareResult.omission_note, language)}
              </div>
              <div className="table-wrapper" tabIndex={0} role="region" aria-label={t("analysis.compareTitle")}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>{t("dashboard.table.parameter")}</th>
                      {compareResult.comparisons.map((c) => (
                        <th key={c.crop_key}>{getCropDisplayName(c.crop_key, c.name, language)}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="tabular-nums">
                    <tr>
                      <th scope="row">{t("dashboard.table.suitability")}</th>
                      {compareResult.comparisons.map((c) => (
                        <td key={c.crop_key}>
                          <span className={`pill-badge ${statusBadgeClass(c.suitability_category.code)}`}>
                            {c.suitability_pct} / 100 · {pickLang(c.suitability_category, language)}
                          </span>
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <th scope="row">{t("input.season")}</th>
                      {compareResult.comparisons.map((c) => (
                        <td key={c.crop_key}>{(language === "mr" ? c.seasons_mr : language === "hi" ? c.seasons_hi || c.seasons : c.seasons).join(", ")}</td>
                      ))}
                    </tr>
                    <tr>
                      <th scope="row">{t("input.soilType")}</th>
                      {compareResult.comparisons.map((c) => (
                        <td key={c.crop_key}>{(language === "mr" ? c.soil_types_mr : language === "hi" ? c.soil_types_hi || c.soil_types : c.soil_types).join(", ")}</td>
                      ))}
                    </tr>
                    <tr>
                      <th scope="row">{t("input.soilPh")}</th>
                      {compareResult.comparisons.map((c) => (
                        <td key={c.crop_key}>{c.optimal_ph[0]} – {c.optimal_ph[1]}</td>
                      ))}
                    </tr>
                    <tr>
                      <th scope="row">NPK ({t("input.unitKgAcre")})</th>
                      {compareResult.comparisons.map((c) => (
                        <td key={c.crop_key}>
                          N {c.optimal_npk.N[0]}–{c.optimal_npk.N[1]} · P {c.optimal_npk.P[0]}–{c.optimal_npk.P[1]} · K {c.optimal_npk.K[0]}–{c.optimal_npk.K[1]}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <th scope="row">{t("dashboard.table.waterReq")}</th>
                      {compareResult.comparisons.map((c) => (
                        <td key={c.crop_key}>{c.water_mm[0]} – {c.water_mm[1]} mm</td>
                      ))}
                    </tr>
                    <tr>
                      <th scope="row">{t("dashboard.table.duration")}</th>
                      {compareResult.comparisons.map((c) => (
                        <td key={c.crop_key}>{c.duration_days[0]} – {c.duration_days[1]} {t("advisory.days")}</td>
                      ))}
                    </tr>
                    <tr>
                      <th scope="row">{t("dashboard.table.riskLevel")}</th>
                      {compareResult.comparisons.map((c) => (
                        <td key={c.crop_key}>{pickLang(c.risk_level, language)}</td>
                      ))}
                    </tr>
                  </tbody>
                </table>
              </div>
            </>
          )}
        </section>
      )}
    </div>
  );
}

function AnalysisReportView({ report, language, t, statusBadgeClass }) {
  const ov = report.crop_overview;
  const suit = report.crop_suitability;
  const soil = report.soil_analysis;
  const irr = report.irrigation_recommendations;
  const fert = report.fertilizer_suggestions;
  const wx = report.weather_advisory;
  const mkt = report.market_information;
  const schemes = report.government_schemes || [];
  const actions = report.action_plan || [];

  const attrChart = (suit.attribution?.feature_contributions || []).map((item) => ({
    feature: pickLang(item.label, language),
    impact: item.shap_pct,
  }));

  return (
    <div style={{ display: "grid", gap: "1.2rem" }}>
      {/* 1. Crop Overview */}
      <section className="card">
        <div className="section-heading">
          <div style={{ display: "flex", alignItems: "center", gap: "0.9rem" }}>
            <CropIllustration cropKey={ov.crop_key} color={ov.color} size={58} />
            <div>
              <h2>{t("analysis.sec1Title")}: {getCropDisplayName(ov.crop_key, ov.name, language)}</h2>
              <p className="section-subtitle">{pickLang(ov.description, language)}</p>
            </div>
          </div>
          <span className={`suitability-pill tabular-nums ${suit.category.code === "high" ? "high" : suit.category.code === "moderate" ? "mid" : "low"}`}>
            {suit.suitability_pct} / 100 · {pickLang(suit.category, language)}
          </span>
        </div>

        <div className="metrics-grid tabular-nums" style={{ marginBlockEnd: "0.9rem" }}>
          <div className="metric-box">
            <div className="metric-label">{t("input.season")}</div>
            <div style={{ fontWeight: 700 }}>
              {(language === "mr" ? ov.seasons_mr : language === "hi" ? ov.seasons_hi || ov.seasons : ov.seasons).join(", ")}
            </div>
          </div>
          <div className="metric-box">
            <div className="metric-label">{t("input.soilType")}</div>
            <div style={{ fontWeight: 700, fontSize: "0.9rem" }}>
              {(language === "mr" ? ov.soil_types_mr : language === "hi" ? ov.soil_types_hi || ov.soil_types : ov.soil_types).join(", ")}
            </div>
          </div>
          <div className="metric-box">
            <div className="metric-label">{t("dashboard.table.duration")}</div>
            <div className="metric-value">{ov.duration_days[0]}–{ov.duration_days[1]} {t("advisory.days")}</div>
          </div>
          <div className="metric-box">
            <div className="metric-label">{t("dashboard.table.waterReq")}</div>
            <div className="metric-value">{ov.water_mm[0]}–{ov.water_mm[1]} mm</div>
          </div>
        </div>

        <details className="expand-panel">
          <summary>
            <CalendarRange size={16} aria-hidden="true" />
            <span>{t("advisory.mod1Title")}</span>
            <ChevronDown size={16} className="expand-chevron" aria-hidden="true" />
          </summary>
          <div className="timeline-track" style={{ marginBlockStart: "0.85rem" }}>
            {ov.timeline.map((st, idx) => (
              <div key={st.stage_id} className="timeline-step">
                <span className="timeline-step-day">{idx + 1}. {language === "mr" ? st.day_range_mr : st.day_range}</span>
                <h4 style={{ margin: "0 0 0.25rem", fontSize: "0.93rem" }}>{pickLang(st.name, language)}</h4>
                <p style={{ margin: 0, fontSize: "0.82rem", color: "var(--slate-700)" }}>{pickLang(st.tip, language)}</p>
              </div>
            ))}
          </div>
        </details>
      </section>

      {/* 2. Crop Suitability */}
      <section className="card">
        <div className="section-heading">
          <div>
            <h2>
              <BrainCircuit size={19} color="#39e879" aria-hidden="true" />
              <span>{t("analysis.sec2Title")}</span>
            </h2>
            <p className="section-subtitle">{pickLang(suit.score_explanation, language)}</p>
          </div>
          <span className="pill-badge earth">
            {suit.score_basis === "ml-and-context" ? t("analysis.basisMlContext") : t("analysis.basisContextOnly")}
          </span>
        </div>

        <OodWarningBanner oodWarning={suit.ood_warning} />

        <div className="grid-two-even">
          <div className="metric-box" style={{ background: "rgba(57, 232, 121, 0.08)", borderColor: "rgba(57, 232, 121, 0.28)" }}>
            <strong style={{ color: "var(--forest-900)", display: "block", marginBlockEnd: "0.45rem" }}>
              {t("analysis.supportingTitle")}
            </strong>
            {suit.supporting_factors.length === 0 ? (
              <span style={{ fontSize: "0.85rem", color: "var(--slate-600)" }}>—</span>
            ) : (
              <ul style={{ margin: 0, paddingInlineStart: "1.1rem", display: "grid", gap: "0.35rem", fontSize: "0.87rem" }}>
                {suit.supporting_factors.map((f) => <li key={f.key}>{pickLang(f, language)}</li>)}
              </ul>
            )}
          </div>
          <div className="metric-box" style={{ background: "rgba(245, 158, 11, 0.1)", borderColor: "rgba(245, 158, 11, 0.35)" }}>
            <strong style={{ color: "#fcd34d", display: "block", marginBlockEnd: "0.45rem" }}>
              {t("analysis.cautionsTitle")}
            </strong>
            {suit.limitations_and_cautions.length === 0 ? (
              <span style={{ fontSize: "0.85rem", color: "var(--slate-600)" }}>{t("analysis.noMajorCautions")}</span>
            ) : (
              <ul style={{ margin: 0, paddingInlineStart: "1.1rem", display: "grid", gap: "0.35rem", fontSize: "0.87rem" }}>
                {suit.limitations_and_cautions.map((f) => <li key={f.key}>{pickLang(f, language)}</li>)}
              </ul>
            )}
          </div>
        </div>

        {attrChart.length > 0 && (
          <details className="expand-panel" style={{ marginBlockStart: "0.9rem" }}>
            <summary>
              <BrainCircuit size={16} aria-hidden="true" />
              <span>{t("advisory.shapTitle")}</span>
              <ChevronDown size={16} className="expand-chevron" aria-hidden="true" />
            </summary>
            <div className="earth-callout" style={{ marginBlock: "0.75rem" }}>
              {pickLang(suit.attribution_note, language)}
            </div>
            <div style={{ width: "100%", height: 260 }}>
              <ResponsiveContainer>
                <BarChart data={attrChart} layout="vertical" margin={{ top: 4, right: 20, left: 12, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#22303c" />
                  <XAxis type="number" unit="%" tick={{ fontSize: 11 }} />
                  <YAxis type="category" dataKey="feature" width={138} tick={{ fontSize: 11 }} />
                  <Tooltip formatter={(val) => [`${val > 0 ? "+" : ""}${val}%`, t("advisory.saabasTooltipLabel")]} />
                  <Bar dataKey="impact" radius={[0, 4, 4, 0]}>
                    {attrChart.map((e, i) => <Cell key={i} fill={e.impact >= 0 ? "#39e879" : "#f87171"} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </details>
        )}
      </section>

      {/* 3. Soil Analysis */}
      <section className="card">
        <div className="section-heading">
          <div>
            <h2>
              <TestTube2 size={19} color="#39e879" aria-hidden="true" />
              <span>{t("analysis.sec3Title")}</span>
            </h2>
            <p className="section-subtitle">{pickLang(soil.source_note, language)}</p>
          </div>
          {!soil.has_complete_soil_test && (
            <span className="pill-badge warn">{t("analysis.incompleteSoilBadge")}</span>
          )}
        </div>
        <div className="table-wrapper" tabIndex={0} role="region" aria-label={t("analysis.sec3Title")}>
          <table className="data-table">
            <thead>
              <tr>
                <th>{t("dashboard.table.parameter")}</th>
                <th>{t("analysis.suppliedValCol")}</th>
                <th>{t("analysis.documentedBandCol")}</th>
                <th>{t("analysis.statusCol")}</th>
              </tr>
            </thead>
            <tbody className="tabular-nums">
              {soil.parameters.map((p) => (
                <tr key={p.parameter}>
                  <th scope="row">{pickLang(p.label, language)}</th>
                  <td>{p.supplied_value !== null ? `${p.supplied_value} ${p.unit}`.trim() : "—"}</td>
                  <td>{p.optimal_min} – {p.optimal_max} {p.unit}</td>
                  <td>
                    <span className={`pill-badge ${statusBadgeClass(p.status)}`}>
                      {t(`analysis.soilStatus.${p.status}`)}
                    </span>
                    <div style={{ fontSize: "0.76rem", color: "var(--slate-600)", marginTop: 2 }}>
                      {pickLang(p.note, language)}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* 4. Irrigation Recommendations */}
      <section className="card">
        <div className="section-heading">
          <div>
            <h2>
              <Droplets size={19} color="#38bdf8" aria-hidden="true" />
              <span>{t("analysis.sec4Title")}</span>
            </h2>
            <p className="section-subtitle">
              {irr.available ? pickLang(irr.estimate_note, language) : pickLang(irr.reason, language)}
            </p>
          </div>
          <span className="pill-badge earth">{t("analysis.estimatedBadge")}</span>
        </div>

        {irr.available && irr.plan ? (
          <>
            <div className="metrics-grid tabular-nums">
              <div className="metric-box">
                <div className="metric-label">{t("advisory.etoLabel")}</div>
                <div className="metric-value">{irr.plan.eto_mm_day} mm/day</div>
              </div>
              <div className="metric-box">
                <div className="metric-label">{t("advisory.seasonalWater")}</div>
                <div className="metric-value">{irr.plan.seasonal_requirement_mm} mm</div>
              </div>
              <div className="metric-box">
                <div className="metric-label">{t("advisory.dailyWater")}</div>
                <div className="metric-value">{irr.plan.daily_average_liters_per_acre.toLocaleString("en-IN")} L</div>
              </div>
              <div className="metric-box">
                <div className="metric-label">{t("advisory.perAcreTotal")}</div>
                <div className="metric-value">{fmtInr(irr.plan.irrigation_planner.cost_breakdown.total_per_acre_inr)}</div>
              </div>
            </div>
            <details className="expand-panel" style={{ marginBlockStart: "0.9rem" }}>
              <summary>
                <Droplets size={16} aria-hidden="true" />
                <span>{t("advisory.irrigationPlanner")}</span>
                <ChevronDown size={16} className="expand-chevron" aria-hidden="true" />
              </summary>
              <div className="table-wrapper" style={{ marginBlockStart: "0.75rem" }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>{t("advisory.stageCol")}</th>
                      <th>{t("advisory.kcCol")}</th>
                      <th>{t("advisory.demandCol")}</th>
                      <th>{t("advisory.freqCol")}</th>
                    </tr>
                  </thead>
                  <tbody className="tabular-nums">
                    {irr.plan.irrigation_planner.schedule.map((row, i) => (
                      <tr key={i}>
                        <th scope="row">{pickLang(row.stage, language)}</th>
                        <td>{row.kc}</td>
                        <td>{row.liters_acre_day.toLocaleString("en-IN")} L ({row.etc_mm_day} mm)</td>
                        <td>{pickLang(row.frequency, language)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          </>
        ) : (
          <div className="smart-alert warning">{pickLang(irr.reason, language)}</div>
        )}
      </section>

      {/* 5. Fertilizer Suggestions */}
      <section className="card">
        <div className="section-heading">
          <div>
            <h2>
              <FlaskConical size={19} color="#39e879" aria-hidden="true" />
              <span>{t("analysis.sec5Title")}</span>
            </h2>
            <p className="section-subtitle">{pickLang(fert.note, language)}</p>
          </div>
          <span className={`pill-badge ${fert.available ? "earth" : "warn"}`}>
            {fert.available ? t("analysis.estimatedBadge") : t("analysis.needsSoilTestBadge")}
          </span>
        </div>

        {fert.available && fert.plan ? (
          <>
            <div className={`smart-alert ${fert.plan.smart_weather_alert.active ? "warning" : "safe"}`} style={{ marginBlockEnd: "0.9rem" }}>
              {fert.plan.smart_weather_alert.active ? <AlertTriangle size={19} aria-hidden="true" /> : <CheckCircle2 size={19} aria-hidden="true" />}
              <span>{pickLang(fert.plan.smart_weather_alert.message, language)}</span>
            </div>
            <div className="table-wrapper">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>{t("advisory.fertilizerCol")}</th>
                    <th>{t("advisory.dosageAcre")}</th>
                    <th>{t("advisory.costAcre")}</th>
                    {fert.land_area_provided && <th>{t("advisory.farmTotalKg")}</th>}
                  </tr>
                </thead>
                <tbody className="tabular-nums">
                  {fert.plan.products.map((prod) => (
                    <tr key={prod.id}>
                      <th scope="row">{pickLang(prod.name, language)}</th>
                      <td>{prod.dosage_kg_per_acre} kg</td>
                      <td>{fmtInr(prod.cost_per_acre_inr)}</td>
                      {fert.land_area_provided && <td>{prod.total_kg_for_farm} kg</td>}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <div className="smart-alert warning">{pickLang(fert.note, language)}</div>
        )}
      </section>

      {/* 6. Weather-Based Advisory */}
      <section className="card">
        <div className="section-heading">
          <div>
            <h2>
              <CloudSun size={19} color="#38bdf8" aria-hidden="true" />
              <span>{t("analysis.sec6Title")}</span>
            </h2>
          </div>
          <span className={`status-chip ${wx.is_live ? "live" : "fallback"}`}>
            {wx.data_status === "live" ? t("weather.liveBadge") : wx.data_status === "unavailable" ? t("analysis.unavailableBadge") : t("weather.fallbackBadge")}
          </span>
        </div>

        {wx.available ? (
          <div className="grid-two-even">
            <div className="metric-box">
              <strong style={{ display: "block", marginBlockEnd: "0.45rem" }}>{t("analysis.currentConditionsTitle")}</strong>
              <div style={{ display: "grid", gap: "0.25rem", fontSize: "0.88rem" }} className="tabular-nums">
                <div>{t("input.temperature")}: <strong>{wx.current.temperature_c}°C</strong></div>
                <div>{t("input.humidity")}: <strong>{wx.current.humidity_pct}%</strong></div>
                <div>{t("input.windSpeed")}: <strong>{wx.current.wind_speed_kmh} km/h</strong></div>
                <div>{t("input.weatherCondition")}: <strong>{pickLang(wx.current.condition, language)}</strong></div>
              </div>
            </div>
            <div className="metric-box" style={{ background: "var(--sky-50)", borderColor: "#bae6fd" }}>
              <strong style={{ display: "flex", alignItems: "center", gap: 6, marginBlockEnd: "0.45rem", color: "#7dd3fc" }}>
                <CloudRain size={15} aria-hidden="true" />
                {t("analysis.forecastConditionsTitle")}
              </strong>
              <div style={{ display: "grid", gap: "0.25rem", fontSize: "0.88rem" }} className="tabular-nums">
                <div>{t("input.seasonalRainfall")}: <strong>{wx.forecast.seasonal_rainfall_mm} mm</strong></div>
                <div>{t("input.rainWindow")}: <strong>{pickLang(wx.forecast.rain_window, language)}</strong></div>
                <div>{t("input.rainProb5d")}: <strong>{wx.forecast.rain_probability_next_5d}% (~{wx.forecast.forecast_rain_mm_5d} mm)</strong></div>
              </div>
            </div>
          </div>
        ) : (
          <div className="smart-alert warning">{pickLang(wx.note, language)}</div>
        )}
      </section>

      {/* 7. Market Information */}
      <section className="card">
        <div className="section-heading">
          <div>
            <h2>
              <Store size={19} color="#9a5108" aria-hidden="true" />
              <span>{t("analysis.sec7Title")}</span>
            </h2>
          </div>
          <span className={`pill-badge ${mkt.data_status === "live" ? "good" : "earth"}`}>
            {mkt.data_status === "live" ? t("analysis.liveMarketBadge") : mkt.data_status === "unavailable" ? t("analysis.unavailableBadge") : t("dashboard.syntheticBadge")}
          </span>
        </div>

        {mkt.available && mkt.details ? (
          <>
            <div className="earth-callout" style={{ marginBlockEnd: "0.9rem" }}>
              {pickLang(mkt.disclosure, language)}
            </div>
            <div className="metrics-grid tabular-nums">
              <div className="metric-box">
                <div className="metric-label">{t("advisory.nearestMandi")}</div>
                <div style={{ fontWeight: 700, fontSize: "0.94rem" }}>{pickLang(mkt.details.recommended_market.name, language)}</div>
              </div>
              <div className="metric-box">
                <div className="metric-label">{t("advisory.currentPrice")}</div>
                <div className="metric-value">{fmtInr(mkt.details.current_price_per_quintal_inr)} / {t("common.quintal")}</div>
              </div>
              <div className="metric-box">
                <div className="metric-label">{t("advisory.aiFuturePrice")}</div>
                <div className="metric-value" style={{ fontSize: "1rem" }}>
                  {fmtInr(mkt.details.ai_predicted_price_range.min_inr)} – {fmtInr(mkt.details.ai_predicted_price_range.max_inr)}
                </div>
              </div>
              <div className="metric-box">
                <div className="metric-label">{t("advisory.bestMonths")}</div>
                <div style={{ fontWeight: 700 }}>{pickLang(mkt.details.best_selling_months, language).join(", ")}</div>
              </div>
            </div>
            <details className="expand-panel" style={{ marginBlockStart: "0.9rem" }}>
              <summary>
                <Store size={16} aria-hidden="true" />
                <span>{t("advisory.historicalChart")}</span>
                <ChevronDown size={16} className="expand-chevron" aria-hidden="true" />
              </summary>
              <div style={{ width: "100%", height: 240, marginBlockStart: "0.75rem" }}>
                <ResponsiveContainer>
                  <AreaChart data={mkt.details.historical_prices} margin={{ top: 8, right: 16, left: 0, bottom: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#22303c" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: "0.8rem" }} />
                    <Area type="monotone" dataKey="modal_price" name={t("advisory.modalPrice")} stroke="#39e879" fill="rgba(57, 232, 121, 0.18)" strokeWidth={2} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </details>
          </>
        ) : (
          <div className="smart-alert warning">{t("analysis.unavailableBadge")}</div>
        )}
      </section>

      {/* 8. Government Schemes */}
      <section className="card">
        <div className="section-heading">
          <div>
            <h2>
              <Landmark size={19} color="#39e879" aria-hidden="true" />
              <span>{t("analysis.sec8Title")}</span>
            </h2>
            <p className="section-subtitle">{t("analysis.schemeDisclaimer")}</p>
          </div>
        </div>
        <div className="grid-two-even">
          {schemes.map((s) => (
            <div key={s.id} className="metric-box" style={{ display: "grid", gap: "0.35rem" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.4rem", flexWrap: "wrap" }}>
                <strong style={{ color: "var(--slate-900)" }}>{s.code} · {pickLang(s.name, language)}</strong>
                <a href={s.portal_url} target="_blank" rel="noopener noreferrer" className="pill-badge" style={{ textDecoration: "none" }}>
                  <span>{t("analysis.officialPortal")}</span>
                  <ExternalLink size={12} aria-hidden="true" />
                </a>
              </div>
              <div style={{ fontSize: "0.84rem", color: "var(--slate-700)" }}>{pickLang(s.relevance_note, language)}</div>
            </div>
          ))}
        </div>
      </section>

      {/* 9. Action Plan */}
      <section className="card">
        <div className="section-heading">
          <div>
            <h2>
              <ListChecks size={19} color="#39e879" aria-hidden="true" />
              <span>{t("analysis.sec9Title")}</span>
            </h2>
            <p className="section-subtitle">{t("analysis.sec9Sub")}</p>
          </div>
        </div>
        <div style={{ display: "grid", gap: "0.65rem" }}>
          {actions.map((act, idx) => (
            <div key={idx} className="metric-box" style={{ display: "flex", gap: "0.75rem", alignItems: "flex-start" }}>
              <span className={`pill-badge ${act.priority === "high" ? "warn" : act.priority === "medium" ? "earth" : "good"}`}>
                {t(`analysis.priority.${act.priority}`)}
              </span>
              <div>
                <strong style={{ display: "block", color: "var(--slate-900)" }}>{pickLang(act.title, language)}</strong>
                <span style={{ fontSize: "0.86rem", color: "var(--slate-700)" }}>{pickLang(act.detail, language)}</span>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Connected Related Modules */}
      <section className="card no-print">
        <div className="section-heading" style={{ marginBlockEnd: "0.75rem", paddingBlockEnd: "0.55rem" }}>
          <h2 style={{ fontSize: "1rem" }}>{t("analysis.relatedModulesTitle")}</h2>
        </div>
        <div className="module-tiles-grid">
          <Link to="/weather" className="module-tile"><CloudSun size={17} color="#38bdf8" aria-hidden="true" /><span>{t("nav.weather")}</span></Link>
          <Link to="/market" className="module-tile"><Store size={17} color="#9a5108" aria-hidden="true" /><span>{t("nav.market")}</span></Link>
          <Link to="/schemes" className="module-tile"><Landmark size={17} color="#39e879" aria-hidden="true" /><span>{t("nav.schemes")}</span></Link>
          <Link to="/loans" className="module-tile"><Compass size={17} color="#7c5124" aria-hidden="true" /><span>{t("nav.loans")}</span></Link>
        </div>
      </section>
    </div>
  );
}
