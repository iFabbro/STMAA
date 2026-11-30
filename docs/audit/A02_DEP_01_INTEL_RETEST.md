# A02-DEP-01 — Intel macOS dependency security retest

**Status:** CLOSED — targeted technical retest PASS  
**Disposition date:** 30 November 2026

## Scope

Target the Conda-managed macOS Intel environment defined by `environment-intel.yml`, including PyTorch, rather than relying solely on the Linux `uv` audit path. CI installs pinned `pip-audit==2.10.1` in the Intel environment and audits the active installed distributions.

## Remediation path

- Previous observed package: PyTorch 2.2.2 (reported by the recovered audit context; original A02 report and exact advisory mapping remain unavailable).
- `environment-intel.yml` installs PyTorch 2.15.0 via Conda-forge; PR #406 introduced this environment and PR #407 documented/stabilized the Intel path.
- PR [#411](https://github.com/iFabbro/STMAA/pull/411) makes the Intel dependency-audit inventory explicit and asserts that Torch is present in the audited inventory and that pip-audit reports no known vulnerabilities.
- PR #411 head: `5e719959905dbc616e7356266858fb4d68f289e3`.
- Merge commit on `main`: `10a7d4d2c52e70da2de42c2ff7c8028a4540e7ec`.

## Verified retest evidence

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

## Acceptance criteria and result

| Criterion | Result |
|---|---|
| Intel macOS CI dependency audit completes successfully | PASS |
| Installed PyTorch distribution is explicitly present in the audited inventory | PASS — `torch==2.15.0` |
| pip-audit reports no known vulnerabilities | PASS |
| Applicable PR checks pass | PASS — all required workflows/jobs on PR #411 succeeded |

## Residual limitation

The original A02 report and exact advisory mapping were not recovered. This record does not attribute the original finding to a specific upstream advisory and does not claim broader security certification. The overall A02 audit remains `CLOSED — PARTIAL` (6.5/10); only finding `A02-DEP-01` is closed on the targeted evidence above.

