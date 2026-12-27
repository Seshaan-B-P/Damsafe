# DamSafe — Requirements Specification

**SIH Problem ID:** SIH26161  
**Demonstration Location:** Mettur Dam – Cauvery River, Tamil Nadu, India  
**Document Status:** Draft (v0.1)  
**Classification:** Official SIH requirements vs proposed implementation clearly distinguished

---

## 1. Overview

This document specifies the functional and non-functional requirements for DamSafe. Requirements are classified as either:

- **Official SIH requirements** — mandated by the SIH26161 problem statement
- **Proposed implementation requirements** — design decisions by the DamSafe project team

Where classification is uncertain, the item is marked **NEEDS RESEARCH**.

---

## 2. Official SIH Requirements (SIH26161)

| ID | Requirement | Classification | Source |
|----|-------------|----------------|--------|
| SIH-01 | Implement dam-break inundation modelling | Official | SIH26161 problem statement |
| SIH-02 | Use hydrodynamic modelling of a river | Official | SIH26161 problem statement |
| SIH-03 | Demonstrate at Mettur Dam – Cauvery River, Tamil Nadu | Official | SIH26161 problem statement |
| SIH-04 | Genuine physics-based hydrodynamic simulation | Official | SIH26161 problem statement |

**Note:** The SIH26161 problem statement does not specify particular software tools, programming languages, coordinate systems, or hardware platforms. These are proposed implementation decisions (see Section 3).

---

## 3. Proposed Implementation Requirements

These requirements are proposed by the DamSafe team to satisfy the official SIH requirements. They are documented in AGENTS.md and expanded here.

### 3.1 Functional Requirements

| ID | Requirement | Type | Rationale |
|----|-------------|------|-----------|
| FUNC-01 | Import DEM, river cross-section, dam geometry, land-use data | Proposed | Required for hydrodynamic model setup (AGENTS.md §2.1) |
| FUNC-02 | Tag every input dataset with provenance: surveyed / estimated / interpolated | Proposed | Scientific integrity (AGENTS.md §1) |
| FUNC-03 | Validate file formats and coordinate reference systems (CRS) | Proposed | Data quality control (AGENTS.md §2.1) |
| FUNC-04 | Reproject all data to a common horizontal CRS | Proposed | Spatial consistency (AGENTS.md §2.2) |
| FUNC-05 | Record and preserve vertical datum metadata for every elevation dataset | Proposed | Water-level consistency (AGENTS.md §2.2) |
| FUNC-06 | Generate SPH particle setup (boundary and fluid particles) | Proposed | DualSPHysics input (AGENTS.md §2.3) |
| FUNC-07 | Generate Delft3d FM flexible mesh | Proposed | Delft3d FM input (AGENTS.md §2.4) |
| FUNC-08 | Run DualSPHysics SPH simulation in CPU mode | Proposed | Near-field dam-break modelling (AGENTS.md §4) |
| FUNC-09 | Run Delft3d FM simulation in CPU mode | Proposed | Reach-scale routing and cross-validation (AGENTS.md §5) |
| FUNC-10 | Execute SPH and Delft3d FM sequentially (never concurrently) | Proposed | 8 GB RAM constraint (AGENTS.md §9) |
| FUNC-11 | Generate inundation maps, flood depth rasters, velocity vectors, arrival-time contours | Proposed | Output deliverables (AGENTS.md §2.5) |
| FUNC-12 | Export results as ESRI Shapefiles (.shp) and KML/KMZ | Proposed | GIS interoperability (AGENTS.md §1) |
| FUNC-13 | Compare SPH vs Delft3d FM outputs for cross-validation | Proposed | Scientific verification (AGENTS.md §2.6) |
| FUNC-14 | Compute error metrics (RMSE, Nash–Sutcliffe efficiency, bias) only against real observations | Proposed | Scientific integrity (AGENTS.md §7) |
| FUNC-15 | Label all simulation outputs as "simulated" — never as surveyed | Proposed | Scientific integrity (AGENTS.md §7) |

### 3.2 Non-Functional Requirements

| ID | Requirement | Type | Rationale |
|----|-------------|------|-----------|
| NF-01 | Desktop-first workflow on Windows 11 | Proposed | Target deployment environment (AGENTS.md §9) |
| NF-02 | CPU-only execution (no CUDA) | Proposed | No CUDA GPU available (AGENTS.md §9) |
| NF-03 | Fit within 8 GB RAM | Proposed | Hardware constraint (AGENTS.md §9) |
| NF-04 | Modular, maintainable, testable code | Proposed | Software quality (AGENTS.md §1) |
| NF-05 | Python 3.11+ implementation | Proposed | Scientific ecosystem (AGENTS.md §3) |
| NF-06 | GUI framework not pre-selected | Proposed | Deferred decision (AGENTS.md §9 rule 5) |
| NF-07 | Raw datasets preserved; preprocessing documented | Proposed | Reproducibility (AGENTS.md §1) |
| NF-08 | No fabricated simulation results or measurements | Proposed | Scientific integrity (AGENTS.md §1) |

---

## 4. Data Requirements

### 4.1 Required Data Categories

| Data Category | Potential Sources | Provenance Status | Notes |
|---------------|-------------------|-------------------|-------|
| DEM (Digital Elevation Model) | SRTM (30 m), ASTER GDEM, Cartosat-1 | NEEDS RESEARCH | Prefer surveyed LiDAR if available |
| River bathymetry | NEEDS RESEARCH | NEEDS RESEARCH | **Not claimed available** — must be verified |
| River cross-sections | CWC / state irrigation department / surveyed | NEEDS RESEARCH | Must be verified before use |
| Dam geometry | Mettur Dam as-built drawings / survey data / documented estimates | NEEDS RESEARCH | Must be verified before use |
| Land-use data | Satellite imagery (Sentinel-2 / Landsat) | NEEDS RESEARCH | For post-event validation if available |
| Hydrological data | Gauge readings / high-water marks | NEEDS RESEARCH | Only for validation if real observations exist |

### 4.2 Provenance Tags

Every dataset must carry exactly one provenance tag:

| Tag | Definition | Example |
|-----|------------|---------|
| `surveyed` | Field-measured data | Surveyed river cross-sections |
| `estimated` | Engineering estimate | Documented dam geometry estimate |
| `interpolated` | Derived from other data by interpolation | Interpolated DEM elevation values |

**Rule:** Interpolated elevation values must never be presented as surveyed.

---

## 5. Hardware Constraints (Non-Negotiable)

| Attribute | Value | Implication |
|-----------|-------|-------------|
| Operating system | Windows 11 | Desktop application target |
| CPU | Intel i3-1125G4 (dual-core) | Limits parallel execution and simulation complexity |
| RAM | 8 GB | Particle counts and mesh resolutions must fit in memory |
| Graphics | Integrated | No CUDA acceleration; lightweight 2D visualisation only |
| CUDA | Not available | DualSPHysics and Delft3d FM must run in CPU mode |

**Consequence:** SPH and Delft3d FM simulations must run sequentially, never concurrently. Simulation resolution must be established through benchmarking on the target hardware.

---

## 6. Requirements Traceability

| SIH Requirement | Satisfied By | Proposed Implementation |
|-----------------|--------------|------------------------|
| SIH-01: Dam-break inundation modelling | FUNC-08, FUNC-09 | DualSPHysics + Delft3d FM simulations |
| SIH-02: Hydrodynamic modelling of a river | FUNC-08, FUNC-09 | Genuine physics solvers (not ML-only) |
| SIH-03: Mettur Dam – Cauvery River demonstration | FUNC-01, FUNC-06, FUNC-07, FUNC-11 | Local data import, SPH particle setup, Delft3d FM mesh, and inundation mapping configured for this reach |
| SIH-04: Genuine physics-based simulation | FUNC-08, FUNC-09, NF-02 | CPU-based SPH and mesh hydrodynamics |

---

## 7. Unresolved Questions (NEEDS RESEARCH)

| Question | Why It Matters | Status |
|----------|----------------|--------|
| Is Mettur Dam bathymetry available? | Required for accurate inundation modelling | NEEDS RESEARCH |
| Are Mettur Dam as-built drawings available? | Required for dam geometry | NEEDS RESEARCH |
| Are Cauvery River cross-sections downstream of Mettur available? | Required for river routing | NEEDS RESEARCH |
| What is the exact vertical datum of available DEM data? | Required for water-level consistency | NEEDS RESEARCH |
| Are surveyed high-water marks or gauge readings available for validation? | Required for observed-data comparison | NEEDS RESEARCH |
| What is the permissible UTM zone for the Mettur location? | Affects CRS selection | NEEDS RESEARCH (Mettur at ~77.7°E is at zone edge) |

---

## 8. Change Control

Changes to this requirements document must be reviewed against AGENTS.md. Official SIH requirements (Section 2) must not be altered. Proposed implementation requirements (Section 3) may be updated as research progresses.

---

**Next document:** `docs/03-research/README.md` — Research & Data Source Review