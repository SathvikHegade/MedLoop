"""MedLoop API entry point. Never emit Uvicorn request lines or exception text."""

import sys

import uvicorn

from diagnostics import configure

if __name__ == "__main__":
    configure("api")
    uvicorn.run(
        "app:app",
        host="0.0.0.0" if "--container" in sys.argv else "127.0.0.1",
        port=8000,
        access_log=False,
        log_config=None,
    )
