# AGENTS.md — DamSafe Project

**Project:** DamSafe — Dam Break Inundation Modelling Using Hydrodynamic Modelling of Any River  
**SIH Problem ID:** SIH26161  
**Demonstration Location:** Mettur Dam – Cauvery River, Tamil Nadu, India  
**Platform:** Windows 11 | Intel i3-1125G4 | 8 GB RAM | Integrated graphics | No CUDA GPU  
**Status:** Project discovery complete. Git repository initialized. Folder structure created. Workspace is no longer empty.

---

## 1. Project Overview and SIH Requirements

### What DamSafe does
DamSafe is a desktop application for simulating dam-break inundation using genuine hydrodynamic modelling. It models how water spreads downstream after a dam failure, producing flood extent, flow depth, velocity, and arrival-time maps for the Cauvery River at Mettur Dam.

### SIH Problem ID: SIH26161
The problem statement requires dam-break inundation modelling through hydrodynamic modelling of any river, demonstrated at Mettur Dam on the Cauvery River in Tamil Nadu, India.

### Core engineering requirements (non-negotiable)
- **Genuine hydrodynamic modelling must be implemented.** Do not replace SPH or Delft3D FM with an ML-only prediction system.
- **Never fabricate simulation results, measurements, or validation evidence.** All outputs must come from real simulations or clearly labelled inputs.
- **Clearly distinguish surveyed data from estimated or interpolated data.** Every dataset must carry a provenance tag: `surveyed`, `estimated`, or `interpolated`.
- **Preserve raw datasets and document all preprocessing.** Raw inputs are never overwritten; preprocessing steps are logged.
- **Desktop-first workflow.** The application runs on a local Windows desktop machine first.
- **Plan for SHP and KML export.** Inundation results must be exportable as ESRI Shapefiles (.shp) and Google Earth KML/KMZ.
- **Modular, maintainable, and testable code.** Code is organised by responsibility and can be unit-tested in isolation.

---

## 2. System Architecture and Module Responsibilities

The system is organised into six logical modules. Each module has a single responsibility and communicates through well-defined data contracts.

### 2.1 Data Ingestion Module
- Imports DEM (Digital Elevation Model), river cross-section, dam geometry, and land-use data.
- Tags every input with provenance: `surveyed`, `estimated`, or `interpolated`.
- Validates file formats and coordinate reference systems (CRS).
- Never modifies raw files; writes preprocessed copies to `data/processed/`.

### 2.2 Pre-processing / GIS Module
- Reprojects all data to a common horizontal CRS (default candidate: UTM zone 43N / EPSG:32643 for Tamil Nadu; verify the correct UTM zone per dataset, as Mettur Dam at ~77.7°E lies at the edge of zone 43N).
- Records and preserves vertical datum metadata for every elevation dataset (DEM, bathymetry, cross-sections); all water-level outputs must reference the same vertical datum as the terrain data.
- Resamples DEM, clips to watershed boundary, derives flow direction and slope.
- Generates SPH particle setup (boundary and fluid particles) and Delft3D FM flexible mesh.
- Exports vector layers to SHP and KML.

### 2.3 SPH Engine Module (DualSPHysics)
- Runs Smoothed Particle Hydrodynamics simulations using DualSPHysics.
- Responsibility: near-field dam-break wave propagation, complex free-surface behaviour, dry-bed wetting, and inundation mapping immediately downstream of the dam.
- Outputs particle-based water depth, velocity, and free-surface elevation.
- CPU-only execution (no CUDA) due to hardware constraints.
- Runs sequentially with Delft3D FM; never concurrently, due to 8 GB RAM limit.

### 2.4 Delft3D FM Module
- Runs Delft3D Flexible Mesh (FM) hydrodynamics for 1D/2D river flow.
- Responsibility: reach-scale river routing, water-level and inundation-extent cross-validation against SPH, and longer-reach simulations only where memory benchmarks confirm feasibility on 8 GB RAM.
- Provides mesh-based (flexible mesh) results complementary to SPH particle results.
- CPU-only execution; used for validation cross-checks.
- Runs sequentially with SPH; never concurrently, due to 8 GB RAM limit.

### 2.5 Post-processing & Visualisation Module
- Reads SPH and Delft3D FM outputs.
- Generates inundation maps, flood depth rasters, velocity vectors, and arrival-time contours.
- Exports results to SHP and KML for GIS and Google Earth use.
- Produces comparison plots between SPH and Delft3D FM results.

### 2.6 Validation & Reporting Module
- Compares simulation outputs against any available observed data (surveyed high-water marks, gauge readings).
- Computes error metrics (RMSE, Nash–Sutcliffe efficiency, bias) only against real observations.
- Labels all results as simulated; never labels estimated data as surveyed.
- Generates validation reports documenting assumptions, data sources, and uncertainty.

---

## 3. Technology Stack and Coding Standards

### Recommended technology stack (desktop-first, Windows)
| Layer | Choice | Reason |
|-------|--------|--------|
| Language | Python 3.11+ | Strong scientific ecosystem, easy to test |
| GUI | To be decided | Decision deferred until mapping and visualization requirements are evaluated (see §9, rule 5). |
| Numerical computing | NumPy, SciPy | Array math, interpolation, signal processing |
| GIS / geospatial | GDAL, GeoPandas, Rasterio, Shapely, PyProj | DEM handling, reprojection, SHP/KML export |
| Plotting | Matplotlib | Cross-section plots, time series, maps |
| SPH engine | DualSPHysics (CPU build) | Genuine SPH hydrodynamics |
| Hydrodynamic engine | Delft3D FM (CPU build) | Genuine mesh-based hydrodynamics |
| Data format | NetCDF / HDF5 / ASCII grids | Standard scientific formats |
| Export | ESRI Shapefile, KML/KMZ | Required deliverables |
| Testing | pytest | Unit and integration tests |
| Linting / formatting | ruff, black | Consistent code style |
| Type hints | Python typing + mypy | Maintainability |
| Version control | Git | Git workflow described below |

### Coding standards
- Use Python 3.11+ with type hints on all public functions.
- Follow PEP 8; enforce with `ruff` and `black`.
- One module = one responsibility. Keep functions small and pure where possible.
- All scientific constants (gravity, water density, Manning's n) must be named, documented, and configurable — never magic numbers.
- Every geospatial dataset must carry horizontal CRS metadata, vertical datum metadata, and provenance metadata.
- Write docstrings for all public classes and functions using Google or NumPy style.
- No hard-coded absolute paths; use `pathlib` and relative project paths or environment variables.
- Secrets/credentials are never stored in code (not applicable to this desktop project, but keep the rule).

---

## 4. DualSPHysics SPH Integration Requirements

### Purpose
DualSPHysics provides the Smoothed Particle Hydrodynamics (SPH) solver for genuine dam-break wave propagation and inundation modelling.

### Integration constraints
- **CPU-only build.** No CUDA GPU is available. DualSPHysics must be run in CPU mode on Windows. Verify that a Windows CPU executable is installed in this environment; record the installed version and executable path (see the installation and benchmark requirements below).
- **No predefined particle limit.** Do not assume a fixed particle ceiling (e.g., 2–4 million). Establish the maximum feasible particle count through memory and performance benchmarking on the target hardware (Intel i3-1125G4, 8 GB RAM) before setting any resolution limit.
- **Record installation and benchmark details.** Document the installed DualSPHysics version, executable path, CPU benchmark runtime, and memory usage observed on this machine. Use these benchmarks to set simulation resolution limits.

### Data flow
1. Pre-processing module generates SPH particle setup (boundary particles from dam geometry + DEM, fluid particles from reservoir volume).
2. DualSPHysics runs the simulation and outputs particle data (position, depth, velocity, pressure).
3. Post-processing module converts particles to rasters/vectors for inundation mapping.
4. Results are compared against Delft3D FM outputs for cross-validation.

### Scientific rules
- SPH is a real physics solver; results must not be smoothed, faked, or replaced by ML predictions.
- Resolution (particle spacing, smoothing length) must be documented and justified for the Mettur Dam reach.
- Mass conservation and dry-bed treatment must be verified.

---

## 5. Delft3D FM Integration Requirements

### Purpose
Delft3D FM (Flexible Mesh) provides a mesh-based 1D/2D hydrodynamic solver for river flow, used as a cross-check and complementary model to SPH.

### Integration constraints
- **CPU-only.** No GPU acceleration available.
- **Licensing.** Delft3D FM is maintained by Deltares. The simulation engines are distributed under open-source licenses (AGPL/GPL/LGPL, as applicable); GUI distribution, binary downloads, and individual packages may carry separate terms. Distinguish simulation-engine licensing from GUI and binary distribution terms.
- **Installation to verify.** Confirm Delft3D FM is installed in this environment and an example simulation has been completed. Record the installed version and applicable license terms.
- **Memory-conscious.** Mesh resolution must suit 8 GB RAM.
- **Sequential execution.** Delft3D FM runs sequentially with SPH; never concurrently, due to 8 GB RAM limit.

### Data flow
1. Pre-processing module generates a flexible mesh for the Cauvery River reach downstream of Mettur Dam.
2. Delft3D FM simulates unsteady flow with dam-break boundary condition.
3. Outputs (water level, depth, velocity on mesh) are read by the post-processing module.
4. SPH vs Delft3D FM comparison is performed in the validation module.

### Scientific rules
- Delft3D FM results are genuine hydrodynamic output, not ML predictions.
- Bathymetry must come from surveyed or clearly interpolated sources, tagged with provenance.
- Roughness (Manning's n) values must be sourced from literature or field data and documented.

---

## 6. DEM, GIS and Satellite Data Processing Requirements

### Data sources (Mettur DEM downloaded and inspected during environment preparation; other datasets not yet acquired or verified)
- **DEM:** SRTM (30 m), ASTER GDEM, or Cartosat-1 for the Mettur Dam–Cauvery reach. Prefer surveyed LiDAR/bathymetry if available for the dam and immediate downstream reach.
- **River cross-sections:** From surveyed data or CWC (Central Water Commission) / state irrigation department sources.
- **Dam geometry:** Mettur Dam as-built drawings, survey data, or documented estimates.
- **Satellite imagery:** Sentinel-2 / Landsat for land-use and flood extent validation (post-event, if available).

### Processing rules
- **Preserve raw datasets.** Raw files go into `data/raw/` and are never edited.
- **Document all preprocessing.** Reprojection, resampling, gap-filling, and clipping steps are recorded in a preprocessing log.
- **Provenance tagging.** Every dataset is tagged `surveyed`, `estimated`, or `interpolated`. Interpolated elevation values are never presented as surveyed.
- **CRS:** Default candidate is UTM zone 43N (EPSG:32643) for Tamil Nadu; verify the correct UTM zone per dataset (Mettur Dam at ~77.7°E lies at the edge of zone 43N). Document all reprojections and record horizontal CRS and vertical datum for every dataset.
- **Export:** Results must be exportable as ESRI Shapefile (.shp) and KML/KMZ.

---

## 7. Model Validation and Scientific Accuracy Rules

### Validation hierarchy
1. **Mass conservation:** Water volume in ≈ water volume out + stored (for SPH and Delft3D FM).
2. **Cross-model comparison:** SPH and Delft3D FM results must be compared using a common controlled benchmark with:
   - Consistent initial and boundary conditions.
   - Comparable physical domains.
   - Documented model-resolution differences.
   - Documented spatial and temporal differences.
   - Clearly defined comparison metrics.
   SPH inundation extent vs Delft3D FM inundation extent should be broadly consistent; differences must be explainable. Unrelated model runs cannot establish model agreement or validation.
3. **Observed data comparison (if available):** Compare against surveyed high-water marks, gauge readings, or satellite-derived flood extents. Compute RMSE, Nash–Sutcliffe efficiency, and bias only on real observations.
4. **Uncertainty documentation:** Document assumptions (roughness, breach parameters, DEM resolution, particle/mesh size) and their effect on results.

### Integrity rules
- **Never fabricate results.** If no observed data exists, say so. Do not invent measurements.
- **Never present simulated data as surveyed.** All model outputs are labelled "simulated."
- **Distinguish data origins:** `surveyed` = field-measured; `estimated` = engineering estimate; `interpolated` = derived from other data by interpolation.
- **Reproducibility:** Same inputs + same software versions must produce identical outputs. Record software versions (DualSPHysics, Delft3D FM, Python, GDAL).

---

## 8. Testing, Documentation and Git Workflow

### Testing
- Unit tests with `pytest` for: DEM reprojection, CRS handling, SHP/KML export, raster math, input validation.
- Integration tests for: running a small DualSPHysics case (CPU), running a small Delft3D FM case, end-to-end data flow from DEM to inundation map.
- No tests should fabricate measurements; use synthetic or publicly documented idealised test cases only.
- Tests must run on the target hardware (8 GB RAM, integrated graphics) within reasonable time.

### Documentation
- `AGENTS.md` (this file) is kept up to date as the project evolves.
- Preprocessing log for every dataset.
- Software and version inventory.
- User guide for the desktop application.
- Validation report template.

### Git workflow
- Never develop directly on `main`/`master`. Create feature branches: `feature/...`, `fix/...`, `refactor/...`, `docs/...`.
- Inspect `git status` before starting work.
- Never discard, overwrite, or reset existing user changes.
- Never force push.
- Do not delete branches without explicit permission.
- Create meaningful commits with Conventional Commit messages (e.g., `feat: add DEM reprojection`, `fix: correct CRS handling`).
- Never commit secrets, environment files, or generated data containing sensitive information.
- Review the complete `git diff` before committing.
- Push feature branches and create Pull Requests against the default branch when authentication is available; never merge automatically.

---

## 9. Hardware Constraints: Windows 11, Intel i3-1125G4, 8 GB RAM, Integrated Graphics, No CUDA GPU

### What this means for development
- **No GPU acceleration.** DualSPHysics and Delft3D FM must run in CPU mode. Any CUDA-dependent workflow is excluded.
- **Limited RAM (8 GB).** Particle counts, mesh resolution, and raster sizes must be chosen to fit in memory. Avoid loading multiple large rasters simultaneously; process in tiles where needed.
- **Integrated graphics.** Visualisation should be lightweight (2D matplotlib plots, simple Qt widgets). Avoid heavy 3D rendering.
- **Desktop-first.** The application is designed to run on this single Windows 11 machine, not a cluster or cloud.

### Development rules for these constraints
1. **Profile memory early.** Monitor RAM usage during SPH/Delft3D runs; reduce resolution if the machine swaps.
2. **Use CPU builds only.** Do not write code that assumes a CUDA device exists.
3. **Process data in chunks.** For large DEMs, read/write by blocks rather than loading entire rasters into RAM.
4. **Keep simulations small during development.** Use idealised or reduced-reach test cases for daily development; run full Mettur Dam reach only for validation milestones.
5. **GUI framework is not pre-selected.** Defer the GUI choice until mapping and visualization requirements are evaluated. Once chosen, prefer a lightweight 2D-first framework; avoid complex 3D viewports.
6. **Close unused applications** when running simulations to free RAM.
7. **Use SSD-friendly I/O.** Write simulation outputs to disk incrementally rather than holding all time steps in memory.

---

## 10. Three-Gate Approval Workflow

### Gate 1 — Documentation Approval

**Purpose:** Establish a complete, internally consistent, and evidence-aware project specification.

**Approval conditions:**
- Complete and review project documentation.
- Verify SIH requirements traceability.
- Record scientific assumptions and research gaps.
- Resolve critical documentation inconsistencies.
- Establish the documentation baseline.

**Research gap deferral:** Scientific research gaps may remain open at Gate 1 approval only if each gap is formally deferred with: (1) reason for deferral, (2) current evidence status, (3) impact on the project, (4) planned resolution stage, and (5) responsible owner, where assigned. Gate 1 does not require all scientific evidence to be obtained before documentation approval.

### Gate 2 — System Architecture Approval

**Purpose:** Design and approve the technical architecture.

**Approval conditions:**
- Design application architecture.
- Define module boundaries and interfaces.
- Define SPH and Delft3D FM integration.
- Design GIS, data processing, simulation execution, and visualization.
- Account for hardware constraints.

Gate 2 may proceed after Gate 1 approval while scientific research gaps remain open, provided each open gap is explicitly represented as an architecture constraint in the architecture documentation.

### Gate 3 — Scientific Simulation Approval

**Purpose:** Establish sufficient scientific evidence before conducting and presenting real-world dam-break simulations.

**Approval conditions:**
- Verify required DEM and bathymetry evidence.
- Confirm horizontal CRS and vertical datum.
- Justify breach parameters and boundary conditions.
- Establish model configuration and hardware feasibility.
- Establish calibration and validation methodology.

**No real-world scientific simulation results may be presented as validated before Gate 3 approval.**

### Governance Rules

1. No formal architecture approval before Gate 1 approval.
2. No real-world scientific simulation approval before Gate 3 approval.
3. Hypothetical scenarios must be clearly distinguished from observed real-world conditions.
4. Research gaps must remain visible until supported by evidence or formally deferred with justification.
5. Passing one gate does not automatically approve the next gate.

---

## 11. Project Roadmap

### Phase 0 — Project Discovery (Complete)

1. [x] Workspace inspected — AGENTS.md created.
2. [x] Git repository initialized.
3. [x] Folder structure created (`src/`, `data/raw/`, `data/processed/`, `tests/`, `docs/`, `outputs/`).
4. [x] .gitignore configured.
5. [x] README.md created.

### Phase 1 — Documentation (In Progress)

1. [x] Project overview and SIH requirements documented.
2. [x] Requirements specification with SIH traceability documented.
3. [x] Research gaps and evidence requirements documented.
4. [x] Data management plan (provenance, CRS, vertical datum) documented.
5. [x] Hydrodynamic modelling specification (SPH and Delft3D FM roles) documented.
6. [x] Feasibility and risk assessment documented.
7. [x] System architecture (text only, no diagrams) documented.
8. [x] Testing strategy documented.
9. [ ] Final Phase 1 documentation review and Gate 1 baseline recording.
10. [ ] Gate 1 — Documentation Approval.

### Phase 2 — System Architecture (Preliminary analysis permitted before Gate 1; formal progression requires Gate 1 approval)

Preliminary architecture analysis and documentation preparation may proceed before Gate 1 approval. Formal architecture approval and progression into the approved architecture phase require Gate 1 approval. Open scientific research gaps must be recorded as architecture constraints.

1. [ ] Application architecture and module boundaries design.
2. [ ] SPH and Delft3D FM integration design.
3. [ ] GIS, data processing, simulation execution design.
4. [ ] Visualization and SHP/KML export design.
5. [ ] Architecture diagrams and interface specifications.
6. [ ] Gate 2 — System Architecture Approval.

### Phase 3 — Application Development (Not Started — Production implementation blocked by Gate 2)

No production application implementation may begin before Gate 2 approval. Documentation corrections, research, architecture analysis, and non-production feasibility investigation may continue. Development must follow the approved architecture.

1. [ ] Data ingestion and provenance tagging implementation.
2. [ ] GIS pre-processing implementation.
3. [ ] DualSPHysics SPH engine integration (CPU).
4. [ ] Delft3D FM engine integration (CPU).
5. [ ] Post-processing and SHP/KML export implementation.
6. [ ] Validation and reporting implementation.
7. [ ] Desktop GUI implementation.
8. [ ] Unit and integration test implementation.

### Phase 4 — Scientific Evidence Acquisition (In Parallel)

1. [ ] Confirm the existing Mettur DEM file location and file integrity.
2. [ ] Record the Mettur DEM source, product/version, resolution, acquisition information, and provenance.
3. [ ] Verify the Mettur DEM horizontal CRS and vertical datum using actual metadata.
4. [ ] Assess Mettur DEM suitability and limitations for the intended hydraulic modelling.
5. [ ] Verify Mettur Dam and Cauvery River bathymetry availability (surveyed or interpolated).
6. [ ] Confirm horizontal CRS and vertical datum for all elevation datasets (including bathymetry and cross-sections).
7. [ ] Record DualSPHysics installed version, executable path, licence terms, CPU benchmark runtime, memory usage.
8. [ ] Record Delft3D FM installed version, applicable license terms, benchmark results.
9. [ ] Justify breach parameters and boundary conditions (evidence required).
10. [ ] Verify independent validation data (surveyed high-water marks, gauge readings, or satellite-derived flood extents).
11. [ ] Verify Mettur Dam location coordinates and site/reservoir characteristics from authoritative sources.
12. [ ] Verify availability and provenance of Cauvery River cross-sections downstream of Mettur Dam.
13. [ ] Verify availability and provenance of Mettur Dam geometry/as-built evidence.
14. [ ] Review and document dam-break, SPH, Delft3D FM and Cauvery/Mettur methodology literature.
15. [ ] Source and document Manning's n roughness values for the Cauvery River.
16. [ ] Verify availability and provenance of satellite imagery and land-use data.
17. [ ] Establish sensitivity-analysis and idealised test-case methodology; establish scientifically justified calibration and validation thresholds after evidence is available.

### Phase 5 — Scientific Simulation and Validation (Not Started — Blocked by Gate 3)

1. [ ] Gate 3 — Scientific Simulation Approval.
2. [ ] Run SPH and Delft3D FM simulations on Mettur Dam–Cauvery reach.
3. [ ] Perform mass conservation and cross-model comparison.
4. [ ] Compute error metrics against real observations (if available).
5. [ ] Generate validation reports documenting assumptions, data sources, and uncertainty.
6. [ ] Produce inundation maps, flood depth rasters, velocity vectors, arrival-time contours.
7. [ ] Export results to SHP and KML.

---

**Note:** Environment preparation work completed before documentation began: Mettur DEM download/inspection, QGIS and GDAL installation reported completed; exact versions and supporting verification evidence pending, DualSPHysics installation with benchmark example reported, Delft3D installation with example simulation reported. Current work performed: Git repository initialization, folder structure creation, AGENTS.md creation and updates, Phase 1 documentation drafting, Python application foundation (`core`, `cli`, `data`, `preprocessing`, engine availability detectors), and unit tests. Evidence still to be recorded: QGIS and GDAL exact versions and supporting verification evidence; installed DualSPHysics version, executable path, CPU benchmark runtime, memory usage; installed Delft3D FM version, applicable license terms, benchmark results. No real-world Mettur Dam–Cauvery scientific simulation has been run. This AGENTS.md is the governing document for all future work.