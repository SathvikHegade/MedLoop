"""Validate recorded RC3 evidence and runtime revision. Does not execute tests."""

import hashlib
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
app = root / "production"
tests = root / "testing"


def revision():
    files = set()
    for base, patterns in (
        (tests, ("*.py", "tools/*.py", "tools/*.mjs")),
        (
            app,
            (
                "*.py",
                "migrations/*.sql",
                "schema.sql",
                "web/*",
                "Dockerfile",
                "Caddyfile",
                "compose*.yaml",
                "package*.json",
                "index.html",
                "requirements*.txt",
                "tsconfig.json",
                ".dockerignore",
            ),
        ),
        (root, ("pyproject.toml",)),
    ):
        for pattern in patterns:
            files.update(p for p in base.glob(pattern) if p.is_file())
    manifest = "".join(
        hashlib.sha256(p.read_bytes()).hexdigest() + "  " + p.relative_to(root).as_posix() + "\n"
        for p in sorted(files, key=lambda p: p.relative_to(root).as_posix())
    )
    return hashlib.sha256(manifest.encode()).hexdigest()


def check():
    digest = revision()
    print("Account revision", digest)
    if "--revision" in sys.argv:
        return
    report = json.loads((tests / "acceptance/access.json").read_text(encoding="utf8"))
    if digest != report["revision"] or not report["environment"] or not report["commands"]:
        sys.exit("Source or run details changed. Recheck before reporting passes.")
    items = report["cases"]
    if set(items) != {f"A{i:02d}" for i in range(1, 7)}:
        sys.exit("Expected A01 to A06.")
    evidence = (tests / "acceptance/evidence").resolve()
    for name, row in items.items():
        print(name, row["status"])
        if row["status"] not in ("passed", "blocked", "failed", "not run") or not row["observed"]:
            sys.exit("Incomplete account result")
        if row["status"] != "passed":
            if not row.get("next_action") or "--require-pass" in sys.argv:
                sys.exit("Open result " + name)
        elif not row["evidence"]:
            sys.exit("Missing evidence")
        for ref in row["evidence"]:
            file = (evidence / ref).resolve()
            if not file.is_relative_to(evidence) or not file.is_file() or not file.stat().st_size:
                sys.exit("Invalid evidence for " + name)
    print("Report and evidence files only. No tests executed.")


if __name__ == "__main__":
    check()
