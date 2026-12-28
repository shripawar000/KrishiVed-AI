import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Eye, EyeOff, Lock, LogIn, ShieldCheck } from "lucide-react";
import { useApp } from "../context/AppContext";
import { SUPPORTED_LANGUAGES } from "../i18n";
import PageHeader from "../components/PageHeader";

function looksLikeValidIdentifier(val) {
  const s = (val || "").trim();
  if (!s) return false;
  if (s.includes("@")) return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(s);
  const digits = s.replace(/[\s\-().+]/g, "");
  return /^(91|0)?[6-9]\d{9}$/.test(digits);
}

export default function LoginPage() {
  const { language, toggleLanguage, t, authStatus, login, showToast } = useApp();
  const navigate = useNavigate();

  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    if (!looksLikeValidIdentifier(identifier)) {
      setError(t("auth.invalidIdentifier"));
      return;
    }
    if (!password) {
      setError(t("auth.passwordRequired"));
      return;
    }
    setSubmitting(true);
    try {
      await login(identifier.trim(), password);
      showToast("success", t("auth.loginSuccess"));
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
        icon={LogIn}
        title={t("auth.loginTitle")}
        subtitle={t("auth.loginSubtitle")}
      />

      {!authStatus.checked ? (
        <div className="info-callout" role="status" style={{ display: "flex", gap: "0.65rem", alignItems: "center" }}>
          <span>{t("common.loading")}</span>
        </div>
      ) : !authStatus.authEnabled ? (
        <div className="earth-callout" role="status" style={{ display: "flex", gap: "0.65rem", alignItems: "flex-start" }}>
          <Lock size={18} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
          <span>{t("auth.backendUnavailableNote")}</span>
        </div>
      ) : null}

      <section className="card" style={{ maxInlineSize: "520px", width: "100%", marginInline: "auto" }}>
        <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.35rem", marginBlockEnd: "0.85rem", flexWrap: "wrap" }} role="group" aria-label={t("nav.langLabel")}>
          {SUPPORTED_LANGUAGES.map((l) => (
            <button
              key={l.code}
              type="button"
              className={`btn ${language === l.code ? "btn-primary" : "btn-outline"}`}
              style={{ minBlockSize: "30px", padding: "0.2rem 0.6rem", fontSize: "0.78rem" }}
              onClick={() => toggleLanguage(l.code)}
            >
              {l.label}
            </button>
          ))}
        </div>

        {error && (
          <div className="smart-alert error" role="alert" style={{ marginBlockEnd: "1rem" }}>
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} noValidate style={{ display: "grid", gap: "0.95rem" }}>
          <div className="field">
            <label htmlFor="login-identifier">{t("auth.identifierLabel")}</label>
            <input
              id="login-identifier"
              type="text"
              autoComplete="username"
              required
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              disabled={!authStatus.checked || !authStatus.authEnabled || submitting}
              placeholder={t("auth.identifierPlaceholder")}
            />
          </div>

          <div className="field">
            <label htmlFor="login-password">{t("auth.passwordLabel")}</label>
            <div style={{ position: "relative" }}>
              <input
                id="login-password"
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                disabled={!authStatus.checked || !authStatus.authEnabled || submitting}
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
          </div>

          <button
            type="submit"
            className="btn btn-primary"
            disabled={!authStatus.checked || !authStatus.authEnabled || submitting}
          >
            <LogIn size={16} aria-hidden="true" />
            <span>{submitting ? t("auth.signingIn") : t("auth.signInBtn")}</span>
          </button>
        </form>

        <div className="info-callout" style={{ marginBlockStart: "1rem", display: "flex", gap: "0.5rem", alignItems: "center", fontSize: "0.82rem" }}>
          <ShieldCheck size={16} style={{ flexShrink: 0 }} aria-hidden="true" />
          <span>{t("auth.cookieSecurityNote")}</span>
        </div>

        <p style={{ marginBlock: "1rem 0", fontSize: "0.88rem", color: "var(--slate-600)", textAlign: "center" }}>
          {t("auth.noAccountPrompt")}{" "}
          <Link to="/register" style={{ color: "var(--forest-800)", fontWeight: 700 }}>
            {t("auth.createAccountLink")}
          </Link>
        </p>
      </section>
    </div>
  );
}
