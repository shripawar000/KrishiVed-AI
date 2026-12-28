from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.crop_i18n import enrich_crop_name
from app.core.deps import get_current_user, get_db, require_csrf
from app.db.models import Farm, SavedReport, User

router = APIRouter(prefix="/api/reports", tags=["Saved Reports"])


class SaveReportRequest(BaseModel):
    farm_id: Optional[str] = Field(default=None, max_length=36)
    crop_key: str = Field(..., min_length=1, max_length=64)
    crop_name_en: str = Field(..., min_length=1, max_length=120)
    crop_name_mr: str = Field(..., min_length=1, max_length=120)
    title: Optional[str] = Field(default=None, max_length=160)
    schema_version: str = Field(default="v1", max_length=16)
    input_snapshot: dict = Field(...)
    result_snapshot: dict = Field(...)


def _serialize_report(report: SavedReport, include_snapshots: bool = False) -> dict:
    suit = (report.result_snapshot or {}).get("crop_suitability", {})
    fit_score = suit.get("recommendation_fit_score", suit.get("suitability_pct"))
    payload = {
        "id": report.id,
        "farm_id": report.farm_id,
        "crop_key": report.crop_key,
        "crop_name": enrich_crop_name(report.crop_key, {"en": report.crop_name_en, "mr": report.crop_name_mr}),
        "title": report.title,
        "schema_version": report.schema_version,
        "recommendation_fit_score": fit_score,
        "suitability_pct": fit_score,  # Legacy alias of recommendation_fit_score
        "created_at": report.created_at.isoformat(),
    }
    if include_snapshots:
        payload["input_snapshot"] = report.input_snapshot
        payload["result_snapshot"] = report.result_snapshot
    return payload


def _parse_iso_date(raw: Optional[str], end_of_day: bool = False) -> Optional[datetime]:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid date format '{raw}'. Use YYYY-MM-DD.")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    if end_of_day and len(raw.strip()) == 10:
        dt = dt.replace(hour=23, minute=59, second=59, microsecond=999999)
    return dt


@router.get("")
def list_reports(
    crop_key: Optional[str] = Query(default=None, max_length=64),
    from_date: Optional[str] = Query(default=None, max_length=32),
    to_date: Optional[str] = Query(default=None, max_length=32),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(SavedReport).filter(SavedReport.user_id == user.id)
    if crop_key and crop_key.strip():
        q = q.filter(SavedReport.crop_key == crop_key.strip().lower())
    start_dt = _parse_iso_date(from_date, end_of_day=False)
    end_dt = _parse_iso_date(to_date, end_of_day=True)
    if start_dt is not None:
        q = q.filter(SavedReport.created_at >= start_dt)
    if end_dt is not None:
        q = q.filter(SavedReport.created_at <= end_dt)

    reports = q.order_by(SavedReport.created_at.desc()).all()
    return {"reports": [_serialize_report(r, include_snapshots=False) for r in reports]}


@router.post("", status_code=status.HTTP_201_CREATED)
def save_report(
    payload: SaveReportRequest,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    farm_id = None
    if payload.farm_id:
        farm = db.query(Farm.id).filter(Farm.id == payload.farm_id, Farm.user_id == user.id).first()
        if farm is None:
            raise HTTPException(status_code=404, detail="Referenced farm not found.")
        farm_id = farm[0]

    default_title = f"{payload.crop_name_en} Analysis — {datetime.now(timezone.utc).strftime('%Y-%m-%d')}"
    report = SavedReport(
        user_id=user.id,  # Ownership strictly from authenticated session
        farm_id=farm_id,
        crop_key=payload.crop_key.strip().lower(),
        crop_name_en=payload.crop_name_en.strip(),
        crop_name_mr=payload.crop_name_mr.strip(),
        title=(payload.title or default_title).strip()[:160],
        schema_version=payload.schema_version,
        input_snapshot=payload.input_snapshot,
        result_snapshot=payload.result_snapshot,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return {"report": _serialize_report(report, include_snapshots=True)}


@router.get("/{report_id}")
def get_report(report_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    report = (
        db.query(SavedReport)
        .filter(SavedReport.id == report_id, SavedReport.user_id == user.id)
        .first()
    )
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    return {"report": _serialize_report(report, include_snapshots=True)}


@router.delete("/{report_id}")
def delete_report(
    report_id: str,
    user: User = Depends(get_current_user),
    _csrf: None = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    report = (
        db.query(SavedReport)
        .filter(SavedReport.id == report_id, SavedReport.user_id == user.id)
        .first()
    )
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    db.delete(report)
    db.commit()
    return {"status": "deleted", "id": report_id}
