"""MedLoop API entry point. Never emit Uvicorn request lines or exception text."""

import os
import sys

import uvicorn

from diagnostics import configure


def port():
    value = os.getenv("PORT", "8000")
    if not value.isascii() or not value.isdigit() or not 1 <= int(value) <= 65535:
        raise RuntimeError("Invalid PORT setting")
    return int(value)


if __name__ == "__main__":
    configure("api")
    uvicorn.run(
        "app:app",
        host="0.0.0.0" if "--container" in sys.argv else "127.0.0.1",
        port=port(),
        access_log=False,
        log_config=None,
    )
