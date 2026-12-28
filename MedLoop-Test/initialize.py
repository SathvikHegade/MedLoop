"""Migrate an installation, optionally adding the separate sample dataset."""

import os

from db import init
from diagnostics import configure

if __name__ == "__main__":
    configure("init")
    init()
    if os.getenv("MEDLOOP_EMPTY", "0") != "1":
        from seed import seed

        seed(os.environ["DEMO_SECRET"])
