# DamSafe — Phase 1 Documentation Index

**Project:** DamSafe — Dam Break Inundation Modelling Using Hydrodynamic Modelling  
**SIH Problem ID:** SIH26161  
**Demonstration Location:** Mettur Dam – Cauvery River, Tamil Nadu, India  
**Phase:** 1 — Complete Project Documentation  
**Status:** Draft — pending review

---

## Purpose

This index provides the navigation map for all Phase 1 project documentation. Phase 1 focuses exclusively on documentation: project overview, requirements, research, data management, hydrodynamic modelling, feasibility and risk, architecture, and testing. No application code is written during Phase 1.

---

## Documentation Directory Structure

| Directory | Contents |
|-----------|----------|
| `01-project-overview/` | Project purpose, SIH problem statement, demonstration case, scope |
| `02-requirements/` | Functional and non-functional requirements, SIH vs proposed implementation |
| `03-research/` | Literature review, data source research, NEEDS RESEARCH gaps |
| `04-data-management/` | Data provenance, CRS, vertical datum, dataset manifests, preprocessing |
| `05-hydrodynamic-modelling/` | SPH and Delft3D FM roles, scientific assumptions, limitations |
| `06-feasibility-and-risk/` | Hardware constraints, feasibility analysis, risk register |
| `07-architecture/` | High-level architecture (text only, no diagrams yet) |
| `08-testing/` | Test strategy, validation, calibration, sensitivity analysis |

---

## Document List

| # | Document | Directory | Status | Last Updated |
|---|----------|-----------|--------|--------------|
| 1 | Documentation Index | `docs/` | Draft | — |
| 2 | Document Status Register | `docs/` | Draft | — |
| 3 | Project Overview | `01-project-overview/README.md` | Draft | — |
| 4 | Requirements Specification | `02-requirements/README.md` | Draft | — |
| 5 | Research & Data Source Review | `03-research/README.md` | Draft | — |
| 6 | Data Management Plan | `04-data-management/README.md` | Draft | — |
| 7 | Hydrodynamic Modelling Specification | `05-hydrodynamic-modelling/README.md` | Draft | — |
| 8 | Feasibility & Risk Assessment | `06-feasibility-and-risk/README.md` | Draft | — |
| 9 | System Architecture | `07-architecture/README.md` | Draft | — |
| 10 | Testing Strategy | `08-testing/README.md` | Draft | — |

---

## Three-Gate Approval Workflow

### Gate 1 — Documentation Approval
- Complete and review Phase 1 documentation.
- Verify SIH requirements traceability.
- Record assumptions, limitations, and research gaps.
- Resolve critical documentation inconsistencies.
- Formally defer unresolved scientific research gaps with:
  - Reason for deferral.
  - Current evidence status.
  - Project impact.
  - Planned resolution stage.
  - Responsible owner, where assigned.
- Establish the documentation baseline.

### Gate 2 — System Architecture Approval
- Requires Gate 1 approval.
- Covers application architecture, module boundaries, SPH/Delft3D integration, GIS, data processing, simulation execution, visualization, interfaces, and hardware constraints.
- Scientific research gaps may remain open if documented as architecture constraints.

### Gate 3 — Scientific Simulation Approval
- Requires sufficient scientific evidence before real-world simulation results are presented as validated.
- Covers DEM/bathymetry, CRS, vertical datum, breach parameters, boundary conditions, model configuration, hardware feasibility, and validation methodology.

### Governance Rules
- Gate 2 cannot receive formal approval before Gate 1.
- Real-world scientific simulation approval requires Gate 3.
- Hypothetical scenarios must be clearly labelled.
- Passing one gate does not automatically approve another.

---

## How to Use This Index

- Each document directory contains a `README.md` as the primary document.
- Supporting files (tables, registers, templates) may be added to each directory as needed.
- The Document Status Register tracks the review and approval status of each document.
- All documents are draft until reviewed against AGENTS.md and the SIH26161 problem statement.

---

## Relationship to AGENTS.md

`AGENTS.md` remains the governing technical document for the project. This documentation index expands on AGENTS.md with detailed Phase 1 documentation. Where AGENTS.md and this documentation overlap, AGENTS.md takes precedence.

---

## Research Resolution Protocol

When a NEEDS RESEARCH item is resolved, the following steps must be followed:

1. **Evidence collection:** Record the source title, publisher, URL, and access date for every source consulted (per the Source Citation Template in `docs/03-research/README.md` §6).
2. **Evidence storage:** Store evidence in `data/metadata/` (dataset manifests, provenance records, CRS info, vertical datum records) or in the relevant docs/ subdirectory (software version records, benchmark results).
3. **Verification:** A second reviewer must confirm the evidence supports the resolution claim.
4. **Document update:** Update the NEEDS RESEARCH item to reflect the resolved status, citing the evidence location.
5. **Register update:** Update `DOCUMENT-STATUS-REGISTER.md` to reflect the change.

No NEEDS RESEARCH item may be marked resolved without completing steps 1–4.

---

**Note:** Environment preparation completed before this documentation phase included: Mettur DEM downloaded and inspected (detailed metadata verification remains pending); QGIS and GDAL installation reported completed; exact versions and supporting verification evidence pending; DualSPHysics installation and benchmark example reported (evidence details remain to be recorded); Delft3D installation and example simulation reported (evidence details remain to be recorded). No application source code has been written. Phase 1 documentation is draft and pending review.