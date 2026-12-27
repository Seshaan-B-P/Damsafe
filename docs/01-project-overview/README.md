# DamSafe — Project Overview

**SIH Problem ID:** SIH26161  
**Demonstration Location:** Mettur Dam – Cauvery River, Tamil Nadu, India  
**Document Status:** Draft (v0.1)  
**Classification:** Official SIH requirements vs proposed implementation clearly distinguished

---

## 1. Project Purpose

DamSafe is a desktop application for simulating dam-break inundation using genuine hydrodynamic modelling. The application models how water spreads downstream after a dam failure, producing flood extent, flow depth, velocity, and arrival-time maps for the Cauvery River at Mettur Dam, Tamil Nadu, India.

The system implements real physics-based hydrodynamic solvers — not machine-learning-only predictions:

- **DualSPHysics** — Smoothed Particle Hydrodynamics (SPH) solver for near-field dam-break wave propagation, free-surface behaviour, dry-bed wetting, and inundation mapping immediately downstream of the dam.
- **Delft3D FM** — Flexible Mesh hydrodynamics solver for reach-scale river routing, water-level and inundation-extent cross-validation against SPH.

Results are exported as ESRI Shapefiles (.shp) and Google Earth KML/KMZ for use in GIS tools.

---

## 2. SIH Problem Statement (Official Requirements)

### Problem ID: SIH26161

**Official title:** Dam Break Inundation Modelling Using Hydrodynamic Modelling of Any River.

**Demonstration location:** Mettur Dam – Cauvery River, Tamil Nadu, India.

**Core requirement:** The project must implement dam-break inundation modelling through hydrodynamic modelling of any river, demonstrated at the specified location.

### What the SIH Requires (Official)

| Requirement | Source | Status |
|-------------|--------|--------|
| Dam-break inundation modelling | SIH26161 problem statement | Official |
| Hydrodynamic modelling (not ML-only) | SIH26161 problem statement | Official |
| Demonstration at Mettur Dam – Cauvery River | SIH26161 problem statement | Official |
| Genuine physics-based simulation | SIH26161 problem statement | Official |

---

## 3. Proposed Implementation (Our Design Decisions)

The following are **proposed implementation decisions** by the DamSafe project team, not official SIH requirements:

| Decision | Type | Basis |
|----------|------|-------|
| DualSPHysics for SPH simulation | Proposed | AGENTS.md §4 |
| Delft3d FM for mesh-based hydrodynamics | Proposed | AGENTS.md §5 |
| Python 3.11+ as primary language | Proposed | AGENTS.md §3 |
| Desktop-first Windows application | Proposed | AGENTS.md §1 |
| UTM zone 43N (EPSG:32643) as default CRS candidate | Proposed | AGENTS.md §6 |
| Sequential SPH + Delft3d FM execution | Proposed | AGENTS.md §9 (8 GB RAM constraint) |
| GUI framework not pre-selected | Proposed | AGENTS.md §9 rule 5 |

**Distinction:** Official SIH requirements mandate genuine hydrodynamic modelling at Mettur Dam. The specific tools (DualSPHysics, Delft3d FM), language (Python), and CRS (UTM 43N candidate) are proposed implementation decisions by the DamSafe team.

---

## 4. Demonstration Case: Mettur Dam – Cauvery River

| Attribute | Value | Source |
|-----------|-------|--------|
| Dam name | Mettur Dam | SIH26161 |
| River | Cauvery River | SIH26161 |
| State | Tamil Nadu | SIH26161 |
| Country | India | SIH26161 |
| Approximate longitude | ~77.7°E | NEEDS RESEARCH — verify from authoritative source |
| Approximate latitude | ~11.8°N | NEEDS RESEARCH — verify from authoritative source |
| Dam type | NEEDS RESEARCH | Not verified |
| Dam height | NEEDS RESEARCH | Not verified |
| Reservoir capacity | NEEDS RESEARCH | Not verified |
| Bathymetry availability | NEEDS RESEARCH | Not claimed — must be verified |

**Critical note:** No claim is made that Mettur Dam bathymetry, cross-sections, or as-built drawings are available. All such data must be verified before use. Interpolated or estimated values must be clearly tagged as such.

---

## 5. Scope

### In Scope (Phase 1 Documentation)

- Project overview and SIH problem statement analysis
- Requirements specification (functional and non-functional)
- Research review and data source identification
- Data management plan (provenance, CRS, vertical datum)
- Hydrodynamic modelling specification (SPH and Delft3d FM roles)
- Feasibility and risk assessment (hardware constraints)
- High-level system architecture (text only, no diagrams)
- Testing strategy (validation, calibration, sensitivity analysis)

### Out of Scope (Phase 1)

- Application source code development
- Package installation
- Dataset download
- Simulation execution
- Architecture diagrams
- Phase 2 (System Architecture) implementation
- Phase 3 (Application Development)

---

## 6. Hardware Platform

| Attribute | Value |
|-----------|-------|
| Operating system | Windows 11 |
| CPU | Intel i3-1125G4 |
| RAM | 8 GB |
| Graphics | Integrated graphics (no dedicated GPU) |
| CUDA | Not available |
| Workflow | Desktop-first, single machine |

---

## 7. Key Constraints (Non-Negotiable)

1. **Genuine hydrodynamic modelling only.** No ML-only prediction systems replacing SPH or Delft3d FM.
2. **No fabricated results.** All outputs come from real simulations or clearly labelled inputs.
3. **Data provenance.** Every dataset tagged `surveyed`, `estimated`, or `interpolated`.
4. **Raw data preservation.** Raw datasets never overwritten; preprocessing documented.
5. **CPU-only execution.** No CUDA GPU available.
6. **Sequential engine execution.** SPH and Delft3d FM never run concurrently (8 GB RAM limit).
7. **SHP and KML export.** Results exportable as ESRI Shapefiles and Google Earth KML/KMZ.
8. **GUI framework open.** Selection deferred until mapping/visualization requirements evaluated.

---

**Next document:** `docs/02-requirements/README.md` — Requirements Specification