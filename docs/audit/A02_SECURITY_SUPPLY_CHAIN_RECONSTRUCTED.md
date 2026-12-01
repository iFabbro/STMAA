# A02 — Security & Supply Chain
## Reconstructed audit report

**Document type:** Reconstructed report — not the recovered original  
**Reconstruction date:** 1 December 2026  
**Repository:** `iFabbro/STMAA`  
**Audit baseline reported in A08:** `001a66cddf134ea7c5344ff292a1c08d0458c198`  
**Environment:** macOS Intel, Python 3.12.13  
**Overall disposition:** `CLOSED — PARTIAL`  
**Score:** 6.5/10

> **Provenance and limitation**
>
> The original A02 report has not been recovered. This document reconstructs only the findings, remediation history, test evidence and disposition explicitly recorded in the current Roadmap, A08 Evidence Dossier Register and A02-DEP-01 Intel retest record. It is not a reproduction of the auditor's original report. In particular, the exact advisory mapping and complete original finding inventory are unknown and are not inferred here.

## 1. Executive summary

The available A02 evidence identifies a dependency-security issue affecting the PyTorch package installed in the macOS Intel environment. The earlier Intel-specific package was PyTorch 2.2.2. The historical dependency audit ran on Ubuntu and therefore did not establish that the Intel-specific distribution had been audited.

The finding tracked in the available evidence is `A02-DEP-01`. The Intel environment was subsequently moved to a dedicated Conda definition using PyTorch 2.15.0. PR #411 then made the Intel dependency-audit inventory explicit and added assertions that Torch was present in that inventory and that `pip-audit` reported no known vulnerabilities.

The retained Intel CI job for PR #411 confirms:
- `pip-audit==2.10.1` executed in the macOS Intel environment;
- the explicit inventory included `torch==2.15.0`;
- the audit output was `No known vulnerabilities found`;
- both assertions passed;
- the Intel job completed successfully.

The Roadmap therefore records the technical closure criteria for `A02-DEP-01` as met. The overall A02 disposition remains `CLOSED — PARTIAL` (6.5/10), because the original report and exact advisory mapping remain unavailable.

## 2. Scope and evidence boundaries

### Evidence available

The current repository documentation supports reconstruction of:
- the Intel-specific PyTorch dependency issue;
- the limitation of the earlier Ubuntu-only dependency audit;
- the platform-specific remediation path in PRs #354, #406 and #407;
- the Intel-targeted security retest in PR #411;
- the historical Gitleaks alert recorded separately in A08;
- the final audit disposition and remaining provenance gap.

### Evidence not recovered

The available sources do not establish:
- the original A02 report text or file;
- the complete list of original A02 findings;
- the exact upstream advisory or advisories cited by the original auditor for `A02-DEP-01`;
- the original severity rationale and full acceptance criteria;
- a complete finding-to-remediation-to-retest mapping for any findings not represented in the current records.

No missing content is reconstructed by assumption.

## 3. Finding A02-DEP-01 — Intel PyTorch dependency

### 3.1 Finding context

A08 records PyTorch 2.2.2 as the previously observed package in the macOS Intel environment. At the relevant baseline, dependency markers selected PyTorch 2.2.2 specifically for macOS Intel and PyTorch 2.13.0 elsewhere.

The historical dependency-audit job ran on `ubuntu-latest`. Its clean result applied to the Linux environment and did not demonstrate that the Intel-specific PyTorch 2.2.2 distribution had been audited.

### 3.2 Remediation history

| PR | Recorded change | Relevance |
|---|---|---|
| #354 | Platform-specific dependency separation and lockfile updates; retained PyTorch 2.2.2 on Intel while documenting the residual exposure | Compatibility/platform separation, not closure of the Intel security exposure |
| #406 | Added `environment-intel.yml` with Python 3.12 and PyTorch 2.15.0 via Conda-forge; added Intel environment validation | Implemented the dedicated Intel package path |
| #407 | Updated A02/Intel documentation and stabilized the relevant multiprocess test timeout | Documentation and test stability |
| #411 | Made the Intel pip-audit inventory explicit and asserted Torch presence and a clean vulnerability result | Finding-specific security retest and technical closure evidence |

### 3.3 Finding-specific retest — PR #411

**PR head:** `5e719959905dbc616e7356266858fb4d68f289e3`  
**Merge commit:** `10a7d4d2c52e70da2de42c2ff7c8028a4540e7ec`  
**Workflow run:** [46488992898](https://github.com/iFabbro/STMAA/actions/runs/46488992898)  
**Intel job:** [142096135097](https://github.com/iFabbro/STMAA/actions/runs/46488992898/job/142096135097)

The retained job log records:
- `pip-audit==2.10.1` executed in the Intel environment;
- the explicit inventory contained `torch==2.15.0`;
- output: `No known vulnerabilities found`;
- the assertion that Torch was present in the inventory passed;
- the assertion that no known vulnerabilities were reported passed;
- the Intel job completed with conclusion `success`;
- the Intel test suite reported 1,644 passed and 1 warning.

The Roadmap records the applicable PR #411 checks as successful. These existing results are reused; this documentation change does not rerun tests or scans.

### 3.4 Disposition

**`A02-DEP-01 — CLOSED (targeted technical retest PASS)`.**

The evidence meets the technical closure criteria recorded for the targeted Intel dependency-audit control. This disposition is limited to the remediated PyTorch 2.15.0 Intel environment and the audit control demonstrated by PR #411. It is not a general security certification and does not recreate the original auditor's exact rationale.

## 4. Independent advisory context — not original mapping

The A08 register records two official PyTorch advisories as independent corroborating context for the former PyTorch 2.2.2 version:

| Advisory | CVE | Affected/patched version information recorded in A08 |
|---|---|---|
| [GHSA-53q9-r3pm-6pq6](https://github.com/pytorch/pytorch/security/advisories/GHSA-53q9-r3pm-6pq6) | CVE-2025-32434 | Affected versions `<=2.5.1`; patched version 2.6.0 |
| [GHSA-63cw-57p8-fm3p](https://github.com/pytorch/pytorch/security/advisories/GHSA-63cw-57p8-fm3p) | CVE-2026-24747 | Affected versions `<=2.9.1`; patched versions `>=2.10.0` |

PyTorch 2.2.2 falls within the affected ranges recorded in A08. These references corroborate the security relevance of the former version. They are **not attributed to the missing original A02 report** and do not establish that these were the advisories originally cited by the auditor.

## 5. Separate historical Gitleaks alert

A08 records a scheduled Security Baseline run [45198477329](https://github.com/iFabbro/STMAA/actions/runs/45198477329) that failed at the Gitleaks step.

Recorded details:
- rule: `generic-api-key`;
- file: `src/execution/broker_executor.py`;
- line: 267;
- historical commit: `7f52b0da517f68afd468ca2ed5ed8454f5b2ea21`;
- the log and SARIF artifact recorded the detection event.

The source-line inspection described in A08 found keyword arguments passing `self.api_key` and `self.api_secret`, rather than a literal credential. The available evidence therefore confirms that Gitleaks generated an alert, but does not establish an actual secret disclosure. The alert remains unclassified; it must not be silently labelled a confirmed leak or a definitive false positive.

A later push Security Baseline run [45048291800](https://github.com/iFabbro/STMAA/actions/runs/45048291800) succeeded and reported no leaks in the single commit scanned. That result does not negate the earlier full-history alert.

This Gitleaks event is separate from `A02-DEP-01` and is not closed by the Intel PyTorch retest.

## 6. Consolidated status

| Area | Evidence-based disposition |
|---|---|
| Earlier Ubuntu dependency audit | Successful for its Linux environment; did not clear the Intel-specific dependency |
| Intel package remediation | Dedicated Conda environment with PyTorch 2.15.0 implemented |
| Intel dependency inventory | `torch==2.15.0` explicitly present in pip-audit inventory |
| Intel pip-audit result | `No known vulnerabilities found` |
| PR #411 Intel job | Completed successfully |
| `A02-DEP-01` | CLOSED — targeted technical retest PASS |
| Historical Gitleaks alert | Detection confirmed; actual secret disclosure not established; classification remains unresolved |
| Original A02 report/advisory mapping | Not recovered |

## 7. Overall audit conclusion

**A02 remains `CLOSED — PARTIAL`, score 6.5/10.**

The targeted technical closure of `A02-DEP-01` is supported by the remediation path and Intel-specific retest evidence in PR #411. The original A02 report and exact advisory mapping remain unavailable. This provenance gap prevents a complete reconstruction of the original audit record and must remain explicit.

The Gitleaks alert is a separate residual item whose actual-secret status is not established by the available evidence.

This reconstructed report does not:
- upgrade A02 to an overall PASS;
- certify STMAA or its complete software supply chain;
- claim that the original auditor cited the independent advisories listed above;
- claim that the historical Gitleaks alert was definitively a true leak or a false positive;
- replace or overwrite an original report if it is recovered later.

No new tests, scans, broker operations or runtime/configuration changes were performed for this reconstruction.

## 8. Source register

Repository documents:
1. `ROADMAP.md` — latest audit disposition and PR #411 technical closure record.
2. `docs/audit/A08_EVIDENCE_DOSSIER_REGISTER.md` — A02 traceability, advisory context, Gitleaks event and declared evidence gaps.
3. `docs/audit/A02_DEP_01_INTEL_RETEST.md` — targeted Intel retest scope, acceptance evidence and disposition.
4. `docs/STMAA_CHECKPOINT_2026-11-30.md` — historical checkpoint evidence; superseded where later Roadmap updates apply.

CI evidence referenced by the repository records:
- PR #411, run `46488992898`, Intel job `142096135097`.
- Historical Gitleaks run `45198477329`.
- Historical push Security Baseline run `45048291800`.

**Integrity note:** This report is a derived documentary artifact. Its claims are limited to the cited repository records and retained CI evidence. If the original A02 report is later recovered, it should be preserved and compared against this reconstruction rather than overwritten.
