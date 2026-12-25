"""Compare Trivy JSON reports. No secrets, source snippets or environment metadata."""
import argparse
import csv
import json
from pathlib import Path


def findings(path):
    report = json.loads(path.read_text(encoding="utf-8-sig"))
    if not report.get("Results") or not any(r.get("Class")=="os-pkgs" for r in report["Results"]):
        raise ValueError("A complete OS image report is required")
    rows = {}
    for result in report["Results"]:
        for item in result.get("Vulnerabilities", []):
            if item["Severity"] not in {"HIGH","CRITICAL"}:
                continue
            key=(result["Type"],item["PkgName"],item["VulnerabilityID"])
            rows[key]=(item["Severity"],item["InstalledVersion"],item.get("FixedVersion") or "none reported")
    return rows,report.get("Metadata",{}).get("ImageID","unknown")


def compare(old, current, dest):
    before,source = findings(old)
    after,target = findings(current) if current else ({}, "pending")
    with dest.open("w",encoding="utf8",newline="") as output:
        writer=csv.writer(output)
        writer.writerow(["ecosystem","component","advisory","baseline_severity","baseline_version","listed_fix","current_severity","current_version","current_fix","status","exposure","baseline_image","candidate_image"])
        for k in sorted(set(before)|set(after)):
            if not current:
                status="unverified"
            elif k in after:
                status="open" if k in before else "new"
            else:
                status="absent from high/critical rescan"
            writer.writerow([*k,*before.get(k,("","","")),*after.get(k,("","","")),status,
                "review package removal or severity change" if current and k not in after else "release blocked pending validated disposition",source,target])
    print(len(before),"baseline package findings,",len(after) if current else "unknown","current")
    return not current or bool(after)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("baseline",type=Path)
    parser.add_argument("dest",type=Path)
    parser.add_argument("--current",type=Path)
    opts=parser.parse_args()
    if compare(opts.baseline,opts.current,opts.dest):
        raise SystemExit("Release blocked. Review package findings.")
