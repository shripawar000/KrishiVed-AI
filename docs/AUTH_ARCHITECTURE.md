# KRISHIVED — Authentication, Persistence & Database Setup Guide (Phase 3)

> **Current Infrastructure Status:** The Phase 3 authentication, profile, farm persistence, and saved-report codebase **and** Alembic migration (`0001_initial_auth_persistence`) are implemented. On this machine, **PostgreSQL is not installed** and Python packages in `backend/requirements.txt` are not yet installed, so authentication defaults to **disabled (`KRISHIVED_AUTH_ENABLED=false`) / Guest Mode**.

---

## 1. Architecture Summary

- **Database ORM:** SQLAlchemy 2.x (`backend/app/db/models.py`) supporting **PostgreSQL** (recommended for production) and **file-backed SQLite** (for local dev/testing). Never falls back to an insecure in-memory DB.
- **Migrations:** Alembic (`backend/alembic.ini`, `backend/alembic/versions/0001_initial_auth_persistence.py`). Tables are **never** auto-dropped or silently reset.
- **Password Hashing:** **Argon2id** (`argon2-cffi`).
- **Sessions:** Opaque CSPRNG tokens stored **only** as SHA-256 hashes in the `sessions` table; delivered in `HttpOnly`, `SameSite=Lax`, configurable `Secure` cookies (`kv_session`). Sliding renewal when `<3` days remain; explicit `revoked_at` invalidation on logout and password change.
- **CSRF Protection:** Server-bound opaque CSRF token hash in `sessions` paired with non-HttpOnly `kv_csrf` cookie and validated via `X-CSRF-Token` header on all authenticated `POST`/`PUT`/`PATCH`/`DELETE` routes using constant-time comparison.
- **Rate Limiting:** Thread-safe sliding-window throttle on `/api/auth/login`, `/api/auth/register`, and `/api/auth/change-password`.
- **Ownership Enforcement:** Every `/api/farms` and `/api/reports` query filters strictly by `user_id == current_user.id`. Frontend-supplied user IDs are never trusted.
- **Guest Mode Contract:** When `KRISHIVED_AUTH_ENABLED=false` (or DB/secrets missing), `/api/health` returns `auth_enabled: false, database_configured: false, guest_mode: true`. Core agronomic/weather/market/schemes/loans tools remain accessible with zero auth errors, while auth/farms/reports routes honestly return **HTTP 503**.

---

## 2. Database Schema (`0001_initial_auth_persistence`)

- **`users`:** `id` (UUID str PK), `full_name`, `email` (unique indexed, lowercased), `password_hash` (Argon2id), `preferred_language` (`en`/`mr`), `default_district`, `is_active`, `created_at`, `updated_at`.
- **`sessions`:** `id`, `user_id` (FK CASCADE), `token_hash` (unique SHA-256), `csrf_token_hash` (SHA-256), `created_at`, `last_seen_at`, `expires_at`, `revoked_at`.
- **`farms`:** `id`, `user_id` (FK CASCADE), `name`, `district`, `latitude`, `longitude`, `land_area_acres`, `soil_type`, `ph`, `nitrogen`, `phosphorus`, `potassium`, `water_availability`, `water_source`, `irrigation_method`, `season`, `is_default`, `created_at`, `updated_at`.
- **`saved_reports`:** `id`, `user_id` (FK CASCADE), `farm_id` (FK SET NULL), `crop_key`, `crop_name_en`, `crop_name_mr`, `title`, `schema_version`, `input_snapshot` (JSON), `result_snapshot` (JSON), `created_at`.

---

## 3. API Endpoints Implemented

| Method | Endpoint | Auth / CSRF | Purpose |
| :--- | :--- | :---: | :--- |
| `GET` | `/api/health` | Public | Exposes `auth_enabled`, `database_configured`, `guest_mode` |
| `POST` | `/api/auth/register` | Public | Register account (Argon2id), set cookies |
| `POST` | `/api/auth/login` | Public | Authenticate (generic 401 on failure), set cookies |
| `POST` | `/api/auth/logout` | Session + CSRF | Revoke DB session and clear cookies |
| `GET` | `/api/auth/me` | Session | Return authenticated user profile (no password hash) |
| `PATCH` | `/api/auth/me` | Session + CSRF | Update `full_name`, `preferred_language`, `default_district` |
| `POST` | `/api/auth/change-password` | Session + CSRF | Verify old password, rehash, revoke old sessions |
| `GET/POST` | `/api/farms` | Session (+ CSRF on write) | List & create owned farms |
| `GET/PUT/DELETE` | `/api/farms/{farm_id}` | Session (+ CSRF on write) | Read/edit/delete owned farm |
| `POST` | `/api/farms/{farm_id}/default` | Session + CSRF | Set default farm |
| `GET/POST` | `/api/reports` | Session (+ CSRF on write) | Filter (`crop_key`, `from_date`, `to_date`) & save snapshot |
| `GET/DELETE` | `/api/reports/{report_id}` | Session (+ CSRF on write) | Read snapshot / delete owned report |

---

## 4. Setup Instructions

### 1. Install Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend
npm.cmd install
```

### 2. Configure `backend/.env`
Copy `backend/.env.example` to `backend/.env` and generate strong secrets (never commit `.env`):
```powershell
Copy-Item backend\.env.example backend\.env
python -c "import secrets; print(secrets.token_urlsafe(32))"
```
Choose **PostgreSQL** (recommended) or a local **SQLite file**:
```env
KRISHIVED_AUTH_ENABLED=true
KRISHIVED_DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/krishived
# Or for local dev:
# KRISHIVED_DATABASE_URL=sqlite:///./krishived_local.db
KRISHIVED_SESSION_SECRET=<paste-generated-secret>
KRISHIVED_CSRF_SECRET=<paste-different-generated-secret>
KRISHIVED_SESSION_COOKIE_SECURE=false
```

### 3. Run Alembic Migrations
```powershell
cd backend
..\.venv\Scripts\python.exe -m alembic upgrade head
```

### 4. Start Backend & Frontend
```powershell
# Terminal 1
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# Terminal 2
cd frontend
npm.cmd run dev
```

### 5. Run Full Tests
```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -v
```
