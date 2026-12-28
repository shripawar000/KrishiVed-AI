from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.core.security import CSRF_COOKIE_NAME, CSRF_HEADER_NAME, SESSION_COOKIE_NAME, auth_rate_limiter, hash_token, verify_password
from app.db.base import Base
from app.db.models import User, UserSession
from app.db.session import get_engine, get_session_factory, reset_engine_cache
from app.main import app


@pytest.fixture()
def auth_client(tmp_path):
    """Configures an isolated temporary SQLite database file (never in-memory) with real schema & auth enabled."""
    orig = (
        settings.auth_enabled,
        settings.database_url,
        settings.session_secret,
        settings.csrf_secret,
        settings.session_cookie_secure,
    )
    db_file = tmp_path / "test_krishived_auth.db"
    settings.auth_enabled = True
    settings.database_url = f"sqlite:///{db_file.as_posix()}"
    settings.session_secret = "test-only-session-secret-placeholder-32bytes"
    settings.csrf_secret = "test-only-csrf-secret-placeholder-32bytes"
    settings.session_cookie_secure = False
    auth_rate_limiter.reset()
    reset_engine_cache()

    engine = get_engine()
    Base.metadata.create_all(bind=engine)

    with TestClient(app) as client:
        yield client

    reset_engine_cache()
    (
        settings.auth_enabled,
        settings.database_url,
        settings.session_secret,
        settings.csrf_secret,
        settings.session_cookie_secure,
    ) = orig


def _csrf_headers(client: TestClient) -> dict[str, str]:
    token = client.cookies.get(CSRF_COOKIE_NAME, "")
    return {CSRF_HEADER_NAME: token}


def _register_user(client: TestClient, name: str, email: str, password: str = "StrongFarm!2026"):
    return client.post(
        "/api/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": password,
            "confirm_password": password,
            "preferred_language": "en",
            "accept_terms": True,
        },
    )


def test_guest_mode_when_auth_unconfigured():
    orig_enabled = settings.auth_enabled
    orig_db = settings.database_url
    try:
        settings.auth_enabled = False
        settings.database_url = ""
        with TestClient(app) as c:
            h = c.get("/api/health").json()
            assert h["auth_enabled"] is False
            assert h["database_configured"] is False
            assert h["guest_mode"] is True
            # Guest endpoints still work cleanly
            assert c.get("/api/crops").status_code == 200
            assert c.get("/api/schemes").status_code == 200
            # Auth endpoints honestly return HTTP 503 instead of faking persistence
            assert c.get("/api/auth/me").status_code == 503
            assert c.get("/api/farms").status_code == 503
            assert c.get("/api/reports").status_code == 503
    finally:
        settings.auth_enabled = orig_enabled
        settings.database_url = orig_db


def test_register_login_logout_csrf_and_password_hash(auth_client: TestClient):
    # Invalid inputs rejected
    bad_pw = _register_user(auth_client, "Asha", "asha@example.com", "weak")
    assert bad_pw.status_code == 422 or bad_pw.status_code == 400

    bad_email = _register_user(auth_client, "Asha", "not-an-email")
    assert bad_email.status_code == 400

    # Successful registration
    r = _register_user(auth_client, "Asha Patil", "asha@example.com")
    assert r.status_code == 201
    body = r.json()
    assert body["user"]["email"] == "asha@example.com"
    assert "password_hash" not in body["user"]
    assert SESSION_COOKIE_NAME in auth_client.cookies
    assert CSRF_COOKIE_NAME in auth_client.cookies

    # Verify Argon2id password hash stored in DB (never plaintext)
    db = get_session_factory()()
    try:
        u = db.query(User).filter(User.email == "asha@example.com").first()
        assert u is not None
        assert u.password_hash.startswith("$argon2id$")
        assert "StrongFarm!2026" not in u.password_hash
        assert verify_password(u.password_hash, "StrongFarm!2026") is True
    finally:
        db.close()

    # Duplicate email rejected
    dup = _register_user(auth_client, "Asha Again", "ASHA@example.com")
    assert dup.status_code == 409

    # Session restore via /api/auth/me
    me = auth_client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["full_name"] == "Asha Patil"

    # CSRF rejection on state-changing routes without/with bad header
    bad_csrf = auth_client.patch("/api/auth/me", json={"full_name": "Hacked"}, headers={CSRF_HEADER_NAME: "bad"})
    assert bad_csrf.status_code == 403

    ok_patch = auth_client.patch(
        "/api/auth/me",
        json={"full_name": "Asha Deshmukh", "preferred_language": "mr"},
        headers=_csrf_headers(auth_client),
    )
    assert ok_patch.status_code == 200
    assert ok_patch.json()["user"]["full_name"] == "Asha Deshmukh"

    # Logout invalidates session server-side
    out = auth_client.post("/api/auth/logout", headers=_csrf_headers(auth_client))
    assert out.status_code == 200
    assert auth_client.get("/api/auth/me").status_code == 401

    # Wrong password rejected with generic 401
    bad_login = auth_client.post("/api/auth/login", json={"email": "asha@example.com", "password": "WrongPassword!1"})
    assert bad_login.status_code == 401

    # Successful login
    ok_login = auth_client.post("/api/auth/login", json={"email": "asha@example.com", "password": "StrongFarm!2026"})
    assert ok_login.status_code == 200
    assert auth_client.get("/api/auth/me").status_code == 200


def test_unauthenticated_and_cross_user_isolation(auth_client: TestClient):
    # Unauthenticated protected endpoints rejected
    assert auth_client.get("/api/farms").status_code == 401
    assert auth_client.get("/api/reports").status_code == 401

    # Register User A, create a farm and a saved report
    assert _register_user(auth_client, "User A", "a@example.com").status_code == 201
    hdr_a = _csrf_headers(auth_client)
    farm_res = auth_client.post(
        "/api/farms",
        json={
            "name": "North Plot",
            "district": "Pune",
            "taluka": "Haveli",
            "locality": "Wagholi",
            "soil_type": "Medium Black",
            "water_availability": "Moderate",
            "irrigation_method": "Drip",
            "season": "Kharif",
            "land_area_acres": 3.0,
            "ph": 6.8,
        },
        headers=hdr_a,
    )
    assert farm_res.status_code == 201
    farm_id = farm_res.json()["farm"]["id"]
    assert farm_res.json()["farm"]["is_default"] is True

    rep_res = auth_client.post(
        "/api/reports",
        json={
            "farm_id": farm_id,
            "crop_key": "soybean",
            "crop_name_en": "Soybean",
            "crop_name_mr": "सोयाबीन",
            "input_snapshot": {"district": "Pune", "season": "Kharif"},
            "result_snapshot": {"crop_suitability": {"suitability_pct": 82}},
        },
        headers=hdr_a,
    )
    assert rep_res.status_code == 201
    report_id = rep_res.json()["report"]["id"]

    # Update & filter checks for User A
    assert auth_client.get("/api/reports?crop_key=soybean").status_code == 200
    assert len(auth_client.get("/api/reports?crop_key=wheat").json()["reports"]) == 0

    # Logout User A, register User B
    assert auth_client.post("/api/auth/logout", headers=hdr_a).status_code == 200
    assert _register_user(auth_client, "User B", "b@example.com").status_code == 201
    hdr_b = _csrf_headers(auth_client)

    # User B CANNOT read, modify, or delete User A's farm or report
    assert auth_client.get(f"/api/farms/{farm_id}").status_code == 404
    assert auth_client.delete(f"/api/farms/{farm_id}", headers=hdr_b).status_code == 404
    assert auth_client.get(f"/api/reports/{report_id}").status_code == 404
    assert auth_client.delete(f"/api/reports/{report_id}", headers=hdr_b).status_code == 404


def test_session_expiration(auth_client: TestClient):
    assert _register_user(auth_client, "Expire Test", "expire@example.com").status_code == 201
    raw_sess = auth_client.cookies.get(SESSION_COOKIE_NAME)
    db = get_session_factory()()
    try:
        sess = db.query(UserSession).filter(UserSession.token_hash == hash_token(raw_sess)).first()
        assert sess is not None
        sess.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()
    finally:
        db.close()

    res = auth_client.get("/api/auth/me")
    assert res.status_code == 401


def test_farm_and_report_full_lifecycle_restart_and_password_change(auth_client: TestClient):
    # Register & verify nullable optional soil fields stay None (never fabricated)
    assert _register_user(auth_client, "Ravi Shinde", "ravi@example.com").status_code == 201
    hdr = _csrf_headers(auth_client)

    f1 = auth_client.post(
        "/api/farms",
        json={
            "user_id": "forged-other-user-id",  # Must be ignored by backend
            "name": "East Field",
            "district": "Nashik",
            "taluka": "Niphad",
            "locality": "Pimpalgaon",
            "soil_type": "Red Loamy",
            "water_availability": "Moderate",
            "irrigation_method": "Drip",
            "season": "Kharif",
        },
        headers=hdr,
    )
    assert f1.status_code == 201
    f1_data = f1.json()["farm"]
    assert f1_data["is_default"] is True
    assert f1_data["ph"] is None
    assert f1_data["nitrogen"] is None
    assert f1_data["phosphorus"] is None
    assert f1_data["potassium"] is None
    assert f1_data["land_area_acres"] is None

    # Edit farm 1
    upd = auth_client.put(
        f"/api/farms/{f1_data['id']}",
        json={
            "name": "East Field Updated",
            "district": "Nashik",
            "taluka": "Niphad",
            "locality": "Ozar",
            "soil_type": "Medium Black",
            "water_availability": "High",
            "irrigation_method": "Sprinkler",
            "season": "Rabi",
            "land_area_acres": 4.5,
            "ph": 6.7,
        },
        headers=hdr,
    )
    assert upd.status_code == 200
    assert upd.json()["farm"]["name"] == "East Field Updated"
    assert upd.json()["farm"]["land_area_acres"] == 4.5

    # Create farm 2 & switch default
    f2 = auth_client.post(
        "/api/farms",
        json={
            "name": "West Plot",
            "district": "Pune",
            "taluka": "Shirur",
            "locality": "Koregaon Bhima",
            "soil_type": "Deep Black (Regur)",
            "water_availability": "Low",
            "irrigation_method": "Flood",
            "season": "Kharif",
            "is_default": False,
        },
        headers=hdr,
    )
    assert f2.status_code == 201
    f2_id = f2.json()["farm"]["id"]
    assert f2.json()["farm"]["is_default"] is False

    sw = auth_client.post(f"/api/farms/{f2_id}/default", headers=hdr)
    assert sw.status_code == 200
    assert sw.json()["farm"]["is_default"] is True

    # Delete default farm (f2) -> remaining farm (f1) becomes default
    assert auth_client.delete(f"/api/farms/{f2_id}", headers=hdr).status_code == 200
    farms_after = auth_client.get("/api/farms").json()["farms"]
    assert len(farms_after) == 1
    assert farms_after[0]["id"] == f1_data["id"]
    assert farms_after[0]["is_default"] is True

    # Save real crop analysis report snapshot
    analysis_res = auth_client.post(
        "/api/v1/analysis",
        json={
            "crop_key": "soybean",
            "district": "Nashik",
            "season": "Rabi",
            "soil_type": "Medium Black",
            "water_availability": "High",
            "irrigation_method": "Sprinkler",
            "land_area_acres": 4.5,
            "ph": 6.7,
        },
    )
    assert analysis_res.status_code == 200
    rep_res = auth_client.post(
        "/api/reports",
        json={
            "farm_id": f1_data["id"],
            "crop_key": "soybean",
            "crop_name_en": "Soybean",
            "crop_name_mr": "सोयाबीन",
            "schema_version": "v1",
            "input_snapshot": {"district": "Nashik", "season": "Rabi", "ph": 6.7},
            "result_snapshot": analysis_res.json(),
        },
        headers=hdr,
    )
    assert rep_res.status_code == 201
    rep_id = rep_res.json()["report"]["id"]

    # Date & crop filtering
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    filt = auth_client.get(f"/api/reports?crop_key=soybean&from_date={today}&to_date={today}").json()["reports"]
    assert len(filt) == 1
    assert filt[0]["schema_version"] == "v1"

    # Simulate backend restart (dispose & reopen SQLite engine)
    reset_engine_cache()
    assert auth_client.get("/api/farms").json()["farms"][0]["id"] == f1_data["id"]
    opened = auth_client.get(f"/api/reports/{rep_id}")
    assert opened.status_code == 200
    assert opened.json()["report"]["input_snapshot"]["district"] == "Nashik"

    # Password change revokes old session cookie and issues a fresh session
    old_session = auth_client.cookies.get(SESSION_COOKIE_NAME)
    cp = auth_client.post(
        "/api/auth/change-password",
        json={
            "current_password": "StrongFarm!2026",
            "new_password": "EvenStronger!2027",
            "confirm_new_password": "EvenStronger!2027",
        },
        headers=_csrf_headers(auth_client),
    )
    assert cp.status_code == 200
    new_session = auth_client.cookies.get(SESSION_COOKIE_NAME)
    assert new_session != old_session
    # Old token is revoked in DB
    db = get_session_factory()()
    try:
        old_row = db.query(UserSession).filter(UserSession.token_hash == hash_token(old_session)).first()
        assert old_row is not None and old_row.revoked_at is not None
    finally:
        db.close()

    # Delete report & verify gone
    assert auth_client.delete(f"/api/reports/{rep_id}", headers=_csrf_headers(auth_client)).status_code == 200
    assert auth_client.get(f"/api/reports/{rep_id}").status_code == 404

