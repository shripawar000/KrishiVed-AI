# KRISHIVED — PostgreSQL Isolated Test Environment Setup (Phase 4.4)

## Current Status
- **Static DDL & migration compatibility:** Verified (`test_postgresql_ddl_static_compilation` passes; Alembic `0002_mobile_auth_lang_location.py` includes a dedicated PostgreSQL `ALTER TABLE` branch).
- **Live PostgreSQL integration testing:** **Not available for testing** locally (`psql`, `docker`, and `psycopg` are not installed on this Windows host).
- **Local dev database:** File-backed SQLite (`backend/krishived_local.db`) remains active and unmodified.

## Isolated Test Environment (Do Not Overwrite `backend/.env` or SQLite)

Use the opt-in `docker-compose.test.yml` profile when Docker is available:

```powershell
# Start isolated PostgreSQL 16 test instance (port 5433 to avoid conflicts)
$env:TEST_PG_PASSWORD = "replace-with-local-test-password"
docker compose -f docker-compose.test.yml --profile postgres up -d

# Install PostgreSQL driver inside venv (only when testing Postgres)
.\.venv\Scripts\python.exe -m pip install "psycopg[binary]"

# Run Alembic migrations against the SEPARATE test database (does NOT touch SQLite)
$env:KRISHIVED_DATABASE_URL = "postgresql+psycopg://krishived_test:$($env:TEST_PG_PASSWORD)@127.0.0.1:5433/krishived_test"
Set-Location backend
..\.venv\Scripts\alembic.exe upgrade head
..\.venv\Scripts\alembic.exe upgrade head  # Idempotency check

# Stop and remove test container + ephemeral volume
docker compose -f docker-compose.test.yml --profile postgres down -v
```

## Required Live Verification Checklist
- [ ] Fresh `alembic upgrade head` (`0001` → `0002`)
- [ ] Repeated `alembic upgrade head` idempotency
- [ ] Unique email & nullable unique E.164 `mobile_number` constraints
- [ ] Registration, email + mobile login, session restore, logout
- [ ] Farm CRUD + default reassignment on delete
- [ ] Saved reports snapshot persistence + `SET NULL` on farm delete
- [ ] Cross-user ownership isolation & rollback on constraint errors
