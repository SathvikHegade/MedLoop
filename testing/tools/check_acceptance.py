"""Track the MedLoop M01-M14 acceptance report. This does not run the tests."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "acceptance"
IDS = tuple(f"M{i:02d}" for i in range(1, 15))
STATES = ("passed", "failed", "blocked", "not run")
FIELDS = ("status", "environment", "procedure", "observed", "evidence", "next_action")


def initialise(root):
    (root / "evidence").mkdir(parents=True, exist_ok=True)
    template = {key: "" for key in FIELDS}
    template["status"] = "not run"
    try:
        with (root / "results.json").open("x", encoding="utf-8") as output:
            json.dump({case: template for case in IDS}, output, indent=2)
            output.write("\n")
        print("Created acceptance/results.json. No tests have been run.")
    except FileExistsError:
        print("Reading the existing report. No entries were overwritten.")


def reject_duplicates(pairs):
    data = {}
    for name, value in pairs:
        if name in data:
            raise ValueError(f"Duplicate key {name!r}")
        data[name] = value
    return data


def check(root, strict=False):
    with (root / "results.json").open(encoding="utf-8-sig") as src:
        results = json.load(src, object_pairs_hook=reject_duplicates)
    if not isinstance(results, dict):
        raise ValueError("Expected one JSON object keyed by M01 through M14.")
    folder = (root / "evidence").resolve()
    if not folder.is_relative_to(root.resolve()):
        raise ValueError("The evidence directory must stay inside acceptance.")
    issues = []
    for key in sorted(set(results) - set(IDS)):
        issues.append(f"Unknown case {key!r}")
    counts = dict.fromkeys(STATES, 0)
    for case in IDS:
        row = results.get(case)
        if not isinstance(row, dict):
            issues.append(f"{case} missing or invalid")
            continue
        if any(not isinstance(row.get(key), str) for key in FIELDS):
            issues.append(f"{case} needs text fields {', '.join(FIELDS)}")
            continue
        status = row["status"]
        if status not in STATES:
            issues.append(f"{case} status must be one of {', '.join(STATES)}")
            continue
        required = []
        if status in ("passed", "failed"):
            required.extend(("environment", "procedure", "observed", "evidence"))
        if status in ("blocked", "failed"):
            required.extend(("observed", "next_action"))
        missing = sorted({key for key in required if not row[key].strip()})
        if missing:
            issues.append(f"{case} missing {', '.join(missing)}")
            continue
        if row["evidence"].strip():
            ref = Path(row["evidence"])
            if ref.is_absolute() or ref.drive or ".." in ref.parts:
                issues.append(f"{case} requires a relative evidence path")
                continue
            file = (folder / ref).resolve()
            if not file.is_relative_to(folder) or not file.is_file() or file.stat().st_size == 0:
                issues.append(f"{case} evidence missing, outside directory or empty")
                continue
        counts[status] += 1
        print(f"{case}  {status}")
    print("Recorded results | " + " | ".join(f"{k} {n}" for k, n in counts.items()))
    print("Report checks only. Inspect the underlying evidence before release.")
    for issue in issues:
        print(issue, file=sys.stderr)
    if issues:
        return 2
    return 1 if strict and counts["passed"] != len(IDS) else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--init", action="store_true", help="Set up an empty report if missing")
    parser.add_argument(
        "--require-pass", action="store_true", help="Fail if any case is incomplete"
    )
    args = parser.parse_args()
    try:
        if args.init:
            initialise(ROOT)
        return check(ROOT, args.require_pass)
    except (ValueError, OSError, RuntimeError) as problem:
        print(f"Could not check the report. {problem}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
