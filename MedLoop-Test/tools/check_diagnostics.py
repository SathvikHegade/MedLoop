"""Read-only check for generated diagnostics. Never print file names or contents."""

import argparse
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIAGNOSTIC = re.compile(
    r"(?i)(?:\.log(?:[.-][\w.-]+)?|\.(?:err|out|trace)|"
    r"^(?:debug|stdout|stderr|npm-report|pip-report|rc3-[\w-]+-local)\.txt)$"
)


def scan(folder):
    total = found = skipped = 0

    def on_error(_):
        nonlocal skipped
        skipped += 1

    for _, _, files in os.walk(folder, onerror=on_error):
        total += len(files)
        found += sum(bool(DIAGNOSTIC.search(name)) for name in files)
    print(f"Scanned {total} files. Diagnostic files {found}. Unreadable directories {skipped}.")
    return found == skipped == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", action="store_true", help="also check the parent workspace")
    args = parser.parse_args()
    sys.exit(0 if scan(ROOT.parent if args.workspace else ROOT) else 1)
