from __future__ import annotations

from datetime import datetime, timezone
from typing import Generator

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import (
    CSRF_HEADER_NAME,
    SESSION_COOKIE_NAME,
    hash_token,
    is_expired,
    new_session_expiry,
    should_renew_session,
    verify_token_hash,
)
from app.db.models import User, UserSession
from app.db.session import get_session_factory, is_database_configured


def is_auth_operational() -> bool:
    return bool(
        settings.auth_enabled
        and is_database_configured()
        and settings.session_secret.strip()
        and settings.csrf_secret.strip()
    )


def require_auth_ready() -> None:
    if not is_auth_operational():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Authentication and persistent storage are not configured. "
                "Set KRISHIVED_AUTH_ENABLED=true, KRISHIVED_DATABASE_URL, "
                "KRISHIVED_SESSION_SECRET, and KRISHIVED_CSRF_SECRET, then run Alembic migrations."
            ),
        )


def get_db() -> Generator[Session, None, None]:
    require_auth_ready()
    factory = get_session_factory()
    db = factory()
    try:
        yield db
    finally:
        db.close()


def get_current_session(
    request: Request,
    db: Session = Depends(get_db),
) -> UserSession:
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    token_digest = hash_token(raw_token)
    sess = db.query(UserSession).filter(UserSession.token_hash == token_digest).first()
    if sess is None or sess.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is invalid or has been revoked.",
        )

    if is_expired(sess.expires_at):
        sess.revoked_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has expired. Please sign in again.",
        )

    sess.last_seen_at = datetime.now(timezone.utc)
    if should_renew_session(sess.expires_at):
        sess.expires_at = new_session_expiry()
    db.commit()
    return sess


def get_current_user(
    sess: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> User:
    user = db.query(User).filter(User.id == sess.user_id, User.is_active.is_(True)).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or no longer exists.",
        )
    return user


def require_csrf(
    request: Request,
    sess: UserSession = Depends(get_current_session),
) -> None:
    provided = request.headers.get(CSRF_HEADER_NAME, "")
    if not provided or not verify_token_hash(provided, sess.csrf_token_hash):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token.",
        )
