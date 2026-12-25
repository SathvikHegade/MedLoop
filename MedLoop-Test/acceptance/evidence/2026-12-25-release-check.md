# Release security and template check — 25 December 2026

## Scope and result

This is a late-day, non-deployment check of the checked-in Python lock, current public advisory records, the saved release-image comparison and the AWS template. It does **not** certify an image built from the current working tree. Git HEAD was `831dccc590a9038bfb22d37d6ce22ca46984ef87`; the pre-existing uncommitted `Dockerfile` change was preserved.

## Python dependency advisory

- Audited `requirements.lock` with `pip-audit 2.10.1`: **1 known vulnerability**, `pillow==13.0.0`, `CVE-2026-137940`. No other locked Python package was reported by this run.
- PyPI's project JSON reported Pillow `13.0.0` as latest; requesting the `13.1.0` release returned 404. GitHub Advisory [GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) rates the issue Moderate (CVSS 4.0), lists affected Pillow versions `<=13.0.0`, and has no first patched release. Upstream PR [#10641](https://github.com/python-pillow/Pillow/pull/10641) is merged, but a fixed PyPI release was not available at check time.
- Advisory scope is ImageMath integer division/modulo on a crafted mode-I image obtained from TIFF input. The reviewed application path accepts PNG/JPEG, bounds and normalizes images in [private_docs.py](../../private_docs.py), and does not call `ImageMath`; this is a reachability mitigation, **not** a package fix or release disposition.

## Release-image findings and evidence gap

- The checked-in [rc4-security.csv](../rc4-security.csv) contains 95 Debian findings for candidate digest `sha256:20ee4bed805eb43c0c005d8018fb3bcd8a0411bc104176fd693bd7fe6aa2389f`: **1 CRITICAL, 94 HIGH; 85 open and 10 new**. Its critical entry is `libxml2` `CVE-2026-6653` at `2.12.7+dfsg+really2.9.14-2.1+deb13u3`.
- The saved [image-scan.txt](image-scan.txt), whose scan database is dated 19 December, reports a Debian 13 image with **1 CRITICAL and 84 HIGH**. These counts differ and are not treated as one current scan. Both artifacts predate the current Dockerfile modification and do not identify an image built from it.
- The [Debian tracker for CVE-2026-6653](https://security-tracker.debian.org/tracker/CVE-2026-6653) still lists the Trixie package version as vulnerable and does not list a fixed Trixie version. The scanner's severity is retained; the Debian tracker notes `no-dsa (Minor issue)`. This needs a reviewed disposition, not a suppression. The uncommitted Dockerfile's `apt-get upgrade` cannot be counted as remediation without a fixed Trixie package and a fresh exact-image scan. Its pip 26.3.1 pin exists on PyPI but does not affect libxml2.
- The [Debian release page](https://www.debian.org/releases/) identifies Trixie as stable and Forky as testing; the tracker lists the fixed libxml2 package in Forky/Sid, not Trixie. A [Docker Hub tag query](https://hub.docker.com/v2/repositories/library/python/tags?page_size=20&name=3.12-slim-forky) found no `python:3.12-slim-forky` tag. Moving the application to a testing/unstable base or mixing its libraries into Trixie is not a safe, verified patch path.
- Operator decision: wait for a Trixie stable security update. No custom backport, testing/unstable base migration, or deployment is authorized by this decision.
- `docker info` could not connect to the Docker Desktop Linux engine. No image was built or rescanned. The 1 CRITICAL / 94 HIGH count is therefore a saved candidate-image comparison, not a claim about a newly built release image.

## Remediation decision

The selected critical finding cannot be safely fixed in this pass: no fixed package is published for the current stable Trixie base, no compatible fixed Python image tag was found, and a Docker build/regression check could not be run. The existing base-image edit remains untouched. Keep the release blocked; revisit when Debian publishes a Trixie fix or an approved, maintained Python 3.12 base with the fix becomes available.

## AWS template

- `cfn-lint 1.64.0 deploy/aws.yaml` completed with exit code 0 and no findings. This was local CloudFormation-aware static lint only.
- No AWS CLI `validate-template`, change set, account access, deployment or target validation was performed. Keep `DesiredCount` at zero and production startup locked while image/security and external approval gates remain open.

## Commands and provenance

- `pip-audit 2.10.1`: `python -m pip_audit -r requirements.lock` (temporary tool installation outside the repository; exit 1 because the Pillow finding was reported).
- `cfn-lint 1.64.0`: `cfn-lint deploy/aws.yaml` (temporary tool environment outside the repository; exit 0).
- Public advisory checked on 25 December 2026: GitHub Advisory Database and Debian Security Tracker linked above; PyPI project/release JSON checked for Pillow.
- No backend/frontend suite, container build, deployment or live provider action was run in this pass.
