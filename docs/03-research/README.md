# DamSafe — Research & Data Source Review

**SIH Problem ID:** SIH26161  
**Demonstration Location:** Mettur Dam – Cauvery River, Tamil Nadu, India  
**Document Status:** Draft (v0.1)  
**Classification:** All unverified claims marked NEEDS RESEARCH

---

## 1. Purpose

This document records the research status for DamSafe Phase 1. It identifies what is known, what must be researched, and where information gaps exist. No academic papers, authors, citations, or datasets are invented. Missing information is explicitly marked **NEEDS RESEARCH**.

---

## 2. Literature and Source Review

No academic papers, technical reports, or published studies have been reviewed or cited at this stage. All research is pending.

| Research Area | Status | Notes |
|---------------|--------|-------|
| Dam-break inundation modelling literature | NEEDS RESEARCH | No papers reviewed yet |
| SPH (Smoothed Particle Hydrodynamics) for dam-break | NEEDS RESEARCH | No papers reviewed yet |
| Delft3D FM for river hydrodynamics | NEEDS RESEARCH | No papers reviewed yet |
| Mettur Dam technical documentation | NEEDS RESEARCH | No sources identified |
| Cauvery River hydraulic studies | NEEDS RESEARCH | No sources identified |
| Tamil Nadu flood modelling studies | NEEDS RESEARCH | No sources identified |

**Rule:** When sources are identified, each must record: source title, publisher, URL, and access date. No source may be cited without verification.

---

## 3. Data Source Research

### 3.1 DEM (Digital Elevation Model)

| Potential Source | Resolution | Availability Status | Verified? |
|------------------|------------|---------------------|-----------|
| SRTM (Shuttle Radar Topography Mission) | 30 m | NEEDS RESEARCH | No |
| ASTER GDEM | 30 m | NEEDS RESEARCH | No |
| Cartosat-1 DEM | NEEDS RESEARCH | NEEDS RESEARCH | No |
| Surveyed LiDAR (Mettur Dam area) | NEEDS RESEARCH | NEEDS RESEARCH | No — not claimed available |

**Finding:** A Mettur DEM was downloaded and inspected during environment preparation (`AGENTS.md` §6; `README.md`). Its source, product/version, resolution, acquisition information, horizontal CRS, vertical datum and provenance have not yet been verified; detailed metadata verification and the dataset manifest remain pending. The downloaded DEM is not yet confirmed to be one of the potential sources listed above, and no other DEM source has been verified as available or downloaded. All unverified DEM details remain NEEDS RESEARCH / NEEDS VERIFICATION.

### 3.2 River Bathymetry

| Potential Source | Availability Status | Verified? |
|------------------|---------------------|-----------|
| Surveyed bathymetry (Cauvery River downstream of Mettur Dam) | NEEDS RESEARCH | No |
| Interpolated bathymetry from DEM | NEEDS RESEARCH | No |

**Critical finding:** No claim is made that Mettur Dam bathymetry or Cauvery River bathymetry is available. Bathymetry must be verified before any modelling proceeds. If no surveyed bathymetry exists, interpolated values must be clearly tagged as `interpolated`.

### 3.3 River Cross-Sections

| Potential Source | Availability Status | Verified? |
|------------------|---------------------|-----------|
| CWC (Central Water Commission) | NEEDS RESEARCH | No |
| Tamil Nadu state irrigation department | NEEDS RESEARCH | No |
| Surveyed cross-sections | NEEDS RESEARCH | No |

**Finding:** No cross-section data source has been verified.

### 3.4 Dam Geometry

| Potential Source | Availability Status | Verified? |
|------------------|---------------------|-----------|
| Mettur Dam as-built drawings | NEEDS RESEARCH | No |
| Surveyed dam geometry | NEEDS RESEARCH | No |
| Documented estimates | NEEDS RESEARCH | No |

**Finding:** No dam geometry source has been verified.

### 3.5 Satellite Imagery

| Potential Source | Resolution | Availability Status | Verified? |
|------------------|------------|---------------------|-----------|
| Sentinel-2 | 10–20 m | NEEDS RESEARCH | No |
| Landsat | 30 m | NEEDS RESEARCH | No |

**Finding:** No satellite imagery source has been verified or downloaded.

### 3.6 Hydrological Data (for validation)

| Potential Source | Data Type | Availability Status | Verified? |
|------------------|-----------|---------------------|-----------|
| Gauge readings (Cauvery River) | Water level, discharge | NEEDS RESEARCH | No |
| Surveyed high-water marks | Flood extent validation | NEEDS RESEARCH | No |
| Post-event satellite flood extents | Inundation validation | NEEDS RESEARCH | No |

**Finding:** No validation data source has been verified. If no real observations exist, validation against observed data cannot be performed.

---

## 4. Software Research

### 4.1 DualSPHysics

| Item | Status | Notes |
|------|--------|-------|
| Windows CPU executable availability | DualSPHysics installation and a benchmark example were reported during environment preparation; project verification of the Windows CPU executable remains required (`AGENTS.md` §4) | Verify version and path |
| Reported benchmark example | Installation benchmark example reported during environment preparation; this is not a validated project benchmark and its evidence details are not recorded | Record evidence details; do not treat as target-hardware benchmark |
| CPU benchmark on i3-1125G4 | NEEDS RESEARCH — project-specific target-hardware benchmark runtime and memory evidence not recorded | Must be performed and runtime/memory recorded |
| Maximum feasible particle count (8 GB RAM) | NEEDS RESEARCH | Must be established via benchmarking |
| Software version | NEEDS RESEARCH | Must be recorded |
| License terms | NEEDS RESEARCH | Must be recorded |

### 4.2 Delft3D FM

| Item | Status | Notes |
|------|--------|-------|
| Windows installation availability | Delft3D FM installation and an example simulation were reported during environment preparation; project confirmation of installation remains required (`AGENTS.md` §5) | Verify version and license |
| Reported example simulation | Example simulation reported during environment preparation; this is not a validated project benchmark and its evidence details are not recorded | Record evidence details; do not treat as target-hardware benchmark |
| Open-source license terms (AGPL/GPL/LGPL) | NEEDS RESEARCH | Must distinguish engine vs GUI/binary terms |
| CPU benchmark on i3-1125G4 | NEEDS RESEARCH — project-specific target-hardware benchmark evidence not recorded | Must be performed and runtime/memory recorded |
| Maximum feasible mesh resolution (8 GB RAM) | NEEDS RESEARCH | Must be established via benchmarking |
| Software version | NEEDS RESEARCH | Must be recorded |
| License terms | NEEDS RESEARCH | Must be recorded |

### 4.3 GIS Software Stack

QGIS and GDAL installation reported completed; exact versions and supporting verification evidence pending (`AGENTS.md` final note; `README.md`). This does not establish that the Python geospatial libraries below are installed.

| Item | Status | Notes |
|------|--------|-------|
| GDAL | Installation reported completed during environment preparation | Exact version and supporting verification evidence pending |
| GeoPandas | Proposed (AGENTS.md §3) | Not yet verified as installed |
| Rasterio | Proposed (AGENTS.md §3) | Not yet verified as installed |
| PyProj | Proposed (AGENTS.md §3) | Not yet verified as installed |
| Shapely | Proposed (AGENTS.md §3) | Not yet verified as installed |

**Finding:** QGIS and GDAL installation reported completed during environment preparation; exact versions and supporting verification evidence pending. The remaining Python GIS packages are proposed and not verified as installed.

---

## 5. Research Gaps (NEEDS RESEARCH)

**Documentation completeness, research evidence and formal deferral:** Phase 1 documentation completeness is distinct from scientific evidence acquisition. This document is complete as a draft when its research gaps are recorded and every open scientific research gap has either verified evidence or a complete formal five-field deferral under `AGENTS.md` §10. A research gap may remain unresolved at Gate 1 only when its deferral contains reason for deferral, current evidence status, project impact, planned resolution stage, and responsible owner (where assigned) — with assignment responsibility stated if no individual owner is assigned — and project governance accepts the disposition. Formal deferral does not resolve a gap, provide evidence, or satisfy any Gate 3 requirement; scientific evidence requirements for Gate 3 remain unchanged. Gate 1 approval is a separate decision and is not granted by this document.

| # | Research Gap | Priority | Why Needed |
|---|--------------|----------|------------|
| RG-01 | Verify Mettur Dam location coordinates (latitude, longitude) | High | Required for CRS zone determination and data sourcing |
| RG-02 | Verify availability of Mettur Dam and Cauvery River bathymetry | High | Required for accurate inundation modelling |
| RG-03 | Verify availability of Cauvery River cross-sections downstream of Mettur Dam | High | Required for river routing |
| RG-04 | Verify availability of Mettur Dam as-built drawings or geometry | High | Required for dam-break boundary condition |
| RG-04b | Identify dam-break breach parameters (breach width, breach formation time, reservoir water level at failure) | High | Required to configure dam-break boundary condition; no simulation possible without these |
| RG-05 | Identify vertical datum of available DEM/bathymetry sources | High | Required for water-level consistency |
| RG-06 | Verify availability of surveyed validation data (high-water marks, gauge readings) | Medium | Required for observed-data comparison |
| RG-07 | Identify permissible UTM zone for Mettur Dam (~77.7°E) | Medium | Mettur is at edge of zone 43N; zone must be verified per dataset |
| RG-08 | Review DualSPHysics Windows CPU benchmark results on i3-1125G4 | Medium | Required to set particle count limits |
| RG-09 | Review Delft3d FM license terms and Windows installation | Medium | Required to confirm engine can be used |
| RG-10 | Review literature for dam-break inundation modelling, SPH, Delft3D FM, Mettur Dam documentation, Cauvery River hydraulics and Tamil Nadu flood modelling | Low | Required for methodological reference, parameter justification and uncertainty documentation |
| RG-11 | Identify Manning's n values and documented literature or field sources for the Cauvery River | High | Required for Delft3d FM roughness, calibration and sensitivity analysis |
| RG-12 | Verify availability, resolution and provenance of satellite imagery and land-use data (Sentinel-2 / Landsat) | Medium | Required for land-use inputs and post-event flood-extent validation where available |
| RG-13 | Define sensitivity-analysis and idealised test-case methodology for DualSPHysics and Delft3d FM | Medium | Required for calibration/validation methodology and sensitivity testing |
| RG-14 | Establish scientifically justified calibration and validation acceptance thresholds | High | Required before quantitative calibration/validation pass-fail criteria can be set; already formally deferred in Testing Strategy §6.3 |

### 5.1 Research-Gap-to-Evidence-and-Deferral Traceability Matrix

Every research gap below has a complete formal disposition: unresolved scientific gaps are linked to an evidence-register entry in `docs/DOCUMENT-STATUS-REGISTER.md` and a five-field formal deferral record. Formal deferral does not close the gap. "Phase 4 / Gate 3" means resolution is planned during Phase 4 — Scientific Evidence Acquisition and must be supported before Gate 3 — Scientific Simulation Approval (`AGENTS.md` §11).

| Gap ID | Research gap description | Scientific or non-scientific | Evidence gap ID | Formal deferral | Deferral coverage assessment | Required resolution stage |
|--------|--------------------------|-----------------------------|-----------------|-----------------|------------------------------|--------------------------|
| RG-01 | Verify Mettur Dam coordinates (latitude, longitude) | Scientific/geospatial evidence (survey verification) | E-09 | [FD-E-09](../DOCUMENT-STATUS-REGISTER.md#fd-e-09) | Covered — FD-E-09 covers location coordinates together with site/reservoir characteristics; five fields recorded and linked. | Phase 4 / Gate 3 |
| RG-02 | Verify Mettur Dam and Cauvery River bathymetry availability and provenance | Scientific evidence (bathymetry data) | E-02 | [FD-E-02](../DOCUMENT-STATUS-REGISTER.md#fd-e-02) | Covered — FD-E-02 explicitly covers RG-02; five fields recorded and linked. | Phase 4 / Gate 3 |
| RG-03 | Verify Cauvery River cross-sections downstream of Mettur Dam | Scientific evidence (river geometry data) | E-10 | [FD-E-10](../DOCUMENT-STATUS-REGISTER.md#fd-e-10) | Covered — FD-E-10 covers cross-section availability, provenance and manifest; five fields recorded and linked. | Phase 4 / Gate 3 |
| RG-04 | Verify Mettur Dam as-built drawings or geometry | Scientific evidence (dam geometry data) | E-11 | [FD-E-11](../DOCUMENT-STATUS-REGISTER.md#fd-e-11) | Covered — FD-E-11 separately covers dam geometry/as-built evidence; five fields recorded and linked. | Phase 4 / Gate 3 |
| RG-04b | Identify breach width, breach formation time and reservoir water level at failure | Scientific/engineering evidence (breach parameters) | E-01 | [FD-E-01](../DOCUMENT-STATUS-REGISTER.md#fd-e-01) | Covered — FD-E-01 explicitly covers RG-04b; five fields recorded and linked. | Phase 4 / Gate 3 |
| RG-05 | Identify vertical datum of available DEM/bathymetry sources | Scientific/geodetic evidence (vertical datum) | E-03 | [FD-E-03](../DOCUMENT-STATUS-REGISTER.md#fd-e-03) | Covered — FD-E-03 explicitly covers RG-05 and all elevation datasets; five fields recorded and linked. | Phase 4 / Gate 3 |
| RG-06 | Verify availability of surveyed validation data (high-water marks, gauge readings) | Scientific evidence (independent observations) | E-08 | [FD-E-08](../DOCUMENT-STATUS-REGISTER.md#fd-e-08) | Covered — FD-E-08 explicitly covers RG-06 and observed validation data; five fields recorded and linked. | Phase 4 / Gate 3 |
| RG-07 | Identify permissible UTM zone for Mettur Dam (~77.7°E) | Scientific/geodetic evidence (horizontal CRS) | E-07 | [FD-E-07](../DOCUMENT-STATUS-REGISTER.md#fd-e-07) | Covered — FD-E-07 explicitly covers RG-07 and CRS verification; five fields recorded and linked. | Phase 4 / Gate 3 |
| RG-08 | Review DualSPHysics Windows CPU benchmark results on i3-1125G4 | Scientific/technical evidence (target-hardware benchmark) | E-04 | [FD-E-04](../DOCUMENT-STATUS-REGISTER.md#fd-e-04) | Covered — FD-E-04 explicitly covers RG-08, installation, version, licence and benchmark evidence; five fields recorded and linked. | Phase 4 / Gate 3 |
| RG-09 | Review Delft3d FM licence terms and Windows installation | Technical/scientific evidence (software installation, licence, benchmark) | E-05 | [FD-E-05](../DOCUMENT-STATUS-REGISTER.md#fd-e-05) | Covered — FD-E-05 explicitly covers RG-09, licence terms and benchmark evidence, including G-04; five fields recorded and linked. | Phase 4 / Gate 3 |
| RG-10 | Review and document literature across all six research areas (dam-break inundation, SPH, Delft3D FM, Mettur Dam documentation, Cauvery River hydraulics, Tamil Nadu flood modelling) | Scientific evidence (methodology literature) | E-12 | [FD-E-12](../DOCUMENT-STATUS-REGISTER.md#fd-e-12) | Covered — FD-E-12 covers RG-10 and all six literature-review areas; five fields recorded and linked. | Phase 4 / Gate 3 |
| RG-11 | Identify Manning's n values and documented literature/field sources | Scientific evidence (roughness parameter) | E-13 | [FD-E-13](../DOCUMENT-STATUS-REGISTER.md#fd-e-13) | Covered — FD-E-13 covers RG-11, calibration and sensitivity dependencies; five fields recorded and linked. | Phase 4 / Gate 3; calibration/sensitivity execution in Phase 5 |
| RG-12 | Verify availability, resolution and provenance of satellite imagery and land-use data | Scientific evidence (land-use/validation data) | E-14 | [FD-E-14](../DOCUMENT-STATUS-REGISTER.md#fd-e-14) | Covered — FD-E-14 covers RG-12 and related inputs; five fields recorded and linked. | Phase 4 / Gate 3 |
| RG-13 | Define sensitivity-analysis and idealised test-case methodology | Scientific/methodological evidence | E-15 | [FD-E-15](../DOCUMENT-STATUS-REGISTER.md#fd-e-15) | Covered — FD-E-15 covers RG-13 and related methodology gaps; five fields recorded and linked. | Phase 4 / Gate 3; execution in Phase 5 |
| RG-14 | Establish scientifically justified calibration and validation thresholds | Scientific/methodological evidence | E-16 | [D10 §6.3 formal deferral](../08-testing/README.md#threshold-deferral) | Covered — existing five-field formal deferral in D10 §6.3; no duplicate FD-E record created. | Phase 4 / Gate 3 |

### 5.2 Other Explicit Scientific NEEDS RESEARCH Items Without Separate RG IDs

The following items are already explicitly marked **NEEDS RESEARCH** elsewhere in the documentation set. Matrix rows **NR-01–NR-14** are traceability identifiers for those existing items, not new evidence gaps. Each is mapped to the same evidence and formal-deferral system above.

| Row ID | Gap ID / source | Item | Scientific or non-scientific | Evidence gap ID | Formal deferral | Deferral coverage assessment | Required resolution stage |
|--------|-----------------|------|-----------------------------|-----------------|-----------------|------------------------------|--------------------------|
| NR-01 | Unnumbered — D05 §3.1; D04 §4.1; D06 §5.3; D08 G-05 | DEM source, product/version, resolution, acquisition, provenance, metadata and manifest; potential SRTM/ASTER GDEM/Cartosat-1/LiDAR availability | Scientific/technical data evidence | E-06 (with E-03/E-07 for datum and CRS) | [FD-E-06](../DOCUMENT-STATUS-REGISTER.md#fd-e-06) | Covered — FD-E-06 links D05 §3.1 and D06 §5.3; five fields recorded. | Phase 4 / Gate 3 |
| NR-02 | Unnumbered — D04 §7; D06 §3.1, §9; D07 A-01 | Horizontal CRS metadata for available datasets and permissible UTM zone | Scientific/geodetic evidence | E-07 | [FD-E-07](../DOCUMENT-STATUS-REGISTER.md#fd-e-07) | Covered — covered by FD-E-07 (RG-07); five fields recorded. | Phase 4 / Gate 3 |
| NR-03 | Unnumbered — D04 §7; D06 §4.2, §9; D07 A-02; D08 G-07 | Vertical datum for DEM, bathymetry, cross-sections and dam geometry | Scientific/geodetic evidence | E-03 | [FD-E-03](../DOCUMENT-STATUS-REGISTER.md#fd-e-03) | Covered — covered by FD-E-03 (RG-05); five fields recorded. | Phase 4 / Gate 3 |
| NR-04 | Unnumbered — D03 §4; D04 §4.1, §7; D06 §5.3, §9; D07 §4.3, L-04, §10; D08 G-06, R-04 | Mettur Dam/Cauvery River bathymetry availability, provenance and manifest | Scientific evidence | E-02 | [FD-E-02](../DOCUMENT-STATUS-REGISTER.md#fd-e-02) | Covered — covered by FD-E-02 (RG-02); five fields recorded. | Phase 4 / Gate 3 |
| NR-05 | Unnumbered — D04 §4.1, §7; D06 §4.2, §5.3; D07 §4.3; D09 §4.1 | Cauvery River cross-section availability, provenance and manifest | Scientific evidence | E-10 | [FD-E-10](../DOCUMENT-STATUS-REGISTER.md#fd-e-10) | Covered — covered by FD-E-10 (RG-03); five fields recorded. | Phase 4 / Gate 3 |
| NR-06 | Unnumbered — D04 §4.1, §7; D06 §4.2, §5.3; D07 §3.3, §4.3; D09 §4.1 | Mettur Dam geometry/as-built drawings, survey or documented estimates and manifest | Scientific evidence | E-11 | [FD-E-11](../DOCUMENT-STATUS-REGISTER.md#fd-e-11) | Covered — covered by FD-E-11 (RG-04); five fields recorded. | Phase 4 / Gate 3 |
| NR-07 | Unnumbered — D03 §4; D07 §3.3 | Approximate Mettur coordinates; dam type, dam height, reservoir capacity and reservoir volume for SPH fluid particles | Scientific/engineering evidence | E-09 | [FD-E-09](../DOCUMENT-STATUS-REGISTER.md#fd-e-09) | Covered — covered by FD-E-09 (RG-01 and site/reservoir characteristics); five fields recorded. | Phase 4 / Gate 3 |
| NR-08 | Unnumbered — D04 §4.1, §7; D06 §9; D07 §8.1 V-03/V-04, L-05, §10; D08 R-05; D10 §5.1, §9 | Observed validation data: gauge readings/levels/discharge, surveyed high-water marks, post-event satellite flood extents; observed-data error metrics | Scientific evidence | E-08 | [FD-E-08](../DOCUMENT-STATUS-REGISTER.md#fd-e-08) | Covered — covered by FD-E-08 (RG-06); threshold selection separately deferred in D10 §6.3; five fields recorded. | Phase 4 / Gate 3 |
| NR-09 | Unnumbered — D04 §4.1; D05 §3.5; D06 §5.3 | Sentinel-2 / Landsat satellite imagery and land-use data availability, resolution, provenance and manifest | Scientific evidence | E-14 | [FD-E-14](../DOCUMENT-STATUS-REGISTER.md#fd-e-14) | Covered — covered by FD-E-14 (RG-12); five fields recorded. | Phase 4 / Gate 3 |
| NR-10 | Unnumbered — D05 §4.1; D07 §3.3, §3.4, A-05, A-07, §9, §10; D08 §3.1–§3.2, §5, §6 G-01/G-03, §8; D10 §4.1, §6.1, §6.2, §9 | DualSPHysics installation, version, executable path, licence terms, target-hardware CPU runtime/memory, maximum particle count, particle spacing/smoothing-length adequacy | Scientific/technical evidence | E-04 | [FD-E-04](../DOCUMENT-STATUS-REGISTER.md#fd-e-04) | Covered — covered by FD-E-04 (RG-08); reported example is not a project benchmark; five fields recorded. | Phase 4 / Gate 3 |
| NR-11 | Unnumbered — D05 §4.2; D07 §4.4, A-06, A-07, §9, §10; D08 §3.1–§3.2, §5, §6 G-02/G-04, §8; D10 §4.1, §6.1, §9 | Delft3d FM Windows installation, version, licence terms (engine versus GUI/binary), target-hardware benchmark runtime/memory, maximum feasible mesh resolution and mesh adequacy | Scientific/technical evidence | E-05 | [FD-E-05](../DOCUMENT-STATUS-REGISTER.md#fd-e-05) | Covered — covered by FD-E-05 (RG-09), including G-04; reported example is not a project benchmark; five fields recorded. | Phase 4 / Gate 3 |
| NR-12 | Unnumbered — D07 A-04, §4.3, §10; D10 §6.1, §6.2 | Breach width, breach formation time, reservoir water level at failure and dam-break boundary condition | Scientific/engineering evidence | E-01 | [FD-E-01](../DOCUMENT-STATUS-REGISTER.md#fd-e-01) | Covered — covered by FD-E-01 (RG-04b); separate geometry gap is FD-E-11; five fields recorded. | Phase 4 / Gate 3 |
| NR-13 | Unnumbered — D07 §8.3; D10 §6.2, §9 | Sensitivity-analysis parameter effects and idealised/synthetic test-case methodology; particle-spacing, smoothing-length and mesh-resolution adequacy | Scientific/methodological evidence | E-15 (dependencies E-04, E-05, E-13, E-01) | [FD-E-15](../DOCUMENT-STATUS-REGISTER.md#fd-e-15) | Covered — FD-E-15 covers methodology and test cases; underlying parameter gaps covered by their records; five fields recorded. | Phase 4 / Gate 3; execution in Phase 5 |
| NR-14 | Unnumbered — D07 A-03, §4.3, §8.2, §10; D10 §6.1, §6.2 | Manning's n roughness values from literature or field data for the Cauvery River, calibration and sensitivity | Scientific evidence | E-13 | [FD-E-13](../DOCUMENT-STATUS-REGISTER.md#fd-e-13) | Covered — covered by FD-E-13 (RG-11); numerical thresholds remain unadopted and deferred in D10 §6.3; five fields recorded. | Phase 4 / Gate 3; calibration/sensitivity execution in Phase 5 |

### 5.3 Explicit Non-Scientific Items (Not Scientific Research Gaps)

The following explicit unresolved items are design, environment-verification, licensing-contingency or implementation-status matters. They are retained visibly for planning and must be resolved at the stated stage, but they are not scientific research gaps requiring a five-field scientific deferral under `AGENTS.md` §10.

| Item / source | Classification | Related scientific gap | Disposition and required resolution stage |
|---------------|----------------|------------------------|------------------------------------------|
| GUI framework selection (D04 NF-06; D03 §3, §7; D08 R-07; D09 §6, §10) | Non-scientific — architecture/design choice | None | Deferred until mapping/visualization requirements are evaluated; resolve in Phase 2 architecture planning. |
| QGIS/GDAL installation versions and verification evidence; Python and geospatial package versions/installation (D05 §4.3; D07 §9; D09 §6) | Non-scientific — environment/reproducibility verification | None | QGIS/GDAL installation reported completed; exact versions and supporting verification evidence pending. Other Python GIS packages are proposed and not verified as installed. Record versions in the software inventory before implementation/reproducibility use (Phase 4/environment verification). |
| SPH particle setup and Delft3d FM mesh generation not yet performed; end-to-end data flow not implemented (D07 §3.3/§4.3; D10 §4.1) | Non-scientific — implementation status | Inputs depend on E-06/E-07/E-03/E-09/E-10/E-11/E-02 | Planned for Phase 3 after Gate 2 approval, using verified data required before Gate 3; no separate scientific deferral needed. |
| Architecture algorithms, rasterisation method, validation report template format (D09 §10; D10 §9/§10) | Non-scientific — architecture/documentation implementation | None | Resolve in Phase 2 architecture planning or Phase 3 implementation/testing. |
| Alternative mesh-based solver fallback if Delft3d FM licensing is incompatible (D08 R-02, RA-04, §8) | Non-scientific — licensing/technology contingency | E-05 licence verification | E-05 defers licence evidence; fallback need/selection is a risk-management and architecture-planning decision. Review after licence verification in Phase 4 / Phase 2 planning; no separate scientific deferral needed. |

---

## 6. Source Citation Template

When sources are identified, use this template:

| Field | Value |
|-------|-------|
| Source title | NEEDS RESEARCH |
| Publisher | NEEDS RESEARCH |
| URL | NEEDS RESEARCH |
| Access date | NEEDS RESEARCH |
| Type | NEEDS RESEARCH (paper / report / dataset / software documentation) |
| Relevance | NEEDS RESEARCH |

**Rule:** No source may be cited without completing all fields above. No fabricated citations are permitted.

---

## 7. Summary

At this stage (Phase 1 documentation), all research is pending. No papers have been reviewed, no datasets have been verified, and no project-specific target-hardware benchmarks have been completed and recorded. The Mettur DEM was downloaded and inspected, and a DualSPHysics benchmark example and Delft3D example simulation were reported during environment preparation; those examples are not validated project benchmarks and metadata/version/benchmark evidence remains pending. Unverified data sources and software details remain NEEDS RESEARCH / NEEDS VERIFICATION. This is an honest reflection of the current state — no information has been invented or assumed.

---

**Next document:** `docs/04-data-management/README.md` — Data Management Plan