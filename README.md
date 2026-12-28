# KRISHIVED — AI-Based Agricultural Decision Support System

KRISHIVED is a bilingual/trilingual (**English, Marathi, Hindi**) agricultural decision-support web application built for farmers in Maharashtra, India. It combines soil and weather inputs, a Random Forest crop recommendation model, explainable tree-path feature contributions, FAO-56 irrigation estimates, ICAR-based fertilizer guidance, reference APMC mandi prices, government schemes, and agricultural loan workflows.

> **Important Disclosure:** KRISHIVED is a decision-support tool, **not** a guarantee of real-world yield, profit, crop success, loan approval, or scheme eligibility. Model metrics and mandi prices are based on **synthetic datasets** — see [Model Evaluation Disclosures](#12-model-evaluation-disclosures) and [Data Limitations](#13-data-limitations).

---

## 1. Project Overview

KRISHIVED provides a single dark-themed, responsive web workspace where farmers and students can:
- Generate ranked Top 5 crop recommendations from soil and climate inputs.
- Analyze any individual crop across 22 supported crop classes or compare up to 3 crops.
- Inspect weather conditions, irrigation plans, nutrient gaps, reference mandi trends, government schemes, and KCC/equipment loan guidance.
- Switch seamlessly between **English (`EN`)**, **Marathi (`MR`)**, and **Hindi (`HI`)**.
- Optionally register/sign in (email or mobile + password) to save farm profiles and crop analysis reports.

## 2. Problem Statement

Small and marginal farmers frequently make crop selection, irrigation, fertilizer, and selling decisions without unified access to localized soil, weather, market, and scheme information. Technical tools are often English-only, overly complex, or opaque about why a crop is suggested and what data limitations exist.

## 3. Project Objectives

- Provide understandable, localized (EN / MR / HI) crop decision support.
- Separate raw model output from contextual farm suitability scores honestly.
- Warn users when input values fall outside observed training data ranges (Out-of-Distribution warnings).
- Combine weather, irrigation, fertilizer, reference market, schemes, and loans in one responsive interface.
- Keep user accounts, saved farms, and saved reports optional so core tools work cleanly in Guest Mode.

## 4. Main Features

- **Top 5 Crop Recommendations** — Random Forest ranking with separate RF vote share, contextual suitability, and Recommendation Fit Score (`0.40 × RF Vote Share + 0.60 × Contextual Suitability`).
- **Out-of-Distribution (OOD) Warnings** — Flags inputs outside the observed training CSV range (e.g., extreme soil pH) without silently hiding the risk.
- **Crop-Specific Analysis (`/analysis`)** — 9-section report for any of the 22 supported crops plus 2–3 crop comparison.
- **Crop Advisory (`/advisory/:cropKey`)** — Growth timeline, approximate Saabas tree-path attribution, FAO-56 water demand & irrigation planner, ICAR NPK fertilizer schedule, APMC reference trends, condition-aware fit, and risk notes.
- **Weather (`/weather`)** — Keyless Open-Meteo integration with district selection, browser GPS + reverse geocoding fallback, and regional climatology fallback.
- **Market Prices (`/market`)** — 22-crop regional reference table with mandi filtering, quarterly trends, and 3-month quantile forecast bounds.
- **Government Schemes (`/schemes`) & Loans (`/loans`)** — Curated informational discovery with official portal links and loan checklists.
- **Authentication, My Farms & Saved Reports** — Optional email/mobile + password accounts using Argon2id hashing, HttpOnly cookie sessions, CSRF protection, and SQLite/PostgreSQL persistence. Mandatory **Taluka** and **Village** fields are enforced on farm create/update.

## 5. Technology Stack

- **Frontend:** React 19, Vite 6, React Router DOM 7, Recharts, Lucide React, custom Dark Premium CSS design system, EN/MR/HI JSON localization.
- **Backend:** Python, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy, Alembic, Pandas, NumPy, HTTPX, Argon2id (`argon2-cffi`).
- **Machine Learning:** scikit-learn (`RandomForestClassifier`, comparison baselines: Logistic Regression, Decision Tree, RBF SVM), `GradientBoostingRegressor` quantile price forecaster, additive Saabas tree-path feature attribution.
- **External APIs (Optional / Keyless):** Open-Meteo weather API, OpenStreetMap Nominatim reverse geocoding, Browser Geolocation API.

## 6. Architecture Overview

```text
React 19 + Vite 6 Frontend (EN / MR / HI)
        │  (/api proxy in dev/preview)
        ▼
FastAPI Backend (backend/app/main.py)
  ├── Routers: recommend, advisory, analysis, weather, market, schemes, loans, auth, farms, reports
  ├── Engines: recommender, advisory, hydrology (FAO-56), fertilizer (ICAR), xai_explainer
  ├── ML Artifacts: Random Forest classifier + quantile price forecaster + OOD detector
  └── Persistence (optional): SQLAlchemy + Alembic (SQLite local / PostgreSQL supported in DDL)
```

## 7. Folder Structure

```text
KrishiVed-GitHub-Public/
├── .gitignore
├── README.md
├── docker-compose.test.yml
├── backend/
│   ├── .env.example
│   ├── alembic.ini
│   ├── requirements.txt
│   ├── alembic/              # Database migrations
│   ├── app/
│   │   ├── config.py
│   │   ├── main.py
│   │   ├── schemas.py
│   │   ├── core/             # Security, cookies, rate limiting
│   │   ├── data/             # Reference datasets & JSON knowledge files
│   │   ├── data_i18n/        # Hindi / Marathi localization overlays
│   │   ├── db/               # SQLAlchemy models & session management
│   │   ├── engines/          # Recommender, advisory, hydrology, fertilizer, XAI
│   │   ├── ml/               # OOD detector & model artifacts
│   │   └── routers/          # FastAPI API routers
│   └── tests/                # Automated pytest regression suite
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── vite.config.js
│   └── src/
│       ├── components/       # Shared shell, charts, forms, banners, dialogs
│       ├── context/          # AppContext (session, language, weather, auth)
│       ├── i18n/             # en.json, mr.json, hi.json, cropNames.js
│       ├── pages/            # 12 route pages
│       └── utils/            # API helper
└── docs/                     # Architecture, verification & audit reports
```

## 8. Installation Instructions

### Prerequisites
- Python 3.11+ (verified locally with Python 3.15)
- Node.js 18+ and npm (verified locally with Node 24)

### Backend Setup
```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
source .venv/bin/activate

pip install -r backend/requirements.txt
```

### Generate Local Datasets & ML Artifacts (Required Before Running Backend)
Datasets and trained model binaries are **excluded** from this public repository. Generate the core datasets and train both models locally from the project root in this order:
```bash
python backend/app/ml/dataset_builder.py
python backend/app/ml/train_crop_model.py
python backend/app/ml/train_price_model.py
```
> **Note:** Curated JSON reference files (`schemes.json`, `loans.json`, `maharashtra_districts.json`, `mandis.json`, and `backend/app/data_i18n/*.json`) are also excluded from this public release candidate and are required locally for the Schemes, Loans, District/Weather metadata, Mandi filter, and localized overlay features.

### Frontend Setup
```bash
cd frontend
npm ci
cd ..
```

## 9. Backend and Frontend Startup Instructions

### Start Backend API (`http://127.0.0.1:8000`)
```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000 --app-dir backend
```

### Start Frontend Dev Server (`http://localhost:5173`)
```bash
npm --prefix frontend run dev
```

### Production Frontend Build
```bash
npm --prefix frontend run build
```

## 10. Environment Variable Setup

Copy `backend/.env.example` to `backend/.env` and configure only what you need:

- `KRISHIVED_WEATHER_PROVIDER` — defaults to `open-meteo` (keyless).
- `KRISHIVED_CORS_ORIGINS` — explicit JSON array of allowed origins (never `*` with credentials).
- `KRISHIVED_AUTH_ENABLED` — keep `false` for pure Guest Mode, or set `true` with a database URL and strong random secrets:
  - `KRISHIVED_DATABASE_URL` (e.g., `sqlite:///./krishived_local.db` or PostgreSQL URL)
  - `KRISHIVED_SESSION_SECRET` (random 32+ char secret)
  - `KRISHIVED_CSRF_SECRET` (random 32+ char secret)
  - `KRISHIVED_SESSION_COOKIE_SECURE` (`false` for local HTTP, `true` behind HTTPS)
- Optional keys: `KRISHIVED_OPENWEATHER_API_KEY`, `KRISHIVED_AGMARKNET_API_KEY`.

**Never commit `backend/.env` or local `.db` / `.sqlite` files.**

## 11. Testing Instructions

Run the backend regression test suite:
```bash
cd backend
pytest -v
```

Run the frontend production build check:
```bash
npm --prefix frontend run build
```

## 12. Model Evaluation Disclosures

From `backend/app/ml/artifacts/crop_model_metrics.json`:
- **Dataset:** `2,200` synthetic samples across `22` crop classes (`N, P, K, temperature, humidity, ph, rainfall`).
- **Selected Model (Random Forest):**
  - **Holdout Test Accuracy:** `87.27%`
  - **5-Fold Cross-Validation Accuracy:** `87.91%`
  - **Macro F1 Score:** `87.11%`
- **Comparison Baselines:**
  - SVM (RBF): `86.59%` holdout / `85.91%` 5-fold CV
  - Logistic Regression: `86.36%` holdout / `85.73%` 5-fold CV
  - Decision Tree: `80.68%` holdout / `79.64%` 5-fold CV
- **Price Quantile Forecaster (`price_model_metrics.json`):** `6,336` rows trained, `2,112` evaluated, `2.56%` test MAPE on synthetic APMC data (`quantiles: 0.15, 0.50, 0.85`).
- **Explainability Note:** Feature contributions use additive **Saabas tree-path decomposition** (a path-dependent approximation), not exact game-theoretic TreeSHAP.

These are **dataset evaluation metrics only**. They do **not** guarantee real-world Maharashtra or village-level agricultural accuracy.

## 13. Data Limitations

- **Synthetic APMC Market Prices:** `apmc_mandi_prices.csv` contains synthetic reference prices, **not** verified live auction rates. Always verify with your local APMC or the official e-NAM portal before making selling decisions.
- **No Guaranteed Scheme / Loan Eligibility:** Schemes and loan checklists are informational only; verify terms and deadlines directly on official government or bank portals.
- **Optional External Services Not Configured by Default:** Live AGMARKNET/e-NAM API feed, SMS OTP verification, Redis-backed distributed rate limiting, and live PostgreSQL deployment are **not** verified as production-ready in this repository.
- **Hardware GPS Accuracy:** Browser geolocation on laptops/desktops may fall back to coarse network/IP estimates; always confirm district, taluka, and village manually.

## 14. Current Project Status

- Completed locally with Dark Premium UI redesign, post-redesign QA fixes, UI content cleanup, trilingual EN/MR/HI localization, OOD warnings, and verified local SQLite authentication flow.
- Ready for repository review before public publication. Dataset and serialized artifact redistribution rights should be confirmed by the project owner prior to making the repository public.
