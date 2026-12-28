import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  CheckCircle2,
  Globe,
  KeyRound,
  Lock,
  LogIn,
  LogOut,
  Save,
  ShieldCheck,
  Trash2,
  UserCircle2,
  UserPlus,
} from "lucide-react";
import { useApp } from "../context/AppContext";
import { apiFetch, extractApiError } from "../utils/api";
import { SUPPORTED_LANGUAGES } from "../i18n";
import PageHeader from "../components/PageHeader";

export default function ProfilePage() {
  const { language, toggleLanguage, t, authStatus, user, setUser, logout, clearSessionData, showToast } = useApp();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState(user?.full_name || "");
  const [mobileNumber, setMobileNumber] = useState(user?.mobile_number || "");
  const [prefLang, setPrefLang] = useState(user?.preferred_language || language || "en");
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileErr, setProfileErr] = useState(null);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmNewPassword, setConfirmNewPassword] = useState("");
  const [changingPw, setChangingPw] = useState(false);
  const [pwErr, setPwErr] = useState(null);

  useEffect(() => {
    if (user) {
      setFullName(user.full_name || "");
      setMobileNumber(user.mobile_number || "");
      setPrefLang(user.preferred_language || language || "en");
    }
  }, [user, language]);

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    setProfileErr(null);
    if (fullName.trim().length < 2) {
      setProfileErr(t("auth.invalidName"));
      return;
    }
    setSavingProfile(true);
    try {
      const res = await apiFetch("/api/auth/me", {
        method: "PATCH",
        body: JSON.stringify({
          full_name: fullName.trim(),
          mobile_number: mobileNumber.trim(),
          preferred_language: prefLang,
        }),
      });
      if (!res.ok) throw new Error(await extractApiError(res, t("common.error")));
      const data = await res.json();
      setUser(data.user);
      setMobileNumber(data.user.mobile_number || "");
      toggleLanguage(data.user.preferred_language);
      showToast("success", t("profile.profileSavedToast"));
    } catch (err) {
      setProfileErr(err.message);
    } finally {
      setSavingProfile(false);
    }
  };

  const handleChangePassword = async (e) => {
    e.preventDefault();
    setPwErr(null);
    if (newPassword.length < 10) {
      setPwErr(t("auth.passwordPolicyHint"));
      return;
    }
    if (newPassword !== confirmNewPassword) {
      setPwErr(t("auth.passwordMismatch"));
      return;
    }
    setChangingPw(true);
    try {
      const res = await apiFetch("/api/auth/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
          confirm_new_password: confirmNewPassword,
        }),
      });
      if (!res.ok) throw new Error(await extractApiError(res, t("common.error")));
      setCurrentPassword("");
      setNewPassword("");
      setConfirmNewPassword("");
      showToast("success", t("profile.passwordChangedToast"));
    } catch (err) {
      setPwErr(err.message);
    } finally {
      setChangingPw(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    showToast("success", t("auth.logoutSuccess"));
    navigate("/");
  };

  return (
    <div className="main-container">
      <PageHeader
        icon={UserCircle2}
        title={t("profile.title")}
        subtitle={t("profile.subtitle")}
        badges={
          <span className={`pill-badge ${user ? "good" : "earth"}`}>
            {user ? user.full_name : authStatus.authEnabled ? t("profile.signedOut") : t("profile.guestModeBadge")}
          </span>
        }
        actions={
          user ? (
            <button type="button" className="btn btn-ghost-light" onClick={handleLogout}>
              <LogOut size={15} aria-hidden="true" />
              <span>{t("auth.logoutBtn")}</span>
            </button>
          ) : (
            <>
              <Link to="/login" className="btn btn-secondary">
                <LogIn size={15} aria-hidden="true" />
                <span>{t("auth.signInBtn")}</span>
              </Link>
              <Link to="/register" className="btn btn-ghost-light">
                <UserPlus size={15} aria-hidden="true" />
                <span>{t("auth.registerBtn")}</span>
              </Link>
            </>
          )
        }
      />

      {/* Authenticated User Profile & Password Change */}
      {user && (
        <div className="input-grid-two">
          <section className="card">
            <div className="section-heading">
              <div>
                <h2>{t("profile.accountInfoTitle")}</h2>
                <p className="section-subtitle">{user.email}</p>
              </div>
            </div>
            {profileErr && (
              <div className="smart-alert error" role="alert" style={{ marginBlockEnd: "0.9rem" }}>
                <span>{profileErr}</span>
              </div>
            )}
            <form onSubmit={handleSaveProfile} style={{ display: "grid", gap: "0.85rem" }}>
              <div className="field">
                <label htmlFor="prof-name">{t("auth.fullNameLabel")}</label>
                <input
                  id="prof-name"
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="prof-mobile" style={{ display: "flex", alignItems: "center", gap: "0.45rem", flexWrap: "wrap" }}>
                  <span>{t("auth.mobileLabel")}</span>
                  {user.mobile_number && (
                    <span className={`pill-badge ${user.mobile_verified ? "good" : "earth"}`} style={{ fontSize: "0.7rem" }}>
                      {user.mobile_verified ? t("auth.mobileVerifiedBadge") : t("auth.mobileUnverifiedBadge")}
                    </span>
                  )}
                </label>
                <div style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
                  <span className="pill-badge tabular-nums" style={{ flexShrink: 0, minBlockSize: "40px", display: "inline-flex", alignItems: "center" }}>
                    +91
                  </span>
                  <input
                    id="prof-mobile"
                    type="tel"
                    autoComplete="tel"
                    value={mobileNumber}
                    onChange={(e) => setMobileNumber(e.target.value)}
                    placeholder="9876543210"
                    style={{ flex: 1 }}
                  />
                </div>
                <span style={{ fontSize: "0.74rem", color: "var(--slate-600)" }}>
                  {t("profile.mobileSaveHint")} {t("auth.mobileNotVerifiedNote")}
                </span>
              </div>
              <div className="field">
                <label htmlFor="prof-lang">{t("nav.langLabel")}</label>
                <select id="prof-lang" value={prefLang} onChange={(e) => setPrefLang(e.target.value)}>
                  {SUPPORTED_LANGUAGES.map((l) => (
                    <option key={l.code} value={l.code}>{l.label}</option>
                  ))}
                </select>
              </div>
              <div className="metric-box tabular-nums" style={{ fontSize: "0.82rem", color: "var(--slate-600)" }}>
                <div><strong>{t("profile.createdAtLabel")}:</strong> {new Date(user.created_at).toLocaleString()}</div>
                <div><strong>{t("profile.updatedAtLabel")}:</strong> {new Date(user.updated_at).toLocaleString()}</div>
              </div>
              <button type="submit" className="btn btn-primary" disabled={savingProfile}>
                <Save size={15} aria-hidden="true" />
                <span>{savingProfile ? t("input.syncing") : t("profile.saveProfileBtn")}</span>
              </button>
            </form>
          </section>

          <section className="card">
            <div className="section-heading">
              <div>
                <h2>
                  <KeyRound size={18} color="#39e879" aria-hidden="true" />
                  <span>{t("profile.changePasswordTitle")}</span>
                </h2>
                <p className="section-subtitle">{t("auth.passwordPolicyHint")}</p>
              </div>
            </div>
            {pwErr && (
              <div className="smart-alert error" role="alert" style={{ marginBlockEnd: "0.9rem" }}>
                <span>{pwErr}</span>
              </div>
            )}
            <form onSubmit={handleChangePassword} style={{ display: "grid", gap: "0.85rem" }}>
              <div className="field">
                <label htmlFor="pw-curr">{t("profile.currentPasswordLabel")}</label>
                <input
                  id="pw-curr"
                  type="password"
                  autoComplete="current-password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="pw-new">{t("profile.newPasswordLabel")}</label>
                <input
                  id="pw-new"
                  type="password"
                  autoComplete="new-password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="pw-confirm">{t("auth.confirmPasswordLabel")}</label>
                <input
                  id="pw-confirm"
                  type="password"
                  autoComplete="new-password"
                  value={confirmNewPassword}
                  onChange={(e) => setConfirmNewPassword(e.target.value)}
                  required
                />
              </div>
              <button type="submit" className="btn btn-secondary" disabled={changingPw}>
                <KeyRound size={15} aria-hidden="true" />
                <span>{changingPw ? t("input.syncing") : t("profile.updatePasswordBtn")}</span>
              </button>
            </form>
          </section>
        </div>
      )}

      {/* Working Preferences */}
      <section className="card">
        <div className="section-heading">
          <div>
            <h2>
              <Globe size={19} color="#39e879" aria-hidden="true" />
              <span>{t("profile.preferencesTitle")}</span>
            </h2>
            <p className="section-subtitle">{t("profile.preferencesSub")}</p>
          </div>
        </div>

        <div className="grid-two-even">
          <div className="metric-box" style={{ display: "grid", gap: "0.65rem" }}>
            <div style={{ fontWeight: 700, color: "var(--slate-900)" }}>{t("nav.langLabel")}</div>
            <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
              {SUPPORTED_LANGUAGES.map((l) => (
                <button
                  key={l.code}
                  type="button"
                  className={`btn ${language === l.code ? "btn-primary" : "btn-outline"}`}
                  onClick={() => toggleLanguage(l.code)}
                >
                  {l.label}
                </button>
              ))}
            </div>
          </div>

          <div className="metric-box" style={{ display: "grid", gap: "0.65rem" }}>
            <div style={{ fontWeight: 700, color: "var(--slate-900)" }}>{t("profile.sessionStorageTitle")}</div>
            <p style={{ margin: 0, fontSize: "0.84rem", color: "var(--slate-600)" }}>
              {t("profile.sessionStorageDesc")}
            </p>
            <div>
              <button type="button" className="btn btn-outline" onClick={clearSessionData}>
                <Trash2 size={15} aria-hidden="true" />
                <span>{t("profile.clearSessionBtn")}</span>
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Honest Authentication Infrastructure Status */}
      <section className="card">
        <div className="section-heading">
          <div>
            <h2>
              <Lock size={19} color="#7c5124" aria-hidden="true" />
              <span>{t("profile.authStatusTitle")}</span>
            </h2>
            <p className="section-subtitle">{t("profile.authStatusSub")}</p>
          </div>
        </div>

        <div className="metrics-grid" style={{ marginBlockEnd: "1rem" }}>
          <div className="metric-box">
            <div className="metric-label">{t("profile.authBackendLabel")}</div>
            <div className="metric-value" style={{ fontSize: "1rem", color: authStatus.authEnabled ? "var(--forest-700)" : "var(--amber-700)" }}>
              {authStatus.authEnabled ? t("profile.configured") : t("profile.notConfigured")}
            </div>
          </div>
          <div className="metric-box">
            <div className="metric-label">{t("profile.databaseLabel")}</div>
            <div className="metric-value" style={{ fontSize: "1rem", color: authStatus.databaseConfigured ? "var(--forest-700)" : "var(--amber-700)" }}>
              {authStatus.databaseConfigured ? t("profile.configured") : t("profile.notConfigured")}
            </div>
          </div>
          <div className="metric-box" style={{ background: "rgba(57, 232, 121, 0.08)", borderColor: "rgba(57, 232, 121, 0.28)" }}>
            <div className="metric-label">{t("profile.currentModeLabel")}</div>
            <div className="metric-value" style={{ fontSize: "1rem", color: "var(--forest-800)", display: "flex", alignItems: "center", gap: 6 }}>
              <CheckCircle2 size={16} aria-hidden="true" />
              <span>{user ? t("auth.signedInLabel") : t("profile.guestModeBadge")}</span>
            </div>
          </div>
        </div>

        {!authStatus.authEnabled && (
          <div className="info-callout" style={{ display: "flex", gap: "0.65rem", alignItems: "flex-start" }}>
            <ShieldCheck size={18} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
            <span>{t("profile.authHonestNote")}</span>
          </div>
        )}
      </section>
    </div>
  );
}
