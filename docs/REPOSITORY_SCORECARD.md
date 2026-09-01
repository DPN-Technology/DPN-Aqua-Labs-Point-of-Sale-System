# DPN Repository Certification Scorecard

**Repository:** DPN Aqua Labs Point of Sale System  
**Certification baseline:** DPN GitHub Governance v4  
**Reviewed:** 2026-09-01  
**Baseline commit:** `5d7893fe03a15a19ef5e23b9bdee0216abd17e8f`  
**Certification:** CONDITIONAL — repository controls healthy; GitHub settings enforcement remains externally blocked.

## Engineering controls

| Control | Status |
| --- | --- |
| DPN repository governance standard | PASS |
| Continuous integration | PASS |
| Runtime assurance | PASS |
| Security gate | PASS |
| Supply-chain workflow | PASS |
| Dependency automation / Dependabot | PASS |
| Release automation | PASS |
| Least-privilege workflow baseline | PASS |
| Immutable SHA-pinned core Actions | PASS |
| Secret/runtime-data rejection in CI | PASS |
| Branch protection read/enforcement | BLOCKED BY INTEGRATION |
| Repository rulesets | BLOCKED / PLAN REQUIRES GITHUB PRO OR PUBLIC REPO |
| GitHub code scanning / CodeQL entitlement | MANUAL VERIFICATION REQUIRED |
| GitHub secret scanning / push protection | MANUAL VERIFICATION REQUIRED |

## Governance v4 certification

Latest audited security/CI activity on the v3 scorecard baseline completed successfully. No repository-file Critical finding was confirmed during the v4 pass. Existing CI, runtime-assurance, security, release, repository-health, and supply-chain controls remain the release-readiness foundation.

## Release policy

A release is considered DPN-certified only when required CI, security, runtime, supply-chain, packaging, and release-integrity checks pass. GitHub settings that cannot be controlled or read through the installed integration must be independently verified before production release.

## Outstanding governance actions

1. Upgrade the private-repository GitHub plan where rulesets are required, or enforce equivalent branch protection available to the account.
2. Protect `main` with pull-request review and required status checks.
3. Block force pushes and branch deletion except through a documented emergency bypass.
4. Verify GitHub secret scanning and push protection where supported.
5. Verify CodeQL/default code scanning entitlement and enable it only where supported by the repository languages and plan.
6. Re-certify after settings-level enforcement becomes readable to the DPN governance integration.
