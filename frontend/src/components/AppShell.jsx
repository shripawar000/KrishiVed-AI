import React, { useEffect, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import {
  Banknote,
  BookOpenCheck,
  CloudSun,
  FileText,
  Landmark,
  LayoutDashboard,
  MapPin,
  Menu,
  Navigation,
  Sprout,
  Store,
  Tractor,
  UserCircle2,
  X,
} from "lucide-react";
import { useApp } from "../context/AppContext";
import { pickLang, SUPPORTED_LANGUAGES } from "../i18n";
import Toast from "./Toast";

export default function AppShell({ children }) {
  const {
    language,
    toggleLanguage,
    t,
    activeCropKey,
    farmerInput,
    weatherMeta,
    locationMode,
    authStatus,
    user,
  } = useApp();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    setDrawerOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!drawerOpen) return undefined;
    const onKeyDown = (e) => {
      if (e.key === "Escape") setDrawerOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [drawerOpen]);

  const locationDisplay = pickLang(weatherMeta.locationLabel, language) || farmerInput.district;

  const navGroups = [
    {
      label: t("nav.groups.core"),
      items: [
        { to: "/", label: t("nav.dashboard"), icon: LayoutDashboard, end: true },
        {
          to: "/analysis",
          label: t("nav.cropAnalysis"),
          icon: BookOpenCheck,
        },
        { to: "/weather", label: t("nav.weather"), icon: CloudSun },
        { to: "/market", label: t("nav.market"), icon: Store },
      ],
    },
    {
      label: t("nav.groups.policy"),
      items: [
        { to: "/schemes", label: t("nav.schemes"), icon: Landmark },
        { to: "/loans", label: t("nav.loans"), icon: Banknote },
      ],
    },
    {
      label: t("nav.groups.account"),
      items: [
        { to: "/farms", label: t("nav.farms"), icon: Tractor, tag: user || !authStatus.checked || authStatus.authEnabled ? null : t("nav.phase3Tag") },
        { to: "/reports", label: t("nav.reports"), icon: FileText, tag: user || !authStatus.checked || authStatus.authEnabled ? null : t("nav.phase3Tag") },
        { to: "/profile", label: t("nav.profile"), icon: UserCircle2 },
      ],
    },
  ];

  const activeItem = navGroups
    .flatMap((g) => g.items)
    .find((item) =>
      item.end
        ? location.pathname === item.to
        : location.pathname.startsWith(item.to.split("/").slice(0, 2).join("/"))
    );

  const pageTitle =
    activeItem?.label ||
    (location.pathname.startsWith("/advisory")
      ? t("nav.advisory")
      : location.pathname === "/login"
        ? t("auth.loginTitle")
        : location.pathname === "/register"
          ? t("auth.registerTitle")
          : t("brand.title"));

  return (
    <div className="app-layout">
      <div
        className={`sidebar-backdrop ${drawerOpen ? "open" : ""}`}
        aria-hidden="true"
        onClick={() => setDrawerOpen(false)}
      />

      <aside className={`sidebar ${drawerOpen ? "open" : ""}`} aria-label="Primary Navigation">
        <div className="sidebar-brand-row">
          <Link to="/" className="brand-link" onClick={() => setDrawerOpen(false)}>
            <span className="brand-mark" aria-hidden="true">
              <Sprout size={21} strokeWidth={2.4} />
            </span>
            <span className="brand-text">
              <span className="brand-title">{t("brand.title")}</span>
              <span className="brand-sub">{t("brand.subtitle")}</span>
            </span>
          </Link>
          <button
            type="button"
            className="sidebar-close-btn"
            aria-label={t("nav.closeMenu")}
            onClick={() => setDrawerOpen(false)}
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        <nav className="sidebar-nav">
          {navGroups.map((group) => (
            <div key={group.label} className="nav-group">
              <div className="nav-group-label">{group.label}</div>
              <ul className="nav-list">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  return (
                    <li key={item.to}>
                      <NavLink
                        to={item.to}
                        end={item.end}
                        className="sidebar-link"
                        onClick={() => setDrawerOpen(false)}
                      >
                        <Icon size={17} aria-hidden="true" />
                        <span className="sidebar-link-label">{item.label}</span>
                        {item.tag && <span className="sidebar-phase-tag">{item.tag}</span>}
                      </NavLink>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="sidebar-status-box">
            <div className="sidebar-status-title">
              <span className={weatherMeta.isLive ? "live-dot" : "fallback-dot"} aria-hidden="true" />
              <span>{weatherMeta.isLive ? t("weather.liveBadge") : t("weather.fallbackBadge")}</span>
            </div>
            <div className="sidebar-status-main tabular-nums">
              {locationDisplay} · {farmerInput.temperature}°C
            </div>
            <div className="sidebar-status-meta tabular-nums">
              {locationMode === "gps" ? t("weather.gpsMode") : t("weather.districtMode")} ·{" "}
              {farmerInput.land_area_acres} {t("common.acres")}
            </div>
          </div>

          <div className="lang-toggle-group" role="group" aria-label={t("nav.langLabel")} style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)" }}>
            {SUPPORTED_LANGUAGES.map((langOpt) => (
              <button
                key={langOpt.code}
                type="button"
                className="lang-btn"
                aria-pressed={language === langOpt.code}
                onClick={() => toggleLanguage(langOpt.code)}
                style={{ fontSize: "0.78rem", padding: "0.35rem 0.25rem", whiteSpace: "nowrap" }}
              >
                {langOpt.shortLabel}
              </button>
            ))}
          </div>
        </div>
      </aside>

      <div className="content-column">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="mobile-menu-btn"
              onClick={() => setDrawerOpen(true)}
              aria-label={t("nav.openMenu")}
              aria-expanded={drawerOpen}
            >
              <Menu size={20} aria-hidden="true" />
            </button>
            <span className="topbar-title">{pageTitle}</span>
          </div>

          <div className="topbar-right">
            <Link to="/weather" className={`status-chip ${weatherMeta.isLive ? "live" : "fallback"}`} style={{ textDecoration: "none" }}>
              <span className={weatherMeta.isLive ? "live-dot" : "fallback-dot"} aria-hidden="true" />
              {locationMode === "gps" ? (
                <Navigation size={12} aria-hidden="true" />
              ) : (
                <MapPin size={12} aria-hidden="true" />
              )}
              <span className="tabular-nums">
                {locationDisplay} · {farmerInput.temperature}°C
              </span>
            </Link>

            <Link to={user ? "/profile" : authStatus.authEnabled ? "/login" : "/profile"} className="status-chip guest" style={{ textDecoration: "none" }}>
              <UserCircle2 size={13} aria-hidden="true" />
              <span>{user ? user.full_name : authStatus.authEnabled ? t("auth.signInBtn") : t("profile.guestModeBadge")}</span>
            </Link>
          </div>
        </header>

        <main>{children}</main>
      </div>

      <Toast />
    </div>
  );
}
