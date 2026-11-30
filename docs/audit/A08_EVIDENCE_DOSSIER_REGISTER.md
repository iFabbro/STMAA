# STMAA A08 — Audit Readiness & Evidence Dossier

**Version:** Working register 0.6 (A02 Intel PyTorch remediation merged; audit finding remains open)
**Date:** 30 November 2026
**Repository:** `iFabbro/STMAA`
**Repository reference checked:** `main` at `31a7c0fcb8d2752824cc887c5c19f4a46d8d39b8` (post-merge PR #406)
**Purpose:** evidence traceability for A01–A07; not a new audit, certification, or readiness claim.

## Evidence conventions

- **Verified linkage:** PR/commit and report or source evidence directly inspected in GitHub or the supplied Roadmap file.
- **Reported:** information present in supplied project handoff/Roadmap, not independently re-run here.
- **Gap:** original report or exact retest evidence not recovered in this pass.
- A merged PR is not, by itself, proof that an audit finding is closed.
- This dossier preserves the audit conclusions and limits; it does not reopen or repeat concluded audits.

## A01 — Software Engineering & Architecture

**Disposition reported:** PASS WITH RESIDUAL RISKS, score 7.5/10; closed on 24 November 2026 according to the recovered prior audit context. This register does not reopen A01.
**Audit baseline reported:** `001a66cddf134ea7c5344ff292a1c08d0458c198`; local checkout `main`, clean, macOS 12.7.6 Intel, Python 3.12.13.
**Finding inventory recovered from prior audit context:** A01-F01 through A01-F04 and A01-OBS-03/A01-OBS-05. All were classified OPTIONAL in the reported audit outcome; no finding-specific remediation or retest was recorded as authorized/performed in that outcome.

| Finding | Reported description | Severity | Evidence/recovery status |
|---|---|---|---|
| A01-F01 | Branch protection/rulesets absent | Medium | Finding description recovered from prior audit context. Current GitHub branch metadata reports `main.protected=false`; repository rulesets endpoint returned an empty list on 27 Nov 2026. This confirms the current state, not a historical snapshot of branch settings on 24 Nov. No remediation PR identified. |
| A01-F02 | Import-time side effects | Low | Finding description recovered. PRs #179 and #362 contain related changes, but no primary evidence links either PR to this finding or proves complete remediation. |
| A01-F03 | Alternative import namespaces/package-fallback patterns | Low | Finding description recovered. PR #228 fixes one fallback import defect; it does not prove repository-wide namespace standardization or closure of this finding. |
| A01-F04 | Non-uniform network isolation in tests | Low | Finding description recovered. PR #297 adds an autouse suite-wide socket guard; no finding-specific linkage or retest record recovered. |
| A01-OBS-03 | Concentration of responsibilities in `BrokerExecutor` | Informational | Observation recovered. No refactor was proposed or mapped to a PR; do not treat as a remediation requirement. |
| A01-OBS-05 | Coverage reporting without a minimum `fail_under` threshold | Informational | Observation recovered. PR #356 adds line/branch coverage reporting but explicitly does not add a minimum threshold; it is instrumentation, not closure of the observation. |

**Related historical PRs — verified existence, merge and ancestry; not proven A01 remediation links:**

| PR / merge commit | Verified scope | Relationship limit |
|---|---|---|
| [#179](https://github.com/iFabbro/STMAA/pull/179) — `58e1098c758f3fd9184a6701ff610862209b182e` | Moves SQLite run creation/startup logging from module import to executable `main()`; adds lifecycle/import-side-effect regressions. Merged 30 Oct 2026. | Related to F02, but no explicit A01 finding linkage. |
| [#228](https://github.com/iFabbro/STMAA/pull/228) — `35cb8b04d8619570367dce6246d9b27f9d61501d` | Fixes missing `market_data_fingerprint` in the `data.alpaca_feed` fallback import and adds a subprocess regression. Merged 31 Oct 2026. | Related to import fallback behavior, but does not establish F03 remediation. |
| [#297](https://github.com/iFabbro/STMAA/pull/297) — `2eefa2caba38d933c833b76d87298ccf8a48d010` | Adds an autouse pytest network guard and tests for blocked socket entry points. Merged 6 Nov 2026. | Related to F04, but no direct finding/retest linkage. |
| [#356](https://github.com/iFabbro/STMAA/pull/356) — `f6e62b3aa199d419218cd80b1c78a678a1bbe363` | Adds cross-platform line/branch coverage reports. Merged 13 Nov 2026. | Explicitly introduces no minimum coverage threshold; does not close OBS-05. |
| [#362](https://github.com/iFabbro/STMAA/pull/362) — `c5045592f495c0f183c269b253bbda3b24fa94a5` | Defers dotenv loading until trade runtime startup; adds a regression proving importing `trade` does not load `.env`. Merged 15 Nov 2026. | Related to F02, but no explicit A01 finding linkage. |

The five PR merge commits above were compared with the reported A01 baseline; each is an ancestor of `001a66c...`. Their presence in the baseline is verified, but their inclusion does not prove they were authored as A01 remediation or retested against A01 acceptance criteria.

**A01 CI evidence verified on the exact reported baseline:**
- CI run [45048291683](https://github.com/iFabbro/STMAA/actions/runs/45048291683): completed success; Ubuntu, macOS 15 Intel, macOS 15 ARM and Ruff jobs all success. The three platform test jobs each report **1,591 passed** (Intel: 1 warning); no failed tests.
- Secrets scan [45048291733](https://github.com/iFabbro/STMAA/actions/runs/45048291733): completed success.
- Security Static Analysis [45048291750](https://github.com/iFabbro/STMAA/actions/runs/45048291750): Bandit and Semgrep jobs success.
- Security Baseline push [45048291800](https://github.com/iFabbro/STMAA/actions/runs/45048291800): Gitleaks and Python dependency audit jobs success.

**Primary coverage artifacts recovered from CI run 45048291683 (baseline SHA above):**

| Runner / artifact | Lines covered | Branches covered | Artifact |
|---|---:|---:|---|
| Ubuntu / `coverage-ubuntu-latest` | 7,081 / 20,612 (34.35%) | 2,483 / 3,698 (67.14%) | [14763733900](https://github.com/iFabbro/STMAA/actions/runs/45048291683) |
| macOS Intel / `coverage-macos-15-intel` | 7,082 / 20,612 (34.36%) | 2,482 / 3,698 (67.12%) | [14764139921](https://github.com/iFabbro/STMAA/actions/runs/45048291683) |
| macOS 15 / `coverage-macos-15` | 7,082 / 20,612 (34.36%) | 2,482 / 3,698 (67.12%) | [14764512823](https://github.com/iFabbro/STMAA/actions/runs/45048291683) |

The retained `coverage.xml` files were downloaded and their root counters inspected. At the A01 baseline, `pyproject.toml` `[tool.coverage.report]` contains `show_missing = true` and `skip_covered = true`, but no `fail_under` threshold. These artifacts substantiate coverage reporting and the absence of an enforced minimum; they do not prove an A01-specific retest or finding closure.

| Traceability element | Evidence / status |
|---|---|
| Original report | **Gap:** exact A01 report path/content not recovered from the current GitHub `docs/audit/` directory, repository code search, supplied project files, Project Library search, or prior conversation records. |
| Findings | Finding IDs, descriptions, severities and OPTIONAL classification recovered from prior audit context; original finding evidence and report linkage remain unavailable. |
| Remediation PR/commit | Related historical PRs listed above; no finding-specific remediation chain is proven. |
| Retest | Baseline CI/security workflow results and coverage artifacts verified. The 1,591-test platform runs are general CI evidence, not finding-specific A01 retests. No A01-specific retest artifact recovered. |
| Branch protection | Current `main` reports `protected=false`; rulesets list is empty. This is current-state evidence only. |
| Final status | Closed per prior audit outcome; no audit reopened. |
| Residual evidence gap | Original report, finding-level source evidence from the audit itself, explicit PR mapping and A01-specific retest records. CI coverage artifacts improve baseline evidence but do not replace the missing report. |

## A02 — Security & Supply Chain

**Disposition:** CLOSED — PARTIAL, score 6.5/10.  
**Audit baseline reported:** `001a66cddf134ea7c5344ff292a1c08d0458c198`; macOS Intel, Python 3.12.13.  
**Finding disposition:** `A02-DEP-01 — CLOSED (targeted technical retest PASS)`, based on PR #411 and the retained Intel CI job evidence below. The overall A02 score/status is unchanged because the original A02 report and exact advisory mapping remain unavailable.

| Traceability element | Evidence / status |
|---|---|
| Original report | **Gap:** exact A02 report path/content and original advisory mapping were not recovered. This remains a limitation; no advisory is attributed to the original auditor by inference. |
| Finding | `A02-DEP-01` — original observed dependency: Torch 2.2.2 on macOS Intel. **CLOSED — targeted technical retest PASS** for the Intel dependency-audit control and remediated Torch 2.15.0 environment. |
| Earlier remediation path | PR #354 and PR #406/#407 introduced and stabilized the dedicated Intel Conda environment. PR #406 merge commit: `31a7c0fcb8d2752824cc887c5c19f4a46d8d39b8`; PR #407 merge commit: `4b13135a8a8506a52bdfde5fe68772045416a2fd`. |
| Finding-specific remediation PR | [#411](https://github.com/iFabbro/STMAA/pull/411), merged 30 Nov 2026. PR head `5e719959905dbc616e7356266858fb4d68f289e3`; merge commit `10a7d4d2c52e70da2de42c2ff7c8028a4540e7ec`. Makes the Intel pip-audit inventory explicit and asserts Torch presence plus a clean vulnerability result. |
| Intel CI retest | [Workflow run 46488992898](https://github.com/iFabbro/STMAA/actions/runs/46488992898), Intel macOS job [142096135097](https://github.com/iFabbro/STMAA/actions/runs/46488992898), executed against PR head `5e719959905dbc616e7356266858fb4d68f289e3`. Retained log confirms `pip-audit==2.10.1`, inventory entry `torch==2.15.0`, `No known vulnerabilities found`, and both explicit assertions PASS. Job completed/success; 1,644 tests passed, 1 warning. |
| PR #411 required CI | All applicable workflow runs and jobs completed with conclusion `success`: CI (Ruff, Ubuntu, macOS ARM and macOS Intel), Secrets scan, Security Static Analysis and Security Baseline. No CI rerun was performed for this documentation update. |
| Earlier baseline dependency audit | The historical Ubuntu-only job [137287601574](https://github.com/iFabbro/STMAA/actions/runs/45048291800) did not cover the Intel-specific dependency and is superseded for this finding by the Intel-targeted evidence above. |
| Independent upstream advisory cross-check | The official PyTorch advisories [GHSA-53q9-r3pm-6pq6](https://github.com/pytorch/pytorch/security/advisories/GHSA-53q9-r3pm-6pq6) and [GHSA-63cw-57p8-fm3p](https://github.com/pytorch/pytorch/security/advisories/GHSA-63cw-57p8-fm3p) were previously recorded as contextual evidence affecting older versions. They are **not** asserted to be the exact advisory mapping in the missing original A02 report. |
| Final status | `A02-DEP-01 — CLOSED (targeted technical retest PASS)`. Overall A02 remains `CLOSED — PARTIAL` (6.5/10); this finding closure does not constitute a broader security certification. |
| Residual evidence gap | Original A02 report and exact advisory mapping remain unavailable. This limits reconstruction of the original rationale but does not invalidate the completed acceptance criteria for the specific Intel inventory/audit control documented here. The separate historical Gitleaks alert remains outside this finding's disposition. |

**Verified targeted retest — 30 November 2026**

- Remediation PR: [#411](https://github.com/iFabbro/STMAA/pull/411), head `5e719959905dbc616e7356266858fb4d68f289e3`; merged into `main` at `10a7d4d2c52e70da2de42c2ff7c8028a4540e7ec`.
- CI run: [46488992898](https://github.com/iFabbro/STMAA/actions/runs/46488992898); Intel macOS job [142096135097](https://github.com/iFabbro/STMAA/actions/runs/46488992898).
- The retained Intel job log confirms `pip-audit==2.10.1` executed in the Intel environment and its explicit inventory contains `torch==2.15.0`.
- Audit output: `No known vulnerabilities found`; both assertions passed: Torch is explicitly present in the pip-audit inventory and pip-audit reported no known vulnerabilities.
- Intel job conclusion: `completed / success`; Intel test suite: 1,644 passed, 1 warning.
- All required PR #411 workflow runs and jobs were completed successfully (CI, Ruff, Ubuntu, macOS ARM, macOS Intel, Secrets scan, Security Static Analysis and Security Baseline).
- No tests or scans were rerun for this documentation update.

**Disposition:** `A02-DEP-01 — CLOSED (targeted technical retest PASS)`. The evidence satisfies the acceptance criteria defined in this retest record: Intel audit completed, Torch explicitly covered, no known vulnerabilities reported, and applicable PR checks passed. This is not a broader security certification.

**Residual limitation:** the original A02 report and its exact advisory mapping remain unrecovered. The closure is therefore limited to the defined Intel dependency-audit control and the remediated PyTorch 2.15.0 environment; it does not reconstruct the original auditor's precise rationale or change the overall A02 disposition (`CLOSED — PARTIAL`, 6.5/10).

## A07 — Operational Resilience & Reliability

**Disposition reported in latest supplied Roadmap:** CLOSED — PASS WITH RESIDUAL RISKS, score 8/10. Do not rerun the soak absent new material evidence or explicit request.

**48-hour run evidence reported:** run `8b6f062e-472f-4e3b-88d9-b692763c61a5`, commit `001a66cddf134ea7c5344ff292a1c08d0458c198`, Paper read-only production provider. Start `2026-11-22T17:29:49.895084Z`; terminal `2026-11-24T17:29:41.003017Z`; elapsed monotonic `172800.005` seconds. Terminal status `completed` / `duration_elapsed`. 2,641 heartbeats and observations; SQLite integrity check `ok`; two recovered market-data retry warnings; no reported terminal failure or stop trigger. Automatic acceptance report remained `INCOMPLETE` solely on coverage predicate; Roadmap reconciles this against sleep-after-work loop semantics and records it as a residual criterion limitation, not evidence that the soak failed.

| Finding | Severity | Retest / evidence | Disposition |
|---|---|---|---|
| A07-01 — automated coverage threshold does not align with sleep-after-work loop semantics | Low | Run duration and 2,641 heartbeat/observation counts reported; automated coverage predicate remains false and report INCOMPLETE. No runner/threshold change or rerun. | Closed as audit residual risk, per Roadmap |
| A07-02 — maximum heartbeat gap 165.285 seconds, temporally associated with recovered market-data retries | Low | Retry-recovered warning events and run evidence reported; no terminal failure, persistent unavailable observation, stop-safety event or session failure recorded. | Closed as audit residual risk, per Roadmap |

| Traceability element | Evidence / status |
|---|---|
| Original report | [A07 Operational Resilience report](https://github.com/iFabbro/STMAA/blob/main/docs/audit/A07_OPERATIONAL_RESILIENCE_REPORT.md), blob SHA `545207c5773df0ab380566c957dd036f57527b3e`; report date/source commit noted in prior GitHub retrieval as 20 Nov / `8e7ae5e293608952190d39e02e295257dd18ac24`. The report reflects an earlier soak outcome and is materially superseded for the final disposition by the later supplied Roadmap/run evidence. Preserve it as historical, do not overwrite. |
| Later run evidence | Supplied Roadmap, section on post-soak evidence; details above. **Reported, not independently re-run.** |
| Remediation PRs | No remediation PR is asserted as closing A07-01/A07-02 in this register; the final closure is based on interpretation/reconciliation of the completed run and report criterion, not a code fix. |
| Retest | No retest soak requested or performed. Existing run evidence is reused. |
| Final status | Closed with residual risks, as reported by latest supplied Roadmap. |
| Conflict/history | The earlier A07 report on `main` states an unsuccessful/shorter run and open transport/telemetry findings. Subsequent supplied Roadmap documents a different completed 48-hour run on commit `001a66...`. Treat these as chronologically distinct evidence packages and preserve the original report. The later Roadmap/run package determines current disposition; do not silently rewrite the earlier report. |
| Residual evidence gap | The final post-soak evidence package/run artifacts were not fetched directly from repository storage in this pass; they are cited from the supplied Roadmap. |

## A03 — AI Governance & Model Risk (evidence consolidated)

**Verified report:** [A03 final audit report](https://github.com/iFabbro/STMAA/blob/main/docs/audit/A03_AI_GOVERNANCE_MODEL_RISK_REPORT.md), directly retrieved and inspected in full during A08 consolidation.
**Audit baseline:** `09b5eb55985b93c1c8b3a2ac1fac5ed202a16177`.
**Disposition:** CLOSED — PASS WITH RESIDUAL RISKS, 8/10 (report conclusion).
**Scope:** source-review, governance controls, documentation and offline/mock regression evidence only. No holdout activation or prospective outcome evidence.

| Finding / control | Remediation linkage | Retest evidence / status |
|---|---|---|
| A03-F01 — persisted accounting values trusted by semantic replay (Medium) | PR #395, merge/baseline `09b5eb55985b93c1c8b3a2ac1fac5ed202a16177` | PASS: replay reconstructs portfolio and SPY benchmark states; regression cases reject altered accounting values/metrics and semantically inconsistent ledger records. |
| A03-F02 — activation approval attribution insufficient (Medium) | PR #390 (`2169c6001d10702a26a07c1496e1a46883f930b0`) and PR #394 (`c0cae0514f5ac19edc56804fd6eddab3d8737673`) | PASS: structured operator identity, exact scope and review evidence bound to freeze-register/source conditions. Residual manual verification/no cryptographic identity proof. |
| A03-F03 — truthy non-boolean authorization accepted (Low) | PR #391 (`0a6440746082613da6181792499b31c2ea5cf940`) | PASS: strict bool check and negative regression cases. |
| A03-F04 — stale holdout documentation (Informational) | Documentation reconciled in A03 closeout | Remediated per report; holdout status remains PRE-FREEZE / NOT ACTIVE / COLLECTION NOT AUTHORIZED. |

**Post-merge verification (report evidence):** CI run `45815137366` (Ruff and Ubuntu/macOS Intel/macOS ARM tests), Security Baseline `45815137309`, Static Analysis `45815137426`, Secrets scan `45815137455`; all success on exact audited commit `09b5eb55985b93c1c8b3a2ac1fac5ed202a16177`. This was reported by the audit document; no workflows/tests were re-run during A08 consolidation.

**Explicit residuals:** manual external approval verification; holdout not activated (freeze-host validation remains a future authorization gate); no prospective 252-session outcome evidence; AST isolation tests cannot prove absence of all indirect execution paths; upstream data truth/lineage limitations remain referenced under A05.

| Traceability element | Evidence / status |
|---|---|
| Original report | **Verified:** report path above; full report inspected. |
| Findings | Four findings A03-F01 through A03-F04, IDs/severity/disposition mapped above. |
| Remediation PR/commits | #390, #391, #394, #395 mapped above. |
| Retest | **Reported:** specific regression retests and four post-merge workflows success on audited SHA. Not rerun during A08. |
| Final status | CLOSED — PASS WITH RESIDUAL RISKS, 8/10, per report. |
| Remaining gate | Holdout freeze/activation remains unauthorized and is not an A08 evidence gap or closure condition for A03. |

## A04–A06 cross-register references

These audits are summarized here to maintain the A08 cross-register, not to reopen them:

- **A04:** benchmark audit closed per Roadmap. The multi-seed exposure-matched equal-weight comparator remains INCONCLUSIVE where no result payload exists; the separate seed-42 single-seed matched comparison must not be generalized to all seeds. Draft PR #375 remains unmerged and is not confirmed evidence.
- **A05:** finding A05-F01 mitigated by PR #384, merge `db01b78cfcc485b5488f08d91b091bcc27b08ad8`; retest/CI reported green. Residual limitations remain.
- **A06:** PRs #386, #387, #388; merge baseline `82a24d4a9a56cb77f154674409ea975edbd9e91e`; closed with residual risks per Roadmap. No live broker fault-injection claimed.

## Consolidated open evidence gaps / residuals

1. **A01:** original report and finding-level audit evidence remain missing. The exact-baseline CI jobs (1,591 passed on each platform) and coverage XML artifacts are now recovered; measured line coverage is 34.35–34.36%, branch coverage 67.12–67.14%, with no configured `fail_under`. These are baseline quality artifacts, not finding-specific retests. Related PRs #179, #228, #297, #356 and #362 remain contextual only; no finding-specific remediation/retest mapping is proven.
2. **A02:** original report and exact advisory mapping remain missing. The two official PyTorch advisories GHSA-53q9-r3pm-6pq6 (CVE-2025-32434) and GHSA-63cw-57p8-fm3p (CVE-2026-24747) include version 2.2.2 in their affected ranges; this is corroborating external evidence, not attribution to the missing report. PR #406 now implements the Intel packaging remediation with PyTorch 2.15.0 and all 9/9 PR checks succeeded. `A02-DEP-01` nevertheless remains open pending original advisory mapping and a finding-specific security retest/acceptance record. The scheduled Gitleaks alert remains separately unclassified; its source line passes variable attributes rather than a visible literal credential, so a true leak is not established. The prior successful dependency audit ran on Ubuntu and did not clear the Intel-specific dependency.
3. **A07:** later 48-hour run package is referenced by the supplied Roadmap, but run artifacts were not independently fetched from repository storage in this pass. Historical report remains preserved and explicitly superseded for disposition by later evidence.
4. **A04:** exposure-matched equal-weight multi-seed comparator remains inconclusive; draft PR #375 is not merged and is not confirmed evidence.
5. **A03:** holdout remains PRE-FREEZE / NOT ACTIVE / COLLECTION NOT AUTHORIZED; this is a deliberate authorization gate, not a missing audit-evidence gap.
6. **A06:** residual risks remain as listed in its final report/handoff; no live broker fault injection or local macOS 12.7.6 retest claimed.

## Overall A08 status

**CLOSED — DOSSIER CONSOLIDATION COMPLETE WITH DECLARED EVIDENCE GAPS (administrative/documentary closure only; no overall audit PASS implied).** The register was initially published through PR #398, aligned with Roadmap/README through #399, consolidated A03 in #400, and expanded A01/A02 primary evidence through #401/#402. The closeout relies on existing evidence and document inspection; no audit tests were rerun. Missing A01/A02 original reports, A02-DEP-01 audit closure (technical remediation PR #406 merged; exact original advisory mapping and finding-specific retest remain pending), the unclassified Gitleaks event, the missing independently stored A07 run package, and the A04 multi-seed comparator payload limitation remain explicitly open as applicable. A08 closure does not resolve or downgrade these gaps and does not imply certification, compliance attestation, release authorization, live-trading readiness, or profitability. No source, model, configuration, `.env`, runtime, holdout or broker state was changed.

## Next step

A08 documentary consolidation is complete. Maintain the declared gaps as residual evidence limitations. Any further work to close A02-DEP-01 (recover original report/advisory mapping and perform an approved finding-specific retest), adjudication of the Gitleaks alert, recovery of the original A01/A02 reports or A07 package, or additional A04 comparator evidence requires a separate scoped authorization/decision; do not infer closure from this dossier.