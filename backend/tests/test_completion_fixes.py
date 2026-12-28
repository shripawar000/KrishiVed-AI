"""
Regression tests for Existing Project Completion Fixes:
- Fix A: backend/.env path resolves identically from project root AND backend/ directory,
         preserving environment-variable precedence, guest 401 when configured, and 503 when unconfigured.
- Fix B: Complete Hindi localization for hydrology.py, loans.json, schemes.json, and crop_knowledge.json
         (pests, weather_risk, timeline tips) via non-invasive data_i18n/ overlays.
- Fix C: Minimal React ErrorBoundary present and wired around <Routes> with 3-way i18n parity.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.config import Settings, _BACKEND_ENV_FILE
from app.core.crop_i18n import enrich_crop_text, enrich_timeline
from app.engines.hydrology import calculate_water_management
from app.engines.recommender import get_crop_knowledge
from app.main import app

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

client = TestClient(app)


def test_env_file_resolves_from_both_root_and_backend_cwd():
    assert _BACKEND_ENV_FILE.is_absolute()
    assert _BACKEND_ENV_FILE.resolve() == (BACKEND_DIR / ".env").resolve()

    probe = (
        "import sys; sys.path.insert(0, r'" + str(BACKEND_DIR) + "'); "
        "from app.config import Settings; "
        "s = Settings(); "
        "print(f'{s.auth_enabled}|{bool(s.database_url)}|{bool(s.session_secret)}')"
    )
    for cwd in (ROOT_DIR, BACKEND_DIR):
        res = subprocess.run([sys.executable, "-B", "-c", probe], cwd=str(cwd), capture_output=True, text=True, check=True)
        out = res.stdout.strip()
        assert out == "True|True|True", f"Expected .env loaded from {cwd}, got {out!r}"

    # Environment variable takes precedence over .env file
    env = dict(os.environ)
    env["KRISHIVED_WEATHER_PROVIDER"] = "openweather"
    res_prec = subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            f"import sys; sys.path.insert(0, r'{BACKEND_DIR}'); from app.config import Settings; print(Settings().weather_provider)",
        ],
        cwd=str(ROOT_DIR),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert res_prec.stdout.strip() == "openweather"


def test_auth_me_returns_401_when_configured_and_503_when_unconfigured():
    r_cfg = client.get("/api/auth/me")
    assert r_cfg.status_code == 401

    from app import config
    with patch.object(config.settings, "auth_enabled", False):
        r_uncfg = client.get("/api/auth/me")
        assert r_uncfg.status_code == 503


def test_hydrology_hindi_localization_and_formula_preserved():
    kb = get_crop_knowledge()
    farmer = {
        "land_area_acres": 2.0,
        "temperature": 29.0,
        "humidity": 68.0,
        "wind_speed_kmh": 11.0,
        "pressure_hpa": 1009.0,
        "cloud_cover_pct": 40.0,
        "rainfall_mm": 750.0,
        "irrigation_method": "Drip",
        "rain_expected_window": "3–5 days",
    }
    res = calculate_water_management(kb["cotton"], farmer, "Drip")
    assert res["eto_mm_day"] > 0
    assert res["rain_expected_forecast"]["hi"] == "3–5 days"
    for st in res["irrigation_planner"]["schedule"]:
        assert DEVANAGARI_RE.search(st["stage"]["hi"])
        assert DEVANAGARI_RE.search(st["frequency"]["hi"])
        assert DEVANAGARI_RE.search(st["duration"]["hi"])
    for grp in ("rainwater_harvesting", "water_saving_practices"):
        for item in res["conservation"][grp]:
            assert DEVANAGARI_RE.search(item["title"]["hi"])
            assert DEVANAGARI_RE.search(item["detail"]["hi"])


def test_loans_schemes_and_crop_knowledge_hindi_overlays_complete():
    # Schemes: all EN+MR fields enriched with hi
    schemes = client.get("/api/schemes").json()["schemes"]
    assert len(schemes) == 5
    for s in schemes:
        for field in ("name", "category", "description", "benefits", "portal_label"):
            assert s[field]["en"] and s[field]["mr"]
            assert DEVANAGARI_RE.search(s[field]["hi"]), f"Missing hi on scheme {s['id']}.{field}"
        for list_field in ("eligibility", "documents"):
            assert len(s[list_field]["hi"]) == len(s[list_field]["en"])
            assert all(DEVANAGARI_RE.search(x) for x in s[list_field]["hi"])
        if "secondary_portal_label" in s:
            assert DEVANAGARI_RE.search(s["secondary_portal_label"]["hi"])

    # Loans: all EN+MR fields enriched with hi
    loans = client.get("/api/loans").json()
    assert len(loans["loan_types"]) == 2
    for lt in loans["loan_types"]:
        for field in ("category", "tenure", "purpose", "credit_limit_basis"):
            assert DEVANAGARI_RE.search(lt[field]["hi"]), f"Missing hi on loan {lt['id']}.{field}"
        for st in lt["steps"]:
            assert DEVANAGARI_RE.search(st["title"]["hi"])
            assert DEVANAGARI_RE.search(st["detail"]["hi"])
    for doc in loans["document_checklist"]:
        assert DEVANAGARI_RE.search(doc["name"]["hi"])
        assert DEVANAGARI_RE.search(doc["notes"]["hi"])
    sub = loans["interest_subvention"]
    assert DEVANAGARI_RE.search(sub["headline"]["hi"])
    assert DEVANAGARI_RE.search(sub["summary"]["hi"])
    assert all(DEVANAGARI_RE.search(x) for x in sub["repayment_terms"]["hi"])
    assert all(DEVANAGARI_RE.search(l["label"]["hi"]) for l in sub["official_links"])

    # Crop knowledge: all 22 crops have Hindi pests, weather_risk, and timeline tips
    kb = get_crop_knowledge()
    assert len(kb) == 22
    for key, info in kb.items():
        pests = enrich_crop_text(key, "pests", info["pests"])
        wr = enrich_crop_text(key, "weather_risk", info["weather_risk"])
        assert DEVANAGARI_RE.search(pests["hi"]), f"Missing hi pests for {key}"
        assert DEVANAGARI_RE.search(wr["hi"]), f"Missing hi weather_risk for {key}"
        tl = enrich_timeline(info["timeline"])
        for st in tl:
            assert DEVANAGARI_RE.search(st["name"]["hi"]), f"Missing hi stage name for {key}"
            assert DEVANAGARI_RE.search(st["tip"]["hi"]), f"Missing hi tip for {key}.{st['stage_id']}"


def test_error_boundary_wired_and_i18n_three_way_parity():
    eb_src = (ROOT_DIR / "frontend" / "src" / "components" / "ErrorBoundary.jsx").read_text(encoding="utf-8")
    app_src = (ROOT_DIR / "frontend" / "src" / "App.jsx").read_text(encoding="utf-8")
    assert "getDerivedStateFromError" in eb_src
    assert "componentDidCatch" in eb_src
    assert "<ErrorBoundary>" in app_src and "</ErrorBoundary>" in app_src

    i18n_dir = ROOT_DIR / "frontend" / "src" / "i18n"
    def collect(obj, prefix=""):
        out = set()
        for k, v in obj.items():
            fk = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                out |= collect(v, fk)
            else:
                out.add(fk)
        return out

    en_k = collect(json.loads((i18n_dir / "en.json").read_text(encoding="utf-8")))
    mr_k = collect(json.loads((i18n_dir / "mr.json").read_text(encoding="utf-8")))
    hi_k = collect(json.loads((i18n_dir / "hi.json").read_text(encoding="utf-8")))
    assert en_k == mr_k == hi_k
    assert "errorBoundary.title" in en_k
    assert "errorBoundary.reloadBtn" in hi_k
