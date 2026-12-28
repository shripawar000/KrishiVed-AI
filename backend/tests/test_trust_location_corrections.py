"""
Focused regression tests for Minimal Trust & Location Corrections:
- Mandatory Taluka and Village/Locality validation on farm creation and update
  (isolated temporary SQLite DB — production krishived_local.db is NEVER touched)
- Honest prediction accuracy disclosures (87.27% holdout, 87.91% CV, 87.11% macro F1)
- Clear synthetic APMC price disclaimer wording & synthetic_dataset flag preservation
- Soil pH 3.6 OOD warning & clear non-guarantee disclosure
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.engines.recommender import get_model_metrics
from app.main import app
from tests.test_auth_phase3 import _csrf_headers, _register_user, auth_client  # noqa: F401

ROOT_DIR = Path(__file__).resolve().parents[2]
client = TestClient(app)


def test_farm_requires_taluka_and_locality_on_create_and_update(auth_client: TestClient):  # noqa: F811
    assert _register_user(auth_client, "Farmer Test", "trustloc@example.com").status_code == 201
    hdr = _csrf_headers(auth_client)

    base = {
        "name": "Main Field",
        "district": "Pune",
        "soil_type": "Medium Black",
        "water_availability": "Moderate",
        "irrigation_method": "Drip",
        "season": "Kharif",
    }

    # Missing taluka
    r_no_taluka = auth_client.post("/api/farms", json={**base, "locality": "Wagholi"}, headers=hdr)
    assert r_no_taluka.status_code == 422

    # Blank taluka
    r_blank_taluka = auth_client.post("/api/farms", json={**base, "taluka": "   ", "locality": "Wagholi"}, headers=hdr)
    assert r_blank_taluka.status_code == 422

    # Missing village/locality
    r_no_village = auth_client.post("/api/farms", json={**base, "taluka": "Haveli"}, headers=hdr)
    assert r_no_village.status_code == 422

    # Blank village/locality
    r_blank_village = auth_client.post("/api/farms", json={**base, "taluka": "Haveli", "locality": " "}, headers=hdr)
    assert r_blank_village.status_code == 422

    # Valid creation with both fields
    r_ok = auth_client.post(
        "/api/farms",
        json={**base, "taluka": "  Haveli  ", "locality": "  Wagholi  "},
        headers=hdr,
    )
    assert r_ok.status_code == 201
    farm = r_ok.json()["farm"]
    assert farm["taluka"] == "Haveli"
    assert farm["locality"] == "Wagholi"

    # Farm update rejects missing or blank taluka/locality
    fid = farm["id"]
    assert auth_client.put(f"/api/farms/{fid}", json={**base, "locality": "Wagholi"}, headers=hdr).status_code == 422
    assert auth_client.put(f"/api/farms/{fid}", json={**base, "taluka": "Haveli", "locality": "  "}, headers=hdr).status_code == 422

    # Valid farm update succeeds
    r_upd = auth_client.put(
        f"/api/farms/{fid}",
        json={**base, "taluka": "Shirur", "locality": "Sanaswadi"},
        headers=hdr,
    )
    assert r_upd.status_code == 200
    assert r_upd.json()["farm"]["taluka"] == "Shirur"
    assert r_upd.json()["farm"]["locality"] == "Sanaswadi"


def test_honest_accuracy_disclosure_and_i18n_parity():
    metrics = get_model_metrics()
    assert metrics["model_comparison"]["Random Forest"]["test_accuracy"] == 87.27
    assert metrics["model_comparison"]["Random Forest"]["cv_5fold_accuracy"] == 87.91
    assert metrics["rf_macro_f1"] == 87.11

    i18n_dir = ROOT_DIR / "frontend" / "src" / "i18n"
    en = json.loads((i18n_dir / "en.json").read_text(encoding="utf-8"))
    mr = json.loads((i18n_dir / "mr.json").read_text(encoding="utf-8"))
    hi = json.loads((i18n_dir / "hi.json").read_text(encoding="utf-8"))

    assert "87.27%" in en["dashboard"]["syntheticDisclosure"]
    assert "87.91%" in en["dashboard"]["syntheticDisclosure"]
    assert "87.11%" in en["dashboard"]["syntheticDisclosure"]
    assert "99.545%" not in json.dumps(en)
    assert "99.545%" not in json.dumps(mr)
    assert "99.545%" not in json.dumps(hi)

    def collect(obj, prefix=""):
        out = set()
        for k, v in obj.items():
            fk = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                out |= collect(v, fk)
            else:
                out.add(fk)
        return out

    assert collect(en) == collect(mr) == collect(hi)
    assert "(Optional)" not in en["location"]["talukaLabel"]
    assert "(Optional)" not in en["location"]["localityLabel"]


def test_synthetic_apmc_warning_and_ph_36_ood_disclosure():
    mkt = client.get("/api/market/prices?district=Pune").json()
    assert mkt["mandi"]["synthetic_dataset"] is True
    assert "synthetic reference APMC prices" in mkt["disclaimer"]["en"]
    assert "e-NAM" in mkt["disclaimer"]["en"]

    payload = {
        "district": "Pune",
        "temperature": 27.5,
        "humidity": 72.0,
        "rainfall_mm": 580.0,
        "wind_speed_kmh": 11.5,
        "pressure_hpa": 1009.0,
        "cloud_cover_pct": 48.0,
        "weather_condition": "Partly Cloudy",
        "rain_expected_window": "3–5 days",
        "rain_probability_next_5d": 68.0,
        "forecast_rain_mm_5d": 28.0,
        "land_area_acres": 2.0,
        "soil_type": "Medium Black",
        "ph": 3.6,
        "nitrogen": 42.0,
        "phosphorus": 46.0,
        "potassium": 38.0,
        "water_availability": "Moderate",
        "water_source": "Borewell & Rainfed",
        "irrigation_method": "Drip",
        "season": "Kharif",
        "budget_inr": 35000.0,
    }
    res = client.post("/api/recommend", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert len(data["top_crops"]) == 5
    ood = data["ood_warning"]
    assert ood["is_ood"] is True
    assert ood["affected_features"][0]["feature"] == "ph"
    assert ood["affected_features"][0]["observed_min"] == 5.14
    assert ood["affected_features"][0]["observed_max"] == 8.55
    assert "not guaranteed" in ood["warning_message"]["en"]
