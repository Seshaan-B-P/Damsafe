"""Safe, retry-capable, resumable HTTP client for public scientific endpoints.

Uses only the Python standard library (``urllib``) so DamSafe requires no
additional network dependencies.  Never bypasses authentication, CAPTCHAs,
or access controls: HTTP 401/403 responses are reported immediately as
structured blockers.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from damsafe.core.logging import get_logger
from damsafe.data.metadata import calculate_sha256

logger = get_logger(__name__)

#: HTTP status codes eligible for transient retry with exponential backoff.
RETRYABLE_HTTP_STATUS: frozenset[int] = frozenset({429, 500, 502, 503, 504})

#: HTTP status codes indicating authentication or access-control blockers.
AUTH_BLOCKER_HTTP_STATUS: frozenset[int] = frozenset({401, 403})

#: HTTP status codes that are permanent and must never be retried blindly.
PERMANENT_HTTP_STATUS: frozenset[int] = frozenset({400, 401, 403, 404, 405, 410})

#: Chunk size for streaming downloads (64 KiB, RAM-friendly for 8 GB systems).
DOWNLOAD_CHUNK_BYTES: int = 65536


def validate_http_url(url: str) -> str:
    """Validate that *url* uses an ``http`` or ``https`` scheme."""
    if not url or url != url.strip():
        raise ValueError(f"Invalid URL (empty or surrounding whitespace): '{url}'")
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError(
            f"Unsupported URL scheme '{parsed.scheme}' in '{url}'. "
            "Only http:// and https:// URLs are permitted."
        )
    if not parsed.netloc:
        raise ValueError(f"URL missing host: '{url}'")
    return url


@dataclass(frozen=True)
class HTTPResponseData:
    """Simplified HTTP response returned by :class:`SafeHTTPClient`."""

    url: str
    status: int
    headers: dict[str, str]
    body: bytes
    attempts: int = 1
    blocked: bool = False
    blocker_reason: str | None = None

    def text(self, encoding: str = "utf-8") -> str:
        """Decode body text safely using replacement for invalid bytes."""
        return self.body.decode(encoding, errors="replace")

    def json(self) -> Any:
        """Parse body bytes as JSON."""
        return json.loads(self.text("utf-8"))


@dataclass(frozen=True)
class DownloadResult:
    """Outcome of a resumable file download."""

    status: str  # acquired | already_exists | blocked | failed
    url: str
    destination: Path
    sha256_checksum: str | None = None
    file_size_bytes: int | None = None
    resumed_from_bytes: int = 0
    attempts: int = 1
    error: str | None = None
    blocker_reason: str | None = None


class SafeHTTPClient:
    """HTTP client with URL validation, retries, and resumable downloads.

    Args:
        timeout_s: Per-request timeout in seconds.
        max_retries: Maximum attempts for transient failures.
        backoff_base_s: Base delay for exponential backoff.
        user_agent: User-Agent header sent with requests.
        opener: Optional ``urllib.request.urlopen``-compatible callable
            for testing with mocked responses.
        sleep_fn: Optional sleep callable for testing without waiting.
    """

    def __init__(
        self,
        *,
        timeout_s: float = 20.0,
        max_retries: int = 3,
        backoff_base_s: float = 0.5,
        user_agent: str = "DamSafe-Research/0.1.0 (SIH26161)",
        opener: Callable[..., Any] | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.timeout_s = timeout_s
        self.max_retries = max(1, max_retries)
        self.backoff_base_s = backoff_base_s
        self.user_agent = user_agent
        self._opener = opener if opener is not None else urllib.request.urlopen
        self._sleep_fn = sleep_fn

    def _build_request(
        self,
        url: str,
        *,
        method: str = "GET",
        headers: dict[str, str] | None = None,
        body: bytes | None = None,
    ) -> urllib.request.Request:
        validated = validate_http_url(url)
        req_headers = {"User-Agent": self.user_agent}
        if headers:
            req_headers.update(headers)
        return urllib.request.Request(  # noqa: S310  # scheme restricted to http/https by validate_http_url()
            validated,
            data=body,
            headers=req_headers,
            method=method,
        )

    def request(
        self,
        url: str,
        *,
        method: str = "GET",
        headers: dict[str, str] | None = None,
        body: bytes | None = None,
    ) -> HTTPResponseData:
        """Execute an HTTP request with retry on transient errors only.

        Never retries 401/403 access-control errors.
        """
        validated = validate_http_url(url)
        last_error: str | None = None

        for attempt in range(1, self.max_retries + 1):
            req = self._build_request(
                validated,
                method=method,
                headers=headers,
                body=body,
            )
            try:
                with self._opener(req, timeout=self.timeout_s) as resp:  # noqa: S310
                    status = int(getattr(resp, "status", resp.getcode()))
                    resp_headers = {
                        str(k).lower(): str(v) for k, v in resp.headers.items()
                    }
                    data = resp.read()
                    return HTTPResponseData(
                        url=validated,
                        status=status,
                        headers=resp_headers,
                        body=data,
                        attempts=attempt,
                    )
            except urllib.error.HTTPError as exc:
                status = int(exc.code)
                if status in AUTH_BLOCKER_HTTP_STATUS:
                    reason = (
                        f"HTTP {status} access control or authentication required "
                        f"for {validated}"
                    )
                    logger.info(reason)
                    return HTTPResponseData(
                        url=validated,
                        status=status,
                        headers={
                            str(k).lower(): str(v)
                            for k, v in (exc.headers.items() if exc.headers else [])
                        },
                        body=b"",
                        attempts=attempt,
                        blocked=True,
                        blocker_reason=reason,
                    )
                if status in RETRYABLE_HTTP_STATUS and attempt < self.max_retries:
                    delay = self._retry_delay(exc.headers, attempt)
                    logger.warning(
                        "Transient HTTP %s for %s (attempt %d/%d); retrying in %.2fs",
                        status,
                        validated,
                        attempt,
                        self.max_retries,
                        delay,
                    )
                    self._sleep_fn(delay)
                    last_error = f"HTTP {status}"
                    continue
                return HTTPResponseData(
                    url=validated,
                    status=status,
                    headers={},
                    body=b"",
                    attempts=attempt,
                    blocked=False,
                    blocker_reason=f"HTTP {status}: {exc.reason}",
                )
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = str(exc)
                if attempt < self.max_retries:
                    delay = self.backoff_base_s * (2 ** (attempt - 1))
                    logger.warning(
                        "Network error for %s (attempt %d/%d): %s; retrying in %.2fs",
                        validated,
                        attempt,
                        self.max_retries,
                        last_error,
                        delay,
                    )
                    self._sleep_fn(delay)
                    continue

        return HTTPResponseData(
            url=validated,
            status=0,
            headers={},
            body=b"",
            attempts=self.max_retries,
            blocked=False,
            blocker_reason=last_error or "Network request failed",
        )

    def get_json(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[Any | None, HTTPResponseData]:
        """Issue a GET request and parse JSON when status is 2xx."""
        full_url = url
        if params:
            query = urllib.parse.urlencode(
                {k: v for k, v in params.items() if v is not None},
                doseq=True,
            )
            sep = "&" if "?" in url else "?"
            full_url = f"{url}{sep}{query}"
        req_headers = {"Accept": "application/json"}
        if headers:
            req_headers.update(headers)
        resp = self.request(full_url, method="GET", headers=req_headers)
        if 200 <= resp.status < 300:
            try:
                return resp.json(), resp
            except json.JSONDecodeError as exc:
                return None, HTTPResponseData(
                    url=resp.url,
                    status=resp.status,
                    headers=resp.headers,
                    body=resp.body,
                    attempts=resp.attempts,
                    blocker_reason=f"Invalid JSON response: {exc}",
                )
        return None, resp

    def post_json(
        self,
        url: str,
        payload: dict[str, Any],
        *,
        headers: dict[str, str] | None = None,
    ) -> tuple[Any | None, HTTPResponseData]:
        """Issue a POST request with JSON body and parse JSON response."""
        body = json.dumps(payload).encode("utf-8")
        req_headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        if headers:
            req_headers.update(headers)
        resp = self.request(url, method="POST", headers=req_headers, body=body)
        if 200 <= resp.status < 300:
            try:
                return resp.json(), resp
            except json.JSONDecodeError as exc:
                return None, HTTPResponseData(
                    url=resp.url,
                    status=resp.status,
                    headers=resp.headers,
                    body=resp.body,
                    attempts=resp.attempts,
                    blocker_reason=f"Invalid JSON response: {exc}",
                )
        return None, resp

    def _retry_delay(self, headers: Any, attempt: int) -> float:
        """Compute retry delay respecting numeric ``Retry-After`` header if present."""
        if headers is not None:
            retry_after = headers.get("Retry-After") or headers.get("retry-after")
            if retry_after is not None:
                try:
                    return max(0.0, min(float(retry_after), 30.0))
                except ValueError:
                    pass
        return self.backoff_base_s * (2 ** (attempt - 1))

    def download_file(
        self,
        url: str,
        destination: Path,
        *,
        resume: bool = True,
        expected_format: str | None = None,
    ) -> DownloadResult:
        """Download *url* to *destination* safely without overwriting originals.

        Writes to a ``.part`` sibling file, verifies file integrity before
        promoting it to *destination*, and supports HTTP ``Range`` resume.
        """
        from damsafe.research.integrity import verify_file_integrity
        validated = validate_http_url(url)
        if destination.exists():
            checksum = calculate_sha256(destination)
            return DownloadResult(
                status="already_exists",
                url=validated,
                destination=destination,
                sha256_checksum=checksum,
                file_size_bytes=destination.stat().st_size,
                attempts=0,
            )

        destination.parent.mkdir(parents=True, exist_ok=True)
        part_path = destination.with_suffix(destination.suffix + ".part")
        resumed_from = part_path.stat().st_size if (resume and part_path.exists()) else 0
        if not resume and part_path.exists():
            part_path.unlink()

        last_error: str | None = None
        for attempt in range(1, self.max_retries + 1):
            headers: dict[str, str] = {}
            if resume and resumed_from > 0:
                headers["Range"] = f"bytes={resumed_from}-"
            req = self._build_request(validated, method="GET", headers=headers)
            try:
                with self._opener(req, timeout=self.timeout_s) as resp:  # noqa: S310
                    status = int(getattr(resp, "status", resp.getcode()))
                    if status == 200 and resumed_from > 0:
                        # Server ignored Range header; restart cleanly.
                        resumed_from = 0
                        mode = "wb"
                    elif status == 206 and resumed_from > 0:
                        mode = "ab"
                    else:
                        mode = "wb"

                    with open(part_path, mode) as out:
                        while True:
                            chunk = resp.read(DOWNLOAD_CHUNK_BYTES)
                            if not chunk:
                                break
                            out.write(chunk)

                    integrity = verify_file_integrity(
                        part_path,
                        expected_format=expected_format or destination.suffix,
                    )
                    if not integrity.is_valid:
                        if part_path.exists():
                            part_path.unlink()
                        return DownloadResult(
                            status="failed",
                            url=validated,
                            destination=destination,
                            resumed_from_bytes=resumed_from,
                            attempts=attempt,
                            error=f"Integrity check failed ({integrity.detected_format}): {integrity.reason}",
                        )

                    os.replace(part_path, destination)
                    checksum = calculate_sha256(destination)
                    return DownloadResult(
                        status="acquired",
                        url=validated,
                        destination=destination,
                        sha256_checksum=checksum,
                        file_size_bytes=destination.stat().st_size,
                        resumed_from_bytes=resumed_from,
                        attempts=attempt,
                    )
            except urllib.error.HTTPError as exc:
                status = int(exc.code)
                if status in AUTH_BLOCKER_HTTP_STATUS:
                    reason = (
                        f"HTTP {status} authentication/permission required to download {validated}"
                    )
                    return DownloadResult(
                        status="blocked",
                        url=validated,
                        destination=destination,
                        resumed_from_bytes=resumed_from,
                        attempts=attempt,
                        blocker_reason=reason,
                    )
                if status in RETRYABLE_HTTP_STATUS and attempt < self.max_retries:
                    delay = self._retry_delay(exc.headers, attempt)
                    self._sleep_fn(delay)
                    last_error = f"HTTP {status}"
                    continue
                return DownloadResult(
                    status="failed",
                    url=validated,
                    destination=destination,
                    resumed_from_bytes=resumed_from,
                    attempts=attempt,
                    error=f"HTTP {status}: {exc.reason}",
                )
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = str(exc)
                if part_path.exists():
                    resumed_from = part_path.stat().st_size
                if attempt < self.max_retries:
                    delay = self.backoff_base_s * (2 ** (attempt - 1))
                    self._sleep_fn(delay)
                    continue

        return DownloadResult(
            status="failed",
            url=validated,
            destination=destination,
            resumed_from_bytes=resumed_from,
            attempts=self.max_retries,
            error=last_error or "Download failed after retries",
        )
