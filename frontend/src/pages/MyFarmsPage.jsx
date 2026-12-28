import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Database,
  Edit3,
  LogIn,
  Plus,
  Star,
  Tractor,
  Trash2,
} from "lucide-react";
import { useApp } from "../context/AppContext";
import { apiFetch, extractApiError } from "../utils/api";
import { pickLang } from "../i18n";
import PageHeader from "../components/PageHeader";
import { EmptyState, ErrorBanner, LoadingCard } from "../components/StatusState";
import ConfirmDialog from "../components/ConfirmDialog";

const EMPTY_FORM = {
  name: "",
  district: "Pune",
  taluka: "",
  locality: "",
  season: "Kharif",
  soil_type: "Medium Black",
  water_availability: "Moderate",
  irrigation_method: "Drip",
  land_area_acres: "",
  ph: "",
  nitrogen: "",
  phosphorus: "",
  potassium: "",
  is_default: false,
};

function optNum(v) {
  if (v === "" || v === null || v === undefined) return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

export default function MyFarmsPage() {
  const { language, t, authStatus, user, farmerInput, weatherMeta, districts, loadSavedFarms, setFarmerInput, showToast } = useApp();
  const navigate = useNavigate();

  const [farms, setFarms] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [editingId, setEditingId] = useState(null);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [confirmDeleteFarm, setConfirmDeleteFarm] = useState(null);

  const fetchFarms = useCallback(async () => {
    if (!authStatus.authEnabled || !user) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch("/api/farms");
      if (!res.ok) throw new Error(await extractApiError(res, t("common.error")));
      const data = await res.json();
      setFarms(data.farms || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [authStatus.authEnabled, user, t]);

  useEffect(() => {
    fetchFarms();
  }, [fetchFarms]);

  const startCreate = () => {
    setEditingId(null);
    setForm({ ...EMPTY_FORM, district: farmerInput.district || "Pune" });
    setShowForm(true);
  };

  const startEdit = (farm) => {
    setEditingId(farm.id);
    setForm({
      name: farm.name,
      district: farm.district,
      taluka: farm.taluka || "",
      locality: farm.locality || "",
      season: farm.season,
      soil_type: farm.soil_type,
      water_availability: farm.water_availability,
      irrigation_method: farm.irrigation_method,
      land_area_acres: farm.land_area_acres != null ? String(farm.land_area_acres) : "",
      ph: farm.ph != null ? String(farm.ph) : "",
      nitrogen: farm.nitrogen != null ? String(farm.nitrogen) : "",
      phosphorus: farm.phosphorus != null ? String(farm.phosphorus) : "",
      potassium: farm.potassium != null ? String(farm.potassium) : "",
      is_default: Boolean(farm.is_default),
    });
    setShowForm(true);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    if (!form.name.trim()) {
      setError(t("farms.nameRequired"));
      return;
    }
    if (!form.taluka.trim()) {
      setError(t("location.talukaRequired"));
      return;
    }
    if (!form.locality.trim()) {
      setError(t("location.localityRequired"));
      return;
    }
    setSaving(true);
    try {
      const payload = {
        name: form.name.trim(),
        district: form.district,
        taluka: form.taluka.trim(),
        locality: form.locality.trim(),
        season: form.season,
        soil_type: form.soil_type,
        water_availability: form.water_availability,
        irrigation_method: form.irrigation_method,
        land_area_acres: optNum(form.land_area_acres),
        ph: optNum(form.ph),
        nitrogen: optNum(form.nitrogen),
        phosphorus: optNum(form.phosphorus),
        potassium: optNum(form.potassium),
        is_default: form.is_default,
      };
      const res = await apiFetch(editingId ? `/api/farms/${editingId}` : "/api/farms", {
        method: editingId ? "PUT" : "POST",
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error(await extractApiError(res, t("common.error")));
      setShowForm(false);
      setEditingId(null);
      await fetchFarms();
      await loadSavedFarms();
      showToast("success", t("farms.savedToast"));
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const handleSetDefault = async (farmId) => {
    const res = await apiFetch(`/api/farms/${farmId}/default`, { method: "POST" });
    if (res.ok) {
      await fetchFarms();
      await loadSavedFarms();
      showToast("success", t("farms.defaultUpdatedToast"));
    }
  };

  const handleDelete = async (farmId) => {
    const res = await apiFetch(`/api/farms/${farmId}`, { method: "DELETE" });
    setConfirmDeleteFarm(null);
    if (res.ok) {
      await fetchFarms();
      await loadSavedFarms();
      showToast("success", t("farms.deletedToast"));
    } else {
      setError(await extractApiError(res, t("common.error")));
    }
  };

  const handleUseForAnalysis = (farm) => {
    setFarmerInput((prev) => ({
      ...prev,
      district: farm.district,
      season: farm.season,
      soil_type: farm.soil_type,
      water_availability: farm.water_availability,
      irrigation_method: farm.irrigation_method,
      land_area_acres: farm.land_area_acres ?? prev.land_area_acres,
      ph: farm.ph ?? prev.ph,
      nitrogen: farm.nitrogen ?? prev.nitrogen,
      phosphorus: farm.phosphorus ?? prev.phosphorus,
      potassium: farm.potassium ?? prev.potassium,
    }));
    navigate("/analysis");
  };

  const soilTypes = Object.keys(t("input.soilTypes"));
  const waterLevels = Object.keys(t("input.waterLevels"));
  const irrigationMethods = Object.keys(t("input.irrigationMethods"));
  const seasons = Object.keys(t("input.seasons"));
  const locationDisplay = pickLang(weatherMeta.locationLabel, language) || farmerInput.district;

  // Guest / Unconfigured Mode
  if (!authStatus.authEnabled || !user) {
    return (
      <div className="main-container">
        <PageHeader
          icon={Tractor}
          title={t("farms.title")}
          subtitle={t("farms.subtitle")}
          badges={<span className="pill-badge earth">{t("profile.guestModeBadge")}</span>}
        />
        <div className="earth-callout" role="note" style={{ display: "flex", gap: "0.65rem", alignItems: "flex-start" }}>
          <Database size={18} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
          <span>{t("farms.persistenceNotice")}</span>
        </div>
        <section className="card">
          <div className="section-heading">
            <div>
              <h2>{t("farms.activeSessionTitle")}</h2>
              <p className="section-subtitle">{t("farms.activeSessionSub")}</p>
            </div>
            <Link to="/" className="btn btn-primary">
              <span>{t("farms.editInputsBtn")}</span>
              <ArrowRight size={15} aria-hidden="true" />
            </Link>
          </div>
          <div className="metrics-grid tabular-nums">
            <div className="metric-box"><div className="metric-label">{t("input.district")}</div><div className="metric-value" style={{ fontSize: "1.05rem" }}>{locationDisplay}</div></div>
            <div className="metric-box"><div className="metric-label">{t("input.landArea")}</div><div className="metric-value">{farmerInput.land_area_acres} {t("common.acres")}</div></div>
            <div className="metric-box"><div className="metric-label">{t("input.soilType")}</div><div className="metric-value" style={{ fontSize: "1rem" }}>{t(`input.soilTypes.${farmerInput.soil_type}`)}</div></div>
          </div>
        </section>
        <EmptyState
          icon={LogIn}
          title={t("farms.emptyTitle")}
          description={t("farms.emptyDesc")}
          action={
            <Link to={authStatus.authEnabled ? "/login" : "/profile"} className="btn btn-outline">
              {authStatus.authEnabled ? t("auth.signInBtn") : t("farms.viewAuthReadiness")}
            </Link>
          }
        />
      </div>
    );
  }

  return (
    <div className="main-container">
      <PageHeader
        icon={Tractor}
        title={t("farms.title")}
        subtitle={t("farms.subtitle")}
        actions={
          <button type="button" className="btn btn-secondary" onClick={startCreate}>
            <Plus size={16} aria-hidden="true" />
            <span>{t("farms.addFarmBtn")}</span>
          </button>
        }
      />

      {error && (
        <ErrorBanner title={t("common.error")} message={error} onRetry={fetchFarms} retryLabel={t("common.retry")} />
      )}

      {showForm && (
        <section className="card">
          <h2 style={{ marginTop: 0 }}>{editingId ? t("farms.editFarmTitle") : t("farms.addFarmBtn")}</h2>
          <form onSubmit={handleSubmit} style={{ display: "grid", gap: "0.95rem" }}>
            <div className="fields-grid">
              <div className="field">
                <label htmlFor="farm-name">{t("farms.farmNameLabel")}</label>
                <input id="farm-name" type="text" required value={form.name} onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))} />
              </div>
              <div className="field">
                <label htmlFor="farm-dist">{t("input.district")}</label>
                <select id="farm-dist" value={form.district} onChange={(e) => setForm((p) => ({ ...p, district: e.target.value }))}>
                  {(districts.length ? districts : [{ district: "Pune", district_mr: "पुणे" }]).map((d) => (
                    <option key={d.district} value={d.district}>{language === "en" ? d.district : `${d.district_mr} (${d.district})`}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="farm-taluka">{t("location.talukaLabel")} *</label>
                <input id="farm-taluka" type="text" required minLength={2} value={form.taluka} onChange={(e) => setForm((p) => ({ ...p, taluka: e.target.value }))} placeholder={t("location.talukaPlaceholder")} />
              </div>
              <div className="field">
                <label htmlFor="farm-locality">{t("location.localityLabel")} *</label>
                <input id="farm-locality" type="text" required minLength={2} value={form.locality} onChange={(e) => setForm((p) => ({ ...p, locality: e.target.value }))} placeholder={t("location.villagePlaceholder")} />
              </div>
              <div className="field">
                <label htmlFor="farm-season">{t("input.season")}</label>
                <select id="farm-season" value={form.season} onChange={(e) => setForm((p) => ({ ...p, season: e.target.value }))}>
                  {seasons.map((s) => <option key={s} value={s}>{t(`input.seasons.${s}`)}</option>)}
                </select>
              </div>
              <div className="field">
                <label htmlFor="farm-soil">{t("input.soilType")}</label>
                <select id="farm-soil" value={form.soil_type} onChange={(e) => setForm((p) => ({ ...p, soil_type: e.target.value }))}>
                  {soilTypes.map((st) => <option key={st} value={st}>{t(`input.soilTypes.${st}`)}</option>)}
                </select>
              </div>
              <div className="field">
                <label htmlFor="farm-water">{t("input.waterAvailability")}</label>
                <select id="farm-water" value={form.water_availability} onChange={(e) => setForm((p) => ({ ...p, water_availability: e.target.value }))}>
                  {waterLevels.map((wl) => <option key={wl} value={wl}>{t(`input.waterLevels.${wl}`)}</option>)}
                </select>
              </div>
              <div className="field">
                <label htmlFor="farm-irr">{t("input.irrigationMethod")}</label>
                <select id="farm-irr" value={form.irrigation_method} onChange={(e) => setForm((p) => ({ ...p, irrigation_method: e.target.value }))}>
                  {irrigationMethods.map((im) => <option key={im} value={im}>{t(`input.irrigationMethods.${im}`)}</option>)}
                </select>
              </div>
              <div className="field">
                <label htmlFor="farm-area">{t("input.landArea")}</label>
                <input id="farm-area" type="number" step="0.25" min="0.25" max="500" value={form.land_area_acres} onChange={(e) => setForm((p) => ({ ...p, land_area_acres: e.target.value }))} />
              </div>
              <div className="field">
                <label htmlFor="farm-ph">{t("input.soilPh")}</label>
                <input id="farm-ph" type="number" step="0.1" min="3.5" max="9.5" value={form.ph} onChange={(e) => setForm((p) => ({ ...p, ph: e.target.value }))} />
              </div>
              <div className="field">
                <label htmlFor="farm-n">{t("input.nitrogen")}</label>
                <input id="farm-n" type="number" step="1" min="0" max="300" value={form.nitrogen} onChange={(e) => setForm((p) => ({ ...p, nitrogen: e.target.value }))} />
              </div>
              <div className="field">
                <label htmlFor="farm-p">{t("input.phosphorus")}</label>
                <input id="farm-p" type="number" step="1" min="0" max="200" value={form.phosphorus} onChange={(e) => setForm((p) => ({ ...p, phosphorus: e.target.value }))} />
              </div>
              <div className="field">
                <label htmlFor="farm-k">{t("input.potassium")}</label>
                <input id="farm-k" type="number" step="1" min="0" max="300" value={form.potassium} onChange={(e) => setForm((p) => ({ ...p, potassium: e.target.value }))} />
              </div>
            </div>
            <label style={{ display: "flex", gap: "0.5rem", alignItems: "center", fontSize: "0.88rem" }}>
              <input type="checkbox" checked={form.is_default} onChange={(e) => setForm((p) => ({ ...p, is_default: e.target.checked }))} />
              <span>{t("farms.setAsDefaultLabel")}</span>
            </label>
            <div style={{ display: "flex", gap: "0.6rem" }}>
              <button type="submit" className="btn btn-primary" disabled={saving}>{saving ? t("input.syncing") : t("farms.saveFarmBtn")}</button>
              <button type="button" className="btn btn-outline" onClick={() => setShowForm(false)}>{t("common.dismiss")}</button>
            </div>
          </form>
        </section>
      )}

      {loading ? (
        <LoadingCard lines={4} />
      ) : farms.length === 0 ? (
        <EmptyState
          icon={Tractor}
          title={t("farms.noFarmsYet")}
          description={t("farms.noFarmsDesc")}
          action={
            <button type="button" className="btn btn-primary" onClick={startCreate}>
              <Plus size={15} aria-hidden="true" />
              <span>{t("farms.addFarmBtn")}</span>
            </button>
          }
        />
      ) : (
        <div className="grid-two-even">
          {farms.map((farm) => (
            <article key={farm.id} className="card" style={{ display: "grid", gap: "0.75rem" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "0.5rem" }}>
                <div>
                  <h3 style={{ margin: 0 }}>{farm.name}</h3>
                  <div style={{ fontSize: "0.82rem", color: "var(--slate-600)" }}>
                    {[farm.locality, farm.taluka, farm.district].filter(Boolean).join(", ")} · {t(`input.seasons.${farm.season}`)}
                  </div>
                </div>
                {farm.is_default && <span className="pill-badge good"><Star size={12} aria-hidden="true" /> {t("farms.defaultBadge")}</span>}
              </div>
              <div className="tabular-nums" style={{ fontSize: "0.85rem", color: "var(--slate-700)", display: "grid", gap: "0.2rem" }}>
                <div>{t("input.soilType")}: <strong>{t(`input.soilTypes.${farm.soil_type}`)}</strong></div>
                <div>{t("input.irrigationMethod")}: <strong>{t(`input.irrigationMethods.${farm.irrigation_method}`)}</strong> · {farm.land_area_acres ? `${farm.land_area_acres} ${t("common.acres")}` : "—"}</div>
                <div>pH: <strong>{farm.ph ?? "—"}</strong> · NPK: <strong>{farm.nitrogen ?? "—"}/{farm.phosphorus ?? "—"}/{farm.potassium ?? "—"}</strong></div>
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem" }}>
                <button type="button" className="btn btn-primary" onClick={() => handleUseForAnalysis(farm)} style={{ minBlockSize: "34px", padding: "0.28rem 0.68rem", fontSize: "0.8rem" }}>
                  <span>{t("farms.analyzeBtn")}</span>
                  <ArrowRight size={13} aria-hidden="true" />
                </button>
                {!farm.is_default && (
                  <button type="button" className="btn btn-secondary" onClick={() => handleSetDefault(farm.id)} style={{ minBlockSize: "34px", padding: "0.28rem 0.68rem", fontSize: "0.8rem" }}>
                    {t("farms.makeDefaultBtn")}
                  </button>
                )}
                <button type="button" className="btn btn-outline" onClick={() => startEdit(farm)} style={{ minBlockSize: "34px", padding: "0.28rem 0.68rem", fontSize: "0.8rem" }}>
                  <Edit3 size={13} aria-hidden="true" />
                  <span>{t("farms.editBtn")}</span>
                </button>
                <button
                  type="button"
                  className="btn btn-outline"
                  aria-label={t("farms.deleteFarmLabel")}
                  onClick={() => setConfirmDeleteFarm(farm)}
                  style={{ minBlockSize: "34px", padding: "0.28rem 0.68rem", fontSize: "0.8rem", color: "var(--crimson-700)" }}
                >
                  <Trash2 size={13} aria-hidden="true" />
                </button>
              </div>
            </article>
          ))}
        </div>
      )}

      <ConfirmDialog
        open={Boolean(confirmDeleteFarm)}
        title={t("farms.confirmDeleteTitle")}
        message={confirmDeleteFarm ? `${t("farms.confirmDeleteMsg")} (${confirmDeleteFarm.name})` : ""}
        confirmLabel={t("common.delete")}
        cancelLabel={t("common.cancel")}
        onConfirm={() => confirmDeleteFarm && handleDelete(confirmDeleteFarm.id)}
        onCancel={() => setConfirmDeleteFarm(null)}
      />
    </div>
  );
}
