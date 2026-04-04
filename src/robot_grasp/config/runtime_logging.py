"""Centralized structured logging bootstrap for OPT runtime entrypoints.

Role in runtime architecture:
        Normalizes logging setup for interactive runtime, headless optimization,
        and model-validation entrypoints so telemetry is deterministic and easy to
        correlate across runs.
Key collaborators:
        - `run.testing_ui.run_ui.main` calls
            `configure_runtime_logging(component="interactive_ui")`.
        - `run.optimization.run_headless_optimization.main` and
            `run.model_validation.train_a2_surrogate.main` call
            `configure_runtime_logging` and emit events through `log_event`.
        - `robot_grasp.ui.runtime.physics.mixins.bootstrap.PhysicsThreadBootstrapMixin.init_env`
            emits runtime lifecycle diagnostics through `log_event`.
Invariants and safety constraints:
        - Logging configuration is deterministic for fixed environment variables.
        - Event payload fields remain JSON-serializable and bounded.
        - Reserved `logging.LogRecord` keys are never overwritten by user payload.
"""

from __future__ import annotations

import json
import logging
import os
import socket
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from robot_grasp.config.paths import ROOT_DIR

_CONFIGURED_RUN_ID: str | None = None

_LOG_LEVEL_ENV = "OPT_LOG_LEVEL"
_LOG_FORMAT_ENV = "OPT_LOG_FORMAT"
_LOG_FILE_ENV = "OPT_LOG_FILE"
_RUN_ID_ENV = "OPT_RUN_ID"

_DEFAULT_LEVEL = "INFO"
_DEFAULT_FORMAT = "text"

_RESERVED_LOG_KEYS = {
    "name",
    "msg",
    "args",
    "levelname",
    "levelno",
    "pathname",
    "filename",
    "module",
    "exc_info",
    "exc_text",
    "stack_info",
    "lineno",
    "funcName",
    "created",
    "msecs",
    "relativeCreated",
    "thread",
    "threadName",
    "processName",
    "process",
    "message",
    "asctime",
}


def _parse_level(level_name: str | None) -> int:
    """Map an environment log-level token to a logging level integer."""

    candidate = str(level_name or _DEFAULT_LEVEL).strip().upper()
    parsed = logging.getLevelName(candidate)
    if isinstance(parsed, int):
        return int(parsed)
    return logging.INFO


def _json_safe(value: Any) -> Any:
    """Recursively coerce event values into JSON-serializable primitives."""

    if value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    return str(value)


def _record_extra(record: logging.LogRecord) -> dict[str, Any]:
    """Extract non-reserved structured fields from a log record."""

    extra: dict[str, Any] = {}
    for key, value in record.__dict__.items():
        if key in _RESERVED_LOG_KEYS or key.startswith("_"):
            continue
        extra[str(key)] = _json_safe(value)
    return extra


class _RunContextFilter(logging.Filter):
    """Inject run metadata into every record when callers omit it."""

    def __init__(self, run_id: str, component: str | None) -> None:
        super().__init__()
        self.run_id = str(run_id)
        self.component = str(component or "runtime")
        self.hostname = socket.gethostname()

    def filter(self, record: logging.LogRecord) -> bool:
        """Populate canonical run context fields required by formatters."""

        if not hasattr(record, "run_id"):
            record.run_id = self.run_id
        if not hasattr(record, "component"):
            record.component = self.component
        if not hasattr(record, "host"):
            record.host = self.hostname
        if not hasattr(record, "event"):
            record.event = "log"
        return True


class _TextFormatter(logging.Formatter):
    """Text formatter that guarantees required structured metadata keys."""

    def format(self, record: logging.LogRecord) -> str:
        """Render text logs with stable fallback metadata values."""

        if not hasattr(record, "run_id"):
            record.run_id = "unknown"
        if not hasattr(record, "component"):
            record.component = "runtime"
        if not hasattr(record, "event"):
            record.event = "log"
        return super().format(record)


class _JsonFormatter(logging.Formatter):
    """Formatter that emits line-delimited JSON events for machine ingestion."""

    def format(self, record: logging.LogRecord) -> str:
        """Serialize a log record to a single JSON object string."""

        payload: dict[str, Any] = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "level": str(record.levelname),
            "logger": str(record.name),
            "message": str(record.getMessage()),
            "event": str(getattr(record, "event", "log")),
            "run_id": str(getattr(record, "run_id", "unknown")),
            "component": str(getattr(record, "component", "runtime")),
            "host": str(getattr(record, "host", "unknown")),
            "source_file": str(getattr(record, "pathname", "")),
            "source_line": int(getattr(record, "lineno", 0) or 0),
        }
        payload.update(_record_extra(record))
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=True)


def _resolve_log_file_path(raw_value: str | None) -> Path | None:
    """Resolve an optional log-file path against `robot_grasp.config.paths.ROOT_DIR`."""

    if not raw_value:
        return None
    candidate = Path(str(raw_value).strip())
    if not str(candidate):
        return None
    if not candidate.is_absolute():
        candidate = ROOT_DIR / candidate
    candidate.parent.mkdir(parents=True, exist_ok=True)
    return candidate


def configure_runtime_logging(*, component: str | None = None, force: bool = False) -> str:
    """Configure root logging once and return the active runtime run id.

    Environment variables:
    - OPT_LOG_LEVEL: standard logging level name (default: INFO)
    - OPT_LOG_FORMAT: text or json (default: text)
    - OPT_LOG_FILE: optional file path for duplicated log output
    - OPT_RUN_ID: optional externally supplied run identifier
    """

    global _CONFIGURED_RUN_ID

    if _CONFIGURED_RUN_ID is not None and not force:
        return _CONFIGURED_RUN_ID

    run_id = str(os.getenv(_RUN_ID_ENV, "")).strip() or str(uuid.uuid4())
    os.environ[_RUN_ID_ENV] = run_id

    log_level = _parse_level(os.getenv(_LOG_LEVEL_ENV, _DEFAULT_LEVEL))
    log_format = str(os.getenv(_LOG_FORMAT_ENV, _DEFAULT_FORMAT) or _DEFAULT_FORMAT).strip().lower()
    if log_format not in {"text", "json"}:
        log_format = _DEFAULT_FORMAT

    root = logging.getLogger()
    root.setLevel(log_level)
    # Replacing handlers keeps output deterministic when entrypoints are re-run
    # in-process during tests or iterative scripts.
    for handler in list(root.handlers):
        root.removeHandler(handler)

    context_filter = _RunContextFilter(run_id=run_id, component=component)

    if log_format == "json":
        formatter: logging.Formatter = _JsonFormatter()
    else:
        formatter = _TextFormatter(
            fmt=(
                "%(asctime)s %(levelname)s %(name)s "
                "run_id=%(run_id)s component=%(component)s event=%(event)s %(message)s"
            ),
            datefmt="%Y-%m-%dT%H:%M:%S",
        )

    stream_handler = logging.StreamHandler(stream=sys.stdout)
    stream_handler.setLevel(log_level)
    stream_handler.addFilter(context_filter)
    stream_handler.setFormatter(formatter)
    root.addHandler(stream_handler)

    log_file_path = _resolve_log_file_path(os.getenv(_LOG_FILE_ENV, ""))
    if log_file_path is not None:
        file_handler = logging.FileHandler(log_file_path, encoding="utf-8")
        file_handler.setLevel(log_level)
        file_handler.addFilter(context_filter)
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)

    _CONFIGURED_RUN_ID = run_id
    logging.getLogger(__name__).info(
        "runtime_logging_configured",
        extra={
            "event": "runtime_logging_configured",
            "log_level": logging.getLevelName(log_level),
            "log_format": log_format,
            "log_file": str(log_file_path) if log_file_path is not None else "",
        },
    )
    return run_id


def log_event(logger: logging.Logger, level: int, event: str, message: str, **fields: Any) -> None:
    """Emit a structured log event with a normalized event key.

    Args:
        logger: logger instance to emit from.
        level: standard logging level integer.
        event: machine-readable event key.
        message: human-readable message.
        **fields: additional event fields to include in structured output.

    Side effects:
        Emits one log record on `logger` with reserved-key-safe payload fields.
    """

    extra: dict[str, Any] = {"event": str(event)}
    for key, value in fields.items():
        safe_key = str(key)
        if safe_key in _RESERVED_LOG_KEYS:
            safe_key = f"field_{safe_key}"
        extra[safe_key] = value
    logger.log(int(level), str(message), extra=extra)


def current_run_id() -> str | None:
    """Return the active run id set by `configure_runtime_logging`, if any."""

    return _CONFIGURED_RUN_ID


__all__ = [
    "configure_runtime_logging",
    "current_run_id",
    "log_event",
]
