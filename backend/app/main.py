from __future__ import annotations

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import is_trusted_proxy_ip, settings, validate_production_settings
from app.core.deps import is_auth_operational
from app.core.otp import get_otp_provider
from app.core.security import auth_rate_limiter
from app.db.session import is_database_configured
from app.engines.market import _get_forecaster, _get_price_df
from app.engines.recommender import get_crop_knowledge, get_rf_model
from app.routers.advisory import router as advisory_router
from app.routers.auth import router as auth_router
from app.routers.farms import router as farms_router
from app.routers.market import router as market_router
from app.routers.policies import loans_router, schemes_router
from app.routers.recommend import router as recommend_router
from app.routers.reports import router as reports_router
from app.routers.v1_analysis import router as v1_analysis_router
from app.routers.weather import router as weather_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    prod_errors = validate_production_settings(settings)
    if prod_errors:
        raise RuntimeError(
            "Invalid production configuration:\n- " + "\n- ".join(prod_errors)
        )
    # Ensure datasets & trained ML artifacts are loaded/ready on startup
    get_crop_knowledge()
    get_rf_model()
    _get_price_df()
    _get_forecaster()
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Explainable AI-based Agricultural Decision Support System (ADSS)",
    lifespan=lifespan,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(self)")
    client_host = request.client.host if request.client else None
    trusted_proxy = is_trusted_proxy_ip(client_host, settings.trusted_proxy_ips)
    forwarded_proto = (
        request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
        if trusted_proxy
        else ""
    )
    is_https = request.url.scheme == "https" or (trusted_proxy and forwarded_proto == "https")
    if settings.session_cookie_secure and is_https:
        response.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=31536000; includeSubDomains",
        )
    return response


# Never combine wildcard CORS origins with allow_credentials=True.
_safe_origins = [o.strip() for o in settings.cors_origins if o and "*" not in o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_safe_origins,
    allow_credentials=bool(_safe_origins),
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-CSRF-Token", "Accept"],
)

app.include_router(weather_router)
app.include_router(recommend_router)
app.include_router(advisory_router)
app.include_router(market_router)
app.include_router(schemes_router)
app.include_router(loans_router)
app.include_router(v1_analysis_router)
app.include_router(auth_router)
app.include_router(farms_router)
app.include_router(reports_router)


@app.get("/api/health")
def health():
    db_configured = is_database_configured()
    auth_ready = is_auth_operational()
    otp = get_otp_provider()
    return {
        "status": "ok",
        "service": settings.app_name,
        "auth_enabled": auth_ready,
        "database_configured": db_configured,
        "guest_mode": not auth_ready,
        "rate_limit_backend": auth_rate_limiter.backend_name,
        "rate_limit_multi_worker_safe": auth_rate_limiter.multi_worker_safe,
        "sms_otp_configured": otp.is_configured,
        "data_disclosure": "synthetic-ml-datasets",
    }
