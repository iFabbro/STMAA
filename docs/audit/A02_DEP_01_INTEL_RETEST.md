# A02-DEP-01 — Intel macOS dependency security retest

**Status:** Retest automation added; result pending PR CI execution. Finding is not closed by this document alone.

## Scope

Target the Conda-managed macOS Intel environment defined by `environment-intel.yml`, including PyTorch, rather than relying solely on the Linux `uv` audit path. CI installs pinned `pip-audit==2.10.1` in the Intel environment and executes `pip-audit --local` on that environment.

## Remediation and retest evidence

- Previous observed package: PyTorch 2.2.2 (reported by the recovered audit context; original A02 report and exact advisory mapping remain unavailable).
- Remediation path: `environment-intel.yml` installs PyTorch 2.15.0 via Conda-forge; PR #406 introduced this environment and PR #407 documented/stabilized the Intel path.
- The new CI control audits installed distributions in the active Intel environment. It is intended to include Conda-installed PyTorch metadata; successful execution and coverage of that distribution must be confirmed from CI output before acceptance.
- Independent official advisory references corroborating risk in older versions (not attributed as the missing original auditor's exact mapping): GHSA-53q9-r3pm-6pq6 / CVE-2025-32434 (patched upstream in 2.6.0) and GHSA-63cw-57p8-fm3p / CVE-2026-24747 (patched upstream in 2.10.0). These references do not establish the original finding's specific rationale.

## Acceptance evidence required

1. Intel macOS CI job completes the dependency audit successfully.
2. Output demonstrates the installed PyTorch distribution is included in the audited environment (or a documented audit limitation is surfaced and addressed before acceptance).
3. Applicable PR checks pass.
4. Review the CI result and then update the A08 register and roadmap with the observed retest evidence and disposition.

Until these conditions are evidenced, A02-DEP-01 remains open. This is a targeted dependency retest, not a broader security certification.
