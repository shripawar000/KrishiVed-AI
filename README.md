# KrishiVed-AI

**AI-powered crop recommendation and agricultural decision-support platform.**

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![JavaScript](https://img.shields.io/badge/JavaScript-ES%20Modules-F7DF1E?logo=javascript&logoColor=black)
![Vite](https://img.shields.io/badge/Vite-6-646CFF?logo=vite&logoColor=white)
![scikit-learn](https://img.shields.io/badge/ML-scikit--learn-F7931E?logo=scikitlearn&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-39E879.svg)

---

## Overview

**KrishiVed-AI** is an agricultural decision-support web application designed for farmers and agricultural learners in Maharashtra, India. It combines machine-learning crop ranking with practical supporting tools — weather outlook, irrigation planning, fertilizer calculations, reference mandi prices, government schemes, and loan guidance — in a single responsive interface supporting **English, Marathi, and Hindi**.

KrishiVed-AI focuses on transparency and honest uncertainty communication: model vote share is shown separately from contextual farm suitability, out-of-distribution (OOD) inputs are clearly flagged, and synthetic reference data is explicitly disclosed.

---

## Key Features

- **ML-Based Crop Recommendation** — Top 5 ranked crop suggestions using a Random Forest classifier (`N, P, K, temperature, humidity, pH, rainfall`) blended separately with contextual farm suitability (`Recommendation Fit Score = 0.40 × RF Vote Share + 0.60 × Contextual Suitability`).
- **Explainable AI (Saabas Tree-Path Decomposition)** — Additive per-feature attribution showing which soil/weather inputs pushed a crop's model probability up or down. *(Path-dependent approximation — not order-independent game-theoretic TreeSHAP.)*
- **Out-of-Distribution (OOD) Warnings** — Flags inputs outside the observed univariate training dataset bounds and cautions that predictions may be less reliable.
- **Crop-Specific Analysis & Comparison** — Dedicated 9-section analysis report across 22 supported crops plus 2–3 crop side-by-side comparison.
- **Crop Advisory Module** — Growth timeline, FAO-56 water demand & irrigation planner, ICAR-aligned NPK fertilizer gap calculations, and risk notes.
- **Weather Information** — Keyless Open-Meteo integration with district selection, browser geolocation + reverse-geocoding support, and regional climatology fallback.
- **Market Price Interface** — 22-crop regional reference APMC table with mandi filtering, quarterly trends, and 3-month quantile forecast bounds.
- **Government Schemes & Loans** — Informational discovery of agricultural schemes and KCC/equipment loan checklists with official portal links.
- **Optional Accounts & Farm Management** — Email or mobile + password authentication (Argon2id, HttpOnly cookie sessions, CSRF protection), saved farm profiles (with mandatory Taluka and Village validation), and saved analysis reports. All core tools remain usable in Guest Mode.
- **Trilingual Localization** — English (`EN`), Marathi (`MR`), and Hindi (`HI`) interface and dynamic advisory content.

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 19, JavaScript (ES Modules), Vite 6, React Router DOM 7, Recharts, Lucide React, custom Dark Premium CSS |
| **Backend** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy, Alembic, Pandas, NumPy, HTTPX, Argon2id (`argon2-cffi`) |
| **Machine Learning** | scikit-learn (`RandomForestClassifier`, `GradientBoostingRegressor`), additive Saabas tree-path attribution, univariate OOD detector |
| **Database** | SQLite (local development configuration); PostgreSQL DDL supported via SQLAlchemy/Alembic |
| **External Services (Optional)** | Open-Meteo weather API (keyless), OpenStreetMap Nominatim reverse geocoding, Browser Geolocation API |
| **Testing & Build** | `pytest` (backend regression suite), `vite build` (frontend production bundle) |

---

## Architecture

```mermaid
flowchart LR
    U["User (Farmer / Student)"] --> F["React 19 + Vite 6 Frontend (EN / MR / HI)"]
    F -->|"/api requests"| B["FastAPI Backend"]
    B --> R["API Routers (recommend, advisory, analysis, weather, market, auth, farms, reports)"]
    R --> REC["Crop Recommendation Engine"]
    R --> ENG["Advisory / FAO-56 Hydrology / ICAR Fertilizer Engines"]
    REC --> XAI["Explainability (Saabas) & Univariate OOD Module"]
    R --> DB["Local Persistence (SQLite; PostgreSQL DDL)"]
    R --> EXT["Optional External Services (Open-Meteo, Nominatim)"]
```

---

## Machine Learning Details

Evaluation metrics from the project's synthetic dataset (`crop_model_metrics.json`):

| Metric | Value |
| :--- | :--- |
| **Dataset Size** | 2,200 synthetic samples |
| **Crop Classes** | 22 |
| **Input Features** | 7 (`N`, `P`, `K`, `temperature`, `humidity`, `ph`, `rainfall`) |
| **Selected Model** | Random Forest Classifier |
| **Holdout Test Accuracy** | **87.27%** |
| **5-Fold Cross-Validation Accuracy** | **87.91%** |
| **Macro F1-Score** | **87.11%** |

**Comparison Baselines (same synthetic dataset):**
- SVM (RBF): `86.59%` holdout / `85.91%` 5-fold CV
- Logistic Regression: `86.36%` holdout / `85.73%` 5-fold CV
- Decision Tree: `80.68%` holdout / `79.64%` 5-fold CV

> **Important Disclosure:** These metrics are evaluated exclusively on **synthetic data**. They do **not** establish real-world Maharashtra or village-level agricultural accuracy. Predictions are informational decision-support outputs and must not replace expert agronomic advice.

---

## Trust and Data Limitations

- **Synthetic APMC Market Prices:** Mandi prices in the application are **synthetic reference data**, not verified live auction rates. Always verify prices with your local APMC or the official e-NAM portal before selling.
- **No Live e-NAM Integration:** No live e-NAM or government auction API feed is configured by default.
- **External Weather Dependency:** Live weather telemetry depends on Open-Meteo availability and network access; the app falls back to regional climatology estimates when unavailable.
- **Univariate OOD Detection:** Out-of-distribution checks use univariate observed min/max bounds from the training CSV and do not capture multivariate feature combinations.
- **Excluded Public Artifacts:** Datasets, curated reference JSONs, and trained `.joblib` model binaries are intentionally **excluded** from this public repository pending redistribution-rights confirmation.

---

## Installation and Local Setup

### Prerequisites
- **Python 3.11+** (development environment tested locally on Python 3.15.0; compatibility with other Python versions is not separately verified; see `backend/requirements.txt` for pinned versions)
- **Node.js 18+** and **npm** (verified locally with Node 24)

### 1. Backend Setup
```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
source .venv/bin/activate

pip install -r backend/requirements.txt
```

### 2. Local Data & Model Artifacts (Important)
> **Fresh Clone Notice:** A fresh clone of this public repository is **not** a complete out-of-the-box installation. Datasets, serialized `.joblib` model binaries, curated reference JSONs, and localization overlay JSONs are excluded. Modules that depend on unavailable resources will not run until those resources are supplied locally or from an authorized source.

Supply `backend/app/data/mandis.json` before running `dataset_builder.py` (the script reads it as an input), then generate the core synthetic datasets and train both models locally from the repository root:
```bash
python backend/app/ml/dataset_builder.py        # writes crop_knowledge.json, crop_recommendation.csv, apmc_mandi_prices.csv
python backend/app/ml/train_crop_model.py       # writes rf_crop_model.joblib, crop_model_metrics.json
python backend/app/ml/train_price_model.py      # writes price_quantile_forecaster.joblib, price_model_metrics.json
```

These scripts do **not** recreate:
- `schemes.json`
- `loans.json`
- `maharashtra_districts.json`
- `mandis.json`
- `backend/app/data_i18n/*.json`

These excluded resources are not downloadable from this repository and must be supplied separately from an authorized source.

### 3. Frontend Setup
```bash
cd frontend
npm ci
cd ..
```

### 4. Environment Configuration
Copy `backend/.env.example` to `backend/.env` and set only the values you need:

```env
KRISHIVED_WEATHER_PROVIDER=open-meteo
KRISHIVED_CORS_ORIGINS=["http://localhost:5173","http://127.0.0.1:5173"]
KRISHIVED_AUTH_ENABLED=false
```

To enable optional user accounts, saved farms, and saved reports, set `KRISHIVED_AUTH_ENABLED=true` along with:
- `KRISHIVED_DATABASE_URL` (e.g. `sqlite:///./krishived_local.db` or a PostgreSQL URL)
- `KRISHIVED_SESSION_SECRET` (random 32+ character string)
- `KRISHIVED_CSRF_SECRET` (random 32+ character string)
- `KRISHIVED_SESSION_COOKIE_SECURE` (`false` for local HTTP, `true` behind HTTPS)

### 5. Run Locally
```bash
# Terminal 1 — FastAPI backend (http://127.0.0.1:8000)
uvicorn app.main:app --host 127.0.0.1 --port 8000 --app-dir backend

# Terminal 2 — React + Vite frontend (http://localhost:5173)
npm --prefix frontend run dev
```

---

## Project Structure

```text
KrishiVed-AI/
├── .gitignore
├── LICENSE
├── README.md
├── docker-compose.test.yml
├── backend/
│   ├── .env.example
│   ├── alembic.ini
│   ├── requirements.txt
│   ├── alembic/              # Database migration scripts
│   ├── app/
│   │   ├── config.py
│   │   ├── main.py
│   │   ├── schemas.py
│   │   ├── core/             # Security, cookies, OTP interface, i18n helpers
│   │   ├── db/               # SQLAlchemy models & session management
│   │   ├── engines/          # Recommender, advisory, FAO-56, ICAR, weather, market
│   │   ├── ml/               # dataset_builder, train scripts, OOD & Saabas XAI
│   │   └── routers/          # FastAPI API routes
│   └── tests/                # Automated pytest regression suite
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── vite.config.js
│   └── src/
│       ├── App.jsx
│       ├── index.css         # Dark Premium design system
│       ├── components/       # Shared shell, charts, forms, banners, dialogs
│       ├── context/          # AppContext (session, language, weather, auth)
│       ├── i18n/             # en.json, mr.json, hi.json, cropNames.js
│       ├── pages/            # 12 application route pages
│       └── utils/            # API fetch helper
└── docs/                     # Architecture & technical testing guides
```

---

## Testing

```bash
# Backend regression suite (requires generated datasets, model artifacts, curated JSON resources, and backend/app/data_i18n/ localization overlays)
cd backend
pytest -v

# Frontend production build
npm --prefix frontend run build
```

Latest verified local check (from the complete local project prior to artifact exclusion):
- **Backend tests:** `57 passed, 0 failed` *(1 pre-existing `StarletteDeprecationWarning` regarding `httpx`/`httpx2`)*
- **Frontend production build:** **Passed** (`2,091` modules transformed, `0` errors, `0` warnings)

> These are results from local verification, not continuous external production monitoring.

---

## Current Project Status

- **Published Repository:** Initial public release is published at `https://github.com/shripawar000/KrishiVed-AI` (`main`).
- **README Revision:** This README update is a **local, unpublished revision** awaiting owner review.
- **Excluded Artifacts:** Datasets, serialized `.joblib` models, curated reference JSONs, and excluded localization overlays are not included in the public repository; redistribution rights remain subject to confirmation.
- **Integration Status:** Live e-NAM / AGMARKNET feeds, SMS OTP verification, Redis rate limiting, and live PostgreSQL deployment are **not** verified as production-ready in this repository.

---

## License

Licensed under the **MIT License** — Copyright © **2026 Shrinivas Pawar**.
See [LICENSE](LICENSE) for full details. The MIT license applies only to original project source code owned by the copyright holder and does not cover excluded datasets, trained model binaries, third-party dependencies, or external data sources.

---

## Disclaimer

KrishiVed-AI is an educational and decision-support project. All crop recommendations, fertilizer calculations, irrigation estimates, market references, and scheme/loan summaries are informational only and are **not** a substitute for professional agricultural, financial, or government guidance.
