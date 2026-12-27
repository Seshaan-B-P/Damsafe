# DamSafe — Feasibility and Risk Assessment

**SIH Problem ID:** SIH26161  
**Demonstration Location:** Mettur Dam – Cauvery River, Tamil Nadu, India  
**Document Status:** Draft (v0.1)  
**Classification:** Hardware constraints, feasibility analysis, risk register

---

## 1. Purpose

This document assesses the feasibility of executing DamSafe on the target hardware and identifies project risks. All hardware constraints are documented per AGENTS.md §9. No feasibility claims are made without benchmarking evidence.

---

## 2. Hardware Constraints (Confirmed)

| Attribute | Value | Source |
|-----------|-------|--------|
| Operating system | Windows 11 | AGENTS.md §9 |
| CPU | Intel i3-1125G4 (dual-core) | AGENTS.md §9 |
| RAM | 8 GB | AGENTS.md §9 |
| Graphics | Integrated graphics | AGENTS.md §9 |
| CUDA GPU | Not available | AGENTS.md §9 |
| Workflow | Desktop-first, single machine | AGENTS.md §9 |

---

## 3. Feasibility Analysis

### 3.1 CPU-Only Execution Feasibility

| Factor | Assessment | Evidence Required |
|--------|------------|-------------------|
| DualSPHysics CPU on Windows | AGENTS.md §4 requires verifying Windows CPU executable is installed | Verify version, path, and benchmark on i3-1125G4 |
| Delft3d FM CPU on Windows | AGENTS.md §5 requires confirming installation | Verify version, license, and benchmark on i3-1125G4 |
| Simulation runtime on dual-core i3 | Unknown — must be benchmarked | NEEDS RESEARCH |
| Memory usage on 8 GB RAM | Unknown — must be benchmarked | NEEDS RESEARCH |

**Finding:** Feasibility cannot be confirmed until benchmarks are completed on the target hardware.

### 3.2 Memory Feasibility (8 GB RAM)

| Factor | Assessment | Evidence Required |
|--------|------------|-------------------|
| SPH particle count limit | No predefined limit; must be established via benchmarking | NEEDS RESEARCH |
| Delft3d FM mesh resolution limit | Must suit 8 GB RAM; establish via benchmarking | NEEDS RESEARCH |
| Concurrent SPH + Delft3d FM | Not feasible — must run sequentially | AGENTS.md §9 (8 GB RAM limit) |
| Large DEM processing | Must use chunked/tiled processing | AGENTS.md §9 rule 3 |

**Finding:** Memory feasibility cannot be confirmed until benchmarks establish maximum feasible particle counts and mesh resolutions.

### 3.3 Graphics Feasibility

| Factor | Assessment | Evidence Required |
|--------|------------|-------------------|
| 3D visualisation | Not recommended — integrated graphics only | AGENTS.md §9 |
| 2D visualisation (matplotlib) | Feasible — lightweight | AGENTS.md §9 |
| GUI framework | Not yet selected; defer until visualization requirements evaluated | AGENTS.md §9 rule 5 |

**Finding:** 2D visualisation is feasible; 3D visualisation should be avoided.

---

## 4. Risk Register

| Risk ID | Risk | Likelihood | Impact | Severity | Mitigation | Status | Owner | Target Date |
|---------|------|------------|--------|----------|------------|--------|-------|-------------|
| R-01 | DualSPHysics Windows CPU build unavailable or poorly performing on dual-core i3 | Medium | High | High | Verify Windows executable early; benchmark before committing | Open | — | — |
| R-02 | Delft3d FM license terms incompatible with project | Medium | High | High | Confirm license terms; plan open-source alternative (GeoClaw, BASEMENT, TELEMAC-2D) | Open | — | — |
| R-03 | 8 GB RAM insufficient for useful simulation resolution | Medium | High | High | Benchmark early; use coarser resolution; process data in chunks | Open | — | — |
| R-04 | Mettur Dam bathymetry not available | High | High | High | NEEDS RESEARCH; use interpolated bathymetry with provenance tag if unavailable | Open | — | — |
| R-05 | No validation data (high-water marks, gauge readings) available | High | Medium | High | State clearly that no validation data exists; do not fabricate | Open | — | — |
| R-06 | Vertical datum mismatch between DEM and bathymetry | Medium | High | High | Record vertical datum for every dataset; resolve mismatches before modelling | Open | — | — |
| R-07 | GUI framework selection delays development | Low | Medium | Low | Defer decision; use lightweight 2D-first framework once selected | Open | — | — |
| R-08 | Simulation runtime too long for demonstration timeline | Medium | Medium | Medium | Use small test cases during development; run full reach only at milestones | Open | — | — |
| R-09 | CRS zone misidentification (Mettur at zone edge) | Medium | Medium | Medium | Verify correct UTM zone per dataset; document all reprojections | Open | — | — |
| R-10 | No academic literature reviewed for methodology | Low | Medium | Medium | Conduct literature review; record all sources with title, publisher, URL, access date | Open | — | — |

**Severity scale:** High = project-blocking; Medium = significant delay or rework; Low = manageable.

**R-08 benchmark clarification:** The missing benchmark evidence relevant to R-08 refers to project-specific target-hardware runtime and memory measurements on the target Intel i3-1125G4 / 8 GB RAM environment. It does not refer to the previously reported DualSPHysics installation benchmark example or Delft3D FM example simulation, which are not validated project benchmarks and do not establish target-hardware runtime or memory performance.

### 4.1 Risk Ownership and Timeline Assignment Status

The risk register contains `Owner` and `Target Date` columns, so the missing-column defect is resolved. No named owners or target dates have been assigned during Phase 1; all ten rows R-01 through R-10 remain `—` in both columns. The reasons, assignment responsibility and planned assignment stage are documented below without inventing owners or dates.

| Risk ID | Reason assignment unavailable | Assignment responsibility | Planned assignment stage |
|---------|-------------------------------|---------------------------|--------------------------|
| R-01 | DualSPHysics version, executable path, runtime and memory evidence not recorded; target-hardware benchmark not performed | Project governance (risk owner role to be designated) | Phase 2 planning after Gate 1 approval; evidence resolution before Gate 3 |
| R-02 | Delft3D FM licence terms and benchmark evidence not verified | Project governance (risk owner role to be designated) | Phase 2 planning after Gate 1 approval; evidence resolution before Gate 3 |
| R-03 | SPH particle-count and mesh-resolution benchmarks on 8 GB RAM not performed | Project governance (risk owner role to be designated) | Phase 2 planning after Gate 1 approval; evidence resolution before Gate 3 |
| R-04 | Cauvery River bathymetry availability not verified | Project governance (risk owner role to be designated) | Phase 2 planning after Gate 1 approval; evidence resolution before Gate 3 |
| R-05 | Independent observed validation data not verified | Project governance (risk owner role to be designated) | Phase 2 planning after Gate 1 approval; evidence resolution before Gate 3 |
| R-06 | Vertical datum metadata not verified for DEM, bathymetry and cross-sections | Project governance (risk owner role to be designated) | Phase 2 planning after Gate 1 approval; evidence resolution before Gate 3 |
| R-07 | GUI framework selection deferred until mapping and visualization requirements are evaluated (AGENTS.md §9 rule 5) | Project governance (risk owner role to be designated) | Phase 2 architecture planning |
| R-08 | Project-specific target-hardware simulation runtime and memory measurements not recorded (the previously reported installation examples are not project benchmarks); no schedule basis recorded | Project governance (risk owner role to be designated) | Phase 2 planning after Gate 1 approval; evidence resolution before Gate 3 |
| R-09 | Horizontal CRS of elevation datasets not verified | Project governance (risk owner role to be designated) | Phase 2 planning after Gate 1 approval; evidence resolution before Gate 3 |
| R-10 | Literature review and source citations for methodology not documented as complete | Project governance (risk owner role to be designated) | Phase 2 planning after Gate 1 approval; evidence resolution before Gate 3 |

---

## 5. Risk Assumptions

| # | Assumption | Status |
|---|------------|--------|
| RA-01 | DualSPHysics Windows CPU executable installation to verify | Per AGENTS.md §4 — verify |
| RA-02 | Delft3d FM installation to verify | Per AGENTS.md §5 — verify |
| RA-03 | Simulation benchmarks can be completed on the target hardware | NEEDS RESEARCH |
| RA-04 | An open-source mesh-based alternative exists if Delft3d FM licensing fails | NEEDS RESEARCH (GeoClaw, BASEMENT, TELEMAC-2D proposed) |

---

## 6. Feasibility Gates (Go/No-Go Criteria)

| Gate | Criterion | Status |
|------|-----------|--------|
| G-01 | DualSPHysics Windows CPU executable verified on this machine | Pending — NEEDS RESEARCH |
| G-02 | Delft3d FM license terms confirmed acceptable | Pending — NEEDS RESEARCH |
| G-03 | Maximum feasible SPH particle count established via benchmark | Pending — NEEDS RESEARCH |
| G-04 | Maximum feasible Delft3d FM mesh resolution established via benchmark | Pending — NEEDS RESEARCH |
| G-05 | At least one DEM source verified for Mettur Dam–Cauvery reach | Pending — NEEDS RESEARCH |
| G-06 | Bathymetry availability confirmed (surveyed or interpolated) | Pending — NEEDS RESEARCH |
| G-07 | Vertical datum documented for all elevation datasets | Pending — NEEDS RESEARCH |

**Rule:** No simulation work proceeds until gates G-01 through G-04 are resolved.

---

## 7. Hardware Development Rules

| Rule | Description |
|------|-------------|
| HW-01 | Profile memory early during SPH/Delft3d FM runs; reduce resolution if machine swaps |
| HW-02 | Use CPU builds only; do not write code that assumes a CUDA device exists |
| HW-03 | Process large DEMs in chunks/tiles; avoid loading multiple rasters simultaneously |
| HW-04 | Keep simulations small during development; use idealised or reduced-reach test cases |
| HW-05 | Prefer lightweight 2D visualisation; avoid complex 3D viewports |
| HW-06 | Close unused applications when running simulations to free RAM |
| HW-07 | Write simulation outputs to disk incrementally; do not hold all time steps in memory |

---

## 8. Unresolved Questions (NEEDS RESEARCH)

| Question | Status |
|----------|--------|
| What is the measured CPU benchmark runtime for DualSPHysics on this machine? | NEEDS RESEARCH |
| What is the measured memory usage for DualSPHysics on this machine? | NEEDS RESEARCH |
| What is the measured CPU benchmark runtime for Delft3d FM on this machine? | NEEDS RESEARCH |
| What is the measured memory usage for Delft3d FM on this machine? | NEEDS RESEARCH |
| What is the maximum feasible SPH particle count within 8 GB RAM? | NEEDS RESEARCH |
| What is the maximum feasible Delft3d FM mesh resolution within 8 GB RAM? | NEEDS RESEARCH |
| Are Delft3d FM license terms acceptable for this project? | NEEDS RESEARCH |
| Is an open-source mesh-based alternative needed as fallback? | NEEDS RESEARCH |

---

**Next document:** `docs/07-architecture/README.md` — System Architecture