# RC5 security and deployment review, 26 December 2026

## Current exact candidate

Verified against the current local source at Git HEAD `82f31ac` plus the uncommitted deployment changes described in `HANDOFF.md`. No registry push, cloud resource creation, charge, or deployment occurred.

- Built production candidate digest: `sha256:69b8c55ffe66219a6508079d035e1f2666a75f1ed9bbc577c92e18947c87fa89`. The local build supplied `UI_BUILD=build`; `/app/dist/training` is absent. Base images resolved to Node `24-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4e5dad66156fc2016bc05602f07d688cf2c0202` and Python `3.12-slim-trixie@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76`.
- Runtime inventory: Python `3.12.16`, Pillow `13.0.0`, Debian `13.8`, libxml2 `2.12.7+dfsg+really2.9.14-2.1+deb13u3`.
- Trivy `0.77.0` scanned the exported exact image using the database updated `2026-12-26T07:15:28Z` and downloaded `2026-12-26T09:19:40Z`. This scan did not use `--ignore-unfixed` or severity filters. It reports **502 findings: 1 CRITICAL, 94 HIGH, 200 MEDIUM, 175 LOW and 32 UNKNOWN**. None of the 95 CRITICAL/HIGH entries lists a fixed version. The complete findings are in [the exact scan CSV](2026-12-26-rc5-image-findings.csv); the corresponding CycloneDX inventory is [the exact image SBOM](2026-12-26-rc5-image-sbom.cdx.json).
- The CRITICAL finding is `CVE-2026-6653` in the installed Trixie libxml2 package. Debian's tracker still marks the Trixie version vulnerable and labels it `<no-dsa> (Minor issue)`; the fix is listed for Forky/Sid, not stable Trixie. Trivy rates it CRITICAL. Do not mix testing/unstable packages or treat the Debian note as a fix.
- The image also has 94 HIGH findings, with no fixes listed in this scan. Production/staging security gates remain closed; build-tool package removal does not remediate these OS-package findings.
- Trivy reports `CVE-2026-137940` for Pillow `13.0.0` at MEDIUM. GitHub's reviewed advisory affects all releases `<=13.0.0` and lists no patched release. Upstream's fix commit is not a published package. The application upload path accepts PNG/JPEG and does not use `ImageMath`, which narrows direct reachability but does not remediate the dependency.
- `pip-audit -r requirements.lock` independently reports the same single Pillow vulnerability. No dependency or base-image change was made because no compatible stable fix was verified.
- The Render Blueprint passed the current official Render JSON Schema locally. The candidate API and worker remain proposals only; no Render workspace was selected in the CLI and no cloud action was taken.

The prior sections below are historical checkpoints and must not supersede this unfiltered exact-image scan.

## Historical review checkpoint

Git HEAD at this review was `753f4673943786768684fb9ee6dd3621f2aca503`. The pre-existing Dockerfile modification was inspected and preserved. RC5 follow-up added an exact setuptools/build-tool remediation and staging module copy to the Dockerfile.

## Advisory status

Pillow is pinned to 13.0.0. GitHub's reviewed advisory GHSA-rr9w-vmjp-9cg9 still lists affected versions through 13.0.0 and no patched release. Its current rating is Moderate, CVSS v4 5.7. The PyPI JSON API reported 13.0.0 as latest and no 13.1.0 release. Upstream PR 10641 is merged, but that does not establish an available patched wheel. A compatible published dependency fix could not be selected. [GitHub advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) · [PyPI release metadata](https://pypi.org/pypi/pillow/json) · [Upstream fix](https://github.com/python-pillow/Pillow/pull/10641).

The advisory concerns ImageMath integer division and modulo on signed image data. The reviewed application normalises PNG/JPEG in a disposable subprocess, applies an eight-million-pixel and single-frame bound, and strips metadata. No application ImageMath use was found in the previous review. These limits reduce the direct path to the reported operation. They do not update Pillow or clear the dependency gate. [Advisory scope](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9).

Debian's tracker still marks Trixie libxml2 `2.12.7+dfsg+really2.9.14-2.1+deb13u3` vulnerable to CVE-2026-6653. Its Trixie security entry `deb13u1` is also vulnerable. Forky and Sid show a fixed package. The tracker records the Trixie issue as no-DSA with a minor-issue note, which differs from the saved scanner's critical label. This difference needs explicit review and cannot be treated as an accepted exception. The user's decision to wait for a stable Trixie fix still applies. No testing packages or custom backport were proposed. [Debian security tracker](https://security-tracker.debian.org/tracker/CVE-2026-6653).

## Exact image evidence

The saved `acceptance/rc4-security.csv` contains 95 package findings against candidate config digest `sha256:20ee4bed805eb43c0c005d8018fb3bcd8a0411bc104176fd693bd7fe6aa2389f`. It records 84 existing high findings, 10 new high findings and one existing critical finding. The older 84-high count describes an earlier scan and does not replace the candidate count. Neither saved result proves the current modified Dockerfile's image.

The current release needs a reviewed-tree build, base and output digests, SBOM and fresh advisory scan tied to that exact output. This review did not build or scan an image. Production remains blocked.

## Local verification capability

The restricted shell did not resolve Docker or the virtual environment's base Python. A read-only probe outside that shell confirmed Python 3.12.10 and the existing virtual environment work. Docker CLI is installed under the user's DockerDesktop application directory. Its version probe failed because the `dockerDesktopLinuxEngine` named pipe was unavailable. This is an engine availability issue after resolving the CLI path. No container, database, volume or environment configuration was changed by this review.

## Earlier filtered RC5 scan (superseded)

- Docker Desktop was restarted and the Linux engine returned. The RC5 production candidate was built from the reviewed source as `medloop:rc5-review`.
- Final runtime image digest: `sha256:c8aa4f5dd510480236a9a92f5f1d669c5bc935bdc54978c27196f9d93e619244`. Repository digest: `medloop@sha256:c8aa4f5dd510480236a9a92f5f1d669c5bc935bdc54978c27196f9d93e619244`.
- The exact image runs Python `3.12.16`, Pillow `13.0.0`, and contains no training assets.
- Trivy `--severity CRITICAL,HIGH --ignore-unfixed` reported **0 CRITICAL, 0 HIGH** findings for the final runtime image. Build-only pip/setuptools/wheel/jaraco tooling was removed after locked dependency installation. This resolves build-tool inventory findings but does not affect the still-open Pillow advisory or a Trixie libxml2 disposition.
- The Dockerfile now also copies `staging_db.py`, which is required for private-schema grant tooling to exist in the image.

## Backend warning

The earlier evidence records 118 passes and one warning without its message or category. `pyproject.toml` sets `--disable-warnings`. Importing the current application with warnings captured and an always filter produced zero warnings. The current synchronous database pool explicitly sets `open=True`, so psycopg's implicit-open warning cannot be assigned as the historical cause from source inspection.

The exact warning remains unclassified pending the planned fresh-database suite with pytest's warning summary enabled. Override the configured addopts for that run so it does not inherit `--disable-warnings`. Preserve the warning rather than adding a suppression.

## Next actions

1. Restore Docker engine access and scan the exact reviewed release build.
2. Capture the backend warning during the planned isolated suite and fix its owning source if actionable.
3. Continue Render and Supabase preparation while stable upstream fixes are unavailable.
4. Retain the dependency and image release gates. Recheck public release records before selecting any update.
