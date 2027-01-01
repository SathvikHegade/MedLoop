"""Put the production application on the import path for every test and tool."""

import sys
from pathlib import Path

PRODUCTION = Path(__file__).resolve().parents[1] / "production"
if str(PRODUCTION) not in sys.path:
    sys.path.insert(0, str(PRODUCTION))
