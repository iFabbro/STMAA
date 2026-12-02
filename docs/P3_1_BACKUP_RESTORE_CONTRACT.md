# P3.1 — Backup & Restore Contract

**Status:** specification baseline; implementation not started  
**Scope:** isolated backup and restore of the minimum operational state  
**Safety boundary:** offline only; no broker access, order operations, trading-loop startup, or real-runtime mutation  
**Baseline:** `main` at the repository baseline recorded in `ROADMAP.md`

## 1. Objective

Define a repeatable backup of the persistent state required to reconstruct STMAA locally, then prove a complete restore into a new, empty, isolated destination.

The backup must be internally verifiable and preserve safety-critical execution state exactly. Missing, corrupt, incomplete, or unresolved state must never be converted into an apparently clean or resolved state.

A successful restore proves only that the selected local artifacts were copied and validated. It does not prove that broker state is current, that the account is safe to trade, or that STMAA is production-ready.

## 2. Scope and source inventory

The implementation must use an explicit allowlist of logical artifacts. It must not recursively copy all of `logs/` or `models/`.

| Logical role | Default source | Inclusion rule | Required handling |
|---|---|---|---|
| `broker_state` | `logs/execution/broker_state.json`; may be overridden by `STMAA_BROKER_STATE_FILE` | Required when a configured broker-state file exists; absence must be explicit and must not be synthesized | Preserve the complete JSON document, including known and unknown fields. Validate JSON and supported `state_schema_version`; do not normalize, migrate, reconcile, or resolve intents. |
| `sqlite_audit_db` | `logs/stmaa.db` (`src/utils/sqlite_logger.py: DB_PATH`) | Optional only if the database is absent; if present, backup must succeed | Use SQLite Online Backup API or an equivalent SQLite-supported consistent snapshot. Preserve schema, indexes, rows and relationships. |
| `monitoring_snapshot` | `logs/hub_state.json` (`src/utils/monitoring_state.py: HUB_STATE_PATH`) | Optional | Preserve exact bytes when present; validate that content is a JSON object. Record absence explicitly. |
| `ppo_runtime_manifest` | `models/ppo_trading_model.zip.metadata.json` (effective PPO model path plus `.metadata.json`) | Required when the selected runtime uses PPO inference and a runtime manifest is configured | Preserve exact bytes; validate supported manifest/contract fields and safe artifact reference. |
| `ppo_active_generation` | Content-addressed model referenced by the runtime manifest, normally `models/ppo_trading_model.<sha256>.zip` | Required when the runtime manifest is included | Include exactly the referenced generation; verify its filename/reference and recomputed SHA-256. Do not substitute another generation. |

### 2.1 Effective paths and path safety

- Resolve the broker-state path exactly as `BrokerExecutor` does: `STMAA_BROKER_STATE_FILE` from the explicitly supplied process environment takes precedence; a relative override is anchored to the repository root; otherwise use `<repository>/logs/execution/broker_state.json`.
- Resolve the PPO base model path with the shared `resolve_model_path()` semantics used by `PaperTradingBot`: explicit `model_path` argument first, then `STMAA_MODEL_PATH`, then `models/ppo_trading_model.zip`; relative paths are anchored to the repository root, not the current working directory. The runtime manifest is the resolved base path plus `.metadata.json`; the active generation is the manifest's `artifact_file` relative to the base path's parent.
- The backup tool must not load `.env`. Its effective inputs are explicit backup arguments, then the process environment, then code defaults. If runtime configuration depends on a value that exists only in `.env`, require the operator to supply that value explicitly; do not guess or silently use a different artifact.
- Store only a logical role and safe relative payload path in the backup manifest. Never persist absolute workstation paths.
- Restore maps logical roles into canonical paths under the isolated destination; it must never write to original source paths.
- Reject symlinks, non-regular files, path traversal, absolute payload paths, duplicate roles, duplicate payload paths, and paths escaping approved source or destination roots.
- Preserve unknown fields and nested records in included state documents. Validation must not reconstruct documents from a partial list of known keys.

### 2.2 Research evidence and non-operational artifacts

These are outside the minimum operational restore set:

- PPO shadow/holdout ledgers, activation records and research snapshots. If archived separately for evidence retention, label them as research evidence; restore must not load or activate them. Holdout remains **PRE-FREEZE / NOT ACTIVE / COLLECTION NOT AUTHORIZED**.
- Paper-soak raw logs, reports and temporary monitor output. These may be retained separately as evidence, but are not required to reconstruct the selected operational state.
- Historical PPO generations not referenced by the active runtime manifest. They may be retained in a separate historical archive, but are not part of the minimum P3.1 backup.
- Dataset caches, downloaded market data, derived features, training scratch files and rebuildable reports.

## 3. Safety-critical execution state

The complete broker-state JSON is the unit of preservation. In particular, backup and restore must preserve, without filtering or transformation:

- `order_submission_unresolved`;
- `order_submission_confirmed`;
- `emergency_liquidation_pending`;
- `emergency_liquidation_unresolved`;
- `opg_batches`;
- `corporate_action_reconciliation`;
- `state_schema_version`, `state_revision`, and all other top-level and nested fields.

The list above identifies known critical fields; it is not an allowlist. Unknown fields must also survive the round trip.

Validate broker state against the persistence contract actually accepted by `BrokerExecutor`, without applying its in-memory compatibility migration:

- Both supported versions (`state_schema_version` 1 and 2) require the four object maps `emergency_liquidation_pending`, `emergency_liquidation_unresolved`, `order_submission_unresolved`, and `order_submission_confirmed`; order-submission map values must be objects.
- `state_revision`, when present, must be an integer greater than or equal to zero; its absence is accepted by the current loader as legacy revision zero and must remain absent in the backup/restore payload.
- `corporate_action_reconciliation` is optional in both versions; if present it must be an object. Preserve absence rather than synthesizing an empty map.
- Version 1 does not define `opg_batches`; preserve its absence. If a v1 document contains `opg_batches`, reject it as a mixed/unsupported schema rather than silently dropping or rewriting it.
- Version 2 requires `opg_batches` as an object map whose values are objects.
- Preserve any additional fields and nested values unchanged. Unsupported schema versions, missing version-required fields, invalid types, malformed records, or corrupt JSON fail closed. Do not apply the v1-to-v2 in-memory upgrade performed by `BrokerExecutor._load_state()`.

Restore is a byte-preserving local recovery operation, not a broker reconciliation. It must not mark intents confirmed/completed, clear pending or unresolved entries, refresh timestamps, or infer that an ambiguous submission did not occur.

## 4. Mandatory exclusions

Never include:

- `.env`, API keys, API secrets, access tokens, credentials, cookies, or environment dumps;
- lock files, PID files, sockets, temporary/staging files, partial downloads, caches, `.pyc`, virtual environments, or dependency caches;
- broker SDK/client objects or transient in-memory verification flags;
- unreferenced model files, unless copied separately into an explicitly labelled historical archive;
- arbitrary files discovered by recursive directory copying.

Create backup output with restrictive permissions where supported. This workflow must not upload or transmit backup contents externally.

## 5. Consistency and backup preconditions

1. The operator must stop every STMAA process that can write any included source before starting backup. The backup tool must never stop, signal, or otherwise control those processes.
2. The current persistence code does **not** expose one shared maintenance/quiescence barrier across broker JSON, monitoring JSON, PPO metadata/artifacts, and SQLite. The broker `.lock` serializes broker-state persistence only; the PPO artifact lock protects PPO artifact publication only; monitoring writes use atomic replacement without a shared lock; SQLite connections are independent. Therefore absence of an individual lock or PID is not proof that all writers have stopped.
3. For this P3.1 implementation, backup is permitted only after an explicit operator quiescence attestation is supplied through the backup API/CLI. The tool must record that attestation and its timestamp in the manifest/report, and must perform a best-effort read-only process check for known STMAA writer entry points. If the attestation is absent, process enumeration is unavailable, or a known writer is detected, fail closed. The process check is supplementary and must never be described as proof that no arbitrary Python process can write these files.
4. The tool must report quiescence as `operator_attested` (not `machine_verified`). It must not claim a cross-file atomic point-in-time snapshot. If the operator cannot safely attest that all writers are stopped, backup is refused.
5. A future machine-enforced guarantee would require a common maintenance barrier adopted by every writer; that is outside this document's approved P3.1 scope and must not be simulated by checking unrelated locks.
6. SQLite must be captured with SQLite Online Backup API (or an equivalent SQLite-supported consistent snapshot). Do not copy only `stmaa.db` at filesystem level while it may be open.
7. Do not package `-wal` or `-shm` as independent payload files. The standalone SQLite snapshot must pass `PRAGMA integrity_check` and `PRAGMA foreign_key_check`.
8. Read broker JSON and the PPO manifest/model pair without following symlinks; validate before publishing the backup.
9. Assemble the backup in a new staging directory and publish under a new, non-existing backup destination. Never overwrite an existing backup.

Quiescence is required because a consistent SQLite snapshot alone cannot guarantee a cross-file point-in-time match with broker JSON, monitoring state, and the PPO manifest/model pair. The current code supports per-resource atomicity/locking in places, not a repository-wide snapshot barrier.

## 6. Backup format and manifest

The backup root contains a versioned `manifest.json` and a payload directory. The manifest must include:

- `format` and `format_version`;
- `created_at_utc` as timezone-aware ISO-8601;
- source application commit SHA, or explicit `unknown` if it cannot be established;
- one entry per logical role, with safe relative `path`, `required`, `present`, byte `size`, SHA-256, and content/schema identifier where applicable;
- explicit absent entries for optional sources that are not present;
- no secrets, absolute source paths, credentials, or environment dumps.

Every present payload file must have exactly one manifest entry, and every present manifest entry must resolve to exactly one regular payload file. Reject unlisted files and missing payloads. The manifest itself is validated structurally; its payload hashes protect the included files.

## 7. Restore contract

1. Restore target must be absent or an explicitly supplied empty directory. Never overwrite existing files.
2. Validate the complete manifest and all payload paths before writing restored payloads.
3. Reject unsupported format/schema versions, path traversal, absolute paths, symlinks, duplicate roles/paths, missing files, unlisted files, size mismatches, and SHA-256 mismatches.
4. Validate broker JSON and supported schema version. Preserve the complete document, including all pending/unresolved records and unknown fields. Do not migrate or rewrite it.
5. Validate SQLite using `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, and expected tables. Preserve historical run status and events. Do not run orphan recovery, migrations, or application startup during restore.
6. Validate the PPO runtime manifest against the exact active content-addressed generation: the file must exist, its name/reference must match the declared digest, and its bytes must match SHA-256. Do not deserialize or activate the model.
7. Validate monitoring JSON if present.
8. Build the restore under a sibling staging directory. Publish only after all validations pass, using an atomic same-filesystem directory rename where supported. On failure, remove staging and leave the destination absent or empty; never report success for a partial restore.
9. Produce a concise restore report containing backup identifier, destination, restored roles, absent optional roles, and validation outcomes. Do not include secrets.

## 8. Post-restore safety semantics

- Restored broker state is historical local evidence, not live broker truth.
- Restore must not make broker data fresh, set transient account-identity verification flags, clear unresolved intents, or mark pending work complete.
- No broker API calls, order submissions, cancellations, replacements, liquidations, or trading-loop startup are permitted in P3.1.
- Before any later operational restart, a separately authorized read-only preflight/reconciliation must establish current account identity and reconcile local unresolved state. Ambiguity remains blocked/fail-closed.
- No live-trading path is introduced or enabled.

## 9. Acceptance criteria

- [ ] Backup and restore tests use only synthetic fixtures and temporary directories.
- [ ] Tests never read or write the real checkout's `.env`, `logs/`, `models/`, runtime, or broker state.
- [ ] Backup requires an explicit operator quiescence attestation, records it as `operator_attested`, performs the documented best-effort read-only process check, refuses when that check is unavailable or a known writer is detected, and never stops processes. It does not claim machine-verified global quiescence.
- [ ] Manifest records exact file sizes and SHA-256; payload tampering is detected.
- [ ] SQLite snapshot passes integrity and foreign-key checks and preserves fixture rows and relationships.
- [ ] Broker unresolved submissions, confirmed submissions, pending/unresolved liquidations, supported-version OPG batches, optional corporate-action reconciliation, and unknown fixture fields survive round trip unchanged; v1/v2 validation follows the version-specific rules in Section 3 without schema migration.
- [ ] PPO manifest references the exact restored content-addressed generation and digest verification passes.
- [ ] Missing optional monitoring state is explicit; missing/corrupt required state fails closed.
- [ ] Restore rejects non-empty destinations, traversal, symlinks, duplicate roles/paths, missing/unlisted files, and corrupt payloads.
- [ ] Injected failures during staging/publication cannot leave a destination reported as successfully restored.
- [ ] No broker access or mutation occurs; no real runtime, model, configuration, or operating-system state is modified.

## 10. Implementation boundary

P3.1 implementation is limited to the smallest standalone backup/restore module, focused tests, and any narrowly necessary documentation update.

Do not add dependencies, build a general-purpose backup framework, refactor broker execution, change model/configuration/runtime behavior, or start P3.2/P3.3 work under this task.

The implementation must be checked against the current persistence code paths before use on a real checkout. Initial execution and all acceptance tests remain confined to temporary fixtures. This document does not authorize execution against a real Paper account or real runtime.
