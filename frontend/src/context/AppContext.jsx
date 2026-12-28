import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { getTranslator } from "../i18n";
import { apiFetch, extractApiError } from "../utils/api";

export { extractApiError };

const AppContext = createContext(null);

const DEFAULT_FARMER_INPUT = {
  district: "Pune",
  latitude: 18.5204,
  longitude: 73.8567,
  temperature: 27.6,
  humidity: 74.0,
  rainfall_mm: 720.0,
  current_rain_mm: 0.0,
  wind_speed_kmh: 11.2,
  pressure_hpa: 1009.0,
  cloud_cover_pct: 40.0,
  weather_condition: "Partly Cloudy",
  rain_expected_window: "No significant rain expected in the next 7 days",
  rain_probability_next_5d: 20.0,
  forecast_rain_mm_5d: 0.0,
  land_area_acres: 2.0,
  soil_type: "Medium Black",
  ph: 6.8,
  nitrogen: 42,
  phosphorus: 46,
  potassium: 38,
  water_availability: "Moderate",
  water_source: "Borewell & Rainfed",
  irrigation_method: "Drip",
  season: "Kharif",
  budget_inr: 35000,
};

const STORAGE_KEY = "krishived_session_v4";

function loadInitialState() {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (raw) return JSON.parse(raw);
  } catch {
    // ignore storage errors
  }
  return null;
}

export function AppProvider({ children }) {
  const saved = loadInitialState();

  const [language, setLanguage] = useState(saved?.language || "en");
  const [locationMode, setLocationMode] = useState(saved?.locationMode || "district");
  const [gpsStatus, setGpsStatus] = useState("idle");
  const [farmerInput, setFarmerInput] = useState(
    saved?.farmerInput
      ? { ...DEFAULT_FARMER_INPUT, ...saved.farmerInput }
      : { ...DEFAULT_FARMER_INPUT, ...(saved?.farmerPrefs || {}) }
  );
  const [weatherMeta, setWeatherMeta] = useState({
    source: "open-meteo",
    isLive: false,
    fallbackReason: null,
    forecastIsEstimated: false,
    locationMode: saved?.locationMode || "district",
    locationSource: saved?.locationMode === "gps" ? "gps" : "manual",
    reverseGeocodeStatus: "ok",
    reverseGeocodeError: null,
    districtMatchMethod: "district_list",
    locationHierarchy: saved?.locationHierarchy || {},
    locationLabel: { en: farmerInput.district || "Pune", mr: "पुणे", hi: "पुणे" },
    districtMr: "पुणे",
    zone: "Western Maharashtra",
    nearestDistanceKm: 0,
    gpsAccuracyM: saved?.gpsAccuracyM ?? null,
    gpsCoarseWarning: false,
    conditionBilingual: { en: "Partly Cloudy", mr: "अंशतः ढगाळ", hi: "आंशिक रूप से बादल" },
    rainWindowBilingual: {
      en: "No significant rain expected in the next 7 days",
      mr: "पुढील ७ दिवसांत लक्षणीय पावसाची शक्यता नाही",
      hi: "अगले 7 दिनों में भारी बारिश की संभावना नहीं है",
    },
    dailyForecast: [],
    timezone: "Asia/Kolkata",
    fetchedAt: null,
  });
  const [authStatus, setAuthStatus] = useState({
    checked: false,
    authEnabled: false,
    databaseConfigured: false,
    guestMode: true,
  });
  const [user, setUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(false);
  const [savedFarms, setSavedFarms] = useState([]);
  const [districts, setDistricts] = useState([]);
  const [allCrops, setAllCrops] = useState([]);
  const [recommendation, setRecommendation] = useState(null);
  const [activeCropKey, setActiveCropKey] = useState(saved?.activeCropKey || "soybean");
  const [advisoryData, setAdvisoryData] = useState(null);
  const [irrigationOverride, setIrrigationOverride] = useState(saved?.irrigationOverride || null);
  const [loadingRec, setLoadingRec] = useState(false);
  const [loadingWeather, setLoadingWeather] = useState(false);
  const [loadingAdvisory, setLoadingAdvisory] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);
  const [toast, setToast] = useState(null);
  const [loanChecklist, setLoanChecklist] = useState(saved?.loanChecklist || {});

  const weatherSeqRef = useRef(0);
  const farmerRef = useRef(farmerInput);
  farmerRef.current = farmerInput;

  const showToast = useCallback((type, text) => {
    const id = Date.now();
    setToast({ id, type, text });
    window.setTimeout(() => {
      setToast((curr) => (curr && curr.id === id ? null : curr));
    }, 4800);
  }, []);

  const dismissToast = useCallback(() => setToast(null), []);

  useEffect(() => {
    document.documentElement.lang = ["en", "mr", "hi"].includes(language) ? language : "en";
  }, [language]);

  useEffect(() => {
    try {
      sessionStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({
          language,
          locationMode,
          farmerInput,
          locationHierarchy: weatherMeta.locationHierarchy,
          gpsAccuracyM: weatherMeta.gpsAccuracyM,
          farmerPrefs: {
            land_area_acres: farmerInput.land_area_acres,
            soil_type: farmerInput.soil_type,
            ph: farmerInput.ph,
            nitrogen: farmerInput.nitrogen,
            phosphorus: farmerInput.phosphorus,
            potassium: farmerInput.potassium,
            water_availability: farmerInput.water_availability,
            water_source: farmerInput.water_source,
            irrigation_method: farmerInput.irrigation_method,
            season: farmerInput.season,
            budget_inr: farmerInput.budget_inr,
          },
          activeCropKey,
          irrigationOverride,
          loanChecklist,
        })
      );
    } catch {
      // ignore quota errors
    }
  }, [
    language,
    locationMode,
    farmerInput,
    weatherMeta.locationHierarchy,
    weatherMeta.gpsAccuracyM,
    activeCropKey,
    irrigationOverride,
    loanChecklist,
  ]);

  const toggleLanguage = useCallback((nextLang) => {
    const order = ["en", "mr", "hi"];
    setLanguage((prev) => {
      if (nextLang && order.includes(nextLang)) return nextLang;
      return order[(order.indexOf(prev) + 1) % order.length];
    });
  }, []);

  const updateFarmerField = useCallback((field, value) => {
    setFarmerInput((prev) => ({ ...prev, [field]: value }));
    if (field === "irrigation_method") {
      // Clear stale advisory override so the newly chosen farm method takes effect
      setIrrigationOverride(null);
    }
  }, []);

  const clearSessionData = useCallback(() => {
    try {
      sessionStorage.removeItem(STORAGE_KEY);
    } catch {
      // ignore storage errors
    }
    setFarmerInput({ ...DEFAULT_FARMER_INPUT });
    setIrrigationOverride(null);
    setLoanChecklist({});
    setLocationMode("district");
    setGpsStatus("idle");
    const tr = getTranslator(language);
    showToast("success", tr("profile.sessionClearedToast"));
  }, [language, showToast]);

  const runRecommendation = useCallback(
    async (overrideInput, notify = false) => {
      setLoadingRec(true);
      setErrorMsg(null);
      const payload = overrideInput || farmerRef.current;
      try {
        const res = await fetch("/api/recommend", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        if (!res.ok) {
          throw new Error(await extractApiError(res, "Recommendation request failed"));
        }
        const data = await res.json();
        setRecommendation(data);
        if (data.top_crops?.length) {
          setActiveCropKey((prev) =>
            data.top_crops.some((c) => c.crop_key === prev) ? prev : data.top_crops[0].crop_key
          );
        }
        if (notify) {
          const tr = getTranslator(language);
          showToast("success", tr("input.recSuccessToast"));
        }
        return data;
      } catch (err) {
        setErrorMsg(err.message);
        showToast("error", err.message);
        return null;
      } finally {
        setLoadingRec(false);
      }
    },
    [language, showToast]
  );

  const fetchDistrictsWithRetry = useCallback(async (retries = 3) => {
    for (let attempt = 0; attempt < retries; attempt++) {
      try {
        const res = await fetch("/api/weather/districts");
        if (res.ok) {
          const data = await res.json();
          if (data.districts?.length) {
            setDistricts(data.districts);
            return data.districts;
          }
        }
      } catch {
        // backend may still be starting up
      }
      await new Promise((r) => setTimeout(r, 900 * (attempt + 1)));
    }
    return [];
  }, []);

  const fetchAllCrops = useCallback(async () => {
    try {
      const res = await fetch("/api/crops");
      if (!res.ok) return [];
      const data = await res.json();
      if (data.crops?.length) {
        setAllCrops(data.crops);
        return data.crops;
      }
    } catch {
      // non-fatal; advisory still accepts top5 and direct crop URLs
    }
    return [];
  }, []);

  const loadSavedFarms = useCallback(async () => {
    try {
      const res = await apiFetch("/api/farms");
      if (res.ok) {
        const d = await res.json();
        setSavedFarms(d.farms || []);
        return d.farms || [];
      }
    } catch {
      // handled cleanly by Farms page
    }
    return [];
  }, []);

  const fetchAuthSession = useCallback(async () => {
    setAuthLoading(true);
    try {
      const res = await apiFetch("/api/auth/me");
      if (res.ok) {
        const data = await res.json();
        setUser(data.user || null);
        if (data.user?.preferred_language) {
          setLanguage(data.user.preferred_language);
        }
        await loadSavedFarms();
        return data.user || null;
      }
      setUser(null);
      setSavedFarms([]);
      return null;
    } catch {
      setUser(null);
      setSavedFarms([]);
      return null;
    } finally {
      setAuthLoading(false);
    }
  }, [loadSavedFarms]);

  const fetchHealthStatus = useCallback(async () => {
    try {
      const res = await fetch("/api/health");
      if (!res.ok) return;
      const h = await res.json();
      const nextStatus = {
        checked: true,
        authEnabled: Boolean(h.auth_enabled),
        databaseConfigured: Boolean(h.database_configured),
        guestMode: h.guest_mode !== false,
      };
      setAuthStatus(nextStatus);
      // Only probe /api/auth/me when backend auth is actually enabled (zero 401/503 noise in guest mode)
      if (nextStatus.authEnabled) {
        await fetchAuthSession();
      }
    } catch {
      setAuthStatus({
        checked: true,
        authEnabled: false,
        databaseConfigured: false,
        guestMode: true,
      });
    }
  }, [fetchAuthSession]);

  const login = useCallback(
    async (identifier, password) => {
      const res = await apiFetch("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ identifier, password }),
      });
      if (!res.ok) throw new Error(await extractApiError(res, "Sign in failed"));
      const data = await res.json();
      setUser(data.user);
      if (data.user?.preferred_language) setLanguage(data.user.preferred_language);
      await loadSavedFarms();
      return data.user;
    },
    [loadSavedFarms]
  );

  const register = useCallback(
    async (payload) => {
      const res = await apiFetch("/api/auth/register", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error(await extractApiError(res, "Registration failed"));
      const data = await res.json();
      setUser(data.user);
      if (data.user?.preferred_language) setLanguage(data.user.preferred_language);
      await loadSavedFarms();
      return data.user;
    },
    [loadSavedFarms]
  );

  const logout = useCallback(async () => {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } finally {
      setUser(null);
      setSavedFarms([]);
    }
  }, []);

  const syncWeather = useCallback(
    async ({
      district,
      lat,
      lon,
      season,
      mode,
      soilOverride,
      gpsAccuracyM = null,
      autoRecommend = true,
      notify = false,
    } = {}) => {
      const seqId = ++weatherSeqRef.current;
      setLoadingWeather(true);
      setErrorMsg(null);

      const currentInput = farmerRef.current;
      const targetMode = mode || (lat != null && lon != null && !district ? "gps" : "district");
      const targetSeason = season || currentInput.season;
      const targetDistrict = district || currentInput.district;

      if (targetMode === "district" && targetDistrict) {
        setLocationMode("district");
        // Clear any prior GPS error/warning banner once user switches manually to a district
        setGpsStatus("idle");
        setFarmerInput((prev) => ({
          ...prev,
          district: targetDistrict,
          soil_type: soilOverride || prev.soil_type,
          season: targetSeason,
        }));
      }

      try {
        const params = new URLSearchParams();
        params.set("mode", targetMode);
        params.set("season", targetSeason);

        if (targetMode === "gps") {
          params.set("lat", String(lat));
          params.set("lon", String(lon));
        } else {
          params.set("district", targetDistrict);
        }

        const res = await fetch(`/api/weather/current?${params.toString()}`);
        if (!res.ok) {
          throw new Error(await extractApiError(res, "Weather fetch failed"));
        }
        const w = await res.json();

        if (seqId !== weatherSeqRef.current) return null;

        setLocationMode(w.location_mode || targetMode);
        const revStatus = w.reverse_geocode_status || (targetMode === "district" ? "ok" : "failed");
        const isCoarse = Boolean(targetMode === "gps" && gpsAccuracyM != null && gpsAccuracyM > 5000);
        if (targetMode === "gps") {
          if (revStatus === "failed" || revStatus === "mismatch") {
            setGpsStatus("needs_manual_district");
          } else if (isCoarse) {
            setGpsStatus("coarse");
          } else {
            setGpsStatus("active");
          }
        }

        const nextInput = {
          ...farmerRef.current,
          // Do NOT overwrite user's manual district if reverse geocoding failed or mismatched
          district:
            targetMode === "gps" && (revStatus === "failed" || revStatus === "mismatch")
              ? farmerRef.current.district
              : w.district,
          latitude: w.latitude,
          longitude: w.longitude,
          soil_type: soilOverride || farmerRef.current.soil_type,
          season: targetSeason,
          temperature: w.temperature,
          humidity: w.humidity,
          rainfall_mm: w.seasonal_rainfall_mm,
          current_rain_mm: w.current_rain_mm,
          wind_speed_kmh: w.wind_speed_kmh,
          pressure_hpa: w.pressure_hpa,
          cloud_cover_pct: w.cloud_cover_pct,
          weather_condition: w.weather_condition?.en || "Partly Cloudy",
          rain_expected_window: w.rain_expected_window?.en || "3–5 days",
          rain_probability_next_5d: w.rain_probability_next_5d,
          forecast_rain_mm_5d: w.forecast_rain_mm_5d,
        };

        setFarmerInput(nextInput);
        setWeatherMeta({
          source: w.source,
          isLive: Boolean(w.is_live),
          fallbackReason: w.fallback_reason || null,
          forecastIsEstimated: Boolean(w.forecast_is_estimated),
          locationMode: w.location_mode || targetMode,
          locationSource: w.location_source || (targetMode === "gps" ? "gps" : "manual"),
          reverseGeocodeStatus: revStatus,
          reverseGeocodeError: w.reverse_geocode_error || null,
          districtMatchMethod: w.district_match_method || (targetMode === "district" ? "district_list" : "unverified_nearest"),
          locationHierarchy: w.location_hierarchy || {},
          locationLabel: w.location_label || { en: w.district, mr: w.district_mr, hi: w.district_mr },
          districtMr: w.district_mr,
          zone: w.zone || "Maharashtra",
          nearestDistanceKm: w.nearest_distance_km ?? 0,
          gpsAccuracyM: targetMode === "gps" ? gpsAccuracyM : null,
          gpsCoarseWarning: isCoarse,
          conditionBilingual: w.weather_condition,
          rainWindowBilingual: w.rain_expected_window,
          dailyForecast: Array.isArray(w.daily_forecast) ? w.daily_forecast : [],
          timezone: w.timezone || "Asia/Kolkata",
          fetchedAt: w.fetched_at,
        });

        if (notify) {
          const tr = getTranslator(language);
          const distLabel = language === "en" ? w.district : w.district_mr || w.district;
          const revFailedNow = targetMode === "gps" && (revStatus === "failed" || revStatus === "mismatch");
          showToast(
            isCoarse || revFailedNow ? "warning" : w.is_live ? "success" : "warning",
            targetMode === "gps"
              ? revFailedNow
                ? tr("weather.reverseGeocodeFailed")
                : `${isCoarse ? tr("weather.gpsCoarseWarning") : tr("weather.gpsActiveMsg")} (${distLabel})`
              : `${tr("weather.districtSyncedMsg")} (${distLabel})`
          );
        }

        if (autoRecommend) {
          await runRecommendation(nextInput, false);
        }
        return w;
      } catch (err) {
        if (seqId === weatherSeqRef.current) {
          setErrorMsg(err.message);
          if (notify) showToast("error", err.message);
        }
        return null;
      } finally {
        if (seqId === weatherSeqRef.current) {
          setLoadingWeather(false);
        }
      }
    },
    [language, runRecommendation, showToast]
  );

  const confirmLocation = useCallback(
    async ({ state = "Maharashtra", district, taluka = null, locality = null, source = "manual" }) => {
      const tr = getTranslator(language);
      const w = await syncWeather({
        mode: "district",
        district,
        season: farmerRef.current.season,
        autoRecommend: true,
        notify: false,
      });
      if (!w) return null;
      const hierarchy = {
        locality: locality || null,
        town_city: null,
        taluka: taluka || null,
        district: w.district,
        state: state || "Maharashtra",
        country: "India",
      };
      const customLabel = [locality, taluka, w.district].filter(Boolean).join(", ") || w.district;
      setWeatherMeta((prev) => ({
        ...prev,
        locationSource: source,
        locationHierarchy: hierarchy,
        locationLabel: {
          en: customLabel,
          mr: [locality, taluka, w.district_mr || w.district].filter(Boolean).join(", "),
          hi: [locality, taluka, w.district_mr || w.district].filter(Boolean).join(", "),
        },
        gpsCoarseWarning: false,
      }));
      if (user && authStatus.authEnabled) {
        try {
          const res = await apiFetch("/api/auth/me", {
            method: "PATCH",
            body: JSON.stringify({
              default_state: state || "Maharashtra",
              default_district: w.district,
              default_taluka: taluka || "",
              default_locality: locality || "",
              default_lat: w.latitude,
              default_lon: w.longitude,
              default_location_source: source,
            }),
          });
          if (res.ok) {
            const d = await res.json();
            if (d.user) setUser(d.user);
          }
        } catch {
          // non-blocking profile sync
        }
      }
      showToast("success", tr("location.confirmedToast"));
      return w;
    },
    [language, syncWeather, user, authStatus.authEnabled, showToast]
  );

  const detectGpsLocation = useCallback(() => {
    const tr = getTranslator(language);
    if (!navigator.geolocation) {
      setGpsStatus("unavailable");
      showToast("error", tr("weather.gpsUnavailable"));
      return;
    }

    setGpsStatus("locating");

    const onSuccess = async (pos) => {
      const accuracyM = typeof pos.coords.accuracy === "number" ? Math.round(pos.coords.accuracy) : null;
      await syncWeather({
        mode: "gps",
        lat: pos.coords.latitude,
        lon: pos.coords.longitude,
        gpsAccuracyM: accuracyM,
        season: farmerRef.current.season,
        autoRecommend: true,
        notify: true,
      });
    };

    const handleFailure = (err) => {
      setLocationMode("district");
      if (err?.code === 1) {
        setGpsStatus("denied");
        showToast("error", tr("weather.gpsDenied"));
      } else if (err?.code === 3) {
        setGpsStatus("timeout");
        showToast("error", tr("weather.gpsTimeout"));
      } else {
        setGpsStatus("unavailable");
        showToast("error", tr("weather.gpsUnavailable"));
      }
    };

    navigator.geolocation.getCurrentPosition(
      onSuccess,
      (err) => {
        if (err?.code === 1) {
          handleFailure(err);
          return;
        }
        // Retry once with lower accuracy, but accuracy check above flags coarse network/ISP locations honestly
        navigator.geolocation.getCurrentPosition(onSuccess, handleFailure, {
          enableHighAccuracy: false,
          timeout: 10000,
          maximumAge: 0,
        });
      },
      { enableHighAccuracy: true, timeout: 8000, maximumAge: 0 }
    );
  }, [language, showToast, syncWeather]);

  const fetchAdvisory = useCallback(async (cropKey, irrMethodOverride = null) => {
    setLoadingAdvisory(true);
    setErrorMsg(null);
    try {
      const q = irrMethodOverride
        ? `?irrigation_method_override=${encodeURIComponent(irrMethodOverride)}`
        : "";
      const res = await fetch(`/api/advisory/${encodeURIComponent(cropKey)}${q}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(farmerRef.current),
      });
      if (!res.ok) {
        throw new Error(await extractApiError(res, "Advisory load failed"));
      }
      const data = await res.json();
      setActiveCropKey(cropKey);
      setAdvisoryData(data);
      return data;
    } catch (err) {
      setErrorMsg(err.message);
      return null;
    } finally {
      setLoadingAdvisory(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      await Promise.all([fetchHealthStatus(), fetchDistrictsWithRetry(3), fetchAllCrops()]);
      if (cancelled) return;
      const res = await syncWeather({
        mode: "district",
        district: farmerRef.current.district,
        season: farmerRef.current.season,
        autoRecommend: true,
        notify: false,
      });
      if (!res && !cancelled) {
        await new Promise((r) => setTimeout(r, 1500));
        if (!cancelled) {
          await syncWeather({
            mode: "district",
            district: farmerRef.current.district,
            season: farmerRef.current.season,
            autoRecommend: true,
            notify: false,
          });
        }
      }
    })();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const t = getTranslator(language);

  return (
    <AppContext.Provider
      value={{
        language,
        toggleLanguage,
        t,
        locationMode,
        setLocationMode,
        gpsStatus,
        setGpsStatus,
        farmerInput,
        setFarmerInput,
        updateFarmerField,
        weatherMeta,
        authStatus,
        user,
        setUser,
        authLoading,
        savedFarms,
        loadSavedFarms,
        fetchAuthSession,
        login,
        register,
        logout,
        districts,
        allCrops,
        recommendation,
        activeCropKey,
        advisoryData,
        irrigationOverride,
        setIrrigationOverride,
        loadingRec,
        loadingWeather,
        loadingAdvisory,
        errorMsg,
        toast,
        showToast,
        dismissToast,
        syncWeather,
        confirmLocation,
        detectGpsLocation,
        runRecommendation,
        fetchAdvisory,
        clearSessionData,
        loanChecklist,
        setLoanChecklist,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside AppProvider");
  return ctx;
}
