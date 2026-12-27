# DamSafe — System Architecture

**SIH Problem ID:** SIH26161  
**Demonstration Location:** Mettur Dam – Cauvery River, Tamil Nadu, India  
**Document Status:** Draft (v0.1)  
**Classification:** High-level architecture (text only); no diagrams yet; does not modify AGENTS.md

---

## 1. Purpose

This document describes the high-level system architecture for DamSafe. It is a textual description only — no architecture diagrams are created in Phase 1. This document does not modify or replace AGENTS.md; AGENTS.md remains the governing technical document.

---

## 2. Architectural Principles

| Principle | Description |
|-----------|-------------|
| Single responsibility | Each module has one responsibility and communicates through well-defined data contracts |
| Modular | Modules can be developed, tested, and maintained independently |
| Testable | Code is organised to support unit and integration testing |
| CPU-only | All hydrodynamic engines run in CPU mode; no CUDA dependency |
| Sequential execution | SPH and Delft3d FM never run concurrently (8 GB RAM limit) |
| Data provenance | Every dataset carries provenance tag: surveyed / estimated / interpolated |
| Raw data preservation | Raw datasets never modified; preprocessing writes to `data/processed/` |

---

## 3. Module Overview

The system is organised into six logical modules:

| Module | Responsibility | Key Outputs |
|--------|----------------|-------------|
| Data Ingestion | Import DEM, river cross-section, dam geometry, land-use data; tag provenance; validate CRS | Validated, provenance-tagged inputs |
| Pre-processing / GIS | Reproject data; generate SPH particle setup and Delft3d FM flexible mesh; export SHP/KML | CRS-standardised data, computational meshes |
| SPH Engine (DualSPHysics) | Near-field dam-break wave propagation, free-surface behaviour, dry-bed wetting, inundation mapping | Particle-based depth, velocity, free-surface elevation |
| Delft3d FM Engine | Reach-scale river routing, water-level and inundation-extent cross-validation | Mesh-based water level, depth, velocity |
| Post-processing & Visualisation | Inundation maps, flood depth rasters, velocity vectors, arrival-time contours; SHP/KML export | Visualisation-ready outputs |
| Validation & Reporting | Mass conservation, cross-model comparison, error metrics vs real observations | Validation reports |

---

## 4. Module Responsibilities (Detailed)

### 4.1 Data Ingestion Module

**Responsibility:** Import and validate all input data.

**Inputs:**
- DEM files (SRTM, ASTER GDEM, Cartosat-1, or surveyed LiDAR)
- River cross-section data
- Dam geometry data
- Land-use data

**Processing:**
- Tag every input with provenance: `surveyed`, `estimated`, or `interpolated`
- Validate file formats
- Validate coordinate reference systems (CRS)
- Record horizontal CRS and vertical datum metadata

**Outputs:** Provenance-tagged, validated input datasets

**Constraints:** Never modifies raw files; writes preprocessed copies to `data/processed/`

### 4.2 Pre-processing / GIS Module

**Responsibility:** Prepare data for hydrodynamic modelling.

**Processing:**
- Reproject all data to a common horizontal CRS (default candidate: UTM zone 43N / EPSG:32643; verify per dataset)
- Record and preserve vertical datum metadata for every elevation dataset
- Resample DEM
- Clip to watershed boundary
- Derive flow direction and slope
- Generate SPH particle setup (boundary and fluid particles)
- Generate Delft3d FM flexible mesh
- Export vector layers to SHP and KML

**Outputs:** CRS-standardised DEM, SPH particle setup, Delft3d FM flexible mesh

### 4.3 SPH Engine Module (DualSPHysics)

**Responsibility:** Near-field dam-break wave propagation and inundation modelling.

**Processing:**
- Runs DualSPHysics SPH simulation in CPU mode
- Models dam-break wave propagation, complex free-surface behaviour, dry-bed wetting
- Outputs particle-based water depth, velocity, and free-surface elevation

**Outputs:** Particle data (position, depth, velocity, pressure)

**Constraints:**
- CPU-only execution (no CUDA)
- Runs sequentially with Delft3d FM (never concurrently)
- No predefined particle limit; established via benchmarking

### 4.4 Delft3d FM Engine Module

**Responsibility:** Reach-scale river routing and cross-validation.

**Processing:**
- Runs Delft3d FM flexible mesh hydrodynamics in CPU mode
- Simulates unsteady flow with dam-break boundary condition
- Models reach-scale river routing along the Cauvery River reach

**Outputs:** Mesh-based water level, depth, velocity

**Constraints:**
- CPU-only execution (no GPU)
- Runs sequentially with SPH (never concurrently)
- Memory-conscious; mesh resolution must suit 8 GB RAM
- Licensing: simulation engines under AGPL/GPL/LGPL as applicable; GUI/binary terms may differ

### 4.5 Post-processing & Visualisation Module

**Responsibility:** Convert simulation outputs to visualisation-ready products.

**Processing:**
- Reads SPH particle output and Delft3d FM mesh output
- Generates inundation maps
- Generates flood depth rasters
- Generates velocity vectors
- Generates arrival-time contours
- Produces comparison plots between SPH and Delft3d FM results
- Exports results to SHP and KML

**Outputs:** Inundation maps, depth rasters, velocity vectors, arrival-time contours, SHP/KML exports

### 4.6 Validation & Reporting Module

**Responsibility:** Verify simulation accuracy and document results.

**Processing:**
- Compares simulation outputs against observed data (if available)
- Computes error metrics (RMSE, Nash–Sutcliffe efficiency, bias) only against real observations
- Performs cross-model comparison (SPH vs Delft3d FM)
- Verifies mass conservation
- Documents assumptions, data sources, and uncertainty

**Outputs:** Validation reports

**Constraints:** Never fabricates results; never presents simulated data as surveyed

---

## 5. Data Flow (Text Description)

Data flows through the system as follows:

1. Raw data enters the **Data Ingestion** module, where it is validated and provenance-tagged.
2. Validated data passes to the **Pre-processing / GIS** module, where it is reprojected, clipped, and converted into computational representations (SPH particle setup, Delft3d FM flexible mesh).
3. The SPH particle setup goes to the **SPH Engine**, which runs the dam-break simulation and outputs particle data.
4. The Delft3d FM flexible mesh goes to the **Delft3d FM Engine**, which runs the reach-scale simulation and outputs mesh data.
5. Outputs from both engines go to **Post-processing & Visualisation**, which generates inundation maps, depth rasters, velocity vectors, and arrival-time contours, and exports to SHP/KML.
6. Outputs from both engines also go to **Validation & Reporting**, which performs cross-model comparison and, if observed data is available, computes error metrics.

**Execution constraint:** Steps 3 and 4 (SPH Engine and Delft3d FM Engine) run sequentially, never concurrently.

---

## 6. Technology Stack (Proposed)

| Layer | Choice | Status |
|-------|--------|--------|
| Language | Python 3.11+ | Proposed (AGENTS.md §3) |
| GUI | To be decided | Deferred (AGENTS.md §9 rule 5) |
| Numerical computing | NumPy, SciPy | Proposed |
| GIS / geospatial | GDAL, GeoPandas, Rasterio, Shapely, PyProj | Proposed |
| Plotting | Matplotlib | Proposed |
| SPH engine | DualSPHysics (CPU build) | Proposed |
| Hydrodynamic engine | Delft3d FM (CPU build) | Proposed |
| Data format | NetCDF / HDF5 / ASCII grids | Proposed |
| Export | ESRI Shapefile, KML/KMZ | Proposed |
| Testing | pytest | Proposed |
| Linting / formatting | ruff, black | Proposed |
| Type hints | Python typing + mypy | Proposed |
| Version control | Git | Proposed |

**Note:** Technology choices are proposed. Environment preparation reported DualSPHysics installation with a benchmark example, Delft3D installation with an example simulation, and QGIS and GDAL installation reported completed; exact versions and supporting verification evidence pending, and project-specific target-hardware benchmarks remain pending verification. Other stack items are proposed and not verified as installed.

---

## 7. Code Organisation (Proposed)

```
src/damsafe/
├── core/              # Core utilities, configuration, constants
├── data/              # Data access, ingestion, provenance management
├── preprocessing/     # GIS preprocessing, CRS handling, mesh generation
├── engines/
│   ├── dualsphysics/  # DualSPHysics integration
│   └── delft3d/       # Delft3d FM integration
├── postprocessing/    # Output processing, visualisation, SHP/KML export
├── validation/        # Validation, calibration, sensitivity analysis
└── export/            # SHP/KML export utilities
```

**Note:** `core/`, `data/`, `preprocessing/`, `cli.py`, and engine availability detectors (`engines/dualsphysics/detector.py`, `engines/delft3d/detector.py`) have initial foundation implementations. `postprocessing/`, `validation/`, and `export/` remain placeholders.

---

## 8. Hardware-Aware Design Decisions

| Decision | Rationale |
|----------|-----------|
| Sequential SPH + Delft3d FM execution | 8 GB RAM cannot support concurrent execution |
| CPU-only builds | No CUDA GPU available |
| Chunked/tiled DEM processing | Avoid loading multiple large rasters simultaneously |
| Lightweight 2D visualisation | Integrated graphics only; no heavy 3D rendering |
| Incremental disk I/O | Write outputs to disk incrementally; do not hold all time steps in memory |
| Small development simulations | Use idealised or reduced-reach test cases during development |

---

## 9. What Is Not in This Document

- No architecture diagrams (deferred to Phase 2)
- No detailed class diagrams
- No API specifications
- No database schema
- No deployment architecture
- No performance benchmarks (pending hardware verification)

---

## 10. Unresolved Questions (NEEDS RESEARCH)

| Question | Status |
|----------|--------|
| GUI framework selection | Deferred — pending mapping/visualization requirements evaluation |
| Specific Python package versions | Not yet selected |
| Exact SPH particle setup generation algorithm | Not yet designed |
| Exact Delft3d FM mesh generation algorithm | Not yet designed |
| Post-processing rasterisation method for SPH particles | Not yet designed |
| Validation report template format | Not yet designed |

---

**Next document:** `docs/08-testing/README.md` — Testing Strategy