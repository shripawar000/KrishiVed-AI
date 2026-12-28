"""
Separate multilingual localization overlays (EN / MR / HI).
Keeps protected backend/app/data/ datasets (crop_knowledge.json, schemes.json,
maharashtra_districts.json) completely unmodified.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

_DATA_I18N_DIR = Path(__file__).resolve().parent.parent / "data_i18n"
_CROP_NAMES_PATH = _DATA_I18N_DIR / "crop_names.json"
_OVERLAYS_HI_PATH = _DATA_I18N_DIR / "overlays_hi.json"
_LOANS_HI_PATH = _DATA_I18N_DIR / "loans.json"
_SCHEMES_HI_PATH = _DATA_I18N_DIR / "schemes.json"
_CROP_KB_HI_PATH = _DATA_I18N_DIR / "crop_knowledge.json"

_CACHE: dict[str, dict[str, str]] | None = None
_OVERLAYS_CACHE: dict | None = None
_LOANS_HI_CACHE: dict | None = None
_SCHEMES_HI_CACHE: dict | None = None
_CROP_KB_HI_CACHE: dict | None = None


def _load_json_cached(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_crop_names_map() -> dict[str, dict[str, str]]:
    global _CACHE
    if _CACHE is None:
        _CACHE = _load_json_cached(_CROP_NAMES_PATH)
    return _CACHE


def get_hindi_overlays() -> dict:
    global _OVERLAYS_CACHE
    if _OVERLAYS_CACHE is None:
        _OVERLAYS_CACHE = _load_json_cached(_OVERLAYS_HI_PATH)
    return _OVERLAYS_CACHE


def _get_loans_hi() -> dict:
    global _LOANS_HI_CACHE
    if _LOANS_HI_CACHE is None:
        _LOANS_HI_CACHE = _load_json_cached(_LOANS_HI_PATH)
    return _LOANS_HI_CACHE


def _get_schemes_hi() -> dict:
    global _SCHEMES_HI_CACHE
    if _SCHEMES_HI_CACHE is None:
        _SCHEMES_HI_CACHE = _load_json_cached(_SCHEMES_HI_PATH)
    return _SCHEMES_HI_CACHE


def _get_crop_kb_hi() -> dict:
    global _CROP_KB_HI_CACHE
    if _CROP_KB_HI_CACHE is None:
        _CROP_KB_HI_CACHE = _load_json_cached(_CROP_KB_HI_PATH)
    return _CROP_KB_HI_CACHE


def enrich_crop_name(crop_key: str, raw_name: Optional[dict] = None) -> dict[str, str]:
    """Returns {'en': ..., 'mr': ..., 'hi': ...} for a stable crop_key without mutating input dicts."""
    key = (crop_key or "").strip().lower()
    entry = get_crop_names_map().get(key) or {}
    base = raw_name or {}
    en = base.get("en") or entry.get("en") or key
    mr = base.get("mr") or entry.get("mr") or en
    hi = base.get("hi") or entry.get("hi") or en
    return {"en": en, "mr": mr, "hi": hi}


def enrich_months(raw_months: Optional[dict]) -> dict[str, list[str]]:
    """Returns non-mutated {'en': [...], 'mr': [...], 'hi': [...]} month lists."""
    base = raw_months or {}
    en_list = list(base.get("en") or [])
    mr_list = list(base.get("mr") or en_list)
    months_hi = get_hindi_overlays().get("months_hi", {})
    hi_list = list(base.get("hi") or [months_hi.get(m, m) for m in en_list])
    return {"en": en_list, "mr": mr_list, "hi": hi_list}


def enrich_timeline(raw_timeline: Optional[list[dict]]) -> list[dict]:
    """Enriches timeline stage names and tips with Hindi overlays without mutating protected crop_knowledge.json."""
    stages_hi = get_hindi_overlays().get("timeline_stages_hi", {})
    tips_hi = _get_crop_kb_hi().get("timeline_tips_hi", {})
    enriched: list[dict] = []
    for st in raw_timeline or []:
        copy = dict(st)
        raw_name = st.get("name") or {}
        if isinstance(raw_name, dict):
            en_name = raw_name.get("en", "")
            mr_name = raw_name.get("mr", en_name)
            hi_name = raw_name.get("hi") or stages_hi.get(en_name, en_name)
            copy["name"] = {"en": en_name, "mr": mr_name, "hi": hi_name}
        raw_tip = st.get("tip") or {}
        stage_id = st.get("stage_id", "")
        if isinstance(raw_tip, dict):
            en_tip = raw_tip.get("en", "")
            mr_tip = raw_tip.get("mr", en_tip)
            hi_tip = raw_tip.get("hi") or tips_hi.get(stage_id, en_tip)
            copy["tip"] = {"en": en_tip, "mr": mr_tip, "hi": hi_tip}
        enriched.append(copy)
    return enriched


def enrich_crop_text(crop_key: str, field: str, raw_text: Optional[dict]) -> dict[str, str]:
    """Enriches crop_knowledge.json prose fields (e.g., pests, weather_risk) with Hindi overlay."""
    base = raw_text or {}
    key = (crop_key or "").strip().lower()
    hi_val = (_get_crop_kb_hi().get("crops", {}).get(key) or {}).get(field)
    en = base.get("en", "")
    mr = base.get("mr", en)
    hi = base.get("hi") or hi_val or en
    return {"en": en, "mr": mr, "hi": hi}


def enrich_scheme_name(scheme_id: str, raw_name: Optional[dict]) -> dict[str, str]:
    """Returns non-mutated {'en': ..., 'mr': ..., 'hi': ...} scheme title."""
    base = raw_name or {}
    schemes_hi = get_hindi_overlays().get("schemes_hi", {})
    en = base.get("en", scheme_id)
    mr = base.get("mr", en)
    hi = base.get("hi") or schemes_hi.get(scheme_id, en)
    return {"en": en, "mr": mr, "hi": hi}


def enrich_scheme(raw_scheme: dict) -> dict:
    """Enriches all EN+MR fields of a scheme entry with Hindi overlay without mutating source data."""
    sid = raw_scheme["id"]
    hi_entry = _get_schemes_hi().get(sid) or {}
    out = dict(raw_scheme)
    out["name"] = enrich_scheme_name(sid, raw_scheme.get("name"))
    for field in ("category", "description", "eligibility", "benefits", "documents", "portal_label", "secondary_portal_label"):
        raw_val = raw_scheme.get(field)
        if isinstance(raw_val, dict) and "en" in raw_val:
            copy_val = dict(raw_val)
            if not copy_val.get("hi") and field in hi_entry:
                copy_val["hi"] = hi_entry[field]
            out[field] = copy_val
    return out


def enrich_loans_payload(raw_loans: dict) -> dict:
    """Enriches loans.json payload with Hindi overlays without mutating protected source data."""
    hi = _get_loans_hi()
    out = dict(raw_loans)

    loan_types_hi = hi.get("loan_types", {})
    enriched_types = []
    for lt in raw_loans.get("loan_types", []):
        lt_copy = dict(lt)
        lt_hi = loan_types_hi.get(lt.get("id", ""), {})
        for field in ("category", "tenure", "purpose", "credit_limit_basis"):
            raw_val = lt.get(field)
            if isinstance(raw_val, dict) and "en" in raw_val:
                cval = dict(raw_val)
                if not cval.get("hi") and field in lt_hi:
                    cval["hi"] = lt_hi[field]
                lt_copy[field] = cval
        steps_hi = lt_hi.get("steps", {})
        new_steps = []
        for st in lt.get("steps", []):
            st_copy = dict(st)
            s_hi = steps_hi.get(str(st.get("step", "")), {})
            for sfield in ("title", "detail"):
                rv = st.get(sfield)
                if isinstance(rv, dict) and "en" in rv:
                    cv = dict(rv)
                    if not cv.get("hi") and sfield in s_hi:
                        cv["hi"] = s_hi[sfield]
                    st_copy[sfield] = cv
            new_steps.append(st_copy)
        lt_copy["steps"] = new_steps
        enriched_types.append(lt_copy)
    out["loan_types"] = enriched_types

    docs_hi = hi.get("document_checklist", {})
    enriched_docs = []
    for doc in raw_loans.get("document_checklist", []):
        d_copy = dict(doc)
        d_hi = docs_hi.get(doc.get("id", ""), {})
        for dfield in ("name", "notes"):
            rv = doc.get(dfield)
            if isinstance(rv, dict) and "en" in rv:
                cv = dict(rv)
                if not cv.get("hi") and dfield in d_hi:
                    cv["hi"] = d_hi[dfield]
                d_copy[dfield] = cv
        enriched_docs.append(d_copy)
    out["document_checklist"] = enriched_docs

    sub_raw = raw_loans.get("interest_subvention")
    if isinstance(sub_raw, dict):
        sub_hi = hi.get("interest_subvention", {})
        sub_copy = dict(sub_raw)
        for field in ("headline", "summary", "repayment_terms"):
            rv = sub_raw.get(field)
            if isinstance(rv, dict) and "en" in rv:
                cv = dict(rv)
                if not cv.get("hi") and field in sub_hi:
                    cv["hi"] = sub_hi[field]
                sub_copy[field] = cv
        links_hi = sub_hi.get("official_links", {})
        new_links = []
        for lnk in sub_raw.get("official_links", []):
            l_copy = dict(lnk)
            lbl = lnk.get("label")
            if isinstance(lbl, dict) and "en" in lbl:
                clbl = dict(lbl)
                hi_lbl = links_hi.get(lnk.get("url", ""))
                if not clbl.get("hi") and hi_lbl:
                    clbl["hi"] = hi_lbl
                l_copy["label"] = clbl
            new_links.append(l_copy)
        sub_copy["official_links"] = new_links
        out["interest_subvention"] = sub_copy

    return out


def get_district_hi(district_en: str, fallback_mr: Optional[str] = None) -> str:
    """Returns localized Hindi Maharashtra district name without modifying protected JSON."""
    districts_hi = get_hindi_overlays().get("districts_hi", {})
    return districts_hi.get(district_en) or fallback_mr or district_en
