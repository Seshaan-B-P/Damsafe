"""Official and scientific source registry for DamSafe research.

Every agency and repository requested for Mettur Dam–Cauvery River research
is registered with its authoritative portal/API URL, licence terms, access
constraints, and known blockers.  No undocumented private endpoints are used.
"""

from __future__ import annotations

from damsafe.data.bhuvan import BHUVAN_PORTAL_URL
from damsafe.research.models import (
    ACCESS_AUTH_REQUIRED,
    ACCESS_CAPTCHA_BLOCKED,
    ACCESS_MANUAL_APPROVAL,
    ACCESS_PUBLIC_OPEN,
    ACCESS_RESTRICTED,
    SourceDefinition,
)

SOURCE_REGISTRY: tuple[SourceDefinition, ...] = (
    SourceDefinition(
        source_id="nrsc_bhuvan",
        name="NRSC / Bhuvan",
        publisher="National Remote Sensing Centre (ISRO)",
        source_type="government_geoportal",
        portal_url=BHUVAN_PORTAL_URL,
        api_endpoint=None,
        access_method="interactive_portal_and_local_import",
        access_status=ACCESS_CAPTCHA_BLOCKED,
        requires_auth=True,
        requires_captcha=True,
        licence="NRSC Bhuvan Open Data (registration & attribution required)",
        usage_restrictions=(
            "Interactive login and CAPTCHA required; NRSC limits CartoDEM "
            "downloads to 10 tiles/day. Reuses existing local import workflow."
        ),
        supported_categories=("dem_dtm", "land_cover_roughness"),
        blocker_reason=(
            "Requires authenticated browser session and CAPTCHA verification "
            "at Bhuvan portal; automated download is prohibited."
        ),
        notes="Local imported CartoDEM tiles are automatically inventoried via damsafe.data.bhuvan.",
    ),
    SourceDefinition(
        source_id="cwc",
        name="Central Water Commission (CWC)",
        publisher="Central Water Commission, Ministry of Jal Shakti, India",
        source_type="government_agency",
        portal_url="https://cwc.gov.in/",
        api_endpoint=None,
        access_method="portal_and_manual_request",
        access_status=ACCESS_MANUAL_APPROVAL,
        requires_auth=True,
        requires_captcha=False,
        licence="Government Open Data License / CWC Terms (varies by series)",
        usage_restrictions=(
            "Daily bulletins are published as PDF/web summaries; historical "
            "river gauge, discharge, and cross-section records for interstate "
            "basins (Cauvery) may require formal request or National Water Data Portal login."
        ),
        supported_categories=(
            "reservoir_elevation_storage",
            "historical_reservoir_levels",
            "inflow_outflow",
            "gauge_discharge",
            "river_cross_sections",
        ),
        blocker_reason=(
            "No stable unauthenticated REST API for Mettur Dam historical "
            "time-series or surveyed cross-sections; classified data require manual approval."
        ),
    ),
    SourceDefinition(
        source_id="india_wris",
        name="India-WRIS",
        publisher="CWC & NRSC (ISRO)",
        source_type="government_geoportal",
        portal_url="https://indiawris.gov.in/wris/",
        api_endpoint=None,
        access_method="webgis_portal",
        access_status=ACCESS_AUTH_REQUIRED,
        requires_auth=True,
        requires_captcha=True,
        licence="GODL-India / India-WRIS Terms of Use",
        usage_restrictions=(
            "Interactive WebGIS filtering, session token, and/or registration "
            "required for bulk hydro-meteorological and reservoir exports."
        ),
        supported_categories=(
            "reservoir_elevation_storage",
            "historical_reservoir_levels",
            "inflow_outflow",
            "gauge_discharge",
            "rainfall_catchment",
            "river_bathymetry",
        ),
        blocker_reason=(
            "Bulk programmatic download endpoints are session/CAPTCHA-gated; "
            "must not bypass access controls."
        ),
    ),
    SourceDefinition(
        source_id="tn_wrd",
        name="Tamil Nadu Water Resources Department",
        publisher="Water Resources Department, Government of Tamil Nadu",
        source_type="state_government_agency",
        portal_url="https://www.wrd.tn.gov.in/",
        api_endpoint=None,
        access_method="portal_and_manual_request",
        access_status=ACCESS_RESTRICTED,
        requires_auth=False,
        requires_captcha=False,
        licence="Government of Tamil Nadu Public Record (verify redistribution terms)",
        usage_restrictions=(
            "Public pages publish general reservoir information; as-built dam "
            "drawings, spillway rating curves, bathymetry, and breach-study inputs "
            "are restricted official engineering records."
        ),
        supported_categories=(
            "dam_engineering_breach",
            "reservoir_elevation_storage",
            "historical_reservoir_levels",
            "river_cross_sections",
            "flood_observations",
        ),
        blocker_reason=(
            "No public machine-readable API; surveyed cross-sections, bathymetry, "
            "and as-built geometry require official department release."
        ),
    ),
    SourceDefinition(
        source_id="tn_agrisnet",
        name="Tamil Nadu Reservoir Observations (TN Agriculture / Agrisnet)",
        publisher="Department of Agriculture / WRD, Government of Tamil Nadu",
        source_type="state_government_portal",
        portal_url="https://tnagriculture.in/ARS/home/reservoir/",
        api_endpoint="https://tnagriculture.in/ARS/home/reservoir/",
        access_method="public_html_report",
        access_status=ACCESS_PUBLIC_OPEN,
        requires_auth=False,
        requires_captcha=False,
        licence="Open Data (Government of Tamil Nadu public status bulletin)",
        usage_restrictions=(
            "Daily snapshot only (level, storage, inflow, outflow). Reservoir inflow "
            "is NOT downstream Cauvery gauge discharge; verify datum before calibration use."
        ),
        supported_categories=(
            "historical_reservoir_levels",
            "inflow_outflow",
        ),
        notes=(
            "Official variants: https://tnagriculture.in/ARS/home/reservoir/ ; "
            "https://www.tnagrisnet.tn.gov.in/ARS/home/reservoir ; "
            "https://tnagriculture.in/people_app/more/reservoir/en/ . "
            "Handled by MetturReservoirObservationsConnector."
        ),
    ),
    SourceDefinition(
        source_id="survey_of_india",
        name="Survey of India",
        publisher="Survey of India, Department of Science & Technology",
        source_type="national_mapping_agency",
        portal_url="https://onlinemaps.surveyofindia.gov.in/",
        api_endpoint=None,
        access_method="authenticated_portal",
        access_status=ACCESS_AUTH_REQUIRED,
        requires_auth=True,
        requires_captcha=True,
        licence="Survey of India Open Series Map Terms",
        usage_restrictions=(
            "Requires registered account, mobile OTP/login, and CAPTCHA "
            "verification to download Open Series Maps (OSM) or geodetic/datum references."
        ),
        supported_categories=("dem_dtm", "channel_geometry"),
        blocker_reason=(
            "Portal requires authenticated OTP login and CAPTCHA; high-accuracy "
            "contours and datum transformation grids are not anonymously downloadable."
        ),
    ),
    SourceDefinition(
        source_id="copernicus_cdse",
        name="Copernicus Data Space Ecosystem (CDSE)",
        publisher="European Space Agency / Copernicus Programme",
        source_type="stac_odata_api",
        portal_url="https://dataspace.copernicus.eu/",
        api_endpoint="https://stac.dataspace.copernicus.eu/v1/search",
        access_method="public_stac_discovery_auth_download",
        access_status=ACCESS_PUBLIC_OPEN,
        requires_auth=True,
        requires_captcha=False,
        licence="Copernicus Open (free & open; GLO-30 requires CCM profile acceptance)",
        usage_restrictions=(
            "Metadata discovery via STAC/OData is public. Downloading raster "
            "products requires a free CDSE account/OAuth2 token. COP-DEM GLO-30 "
            "also requires CCM access opt-in in user profile."
        ),
        supported_categories=("dem_dtm", "land_cover_roughness", "flood_observations"),
        notes="STAC discovery runs without credentials; download URLs are flagged auth_required when no token is configured.",
    ),
    SourceDefinition(
        source_id="usgs_earthexplorer",
        name="USGS EarthExplorer / The National Map",
        publisher="U.S. Geological Survey (USGS)",
        source_type="public_catalog_api",
        portal_url="https://earthexplorer.usgs.gov/",
        api_endpoint="https://www.sciencebase.gov/catalog/items",
        access_method="public_catalog_auth_download",
        access_status=ACCESS_AUTH_REQUIRED,
        requires_auth=True,
        requires_captcha=False,
        licence="Public Domain (U.S. Government Works)",
        usage_restrictions=(
            "ScienceBase public catalog search is open; EarthExplorer M2M API "
            "and bulk SRTM/Landsat downloads require an approved USGS EROS account and token."
        ),
        supported_categories=("dem_dtm", "land_cover_roughness", "flood_observations"),
        blocker_reason=(
            "Direct EarthExplorer M2M/EROS asset downloads require USGS "
            "authentication and application token approval."
        ),
    ),
    SourceDefinition(
        source_id="nasa_earthdata",
        name="NASA Earthdata (CMR)",
        publisher="NASA Earth Science Data Systems",
        source_type="public_cmr_api",
        portal_url="https://earthdata.nasa.gov/",
        api_endpoint="https://cmr.earthdata.nasa.gov/search/granules.json",
        access_method="public_cmr_discovery_auth_download",
        access_status=ACCESS_PUBLIC_OPEN,
        requires_auth=True,
        requires_captcha=False,
        licence="Open Data (NASA Earthdata Open Science Policy)",
        usage_restrictions=(
            "CMR metadata discovery is completely public. Actual NASADEM/SRTM "
            "granule downloads require NASA Earthdata Login (urs.earthdata.nasa.gov)."
        ),
        supported_categories=("dem_dtm", "rainfall_catchment", "flood_observations"),
        notes="Discovers NASADEM_HGT and SRTMGL1 granules intersecting the Mettur AOI.",
    ),
    SourceDefinition(
        source_id="scientific_literature",
        name="Peer-Reviewed Journals & Institutional Repositories",
        publisher="OpenAlex / Crossref / Open-Access Publishers",
        source_type="bibliographic_api",
        portal_url="https://openalex.org/",
        api_endpoint="https://api.openalex.org/works",
        access_method="public_rest_api",
        access_status=ACCESS_PUBLIC_OPEN,
        requires_auth=False,
        requires_captcha=False,
        licence="CC0 (metadata); publisher licence applies to full texts",
        usage_restrictions=(
            "Bibliographic metadata and abstracts are freely accessible via "
            "OpenAlex and Crossref. Full-text PDFs are downloaded only when "
            "explicitly open-access with a permitted licence."
        ),
        supported_categories=(
            "scientific_publication",
            "dam_engineering_breach",
            "river_bathymetry",
            "land_cover_roughness",
            "flood_observations",
        ),
        notes="Secondary literature evidence is always flagged published_secondary and checked for river-basin locality.",
    ),
    SourceDefinition(
        source_id="mettur_eac",
        name="Mettur (Stanley Reservoir) Elevation-Area-Capacity Sources",
        publisher="CWC / India-WRIS / Tamil Nadu WRD",
        source_type="government_agency_aggregate",
        portal_url="https://cwc.gov.in/",
        api_endpoint=None,
        access_method="public_probe_and_manual_request",
        access_status=ACCESS_MANUAL_APPROVAL,
        requires_auth=True,
        requires_captcha=True,
        licence="unverified (verify licence per official report)",
        usage_restrictions=(
            "Probes official CWC, India-WRIS, and Tamil Nadu WRD URLs for structured "
            "Mettur/Stanley Reservoir E-A-C tables. Refuses to construct curves from "
            "single snapshots or FRL/capacity pairs alone."
        ),
        supported_categories=("reservoir_elevation_storage",),
        blocker_reason=(
            "No public machine-readable API currently exposes Mettur Dam's complete "
            "elevation-area-capacity curve; sedimentation reports require manual access."
        ),
        notes="Handled by ElevationCapacityConnector.",
    ),
    SourceDefinition(
        source_id="cauvery_bathymetry",
        name="Cauvery Downstream Bathymetry Surveys",
        publisher="Tamil Nadu WRD / CWC / India-WRIS",
        source_type="government_survey_aggregate",
        portal_url="https://www.wrd.tn.gov.in/",
        api_endpoint=None,
        access_method="public_probe_and_manual_request",
        access_status=ACCESS_MANUAL_APPROVAL,
        requires_auth=True,
        requires_captcha=True,
        licence="unverified (verify licence per official survey report)",
        usage_restrictions=(
            "Submerged riverbed bathymetry only. Spaceborne DEMs (CartoDEM/SRTM) "
            "must NOT be substituted as bathymetry."
        ),
        supported_categories=("river_bathymetry",),
        blocker_reason=(
            "No public machine-readable API exposes surveyed submerged riverbed "
            "bathymetry for the Cauvery River downstream of Mettur Dam."
        ),
        notes="Handled by CauveryBathymetryConnector.",
    ),
    SourceDefinition(
        source_id="cauvery_cross_sections",
        name="Cauvery Downstream Cross-Section Surveys",
        publisher="Tamil Nadu WRD / CWC",
        source_type="government_survey_aggregate",
        portal_url="https://www.wrd.tn.gov.in/",
        api_endpoint=None,
        access_method="public_probe_and_manual_request",
        access_status=ACCESS_MANUAL_APPROVAL,
        requires_auth=True,
        requires_captcha=False,
        licence="unverified (verify licence per official survey report)",
        usage_restrictions=(
            "Surveyed channel profiles only. Synthetic or interpolated profiles "
            "must NEVER be labelled surveyed."
        ),
        supported_categories=("river_cross_sections",),
        blocker_reason=(
            "Surveyed downstream Cauvery cross-section profiles require official "
            "department release or authenticated portal access."
        ),
        notes="Handled by CauveryCrossSectionConnector.",
    ),
)


def get_source_map() -> dict[str, SourceDefinition]:
    """Return a dict mapping ``source_id`` to :class:`SourceDefinition`."""
    return {src.source_id: src for src in SOURCE_REGISTRY}


def list_sources(enabled_ids: list[str] | None = None) -> list[SourceDefinition]:
    """Return registered sources, optionally filtered by *enabled_ids*."""
    if not enabled_ids:
        return list(SOURCE_REGISTRY)
    enabled_set = set(enabled_ids)
    return [src for src in SOURCE_REGISTRY if src.source_id in enabled_set]
