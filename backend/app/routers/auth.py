from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.core.deps import get_current_session, get_current_user, get_db, require_csrf
from app.core.security import (
    CSRF_COOKIE_NAME,
    RATE_LIMIT_POLICIES,
    SESSION_COOKIE_NAME,
    SESSION_TTL_DAYS,
    auth_rate_limiter,
    detect_identifier_type,
    generate_opaque_token,
    hash_password,
    hash_token,
    is_valid_email,
    needs_rehash,
    new_session_expiry,
    normalize_email,
    normalize_indian_mobile,
    validate_password_strength,
    verify_password,
)
from app.db.models import User, UserSession

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=255)
    mobile_number: Optional[str] = Field(default=None, max_length=24)
    password: str = Field(..., min_length=10, max_length=128)
    confirm_password: str = Field(..., min_length=10, max_length=128)
    preferred_language: Literal["en", "mr", "hi"] = Field(default="en")
    accept_terms: bool = Field(...)


class LoginRequest(BaseModel):
    identifier: Optional[str] = Field(default=None, max_length=255)
    email: Optional[str] = Field(default=None, max_length=255)  # Backward-compatible alias
    password: str = Field(..., min_length=1, max_length=128)


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    mobile_number: Optional[str] = Field(default=None, max_length=24)
    preferred_language: Optional[Literal["en", "mr", "hi"]] = Field(default=None)
    default_state: Optional[str] = Field(default=None, max_length=80)
    default_district: Optional[str] = Field(default=None, max_length=80)
    default_taluka: Optional[str] = Field(default=None, max_length=80)
    default_locality: Optional[str] = Field(default=None, max_length=120)
    default_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    default_lon: Optional[float] = Field(default=None, ge=-180, le=180)
    default_location_source: Optional[Literal["gps", "manual"]] = Field(default=None)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=10, max_length=128)
    confirm_new_password: str = Field(..., min_length=10, max_length=128)


def _serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "mobile_number": user.mobile_number,
        "mobile_verified": bool(user.mobile_verified),
        "preferred_language": user.preferred_language,
        "default_state": user.default_state,
        "default_district": user.default_district,
        "default_taluka": user.default_taluka,
        "default_locality": user.default_locality,
        "default_lat": user.default_lat,
        "default_lon": user.default_lon,
        "default_location_source": user.default_location_source,
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat(),
        "updated_at": user.updated_at.isoformat(),
    }


def _issue_session_cookies(db: Session, response: Response, user: User) -> str:
    raw_session = generate_opaque_token()
    raw_csrf = generate_opaque_token()
    sess = UserSession(
        user_id=user.id,
        token_hash=hash_token(raw_session),
        csrf_token_hash=hash_token(raw_csrf),
        expires_at=new_session_expiry(),
    )
    db.add(sess)
    db.commit()

    max_age = SESSION_TTL_DAYS * 24 * 60 * 60
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_session,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=raw_csrf,
        httponly=False,
        secure=settings.session_cookie_secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    return raw_csrf


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE_NAME, path="/", samesite="lax")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/", samesite="lax")


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = _client_ip(request)
    reg_pol = RATE_LIMIT_POLICIES["register"]
    if not auth_rate_limiter.check_and_record(f"reg:{ip}", **reg_pol):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many registration attempts. Please try again shortly.",
        )

    if not payload.accept_terms:
        raise HTTPException(status_code=400, detail="You must accept the terms to create an account.")

    email = normalize_email(payload.email)
    if not is_valid_email(email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")

    mobile_number: Optional[str] = None
    if payload.mobile_number and payload.mobile_number.strip():
        mobile_number = normalize_indian_mobile(payload.mobile_number)
        if not mobile_number:
            raise HTTPException(
                status_code=400,
                detail="Please enter a valid 10-digit Indian mobile number (e.g. 9876543210 or +919876543210).",
            )

    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Password and confirm password do not match.")

    pw_err = validate_password_strength(payload.password)
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)

    existing = db.query(User.id).filter(User.email == email).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    if mobile_number is not None:
        existing_mobile = db.query(User.id).filter(User.mobile_number == mobile_number).first()
        if existing_mobile is not None:
            raise HTTPException(status_code=409, detail="An account with this mobile number already exists.")

    user = User(
        full_name=payload.full_name.strip(),
        email=email,
        mobile_number=mobile_number,
        mobile_verified=False,  # Explicit: OTP verification is not configured in Phase 4.1
        password_hash=hash_password(payload.password),
        preferred_language=payload.preferred_language,
        is_active=True,
    )
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="An account with this email or mobile number already exists.",
        )

    _issue_session_cookies(db, response, user)
    return {"user": _serialize_user(user)}


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    raw_identifier = (payload.identifier if payload.identifier is not None else payload.email) or ""
    id_type, normalized = detect_identifier_type(raw_identifier)
    ip = _client_ip(request)
    ip_ok = auth_rate_limiter.check_and_record(f"login-ip:{ip}", **RATE_LIMIT_POLICIES["login_ip"])
    id_key = hash_token(normalized or raw_identifier.strip().lower())[:16]
    em_ok = auth_rate_limiter.check_and_record(f"login-id:{id_key}", **RATE_LIMIT_POLICIES["login_id"])
    if not (ip_ok and em_ok):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many sign-in attempts. Please wait a few minutes and try again.",
        )

    if id_type == "email" and normalized:
        user = db.query(User).filter(User.email == normalized).first()
    elif id_type == "mobile" and normalized:
        user = db.query(User).filter(User.mobile_number == normalized).first()
    else:
        user = None

    if user is None or not user.is_active or not verify_password(user.password_hash, payload.password):
        # Generic message prevents email/mobile enumeration
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email/mobile number or password.",
        )

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)
        db.commit()

    _issue_session_cookies(db, response, user)
    return {"user": _serialize_user(user)}


@router.post("/logout")
def logout(
    response: Response,
    sess: UserSession = Depends(get_current_session),
    _csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    sess.revoked_at = datetime.now(timezone.utc)
    db.commit()
    _clear_auth_cookies(response)
    return {"status": "signed_out"}


@router.get("/me")
def get_me(user: User = Depends(get_current_user)):
    return {"user": _serialize_user(user)}


@router.patch("/me")
def update_me(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.preferred_language is not None:
        user.preferred_language = payload.preferred_language
    if payload.mobile_number is not None:
        raw_mob = payload.mobile_number.strip()
        if raw_mob == "":
            user.mobile_number = None
            user.mobile_verified = False
        else:
            norm_mob = normalize_indian_mobile(raw_mob)
            if not norm_mob:
                raise HTTPException(
                    status_code=400,
                    detail="Please enter a valid 10-digit Indian mobile number (e.g. 9876543210 or +919876543210).",
                )
            if norm_mob != user.mobile_number:
                taken = (
                    db.query(User.id)
                    .filter(User.mobile_number == norm_mob, User.id != user.id)
                    .first()
                )
                if taken is not None:
                    raise HTTPException(status_code=409, detail="This mobile number is already registered to another account.")
                user.mobile_number = norm_mob
                user.mobile_verified = False  # Always unverified until real OTP provider is configured
    if payload.default_state is not None:
        user.default_state = payload.default_state.strip() or None
    if payload.default_district is not None:
        user.default_district = payload.default_district.strip() or None
    if payload.default_taluka is not None:
        user.default_taluka = payload.default_taluka.strip() or None
    if payload.default_locality is not None:
        user.default_locality = payload.default_locality.strip() or None
    if payload.default_lat is not None:
        user.default_lat = payload.default_lat
    if payload.default_lon is not None:
        user.default_lon = payload.default_lon
    if payload.default_location_source is not None:
        user.default_location_source = payload.default_location_source
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This mobile number is already registered to another account.")
    return {"user": _serialize_user(user)}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    user: User = Depends(get_current_user),
    sess: UserSession = Depends(get_current_session),
    _csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    if not auth_rate_limiter.check_and_record(f"pw:{user.id}", **RATE_LIMIT_POLICIES["password_change"]):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many password change attempts. Please try again later.",
        )

    if not verify_password(user.password_hash, payload.current_password):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")

    if payload.new_password != payload.confirm_new_password:
        raise HTTPException(status_code=400, detail="New passwords do not match.")

    pw_err = validate_password_strength(payload.new_password)
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)

    user.password_hash = hash_password(payload.new_password)
    # Revoke all existing sessions for safety, then issue a fresh session
    now = datetime.now(timezone.utc)
    db.query(UserSession).filter(
        UserSession.user_id == user.id,
        UserSession.revoked_at.is_(None),
    ).update({"revoked_at": now})
    db.commit()

    _issue_session_cookies(db, response, user)
    return {"status": "password_updated"}
