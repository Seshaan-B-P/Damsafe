# DamSafe — Data Management Plan

**SIH Problem ID:** SIH26161  
**Demonstration Location:** Mettur Dam – Cauvery River, Tamil Nadu, India  
**Document Status:** Draft (v0.1)  
**Classification:** Data provenance, CRS, and vertical datum requirements documented

---

## 1. Purpose

This document defines how data is managed throughout the DamSafe project. It covers data provenance, coordinate reference systems (CRS), vertical datum, dataset manifests, preprocessing documentation, and storage organization. All rules follow AGENTS.md §1, §2, §3, §6, and §7.

---

## 2. Data Provenance Requirements

### 2.1 Provenance Tags

Every dataset in the project must carry exactly one provenance tag:

| Tag | Definition | Example |
|-----|------------|---------|
| `surveyed` | Field-measured data | Surveyed river cross-sections, surveyed high-water marks |
| `estimated` | Engineering estimate | Documented dam geometry estimate, Manning's n from literature |
| `interpolated` | Derived from other data by interpolation | Interpolated DEM elevation values, interpolated bathymetry |

### 2.2 Provenance Rules

| Rule | Description |
|------|-------------|
| P-01 | Every dataset must carry exactly one provenance tag |
| P-02 | Interpolated elevation values must never be presented as surveyed |
| P-03 | Provenance must be recorded in dataset manifests (see Section 5) |
| P-04 | Raw datasets preserve their original provenance; preprocessing does not change it |
| P-05 | Simulated outputs are always labelled "simulated" — never assigned a provenance tag of `surveyed` |

### 2.3 Data Integrity Rules

| Rule | Description |
|------|-------------|
| I-01 | Raw datasets are never overwritten or modified |
| I-02 | Preprocessing writes copies to `data/processed/`, never to `data/raw/` |
| I-03 | All preprocessing steps are documented in a preprocessing log |
| I-04 | No fabrication of measurements, simulation results, or validation evidence |

---

## 3. Coordinate Reference System (CRS) Requirements

### 3.1 Horizontal CRS

| Attribute | Requirement | Status |
|-----------|-------------|--------|
| Default candidate | UTM zone 43N (EPSG:32643) for Tamil Nadu | Proposed (AGENTS.md §6) |
| Verification required | Mettur Dam at ~77.7°E lies at the edge of UTM zone 43N (72–78°E); correct zone must be verified per dataset | NEEDS RESEARCH |
| Documentation | All reprojections must be documented with source CRS, target CRS, and transformation method | Required |
| Metadata | Every geospatial dataset must carry horizontal CRS metadata | Required (AGENTS.md §3) |

### 3.2 CRS Rules

| Rule | Description |
|------|-------------|
| C-01 | All data must be reprojected to a common horizontal CRS before joint analysis |
| C-02 | The default CRS candidate is UTM zone 43N (EPSG:32643), but the correct zone must be verified per dataset |
| C-03 | All reprojections must be recorded in the preprocessing log |
| C-04 | Mixed-CRS analysis is prohibited without documented transformation |

---

## 4. Vertical Datum Requirements

### 4.1 Vertical Datum Rules

| Rule | Description |
|------|-------------|
| V-01 | Every elevation dataset (DEM, bathymetry, cross-sections) must carry vertical datum metadata |
| V-02 | All water-level outputs must reference the same vertical datum as the terrain data |
| V-03 | Vertical datum mismatches between DEM and bathymetry must be identified and resolved before modelling |
| V-04 | Vertical datum information must be recorded in dataset manifests |

### 4.2 Vertical Datum Status

| Dataset Type | Vertical Datum | Status |
|--------------|----------------|--------|
| DEM (SRTM, ASTER GDEM, Cartosat-1) | NEEDS RESEARCH | Not verified — common DEMs often use EGM96 or ellipsoidal datum; confirm from product documentation |
| Bathymetry | NEEDS RESEARCH | Not verified — not claimed available |
| River cross-sections | NEEDS RESEARCH | Not verified |
| Dam geometry | NEEDS RESEARCH | Not verified |

**Critical:** No vertical datum has been verified for any dataset. Common DEMs (SRTM, ASTER GDEM) often reference EGM96 or ellipsoidal datums, but this must be confirmed from product documentation before use. All vertical datum information is NEEDS RESEARCH.

---

## 5. Dataset Manifests

### 5.1 Manifest Format

Each dataset must have a manifest record containing:

| Field | Description | Status |
|-------|-------------|--------|
| Dataset ID | Unique identifier | Required |
| File name | Original file name | Required |
| File path | Path in `data/raw/` or `data/processed/` | Required |
| Data type | DEM / bathymetry / cross-section / dam geometry / land-use / satellite | Required |
| Provenance | `surveyed` / `estimated` / `interpolated` | Required |
| Horizontal CRS | EPSG code or CRS name | Required |
| Vertical datum | Datum name or ellipsoid | Required |
| Source | Publisher / agency / website | Required |
| Access date | Date dataset was obtained | Required |
| Preprocessing steps | List of all preprocessing applied | Required (if processed) |
| Checksum | File integrity hash | Recommended |

### 5.2 Manifest Storage

- Manifests are stored in `data/metadata/`
- Manifests are version-controlled (tracked in Git)
- One manifest per dataset, or one consolidated manifest file

### 5.3 Current Manifest Status

| Manifest | Status |
|----------|--------|
| DEM manifest | NEEDS VERIFICATION — Mettur DEM downloaded and inspected during environment preparation; source, metadata, CRS, vertical datum and provenance verification pending; manifest not yet completed |
| Bathymetry manifest | NEEDS RESEARCH — bathymetry not verified available |
| Cross-section manifest | NEEDS RESEARCH — no cross-sections obtained |
| Dam geometry manifest | NEEDS RESEARCH — no dam geometry obtained |
| Satellite imagery manifest | NEEDS RESEARCH — no imagery downloaded |

---

## 6. Preprocessing Documentation

### 6.1 Preprocessing Log

Every preprocessing step must be recorded:

| Step | Description | Input | Output | Tool | Date | Operator |
|------|-------------|-------|--------|------|------|----------|
| Reprojection | CRS transformation | Source CRS | Target CRS | Tool name | Date | Operator |
| Resampling | Resolution change | Original resolution | New resolution | Tool name | Date | Operator |
| Clipping | Spatial subsetting | Full extent | Clipped extent | Tool name | Date | Operator |
| Gap-filling | Interpolation of missing values | Method | Result | Tool name | Date | Operator |
| Mesh generation | Computational mesh creation | Input data | Mesh file | Tool name | Date | Operator |

### 6.2 Preprocessing Rules

| Rule | Description |
|------|-------------|
| PR-01 | Raw files are never edited; preprocessed copies go to `data/processed/` |
| PR-02 | Every preprocessing step is logged with input, output, tool, date, and operator |
| PR-03 | Preprocessing logs are stored in `data/metadata/` |
| PR-04 | Resampling, gap-filling, and interpolation methods must be documented and justified |

---

## 7. Data Storage Organization

### 7.1 Directory Structure

```
data/
├── raw/
│   ├── dem/           # Raw DEM files (never edited)
│   ├── river/         # Raw river cross-section data
│   ├── dam/           # Raw dam geometry data
│   ├── hydrology/     # Raw hydrological data
│   └── satellite/     # Raw satellite imagery
├── processed/         # Preprocessed copies (never raw originals)
└── metadata/          # Version-controlled: manifests, provenance, CRS, vertical datum
```

### 7.2 Git Tracking

| Directory | Tracked in Git? | Reason |
|-----------|-----------------|--------|
| `data/raw/` | No (contents ignored) | Large datasets; raw files preserved locally |
| `data/processed/` | No (contents ignored) | Generated from raw; reproducible |
| `data/metadata/` | **Yes** | Manifests, provenance records, CRS info, vertical datum records, processing metadata |

### 7.3 Data Retention

| Data Type | Retention Policy |
|-----------|-----------------|
| Raw datasets | Preserved indefinitely; never deleted |
| Preprocessed data | Retained; reproducible from raw + preprocessing log |
| Metadata manifests | Version-controlled in Git |
| Preprocessing logs | Retained with metadata |
| Simulation outputs | Not tracked in Git; stored in `outputs/` |

---

## 8. Export Requirements

| Export Format | Purpose | Status |
|---------------|---------|--------|
| ESRI Shapefile (.shp) | GIS interoperability | Required (AGENTS.md §1) |
| Google KML/KMZ | Google Earth visualization | Required (AGENTS.md §1) |

**Note:** Export functionality is planned but not yet implemented (Phase 3).

---

## 9. Unresolved Questions (NEEDS RESEARCH)

| Question | Status |
|----------|--------|
| What is the vertical datum of SRTM/ASTER GDEM/Cartosat-1 for the Mettur area? | NEEDS RESEARCH |
| Is surveyed bathymetry available for the Cauvery River downstream of Mettur Dam? | NEEDS RESEARCH |
| What CRS do available datasets use? | NEEDS RESEARCH |
| Are there surveyed high-water marks or gauge readings for validation? | NEEDS RESEARCH |

---

**Next document:** `docs/05-hydrodynamic-modelling/README.md` — Hydrodynamic Modelling Specification