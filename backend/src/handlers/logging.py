from __future__ import annotations

import json
import logging

LOGGER = logging.getLogger("secret_santa")
if not logging.getLogger().handlers:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
LOGGER.setLevel(logging.INFO)

ALLOWED_LOG_FIELDS = frozenset(
    {
        "route",
        "method",
        "status",
        "drawVersion",
        "activeCount",
        "boughtCount",
        "edgesFlipped",
        "unaffectedCount",
        "droppedCount",
        "latencyMs",
        "errorCode",
        "errorType",
        "scopeId",
        "mode",
    }
)


def build_log_record(event_type: str, fields: dict | None = None) -> dict:
    record: dict = {"eventType": str(event_type)}
    for key, value in (fields or {}).items():
        if key in ALLOWED_LOG_FIELDS and value is not None:
            record[key] = value
    return record


def emit_log(event_type: str, fields: dict | None = None) -> dict:
    record = build_log_record(event_type, fields)
    LOGGER.info(json.dumps(record, separators=(",", ":")))
    return record


class LogSink:
    """Injectable logger for tests; records sanitized records only."""

    def __init__(self) -> None:
        self.records: list[dict] = []

    def __call__(self, event_type: str, fields: dict | None = None) -> dict:
        record = build_log_record(event_type, fields)
        self.records.append(record)
        return record
