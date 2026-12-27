"""Lightweight file-signature and integrity checks for acquired datasets.

Uses streaming header/tail reads so checks stay well within an 8 GB RAM
budget on Windows.  Never modifies or deletes original raw files.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

#: Minimum bytes required to inspect magic headers safely.
_HEADER_BYTES: int = 512
_TAIL_BYTES: int = 1024

#: Valid TIFF / BigTIFF little- and big-endian magic signatures.
_TIFF_SIGNATURES: tuple[bytes, ...] = (
    b"II*\x00",  # Classic TIFF little-endian
    b"MM\x00*",  # Classic TIFF big-endian
    b"II+\x00",  # BigTIFF little-endian
    b"MM\x00+",  # BigTIFF big-endian
)

#: Valid ZIP archive signatures.
_ZIP_SIGNATURES: tuple[bytes, ...] = (
    b"PK\x03\x04",
    b"PK\x05\x06",
)

#: Leading markers typical of HTML error or login landing pages.
_HTML_MARKERS: tuple[bytes, ...] = (
    b"<!doctype html",
    b"<html",
    b"<head",
    b"<body",
    b"<?xml",
)


@dataclass(frozen=True)
class FileIntegrityResult:
    """Result of streaming file-signature and format verification."""

    is_valid: bool
    detected_format: str
    file_size_bytes: int
    reason: str


def _looks_like_html(header: bytes) -> bool:
    stripped = header.lstrip().lower()
    return any(stripped.startswith(marker) for marker in _HTML_MARKERS)


def verify_file_integrity(
    file_path: Path,
    *,
    expected_format: str | None = None,
) -> FileIntegrityResult:
    """Verify file existence, non-zero size, and format signature.

    Detects HTML error/landing pages disguised as PDFs, GeoTIFFs, or ZIPs,
    truncated PDFs missing ``%%EOF``, invalid TIFF magic headers, and
    malformed JSON/GeoJSON payloads.
    """
    if not file_path.exists() or not file_path.is_file():
        return FileIntegrityResult(
            is_valid=False,
            detected_format="missing",
            file_size_bytes=0,
            reason=f"File does not exist: {file_path}",
        )

    size = file_path.stat().st_size
    if size == 0:
        return FileIntegrityResult(
            is_valid=False,
            detected_format="empty",
            file_size_bytes=0,
            reason="Zero-byte file rejected.",
        )

    ext = (expected_format or file_path.suffix).lower().strip()
    if ext and not ext.startswith("."):
        ext = f".{ext}"

    with open(file_path, "rb") as fh:
        header = fh.read(_HEADER_BYTES)
        if size > _TAIL_BYTES:
            fh.seek(size - _TAIL_BYTES)
            tail = fh.read(_TAIL_BYTES)
        else:
            fh.seek(0)
            tail = fh.read()

    if ext == ".pdf":
        if _looks_like_html(header):
            return FileIntegrityResult(
                is_valid=False,
                detected_format="html_disguised_as_pdf",
                file_size_bytes=size,
                reason="HTML error or landing page detected disguised as a PDF file.",
            )
        if not header.lstrip().startswith(b"%PDF-"):
            return FileIntegrityResult(
                is_valid=False,
                detected_format="invalid_pdf",
                file_size_bytes=size,
                reason="Missing %PDF- magic header; file is not a valid PDF.",
            )
        if b"%%EOF" not in tail:
            return FileIntegrityResult(
                is_valid=False,
                detected_format="truncated_pdf",
                file_size_bytes=size,
                reason="PDF file appears truncated or corrupted (missing %%EOF trailer).",
            )
        return FileIntegrityResult(
            is_valid=True,
            detected_format="pdf",
            file_size_bytes=size,
            reason="Valid PDF header and %%EOF trailer verified.",
        )

    if ext in (".tif", ".tiff"):
        if _looks_like_html(header):
            return FileIntegrityResult(
                is_valid=False,
                detected_format="html_disguised_as_geotiff",
                file_size_bytes=size,
                reason="HTML error page detected disguised as a GeoTIFF file.",
            )
        if not any(header.startswith(sig) for sig in _TIFF_SIGNATURES):
            return FileIntegrityResult(
                is_valid=False,
                detected_format="invalid_geotiff",
                file_size_bytes=size,
                reason="Invalid TIFF/GeoTIFF magic header.",
            )
        return FileIntegrityResult(
            is_valid=True,
            detected_format="geotiff",
            file_size_bytes=size,
            reason="Valid TIFF/GeoTIFF magic header verified.",
        )

    if ext == ".zip":
        if _looks_like_html(header):
            return FileIntegrityResult(
                is_valid=False,
                detected_format="html_disguised_as_zip",
                file_size_bytes=size,
                reason="HTML error page detected disguised as a ZIP archive.",
            )
        if not any(header.startswith(sig) for sig in _ZIP_SIGNATURES):
            return FileIntegrityResult(
                is_valid=False,
                detected_format="invalid_zip",
                file_size_bytes=size,
                reason="Invalid ZIP magic header.",
            )
        return FileIntegrityResult(
            is_valid=True,
            detected_format="zip",
            file_size_bytes=size,
            reason="Valid ZIP magic header verified.",
        )

    if ext in (".json", ".geojson"):
        try:
            json.loads(file_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            return FileIntegrityResult(
                is_valid=False,
                detected_format="invalid_json",
                file_size_bytes=size,
                reason=f"Invalid JSON/GeoJSON payload: {exc}",
            )
        return FileIntegrityResult(
            is_valid=True,
            detected_format="json",
            file_size_bytes=size,
            reason="Valid JSON payload verified.",
        )

    if _looks_like_html(header) and ext not in (".html", ".htm", ".xml"):
        return FileIntegrityResult(
            is_valid=False,
            detected_format="unexpected_html",
            file_size_bytes=size,
            reason=f"Unexpected HTML content received for '{ext or 'binary'}' dataset.",
        )

    return FileIntegrityResult(
        is_valid=True,
        detected_format=ext.lstrip(".") or "binary",
        file_size_bytes=size,
        reason="Non-empty file present (no strict binary signature rule for extension).",
    )
