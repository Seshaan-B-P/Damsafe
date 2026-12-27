# DamSafe — Document Status Register

**Project:** DamSafe — Dam Break Inundation Modelling  
**SIH Problem ID:** SIH26161  
**Phase:** 1 — Complete Project Documentation  
**Status:** Draft — pending review

---

## Purpose

This register tracks the creation, review, and approval status of all Phase 1 documentation. It is updated as documents are created, revised, and reviewed.

---

## Document Status Definitions

| Status | Meaning |
|--------|---------|
| **Draft** | Document created, pending internal review |
| **In Review** | Document under review by project team |
| **Approved** | Document reviewed and approved; baseline established. Requires all NEEDS RESEARCH items resolved or formally deferred with justification. |
| **Obsolete** | Document superseded by a newer version |

---

## Document Register

| ID | Document | Path | Status | Version | Last Reviewed | Reviewer | Notes |
|----|----------|------|--------|---------|---------------|----------|-------|
| D01 | Documentation Index | `docs/DOCUMENTATION-INDEX.md` | Draft | 0.1 | 2026-12-22 | Audit | Three-gate workflow and status note updated; F-03 verified closed — eight Phase 1 directory descriptions match actual contents; header status aligned to Draft — pending review; QGIS/GDAL wording standardized as reported completed with versions/evidence pending (2026-12-22 final remediation) |
| D02 | Document Status Register | `docs/DOCUMENT-STATUS-REGISTER.md` | Draft | 0.1 | 2026-12-22 | Audit | Updated with review log, historical findings, outstanding scientific evidence, and gate status; formal deferral records FD-E-01–FD-E-15 added with E-16 linked to D10 §6.3; RG-01–RG-14 and unnumbered scientific gaps traced; GOV-HIST-01 pending governance acceptance (2026-12-22 final remediation) |
| D03 | Project Overview | `docs/01-project-overview/README.md` | Draft | 0.1 | 2026-12-21 | Audit | Verified against SIH26161; no unsupported claims |
| D04 | Requirements Specification | `docs/02-requirements/README.md` | Draft | 0.1 | 2026-12-21 | Audit | F-08 verified closed — §6 traceability maps each SIH requirement to specific FUNC/NF IDs (2026-12-22 closure review) |
| D05 | Research & Data Source Review | `docs/03-research/README.md` | Draft | 0.1 | 2026-12-22 | Audit | Installation-status references corrected (RF-01, RF-02); preparation history clarified; RG-01–RG-14 traceability matrix and non-scientific item classification added; Phase 1 completion wording corrected; all open scientific gaps mapped to five-field deferrals FD-E-01–FD-E-15 and D10 §6.3 (2026-12-22 final remediation) |
| D06 | Data Management Plan | `docs/04-data-management/README.md` | Draft | 0.1 | 2026-12-22 | Audit | Vertical datum unverified (F-09); DEM manifest status corrected for downloaded/inspected Mettur DEM with metadata verification and manifest pending (2026-12-22 remediation) |
| D07 | Hydrodynamic Modelling Specification | `docs/05-hydrodynamic-modelling/README.md` | Draft | 0.1 | 2026-12-22 | Audit | Breach parameters undefined (F-07, Critical); Windows executable reference corrected (RF-03); controlled SPH/Delft3D comparison aligned with AGENTS.md §7 and threshold proposals explicitly cross-referenced to D10 §6.3 as unadopted illustrative proposals (2026-12-22 remediation) |
| D08 | Feasibility & Risk Assessment | `docs/06-feasibility-and-risk/README.md` | Draft | 0.1 | 2026-12-22 | Audit | F-10 documented — Owner/Target Date columns exist; R-01–R-10 unavailable assignments recorded with reason, responsibility and planned stage; software references corrected (RF-04, RF-05); R-08 benchmark clarification distinguishes project-specific target-hardware runtime/memory evidence from reported installation examples (2026-12-22 final remediation) |
| D09 | System Architecture | `docs/07-architecture/README.md` | Draft | 0.1 | 2026-12-22 | Audit | Text only; no unsupported claims; preparation-history note aligned with AGENTS.md/README on reported installations and pending version/benchmark evidence; QGIS/GDAL wording standardized as reported completed with versions/evidence pending (2026-12-22 final remediation) |
| D10 | Testing Strategy | `docs/08-testing/README.md` | Draft | 0.1 | 2026-12-22 | Audit | F-06 documented — threshold selection formally deferred in §6.3 with reason, evidence status, impact, resolution stage and unassigned owner; linked as E-16 traceability with anchor without duplicate FD-E record; observed-data-only validation rule documented; controlled SPH/Delft3D comparison aligned with AGENTS.md §7; benchmark-example wording clarified; SPH typo corrected (2026-12-22 final remediation) |

---

## Review Log

| Date | Document ID | Reviewer | Outcome | Action |
|------|-------------|----------|---------|--------|
| 2026-12-21 | D01–D10 | Phase 1 Audit | All documents remain Draft | Address findings F-01 through F-13; no document approved due to unresolved NEEDS RESEARCH items |
| 2026-12-22 | D05, D07, D08 (RF-01–RF-05) | Documentation Audit | RF-01–RF-05 corrected and closure verified | Corrected DualSPHysics and Delft3D FM installation-status references to match AGENTS.md verify-first wording; all documents remain Draft |
| 2026-12-22 | AGENTS.md §4, §7 (A-05, A-06) | Documentation Audit | A-05 and A-06 corrected | A-05: corrected broken DualSPHysics internal reference in §4. A-06: added controlled-benchmark requirements for SPH/Delft3D comparison in §7. No documents or gates approved |
| 2026-12-22 | D01, D04, D08, D10 | Documentation Audit | F-03 and F-08 verified closed; F-06 remains open; F-10 partially closed | Targeted closure review: verified DOCUMENTATION-INDEX descriptions, Requirements §6 traceability IDs, Risk Register Owner/Target Date columns and values, and Testing Strategy §5–§6 calibration/threshold content. All documents remain Draft; Gate 1 not approved |
| 2026-12-22 | D08, D10, README.md | Documentation Audit | F-06 and F-10 documentation actions completed | Testing Strategy §6.3 records formal threshold deferral with reason, evidence status, impact, resolution stage and unassigned owner. Risk Assessment §4.1 documents unavailable assignments for R-01–R-10 with reason, responsibility and planned stage without inventing owners or dates. Root README preparation history corrected. All documents remain Draft; Gate 1 not approved |
| 2026-12-22 | D02, D05, D06, D07, D09, D10, README.md, AGENTS.md | Documentation Audit | Gate 1 audit remediation completed at documentation level | Added formal deferral records FD-E-01–FD-E-08 with all five fields; corrected preparation-history references in D05, D06 and D09; aligned controlled-comparison wording across AGENTS.md §7, D07 §8.1 and D10 §5.1, and aligned D07/D10 calibration-threshold process; clarified benchmark-example status; corrected root README documentation description; verified no duplicate ID in SIH-03 traceability. All documents remain Draft; Gate 1 not approved |
| 2026-12-22 | AGENTS.md, README.md, D01, D02, D05, D07, D08, D09, D10 | Documentation Audit | Final Gate 1 blocker remediation completed at documentation level | Added RG-01–RG-14 research-gap traceability matrix and non-scientific item classification in D05; added evidence gaps E-09–E-16 and full five-field deferral records FD-E-09–FD-E-15 (threshold selection remains the existing D10 §6.3 five-field deferral, linked as E-16 with a section anchor); added missing RG/document cross-references to FD-E-01–FD-E-08; corrected Phase 1 completion wording; recorded pending governance decision GOV-HIST-01 for unavailable historical finding records; standardized QGIS/GDAL wording across indexes, research, architecture and governance notes; aligned AGENTS.md Phase 4 roadmap items with newly traced gaps; aligned D01 header status to Draft; clarified R-08 target-hardware benchmark scope; corrected SPH typo in D10. All documents remain Draft; Gate 1 not approved; GOV-HIST-01 pending |

No document is Approved. Unresolved NEEDS RESEARCH / NEEDS VERIFICATION items remain, and no verified evidence (benchmarks, dataset verifications, software version records) exists to support approval. F-03 and F-08 documentation defects were verified closed; F-06 threshold selection is formally deferred with scientific evidence still open; F-10 unavailable owner/timeline assignments are documented, with actual assignment still pending. Formal deferral records FD-E-01 through FD-E-15 and the existing D10 §6.3 threshold-selection deferral (E-16) were recorded with all five required fields; deferral does not resolve the scientific evidence gaps, which remain open. The historical missing-record limitation remains pending project-governance acceptance under GOV-HIST-01. Gate 1 has not been approved.

---

## Historical Audit Findings (F-01–F-13)

The initial Phase 1 audit (2026-12-21) recorded findings F-01 through F-13. They are retained as historical audit findings; no finding is marked closed without supporting evidence.

**Missing-record limitation:** Historical verification of F-01, F-02, F-04, F-05, F-11, F-12 and F-13 is limited by missing repository records. Their original detailed descriptions and classifications are unavailable and are not reconstructed or inferred; closure is not claimed for these findings. The limitation remains pending project-governance acceptance under GOV-HIST-01 below.

### Governance Decision Entry — GOV-HIST-01 (Pending Governance Acceptance)

This entry records the unresolved assurance limitation affecting historical findings F-01, F-02, F-04, F-05, F-11, F-12 and F-13. No authorized governance decision accepting an exception has been provided; the entry is not an approval or waiver.

| Field | Record |
|-------|--------|
| Missing historical information | Original detailed descriptions, affected-document references, classifications and closure evidence for F-01, F-02, F-04, F-05, F-11, F-12 and F-13 are not preserved in repository records. |
| Why verification is impossible | Without the original descriptions, evidence, affected documentation and closure criteria, it is impossible to establish what each finding concerned or whether it was resolved. Reconstructing or inferring those details would fabricate audit history. |
| Consequences for Gate 1 assurance | Seven historical findings remain unverified and closure is not claimed. Gate 1 assurance cannot currently demonstrate whether these findings were critical documentation inconsistencies or whether they were resolved. A documented project-governance acceptance of the limitation is required before Gate 1 approval unless authentic records are recovered and verified. |
| Decision status | **Pending governance acceptance** — no authorized decision has been provided; exception not accepted. |
| Responsible decision authority | Project governance. |
| Planned decision stage | Before Gate 1 approval. |

**Governance action:** Project governance must either recover authentic records that permit verification or explicitly accept or reject the documented missing-record limitation before Gate 1 approval. If accepted, the decision, date and authority must be recorded here; if rejected or records are recovered, the affected findings must be reopened for verification. No finding is closed by this entry.

### Supported Correction History (Documentation Only)

- Directory nesting in `README.md` and ignore rules in `.gitignore` were corrected (no individual F-ID mapping preserved).
- RF-01 through RF-05 were corrected and closure verified on 2026-12-22, aligning DualSPHysics and Delft3D FM installation-status references in documentation with `AGENTS.md`.
- `AGENTS.md` corrections A-01 through A-04 aligned project-state and roadmap wording; A-05 corrected the broken §4 internal reference; A-06 added controlled-benchmark requirements for SPH/Delft3D comparison in §7.
- These corrections address documentation issues only and do not resolve the scientific evidence gaps E-01 through E-16 below.

### Finding Register

| ID | Recorded finding | Classification | Current status |
|----|------------------|----------------|----------------|
| F-01 | Detailed description not preserved in repository records | Historical audit finding — classification not recorded | Not verified; closure not claimed; GOV-HIST-01 pending |
| F-02 | Detailed description not preserved in repository records | Historical audit finding — classification not recorded | Not verified; closure not claimed; GOV-HIST-01 pending |
| F-03 | Outdated directory descriptions in Documentation Index (D01) | Documentation issue | **Closed (2026-12-22)** — all eight Phase 1 directory descriptions match actual directories and README headings; four empty `.gitkeep`-only directories exist outside the index listing and contain no documents |
| F-04 | Detailed description not preserved in repository records | Historical audit finding — classification not recorded | Not verified; closure not claimed; GOV-HIST-01 pending |
| F-05 | Detailed description not preserved in repository records | Historical audit finding — classification not recorded | Not verified; closure not claimed; GOV-HIST-01 pending |
| F-06 | No calibration acceptance thresholds in Testing Strategy (D10) | Documentation/methodology gap (documentation action complete; scientific evidence deferred) | **Closed as documentation action (2026-12-22)** — Testing Strategy §6.3 formally defers threshold selection with reason, current evidence status, project impact, planned resolution stage and unassigned owner; observed-data-only validation rule remains in force (§5.2, §6.1). Scientific threshold justification remains open under E-16 and benchmark evidence |
| F-07 | Breach parameters undefined in Hydrodynamic Modelling Specification (D07, Critical) | Scientific evidence gap | Unresolved; see E-01 |
| F-08 | Traceability mapping too broad in Requirements Specification (D04) | Documentation issue | **Closed (2026-12-22)** — Requirements §6 maps SIH-01 to SIH-04 to specific FUNC/NF IDs and implementation descriptions |
| F-09 | Vertical datum unverified in Data Management Plan (D06) | Scientific evidence gap | Unresolved; see E-03 |
| F-10 | Missing risk owner/timeline in Feasibility & Risk Assessment (D08) | Documentation/planning completeness issue | **Closed as documentation defect (2026-12-22); assignments pending** — risk register §4 has Owner and Target Date columns; Risk Assessment §4.1 documents for R-01–R-10 the reason assignments are unavailable, assignment responsibility and planned assignment stage without inventing owners or dates. Actual owner/target-date assignment remains a pending planning action |
| F-11 | Detailed description not preserved in repository records | Historical audit finding — classification not recorded | Not verified; closure not claimed; GOV-HIST-01 pending |
| F-12 | Detailed description not preserved in repository records | Historical audit finding — classification not recorded | Not verified; closure not claimed; GOV-HIST-01 pending |
| F-13 | Detailed description not preserved in repository records | Historical audit finding — classification not recorded | Not verified; closure not claimed; GOV-HIST-01 pending |

---

## Outstanding Scientific Evidence

| ID | Evidence gap | Priority | Current status | Notes | Formal deferral record |
|----|--------------|----------|----------------|-------|------------------------|
| E-01 | Breach parameters | Critical | NEEDS RESEARCH | No breach parameters defined; separate dam geometry gap covered by E-11 | [FD-E-01](#fd-e-01) |
| E-02 | Mettur Dam and Cauvery River bathymetry | High | NEEDS RESEARCH | Mettur Dam/Cauvery River bathymetry availability not verified; surveyed or interpolated provenance required | [FD-E-02](#fd-e-02) |
| E-03 | Vertical datums | High | NEEDS RESEARCH | Vertical datum not verified for any elevation dataset | [FD-E-03](#fd-e-03) |
| E-04 | DualSPHysics version, executable path, licence, runtime and memory | High | NEEDS VERIFICATION | Installation and benchmark example reported; version, path, licence, runtime and memory evidence not recorded | [FD-E-04](#fd-e-04) |
| E-05 | Delft3D FM version, licence and benchmark | High | NEEDS VERIFICATION | Installation and example simulation reported; version, licence terms and benchmark evidence not recorded | [FD-E-05](#fd-e-05) |
| E-06 | DEM source and metadata | High | NEEDS VERIFICATION | Mettur DEM downloaded and inspected during environment preparation; detailed metadata verification pending | [FD-E-06](#fd-e-06) |
| E-07 | Horizontal CRS | Medium | NEEDS VERIFICATION | Candidate UTM zone 43N (EPSG:32643); actual CRS metadata not verified | [FD-E-07](#fd-e-07) |
| E-08 | Independent validation data | High | NEEDS RESEARCH | No independent observed validation dataset verified; threshold selection formally deferred separately in D10 §6.3 (E-16); validation-data gap deferred in FD-E-08, not resolved | [FD-E-08](#fd-e-08) |
| E-09 | Mettur Dam location and site/reservoir characteristics | High | NEEDS RESEARCH | Only approximate coordinates (~77.7°E, ~11.8°N) recorded; dam type, dam height, reservoir capacity and reservoir volume unverified | [FD-E-09](#fd-e-09) |
| E-10 | Cauvery River cross-sections | High | NEEDS RESEARCH | No cross-section source verified; no cross-sections obtained; cross-section manifest incomplete | [FD-E-10](#fd-e-10) |
| E-11 | Mettur Dam geometry/as-built evidence | High | NEEDS RESEARCH | No as-built drawings, surveyed geometry or documented estimates verified; dam geometry manifest incomplete | [FD-E-11](#fd-e-11) |
| E-12 | Methodology and literature review | Low | NEEDS RESEARCH | No academic papers, technical reports or published studies reviewed or cited; methodology reference evidence absent | [FD-E-12](#fd-e-12) |
| E-13 | Manning's n roughness values | High | NEEDS RESEARCH | No Cauvery River roughness values or literature/field sources verified or sourced | [FD-E-13](#fd-e-13) |
| E-14 | Satellite imagery and land-use data | Medium | NEEDS RESEARCH | No Sentinel-2/Landsat imagery downloaded or verified; land-use manifest incomplete | [FD-E-14](#fd-e-14) |
| E-15 | Sensitivity analysis and idealised test-case methodology | Medium | NEEDS RESEARCH | No sensitivity-analysis design or suitable idealised test cases selected; depends on unresolved parameter and benchmark gaps | [FD-E-15](#fd-e-15) |
| E-16 | Calibration and validation threshold selection | High | NEEDS RESEARCH | No scientifically justified numerical threshold approved; existing five-field formal deferral recorded in Testing Strategy §6.3; D07 §8.2 values remain unadopted illustrative proposals | [D10 §6.3 formal deferral](08-testing/README.md#threshold-deferral) — not duplicated as FD-E |

---

## Formal Deferral Records — Scientific Research Gaps (E-01–E-15)

These records formally defer unresolved scientific research gaps under `AGENTS.md` §10. Deferral does not resolve a gap, provide scientific evidence, or establish validation; every gap remains open and visible in the evidence register above. Each record contains the five required fields. No responsible owner has been assigned; assignment responsibility is project governance, with planned assignment stage Phase 2 — System Architecture planning after Gate 1 approval, while evidence resolution remains planned for Phase 4 and Gate 3. Evidence gap E-16 (calibration and validation threshold selection) has its complete five-field formal deferral recorded in `docs/08-testing/README.md` §6.3 and is not duplicated here.

<a id="fd-e-01"></a>
### FD-E-01 — Breach parameters (E-01)

| Field | Record |
|-------|--------|
| Reason for deferral | Breach parameters for Mettur Dam cannot be defined from verified evidence at this stage; Mettur Dam geometry/as-built evidence (separate gap RG-04, FD-E-11) and breach parameters (RG-04b) remain unverified, and no simulation can be configured without them (`docs/03-research/README.md` RG-04b; `docs/05-hydrodynamic-modelling/README.md` A-04, §10). Scientific resolution is deferred under `AGENTS.md` §10. This record does not cover or resolve the separate dam-geometry evidence gap RG-04/FD-E-11. |
| Current evidence status | Unresolved — NEEDS RESEARCH. No breach parameters (breach width, breach formation time, reservoir water level at failure) defined. |
| Project impact | Dam-break boundary condition cannot be configured and no Mettur Dam–Cauvery simulation can proceed without breach parameters (`docs/03-research/README.md` RG-04b; `docs/05-hydrodynamic-modelling/README.md` A-04, §10). Dam geometry is a separate dependency under RG-04/FD-E-11. Gate 3 requires breach parameters and boundary conditions to be justified. |
| Planned resolution stage | Phase 4 — Scientific Evidence Acquisition (`AGENTS.md` §11 item 9: justify breach parameters and boundary conditions) and Gate 3 — Scientific Simulation Approval. |
| Responsible owner | Unassigned. Assignment responsibility: project governance. Planned assignment stage: Phase 2 — System Architecture planning after Gate 1 approval; evidence resolution before Gate 3. |

<a id="fd-e-02"></a>
### FD-E-02 — Mettur Dam and Cauvery River bathymetry (E-02)

| Field | Record |
|-------|--------|
| Reason for deferral | Mettur Dam and Cauvery River bathymetry availability (surveyed or interpolated) has not been verified (`docs/03-research/README.md` RG-02, §3.2), and no bathymetry dataset with verified provenance is available at this stage; resolution requires data-source verification in Phase 4 and is deferred under `AGENTS.md` §10. |
| Current evidence status | Unresolved — NEEDS RESEARCH (RG-02). Mettur Dam/Cauvery River bathymetry availability not verified; no surveyed or interpolated bathymetry dataset verified; bathymetry manifest incomplete (`docs/04-data-management/README.md` §5.3). Surveyed or clearly interpolated provenance required. |
| Project impact | Model accuracy downstream of Mettur Dam may be limited; if surveyed bathymetry is unavailable, interpolated bathymetry must be clearly tagged `interpolated` (`docs/03-research/README.md` §3.2; `docs/05-hydrodynamic-modelling/README.md` L-04, §4.3). Gate 3 requires bathymetry evidence. |
| Planned resolution stage | Phase 4 — Scientific Evidence Acquisition (`AGENTS.md` §11 item 5: verify Mettur Dam and Cauvery River bathymetry availability) and Gate 3 — Scientific Simulation Approval. |
| Responsible owner | Unassigned. Assignment responsibility: project governance. Planned assignment stage: Phase 2 — System Architecture planning after Gate 1 approval; evidence resolution before Gate 3. |

<a id="fd-e-03"></a>
### FD-E-03 — Vertical datums (E-03)

| Field | Record |
|-------|--------|
| Reason for deferral | No vertical datum has been verified for any elevation dataset (DEM, bathymetry, cross-sections or dam geometry) (`docs/03-research/README.md` RG-05, §3.1; `docs/04-data-management/README.md` §4.2); water-level consistency requires verified vertical-datum metadata, so scientific resolution is deferred under `AGENTS.md` §10. |
| Current evidence status | Unresolved — NEEDS RESEARCH (RG-05). Vertical datum not verified for any elevation dataset; common DEM datums such as EGM96 or ellipsoidal datums have not been confirmed from product documentation. |
| Project impact | Vertical datum mismatches between DEM and bathymetry must be identified and resolved before modelling, and all water-level outputs must reference the same vertical datum as terrain data (`docs/04-data-management/README.md` V-01–V-04, §4.2). Gate 3 requires confirmed vertical datum. |
| Planned resolution stage | Phase 4 — Scientific Evidence Acquisition (`AGENTS.md` §11 items 3 and 6: verify Mettur DEM vertical datum; confirm vertical datum for all elevation datasets) and Gate 3 — Scientific Simulation Approval. |
| Responsible owner | Unassigned. Assignment responsibility: project governance. Planned assignment stage: Phase 2 — System Architecture planning after Gate 1 approval; evidence resolution before Gate 3. |

<a id="fd-e-04"></a>
### FD-E-04 — DualSPHysics installation and benchmark evidence (E-04)

| Field | Record |
|-------|--------|
| Reason for deferral | DualSPHysics installation and a benchmark example were reported during environment preparation, but installed version, executable path, licence terms, target-hardware runtime and memory evidence have not been recorded; project-specific target-hardware benchmark evidence is unavailable at this stage (`docs/03-research/README.md` RG-08, §4.1), and scientific resolution is deferred under `AGENTS.md` §10. |
| Current evidence status | Unresolved — NEEDS VERIFICATION (RG-08). Installation and benchmark example reported; installed version, executable path, licence terms, CPU benchmark runtime and memory usage not recorded. The reported installation benchmark example is not a validated project benchmark. |
| Project impact | Feasibility, maximum feasible particle count, simulation resolution and CPU runtime/memory cannot be confirmed; no fixed particle limit may be assumed until target-hardware benchmarking is recorded (`AGENTS.md` §4; `docs/06-feasibility-and-risk/README.md` §3.1–3.2, R-01, G-01, G-03). Gate 3 requires model configuration and hardware feasibility. |
| Planned resolution stage | Phase 4 — Scientific Evidence Acquisition (`AGENTS.md` §11 item 7: record DualSPHysics installed version, executable path, CPU benchmark runtime, memory usage) and Gate 3 — Scientific Simulation Approval. |
| Responsible owner | Unassigned. Assignment responsibility: project governance. Planned assignment stage: Phase 2 — System Architecture planning after Gate 1 approval; evidence resolution before Gate 3. |

<a id="fd-e-05"></a>
### FD-E-05 — Delft3D FM installation, licence and benchmark evidence (E-05)

| Field | Record |
|-------|--------|
| Reason for deferral | Delft3D FM installation and an example simulation were reported during environment preparation, but installed version, applicable licence terms and benchmark evidence have not been recorded or verified; project-specific target-hardware benchmark evidence is pending (`docs/03-research/README.md` RG-09, §4.2), and scientific resolution is deferred under `AGENTS.md` §10. |
| Current evidence status | Unresolved — NEEDS VERIFICATION (RG-09). Installation and example simulation reported; installed version, licence terms and benchmark evidence not recorded. The reported example simulation is not a validated project benchmark. |
| Project impact | Feasibility, licence acceptability and maximum feasible mesh resolution on 8 GB RAM cannot be confirmed (`AGENTS.md` §5; `docs/06-feasibility-and-risk/README.md` §3.1, R-02, G-02, G-04). Gate 3 requires model configuration and hardware feasibility. |
| Planned resolution stage | Phase 4 — Scientific Evidence Acquisition (`AGENTS.md` §11 item 8: record Delft3D FM installed version, applicable license terms, benchmark results) and Gate 3 — Scientific Simulation Approval. |
| Responsible owner | Unassigned. Assignment responsibility: project governance. Planned assignment stage: Phase 2 — System Architecture planning after Gate 1 approval; evidence resolution before Gate 3. |

<a id="fd-e-06"></a>
### FD-E-06 — DEM source and metadata (E-06)

| Field | Record |
|-------|--------|
| Reason for deferral | The Mettur DEM was downloaded and inspected during environment preparation, but its source, product/version, resolution, acquisition information, horizontal CRS, vertical datum and provenance have not been verified (`docs/03-research/README.md` §3.1; `docs/04-data-management/README.md` §5.3); detailed metadata verification and dataset manifest completion are pending, so resolution is deferred under `AGENTS.md` §10. |
| Current evidence status | Unresolved — NEEDS VERIFICATION. Mettur DEM downloaded and inspected; source, metadata, CRS, vertical datum and provenance verification pending; dataset manifest not yet completed. Other datasets are not yet acquired or verified. |
| Project impact | DEM suitability and limitations for hydraulic modelling cannot be assessed and the dataset manifest cannot be completed until source/metadata/CRS/vertical datum/provenance are verified. Gate 3 requires DEM evidence and confirmed CRS and vertical datum. |
| Planned resolution stage | Phase 4 — Scientific Evidence Acquisition (`AGENTS.md` §11 items 1–4: confirm DEM file location/integrity, record source/product/version/resolution/acquisition/provenance, verify horizontal CRS and vertical datum, assess suitability and limitations) and Gate 3 — Scientific Simulation Approval. |
| Responsible owner | Unassigned. Assignment responsibility: project governance. Planned assignment stage: Phase 2 — System Architecture planning after Gate 1 approval; evidence resolution before Gate 3. |

<a id="fd-e-07"></a>
### FD-E-07 — Horizontal CRS (E-07)

| Field | Record |
|-------|--------|
| Reason for deferral | The actual horizontal CRS metadata of available elevation datasets has not been verified; UTM zone 43N (EPSG:32643) remains only a default candidate and Mettur lies at the zone edge (`docs/03-research/README.md` RG-07, §5; `docs/04-data-management/README.md` §3.1), so resolution requires verification and is deferred under `AGENTS.md` §10. |
| Current evidence status | Unresolved — NEEDS VERIFICATION (RG-07). Candidate horizontal CRS is UTM zone 43N (EPSG:32643); actual CRS metadata not verified; Mettur at ~77.7°E lies at the edge of zone 43N. |
| Project impact | The correct CRS zone and reprojection workflow cannot be confirmed; mixed-CRS analysis is prohibited without documented transformation (`docs/04-data-management/README.md` C-02–C-04), and Gate 3 requires confirmed horizontal CRS. |
| Planned resolution stage | Phase 4 — Scientific Evidence Acquisition (`AGENTS.md` §11 items 3 and 6: verify Mettur DEM horizontal CRS; confirm horizontal CRS for all elevation datasets) and Gate 3 — Scientific Simulation Approval. |
| Responsible owner | Unassigned. Assignment responsibility: project governance. Planned assignment stage: Phase 2 — System Architecture planning after Gate 1 approval; evidence resolution before Gate 3. |

<a id="fd-e-08"></a>
### FD-E-08 — Independent validation data (E-08)

| Field | Record |
|-------|--------|
| Reason for deferral | No independent observed validation dataset (surveyed high-water marks, gauge readings or satellite-derived flood extents) has been verified as available (`docs/03-research/README.md` RG-06, §3.6); validation against observed data cannot be performed without real observations, so the validation-data gap is formally deferred under `AGENTS.md` §10. The threshold-selection deferral in D10 §6.3 (E-16) addresses calibration/validation thresholds only and does not resolve or replace this validation-data deferral. |
| Current evidence status | Unresolved — NEEDS RESEARCH (RG-06). No independent observed validation dataset verified; observed-data validation and error metrics cannot be computed. Threshold selection is formally deferred separately in `docs/08-testing/README.md` §6.3 (E-16); formal deferral FD-E-08 does not resolve the gap. |
| Project impact | Observed-data comparison and computation of RMSE, Nash–Sutcliffe efficiency and bias cannot be performed; all validation remains dependent on real observations (`docs/03-research/README.md` §3.6; `docs/05-hydrodynamic-modelling/README.md` §8.1 V-03/V-04, §7 L-05; `docs/08-testing/README.md` §5.1, §5.2). |
| Planned resolution stage | Phase 4 — Scientific Evidence Acquisition (`AGENTS.md` §11 item 10: verify independent validation data) and Gate 3 — Scientific Simulation Approval. |
| Responsible owner | Unassigned. Assignment responsibility: project governance. Planned assignment stage: Phase 2 — System Architecture planning after Gate 1 approval; evidence resolution before Gate 3. |

<a id="fd-e-09"></a>
### FD-E-09 — Mettur Dam location and site/reservoir characteristics (E-09)

| Field | Record |
|-------|--------|
| Reason for deferral | The approximate Mettur Dam coordinates (~77.7°E, ~11.8°N) and basic site/reservoir characteristics (dam type, dam height, reservoir capacity/reservoir volume) have not been verified from authoritative sources; coordinates are required for CRS-zone determination and data sourcing, and reservoir/site characteristics are required for SPH fluid-particle/reservoir setup and dam-break boundary/initial conditions (`docs/01-project-overview/README.md` §4; `docs/03-research/README.md` RG-01, §5; `docs/05-hydrodynamic-modelling/README.md` §3.3). Scientific resolution is deferred under `AGENTS.md` §10. |
| Current evidence status | Unresolved — NEEDS RESEARCH (RG-01 and related site/reservoir items). Only approximate coordinates (~77.7°E, ~11.8°N) are recorded and are explicitly marked NEEDS RESEARCH; dam type, dam height, reservoir capacity and reservoir volume are not verified. |
| Project impact | Incorrect location/zone or unverified site/reservoir assumptions could affect CRS selection, data sourcing and SPH fluid-particle setup. Gate 3 requires verified data and justified model configuration, boundary conditions and hardware feasibility. |
| Planned resolution stage | Phase 4 — Scientific Evidence Acquisition (`AGENTS.md` §11 item 11: verify Mettur Dam location and site/reservoir characteristics from authoritative sources) and Gate 3 — Scientific Simulation Approval. |
| Responsible owner | Unassigned. Assignment responsibility: project governance. Planned assignment stage: Phase 2 — System Architecture planning after Gate 1 approval; evidence resolution before Gate 3. |

<a id="fd-e-10"></a>
### FD-E-10 — Cauvery River cross-sections (E-10)

| Field | Record |
|-------|--------|
| Reason for deferral | No source of Cauvery River cross-sections downstream of Mettur Dam (CWC, Tamil Nadu state irrigation department or surveyed data) has been verified, and no cross-section dataset has been obtained (`docs/03-research/README.md` RG-03, §3.3; `docs/04-data-management/README.md` §5.3); cross-sections are required for river routing and model geometry, so resolution is deferred under `AGENTS.md` §10. |
| Current evidence status | Unresolved — NEEDS RESEARCH (RG-03). No cross-section source verified; no cross-sections obtained; cross-section manifest not complete. |
| Project impact | River routing geometry, Delft3d FM flexible-mesh construction, hydraulic geometry and vertical-datum reconciliation cannot be established; Gate 3 requires verified model geometry and data evidence. |
| Planned resolution stage | Phase 4 — Scientific Evidence Acquisition (`AGENTS.md` §11 item 12: verify availability and provenance of Cauvery River cross-sections) and Gate 3 — Scientific Simulation Approval. |
| Responsible owner | Unassigned. Assignment responsibility: project governance. Planned assignment stage: Phase 2 — System Architecture planning after Gate 1 approval; evidence resolution before Gate 3. |

<a id="fd-e-11"></a>
### FD-E-11 — Mettur Dam geometry/as-built evidence (E-11)

| Field | Record |
|-------|--------|
| Reason for deferral | No Mettur Dam as-built drawings, surveyed geometry or documented geometry estimates have been verified or obtained (`docs/03-research/README.md` RG-04, §3.4; `docs/04-data-management/README.md` §5.3); dam geometry is required for SPH boundary particles and the dam-break boundary condition (`docs/05-hydrodynamic-modelling/README.md` §3.3, §4.3), so resolution is deferred under `AGENTS.md` §10. This is a separate gap from breach parameters FD-E-01 and is not covered or resolved by that record. |
| Current evidence status | Unresolved — NEEDS RESEARCH (RG-04). No as-built drawings, surveyed dam geometry or documented estimates verified; dam geometry manifest not complete. |
| Project impact | SPH boundary-particle setup and dam-break boundary condition cannot be configured, and slope/domain geometry for both solvers is uncertain; Gate 3 requires dam geometry and boundary-condition justification. |
| Planned resolution stage | Phase 4 — Scientific Evidence Acquisition (`AGENTS.md` §11 item 13: verify availability and provenance of Mettur Dam geometry/as-built evidence) and Gate 3 — Scientific Simulation Approval. |
| Responsible owner | Unassigned. Assignment responsibility: project governance. Planned assignment stage: Phase 2 — System Architecture planning after Gate 1 approval; evidence resolution before Gate 3. |

<a id="fd-e-12"></a>
### FD-E-12 — Methodology and literature review (E-12)

| Field | Record |
|-------|--------|
| Reason for deferral | No academic papers, technical reports or published studies have been reviewed or cited for dam-break inundation modelling, SPH, Delft3d FM, Mettur Dam documentation, Cauvery River hydraulics or Tamil Nadu flood modelling (`docs/03-research/README.md` RG-10, §2); methodological justification and source-based parameter/validation references remain absent, so resolution is deferred under `AGENTS.md` §10. |
| Current evidence status | Unresolved — NEEDS RESEARCH (RG-10 and §2 literature areas). No verified literature sources or citations recorded; all six literature/source review rows remain NEEDS RESEARCH. |
| Project impact | Method selection, parameter justification and uncertainty documentation lack literature evidence; Gate 3 requires justified model configuration, breach/boundary conditions and calibration/validation methodology. |
| Planned resolution stage | Phase 4 — Scientific Evidence Acquisition (`AGENTS.md` §11 item 14: review and document dam-break, SPH, Delft3D FM and Cauvery/Mettur methodology literature) and Gate 3 — Scientific Simulation Approval. |
| Responsible owner | Unassigned. Assignment responsibility: project governance. Planned assignment stage: Phase 2 — System Architecture planning after Gate 1 approval; evidence resolution before Gate 3. |

<a id="fd-e-13"></a>
### FD-E-13 — Manning's n roughness values (E-13)

| Field | Record |
|-------|--------|
| Reason for deferral | No Manning's n roughness values from literature or field data have been sourced or verified for the Cauvery River (`docs/03-research/README.md` RG-11; `docs/05-hydrodynamic-modelling/README.md` A-03, §4.3, §8.2, §10; `docs/08-testing/README.md` §6.1, §6.2). Roughness is required for Delft3d FM routing, calibration and sensitivity analysis, so resolution is deferred under `AGENTS.md` §10. |
| Current evidence status | Unresolved — NEEDS RESEARCH (RG-11). No Cauvery River Manning's n values or documented literature/field sources verified or sourced; no calibration data verified. |
| Project impact | River routing, water levels, flood extent, calibration and sensitivity-analysis results are uncertain without documented roughness; Gate 3 requires justified model configuration and calibration/validation methodology. |
| Planned resolution stage | Phase 4 — Scientific Evidence Acquisition (`AGENTS.md` §11 item 15: source and document Manning's n roughness values) and Gate 3 — Scientific Simulation Approval; calibration/sensitivity execution follows in Phase 5. |
| Responsible owner | Unassigned. Assignment responsibility: project governance. Planned assignment stage: Phase 2 — System Architecture planning after Gate 1 approval; evidence resolution before Gate 3. |

<a id="fd-e-14"></a>
### FD-E-14 — Satellite imagery and land-use data (E-14)

| Field | Record |
|-------|--------|
| Reason for deferral | Availability, resolution, acquisition and provenance of Sentinel-2/Landsat satellite imagery and land-use data have not been verified, and no imagery has been downloaded (`docs/03-research/README.md` RG-12, §3.5; `docs/04-data-management/README.md` §5.3; `docs/02-requirements/README.md` §4.1). Land-use inputs and optional post-event satellite flood-extent validation cannot be confirmed, so resolution is deferred under `AGENTS.md` §10. |
| Current evidence status | Unresolved — NEEDS RESEARCH (RG-12). No satellite imagery source verified or downloaded; land-use/satellite imagery manifest not complete. |
| Project impact | Land-use inputs for data ingestion and potential post-event satellite flood-extent validation cannot be confirmed; this does not replace the independent validation-data gap FD-E-08. Gate 3 requires documented data and validation methodology. |
| Planned resolution stage | Phase 4 — Scientific Evidence Acquisition (`AGENTS.md` §11 item 16: verify availability and provenance of satellite imagery and land-use data) and Gate 3 — Scientific Simulation Approval. |
| Responsible owner | Unassigned. Assignment responsibility: project governance. Planned assignment stage: Phase 2 — System Architecture planning after Gate 1 approval; evidence resolution before Gate 3. |

<a id="fd-e-15"></a>
### FD-E-15 — Sensitivity analysis and idealised test-case methodology (E-15)

| Field | Record |
|-------|--------|
| Reason for deferral | No sensitivity-analysis design or idealised/synthetic test-case methodology for DualSPHysics and Delft3d FM has been established (`docs/03-research/README.md` RG-13; `docs/05-hydrodynamic-modelling/README.md` §8.3; `docs/08-testing/README.md` §6.2, §9). Parameter ranges and test-case suitability depend on unresolved benchmark, roughness, breach and validation-evidence gaps, so resolution is deferred under `AGENTS.md` §10. |
| Current evidence status | Unresolved — NEEDS RESEARCH (RG-13). Sensitivity-analysis parameter rows remain NEEDS RESEARCH; suitable idealised/synthetic test cases not selected; no methodology evidence recorded. |
| Project impact | Sensitivity, robustness and verification plans cannot be completed, and integration/validation test representativeness is unestablished; Gate 3 requires calibration and validation methodology and justified model configuration. |
| Planned resolution stage | Phase 4 — Scientific Evidence Acquisition (`AGENTS.md` §11 item 17: establish sensitivity-analysis and idealised test-case methodology; establish scientifically justified calibration/validation thresholds after evidence is available), Gate 3 — Scientific Simulation Approval, with execution in Phase 5. |
| Responsible owner | Unassigned. Assignment responsibility: project governance. Planned assignment stage: Phase 2 — System Architecture planning after Gate 1 approval; evidence resolution before Gate 3. |

---

## Gate Status

| Gate | Status | Notes |
|------|--------|-------|
| Gate 1 — Documentation Approval | Pending final documentation review and project-governance decision | All documents remain Draft; F-03 and F-08 closed; F-06 documentation closed with threshold selection formally deferred; F-10 documentation closed with actual assignments pending; formal deferral records FD-E-01 through FD-E-15 and the D10 §6.3 threshold-selection deferral (E-16) cover E-01–E-16 with all five fields; historical missing-record limitation for F-01/F-02/F-04/F-05/F-11/F-12/F-13 remains pending project-governance acceptance under GOV-HIST-01; scientific evidence gaps remain unresolved; Gate 1 not approved |
| Gate 2 — System Architecture Approval | Not started; preliminary analysis permitted | Formal approval requires Gate 1; open scientific gaps must be documented as architecture constraints |
| Gate 3 — Scientific Simulation Approval | Not started; scientific evidence pending | Required before real-world simulation results are presented as validated |

---

## Next Documentation Task

1. Complete the final Phase 1 review.
2. Obtain the project-governance decision GOV-HIST-01 on the historical missing-record limitation before Gate 1 approval.
3. Obtain Gate 1 approval.
4. Begin formal architecture work after Gate 1 (preliminary analysis is permitted before Gate 1).
5. Continue scientific evidence collection in parallel (with formal deferral for any unresolved gaps).
6. Obtain Gate 3 approval before presenting real-world simulations as validated.

No document moves to **Approved** until it has been reviewed and all applicable NEEDS RESEARCH items are either resolved with verified evidence or formally deferred with written justification. All documents remain Draft.