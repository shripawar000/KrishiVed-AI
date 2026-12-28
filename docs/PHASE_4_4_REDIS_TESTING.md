# KRISHIVED — Redis Multi-Worker Rate Limiting Test Setup (Phase 4.4)

## Current Status
- **In-memory rate limiter (`SlidingWindowRateLimiter`):** Verified (limit enforcement, window expiry, 20-thread concurrency). Single-worker only (`multi_worker_safe = False`).
- **Redis rate limiter (`RedisRateLimiter`):** Code implemented with safe fallback to memory (never silently disables rate limiting).
- **Live Redis multi-worker integration testing:** **Not available for testing** locally (`redis-cli`, `docker`, and `redis` Python package are not installed).

## Policies (`backend/app/core/security.py`)
| Policy | Max Attempts | Window |
|---|---:|---:|
| `register` | 10 | 300 s |
| `login_ip` | 20 | 300 s |
| `login_id` | 10 | 300 s |
| `password_change` | 8 | 300 s |
| `otp_request` | 3 | 600 s |
| `otp_verify` | 5 | 600 s |

## Isolated Multi-Worker Test Procedure

```powershell
# 1. Start isolated Redis 7 test instance (port 6380)
docker compose -f docker-compose.test.yml --profile redis up -d

# 2. Install redis client package
.\.venv\Scripts\python.exe -m pip install redis

# 3. Start TWO FastAPI workers sharing the same Redis URL
$env:KRISHIVED_REDIS_URL = "redis://127.0.0.1:6380/0"
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 2

# 4. Confirm GET /api/health reports:
#    "rate_limit_backend": "redis", "rate_limit_multi_worker_safe": true

# 5. Send 11 login attempts alternating connections; verify 11th returns HTTP 429 regardless of worker.
# 6. Stop Redis and verify fallback warning is logged while rate limiting remains active in memory.

# 7. Tear down
docker compose -f docker-compose.test.yml --profile redis down -v
```
