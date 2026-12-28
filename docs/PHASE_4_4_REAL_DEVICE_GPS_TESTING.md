# KRISHIVED — Real-Device Hardware GPS Testing Checklist (Phase 4.4)

## Current Status
- **Desktop network/IP geolocation:** Verified (correctly flagged as `Approximate Network/IP Location` when coarse accuracy > 5 km; manual override works across all modules).
- **Hardware GPS testing on a real GPS-capable phone/tablet:** **Prepared, not tested** (no hardware GPS receiver available on the development host).

## Location Source Distinction
KrishiVed must always distinguish four location modes honestly:
1. **Hardware GPS** (device GNSS receiver, typically `±5–50 m`).
2. **Browser-provided geolocation** (`navigator.geolocation` API result).
3. **Approximate network/IP location** (coarse triangulation, `> 5 km` — flagged with warning, never treated as confirmed district).
4. **Manually selected location** (user-confirmed State → District → Taluka → Village/Locality).

## Device & Environment Metadata (Fill During QA)
- Device model & OS version: `________________`
- Browser & version: `________________`
- Connection type (Mobile data / Wi-Fi / Outdoor clear sky): `________________`
- Physical district/town at test time: `________________`

## Test Checklist
- [ ] **Permission prompt & grant:** Clicking *Use My Current Location* triggers browser prompt; granting obtains real lat/lon.
- [ ] **Permission denied:** Denying shows browser re-enablement guidance and manual selector (no silent Nashik/Pune fallback).
- [ ] **GPS disabled / unavailable:** Shows unavailable message and keeps manual selector usable.
- [ ] **Accuracy radius display:** Shows metres (`±X m`) when `< 1 km`, kilometres (`±X.X km`) when `>= 1 km`.
- [ ] **Coarse fix warning:** Fixes `> 5 km` show `Approximate Network/IP Location` and do NOT silently confirm district.
- [ ] **Reverse geocoding:** Resolves accurate State, District, Taluka, and Village/Locality matching physical location.
- [ ] **Reverse-geocode failure / mismatch:** Preserves exact lat/lon coordinates and prompts manual district confirmation.
- [ ] **Invalid coordinates:** API rejects out-of-range (`lat=999`, `lon=250`) with HTTP `422`.
- [ ] **Manual override:** Selecting a different district/taluka/village updates location and is not silently overwritten.
- [ ] **Persistence (guest):** Location survives page refresh within current session tab (disclosed as session-only).
- [ ] **Persistence (authenticated):** Confirmed location persists via `PATCH /api/auth/me` across logout and login.
- [ ] **Cross-module consistency:** Selected location matches across Dashboard, Weather, Market Prices, Crop Analysis, and My Farms.
