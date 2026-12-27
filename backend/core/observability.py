"""Structured application events without request bodies, raw URLs or exception text."""

import json
import logging
from datetime import UTC, datetime


class EventFormatter(logging.Formatter):
    def __init__(self, service: str) -> None:
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        # External libraries may embed request URLs, SQL parameters or Telegram updates.
        data = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "service": self.service,
            "level": record.levelname,
            "source": record.name,
            "event": record.getMessage() if record.name.startswith("backend.") else record.funcName,
        }
        if record.name == "backend.api.middleware":
            for key in ("request_id", "route", "status", "elapsed_ms", "error_type"):
                if (value := getattr(record, key, None)) is not None:
                    data[key] = value
        if record.exc_info and record.exc_info[0]:
            data["exception"] = record.exc_info[0].__name__
        return json.dumps(data, ensure_ascii=False)


def configure_logging(service: str, level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(EventFormatter(service))
    logging.basicConfig(level=level.upper(), handlers=[handler], force=True)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "aiogram", "apscheduler"):
        log = logging.getLogger(name)
        log.handlers.clear()
        log.propagate = True
        log.setLevel(logging.WARNING)
