"""Logging infrastructure for DamSafe.

Configures a standard-library ``logging`` setup with a consistent format
across all modules.  Log level is driven by :class:`damsafe.core.config.DamSafeConfig`.
"""

from __future__ import annotations

import logging
import sys

from damsafe.core.config import DamSafeConfig, load_config

_logger_configured: bool = False


class _SafeStreamHandler(logging.StreamHandler):
    """StreamHandler that avoids writing to a closed stream.

    When no explicit stream is pinned (the default ``sys.stderr`` case),
    resolves ``sys.stderr`` dynamically on emit so test runners like pytest
    that replace and close capture streams per test do not trigger
    ``ValueError: I/O operation on closed file``.
    """

    def __init__(self, stream: object | None = None) -> None:
        self._follow_stderr = stream is None
        super().__init__(sys.stderr if stream is None else stream)

    def emit(self, record: logging.LogRecord) -> None:
        if self._follow_stderr:
            self.stream = sys.stderr
        if self.stream is None or getattr(self.stream, "closed", False):
            return
        super().emit(record)


def setup_logging(
    config: DamSafeConfig | None = None,
    level: str | None = None,
    stream: object | None = None,
) -> None:
    """Configure application-wide logging.

    Args:
        config: Configuration object.  If ``None``, configuration is loaded
            from the environment via :func:`damsafe.core.config.load_config`.
        level: Override log level (e.g. ``"DEBUG"``).  If ``None``, the
            level from *config* is used.
        stream: Output stream (default ``sys.stderr``, resolved dynamically).
    """
    global _logger_configured

    if config is None:
        config = load_config()

    log_level = getattr(logging, (level or config.log_level).upper(), logging.INFO)
    formatter = logging.Formatter(config.log_format)

    root = logging.getLogger("damsafe")
    root.setLevel(log_level)

    # Remove any handlers attached to closed streams (e.g. expired pytest captures).
    for existing in list(root.handlers):
        if isinstance(existing, logging.StreamHandler) and getattr(
            existing.stream, "closed", False
        ):
            root.removeHandler(existing)

    if not _logger_configured or not root.handlers:
        handler = _SafeStreamHandler(stream)
        handler.setFormatter(formatter)
        root.addHandler(handler)
        _logger_configured = True
    else:
        for h in root.handlers:
            h.setFormatter(formatter)
            if stream is not None and isinstance(h, _SafeStreamHandler):
                h._follow_stderr = False
                h.setStream(stream)


def get_logger(name: str) -> logging.Logger:
    """Return a logger for the given module name.

    The logger name is prefixed with ``damsafe.`` so that all DamSafe log
    output lives under a single namespace.

    Args:
        name: Typically ``__name__`` of the calling module.

    Returns:
        A configured :class:`logging.Logger`.
    """
    return logging.getLogger(f"damsafe.{name}")
