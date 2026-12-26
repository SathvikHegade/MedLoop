# Graph Report - MedLoop-Test  (2026-12-26)

## Corpus Check
- 104 files · ~208,411 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 22 file(s) not represented in the graph (top: (none) 4, .css 3, .ttf 3)

## Summary
- 1488 nodes · 3788 edges · 82 communities (76 shown, 6 thin omitted)
- Extraction: 99% EXTRACTED · 1% INFERRED · 0% AMBIGUOUS · INFERRED: 37 edges (avg confidence: 0.86)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `753f4673`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- delivery_contacts.py
- db.py
- app.py
- test_delivery.py
- Parameters
- pytest
- test_document_archive.py
- package.json
- Tour
- live_demo.py
- json
- subprocess
- test_access.py
- connect
- Operations.tsx
- Statement
- test_lifecycle.py
- Properties
- governance.py
- 007_operations.sql
- test_provider_contracts.py
- Action
- os
- Resources
- Properties
- Properties
- main.tsx
- validate
- environment
- settings.py
- SecurityGroupIngress
- staff
- patients
- Public.tsx
- reminders.ts
- test_rc4.py
- PublicAccessBlockConfiguration
- ContainerDefinitions
- Properties
- test_operational_adapters.py
- api
- edge
- outbox
- mail_transport.py
- 005_staff_access.sql
- 006_parcels.sql
- compilerOptions
- options
- db
- orders
- Clinical.tsx
- secrets
- worker
- Workspace
- worker
- options
- migrate
- Parameters
- ops_agent.py
- Accounts.tsx
- compose.secure.yaml
- x-app
- Properties
- flows.py
- drill.py
- environment
- init
- args
- networks
- compose.yaml
- ClusterSettings
- Properties
- Logs
- Access
- api
- secrets
- conflict.py
- 009_backup_records.sql
- 010_account_mail.sql
- 011_operational_alerts.sql

## God Nodes (most connected - your core abstractions)
1. `connect()` - 135 edges
2. `digest()` - 55 edges
3. `training()` - 42 edges
4. `change()` - 39 edges
5. `tick()` - 38 edges
6. `validate()` - 36 edges
7. `Tour` - 35 edges
8. `seed()` - 32 edges
9. `rows()` - 30 edges
10. `account()` - 25 edges

## Surprising Connections (you probably didn't know these)
- `read()` --calls--> `connect()`  [EXTRACTED]
  tools/second_cycle.py → db.py
- `consent_log` --references--> `patients`  [EXTRACTED]
  migrations/002_access.sql → schema.sql
- `order_state` --indexes--> `orders`  [EXTRACTED]
  migrations/002_access.sql → schema.sql
- `access_requests` --references--> `patients`  [EXTRACTED]
  migrations/002_access.sql → schema.sql
- `receipts` --references--> `orders`  [EXTRACTED]
  migrations/003_fulfilment.sql → schema.sql

## Import Cycles
- None detected.

## Communities (82 total, 6 thin omitted)

### Community 0 - "delivery_contacts.py"
Cohesion: 0.06
Nodes (50): main(), callback(), Event, Receipt, routes(), assigned(), choices(), dispatch() (+42 more)

### Community 1 - "db.py"
Cohesion: 0.09
Nodes (38): main(), deliver(), directory(), Application, apply(), audit(), close(), decide() (+30 more)

### Community 2 - "app.py"
Cohesion: 0.09
Nodes (40): action(), close_hold(), details(), Directory, directory(), headers(), health(), image() (+32 more)

### Community 3 - "test_delivery.py"
Cohesion: 0.14
Nodes (35): attempt(), drain(), PrivateProvider, SMS, WhatsApp, compose(), segments(), stamp() (+27 more)

### Community 4 - "Parameters"
Cohesion: 0.05
Nodes (43): Value, Description, Type, AWSTemplateFormatVersion, Type, Value, Value, Description (+35 more)

### Community 5 - "pytest"
Cohesion: 0.12
Nodes (29): scan(), allow_sample_partner(), sample(), seed(), act(), client(), details(), setup() (+21 more)

### Community 6 - "test_document_archive.py"
Cohesion: 0.08
Nodes (18): PostgresDocuments, archive_pending(), ArchiveError, claim(), enqueue_existing(), object_key(), SupabaseArchive, test_archive_keys_are_opaque_and_versioned() (+10 more)

### Community 7 - "package.json"
Cohesion: 0.06
Nodes (34): author, dependencies, react-dom@^19.3.1, @types/react@^19.3.4, @types/react-dom@^19.3.0, typescript@^7.0.2, vite@^8.4.3, description (+26 more)

### Community 8 - "Tour"
Cohesion: 0.19
Nodes (9): button(), field(), as_json(), ensure(), open_section(), pause(), show(), Tour (+1 more)

### Community 9 - "live_demo.py"
Cohesion: 0.12
Nodes (16): docker(), finish(), mailbox(), private(), run(), sign(), layout(), run() (+8 more)

### Community 10 - "json"
Cohesion: 0.09
Nodes (12): exercise(), test_console_only_and_optional_filtered_file(), test_no_project_or_unsafe_files(), check(), initialise(), main(), reject_duplicates(), check() (+4 more)

### Community 11 - "subprocess"
Cohesion: 0.11
Nodes (13): available_port(), entry(), login_menu(), main(), ready(), settings(), LauncherTests, check() (+5 more)

### Community 12 - "test_access.py"
Cohesion: 0.22
Nodes (30): drain_accounts(), activate(), apply_to(), complete(), decision(), forgot(), invitation(), link() (+22 more)

### Community 13 - "connect"
Cohesion: 0.17
Nodes (27): claim(), drain(), reconcile(), replay(), simulate(), connect(), audit(), proof_bytes() (+19 more)

### Community 14 - "Operations.tsx"
Cohesion: 0.10
Nodes (24): API, Directory(), Exceptions(), Header(), Health, Member, Monitoring(), Operations() (+16 more)

### Community 15 - "Statement"
Cohesion: 0.09
Nodes (25): Statement, Version, Properties, Type, Properties, Type, PolicyDocument, PolicyName (+17 more)

### Community 16 - "test_lifecycle.py"
Cohesion: 0.15
Nodes (14): work(), queue(), tick(), configuration(), send(), test_hold_resolution(), test_m04_dates(), test_m06_races() (+6 more)

### Community 17 - "Properties"
Cohesion: 0.08
Nodes (24): DeletionPolicy, Properties, Type, UpdateReplacePolicy, AllocatedStorage, AutoMinorVersionUpgrade, BackupRetentionPeriod, CopyTagsToSnapshot (+16 more)

### Community 18 - "governance.py"
Cohesion: 0.14
Nodes (13): Decision, Enrol, freeze(), Member, Pair, ReviewTicket, Revision, stop_org() (+5 more)

### Community 19 - "007_operations.sql"
Cohesion: 0.15
Nodes (20): governance, governance_by_org, lot_journal, lot_reservations, order_history, order_versions, org_name_ci, organisations (+12 more)

### Community 20 - "test_provider_contracts.py"
Cohesion: 0.15
Nodes (11): payment_event(), razorpay_order(), receive(), shiprocket(), Twilio, test_approved_messaging_contract(), test_courier_tracking_contract(), test_payment_replay_and_refunds() (+3 more)

### Community 21 - "Action"
Cohesion: 0.14
Nodes (12): WhatsApp, act(), Action, Line, case(), command(), new(), act() (+4 more)

### Community 22 - "os"
Cohesion: 0.19
Nodes (11): checkpoint_connection(), connection_options(), init(), pool(), port(), grant_runtime(), main(), test_patient_sessions_are_training_only() (+3 more)

### Community 23 - "Resources"
Cohesion: 0.11
Nodes (19): DependsOn, Type, Properties, Type, Type, Type, DBSubnetGroupDescription, SubnetIds (+11 more)

### Community 24 - "Properties"
Cohesion: 0.13
Nodes (19): Properties, AssignPublicIp, SecurityGroups, Subnets, Enable, Rollback, DeploymentCircuitBreaker, ContainerName (+11 more)

### Community 25 - "Properties"
Cohesion: 0.11
Nodes (19): CertificateArn, TargetGroupArn, Type, Properties, Type, Certificates, DefaultActions, HealthCheckPath (+11 more)

### Community 26 - "main.tsx"
Cohesion: 0.18
Nodes (14): lucide-react@^1.92.0, react@^19.3.1, lucide-react, react, areas, channels, Contact(), Parcel() (+6 more)

### Community 27 - "validate"
Cohesion: 0.22
Nodes (15): lifespan(), validate(), test_d08_no_live(), environment(), smtp_environment(), test_activation_flags_reject_unknown_values_and_training_approval(), test_database_file_errors_do_not_expose_the_path(), test_database_file_is_loaded() (+7 more)

### Community 28 - "environment"
Cohesion: 0.27
Nodes (18): environment, ACCOUNT_INBOX, ACCOUNT_ORIGIN, DATABASE_URL, DELIVERY_COURIER_FRESH_MINUTES, DELIVERY_PRIVATE_DIR, DELIVERY_SMS, DELIVERY_STAFF_FRESH_MINUTES (+10 more)

### Community 29 - "settings.py"
Cohesion: 0.13
Nodes (5): main(), submit(), _bounded_days(), mode(), create_backup()

### Community 30 - "SecurityGroupIngress"
Cohesion: 0.15
Nodes (17): Properties, Type, Properties, Type, Properties, Type, GroupDescription, SecurityGroupIngress (+9 more)

### Community 31 - "staff"
Cohesion: 0.15
Nodes (16): access_requests, assignments, consent_log, directory, factors, heartbeat, order_state, scoped_cases (+8 more)

### Community 32 - "patients"
Cohesion: 0.18
Nodes (14): by_patient_outbox, image_grants, worker_scan, patient_search, record_keys, document_archive_due, document_archive_jobs, attempts (+6 more)

### Community 33 - "Public.tsx"
Cohesion: 0.18
Nodes (13): App(), encodeProof(), Enrolment(), submit(), Brand(), Drawing(), faq, Landing() (+5 more)

### Community 34 - "reminders.ts"
Cohesion: 0.24
Nodes (13): addDays(), daysBetween(), DEFER_DAYS, deferralRisk(), DEMO_MEDICINES, DEMO_START, DemoMedicine, demoRefills() (+5 more)

### Community 35 - "test_rc4.py"
Cohesion: 0.33
Nodes (11): race(), admin(), login(), post(), register(), test_custody_and_payment(), test_lot_race(), test_member_scope() (+3 more)

### Community 36 - "PublicAccessBlockConfiguration"
Cohesion: 0.13
Nodes (15): ServerSideEncryptionConfiguration, DeletionPolicy, Properties, Type, UpdateReplacePolicy, BucketEncryption, PublicAccessBlockConfiguration, VersioningConfiguration (+7 more)

### Community 37 - "ContainerDefinitions"
Cohesion: 0.13
Nodes (15): Command, EntryPoint, Environment, Essential, Image, LogConfiguration, Name, PortMappings (+7 more)

### Community 38 - "Properties"
Cohesion: 0.13
Nodes (15): Properties, Type, Name, Value, AlarmActions, ComparisonOperator, Dimensions, EvaluationPeriods (+7 more)

### Community 39 - "test_operational_adapters.py"
Cohesion: 0.19
Nodes (4): ProviderResponse, ProviderTransport, test_mail_requires_approval_and_persists_private_job(), test_provider_transport_denies_unapproved_or_redirected_destination()

### Community 40 - "api"
Cohesion: 0.14
Nodes (14): cap_drop, cpus, depends_on, mem_limit, networks, read_only, restart, security_opt (+6 more)

### Community 41 - "edge"
Cohesion: 0.14
Nodes (14): cap_drop, cpus, depends_on, image, mem_limit, networks, ports, read_only (+6 more)

### Community 42 - "outbox"
Cohesion: 0.15
Nodes (13): delivery_queue, inbound, movements, receipts, simulated_inbox, windows, parcel_inbox, delivery_jobs (+5 more)

### Community 43 - "mail_transport.py"
Cohesion: 0.27
Nodes (7): configured(), drain(), eligible(), enqueue(), send(), spool(), test_uncommitted_mail_never_reaches_transport()

### Community 44 - "005_staff_access.sql"
Cohesion: 0.21
Nodes (12): account_audit, account_current, account_grants, account_help, account_jobs, account_limits, account_reviews, one_membership (+4 more)

### Community 45 - "006_parcels.sql"
Cohesion: 0.22
Nodes (12): contact_route, delivery_callbacks, delivery_choices, delivery_contacts, delivery_limits, delivery_review, one_main_parcel, one_remainder (+4 more)

### Community 46 - "compilerOptions"
Cohesion: 0.15
Nodes (12): compilerOptions, jsx, module, moduleResolution, noFallthroughCasesInSwitch, noImplicitAny, noImplicitReturns, noUncheckedSideEffectImports (+4 more)

### Community 47 - "options"
Cohesion: 0.24
Nodes (12): logging, logging, logging, driver, options, max-file, max-size, logging (+4 more)

### Community 48 - "db"
Cohesion: 0.17
Nodes (12): command, environment, healthcheck, image, volumes, POSTGRES_PASSWORD, POSTGRES_USER, interval (+4 more)

### Community 49 - "orders"
Cohesion: 0.21
Nodes (11): patient_items, items_order_history, payment_events, payment_intents, preserve_payment_events, assisted_notices, one_provider_event, settlement_exceptions (+3 more)

### Community 50 - "Clinical.tsx"
Cohesion: 0.21
Nodes (9): AdjustStock(), AssistedChoices(), CourierAssignment(), Inventory(), Lot, Offer, Save, Stock (+1 more)

### Community 51 - "secrets"
Cohesion: 0.18
Nodes (11): file, file, file, file, secrets, api, certificate, key (+3 more)

### Community 52 - "worker"
Cohesion: 0.18
Nodes (11): worker, cap_drop, command, cpus, mem_limit, networks, read_only, restart (+3 more)

### Community 53 - "Workspace"
Cohesion: 0.49
Nodes (11): api(), Sheet(), values(), Workspace(), act(), choose(), directory(), load() (+3 more)

### Community 54 - "worker"
Cohesion: 0.20
Nodes (10): depends_on, init, condition, worker, build, command, depends_on, restart (+2 more)

### Community 55 - "options"
Cohesion: 0.31
Nodes (10): logging, logging, driver, options, logging, max-file, max-size, logging (+2 more)

### Community 56 - "migrate"
Cohesion: 0.20
Nodes (10): cap_drop, command, cpus, mem_limit, networks, read_only, security_opt, stop_grace_period (+2 more)

### Community 57 - "Parameters"
Cohesion: 0.20
Nodes (10): Properties, Type, log_min_error_statement, log_parameter_max_length_on_error, log_statement, rds.force_ssl, Description, Family (+2 more)

### Community 58 - "ops_agent.py"
Cohesion: 0.24
Nodes (3): metrics(), RejectRedirect, run()

### Community 59 - "Accounts.tsx"
Cohesion: 0.31
Nodes (9): AccountPage(), decide(), load(), run(), submit(), accountRoute(), pages, patientHelp (+1 more)

### Community 60 - "compose.secure.yaml"
Cohesion: 0.22
Nodes (8): services, x-env, DATABASE_URL_FILE, MEDLOOP_MODE, PUBLIC_ORIGIN, SESSION_COOKIE, x-logging, driver

### Community 61 - "x-app"
Cohesion: 0.22
Nodes (9): x-app, cap_drop, cpus, mem_limit, networks, read_only, security_opt, stop_grace_period (+1 more)

### Community 62 - "Properties"
Cohesion: 0.50
Nodes (9): Properties, Cpu, ExecutionRoleArn, Memory, NetworkMode, RequiresCompatibilities, TaskRoleArn, Properties (+1 more)

### Community 63 - "flows.py"
Cohesion: 0.28
Nodes (4): Chat, review(), Review, wait_for_review()

### Community 64 - "drill.py"
Cohesion: 0.39
Nodes (6): backup(), client(), conn(), fresh(), restore(), snapshot()

### Community 65 - "environment"
Cohesion: 0.57
Nodes (8): environment, DATABASE_URL_FILE, MEDLOOP_MODE, PUBLIC_ORIGIN, SESSION_COOKIE, environment, environment, environment

### Community 66 - "init"
Cohesion: 0.29
Nodes (7): condition, db, build, command, depends_on, services, init

### Community 67 - "args"
Cohesion: 0.43
Nodes (7): build, UI_BUILD, args, context, build, build, build

### Community 68 - "networks"
Cohesion: 0.29
Nodes (7): external, name, networks, database, ingress, private, internal

### Community 69 - "compose.yaml"
Cohesion: 0.33
Nodes (5): volumes, data, mail, x-logging, driver

### Community 70 - "ClusterSettings"
Cohesion: 0.33
Nodes (6): Properties, Type, Name, Value, ClusterSettings, Cluster

### Community 71 - "Properties"
Cohesion: 0.33
Nodes (6): Properties, Type, Scheme, SecurityGroups, Subnets, LoadBalancer

### Community 72 - "Logs"
Cohesion: 0.33
Nodes (6): DeletionPolicy, Properties, Type, UpdateReplacePolicy, RetentionInDays, Logs

### Community 73 - "Access"
Cohesion: 0.67
Nodes (6): Access(), decide(), discard(), load(), open(), send()

### Community 74 - "api"
Cohesion: 0.40
Nodes (5): build, ports, restart, volumes, api

### Community 75 - "secrets"
Cohesion: 0.60
Nodes (5): secrets, secrets, source, target, secrets

## Knowledge Gaps
- **6 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Resources` connect `Resources` to `Parameters`, `PublicAccessBlockConfiguration`, `ClusterSettings`, `Properties`, `Properties`, `Logs`, `Statement`, `Properties`, `Properties`, `Parameters`, `SecurityGroupIngress`?**
  _High betweenness centrality (0.185) - this node is a cross-community bridge._
- **Should `delivery_contacts.py` be split into smaller, more focused modules?**
  _Cohesion score 0.06126126126126126 - nodes in this community are weakly interconnected._
- **Why does `Protocol` connect `delivery_contacts.py` to `Properties`?**
  _High betweenness centrality (0.175) - this node is a cross-community bridge._
- **Should `db.py` be split into smaller, more focused modules?**
  _Cohesion score 0.08671328671328671 - nodes in this community are weakly interconnected._
- **Why does `Properties` connect `Properties` to `delivery_contacts.py`, `SecurityGroupIngress`?**
  _High betweenness centrality (0.090) - this node is a cross-community bridge._
- **Should `app.py` be split into smaller, more focused modules?**
  _Cohesion score 0.0899854862119013 - nodes in this community are weakly interconnected._
- **Should `test_delivery.py` be split into smaller, more focused modules?**
  _Cohesion score 0.14299516908212562 - nodes in this community are weakly interconnected._