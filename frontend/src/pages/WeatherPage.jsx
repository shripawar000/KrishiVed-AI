import React from "react";
import {
  Cloud,
  CloudRain,
  CloudSun,
  Compass,
  Droplets,
  Gauge,
  Navigation,
  RefreshCw,
  Thermometer,
  Wind,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useApp } from "../context/AppContext";
import { pickLang } from "../i18n";
import PageHeader from "../components/PageHeader";
import { EmptyState, ErrorBanner, LoadingCard } from "../components/StatusState";
import LocationSelector from "../components/LocationSelector";

export default function WeatherPage() {
  const {
    language,
    t,
    farmerInput,
    weatherMeta,
    locationMode,
    gpsStatus,
    districts,
    loadingWeather,
    errorMsg,
    syncWeather,
    detectGpsLocation,
  } = useApp();

  const locationDisplay = pickLang(weatherMeta.locationLabel, language) || farmerInput.district;
  const forecast = weatherMeta.dailyForecast || [];

  return (
    <div className="main-container">
      <PageHeader
        icon={CloudSun}
        title={t("weather.overviewTitle")}
        subtitle={t("weather.overviewSub")}
        badges={
          <>
            <span className={`status-chip ${loadingWeather ? "guest" : weatherMeta.isLive ? "live" : "fallback"}`}>
              <span className={loadingWeather ? "fallback-dot" : weatherMeta.isLive ? "live-dot" : "fallback-dot"} aria-hidden="true" />
              {loadingWeather ? t("input.syncing") : weatherMeta.isLive ? t("weather.liveBadge") : t("weather.fallbackBadge")}
            </span>
            <span className="pill-badge tabular-nums">
              <Compass size={13} aria-hidden="true" />
              {locationDisplay} ({Number(farmerInput.latitude).toFixed(3)}°N,{" "}
              {Number(farmerInput.longitude).toFixed(3)}°E)
            </span>
          </>
        }
        actions={
          <>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={detectGpsLocation}
              disabled={loadingWeather || gpsStatus === "locating"}
            >
              <Navigation size={15} aria-hidden="true" />
              <span>{gpsStatus === "locating" ? t("weather.gpsLocating") : t("input.detectGps")}</span>
            </button>
            <button
              type="button"
              className="btn btn-ghost-light"
              onClick={() =>
                syncWeather({
                  mode: locationMode,
                  district: locationMode === "district" ? farmerInput.district : undefined,
                  lat: locationMode === "gps" ? farmerInput.latitude : undefined,
                  lon: locationMode === "gps" ? farmerInput.longitude : undefined,
                  season: farmerInput.season,
                  autoRecommend: true,
                  notify: true,
                })
              }
              disabled={loadingWeather}
            >
              <RefreshCw size={15} aria-hidden="true" />
              <span>{loadingWeather ? t("input.syncing") : t("input.fetchWeather")}</span>
            </button>
          </>
        }
      />

      {errorMsg && (
        <ErrorBanner
          title={t("common.error")}
          message={errorMsg}
          onRetry={() =>
            syncWeather({
              mode: locationMode,
              district: locationMode === "district" ? farmerInput.district : undefined,
              lat: locationMode === "gps" ? farmerInput.latitude : undefined,
              lon: locationMode === "gps" ? farmerInput.longitude : undefined,
              season: farmerInput.season,
              autoRecommend: false,
              notify: true,
            })
          }
          retryLabel={t("common.retry")}
        />
      )}

      {/* Reusable GPS & Full Hierarchy Location Selector */}
      <LocationSelector />

      {/* Current Weather Metadata */}
      <section className="card">
        <div className="fields-grid">
          <div className="field">
            <label htmlFor="weather-zone">{t("weather.zone")}</label>
            <input id="weather-zone" type="text" readOnly value={weatherMeta.zone || "Maharashtra"} style={{ background: "var(--bg-sage)" }} />
          </div>
          <div className="field">
            <label htmlFor="weather-condition">{t("input.weatherCondition")}</label>
            <input
              id="weather-condition"
              type="text"
              readOnly
              value={pickLang(weatherMeta.conditionBilingual, language) || farmerInput.weather_condition}
              style={{ background: "var(--bg-sage)", fontWeight: 600 }}
            />
          </div>
          <div className="field">
            <label htmlFor="weather-updated">{t("weather.updatedAt")} ({weatherMeta.timezone || "Asia/Kolkata"})</label>
            <input
              id="weather-updated"
              type="text"
              readOnly
              className="tabular-nums"
              value={weatherMeta.fetchedAt ? `${weatherMeta.fetchedAt} (${weatherMeta.timezone || "Asia/Kolkata"})` : "—"}
              style={{ background: "var(--bg-sage)" }}
            />
          </div>
        </div>
      </section>

      {!loadingWeather && !weatherMeta.isLive && weatherMeta.fallbackReason && (
        <div className="smart-alert warning" role="status">
          <Cloud size={19} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
          <span>
            <strong>{t("weather.fallbackBadge")}:</strong> {t("weather.fallbackNotice")} ({weatherMeta.fallbackReason})
          </span>
        </div>
      )}

      {/* Current Telemetry Metrics */}
      <section className="metrics-grid tabular-nums" aria-label="Current Weather Metrics">
        <div className="metric-box">
          <div className="metric-label" style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <Thermometer size={14} color="#39e879" aria-hidden="true" />
            <span>{t("input.temperature")}</span>
          </div>
          <div className="metric-value">{farmerInput.temperature}°C</div>
        </div>
        <div className="metric-box">
          <div className="metric-label" style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <Droplets size={14} color="#38bdf8" aria-hidden="true" />
            <span>{t("input.humidity")}</span>
          </div>
          <div className="metric-value">{farmerInput.humidity}%</div>
        </div>
        <div className="metric-box">
          <div className="metric-label" style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <CloudRain size={14} color="#38bdf8" aria-hidden="true" />
            <span>{t("input.seasonalRainfall")}</span>
          </div>
          <div className="metric-value">{farmerInput.rainfall_mm} mm</div>
        </div>
        <div className="metric-box">
          <div className="metric-label" style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <Wind size={14} color="#39e879" aria-hidden="true" />
            <span>{t("input.windSpeed")}</span>
          </div>
          <div className="metric-value">{farmerInput.wind_speed_kmh} km/h</div>
        </div>
        <div className="metric-box">
          <div className="metric-label" style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <Gauge size={14} color="#7c5124" aria-hidden="true" />
            <span>{t("input.pressure")}</span>
          </div>
          <div className="metric-value">{farmerInput.pressure_hpa} hPa</div>
        </div>
        <div className="metric-box" style={{ background: "var(--sky-50)", borderColor: "#bae6fd" }}>
          <div className="metric-label" style={{ color: "var(--sky-700)" }}>{t("input.rainWindow")}</div>
          <div className="metric-value" style={{ fontSize: "0.98rem", color: "#7dd3fc" }}>
            {pickLang(weatherMeta.rainWindowBilingual, language)}
          </div>
          <div style={{ fontSize: "0.78rem", color: "var(--sky-700)" }}>
            {t("input.rainProb5d")}: {farmerInput.rain_probability_next_5d}% · ~{farmerInput.forecast_rain_mm_5d} mm
          </div>
        </div>
      </section>

      {/* 7-Day Forecast Charts & Table */}
      <section className="card" aria-labelledby="forecast-heading">
        <div className="section-heading">
          <div>
            <h2 id="forecast-heading">
              <CloudSun size={20} color="#39e879" aria-hidden="true" />
              <span>{t("weather.forecast7dTitle")}</span>
            </h2>
            <p className="section-subtitle">{t("weather.forecast7dSub")}</p>
          </div>
        </div>

        {loadingWeather && forecast.length === 0 ? (
          <LoadingCard lines={4} />
        ) : forecast.length === 0 ? (
          <EmptyState
            icon={CloudSun}
            title={t("weather.noForecastTitle")}
            description={t("weather.noForecastDesc")}
          />
        ) : (
          <>
            <div className="input-grid-two" style={{ marginBlockEnd: "1.25rem" }}>
              <div>
                <h3 style={{ margin: "0 0 0.5rem", fontSize: "0.92rem" }}>
                  {t("weather.tempMax")} / {t("weather.tempMin")}
                </h3>
                <div style={{ width: "100%", height: 240 }}>
                  <ResponsiveContainer>
                    <LineChart data={forecast} margin={{ top: 8, right: 16, left: -6, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e4ebe5" />
                      <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#55685d" }} />
                      <YAxis tick={{ fontSize: 11, fill: "#55685d" }} unit="°" />
                      <Tooltip contentStyle={{ borderRadius: 10, border: "1px solid #dde5de", fontSize: "0.84rem" }} />
                      <Legend wrapperStyle={{ fontSize: "0.8rem" }} />
                      <Line type="monotone" dataKey="temp_max" name={t("weather.tempMax")} stroke="#fbbf24" strokeWidth={2.4} dot={{ r: 3 }} />
                      <Line type="monotone" dataKey="temp_min" name={t("weather.tempMin")} stroke="#38bdf8" strokeWidth={2.4} dot={{ r: 3 }} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div>
                <h3 style={{ margin: "0 0 0.5rem", fontSize: "0.92rem" }}>
                  {t("weather.rainProb")} & {t("weather.precipMm")}
                </h3>
                <div style={{ width: "100%", height: 240 }}>
                  <ResponsiveContainer>
                    <BarChart data={forecast} margin={{ top: 8, right: 16, left: -6, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e4ebe5" />
                      <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#55685d" }} />
                      <YAxis tick={{ fontSize: 11, fill: "#55685d" }} />
                      <Tooltip contentStyle={{ borderRadius: 10, border: "1px solid #dde5de", fontSize: "0.84rem" }} />
                      <Legend wrapperStyle={{ fontSize: "0.8rem" }} />
                      <Bar dataKey="precip_prob_pct" name={t("weather.rainProb")} fill="#38bdf8" radius={[5, 5, 0, 0]} />
                      <Bar dataKey="precip_sum_mm" name={t("weather.precipMm")} fill="#39e879" radius={[5, 5, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            <div className="table-wrapper" tabIndex={0} role="region" aria-labelledby="forecast-heading">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>{t("weather.dateCol")}</th>
                    <th>{t("input.weatherCondition")}</th>
                    <th>{t("weather.tempMax")}</th>
                    <th>{t("weather.tempMin")}</th>
                    <th>{t("weather.rainProb")}</th>
                    <th>{t("weather.precipMm")}</th>
                  </tr>
                </thead>
                <tbody className="tabular-nums">
                  {forecast.map((day) => (
                    <tr key={day.date}>
                      <th scope="row">{day.date}</th>
                      <td>{pickLang(day.weather_condition, language)}</td>
                      <td>{day.temp_max != null ? `${day.temp_max}°C` : "—"}</td>
                      <td>{day.temp_min != null ? `${day.temp_min}°C` : "—"}</td>
                      <td>{day.precip_prob_pct}%</td>
                      <td>{day.precip_sum_mm} mm</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </section>
    </div>
  );
}
