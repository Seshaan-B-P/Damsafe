# NRSC Bhuvan CartoDEM Acquisition and Ingestion Workflow

**Target Dataset**
- **Portal:** https://bhuvan-app3.nrsc.gov.in/data/download/
- **Category:** `Project`
- **Product:** `CartoDEM Version-3 R1`
- **Resolution:** `1 arc-second` (approximately `32 m`)
- **Initial AOI (EPSG:4326):** West `77.70`, South `11.70`, East `77.95`, North `11.90` (exploratory only — **not** the final hydraulic simulation domain)
- **NRSC Daily Quota:** `10` CartoDEM downloads per day

---

## 1. Governance & Security Rules

- Uses **only** the official NRSC Bhuvan portal. No undocumented or private API endpoints are used.
- DamSafe **never** collects, stores, or automates Bhuvan login credentials.
- DamSafe **never** bypasses authentication, CAPTCHAs, access controls, or the 10/day download limit.
- Original downloaded archives and rasters are preserved unchanged and never overwritten.

---

## 2. Step-by-Step Workflow

### Step 1 — Generate the AOI manifest

```powershell
python -m damsafe data bhuvan prepare-aoi
```

Optional custom bounds or tile identifiers:

```powershell
python -m damsafe data bhuvan prepare-aoi --west 77.70 --south 11.70 --east 77.95 --north 11.90 --tile <TILE_ID> --open-browser
```

This writes `data/metadata/bhuvan/aoi_manifest.json`.

### Step 2 — Authenticate and download interactively

```powershell
python -m damsafe data bhuvan open-portal
```

1. Log in interactively on the official Bhuvan portal.
2. Select **Category:** `Project` → **Product:** `CartoDEM Version-3 R1`.
3. Select the tiles covering the Mettur Dam and downstream Cauvery River AOI (respecting the **10 downloads/day** limit).
4. Save the downloaded official `.zip` or GeoTIFF files into:

```text
data/raw/dem/bhuvan/incoming/
```

### Step 3 — Automatic local inspection, archiving, extraction, and registration

```powershell
python -m damsafe data bhuvan import --assess
```

What this does:
- Scans `data/raw/dem/bhuvan/incoming/`.
- Validates ZIP archives against corruption, path traversal (`..`/absolute paths), symlinks, and excessive compression ratios.
- Copies original files unchanged into `data/raw/dem/bhuvan/archives/`.
- Extracts archives into a separate directory under `data/raw/dem/bhuvan/extracted/`.
- Detects duplicate files using SHA-256 checksums.
- Validates extracted rasters with Rasterio and registers them in `DatasetRegistry` with `verification_status="unverified"`.
- Tracks daily downloads in `data/metadata/bhuvan/download_quota.json`.
- With `--assess`, runs `assess_terrain_dem()` and saves JSON reports under `data/metadata/bhuvan/`.

### Step 4 — Standalone terrain assessment & status

```powershell
python -m damsafe data bhuvan assess
python -m damsafe data bhuvan status
```

---

## 3. Metadata Provenance & Limitations

- **Default provenance:** `estimated` (spaceborne remote-sensing DEM, not field-surveyed).
- **Horizontal CRS:** Recorded directly from file metadata. Missing CRS is flagged and never assumed to be `EPSG:32643`.
- **Vertical datum:** Never assumed (e.g. `EGM96` is **not** assumed). Recorded as `unverified` unless explicitly declared and verified against NRSC product documentation.
- **Bathymetry limitation:** CartoDEM (~32 m) represents the **land surface / water surface** at acquisition time — it does **not** provide reliable submerged riverbed bathymetry for hydrodynamic modelling without surveyed or clearly labelled interpolated bathymetry/cross-sections.
