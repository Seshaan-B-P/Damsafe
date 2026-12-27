# DamSafe — Testing Strategy

**SIH Problem ID:** SIH26161  
**Demonstration Location:** Mettur Dam – Cauvery River, Tamil Nadu, India  
**Document Status:** Draft (v0.1)  
**Classification:** Test strategy; no fabricated measurements

---

## 1. Purpose

This document defines the testing strategy for DamSafe Phase 1. It covers unit testing, integration testing, validation testing, and sensitivity analysis. No tests fabricate measurements or simulation results.

---

## 2. Testing Principles

| Principle | Description |
|-----------|-------------|
| No fabricated data | No tests invent measurements, hydraulic data, or simulation results |
| Synthetic test cases only | Unit and integration tests use synthetic or publicly documented idealised cases |
| Real observations only | Validation metrics computed only against real observed data |
| Hardware-appropriate | Tests must run on the target hardware (8 GB RAM, integrated graphics) within reasonable time |
| Modular | Each module tested in isolation where possible |

---

## 3. Unit Tests

### 3.1 Test Areas

| Test Area | Description | Example Tests |
|-----------|-------------|---------------|
| DEM reprojection | Verify CRS transformation correctness | Reproject sample DEM from source CRS to target CRS |
| CRS handling | Verify CRS metadata preservation | Check that output datasets carry correct horizontal CRS and vertical datum |
| SHP/KML export | Verify export functionality | Export sample vector layer to Shapefile and KML |
| Raster math | Verify raster operations | DEM clipping, resampling, slope calculation |
| Input validation | Verify file format and provenance validation | Reject files with missing provenance tags |
| Provenance tagging | Verify all datasets carry provenance tags | Check that every input has exactly one of: surveyed, estimated, interpolated |

### 3.2 Test Framework

| Item | Choice | Status |
|------|--------|--------|
| Test framework | pytest | Proposed (AGENTS.md §3) |
| Test location | `tests/unit/` | Unit tests implemented for core, CLI, metadata, registry, DEM inspection, and preprocessing |
| Test data | Synthetic or idealised | Synthetic or idealised only; no real dataset verified for tests |

### 3.3 Unit Test Rules

| Rule | Description |
|------|-------------|
| UT-01 | No test fabricates measurements or hydraulic data |
| UT-02 | Tests use synthetic or publicly documented idealised test cases only |
| UT-03 | Each test verifies one responsibility |
| UT-04 | Tests must run on the target hardware within reasonable time |

---

## 4. Integration Tests

### 4.1 Test Areas

| Test Area | Description | Status |
|-----------|-------------|--------|
| Small DualSPHysics case (CPU) | End-to-end SPH simulation on idealised test case | NEEDS RESEARCH — project-specific target-hardware integration benchmark and runtime/memory evidence pending; previously reported installation benchmark example is not a validated project benchmark |
| Small Delft3d FM case (CPU) | End-to-end Delft3d FM simulation on idealised test case | NEEDS RESEARCH — project-specific target-hardware integration benchmark and runtime/memory evidence pending; previously reported example simulation is not a validated project benchmark |
| End-to-end data flow | DEM → inundation map through all modules | NEEDS RESEARCH — no code written yet |

### 4.2 Integration Test Rules

| Rule | Description |
|------|-------------|
| IT-01 | Integration tests run on the target hardware (8 GB RAM, integrated graphics) |
| IT-02 | SPH and Delft3d FM integration tests run sequentially (never concurrently) |
| IT-03 | No test fabricates simulation results |
| IT-04 | Idealised test cases used; no real Mettur Dam data required |

---

## 5. Validation Testing

### 5.1 Validation Hierarchy

| Level | Test Type | Method | Status |
|-------|-----------|--------|--------|
| V-01 | Mass conservation | Water volume in ≈ water volume out + stored | Planned for SPH and Delft3d FM |
| V-02 | Cross-model comparison | SPH inundation extent vs Delft3d FM inundation extent on a common controlled benchmark | Planned; requires consistent initial and boundary conditions, comparable physical domains, documented model-resolution differences, documented spatial and temporal differences, and defined comparison metrics; differences must be explainable |
| V-03 | Observed data comparison | Compare against surveyed high-water marks, gauge readings, or satellite-derived flood extents | NEEDS RESEARCH — no validation data verified |
| V-04 | Error metrics | RMSE, Nash–Sutcliffe efficiency, bias — only against real observations | NEEDS RESEARCH — depends on V-03 |

**Controlled comparison rule:** SPH and Delft3d FM results must be compared using a common controlled benchmark with consistent initial and boundary conditions, comparable physical domains, documented model-resolution differences, documented spatial and temporal differences, and clearly defined comparison metrics. Differences must be explainable. Unrelated model runs cannot establish model agreement or validation (`AGENTS.md` §7; Hydrodynamic Modelling Specification §8.1).

### 5.2 Validation Integrity Rules

| Rule | Description |
|------|-------------|
| VAL-01 | Error metrics computed only against real observations |
| VAL-02 | If no observed data exists, state this clearly; do not invent measurements |
| VAL-03 | Simulated outputs never labelled as surveyed |
| VAL-04 | Cross-model differences must be explainable |
| VAL-05 | All assumptions used in validation documented |

---

## 6. Calibration and Sensitivity Analysis

### 6.1 Calibration

| Parameter | Source | Calibration Approach | Status |
|-----------|--------|---------------------|--------|
| Manning's n | Literature or field data | Adjust within literature ranges | NEEDS RESEARCH — no data sourced |
| Breach parameters | Physically plausible ranges | Adjust breach width/formation time | NEEDS RESEARCH — not defined |
| Particle/mesh resolution | Benchmarking results | Adjust based on memory/performance | NEEDS RESEARCH — project-specific target-hardware benchmarks and runtime/memory evidence pending |

**Rule:** Calibration only against real observations. No calibration against fabricated data.

### 6.2 Sensitivity Analysis

| Parameter | Test Method | Status |
|-----------|-------------|--------|
| Particle spacing | Vary spacing; observe inundation extent effect | NEEDS RESEARCH |
| Smoothing length | Vary smoothing length; observe wave propagation effect | NEEDS RESEARCH |
| Mesh resolution | Vary mesh density; observe water level effect | NEEDS RESEARCH |
| Manning's n | Vary roughness; observe flood extent effect | NEEDS RESEARCH |
| Breach width | Vary breach width; observe peak flow effect | NEEDS RESEARCH |
| Breach formation time | Vary formation time; observe hydrograph effect | NEEDS RESEARCH |

<a id="threshold-deferral"></a>
### 6.3 Formal Deferral of Calibration and Validation Threshold Selection

**Traceability:** This is the existing five-field formal deferral record for evidence gap E-16 and research gap RG-14 (`docs/03-research/README.md` §5.1). It is maintained here rather than duplicated as an FD-E record; the evidence register in `docs/DOCUMENT-STATUS-REGISTER.md` links to this section.

No scientifically justified numerical calibration or validation acceptance thresholds (for example, mass-conservation tolerance or Nash–Sutcliffe efficiency threshold) are established at this stage. No numerical calibration or validation threshold has been scientifically approved. Threshold selection is formally deferred.

The numerical values in Hydrodynamic Modelling Specification (`docs/05-hydrodynamic-modelling/README.md`) §8.2 are unadopted illustrative proposals only, not acceptance criteria, and are subject to this formal deferral.

| Deferral field | Record |
|----------------|--------|
| Reason for deferral | Setting numeric thresholds without observed validation data and target-hardware benchmarks would be unsupported; §9 records mass-conservation tolerance and Nash–Sutcliffe threshold as NEEDS RESEARCH. |
| Current evidence status | No independent observed validation dataset has been verified (E-08); no calibrated model, target-hardware benchmark verification, or threshold evidence is recorded. The reported installation benchmark example is not a validated project benchmark. |
| Project impact | Quantitative calibration acceptance and validation pass/fail criteria cannot be finalised before Gate 3; the qualitative validation rules and observation-only metrics in §5–§6 remain in force. |
| Planned resolution stage | Phase 4 — Scientific Evidence Acquisition (`AGENTS.md` §11 item 17: establish calibration/validation thresholds after evidence is available) and Gate 3 — Scientific Simulation Approval, after real observations and benchmark evidence are obtained. |
| Responsible owner | None assigned. Assignment responsibility: project governance; planned assignment stage: Phase 2 architecture planning. |

No calibration or validation claim may rely on fabricated data. All scientific validation remains dependent on real observations (§5.2 VAL-01 and VAL-02; §6.1 rule). No numerical threshold in Hydrodynamic Modelling Specification §8.2 or elsewhere is an approved acceptance criterion.

---

## 7. Test Data Management

### 7.1 Test Fixtures

| Fixture Type | Allowed in Git? | Notes |
|--------------|-----------------|-------|
| Small synthetic DEM | Yes | Idealised test cases |
| Test configuration files | Yes | YAML, JSON, INI configs |
| Large test datasets | No | Ignored by `.gitignore` (`.zip`, `.tar.gz`, `.dat`, etc.) |
| Temporary test artifacts | No | Ignored by `.gitignore` (`.tmp`, `.bak`, `.out`, etc.) |

### 7.2 Test Data Location

- Small synthetic test fixtures: `tests/fixtures/` (version-controlled)
- Large or temporary test artifacts: `tests/fixtures/` (ignored by `.gitignore` patterns)
- Test outputs: Not tracked in Git

---

## 8. Test Execution Constraints

| Constraint | Value | Reason |
|------------|-------|--------|
| RAM limit | 8 GB | Target hardware constraint |
| CPU-only | No CUDA | No GPU available |
| Sequential engines | SPH and Delft3d FM never concurrent | 8 GB RAM limit |
| Reasonable runtime | Tests must complete in reasonable time | Development efficiency |
| Integrated graphics | Lightweight visualisation only | No heavy 3D rendering |

---

## 9. Unresolved Questions (NEEDS RESEARCH)

| Question | Status |
|----------|--------|
| What synthetic test cases are appropriate for SPH dam-break validation? | NEEDS RESEARCH |
| What idealised test cases exist for Delft3d FM? | NEEDS RESEARCH |
| What tolerance is acceptable for mass conservation? | NEEDS RESEARCH — formally deferred (see §6.3) |
| What Nash–Sutcliffe efficiency threshold indicates acceptable validation? | NEEDS RESEARCH — depends on available observed data; formally deferred (see §6.3) |
| How long should integration tests take on the target hardware? | NEEDS RESEARCH — project-specific target-hardware benchmark evidence pending |

Calibration and validation threshold selection is formally deferred as recorded in §6.3; these questions remain open until real observations and target-hardware benchmarks are available.

---

## 10. Test Documentation

| Document | Location | Status |
|----------|----------|--------|
| Unit test cases | `tests/unit/` | Implemented (foundation coverage; GIS tests skip individually when optional deps are absent) |
| Integration test cases | `tests/integration/` | Not yet written |
| Test fixtures | `tests/fixtures/` | Synthetic fixture `synthetic_dem.asc` present |
| Validation report template | Not yet created | NEEDS RESEARCH |

---

**End of Phase 1 Testing Strategy.**

---

**Next step:** Review all Phase 1 documents against AGENTS.md and the SIH26161 problem statement. Update the Document Status Register to reflect review outcomes.