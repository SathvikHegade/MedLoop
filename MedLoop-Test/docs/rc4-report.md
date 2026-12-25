# MedLoop RC4 engineering report

## Delivered implementation

The existing React, FastAPI, PostgreSQL and LangGraph application was extended in place. Organisation review, staff management, partner revocation, assisted patient choices, batch stock, carrier assignment, exact-unit settlement and immutable history were introduced through migrations 007 and 008. The existing regression suite passed during that work.

The latest implementation adds the first platform and organisation administrator provisioning command, operational backup records, private queued SMTP mail, fixed-destination provider transports and aggregate HTTPS alerts. Migrations 009, 010 and 011 add the associated operational records. The SMTP worker checks that a grant committed and remains valid before sending. A claimed mail submission stays uncertain after an ambiguous result and requires reconciliation before another send.

The AWS proposal in `deploy/aws.yaml` provisions an HTTPS load balancer, private Fargate API and worker services, a migration task, encrypted Multi-AZ PostgreSQL with fourteen days of backups, private encrypted object storage, a log group, an SNS alarm topic and a database storage alarm. Defaults use 0.5 vCPU and 1 GiB per task, with db.t4g.small. These are proposed starting values requiring target measurements. Service counts default to zero. The current application continues to store prescriptions in PostgreSQL.

The Linux operational host configuration schedules a private PostgreSQL archive at 02:00 India time and checks aggregate health every minute. Deployment of the template and installation of the timers require an authorised target.

## Verification

The final PostgreSQL regression run passed all 68 collected tests in 205.78 seconds with migrations through 011. Three additional operational adapter tests passed separately in 2.88 seconds after the final atomic-spool adjustment. Frontend production compilation, source lint and the release asset scan also passed. The focused tests covered disabled email delivery, private queue persistence, rejection of uncommitted grants and restricted provider destinations. The 22-resource AWS template parsed locally. Provider sandbox execution, SMTP acceptance and target infrastructure execution still require authorised services.

The earlier two-organisation restore took 15.56 seconds, and the legacy rollback took 5.11 seconds. The directory smoke workload measured 40.21 ms median, 126.53 ms P95 and 246.14 ms P99 across eighty calls. Six public and staff views passed seven-width Chromium layout checks. The complete visible clinical-to-delivery walkthrough remains unfinished.

## Security and release restrictions

The release image scan completed with 1 critical and 94 high package findings. The comparison is retained in `acceptance/rc4-security.csv`. The scan produced a CycloneDX inventory outside the project. The dependency audit also identified CVE-2026-137940 in Pillow 13.0.0 without a listed fix. These results block release.

Live phone verification, real patient recipient routing, provider callback reconciliation against actual accounts and provider sandbox acceptance remain unfinished. The new HTTP transports complete authentication and destination restrictions for the existing adapter contracts. Connecting real patient workflows requires provider setup and its validation. The SMTP account adapter requires an approved service and shared private storage before activation.

The AWS configuration has not been deployed. Target networking, certificates, database roles and grants, image registry access, backup retention ownership, external alarm delivery and rollback on that target require validation. Independent privacy, clinical, pharmacy and legal approvals remain required before use with real patient data.

## Configure and operate

Use `.env.example` for placeholder settings. Configure secrets as files or managed Secrets Manager entries. The account mail, operational alert, courier and payment activation settings default to off. The [operations guide](release-operations.md) describes initial administrator provisioning, SMTP, scheduled backups, alerts, deployment prerequisites and rollback. Credentials belong in managed configuration.

The current supported readiness remains Level 1, local development. Production and staging release gates remain blocked. The source and recorded evidence support continued synthetic development and completion of the outstanding live integration and target validation work.
