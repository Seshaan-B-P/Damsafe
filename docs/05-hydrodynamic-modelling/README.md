# DamSafe — Hydrodynamic Modelling Specification

**SIH Problem ID:** SIH26161  
**Demonstration Location:** Mettur Dam – Cauvery River, Tamil Nadu, India  
**Document Status:** Draft (v0.1)  
**Classification:** Genuine hydrodynamic modelling requirements; no ML-only substitution

---

## 1. Purpose

This document specifies the hydrodynamic modelling approach for DamSafe. It defines the roles of DualSPHysics (SPH) and Delft3d FM (mesh-based hydrodynamics), scientific assumptions, limitations, and validation requirements. All modelling is genuine physics-based simulation — no machine-learning-only prediction system is used.

---

## 2. Modelling Philosophy

### 2.1 Genuine Hydrodynamic Modelling (Non-Negotiable)

| Principle | Requirement |
|-----------|-------------|
| Real physics solvers | DualSPHysics (SPH) and Delft3d FM (flexible mesh) are genuine hydrodynamic solvers |
| No ML-only substitution | SPH and Delft3d FM are never replaced by machine-learning prediction systems |
| No fabricated results | All outputs come from real simulations or clearly labelled inputs |
| Reproducibility | Same inputs + same software versions produce identical outputs |

### 2.2 Why Two Solvers?

SPH and mesh-based hydrodynamics have complementary strengths. Using both provides cross-validation of inundation results.

| Aspect | DualSPHysics (SPH) | Delft3d FM (Flexible Mesh) |
|--------|-------------------|----------------------------|
| Method | Particle-based (Lagrangian) | Mesh-based (Eulerian) |
| Strength | Complex free-surface behaviour, dry-bed wetting, near-field wave propagation | Reach-scale river routing, water-level computation |
| Primary role | Near-field dam-break wave propagation immediately downstream of dam | Reach-scale routing and cross-validation |
| Output type | Particle data (position, depth, velocity, pressure) | Mesh data (water level, depth, velocity on nodes/cells) |
| Execution | CPU-only | CPU-only |
| Concurrency | Runs sequentially with Delft3d FM (never concurrently) | Runs sequentially with SPH (never concurrently) |

---

## 3. DualSPHysics — SPH Module

### 3.1 Purpose

DualSPHysics provides the Smoothed Particle Hydrodynamics solver for dam-break wave propagation, flooding, and dry-bed wetting.

### 3.2 Responsibilities

| Responsibility | Description |
|----------------|-------------|
| Near-field wave propagation | Models the initial dam-break wave immediately downstream of Mettur Dam |
| Free-surface behaviour | Captures complex water surface dynamics during breach and flooding |
| Dry-bed wetting | Models water advancing over initially dry riverbed |
| Inundation mapping | Produces flood extent, depth, and velocity maps for the near-field reach |

### 3.3 Inputs

| Input | Source | Provenance | Status |
|-------|--------|------------|--------|
| SPH boundary particles | Dam geometry + DEM | NEEDS RESEARCH | Not generated |
| SPH fluid particles | Reservoir volume | NEEDS RESEARCH | Not generated |
| Particle spacing | To be determined by benchmarking | NEEDS RESEARCH | Not set |
| Smoothing length | To be determined by benchmarking | NEEDS RESEARCH | Not set |

### 3.4 Constraints

| Constraint | Value | Source |
|------------|-------|--------|
| Execution mode | CPU-only (no CUDA) | AGENTS.md §4 |
| Particle count limit | No predefined limit; establish via benchmarking | AGENTS.md §4 |
| Windows executable | Installation to verify (per AGENTS.md §4) | Verify version and path |
| Benchmark required | CPU runtime and memory usage on i3-1125G4, 8 GB RAM | NEEDS RESEARCH |

### 3.5 Scientific Rules

| Rule | Description |
|------|-------------|
| SR-01 | Results must not be smoothed, faked, or replaced by ML predictions |
| SR-02 | Resolution (particle spacing, smoothing length) must be documented and justified for the Mettur Dam reach |
| SR-03 | Mass conservation must be verified |
| SR-04 | Dry-bed treatment must be verified |

---

## 4. Delft3d FM — Mesh-Based Module

### 4.1 Purpose

Delft3d FM provides flexible mesh hydrodynamics for 1D/2D river flow, used as a cross-check and complementary model to SPH.

### 4.2 Responsibilities

| Responsibility | Description |
|----------------|-------------|
| Reach-scale river routing | Models unsteady flow along the Cauvery River reach downstream of Mettur Dam |
| Water-level computation | Computes water levels at mesh nodes/cells |
| Inundation extent cross-validation | Compares flood extent against SPH results |
| Longer-reach simulations | Only where memory benchmarks confirm feasibility on 8 GB RAM |

### 4.3 Inputs

| Input | Source | Provenance | Status |
|-------|--------|------------|--------|
| Flexible mesh | Generated from Cauvery River reach | NEEDS RESEARCH | Not generated |
| Bathymetry | Surveyed or interpolated sources | NEEDS RESEARCH | Not verified available |
| Manning's n (roughness) | Literature or field data | NEEDS RESEARCH | Not sourced |
| Dam-break boundary condition | Dam geometry + breach parameters | NEEDS RESEARCH | Not defined |

### 4.4 Constraints

| Constraint | Value | Source |
|------------|-------|--------|
| Execution mode | CPU-only (no GPU) | AGENTS.md §5 |
| Licensing | Simulation engines under AGPL/GPL/LGPL as applicable; GUI/binary terms may differ | AGENTS.md §5 |
| Windows installation | Installation and example simulation reported (per AGENTS.md); not a validated project benchmark | Verify version, license and benchmark evidence |
| Memory limit | Mesh resolution must suit 8 GB RAM | AGENTS.md §5 |
| Concurrency | Runs sequentially with SPH | AGENTS.md §5 |

### 4.5 Scientific Rules

| Rule | Description |
|------|-------------|
| SR-01 | Results are genuine hydrodynamic output, not ML predictions |
| SR-02 | Bathymetry must come from surveyed or clearly interpolated sources, tagged with provenance |
| SR-03 | Manning's n values must be sourced from literature or field data and documented |

---

## 5. Data Flow Between Modules

```
Pre-processing/GIS
       │
       ├──► SPH particle setup ───► DualSPHysics ───► SPH particle output ───┐
       │                                                                     │
       └──► Delft3d FM flexible mesh ───► Delft3d FM ───► Mesh output ───────┼──► Post-processing & Validation
                                                                            │
       ◄──────────────────────────────────── Cross-validation ◄──────────────┘
```

**Execution order:** SPH and Delft3d FM run sequentially. Outputs from both are compared in the validation module.

---

## 6. Scientific Assumptions

The following assumptions are proposed and must be documented and justified before modelling:

| # | Assumption | Type | Status | Justification Required |
|---|------------|------|--------|----------------------|
| A-01 | UTM zone 43N (EPSG:32643) is appropriate for Mettur Dam | Proposed | NEEDS RESEARCH | Mettur at ~77.7°E is at zone edge |
| A-02 | Vertical datum of DEM matches vertical datum of bathymetry | Proposed | NEEDS RESEARCH | Vertical datum not verified for any dataset |
| A-03 | Manning's n values from literature are applicable to Cauvery River | Proposed | NEEDS RESEARCH | River-specific values not sourced |
| A-04 | Dam breach parameters (breach width, formation time) | Proposed | NEEDS RESEARCH | Not defined |
| A-05 | Particle spacing and smoothing length are adequate for the reach | Proposed | NEEDS RESEARCH | Must be established via benchmarking |
| A-06 | Mesh resolution is adequate for reach-scale routing | Proposed | NEEDS RESEARCH | Must be established via benchmarking |
| A-07 | CPU-only execution produces acceptable runtime for demonstration | Proposed | NEEDS RESEARCH | Must be benchmarked on i3-1125G4 |

---

## 7. Limitations

| # | Limitation | Impact | Mitigation |
|---|------------|--------|------------|
| L-01 | 8 GB RAM limits particle count and mesh resolution | May restrict simulation resolution | Benchmark before setting limits; use coarser resolution if needed |
| L-02 | No CUDA GPU | Slower simulation runtime than GPU-accelerated execution | Accept longer runtimes; use smaller test cases during development |
| L-03 | Dual-core Intel i3-1125G4 | Limited parallel processing capacity | Sequential execution; profile memory early |
| L-04 | Bathymetry availability unverified | May limit model accuracy downstream of dam | NEEDS RESEARCH; use interpolated bathymetry with provenance tag if surveyed unavailable |
| L-05 | No validation data verified | Cannot compute error metrics against real observations | NEEDS RESEARCH; document absence of validation data |
| L-06 | GUI framework not selected | Visualisation approach undecided | Defer decision until mapping requirements evaluated |

---

## 8. Validation, Calibration, and Sensitivity Analysis

### 8.1 Validation Hierarchy

| Level | Validation Type | Method | Status |
|-------|----------------|--------|--------|
| V-01 | Mass conservation | Water volume in ≈ water volume out + stored | Planned for SPH and Delft3d FM |
| V-02 | Cross-model comparison | SPH inundation extent vs Delft3d FM inundation extent on a common controlled benchmark | Planned; requires consistent initial and boundary conditions, comparable physical domains, documented model-resolution differences, documented spatial and temporal differences, and defined comparison metrics; differences must be explainable |
| V-03 | Observed data comparison | Compare against surveyed high-water marks, gauge readings, or satellite-derived flood extents | NEEDS RESEARCH — no validation data verified |
| V-04 | Error metrics | RMSE, Nash–Sutcliffe efficiency, bias — only against real observations | NEEDS RESEARCH — depends on V-03 |

**Controlled comparison rule:** SPH and Delft3d FM results must be compared using a common controlled benchmark with consistent initial and boundary conditions, comparable physical domains, documented model-resolution differences, documented spatial and temporal differences, and clearly defined comparison metrics. SPH inundation extent and Delft3d FM inundation extent should be broadly consistent; differences must be explainable. Unrelated model runs cannot establish model agreement or validation (`AGENTS.md` §7).

### 8.2 Calibration

No numerical calibration or validation threshold has been scientifically approved. Threshold selection is formally deferred in Testing Strategy (`docs/08-testing/README.md`) §6.3. The numerical values below are retained only as unadopted illustrative proposals; they are not acceptance criteria and must not be used to pass or fail calibration or validation.

| Aspect | Approach | Status | Illustrative Unadopted Proposals (Not Acceptance Criteria) |
|--------|----------|--------|------------------------------------------------------------|
| Manning's n | Adjust within literature ranges | NEEDS RESEARCH — no calibration data verified | Illustrative only, not adopted: NSE > 0.5 / > 0.7 (requires observed data) |
| Breach parameters | Adjust within physically plausible ranges | NEEDS RESEARCH — breach parameters not defined | Illustrative only, not adopted: simulated peak arrival time within observed range (requires observed data) |
| Particle/mesh resolution | Adjust based on benchmarking | NEEDS RESEARCH — benchmark evidence not recorded | Illustrative only, not adopted: mass conservation error < 5% |

**Rule:** Calibration is only performed against real observations. No calibration against fabricated data. The values in the right-hand column are unadopted illustrative proposals only, not confirmed or approved thresholds; any future threshold selection must follow Testing Strategy §6.3 and requires scientific justification against observed data if/when available.

### 8.3 Sensitivity Analysis

| Parameter | Sensitivity Test | Status |
|-----------|------------------|--------|
| Particle spacing | Vary spacing; observe effect on inundation extent | NEEDS RESEARCH |
| Smoothing length | Vary smoothing length; observe effect on wave propagation | NEEDS RESEARCH |
| Mesh resolution | Vary mesh density; observe effect on water levels | NEEDS RESEARCH |
| Manning's n | Vary roughness; observe effect on flood extent | NEEDS RESEARCH |
| Breach parameters | Vary breach width/formation time; observe effect on peak flow | NEEDS RESEARCH |

### 8.4 Validation Integrity Rules

| Rule | Description |
|------|-------------|
| VAL-01 | Error metrics computed only against real observations |
| VAL-02 | If no observed data exists, state this clearly; do not invent measurements |
| VAL-03 | Simulated outputs are never labelled as surveyed |
| VAL-04 | Cross-model differences must be explainable, not dismissed |
| VAL-05 | All assumptions used in validation must be documented |

---

## 9. Software and Version Inventory (To Be Recorded)

| Software | Version | Executable Path | License | Benchmark Runtime | Memory Usage |
|----------|---------|-----------------|---------|-------------------|--------------|
| DualSPHysics | NEEDS RESEARCH | NEEDS RESEARCH | NEEDS RESEARCH | NEEDS RESEARCH | NEEDS RESEARCH |
| Delft3d FM | NEEDS RESEARCH | NEEDS RESEARCH | NEEDS RESEARCH | NEEDS RESEARCH | NEEDS RESEARCH |
| Python | NEEDS RESEARCH | — | — | — | — |
| GDAL | NEEDS RESEARCH | — | — | — | — |

**Note:** This inventory must be completed before simulation work begins (AGENTS.md §4 and §5 require recording installation and benchmark details).

---

## 10. Unresolved Questions (NEEDS RESEARCH)

| Question | Status |
|----------|--------|
| What is the maximum feasible SPH particle count on 8 GB RAM? | NEEDS RESEARCH — benchmark required |
| What is the maximum feasible Delft3d FM mesh resolution on 8 GB RAM? | NEEDS RESEARCH — benchmark required |
| Are surveyed high-water marks available for the Cauvery River at Mettur? | NEEDS RESEARCH |
| Is Cauvery River bathymetry available downstream of Mettur Dam? | NEEDS RESEARCH |
| What Manning's n values are appropriate for the Cauvery River? | NEEDS RESEARCH |
| What breach parameters (width, formation time) apply to Mettur Dam? | NEEDS RESEARCH |

---

**Next document:** `docs/06-feasibility-and-risk/README.md` — Feasibility and Risk Assessment