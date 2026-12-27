"""Automated, stage-validated, resumable DamSafe terrain pipeline."""

from __future__ import annotations

from damsafe.pipeline.runner import (
    DEFAULT_PIPELINE_REPORT_DIR,
    PIPELINE_REPORT_FILENAME,
    PIPELINE_STATE_FILENAME,
    TEMP_FILE_SUFFIX,
    PipelineConfig,
    get_pipeline_status,
    run_pipeline,
    serialize_pipeline_config,
)
from damsafe.pipeline.validation import (
    DEFAULT_RESOLUTION_REL_TOL,
    STATUS_FAIL,
    STATUS_PASS,
    STATUS_WARNING,
    VALID_STATUSES,
    CheckResult,
    PipelineValidationReport,
    StageValidationReport,
    compute_overall_status,
    validate_checksum,
    validate_metadata_and_provenance,
    validate_raster_output,
)

__all__ = [
    "DEFAULT_PIPELINE_REPORT_DIR",
    "DEFAULT_RESOLUTION_REL_TOL",
    "PIPELINE_REPORT_FILENAME",
    "PIPELINE_STATE_FILENAME",
    "STATUS_FAIL",
    "STATUS_PASS",
    "STATUS_WARNING",
    "TEMP_FILE_SUFFIX",
    "VALID_STATUSES",
    "CheckResult",
    "PipelineConfig",
    "PipelineValidationReport",
    "StageValidationReport",
    "compute_overall_status",
    "get_pipeline_status",
    "run_pipeline",
    "serialize_pipeline_config",
    "validate_checksum",
    "validate_metadata_and_provenance",
    "validate_raster_output",
]
