# P3.1 — Backup & Restore Contract

**Status:** design baseline for implementation  
**Scope:** isolated backup/restore only; no operating-system runtime mutation, no broker access, no order operations.  
**Repository baseline:** `main` at `8c9b8c82fa9d8e80a7be0886271ef29e48c511dc` (PR #426).

## 1. Objective

Provide a repeatable backup of the minimum persistent state required to recover STMAA, and prove a complete restore into a new, empty, isolated directory. The backup must preserve safety-critical execution state exactly and must never turn missing, corrupt, or unresolved state into an apparently clean state.

This contract does not certify broker state as current, make STMAA production-ready, or authorize Paper/live trading.

## 2. Inventory

The backup implementation must use an explicit allowlist. It must not copy the whole `logs/` or `models/` directories.

| Logical role | Default source | Requiredness | Treatment |
|---|---|---:|---|
| `broker_state` | `logs/execution/broker_state.json` (overridable by `STMAA_BROKER_STATE_FILE`) | Required when a configured broker state exists; never synthesize an empty replacement | Preserve exact JSON state, including `order_submission_unresolved`, `order_submission_confirmed`, `emergency_liquidation_pending`, `emergency_liquidation_unresolved`, `corporate_action_reconciliation`, and `opg_batches`. Validate JSON and supported `state_schema_version`; do not normalize or resolve intents. |
| `sqlite_audit_db` | `logs/stmaa.db` (`src/utils/sqlite_logger.py: DB_PATH`) | Optional only when no database exists; if present, backup must succeed | Capture with SQLite Online Backup API into a standalone database snapshot. Preserve `runs`, `events`, `snapshots`, indexes, schema and rows. |
| `monitoring_snapshot` | `logs/hub_state.json` (`src/utils/monitoring_state.py: HUB_STATE_PATH`) | Optional | Include exact snapshot bytes if present and valid JSON object. If absent, record an explicit absent entry; never manufacture one. |
| `ppo_runtime_manifest` | `models/ppo_trading_model.zip.metadata.json` (default PPO model path plus `.metadata.json`) | Required when PPO inference is part of the selected runtime | Preserve exact runtime manifest bytes. Validate supported contract and safe artifact filename. |
| `ppo_active_generation` | Content-addressed model named by `artifact_file` in the runtime manifest, normally `models/ppo_trading_model.<sha256>.zip` | Required when runtime manifest exists | Include exactly the generation referenced by the manifest; verify filename and SHA-256. Do not silently substitute another generation. |

### 2.1 Configured path overrides

- Resolve `STMAA_BROKER_STATE_FILE` using the same repository-relative/absolute path rules as `BrokerExecutor`.
- Resolve the PPO model path from the effective `PPOAgent.model_path`; its runtime manifest is that path plus `.metadata.json`.
- Do not read or include `.env`. If an override cannot be obtained from the explicitly supplied process environment or backup arguments, stop and require the operator to provide the path explicitly.
- Store only a logical role and a safe relative payload path in the backup manifest; do not persist absolute workstation paths.
- Restore maps logical roles into the isolated destination's canonical paths. It must never write back to the original source paths.
- Reject symlinks, non-regular files, path traversal, duplicate payload paths and paths that escape the approved source/destination roots.

### 2.2 Separate evidence, not operational restore state

The following are not part of the minimum operational restore set:

- PPO shadow/holdout ledgers, activation records and research snapshots. If archived separately for evidence retention, they must remain clearly labelled research evidence and must not be loaded or activated by restore. Holdout remains PRE-FREEZE / NOT ACTIVE / COLLECTION NOT AUTHORIZED.
- Paper-soak raw logs, reports and temporary monitor output. These may be retained as a separate evidence archive; they are not required to reconstruct current execution state.
- Historical PPO generations not referenced by the active runtime manifest. They may be retained separately for historical rollback, but are not required by the minimum P3.1 backup.
- Dataset caches, downloaded market data, derived features, training scratch files and rebuildable reports.

## 3. Mandatory exclusions

Never include:

- `.env`, API keys, API secrets, access tokens, credentials, cookies or other secrets;
- lock files, PID files, sockets, temporary/staging files, partial downloads, caches, `.pyc`, virtual environments or dependency caches;
- broker SDK/client objects or transient in-memory verification flags;
- unreferenced model files, unless explicitly copied into a separate historical archive;
- arbitrary files discovered by recursive directory copying.

Backup output must be created with restrictive permissions where supported. It must not be uploaded or transmitted externally by this workflow.

## 4. Consistency and backup preconditions

1. STMAA application processes must be stopped; no process may be writing broker state, monitoring state, model metadata or SQLite.
2. The backup must fail closed if process quiescence cannot be established. It must not stop processes itself.
3. SQLite must be copied using the SQLite Online Backup API (or an equivalent SQLite-supported consistent snapshot mechanism). Do not copy only `stmaa.db` at filesystem level while it may be open.
4. Do not copy `-wal` or `-shm` as independent payload files. The standalone SQLite snapshot must pass `PRAGMA integrity_check` and foreign-key checks.
5. The broker JSON and PPO manifest/model pair must be read without following symlinks and validated before publication.
6. A backup is assembled in a new staging directory and published under a new, non-existing destination name. Never overwrite an existing backup.

The quiescence requirement is deliberate: an SQLite-consistent snapshot alone cannot guarantee a cross-file point-in-time match with the broker JSON, monitoring snapshot and PPO manifest.

## 5. Backup manifest

The backup root contains a versioned `manifest.json` and a payload directory. The manifest must include:

- `format` and `format_version`;
- `created_at_utc` in timezone-aware ISO-8601 form;
- source application commit SHA (or explicit `unknown`, never a guessed value);
- a list of entries, each with logical `role`, safe relative `path`, `required`, `present`, byte `size`, SHA-256, and content/schema identifier where applicable;
- explicit absent entries for optional sources not present;
- no secrets, absolute source paths, account credentials or environment dumps.

Every present payload file must have exactly one manifest entry. Every manifest entry must resolve to exactly one regular payload file. Reject unlisted files and missing payloads.

## 6. Restore contract

1. Restore requires a destination path that does not exist or is an empty directory explicitly created for this restore. Never overwrite existing files.
2. Validate the entire manifest and every payload path before writing any restored payload.
3. Reject unsupported format/schema versions, path traversal, absolute paths, symlinks, duplicate roles/paths, missing files, unlisted files, size mismatches and SHA-256 mismatches.
4. Validate broker JSON schema/version and preserve all safety-critical maps and unresolved entries exactly. A missing map must not be silently replaced with an empty map during restore.
5. Validate SQLite with `PRAGMA integrity_check`, foreign-key checks and expected tables. Preserve historical run status and events; do not run orphan recovery or migrations during restore.
6. Validate the PPO runtime manifest against the active content-addressed generation: the referenced file must exist, its name must match the declared digest and its bytes must match SHA-256. Do not deserialize or activate the model as part of restore.
7. Validate monitoring JSON if present.
8. Build the restore under a sibling staging directory. Publish it only after every validation succeeds, using an atomic same-filesystem directory rename where supported. On any failure, remove staging and leave the destination absent/empty; never report success for a partial restore.
9. Emit a concise restore report with source backup ID, destination, restored roles, absent optional roles and validation results. Do not include secrets.

## 7. Post-restore safety state

- Restored broker state is historical local evidence, not live broker truth.
- Restore must not make broker data fresh, set transient account identity verification flags, clear unresolved intents, or mark pending work complete.
- No broker API calls, order submissions, cancellations, replacements, liquidations or trading-loop startup are permitted in P3.1.
- Before any later operational restart, a separately authorized read-only preflight/reconciliation must establish current account identity and reconcile local unresolved state. Ambiguity remains blocked/fail-closed.
- No live-trading path is introduced or enabled.

## 8. Acceptance criteria

- [ ] Backup and restore tests use only synthetic fixtures and temporary directories.
- [ ] No test reads or writes the real checkout's `.env`, `logs/`, `models/`, runtime or broker state.
- [ ] Backup refuses active/non-quiescent writers and never stops them.
- [ ] Manifest records exact file sizes and SHA-256 values; tampering is detected.
- [ ] SQLite snapshot passes integrity and foreign-key checks and preserves all fixture rows.
- [ ] Broker unresolved submissions, pending/unresolved liquidations and OPG batches survive round-trip unchanged.
- [ ] PPO manifest points to the exact restored content-addressed generation and digest verification passes.
- [ ] Missing optional monitoring state is explicit; missing/corrupt required state fails closed.
- [ ] Restore rejects non-empty destinations, traversal, symlinks, duplicates, missing/unlisted files and corrupt payloads.
- [ ] Injected failure at each staging/publication boundary cannot leave a destination reported as successfully restored.
- [ ] No broker access or mutation occurs; no real runtime or operating-system state is modified.

## 9. Implementation boundary

P3.1 implementation should be the smallest standalone backup/restore module plus focused tests and this contract. Do not add dependencies, generalize into a system-wide backup framework, refactor broker execution, change model/configuration/runtime, or start P3.2/P3.3 work under this task.

The implementation must be reviewed against the current code paths and this contract before any use on a real checkout. Initial execution and all acceptance tests remain confined to temporary fixtures.
