import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Eye, EyeOff, Lock, UserPlus } from "lucide-react";
import { useApp } from "../context/AppContext";
import { SUPPORTED_LANGUAGES } from "../i18n";
import PageHeader from "../components/PageHeader";

function isValidIndianMobile(raw) {
  const s = (raw || "").trim();
  if (!s) return true; // optional field
  const digits = s.replace(/[\s\-().+]/g, "");
  return /^(91|0)?[6-9]\d{9}$/.test(digits);
}

export default function RegisterPage() {
  const { language, toggleLanguage, t, authStatus, register, showToast } = useApp();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [mobileNumber, setMobileNumber] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [preferredLanguage, setPreferredLanguage] = useState(language || "en");
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    if (fullName.trim().length < 2) {
      setError(t("auth.invalidName"));
      return;
    }
    if (!email.trim() || !email.includes("@")) {
      setError(t("auth.invalidEmail"));
      return;
    }
    if (!isValidIndianMobile(mobileNumber)) {
      setError(t("auth.invalidMobile"));
      return;
    }
    if (password.length < 10) {
      setError(t("auth.passwordPolicyHint"));
      return;
    }
    if (password !== confirmPassword) {
      setError(t("auth.passwordMismatch"));
      return;
    }
    if (!acceptTerms) {
      setError(t("auth.acceptTermsRequired"));
      return;
    }

    setSubmitting(true);
    try {
      await register({
        full_name: fullName.trim(),
        email: email.trim(),
        mobile_number: mobileNumber.trim() || null,
        password,
        confirm_password: confirmPassword,
        preferred_language: preferredLanguage,
        accept_terms: acceptTerms,
      });
      showToast("success", t("auth.registerSuccess"));
      navigate("/profile");
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="main-container">
      <PageHeader
        icon={UserPlus}
        title={t("auth.registerTitle")}
        subtitle={t("auth.registerSubtitle")}
      />

      {!authStatus.authEnabled && (
        <div className="earth-callout" role="status" style={{ display: "flex", gap: "0.65rem", alignItems: "flex-start" }}>
          <Lock size={18} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
          <span>{t("auth.backendUnavailableNote")}</span>
        </div>
      )}

      <section className="card" style={{ maxInlineSize: "560px", width: "100%", marginInline: "auto" }}>
        {error && (
          <div className="smart-alert error" role="alert" style={{ marginBlockEnd: "1rem" }}>
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} noValidate style={{ display: "grid", gap: "0.95rem" }}>
          <div className="field">
            <label htmlFor="reg-name">{t("auth.fullNameLabel")}</label>
            <input
              id="reg-name"
              type="text"
              autoComplete="name"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              disabled={!authStatus.authEnabled || submitting}
            />
          </div>

          <div className="field">
            <label htmlFor="reg-email">{t("auth.emailLabel")}</label>
            <input
              id="reg-email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              disabled={!authStatus.authEnabled || submitting}
              placeholder="farmer@example.com"
            />
          </div>

          <div className="field">
            <label htmlFor="reg-mobile">{t("auth.mobileLabel")}</label>
            <div style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
              <span className="pill-badge tabular-nums" style={{ flexShrink: 0, minBlockSize: "40px", display: "inline-flex", alignItems: "center" }}>
                +91
              </span>
              <input
                id="reg-mobile"
                type="tel"
                autoComplete="tel"
                value={mobileNumber}
                onChange={(e) => setMobileNumber(e.target.value)}
                disabled={!authStatus.authEnabled || submitting}
                placeholder="9876543210"
                style={{ flex: 1 }}
              />
            </div>
            <span style={{ fontSize: "0.75rem", color: "var(--slate-600)" }}>
              {t("auth.mobileHint")}
            </span>
          </div>

          <div className="field">
            <label htmlFor="reg-lang">{t("nav.langLabel")}</label>
            <select
              id="reg-lang"
              value={preferredLanguage}
              onChange={(e) => {
                setPreferredLanguage(e.target.value);
                toggleLanguage(e.target.value);
              }}
              disabled={!authStatus.authEnabled || submitting}
            >
              {SUPPORTED_LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>{l.label}</option>
              ))}
            </select>
          </div>

          <div className="field">
            <label htmlFor="reg-password">{t("auth.passwordLabel")}</label>
            <div style={{ position: "relative" }}>
              <input
                id="reg-password"
                type={showPassword ? "text" : "password"}
                autoComplete="new-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                disabled={!authStatus.authEnabled || submitting}
                style={{ width: "100%", paddingInlineEnd: "2.6rem" }}
              />
              <button
                type="button"
                aria-label={showPassword ? t("auth.hidePassword") : t("auth.showPassword")}
                onClick={() => setShowPassword((v) => !v)}
                style={{
                  position: "absolute",
                  insetInlineEnd: 8,
                  insetBlockStart: "50%",
                  transform: "translateY(-50%)",
                  background: "transparent",
                  border: "none",
                  cursor: "pointer",
                  color: "var(--slate-600)",
                  display: "grid",
                  placeItems: "center",
                }}
              >
                {showPassword ? <EyeOff size={17} aria-hidden="true" /> : <Eye size={17} aria-hidden="true" />}
              </button>
            </div>
            <span style={{ fontSize: "0.75rem", color: "var(--slate-600)" }}>
              {t("auth.passwordPolicyHint")}
            </span>
          </div>

          <div className="field">
            <label htmlFor="reg-confirm">{t("auth.confirmPasswordLabel")}</label>
            <input
              id="reg-confirm"
              type={showPassword ? "text" : "password"}
              autoComplete="new-password"
              required
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              disabled={!authStatus.authEnabled || submitting}
            />
          </div>

          <label style={{ display: "flex", gap: "0.55rem", alignItems: "flex-start", fontSize: "0.85rem", cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={acceptTerms}
              onChange={(e) => setAcceptTerms(e.target.checked)}
              disabled={!authStatus.authEnabled || submitting}
              style={{ marginTop: 3, accentColor: "#1a5136" }}
            />
            <span>{t("auth.acceptTermsLabel")}</span>
          </label>

          <button
            type="submit"
            className="btn btn-primary"
            disabled={!authStatus.authEnabled || submitting}
          >
            <UserPlus size={16} aria-hidden="true" />
            <span>{submitting ? t("auth.creatingAccount") : t("auth.registerBtn")}</span>
          </button>
        </form>

        <p style={{ marginBlock: "1rem 0", fontSize: "0.88rem", color: "var(--slate-600)", textAlign: "center" }}>
          {t("auth.haveAccountPrompt")}{" "}
          <Link to="/login" style={{ color: "var(--forest-800)", fontWeight: 700 }}>
            {t("auth.signInLink")}
          </Link>
        </p>
      </section>
    </div>
  );
}
