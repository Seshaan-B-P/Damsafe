"""Command-line interface for DamSafe.

Supports:

.. code-block:: powershell

    python -m damsafe --help
    python -m damsafe --version
    python -m damsafe doctor
    python -m damsafe data --help
    python -m damsafe data register --help
    python -m damsafe data inspect --help
    python -m damsafe data list

The ``doctor`` command reports installed and unavailable dependencies and
simulation engines without executing any simulation.

The ``data`` command group registers, inspects, and lists scientific
datasets.  Raw source files are never modified.
"""

from __future__ import annotations

import argparse
import importlib
import sys

from damsafe import __version__
from damsafe.core.config import load_config
from damsafe.core.logging import get_logger, setup_logging
from damsafe.core.paths import (
    DATA_DIR,
    DOCS_DIR,
    MODELS_DIR,
    OUTPUTS_DIR,
    PROJECT_ROOT,
    SCRIPTS_DIR,
)
from damsafe.data.bhuvan import (
    INITIAL_METTUR_AOI,
    BoundingBox,
    assess_imported_bhuvan_dems,
    generate_aoi_manifest,
    get_bhuvan_status,
    import_bhuvan_incoming,
    open_bhuvan_portal,
    save_aoi_manifest,
)
from damsafe.data.dem_inspection import (
    RasterioUnavailableError,
    compute_elevation_statistics,
    inspect_geotiff,
)
from damsafe.data.registry import DatasetRegistry
from damsafe.data.terrain_quality import (
    DEFAULT_BLOCK_SIZE,
    TERRAIN_TYPE_BATHYMETRY,
    TERRAIN_TYPE_LAND_DEM,
    assess_terrain_dem,
)
from damsafe.engines.delft3d.detector import detect_delft3dfm
from damsafe.engines.dualsphysics.detector import detect_dualsphysics
from damsafe.pipeline.runner import (
    PipelineConfig,
    get_pipeline_status,
    run_pipeline,
)
from damsafe.pipeline.validation import STATUS_FAIL
from damsafe.preprocessing.crs import (
    CRSUnavailableError,
    compare_crs,
    identify_crs,
)
from damsafe.preprocessing.dem_clipping import (
    ClippingUnavailableError,
    clip_raster,
)
from damsafe.preprocessing.dem_resampling import (
    ResamplingUnavailableError,
    resample_raster,
)
from damsafe.preprocessing.raster_processing import (
    RasterProcessingUnavailableError,
    reproject_raster,
)
from damsafe.research.models import ResearchConfig
from damsafe.research.workflow import (
    get_research_status,
    run_acquire,
    run_discover,
)

logger = get_logger(__name__)


def _check_module(module_name: str) -> tuple[bool, str | None]:
    """Check whether a Python module can be imported.

    Args:
        module_name: The module name to check (e.g. ``"numpy"``).

    Returns:
        A tuple of ``(available, version_or_none)``.  Version is ``None``
        if the module is available but its version cannot be determined.
    """
    try:
        module = importlib.import_module(module_name)
    except ImportError:
        return False, None
    version = vars(module).get("__version__")
    return True, version


def _format_dependency(name: str, available: bool, version: str | None) -> str:
    """Format a single dependency line for the doctor report."""
    if available:
        ver = version or "version unknown"
        return f"  [OK]   {name}: {ver}"
    return f"  [MISS] {name}: not installed"


def _format_engine(info) -> str:
    """Format an engine info object for the doctor report."""
    lines = []
    status = "[OK]  " if info.available else "[MISS]"
    lines.append(f"  {status} {info.__class__.__name__.replace('Info', '')}:")
    lines.append(f"        available: {info.available}")
    lines.append(f"        executable: {info.executable_path}")
    lines.append(f"        version: {info.version or 'not recorded'}")
    lines.append(f"        cpu_only: {info.cpu_only}")
    if info.notes:
        lines.append(f"        notes: {info.notes}")
    return "\n".join(lines)


def _cmd_doctor() -> int:
    """Run the ``doctor`` environment diagnostic command.

    Returns:
        Exit code (0 always — doctor is informational, not a pass/fail
        gate).
    """
    config = load_config()
    setup_logging(config)

    print("=" * 68)
    print("DamSafe — Environment Doctor Report")
    print("=" * 68)
    print(f"Version:       {__version__}")
    print(f"Project root:  {PROJECT_ROOT}")
    print(f"Python:        {sys.version.split()[0]} ({sys.executable})")
    print(f"Log level:     {config.log_level}")
    print(f"CPU only:      {config.cpu_only}")
    print(f"Max RAM (GB):  {config.max_ram_gb}")
    print(f"Sequential engines: {config.sequential_engines}")
    print()

    # Directories
    print("Project directories:")
    for label, path in [
        ("data", DATA_DIR),
        ("data/raw", DATA_DIR / "raw"),
        ("data/processed", DATA_DIR / "processed"),
        ("data/metadata", DATA_DIR / "metadata"),
        ("models", MODELS_DIR),
        ("outputs", OUTPUTS_DIR),
        ("docs", DOCS_DIR),
        ("scripts", SCRIPTS_DIR),
    ]:
        exists = path.exists()
        print(f"  [{'OK ' if exists else 'MISS'}] {label}: {path}")
    print()

    # Core Python modules (stdlib)
    print("Core Python modules (stdlib):")
    for mod in ["pathlib", "dataclasses", "argparse", "logging", "os", "sys"]:
        available, version = _check_module(mod)
        print(_format_dependency(mod, available, version))
    print()

    # Numerical (optional)
    print("Numerical (optional — damsafe[numerical]):")
    for mod in ["numpy", "scipy"]:
        available, version = _check_module(mod)
        print(_format_dependency(mod, available, version))
    print()

    # GIS (optional)
    print("GIS / geospatial (optional — damsafe[gis]):")
    for mod in ["rasterio", "geopandas", "pyproj", "shapely", "osgeo"]:
        available, version = _check_module(mod)
        print(_format_dependency(mod, available, version))
    print()

    # Plotting (optional)
    print("Plotting (optional — damsafe[plotting]):")
    available, version = _check_module("matplotlib")
    print(_format_dependency("matplotlib", available, version))
    print()

    # Testing (optional)
    print("Testing (optional — damsafe[testing]):")
    available, version = _check_module("pytest")
    print(_format_dependency("pytest", available, version))
    print()

    # Simulation engines
    print("Simulation engines (external — CPU only):")
    sph = detect_dualsphysics()
    print(_format_engine(sph))
    print()
    delft = detect_delft3dfm()
    print(_format_engine(delft))
    print()

    # Summary
    print("=" * 68)
    print("Summary")
    print("=" * 68)
    if not (sph.available or delft.available):
        print(
            "No simulation engines were detected on this machine.  "
            "Install DualSPHysics (Windows CPU build) and Delft3D FM, then set "
            "DAMSAFE_DUALSPHYSICS_EXECUTABLE and DAMSAFE_DELFT3D_EXECUTABLE "
            "or add them to PATH."
        )
    else:
        print("Simulation engine(s) detected on this machine.")
    gis_modules = ["rasterio", "pyproj", "geopandas", "shapely", "osgeo"]
    gis_available = any(_check_module(m)[0] for m in gis_modules)
    if not gis_available:
        print(
            "No GIS packages are installed.  Install damsafe[gis] when ready to "
            "perform DEM reprojection and SHP/KML export."
        )
    else:
        print(
            "GIS packages detected.  GIS preprocessing operations are available."
        )
    print("No simulations are executed by this command.  See AGENTS.md §9.")
    print()

    return 0


def _cmd_version() -> int:
    """Print the application version."""
    print(f"DamSafe {__version__}")
    return 0


def _cmd_data_list(args: argparse.Namespace) -> int:
    """List all registered datasets."""
    registry = DatasetRegistry()
    datasets = registry.list_datasets()
    if not datasets:
        print("No datasets registered.")
        return 0
    print(f"{'DATASET ID':<38} {'CATEGORY':<16} {'PROVENANCE':<12} {'FILENAME'}")
    print("-" * 90)
    for meta in datasets:
        print(
            f"{meta.dataset_id:<38} {meta.data_category:<16} "
            f"{meta.provenance:<12} {meta.original_filename}"
        )
    return 0


def _cmd_data_register(args: argparse.Namespace) -> int:
    """Register a dataset from the command line."""
    from pathlib import Path

    file_path = Path(args.file)
    registry = DatasetRegistry()

    try:
        metadata = registry.register(
            file_path=file_path,
            data_category=args.data_type,
            provenance=args.provenance,
            dataset_name=args.name,
            original_source=args.source,
            source_url=args.url,
            acquisition_date=args.acquisition_date,
            horizontal_crs=args.horizontal_crs,
            vertical_datum=args.vertical_datum,
            spatial_resolution_m=args.resolution,
            measurement_units=args.units,
            verification_status=args.verification_status,
        )
    except FileNotFoundError as exc:
        print(f"Error: {exc}")
        return 1
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    print(f"Registered dataset: {metadata.dataset_id}")
    print(f"  Name:        {metadata.dataset_name}")
    print(f"  Category:    {metadata.data_category}")
    print(f"  Provenance:  {metadata.provenance}")
    print(f"  File:        {metadata.original_filename}")
    print(f"  Size:        {metadata.file_size_bytes} bytes")
    print(f"  Checksum:    {metadata.sha256_checksum}")
    print(f"  Verified:    {metadata.verification_status}")
    print(f"  CRS:         {metadata.horizontal_crs or 'not set'}")
    print(f"  Datum:       {metadata.vertical_datum or 'not set'}")
    return 0


def _cmd_data_bhuvan_prepare_aoi(args: argparse.Namespace) -> int:
    """Validate and save a Bhuvan CartoDEM AOI manifest."""
    from pathlib import Path

    try:
        if any(v is not None for v in (args.west, args.south, args.east, args.north)):
            if any(v is None for v in (args.west, args.south, args.east, args.north)):
                print("Error: specify all of --west, --south, --east, --north, or none for default Mettur AOI.")
                return 1
            bbox = BoundingBox(
                west=args.west,
                south=args.south,
                east=args.east,
                north=args.north,
            )
        else:
            bbox = INITIAL_METTUR_AOI
        manifest = generate_aoi_manifest(
            bbox=bbox,
            aoi_name=args.name,
            selected_tiles=args.tile or [],
        )
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    output_path = Path(args.output) if args.output else None
    saved = save_aoi_manifest(manifest, output_path=output_path)

    print(f"Saved Bhuvan AOI manifest: {saved}")
    print(f"  Product:       {manifest.category} / {manifest.product}")
    print(f"  CRS:           {manifest.crs}")
    print(f"  Bounds:        {manifest.bounds}")
    print(f"  Daily limit:   {manifest.daily_download_limit} downloads/day")
    print(f"  Final domain:  {manifest.is_final_simulation_domain}")
    print(f"  Portal URL:    {manifest.portal_url}")
    if manifest.selected_tiles:
        print(f"  Selected tiles:{', '.join(manifest.selected_tiles)}")
    if args.open_browser:
        opened = open_bhuvan_portal()
        print(f"  Browser opened:{opened}")
    return 0


def _cmd_data_bhuvan_open_portal(args: argparse.Namespace) -> int:
    """Open the official NRSC Bhuvan portal for interactive authentication."""
    opened = open_bhuvan_portal()
    print(f"Official Bhuvan portal launch attempted (opened={opened}).")
    print("Authenticate interactively in your browser and save downloads to:")
    print("  data/raw/dem/bhuvan/incoming/")
    return 0


def _cmd_data_bhuvan_import(args: argparse.Namespace) -> int:
    """Safely inspect, archive, extract, and register incoming Bhuvan files."""
    from pathlib import Path

    from damsafe.data.registry import DatasetRegistry

    registry = (
        DatasetRegistry(metadata_dir=Path(args.metadata_dir))
        if args.metadata_dir
        else None
    )
    meta_dir = Path(args.metadata_dir) / "bhuvan" if args.metadata_dir else None

    try:
        summary = import_bhuvan_incoming(
            incoming_dir=Path(args.incoming_dir) if args.incoming_dir else None,
            archive_dir=Path(args.archive_dir) if args.archive_dir else None,
            extract_dir=Path(args.extract_dir) if args.extract_dir else None,
            metadata_dir=meta_dir,
            registry=registry,
            provenance=args.provenance,
            download_date=args.download_date,
            run_assessment=args.assess,
        )
    except (ValueError, RasterioUnavailableError) as exc:
        print(f"Error: {exc}")
        return 1

    print(f"Bhuvan import summary ({summary.incoming_dir}):")
    print(f"  Imported:   {summary.imported_count}")
    print(f"  Duplicates: {summary.duplicate_count}")
    print(f"  Rejected:   {summary.rejected_count}")
    print(f"  Quota today:{summary.quota_used_today} used / {summary.quota_remaining_today} remaining")
    for item in summary.items:
        print(f"  [{item.status.upper()}] {Path(item.source_file).name}: {item.notes}")
    return 0


def _cmd_data_bhuvan_assess(args: argparse.Namespace) -> int:
    """Run terrain quality assessment on imported Bhuvan DEM rasters."""
    from pathlib import Path

    try:
        results = assess_imported_bhuvan_dems(
            extract_dir=Path(args.extract_dir) if args.extract_dir else None,
            archive_dir=Path(args.archive_dir) if args.archive_dir else None,
            report_dir=Path(args.report_dir) if args.report_dir else None,
            provenance=args.provenance,
            vertical_datum=args.vertical_datum,
            block_size=args.block_size,
        )
    except (ValueError, RasterioUnavailableError) as exc:
        print(f"Error: {exc}")
        return 1

    if not results:
        print("No imported Bhuvan DEM raster files found to assess.")
        return 0

    for report, report_path in results:
        print(
            f"Assessed {Path(report.file_path).name}: "
            f"valid={report.is_valid_geotiff}, crs={report.crs or 'missing'}, "
            f"datum={report.vertical_datum_status}, report={report_path}"
        )
    return 0


def _cmd_data_bhuvan_status(args: argparse.Namespace) -> int:
    """Print status of local Bhuvan CartoDEM directories, manifest, and quota."""
    from pathlib import Path

    status = get_bhuvan_status(
        incoming_dir=Path(args.incoming_dir) if args.incoming_dir else None,
        archive_dir=Path(args.archive_dir) if args.archive_dir else None,
        extract_dir=Path(args.extract_dir) if args.extract_dir else None,
        metadata_dir=Path(args.metadata_dir) if args.metadata_dir else None,
    )
    print("=" * 68)
    print("DamSafe — Bhuvan CartoDEM Status")
    print("=" * 68)
    print(f"Portal:           {status['portal_url']}")
    print(f"Product:          {status['category']} / {status['product']}")
    print(f"AOI manifest:     {status['aoi_manifest_path']} (exists={status['aoi_manifest_exists']})")
    print(
        f"Daily quota ({status['quota_date']}): "
        f"{status['quota_used_today']} / {status['daily_limit']} used "
        f"({status['quota_remaining_today']} remaining)"
    )
    print(f"Incoming files:   {status['incoming_count']} ({status['incoming_dir']})")
    print(f"Archived files:   {status['archive_count']}")
    print(f"Extracted DEMs:   {status['extracted_dem_count']}")
    print(f"Quality reports:  {status['quality_report_count']}")
    return 0


def _cmd_data_assess(args: argparse.Namespace) -> int:
    """Run terrain quality assessment on a DEM GeoTIFF without modifying it."""
    from pathlib import Path

    from damsafe.core.paths import DATA_RAW_DIR

    file_path = Path(args.file)
    output_json = Path(args.output_json) if args.output_json else None

    if output_json is not None:
        resolved_out = output_json.resolve()
        if resolved_out == file_path.resolve():
            print("Error: --output-json must not overwrite the source file.")
            return 1
        if resolved_out.is_relative_to(DATA_RAW_DIR.resolve()):
            print("Error: --output-json must not write inside data/raw/.")
            return 1

    try:
        report = assess_terrain_dem(
            file_path=file_path,
            provenance=args.provenance,
            vertical_datum=args.vertical_datum,
            terrain_type=args.terrain_type,
            block_size=args.block_size,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}")
        return 1
    except RasterioUnavailableError as exc:
        print(f"Error: {exc}")
        return 1

    print("=" * 68)
    print("DamSafe — Terrain Quality Assessment Report")
    print("=" * 68)
    print(f"File:          {report.file_path}")
    print(f"Size (bytes):  {report.file_size_bytes}")
    print(f"SHA-256:       {report.sha256_checksum}")
    print(f"Valid GeoTIFF: {report.is_valid_geotiff}")
    print(f"Terrain type:  {report.terrain_type}")
    print(f"Provenance:    {report.provenance}")
    print(f"CRS:           {report.crs or 'missing'} ({report.crs_status})")
    print(f"Vertical datum:{' ' + report.vertical_datum if report.vertical_datum else ' not specified'} ({report.vertical_datum_status})")

    if report.is_valid_geotiff:
        print(f"Dimensions:    {report.width} x {report.height} ({report.band_count} band(s))")
        print(f"Resolution:    {report.pixel_resolution_x} x {report.pixel_resolution_y} ({report.crs_units or 'unknown units'})")
        print(f"NoData:        {report.nodata_value if report.nodata_defined else 'not defined'}")
        print(f"Block size:    {report.block_size} px (windowed stats)")
        if report.elevation_min is not None:
            print(f"Elevation min: {report.elevation_min:.4f}")
            print(f"Elevation max: {report.elevation_max:.4f}")
            print(f"Elevation mean:{report.elevation_mean:.4f}")
            print(f"Elevation std: {report.elevation_std:.4f}")
        print(
            f"Valid pixels:  {report.valid_pixel_count} / {report.total_pixel_count} "
            f"(NoData/invalid: {report.nodata_pixel_count})"
        )

    print(f"Note:          {report.bathymetry_limitation_note}")

    if report.issues:
        print("Issues:")
        for issue in report.issues:
            print(f"  [ISSUE] {issue}")
    if report.warnings:
        print("Warnings:")
        for warning in report.warnings:
            print(f"  [WARN]  {warning}")

    if output_json is not None:
        output_json.parent.mkdir(parents=True, exist_ok=True)
        output_json.write_text(report.to_json(indent=2), encoding="utf-8")
        print(f"Report written: {output_json}")

    return 0 if report.is_valid_geotiff else 1


def _cmd_data_inspect(args: argparse.Namespace) -> int:
    """Inspect a dataset file from the command line."""
    from pathlib import Path

    file_path = Path(args.file)

    if not file_path.exists():
        print(f"Error: File not found: {file_path}")
        return 1

    print(f"File: {file_path}")
    print(f"Size: {file_path.stat().st_size} bytes")

    try:
        meta = inspect_geotiff(file_path)
    except RasterioUnavailableError as exc:
        print(f"  GeoTIFF inspection: {exc}")
        return 0

    print(f"  Width:        {meta.width}")
    print(f"  Height:       {meta.height}")
    print(f"  Bands:        {meta.band_count}")
    print(f"  CRS:          {meta.crs or 'not set'}")
    print(f"  Transform:    {meta.transform}")
    print(f"  Resolution:   {meta.pixel_resolution_x} x {meta.pixel_resolution_y}")
    print(f"  Bounds:       {meta.bounds_minx}, {meta.bounds_miny}, {meta.bounds_maxx}, {meta.bounds_maxy}")
    print(f"  NoData:       {meta.nodata_value}")
    print(f"  Data type:    {meta.data_type}")
    print(f"  Compression:  {meta.compression}")

    if args.stats:
        try:
            stats = compute_elevation_statistics(file_path)
            print(f"  Elevation min:   {stats['min']}")
            print(f"  Elevation max:   {stats['max']}")
            print(f"  Elevation mean:  {stats['mean']}")
            print(f"  Valid pixels:    {stats['count']}")
        except RasterioUnavailableError as exc:
            print(f"  Elevation stats: {exc}")

    return 0


def _cmd_preprocess_inspect_crs(args: argparse.Namespace) -> int:
    """Inspect the CRS of a raster file."""
    from pathlib import Path

    file_path = Path(args.file)

    if not file_path.exists():
        print(f"Error: File not found: {file_path}")
        return 1

    if args.crs:
        try:
            identify_crs(args.crs)
        except CRSUnavailableError as exc:
            print(f"  CRS inspection: {exc}")
            return 0
        except ValueError as exc:
            print(f"Error: {exc}")
            return 1

    print(f"File: {file_path}")
    print(f"Size: {file_path.stat().st_size} bytes")

    try:
        import rasterio  # type: ignore[import-not-found]

        with rasterio.open(file_path) as src:
            src_crs = src.crs
            if src_crs is None:
                print("  CRS: None (missing)")
                print("  CRS valid: N/A")
                print("  Geographic: N/A")
                print("  Units: N/A")
                print(
                    "  Warning: No CRS assigned — do not assume a CRS "
                    "without verified source information."
                )
                return 0

            crs_str = str(src_crs)
            try:
                crs_info = identify_crs(crs_str)
            except CRSUnavailableError as exc:
                print(f"  CRS: {crs_str}")
                print(f"  CRS inspection error: {exc}")
                return 0

            print(f"  CRS: {crs_str}")
            print(f"  EPSG: {crs_info.epsg_code or 'not assigned'}")
            print(f"  Valid: {crs_info.is_valid}")
            print(f"  Geographic: {crs_info.is_geographic}")
            print(f"  Units: {crs_info.coordinate_units or 'unknown'}")

            if args.compare:
                try:
                    result = compare_crs(crs_str, args.compare)
                    print(f"  Compared to {args.compare}:")
                    print(f"    Equivalent: {result.are_equivalent}")
                    print(f"    Same datum: {result.same_datum}")
                    print(f"    Notes: {result.notes}")
                except (CRSUnavailableError, ValueError) as exc:
                    print(f"  CRS comparison error: {exc}")

    except ImportError:
        print("  CRS inspection: rasterio not installed")
        print("  Install damsafe[gis] to enable raster CRS inspection.")

    return 0


def _cmd_preprocess_reproject(args: argparse.Namespace) -> int:
    """Reproject a raster to a target CRS."""
    from pathlib import Path

    source_path = Path(args.file)

    if not source_path.exists():
        print(f"Error: File not found: {source_path}")
        return 1

    if args.target_crs is None:
        print("Error: --target-crs is required for reprojection")
        return 1

    try:
        result = reproject_raster(
            source_path=source_path,
            target_crs=args.target_crs,
            output_path=Path(args.output) if args.output else None,
            resolution_x=args.resolution_x,
            resolution_y=args.resolution_y,
            resampling=args.resampling,
        )
    except FileNotFoundError as exc:
        print(f"Error: {exc}")
        return 1
    except RasterProcessingUnavailableError as exc:
        print(f"Error: {exc}")
        return 0
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    print(f"Reprojected: {source_path.name}")
    print(f"  Source CRS:    {result.source_crs}")
    print(f"  Target CRS:    {result.target_crs}")
    print(f"  Output:        {result.output_path}")
    print(f"  Output size:   {result.output_width} x {result.output_height}")
    print(
        f"  Resolution:    {result.output_resolution_x} x {result.output_resolution_y}"
    )
    print(f"  NoData:        {result.nodata_value}")
    print(f"  Method:        {result.transformation_method}")
    print(f"  Timestamp:     {result.processing_timestamp}")
    return 0


def _cmd_preprocess_clip(args: argparse.Namespace) -> int:
    """Clip a raster to a bounding box."""
    from pathlib import Path

    source_path = Path(args.file)

    if not source_path.exists():
        print(f"Error: File not found: {source_path}")
        return 1

    try:
        bounds = (
            float(args.minx),
            float(args.miny),
            float(args.maxx),
            float(args.maxy),
        )
    except (TypeError, ValueError):
        print("Error: Invalid bounds values")
        return 1

    try:
        result = clip_raster(
            source_path=source_path,
            bounds=bounds,
            geometry_crs=args.geometry_crs,
            output_path=Path(args.output) if args.output else None,
            target_crs=args.target_crs,
            reproject_geometry=args.reproject_geometry,
        )
    except FileNotFoundError as exc:
        print(f"Error: {exc}")
        return 1
    except ClippingUnavailableError as exc:
        print(f"Error: {exc}")
        return 0
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    print(f"Clipped: {source_path.name}")
    print(f"  Source CRS:    {result.source_crs}")
    print(f"  Target CRS:    {result.target_crs}")
    print(f"  Geometry CRS:  {result.geometry_crs or 'not set'}")
    print(f"  Output:        {result.output_path}")
    print(f"  Output size:   {result.output_width} x {result.output_height}")
    print(f"  Clip bounds:   {result.clip_bounds}")
    print(f"  NoData:        {result.nodata_value}")
    print(f"  Timestamp:     {result.processing_timestamp}")
    return 0


def _cmd_preprocess_resample(args: argparse.Namespace) -> int:
    """Resample a raster to a target resolution."""
    from pathlib import Path

    source_path = Path(args.file)

    if not source_path.exists():
        print(f"Error: File not found: {source_path}")
        return 1

    try:
        result = resample_raster(
            source_path=source_path,
            resolution_x=args.resolution_x,
            resolution_y=args.resolution_y,
            output_path=Path(args.output) if args.output else None,
            method=args.method,
        )
    except FileNotFoundError as exc:
        print(f"Error: {exc}")
        return 1
    except ResamplingUnavailableError as exc:
        print(f"Error: {exc}")
        return 0
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    print(f"Resampled: {source_path.name}")
    print(f"  Source CRS:    {result.source_crs}")
    print(f"  Output:        {result.output_path}")
    print(f"  Output size:   {result.output_width} x {result.output_height}")
    print(
        f"  Resolution:    {result.output_resolution_x} x {result.output_resolution_y}"
    )
    print(f"  Method:        {result.method}")
    print(f"  NoData:        {result.nodata_value}")
    print(f"  Timestamp:     {result.processing_timestamp}")
    return 0


def _cmd_pipeline_run(args: argparse.Namespace) -> int:
    """Run the automated, stage-validated, resumable DamSafe pipeline."""
    from pathlib import Path

    from damsafe.core.paths import DATA_PROCESSED_DIR
    from damsafe.pipeline.runner import DEFAULT_PIPELINE_REPORT_DIR

    clip_bounds = (
        (args.clip_bounds[0], args.clip_bounds[1], args.clip_bounds[2], args.clip_bounds[3])
        if args.clip_bounds is not None
        else None
    )
    config = PipelineConfig(
        source_dem=Path(args.file),
        output_dir=Path(args.output_dir) if args.output_dir else DATA_PROCESSED_DIR,
        report_dir=Path(args.report_dir) if args.report_dir else DEFAULT_PIPELINE_REPORT_DIR,
        target_crs=args.target_crs,
        clip_bounds=clip_bounds,
        geometry_crs=args.geometry_crs,
        reproject_geometry=args.reproject_geometry,
        resolution_x=args.resolution_x,
        resolution_y=args.resolution_y,
        resampling=args.resampling,
        provenance=args.provenance,
        vertical_datum=args.vertical_datum,
        declared_crs=args.declared_crs,
        block_size=args.block_size,
        resume=not args.no_resume,
        register_source=args.register,
        registry_metadata_dir=Path(args.registry_metadata_dir) if args.registry_metadata_dir else None,
        dry_run=args.dry_run,
    )

    report = run_pipeline(config)
    print("=" * 68)
    heading = "DamSafe — Pipeline Dry-Run Plan" if config.dry_run else "DamSafe — Automated Pipeline Validation Report"
    print(heading)
    print("=" * 68)
    print(f"Pipeline ID:    {report.pipeline_id}")
    print(f"Overall status: {report.overall_status}")
    if report.halted_at_stage:
        print(f"Halted stage:   {report.halted_at_stage}")
        print(f"Halt reason:    {report.halt_reason}")
    for stage in report.stages:
        reused_tag = " (resumed)" if stage.reused_from_cache else ""
        print(f"  [{stage.status:<7}] {stage.stage}{reused_tag}")
        for check in stage.checks:
            if check.status != "PASS":
                print(f"            - [{check.status}] {check.name}: {check.message}")
        planned = stage.metadata.get("planned_stages") if stage.metadata else None
        if planned:
            print("Planned stages (no files written):")
            for ps in planned:
                out_desc = ps.get("output_path") or "(read-only assessment)"
                print(f"            - {ps['stage']}: {out_desc}")
    if not config.dry_run:
        print(f"Report saved:   {config.report_dir / 'pipeline_report.json'}")
    return 1 if report.overall_status == STATUS_FAIL else 0


def _cmd_pipeline_status(args: argparse.Namespace) -> int:
    """Show the latest automated pipeline status and validation results."""
    from pathlib import Path

    status = get_pipeline_status(
        report_dir=Path(args.report_dir) if args.report_dir else None
    )
    print("=" * 68)
    print("DamSafe — Automated Pipeline Status")
    print("=" * 68)
    if not status["report_exists"]:
        print(f"No pipeline run recorded yet ({status['report_path']}).")
        return 0
    print(f"Pipeline ID:    {status['pipeline_id']}")
    print(f"Run timestamp:  {status['run_timestamp']}")
    print(f"Overall status: {status['overall_status']}")
    if status["halted_at_stage"]:
        print(f"Halted stage:   {status['halted_at_stage']}")
        print(f"Halt reason:    {status['halt_reason']}")
    print(f"Cached stages:  {', '.join(status['cached_stage_names']) or 'none'}")
    for stage in status["stages"]:
        reused_tag = " (resumed)" if stage.get("reused_from_cache") else ""
        print(f"  [{stage['status']:<7}] {stage['stage']}{reused_tag}")
    print(f"Report path:    {status['report_path']}")
    return 0


def _cmd_research_discover(args: argparse.Namespace) -> int:
    """Run scientific source discovery and update the research catalogue."""
    import json
    from pathlib import Path

    try:
        config = ResearchConfig.from_json_file(Path(args.config))
        overrides: dict[str, object] = {}
        if args.catalogue_dir:
            overrides["catalogue_dir"] = args.catalogue_dir
        if args.timeout is not None:
            overrides["request_timeout_s"] = args.timeout
        if args.retries is not None:
            overrides["max_retries"] = args.retries
        if overrides:
            config = ResearchConfig.from_dict({**config.to_dict(), **overrides})
        summary = run_discover(
            config,
            sources=args.source or None,
            refresh=args.refresh,
            dry_run=args.dry_run,
            offline=args.offline,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}")
        return 1

    if args.log_format == "json":
        print(json.dumps(summary, indent=2))
        return 0

    print("=" * 68)
    print("DamSafe — Scientific Research Discovery")
    print("=" * 68)
    print(f"Mode:             {summary['mode']}")
    print(f"Catalogue dir:    {summary['catalogue_dir']}")
    if summary["mode"] == "dry_run":
        print(f"Sources planned:  {', '.join(summary['sources'])}")
        print(f"Existing records: {summary['existing_record_count']}")
        return 0
    print(f"Sources queried:  {', '.join(summary['sources_queried'])}")
    print(f"Total records:    {summary['record_count']}")
    print(f"Quality summary:  {summary['quality_summary']}")
    print(f"Unresolved gaps:  {summary['unresolved_gap_count']}")
    print(f"Simulation ready: {summary['simulation_ready']}")
    return 0


def _cmd_research_acquire(args: argparse.Namespace) -> int:
    """Acquire permitted public datasets into ``data/raw/`` safely."""
    import json
    from pathlib import Path

    try:
        config = ResearchConfig.from_json_file(Path(args.config))
        if args.catalogue_dir:
            config = ResearchConfig.from_dict(
                {**config.to_dict(), "catalogue_dir": args.catalogue_dir}
            )
        summary = run_acquire(
            config,
            sources=args.source or None,
            resume=args.resume,
            dry_run=args.dry_run,
            limit=args.limit,
            enforce_licence=not args.skip_licence_check,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}")
        return 1

    if args.log_format == "json":
        print(json.dumps(summary, indent=2))
        return 0

    print("=" * 68)
    print("DamSafe — Scientific Data Acquisition")
    print("=" * 68)
    print(f"Mode:             {summary['mode']}")
    print(f"Processed items:  {summary['processed_count']}")
    print(f"Counts:           {summary['counts']}")
    print(f"Catalogue dir:    {summary['catalogue_dir']}")
    return 0


def _cmd_research_status(args: argparse.Namespace) -> int:
    """Show scientific research catalogue status and Gate 3 readiness."""
    import json
    from pathlib import Path

    status = get_research_status(
        catalogue_dir=Path(args.catalogue_dir) if args.catalogue_dir else None
    )
    if args.log_format == "json":
        print(json.dumps(status, indent=2))
        return 0

    print("=" * 68)
    print("DamSafe — Scientific Research Status & Readiness")
    print("=" * 68)
    print(f"Catalogue dir:    {status['catalogue_dir']} (exists={status['catalogue_exists']})")
    print(f"Study area:       {status['study_area_name'] or 'not discovered yet'}")
    print(f"Discovered items: {status['record_count']}")
    print(f"Acquisition log:  {status['acquisition_entry_count']} entries")
    print(f"Quality summary:  {status['data_quality_summary']}")
    print(
        f"Unresolved gaps:  {status['unresolved_gap_count']} "
        f"(critical={status['critical_gap_count']})"
    )
    readiness = status.get("readiness_assessment")
    if isinstance(readiness, dict):
        print(f"Simulation ready: {readiness.get('simulation_ready')}")
        print(f"Gate 3 status:    {readiness.get('gate3_status')}")
        datum = readiness.get("vertical_datum_compatibility", {})
        print(f"Vertical datum:   {datum.get('status')}")
        print(f"Available cats:   {', '.join(readiness.get('available_data_categories', [])) or 'none'}")
        print(f"Missing cats:     {', '.join(readiness.get('missing_data_categories', [])) or 'none'}")
    return 0


def _cmd_help(parser: argparse.ArgumentParser) -> int:
    """Print help and return 0."""
    parser.print_help()
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argument parser.

    Returns:
        A configured :class:`argparse.ArgumentParser`.
    """
    parser = argparse.ArgumentParser(
        prog="damsafe",
        description=(
            "DamSafe — Dam Break Inundation Modelling Using Hydrodynamic "
            "Modelling (SIH26161).  Desktop-first, CPU-only, genuine "
            "hydrodynamic simulation foundation."
        ),
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="Show the application version and exit.",
    )
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser(
        "doctor",
        help="Report installed and unavailable dependencies and simulation engines.",
    )

    # --- data subcommand group ---
    data_parser = subparsers.add_parser(
        "data",
        help="Register, inspect, and list scientific datasets.",
    )
    data_subparsers = data_parser.add_subparsers(dest="data_command")

    # data register
    register_parser = data_subparsers.add_parser(
        "register",
        help="Register an existing dataset from data/raw/.",
    )
    register_parser.add_argument(
        "file",
        help="Path to the dataset file to register.",
    )
    register_parser.add_argument(
        "--data-type",
        required=True,
        choices=["dem", "bathymetry", "cross_section", "dam_geometry", "land_use", "satellite"],
        help="Dataset category.",
    )
    register_parser.add_argument(
        "--provenance",
        required=True,
        choices=["surveyed", "estimated", "interpolated"],
        help="Provenance classification.",
    )
    register_parser.add_argument(
        "--name",
        help="Human-readable dataset name (defaults to file name).",
    )
    register_parser.add_argument(
        "--source",
        help="Publisher / agency / website.",
    )
    register_parser.add_argument(
        "--url",
        help="Source URL or reference.",
    )
    register_parser.add_argument(
        "--acquisition-date",
        help="ISO 8601 acquisition date (if known).",
    )
    register_parser.add_argument(
        "--horizontal-crs",
        help="Horizontal CRS (EPSG code or name).",
    )
    register_parser.add_argument(
        "--vertical-datum",
        help="Vertical datum name or ellipsoid.",
    )
    register_parser.add_argument(
        "--resolution",
        type=float,
        help="Spatial resolution in metres.",
    )
    register_parser.add_argument(
        "--units",
        help="Units of measurement (e.g. metres, feet).",
    )
    register_parser.add_argument(
        "--verification-status",
        choices=["unverified", "partially_verified", "verified"],
        default="unverified",
        help="Verification status (default: unverified).",
    )
    register_parser.set_defaults(func=_cmd_data_register)

    # data inspect
    inspect_parser = data_subparsers.add_parser(
        "inspect",
        help="Inspect a dataset file (GeoTIFF metadata via Rasterio).",
    )
    inspect_parser.add_argument(
        "file",
        help="Path to the dataset file to inspect.",
    )
    inspect_parser.add_argument(
        "--stats",
        action="store_true",
        help="Compute elevation statistics (requires Rasterio).",
    )
    inspect_parser.set_defaults(func=_cmd_data_inspect)

    # data list
    list_parser = data_subparsers.add_parser(
        "list",
        help="List all registered datasets.",
    )
    list_parser.set_defaults(func=_cmd_data_list)

    # data assess
    assess_parser = data_subparsers.add_parser(
        "assess",
        help="Validate a DEM GeoTIFF and produce a terrain quality report.",
    )
    assess_parser.add_argument(
        "file",
        help="Path to the DEM GeoTIFF file to assess.",
    )
    assess_parser.add_argument(
        "--provenance",
        choices=["surveyed", "estimated", "interpolated"],
        help="Provenance tag (default: recorded as unverified).",
    )
    assess_parser.add_argument(
        "--vertical-datum",
        help="Explicitly declared vertical datum (never assumed).",
    )
    assess_parser.add_argument(
        "--terrain-type",
        choices=[TERRAIN_TYPE_LAND_DEM, TERRAIN_TYPE_BATHYMETRY],
        default=TERRAIN_TYPE_LAND_DEM,
        help="Terrain surface classification (default: land_surface_dem).",
    )
    assess_parser.add_argument(
        "--block-size",
        type=int,
        default=DEFAULT_BLOCK_SIZE,
        help=f"Window size in pixels for block-based statistics (default: {DEFAULT_BLOCK_SIZE}).",
    )
    assess_parser.add_argument(
        "--output-json",
        help="Optional path to save the structured JSON quality report.",
    )
    assess_parser.set_defaults(func=_cmd_data_assess)

    # data bhuvan subcommand group
    bhuvan_parser = data_subparsers.add_parser(
        "bhuvan",
        help="NRSC Bhuvan CartoDEM AOI planning, import, assessment, and status.",
    )
    bhuvan_subparsers = bhuvan_parser.add_subparsers(dest="bhuvan_command")

    # data bhuvan prepare-aoi
    bhuvan_aoi = bhuvan_subparsers.add_parser(
        "prepare-aoi",
        help="Validate and generate a Bhuvan CartoDEM AOI manifest (EPSG:4326).",
    )
    bhuvan_aoi.add_argument("--west", type=float, help="West longitude in EPSG:4326.")
    bhuvan_aoi.add_argument("--south", type=float, help="South latitude in EPSG:4326.")
    bhuvan_aoi.add_argument("--east", type=float, help="East longitude in EPSG:4326.")
    bhuvan_aoi.add_argument("--north", type=float, help="North latitude in EPSG:4326.")
    bhuvan_aoi.add_argument(
        "--name",
        default="mettur_cauvery_initial",
        help="AOI identifier (default: mettur_cauvery_initial).",
    )
    bhuvan_aoi.add_argument(
        "--tile",
        action="append",
        help="Optional user-selected Bhuvan tile identifier (repeatable).",
    )
    bhuvan_aoi.add_argument(
        "--output",
        help="Optional output JSON path (default: data/metadata/bhuvan/aoi_manifest.json).",
    )
    bhuvan_aoi.add_argument(
        "--open-browser",
        action="store_true",
        help="Open the official Bhuvan portal after saving the manifest.",
    )
    bhuvan_aoi.set_defaults(func=_cmd_data_bhuvan_prepare_aoi)

    # data bhuvan open-portal
    bhuvan_open = bhuvan_subparsers.add_parser(
        "open-portal",
        help="Open the official NRSC Bhuvan portal for authenticated download.",
    )
    bhuvan_open.set_defaults(func=_cmd_data_bhuvan_open_portal)

    # data bhuvan import
    bhuvan_import = bhuvan_subparsers.add_parser(
        "import",
        help="Safely inspect, archive, extract, and register incoming Bhuvan files.",
    )
    bhuvan_import.add_argument("--incoming-dir", help="Incoming downloads directory.")
    bhuvan_import.add_argument("--archive-dir", help="Preserved archives directory.")
    bhuvan_import.add_argument("--extract-dir", help="Working extraction directory.")
    bhuvan_import.add_argument("--metadata-dir", help="Metadata/registry base directory.")
    bhuvan_import.add_argument(
        "--provenance",
        choices=["surveyed", "estimated", "interpolated"],
        default="estimated",
        help="Provenance tag for imported CartoDEM (default: estimated).",
    )
    bhuvan_import.add_argument(
        "--download-date",
        help="Download date in ISO 8601 YYYY-MM-DD format (default: today).",
    )
    bhuvan_import.add_argument(
        "--assess",
        action="store_true",
        help="Run terrain quality assessment and save JSON reports.",
    )
    bhuvan_import.set_defaults(func=_cmd_data_bhuvan_import)

    # data bhuvan assess
    bhuvan_assess = bhuvan_subparsers.add_parser(
        "assess",
        help="Run terrain quality assessment on imported Bhuvan DEMs.",
    )
    bhuvan_assess.add_argument("--extract-dir", help="Working extraction directory.")
    bhuvan_assess.add_argument("--archive-dir", help="Preserved archives directory.")
    bhuvan_assess.add_argument("--report-dir", help="Output directory for JSON reports.")
    bhuvan_assess.add_argument(
        "--provenance",
        choices=["surveyed", "estimated", "interpolated"],
        default="estimated",
        help="Provenance tag (default: estimated).",
    )
    bhuvan_assess.add_argument(
        "--vertical-datum",
        help="Explicitly declared vertical datum (never assumed).",
    )
    bhuvan_assess.add_argument(
        "--block-size",
        type=int,
        default=DEFAULT_BLOCK_SIZE,
        help=f"Window size for elevation stats (default: {DEFAULT_BLOCK_SIZE}).",
    )
    bhuvan_assess.set_defaults(func=_cmd_data_bhuvan_assess)

    # data bhuvan status
    bhuvan_status = bhuvan_subparsers.add_parser(
        "status",
        help="Show local Bhuvan CartoDEM workspace, manifest, and quota status.",
    )
    bhuvan_status.add_argument("--incoming-dir", help="Incoming downloads directory.")
    bhuvan_status.add_argument("--archive-dir", help="Preserved archives directory.")
    bhuvan_status.add_argument("--extract-dir", help="Working extraction directory.")
    bhuvan_status.add_argument("--metadata-dir", help="Bhuvan metadata directory.")
    bhuvan_status.set_defaults(func=_cmd_data_bhuvan_status)

    # --- preprocess subcommand group ---
    preprocess_parser = subparsers.add_parser(
        "preprocess",
        help="GIS preprocessing: inspect CRS, reproject, clip, resample.",
    )
    preprocess_subparsers = preprocess_parser.add_subparsers(dest="preprocess_command")

    # preprocess inspect-crs
    inspect_crs_parser = preprocess_subparsers.add_parser(
        "inspect-crs",
        help="Inspect and validate a raster's CRS.",
    )
    inspect_crs_parser.add_argument(
        "file",
        help="Path to the raster file.",
    )
    inspect_crs_parser.add_argument(
        "--crs",
        help="CRS identifier to validate (EPSG code or WKT).",
    )
    inspect_crs_parser.add_argument(
        "--compare",
        help="Compare the raster CRS against this CRS identifier.",
    )
    inspect_crs_parser.set_defaults(func=_cmd_preprocess_inspect_crs)

    # preprocess reproject
    reproject_parser = preprocess_subparsers.add_parser(
        "reproject",
        help="Reproject a raster to a target horizontal CRS.",
    )
    reproject_parser.add_argument(
        "file",
        help="Path to the source raster file.",
    )
    reproject_parser.add_argument(
        "--target-crs",
        required=True,
        help="Target CRS identifier (EPSG code or WKT). Required.",
    )
    reproject_parser.add_argument(
        "--output",
        help="Output path (default: data/processed/).",
    )
    reproject_parser.add_argument(
        "--resolution-x",
        type=float,
        help="Target pixel width in target CRS units.",
    )
    reproject_parser.add_argument(
        "--resolution-y",
        type=float,
        help="Target pixel height in target CRS units.",
    )
    reproject_parser.add_argument(
        "--resampling",
        choices=["nearest", "bilinear", "cubic", "average"],
        default="bilinear",
        help="Resampling method (default: bilinear).",
    )
    reproject_parser.set_defaults(func=_cmd_preprocess_reproject)

    # preprocess clip
    clip_parser = preprocess_subparsers.add_parser(
        "clip",
        help="Clip a raster to a bounding box.",
    )
    clip_parser.add_argument(
        "file",
        help="Path to the source raster file.",
    )
    clip_parser.add_argument(
        "--minx",
        type=float,
        required=True,
        help="Minimum X of clipping bounds.",
    )
    clip_parser.add_argument(
        "--miny",
        type=float,
        required=True,
        help="Minimum Y of clipping bounds.",
    )
    clip_parser.add_argument(
        "--maxx",
        type=float,
        required=True,
        help="Maximum X of clipping bounds.",
    )
    clip_parser.add_argument(
        "--maxy",
        type=float,
        required=True,
        help="Maximum Y of clipping bounds.",
    )
    clip_parser.add_argument(
        "--geometry-crs",
        help="CRS identifier for the clipping geometry bounds.",
    )
    clip_parser.add_argument(
        "--output",
        help="Output path (default: data/processed/).",
    )
    clip_parser.add_argument(
        "--target-crs",
        help="Target CRS for output (default: source raster CRS).",
    )
    clip_parser.add_argument(
        "--reproject-geometry",
        action="store_true",
        help="Reproject geometry bounds to match raster CRS.",
    )
    clip_parser.set_defaults(func=_cmd_preprocess_clip)

    # preprocess resample
    resample_parser = preprocess_subparsers.add_parser(
        "resample",
        help="Resample a raster to a target resolution.",
    )
    resample_parser.add_argument(
        "file",
        help="Path to the source raster file.",
    )
    resample_parser.add_argument(
        "--resolution-x",
        type=float,
        required=True,
        help="Target pixel width in source CRS units.",
    )
    resample_parser.add_argument(
        "--resolution-y",
        type=float,
        required=True,
        help="Target pixel height in source CRS units.",
    )
    resample_parser.add_argument(
        "--output",
        help="Output path (default: data/processed/).",
    )
    resample_parser.add_argument(
        "--method",
        choices=["nearest", "bilinear", "cubic", "average"],
        default="bilinear",
        help="Resampling method (default: bilinear).",
    )
    resample_parser.set_defaults(func=_cmd_preprocess_resample)

    # --- pipeline subcommand group ---
    pipeline_parser = subparsers.add_parser(
        "pipeline",
        help="Run or inspect the automated, stage-validated terrain pipeline.",
    )
    pipeline_subparsers = pipeline_parser.add_subparsers(dest="pipeline_command")

    # pipeline run
    pl_run = pipeline_subparsers.add_parser(
        "run",
        help="Run the full automated pipeline with preflight, validation, and resume.",
    )
    pl_run.add_argument("file", help="Path to source DEM GeoTIFF.")
    pl_run.add_argument("--target-crs", help="Optional target horizontal CRS (e.g. EPSG:32643).")
    pl_run.add_argument(
        "--clip-bounds",
        nargs=4,
        type=float,
        metavar=("MINX", "MINY", "MAXX", "MAXY"),
        help="Optional clipping bounding box.",
    )
    pl_run.add_argument("--geometry-crs", help="Explicit CRS for --clip-bounds.")
    pl_run.add_argument(
        "--reproject-geometry",
        action="store_true",
        help="Reproject clip bounds to match raster CRS.",
    )
    pl_run.add_argument("--resolution-x", type=float, help="Optional target pixel width.")
    pl_run.add_argument("--resolution-y", type=float, help="Optional target pixel height.")
    pl_run.add_argument(
        "--resampling",
        choices=["nearest", "bilinear", "cubic", "average"],
        default="bilinear",
        help="Resampling method (default: bilinear).",
    )
    pl_run.add_argument(
        "--provenance",
        choices=["surveyed", "estimated", "interpolated"],
        default="estimated",
        help="Dataset provenance tag (default: estimated).",
    )
    pl_run.add_argument("--vertical-datum", help="Explicitly declared vertical datum (never assumed).")
    pl_run.add_argument("--declared-crs", help="Expected CRS to check against raster metadata.")
    pl_run.add_argument(
        "--block-size",
        type=int,
        default=DEFAULT_BLOCK_SIZE,
        help=f"Window size for elevation stats (default: {DEFAULT_BLOCK_SIZE}).",
    )
    pl_run.add_argument("--output-dir", help="Output directory (default: data/processed/).")
    pl_run.add_argument("--report-dir", help="Validation report/state directory.")
    pl_run.add_argument("--no-resume", action="store_true", help="Re-run all stages from scratch.")
    pl_run.add_argument("--dry-run", action="store_true", help="Validate and print plan without writing any files.")
    pl_run.add_argument("--register", action="store_true", help="Register/validate source DEM in registry.")
    pl_run.add_argument("--registry-metadata-dir", help="Optional custom registry metadata directory.")
    pl_run.set_defaults(func=_cmd_pipeline_run)

    # pipeline status
    pl_status = pipeline_subparsers.add_parser(
        "status",
        help="Show latest automated pipeline status and validation results.",
    )
    pl_status.add_argument("--report-dir", help="Validation report/state directory.")
    pl_status.set_defaults(func=_cmd_pipeline_status)

    # --- research subcommand group ---
    research_parser = subparsers.add_parser(
        "research",
        help="Scientific data discovery, acquisition, catalogue, and readiness.",
    )
    research_subparsers = research_parser.add_subparsers(dest="research_command")

    res_discover = research_subparsers.add_parser(
        "discover",
        help="Discover datasets and publications from official/scientific sources.",
    )
    res_discover.add_argument(
        "--config",
        required=True,
        help="Path to research JSON config (e.g. configs/mettur_research.json).",
    )
    res_discover.add_argument(
        "--source",
        action="append",
        help="Limit discovery to specific source_id (repeatable).",
    )
    res_discover.add_argument(
        "--refresh",
        action="store_true",
        help="Discard cached discovery records and re-query all selected sources.",
    )
    res_discover.add_argument(
        "--dry-run",
        action="store_true",
        help="Print discovery plan without issuing network requests or writing files.",
    )
    res_discover.add_argument(
        "--offline",
        action="store_true",
        help="Re-validate and rebuild reports from local catalogue without network calls.",
    )
    res_discover.add_argument(
        "--timeout",
        type=float,
        help="Override per-request HTTP timeout in seconds.",
    )
    res_discover.add_argument(
        "--retries",
        type=int,
        help="Override maximum HTTP retry attempts for transient errors.",
    )
    res_discover.add_argument(
        "--catalogue-dir",
        help="Optional override for catalogue directory.",
    )
    res_discover.add_argument(
        "--log-format",
        choices=["text", "json"],
        default="text",
        help="Output format (default: text).",
    )
    res_discover.set_defaults(func=_cmd_research_discover)

    res_acquire = research_subparsers.add_parser(
        "acquire",
        help="Download permitted public datasets into data/raw/ safely.",
    )
    res_acquire.add_argument(
        "--config",
        required=True,
        help="Path to research JSON config (e.g. configs/mettur_research.json).",
    )
    res_acquire.add_argument(
        "--source",
        action="append",
        help="Limit acquisition to specific source_id (repeatable).",
    )
    res_acquire.add_argument(
        "--resume",
        action="store_true",
        default=True,
        help="Resume interrupted downloads using HTTP Range (default: enabled).",
    )
    res_acquire.add_argument(
        "--no-resume",
        dest="resume",
        action="store_false",
        help="Restart partial downloads from byte 0.",
    )
    res_acquire.add_argument(
        "--dry-run",
        action="store_true",
        help="List planned acquisitions without downloading files.",
    )
    res_acquire.add_argument(
        "--limit",
        type=int,
        help="Maximum number of files to download in this run.",
    )
    res_acquire.add_argument(
        "--skip-licence-check",
        action="store_true",
        help="Bypass licence allowlist filter (not recommended).",
    )
    res_acquire.add_argument(
        "--catalogue-dir",
        help="Optional override for catalogue directory.",
    )
    res_acquire.add_argument(
        "--log-format",
        choices=["text", "json"],
        default="text",
        help="Output format (default: text).",
    )
    res_acquire.set_defaults(func=_cmd_research_acquire)

    res_status = research_subparsers.add_parser(
        "status",
        help="Show scientific research catalogue status and Gate 3 readiness.",
    )
    res_status.add_argument(
        "--catalogue-dir",
        help="Optional override for catalogue directory.",
    )
    res_status.add_argument(
        "--log-format",
        choices=["text", "json"],
        default="text",
        help="Output format (default: text).",
    )
    res_status.set_defaults(func=_cmd_research_status)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Application entry point.

    Args:
        argv: Command-line arguments (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.version:
        return _cmd_version()

    if args.command == "doctor":
        return _cmd_doctor()

    if args.command == "data":
        if args.data_command is None:
            # No data subcommand: show data help.
            parser = build_parser()
            parser.parse_args(["data", "--help"])
            return 0
        if args.data_command == "bhuvan" and getattr(args, "bhuvan_command", None) is None:
            parser = build_parser()
            parser.parse_args(["data", "bhuvan", "--help"])
            return 0
        return args.func(args)

    if args.command == "preprocess":
        if args.preprocess_command is None:
            # No preprocess subcommand: show preprocess help.
            parser = build_parser()
            parser.parse_args(["preprocess", "--help"])
            return 0
        return args.func(args)

    if args.command == "pipeline":
        if args.pipeline_command is None:
            parser = build_parser()
            parser.parse_args(["pipeline", "--help"])
            return 0
        return args.func(args)

    if args.command == "research":
        if args.research_command is None:
            parser = build_parser()
            parser.parse_args(["research", "--help"])
            return 0
        return args.func(args)

    # No command and no --version: show help.
    return _cmd_help(parser)
