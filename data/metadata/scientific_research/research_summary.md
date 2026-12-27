# DamSafe Scientific Research Summary — Mettur Dam - Cauvery River, Tamil Nadu, India

- **Updated:** `2026-12-26T12:16:15.415618+00:00`
- **Simulation ready:** `False`
- **Gate 3 status:** `blocked_missing_evidence`

## Inventory Metrics

| Metric | Count |
| --- | ---: |
| Total discovered records | 10 |
| Relevant local-basin records | 10 |
| Acquired datasets (verified) | 4 |
| Verified empirical measurements | 1 |
| Download failures | 1 |
| Authentication / access blockers | 24 |
| Licence-restricted skips | 1 |
| Unresolved data gaps | 11 |
| Critical missing gaps | 5 |

## Critical Missing Data Gaps

- **`dem_dtm`** (`unverified`): DEM vertical datum metadata is unverified for local/discovered elevation tiles (e.g., Bhuvan CartoDEM vertical datum is null).
- **`river_bathymetry`** (`blocked`): Surveyed submerged 'river_bathymetry' data for the Cauvery River downstream of Mettur Dam are not yet acquired locally.
- **`river_cross_sections`** (`blocked`): Surveyed submerged 'river_cross_sections' data for the Cauvery River downstream of Mettur Dam are not yet acquired locally.
- **`dam_engineering_breach`** (`missing`): No local, acquired, or discovered dataset available for 'dam_engineering_breach'.
- **`flood_observations`** (`missing`): No local, acquired, or discovered dataset available for 'flood_observations'.

## Governance Notice

Datasets downloaded or discovered do NOT automatically make DamSafe simulation-ready. Gate 3 requires verified bathymetry, compatible vertical datum, justified breach parameters, and real validation observations.

## Recommended Next Automated Action

Run `python -m damsafe research status` to inspect gaps and verify vertical datum compatibility before any Gate 3 review.
