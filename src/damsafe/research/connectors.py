"""Working discovery connectors for official and scientific data sources.

Implements genuine public API integrations (Copernicus CDSE STAC, NASA
Earthdata CMR, OpenAlex, Crossref, USGS ScienceBase public catalog, and
Tamil Nadu Agrisnet public HTML status reports), reuses local NRSC Bhuvan
status/inventory, and accurately reports access blockers for portals requiring
authentication, CAPTCHA, or manual approval.
"""

from __future__ import annotations

import hashlib
import re
from abc import ABC, abstractmethod

from damsafe.core.logging import get_logger
from damsafe.data.bhuvan import (
    DEFAULT_BHUVAN_METADATA_DIR,
    get_bhuvan_status,
)
from damsafe.data.registry import DatasetRegistry
from damsafe.research.extraction import (
    extract_html_tables,
    extract_publication_metadata,
    reconstruct_openalex_abstract,
)
from damsafe.research.http_client import SafeHTTPClient
from damsafe.research.models import (
    ACCESS_AUTH_REQUIRED,
    ACCESS_LOCAL_EXISTING,
    ACCESS_PUBLIC_OPEN,
    ACCESS_UNREACHABLE,
    PROVENANCE_DIRECTLY_OBSERVED,
    PROVENANCE_ESTIMATED,
    PROVENANCE_PUBLISHED_SECONDARY,
    PROVENANCE_REMOTELY_SENSED,
    RECORD_KIND_CATALOGUE_ENTRY,
    RECORD_KIND_DATASET,
    RECORD_KIND_MEASUREMENT_RECORD,
    RECORD_KIND_PORTAL_REFERENCE,
    RECORD_KIND_PUBLICATION_REFERENCE,
    DiscoveredRecord,
    ResearchConfig,
    SourceDefinition,
)
from damsafe.research.sources import get_source_map

logger = get_logger(__name__)


def _stable_record_id(prefix: str, key: str) -> str:
    """Create a deterministic record identifier from source prefix and key."""
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{digest}"


class ResearchConnector(ABC):
    """Base interface for all scientific data discovery connectors."""

    def __init__(
        self,
        source: SourceDefinition,
        http_client: SafeHTTPClient,
    ) -> None:
        self.source = source
        self.http_client = http_client

    @abstractmethod
    def discover(self, config: ResearchConfig) -> list[DiscoveredRecord]:
        """Discover records or report access blockers for *config*."""


class CopernicusCDSEConnector(ResearchConnector):
    """Discover COP-DEM assets via Copernicus Data Space STAC API."""

    STAC_SEARCH_URL: str = "https://stac.dataspace.copernicus.eu/v1/search"
    STAC_COLLECTIONS_URL: str = "https://stac.dataspace.copernicus.eu/v1/collections"

    def _discover_dem_collections(self) -> list[str]:
        """Query STAC collections endpoint for DEM collection IDs if reachable."""
        data, resp = self.http_client.get_json(self.STAC_COLLECTIONS_URL)
        if not isinstance(data, dict) or resp.status < 200 or resp.status >= 300:
            return ["cop-dem-glo-30-dged-r2", "cop-dem-glo-90-dged-r2"]
        found: list[str] = []
        for col in data.get("collections", []):
            cid = str(col.get("id") or "")
            if "dem" in cid.lower():
                found.append(cid)
        return found or ["cop-dem-glo-30-dged-r2", "cop-dem-glo-90-dged-r2"]

    def discover(self, config: ResearchConfig) -> list[DiscoveredRecord]:
        bbox = config.bbox_epsg4326
        payload = {
            "bbox": [bbox["west"], bbox["south"], bbox["east"], bbox["north"]],
            "collections": ["copernicus-dem"],
            "limit": config.max_results_per_source,
        }
        data, resp = self.http_client.post_json(self.STAC_SEARCH_URL, payload)
        if resp.status == 400:
            # CDSE STAC rejected the collection alias; discover actual DEM IDs once.
            alt_collections = self._discover_dem_collections()
            payload_alt = {
                "bbox": [bbox["west"], bbox["south"], bbox["east"], bbox["north"]],
                "collections": alt_collections[:2],
                "limit": config.max_results_per_source,
            }
            data, resp = self.http_client.post_json(self.STAC_SEARCH_URL, payload_alt)
        if resp.blocked:
            return [
                DiscoveredRecord(
                    record_id=_stable_record_id("cdse", self.STAC_SEARCH_URL),
                    source_id=self.source.source_id,
                    title="Copernicus CDSE STAC Search (Blocked)",
                    data_category="dem_dtm",
                    provenance_class=PROVENANCE_REMOTELY_SENSED,
                    publisher=self.source.publisher,
                    source_url=self.source.portal_url,
                    licence=self.source.licence,
                    usage_restrictions=self.source.usage_restrictions,
                    access_status=ACCESS_AUTH_REQUIRED,
                    blocker_reason=resp.blocker_reason,
                    record_kind=RECORD_KIND_CATALOGUE_ENTRY,
                    source_supports_category=True,
                    contains_actual_measurements=False,
                    measurement_validation_status="unverified_metadata_only",
                )
            ]
        if not isinstance(data, dict):
            return [
                DiscoveredRecord(
                    record_id=_stable_record_id("cdse", "unreachable"),
                    source_id=self.source.source_id,
                    title="Copernicus CDSE STAC Search (Unreachable)",
                    data_category="dem_dtm",
                    provenance_class=PROVENANCE_REMOTELY_SENSED,
                    publisher=self.source.publisher,
                    source_url=self.source.portal_url,
                    licence=self.source.licence,
                    usage_restrictions=self.source.usage_restrictions,
                    access_status=ACCESS_UNREACHABLE,
                    blocker_reason=resp.blocker_reason or f"HTTP {resp.status}",
                    record_kind=RECORD_KIND_CATALOGUE_ENTRY,
                    source_supports_category=True,
                    contains_actual_measurements=False,
                    measurement_validation_status="unverified_metadata_only",
                )
            ]

        records: list[DiscoveredRecord] = []
        for feat in data.get("features", [])[: config.max_results_per_source]:
            props = feat.get("properties") or {}
            feat_id = str(feat.get("id") or "copdem_item")
            assets = feat.get("assets") or {}
            asset_href: str | None = None
            for asset in assets.values():
                if isinstance(asset, dict) and asset.get("href"):
                    asset_href = str(asset["href"])
                    break
            item_bbox = feat.get("bbox")
            spatial = (
                {
                    "crs": "EPSG:4326",
                    "bbox": item_bbox,
                }
                if item_bbox
                else {"crs": "EPSG:4326", "bbox_query": bbox}
            )
            records.append(
                DiscoveredRecord(
                    record_id=_stable_record_id("cdse", feat_id),
                    source_id=self.source.source_id,
                    title=str(props.get("title") or feat_id),
                    data_category="dem_dtm",
                    provenance_class=PROVENANCE_REMOTELY_SENSED,
                    publisher=self.source.publisher,
                    source_url=f"{self.source.portal_url}",
                    download_url=asset_href,
                    publication_date=props.get("datetime"),
                    licence="Copernicus Open",
                    usage_restrictions=(
                        "Download requires free CDSE OAuth2 account; COP-DEM GLO-30 "
                        "requires CCM profile opt-in."
                    ),
                    access_status=ACCESS_AUTH_REQUIRED if asset_href else ACCESS_PUBLIC_OPEN,
                    blocker_reason=(
                        "CDSE OAuth2 token required for raster download."
                        if asset_href
                        else None
                    ),
                    file_format=".tif",
                    spatial_coverage=spatial,
                    units="metres",
                    horizontal_crs="EPSG:4326",
                    vertical_datum="EGM2008 (verify per tile metadata)",
                    resolution="30 m (GLO-30) or 90 m (GLO-90)",
                    raw_metadata={"stac_id": feat_id, "collection": feat.get("collection")},
                )
            )
        return records


class NASAEarthdataCMRConnector(ResearchConnector):
    """Discover NASADEM / SRTM granules via NASA Earthdata CMR public search API."""

    CMR_GRANULES_URL: str = "https://cmr.earthdata.nasa.gov/search/granules.json"

    def discover(self, config: ResearchConfig) -> list[DiscoveredRecord]:
        bbox = config.bbox_epsg4326
        bbox_str = f"{bbox['west']},{bbox['south']},{bbox['east']},{bbox['north']}"
        records: list[DiscoveredRecord] = []

        for short_name in ("NASADEM_HGT", "SRTMGL1"):
            params = {
                "short_name": short_name,
                "bounding_box": bbox_str,
                "page_size": max(1, min(config.max_results_per_source, 10)),
            }
            data, resp = self.http_client.get_json(self.CMR_GRANULES_URL, params=params)
            if resp.blocked:
                records.append(
                    DiscoveredRecord(
                        record_id=_stable_record_id("nasa", short_name),
                        source_id=self.source.source_id,
                        title=f"NASA CMR {short_name} (Blocked)",
                        data_category="dem_dtm",
                        provenance_class=PROVENANCE_REMOTELY_SENSED,
                        publisher=self.source.publisher,
                        source_url=self.source.portal_url,
                        licence="Open Data (NASA Earthdata)",
                        usage_restrictions=self.source.usage_restrictions,
                        access_status=ACCESS_AUTH_REQUIRED,
                        blocker_reason=resp.blocker_reason,
                    )
                )
                continue
            if not isinstance(data, dict):
                records.append(
                    DiscoveredRecord(
                        record_id=_stable_record_id("nasa", f"{short_name}_err"),
                        source_id=self.source.source_id,
                        title=f"NASA CMR {short_name} (Unreachable)",
                        data_category="dem_dtm",
                        provenance_class=PROVENANCE_REMOTELY_SENSED,
                        publisher=self.source.publisher,
                        source_url=self.source.portal_url,
                        licence="Open Data (NASA Earthdata)",
                        usage_restrictions=self.source.usage_restrictions,
                        access_status=ACCESS_UNREACHABLE,
                        blocker_reason=resp.blocker_reason or f"HTTP {resp.status}",
                    )
                )
                continue

            entries = data.get("feed", {}).get("entry", [])
            for entry in entries:
                granule_id = str(entry.get("id") or entry.get("title") or short_name)
                title = str(entry.get("title") or granule_id)
                download_url: str | None = None
                for link in entry.get("links", []):
                    href = str(link.get("href") or "")
                    rel = str(link.get("rel") or "")
                    if "data#" in rel and href.startswith(("http://", "https://")):
                        download_url = href
                        break
                records.append(
                    DiscoveredRecord(
                        record_id=_stable_record_id("nasa", granule_id),
                        source_id=self.source.source_id,
                        title=f"{short_name}: {title}",
                        data_category="dem_dtm",
                        provenance_class=PROVENANCE_REMOTELY_SENSED,
                        publisher=self.source.publisher,
                        source_url="https://earthdata.nasa.gov/",
                        download_url=download_url,
                        publication_date=entry.get("time_start"),
                        licence="Open Data (NASA Earthdata Open Science Policy)",
                        usage_restrictions="Download requires NASA Earthdata Login (urs.earthdata.nasa.gov).",
                        access_status=ACCESS_AUTH_REQUIRED if download_url else ACCESS_PUBLIC_OPEN,
                        blocker_reason=(
                            "NASA Earthdata Login credentials required to download granule."
                            if download_url
                            else None
                        ),
                        file_format=".zip",
                        spatial_coverage={"crs": "EPSG:4326", "bbox_query": bbox},
                        temporal_coverage={
                            "start": entry.get("time_start"),
                            "end": entry.get("time_end"),
                        },
                        units="metres",
                        horizontal_crs="EPSG:4326",
                        vertical_datum="EGM96 (verify per product metadata)",
                        resolution="30 m (1 arc-second)",
                        raw_metadata={
                            "short_name": short_name,
                            "granule_id": granule_id,
                        },
                    )
                )
        return records


class ScientificLiteratureConnector(ResearchConnector):
    """Discover peer-reviewed literature via OpenAlex and Crossref REST APIs."""

    OPENALEX_URL: str = "https://api.openalex.org/works"
    CROSSREF_URL: str = "https://api.crossref.org/works"

    def _query_openalex(
        self,
        query: str,
        config: ResearchConfig,
    ) -> list[DiscoveredRecord]:
        params = {
            "search": query,
            "per-page": max(1, min(config.max_results_per_source, 10)),
        }
        data, resp = self.http_client.get_json(self.OPENALEX_URL, params=params)
        if not isinstance(data, dict):
            if resp.blocker_reason:
                logger.warning("OpenAlex query '%s' failed: %s", query, resp.blocker_reason)
            return []

        records: list[DiscoveredRecord] = []
        for work in data.get("results", []):
            work_id = str(work.get("id") or work.get("doi") or work.get("title") or "")
            title = str(work.get("title") or "").strip()
            if not title:
                continue
            doi = work.get("doi")
            abstract = reconstruct_openalex_abstract(work.get("abstract_inverted_index"))
            authors = [
                str(a.get("author", {}).get("display_name"))
                for a in work.get("authorships", [])
                if isinstance(a, dict) and a.get("author", {}).get("display_name")
            ]
            pub_year = work.get("publication_year")
            primary_loc = work.get("primary_location") or {}
            source_obj = primary_loc.get("source") or {}
            venue = source_obj.get("display_name")
            oa_info = work.get("open_access") or {}
            oa_url = oa_info.get("oa_url")
            is_oa = bool(oa_info.get("is_oa"))
            licence_str = str(primary_loc.get("license") or ("open data" if is_oa else "publisher-copyright"))

            extraction = extract_publication_metadata(
                title=title,
                abstract=abstract,
                doi=str(doi) if doi else None,
                authors=authors,
                publication_year=int(pub_year) if pub_year else None,
                venue=str(venue) if venue else None,
                original_url=str(oa_url or work_id),
                licence=licence_str,
                target_basin=config.river_basin,
            )

            records.append(
                DiscoveredRecord(
                    record_id=_stable_record_id("lit_oa", doi or work_id),
                    source_id=self.source.source_id,
                    title=title,
                    data_category="scientific_publication",
                    provenance_class=PROVENANCE_PUBLISHED_SECONDARY,
                    publisher=str(venue or "OpenAlex Indexed Publisher"),
                    source_url=str(doi or work_id),
                    download_url=str(oa_url) if (is_oa and oa_url) else None,
                    publication_date=str(work.get("publication_date") or pub_year or ""),
                    licence=licence_str,
                    usage_restrictions=(
                        "Open-access publication; verify licence before redistribution."
                        if is_oa
                        else "Publisher copyright; metadata and abstract only."
                    ),
                    access_status=ACCESS_PUBLIC_OPEN if is_oa else ACCESS_AUTH_REQUIRED,
                    blocker_reason=(
                        None
                        if is_oa
                        else "Full text behind publisher paywall or not marked open-access."
                    ),
                    file_format=".pdf" if (is_oa and oa_url) else None,
                    temporal_coverage=(
                        {"start": str(pub_year), "end": str(pub_year)} if pub_year else None
                    ),
                    is_local_basin=extraction.is_local_basin,
                    abstract=abstract or None,
                    doi=str(doi) if doi else None,
                    extraction=extraction,
                    record_kind=RECORD_KIND_PUBLICATION_REFERENCE,
                    source_supports_category=False,
                    contains_actual_measurements=False,
                    measurement_validation_status="unverified_secondary",
                    raw_metadata={"provider": "openalex", "openalex_id": work_id},
                )
            )
        return records

    def _query_crossref(
        self,
        query: str,
        config: ResearchConfig,
    ) -> list[DiscoveredRecord]:
        params = {
            "query": query,
            "rows": max(1, min(config.max_results_per_source, 5)),
        }
        data, resp = self.http_client.get_json(self.CROSSREF_URL, params=params)
        if not isinstance(data, dict):
            if resp.blocker_reason:
                logger.warning("Crossref query '%s' failed: %s", query, resp.blocker_reason)
            return []

        records: list[DiscoveredRecord] = []
        items = data.get("message", {}).get("items", [])
        for item in items:
            titles = item.get("title") or []
            title = str(titles[0]).strip() if titles else ""
            if not title:
                continue
            doi = str(item.get("DOI") or "")
            abstract_raw = str(item.get("abstract") or "")
            abstract = re.sub(r"<[^>]+>", " ", abstract_raw).strip()
            authors = [
                f"{a.get('given', '')} {a.get('family', '')}".strip()
                for a in item.get("author", [])
                if isinstance(a, dict)
            ]
            pub_parts = (
                item.get("issued", {}).get("date-parts", [[None]])[0]
            )
            pub_year = int(pub_parts[0]) if (pub_parts and pub_parts[0]) else None
            container = item.get("container-title") or []
            venue = str(container[0]) if container else None
            publisher = str(item.get("publisher") or venue or "Crossref Publisher")
            licences = item.get("license") or []
            lic_url = str(licences[0].get("URL")) if licences and isinstance(licences[0], dict) else "publisher-copyright"
            src_url = f"https://doi.org/{doi}" if doi else str(item.get("URL") or "")

            extraction = extract_publication_metadata(
                title=title,
                abstract=abstract,
                doi=doi or None,
                authors=authors,
                publication_year=pub_year,
                venue=venue,
                original_url=src_url,
                licence=lic_url,
                target_basin=config.river_basin,
            )

            records.append(
                DiscoveredRecord(
                    record_id=_stable_record_id("lit_cr", doi or title),
                    source_id=self.source.source_id,
                    title=title,
                    data_category="scientific_publication",
                    provenance_class=PROVENANCE_PUBLISHED_SECONDARY,
                    publisher=publisher,
                    source_url=src_url,
                    download_url=None,
                    publication_date=str(pub_year) if pub_year else None,
                    licence=lic_url,
                    usage_restrictions="Verify publisher licence before downloading full text.",
                    access_status=ACCESS_AUTH_REQUIRED,
                    blocker_reason="Crossref supplies metadata/DOI; full-text access depends on publisher.",
                    is_local_basin=extraction.is_local_basin,
                    abstract=abstract or None,
                    doi=doi or None,
                    extraction=extraction,
                    record_kind=RECORD_KIND_PUBLICATION_REFERENCE,
                    source_supports_category=False,
                    contains_actual_measurements=False,
                    measurement_validation_status="unverified_secondary",
                    raw_metadata={"provider": "crossref"},
                )
            )
        return records

    def discover(self, config: ResearchConfig) -> list[DiscoveredRecord]:
        seen_dois: set[str] = set()
        results: list[DiscoveredRecord] = []
        queries = config.search_queries or [
            f"{config.study_area_name} dam break flood inundation"
        ]
        for query in queries:
            for rec in self._query_openalex(query, config):
                dedup_key = (rec.doi or rec.title).lower().strip()
                if dedup_key not in seen_dois:
                    seen_dois.add(dedup_key)
                    results.append(rec)
            for rec in self._query_crossref(query, config):
                dedup_key = (rec.doi or rec.title).lower().strip()
                if dedup_key not in seen_dois:
                    seen_dois.add(dedup_key)
                    results.append(rec)
        return results[: config.max_results_per_source * 2]


class USGSM2MCatalogConnector(ResearchConnector):
    """Query USGS ScienceBase public catalog; flag EarthExplorer M2M auth blocker."""

    SCIENCEBASE_URL: str = "https://www.sciencebase.gov/catalog/items"

    def discover(self, config: ResearchConfig) -> list[DiscoveredRecord]:
        params = {
            "q": f"{config.river_basin} DEM OR bathymetry",
            "format": "json",
            "max": max(1, min(config.max_results_per_source, 5)),
        }
        data, resp = self.http_client.get_json(self.SCIENCEBASE_URL, params=params)
        records: list[DiscoveredRecord] = []
        if isinstance(data, dict):
            for item in data.get("items", []):
                item_id = str(item.get("id") or "")
                title = str(item.get("title") or item_id)
                link = item.get("link") or {}
                url = str(link.get("url") or f"https://www.sciencebase.gov/catalog/item/{item_id}")
                records.append(
                    DiscoveredRecord(
                        record_id=_stable_record_id("usgs", item_id or title),
                        source_id=self.source.source_id,
                        title=title,
                        data_category="dem_dtm",
                        provenance_class=PROVENANCE_REMOTELY_SENSED,
                        publisher=self.source.publisher,
                        source_url=url,
                        licence="Public Domain (U.S. Government Works)",
                        usage_restrictions="Verify spatial coverage for India/Cauvery.",
                        access_status=ACCESS_AUTH_REQUIRED,
                        blocker_reason=self.source.blocker_reason,
                        is_local_basin="cauvery" in title.lower() or "mettur" in title.lower(),
                        raw_metadata={"sciencebase_id": item_id},
                    )
                )

        if not records:
            records.append(
                DiscoveredRecord(
                    record_id=_stable_record_id("usgs", "earthexplorer_blocker"),
                    source_id=self.source.source_id,
                    title="USGS EarthExplorer M2M Asset Access (Authentication Required)",
                    data_category="dem_dtm",
                    provenance_class=PROVENANCE_REMOTELY_SENSED,
                    publisher=self.source.publisher,
                    source_url=self.source.portal_url,
                    licence="Public Domain",
                    usage_restrictions=self.source.usage_restrictions,
                    access_status=ACCESS_AUTH_REQUIRED,
                    blocker_reason=resp.blocker_reason or self.source.blocker_reason,
                )
            )
        return records


class NRSCBhuvanConnector(ResearchConnector):
    """Reuse existing DamSafe Bhuvan status and registry without bypassing auth."""

    def discover(self, config: ResearchConfig) -> list[DiscoveredRecord]:
        records: list[DiscoveredRecord] = []
        metadata_dir = config.catalogue_dir.parent
        bhuvan_meta_dir = (
            DEFAULT_BHUVAN_METADATA_DIR
            if metadata_dir == DEFAULT_BHUVAN_METADATA_DIR.parent
            else metadata_dir / "bhuvan"
        )
        status = get_bhuvan_status(metadata_dir=bhuvan_meta_dir)
        records.append(
            DiscoveredRecord(
                record_id=_stable_record_id("bhuvan", "portal_status"),
                source_id=self.source.source_id,
                title="NRSC Bhuvan CartoDEM Version-3 R1 (Interactive Portal)",
                data_category="dem_dtm",
                provenance_class=PROVENANCE_REMOTELY_SENSED,
                publisher=self.source.publisher,
                source_url=self.source.portal_url,
                licence=self.source.licence,
                usage_restrictions=self.source.usage_restrictions,
                access_status=self.source.access_status,
                blocker_reason=self.source.blocker_reason,
                spatial_coverage={"crs": "EPSG:4326", "bbox_query": config.bbox_epsg4326},
                units="metres",
                horizontal_crs="EPSG:4326",
                vertical_datum=None,
                resolution="1 arc-second (~32 m)",
                record_kind=RECORD_KIND_PORTAL_REFERENCE,
                source_supports_category=True,
                contains_actual_measurements=False,
                is_downloaded=False,
                is_locally_available=False,
                measurement_validation_status="unverified_portal_only",
                raw_metadata={
                    "extracted_dem_count": status["extracted_dem_count"],
                    "quota_remaining_today": status["quota_remaining_today"],
                },
            )
        )

        # Inventory any Bhuvan DEMs already registered in the local DatasetRegistry.
        if metadata_dir.exists():
            registry = DatasetRegistry(metadata_dir=metadata_dir)
            for ds in registry.list_datasets():
                if ds.original_source and "bhuvan" in ds.original_source.lower():
                    records.append(
                        DiscoveredRecord(
                            record_id=f"bhuvan_local_{ds.sha256_checksum[:12]}",
                            source_id=self.source.source_id,
                            title=ds.dataset_name,
                            data_category="dem_dtm",
                            provenance_class=PROVENANCE_REMOTELY_SENSED,
                            publisher=ds.original_source,
                            source_url=ds.source_url or self.source.portal_url,
                            publication_date=ds.acquisition_date,
                            licence=self.source.licence,
                            usage_restrictions="Already acquired locally; raw file preserved.",
                            access_status=ACCESS_LOCAL_EXISTING,
                            file_format=ds.file_format,
                            spatial_coverage=ds.spatial_bounds,
                            units=ds.measurement_units,
                            horizontal_crs=ds.horizontal_crs,
                            vertical_datum=ds.vertical_datum,
                            resolution=(
                                f"{ds.spatial_resolution_m} m"
                                if ds.spatial_resolution_m
                                else None
                            ),
                            record_kind=RECORD_KIND_DATASET,
                            source_supports_category=True,
                            contains_actual_measurements=False,
                            is_downloaded=True,
                            is_locally_available=True,
                            measurement_validation_status="not_applicable",
                            raw_metadata={
                                "dataset_id": ds.dataset_id,
                                "sha256_checksum": ds.sha256_checksum,
                                "original_filename": ds.original_filename,
                            },
                        )
                    )
        return records


class TNAgrisnetConnector(ResearchConnector):
    """Attempt to read public daily reservoir status tables from TN Agrisnet."""

    _ALTERNATIVE_URL: str = "https://www.tnagrisnet.tn.gov.in/home/reservoir/"

    def _candidate_endpoints(self) -> list[str]:
        primary = self.source.api_endpoint or self.source.portal_url
        urls = [primary]
        if self._ALTERNATIVE_URL.rstrip("/") != primary.rstrip("/"):
            urls.append(self._ALTERNATIVE_URL)
        return urls

    def discover(self, config: ResearchConfig) -> list[DiscoveredRecord]:
        endpoints = self._candidate_endpoints()
        last_endpoint = endpoints[0]
        last_resp = None
        last_tables_found = 0

        for endpoint in endpoints:
            last_endpoint = endpoint
            resp = self.http_client.request(endpoint, method="GET")
            last_resp = resp
            if resp.blocked or not (200 <= resp.status < 300):
                continue

            html_text = resp.text("utf-8")
            tables = extract_html_tables(html_text)
            last_tables_found = len(tables)
            mettur_rows: list[list[str]] = []
            for tbl in tables:
                for row in tbl.get("rows", []):
                    if any(
                        "mettur" in str(cell).lower() or "stanley" in str(cell).lower()
                        for cell in row
                    ):
                        mettur_rows.append(row)

            if mettur_rows:
                return [
                    DiscoveredRecord(
                        record_id=_stable_record_id("agrisnet", f"mettur_{len(mettur_rows)}"),
                        source_id=self.source.source_id,
                        title="Tamil Nadu Agrisnet — Mettur Dam Daily Reservoir Status",
                        data_category="historical_reservoir_levels",
                        provenance_class=PROVENANCE_DIRECTLY_OBSERVED,
                        publisher=self.source.publisher,
                        source_url=endpoint,
                        licence=self.source.licence,
                        usage_restrictions=self.source.usage_restrictions,
                        access_status=ACCESS_PUBLIC_OPEN,
                        units="verify (typically ft, TMC, cusecs)",
                        vertical_datum=None,
                        record_kind=RECORD_KIND_MEASUREMENT_RECORD,
                        source_supports_category=True,
                        contains_actual_measurements=True,
                        is_downloaded=False,
                        is_locally_available=False,
                        measurement_validation_status="verified_empirical",
                        raw_metadata={"mettur_rows": mettur_rows},
                    )
                ]

        if last_resp is not None and last_resp.blocked:
            return [
                DiscoveredRecord(
                    record_id=_stable_record_id("agrisnet", last_endpoint),
                    source_id=self.source.source_id,
                    title="Tamil Nadu Agrisnet Reservoir Report (Blocked)",
                    data_category="historical_reservoir_levels",
                    provenance_class=PROVENANCE_ESTIMATED,
                    publisher=self.source.publisher,
                    source_url=last_endpoint,
                    licence=self.source.licence,
                    usage_restrictions=self.source.usage_restrictions,
                    access_status=ACCESS_AUTH_REQUIRED,
                    blocker_reason=last_resp.blocker_reason,
                    record_kind=RECORD_KIND_PORTAL_REFERENCE,
                    source_supports_category=True,
                    contains_actual_measurements=False,
                    measurement_validation_status="unverified_portal_only",
                )
            ]
        if last_resp is None or not (200 <= last_resp.status < 300):
            status_code = last_resp.status if last_resp is not None else 0
            reason = last_resp.blocker_reason if last_resp is not None else "No response"
            return [
                DiscoveredRecord(
                    record_id=_stable_record_id("agrisnet", last_endpoint),
                    source_id=self.source.source_id,
                    title="Tamil Nadu Agrisnet Reservoir Report (Unreachable)",
                    data_category="historical_reservoir_levels",
                    provenance_class=PROVENANCE_ESTIMATED,
                    publisher=self.source.publisher,
                    source_url=last_endpoint,
                    licence=self.source.licence,
                    usage_restrictions=self.source.usage_restrictions,
                    access_status=ACCESS_UNREACHABLE,
                    blocker_reason=reason or f"HTTP {status_code}",
                    record_kind=RECORD_KIND_PORTAL_REFERENCE,
                    source_supports_category=True,
                    contains_actual_measurements=False,
                    measurement_validation_status="unverified_portal_only",
                )
            ]

        return [
            DiscoveredRecord(
                record_id=_stable_record_id("agrisnet", "no_mettur_table"),
                source_id=self.source.source_id,
                title="Tamil Nadu Agrisnet Reservoir Report (Mettur Row Not Parsed)",
                data_category="historical_reservoir_levels",
                provenance_class=PROVENANCE_ESTIMATED,
                publisher=self.source.publisher,
                source_url=last_endpoint,
                licence=self.source.licence,
                usage_restrictions=self.source.usage_restrictions,
                access_status=ACCESS_PUBLIC_OPEN,
                blocker_reason=(
                    "Page responded HTTP 200 but no static HTML table row for "
                    "Mettur/Stanley Reservoir was found (may be JS-rendered)."
                ),
                record_kind=RECORD_KIND_PORTAL_REFERENCE,
                source_supports_category=True,
                contains_actual_measurements=False,
                is_downloaded=False,
                is_locally_available=False,
                measurement_validation_status="unverified_portal_only",
                raw_metadata={"tables_found": last_tables_found},
            )
        ]


class PortalBlockerConnector(ResearchConnector):
    """Documents official agencies without public unauthenticated APIs.

    Portal URLs are NEVER classified as empirical measurements or acquired
    datasets.
    """

    def discover(self, config: ResearchConfig) -> list[DiscoveredRecord]:
        category = (
            self.source.supported_categories[0]
            if self.source.supported_categories
            else "scientific_publication"
        )
        return [
            DiscoveredRecord(
                record_id=_stable_record_id(self.source.source_id, self.source.portal_url),
                source_id=self.source.source_id,
                title=f"{self.source.name} — Official Portal (Manual/Restricted Access)",
                data_category=category,
                provenance_class=PROVENANCE_ESTIMATED,
                publisher=self.source.publisher,
                source_url=self.source.portal_url,
                licence=self.source.licence,
                usage_restrictions=self.source.usage_restrictions,
                access_status=self.source.access_status,
                blocker_reason=self.source.blocker_reason,
                record_kind=RECORD_KIND_PORTAL_REFERENCE,
                source_supports_category=True,
                contains_actual_measurements=False,
                is_downloaded=False,
                is_locally_available=False,
                measurement_validation_status="unverified_portal_only",
                raw_metadata={"supported_categories": list(self.source.supported_categories)},
            )
        ]


def build_connectors(
    enabled_sources: list[str] | None = None,
    http_client: SafeHTTPClient | None = None,
) -> list[ResearchConnector]:
    """Instantiate connector objects for the requested source IDs."""
    client = http_client if http_client is not None else SafeHTTPClient()
    source_map = get_source_map()
    ids = enabled_sources if enabled_sources else list(source_map.keys())
    connectors: list[ResearchConnector] = []

    for src_id in ids:
        src = source_map.get(src_id)
        if src is None:
            logger.warning("Unknown research source ID skipped: %s", src_id)
            continue
        if src_id == "copernicus_cdse":
            connectors.append(CopernicusCDSEConnector(src, client))
        elif src_id == "nasa_earthdata":
            connectors.append(NASAEarthdataCMRConnector(src, client))
        elif src_id == "scientific_literature":
            connectors.append(ScientificLiteratureConnector(src, client))
        elif src_id == "usgs_earthexplorer":
            connectors.append(USGSM2MCatalogConnector(src, client))
        elif src_id == "nrsc_bhuvan":
            connectors.append(NRSCBhuvanConnector(src, client))
        elif src_id == "tn_agrisnet":
            from damsafe.research.mettur_reservoir import (
                MetturReservoirObservationsConnector,
            )

            connectors.append(MetturReservoirObservationsConnector(src, client))
        elif src_id == "mettur_eac":
            from damsafe.research.elevation_capacity import (
                OFFICIAL_EAC_SOURCES,
                ElevationCapacityConnector,
            )

            eac_urls = tuple(item["url"] for item in OFFICIAL_EAC_SOURCES)
            connectors.append(
                ElevationCapacityConnector(src, client, candidate_urls=eac_urls)
            )
        elif src_id == "cauvery_bathymetry":
            from damsafe.research.bathymetry import CauveryBathymetryConnector

            connectors.append(CauveryBathymetryConnector(src, client))
        elif src_id == "cauvery_cross_sections":
            from damsafe.research.cross_sections import CauveryCrossSectionConnector

            connectors.append(CauveryCrossSectionConnector(src, client))
        else:
            connectors.append(PortalBlockerConnector(src, client))
    return connectors
