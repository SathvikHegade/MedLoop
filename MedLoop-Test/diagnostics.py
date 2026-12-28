"""Process-level diagnostics. Keep application and library data out of every sink."""

import json
import logging
import os
import re
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

LIMIT = 5 * 1024 * 1024
EVENTS = frozenset({"request", "transaction_failed", "account_retry", "worker_retry", "started"})


class SafeFormatter(logging.Formatter):
    def format(self, record):
        # Never interpolate msg, args, exception information, or arbitrary extras.
        data = {"level": "error" if record.levelno >= logging.ERROR else "info"}
        if record.name == "medloop" and type(record.msg) is str and record.msg in EVENTS:
            data["event"] = record.msg
            rid = getattr(record, "request_id", None)
            if type(rid) is str and re.fullmatch("[0-9a-f]{24}", rid):
                data["id"] = rid
            kind = getattr(record, "error_type", None)
            source = getattr(record, "source", None)
            line = getattr(record, "line", None)
            if type(kind) is str and kind in (
                "ValueError",
                "TypeError",
                "KeyError",
                "RuntimeError",
                "OSError",
                "TimeoutError",
                "ZeroDivisionError",
                "AttributeError",
            ):
                data["error_type"] = kind
            if (
                source
                in {
                    "service.py",
                    "inventory.py",
                    "db.py",
                    "channels.py",
                    "notices.py",
                    "parcels.py",
                    "delivery_channels.py",
                }
                and type(line) is int
                and 0 < line < 100000
            ):
                data["source"] = source
                data["line"] = line
            for key, low, high in (("status", 100, 599), ("ms", 0, 86400000)):
                value = getattr(record, key, None)
                if type(value) is int and low <= value <= high:
                    data[key] = value
        else:
            data["event"] = (
                "runtime_error" if record.levelno >= logging.ERROR else "runtime_warning"
            )
        return json.dumps(data, separators=(",", ":"))


def report(event, **fields):
    level = logging.INFO if event in ("request", "started") else logging.ERROR
    logging.getLogger("medloop").log(level, event, extra=fields)


def failure(event, error):
    traceback = error.__traceback__
    while traceback and traceback.tb_next:
        traceback = traceback.tb_next
    report(
        event,
        error_type=type(error).__name__,
        source=Path(traceback.tb_frame.f_code.co_filename).name if traceback else "",
        line=traceback.tb_lineno if traceback else 0,
    )


def file_handler(component):
    if component not in ("api", "worker", "init", "migrate"):
        raise ValueError("Invalid component")
    base = Path(os.environ.get("LOCALAPPDATA", ""))
    if not base.is_absolute():
        raise ValueError("Missing local application data directory")
    root = base.resolve()
    folder = root / "MedLoop" / "logs"
    source = Path(__file__).resolve().parent
    # In a development checkout the workspace also contains sibling test copies.
    workspace = source.parent if source.parent != Path(source.anchor) else source
    if folder.is_relative_to(workspace) or folder.resolve() != folder:
        raise ValueError("Unsafe diagnostics directory")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = folder / (component + ".log")
    for path in (target, *(Path(f"{target}.{i}") for i in range(1, 4))):
        if path.resolve() != path or (
            path.exists() and (not path.is_file() or path.stat().st_nlink != 1)
        ):
            raise ValueError("Unsafe diagnostics file")
    return RotatingFileHandler(target, maxBytes=LIMIT, backupCount=3, encoding="ascii")


def configure(component):
    logging.raiseExceptions = False
    logging.captureWarnings(True)
    formatter = SafeFormatter()
    console = logging.StreamHandler(sys.stderr)
    handlers = [console]
    if (
        component != "operator"
        and os.getenv("MEDLOOP_FILE_LOGS") == "1"
        and os.getenv("MEDLOOP_MODE") == "training"
    ):
        try:
            handlers.append(file_handler(component))
        except (OSError, RuntimeError, ValueError):
            print("MedLoop file logging unavailable. Using console only.", file=sys.stderr)
    for handler in handlers:
        handler.setFormatter(formatter)
    logging.basicConfig(level=logging.WARNING, handlers=handlers, force=True)
    for name in (
        "medloop",
        "uvicorn",
        "uvicorn.error",
        "uvicorn.access",
        "uvicorn.asgi",
        "psycopg",
        "httpx",
        "httpcore",
    ):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True
        logger.setLevel(logging.INFO if name == "medloop" else logging.WARNING)
    logging.getLogger("uvicorn.access").disabled = True
    sys.excepthook = lambda *_: logging.error("runtime_error")
    report("started")
