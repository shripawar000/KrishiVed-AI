# KRISHIVED — API Scoring Fields & Backward Compatibility (Phase 4.4)

## 1. Canonical Metrics

All recommendation and analysis endpoints expose three **distinct, non-interchangeable** metrics:

| Field | Type | Range / Unit | Canonical? | Meaning |
|---|---|---:|---|---|
| `recommendation_fit_score` | `float` | `0–100` index | **YES (preferred)** | Linear weighted ranking index: `0.40 × ml_probability_pct + 0.60 × context_score_pct`. **NOT** a probability and **NOT** a guarantee of crop success, yield, or profitability. |
| `ml_probability_pct` | `float \| null` | `0–100%` | **YES** | Raw `RandomForestClassifier.predict_proba` × 100 (model vote share across forest trees on synthetic 2,200-sample data). **NOT** a calibrated real-world probability of crop success. `null` when any of the 7 ML features is missing. |
| `contextual_suitability_pct` | `float` | `0–100%` | **YES (explicit)** | Deterministic rule-based farm-context score (season `30%`, water `22%`, agronomic feature bands `22%`, soil type `18%`, budget `8%`). Equivalent to `context_score_pct`. |
| `context_score_pct` | `float` | `0–100%` | YES (existing) | Identical to `contextual_suitability_pct`. Preserved for existing callers. |
| `suitability_pct` | `float` | `0–100` index | **NO (deprecated alias)** | **LEGACY ALIAS** of `recommendation_fit_score`. Retained for backward compatibility only. Must **never** be interpreted as contextual suitability alone or as a calibrated probability percentage. |

## 2. Endpoints Audited

- `POST /api/recommend` (`CropRankCard`): returns `recommendation_fit_score`, deprecated `suitability_pct`, `ml_probability_pct`, `context_score_pct`, `contextual_suitability_pct`. OpenAPI schema marks `suitability_pct` as `deprecated: true`.
- `POST /api/advisory/{crop_key}` (`suitability_analysis`): returns `recommendation_fit_score`, legacy `suitability_pct`, `ml_probability_pct`, `context_score_pct`, `contextual_suitability_pct`.
- `POST /api/v1/analysis` (`crop_suitability`): returns `recommendation_fit_score`, legacy `suitability_pct`, `ml_probability_pct`, `context_score_pct`, `contextual_suitability_pct`.
- `GET /api/reports` & `GET /api/reports/{id}`: returns `recommendation_fit_score` alongside legacy `suitability_pct` (works seamlessly on older saved snapshots).

## 3. UI Display Standard

- Recommendation Fit Score: **`X / 100`** (never `%`)
- RF Model Output (Vote Share): **`Y%`**
- Contextual Suitability: **`Z%`**

## 4. Deprecation Plan

No existing field has been removed. New consumers must read `recommendation_fit_score`, `ml_probability_pct`, and `contextual_suitability_pct` (`context_score_pct`). Removal of `suitability_pct` is deferred until a versioned `/api/v2` contract is explicitly approved.
