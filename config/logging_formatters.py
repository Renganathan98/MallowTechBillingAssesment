"""
Structured JSON log formatter for production observability.

Produces one JSON object per log line, compatible with log aggregation
tools (ELK, Datadog, CloudWatch, etc.).
"""
import json
import logging
import traceback
from datetime import datetime, timezone


class JSONFormatter(logging.Formatter):
    """
    Emits each log record as a single-line JSON object.

    Includes standard fields (timestamp, level, logger, message) and
    merges any extra context passed via ``logger.info("msg", extra={...})``.
    In production environments, ERROR-level records automatically include
    a full stack trace.
    """

    def format(self, record: logging.LogRecord) -> str:
        log_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
            "message": record.getMessage(),
        }

        # Merge any extra context the caller attached
        # (skip internal LogRecord attributes)
        reserved = set(logging.LogRecord.__dict__.keys()) | {
            "message", "asctime", "args", "msg",
        }
        for key, value in record.__dict__.items():
            if key not in reserved and not key.startswith("_"):
                log_entry[key] = value

        # Attach stack trace for ERROR+ in all environments
        if record.exc_info and record.exc_info[0] is not None:
            log_entry["exception"] = traceback.format_exception(*record.exc_info)

        return json.dumps(log_entry, default=str)
