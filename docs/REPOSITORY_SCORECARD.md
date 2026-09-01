# DPN Repository Certification Scorecard

**Repository:** DPN Aqua Labs Point of Sale System  
**Certification baseline:** DPN GitHub Governance v3  
**Reviewed:** 2026-09-01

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
| Branch/ruleset enforcement | MANUAL VERIFICATION REQUIRED |
| GitHub code scanning / CodeQL entitlement | MANUAL VERIFICATION REQUIRED |
| GitHub secret scanning / push protection | MANUAL VERIFICATION REQUIRED |

## Certification policy

A repository is release-ready only when required CI, security, runtime, supply-chain, and release-integrity checks pass. GitHub settings that cannot be controlled from repository files must be verified in repository settings before production release.

## Outstanding governance actions

1. Verify `main` is protected by a ruleset requiring pull requests and required status checks.
2. Verify force-push and branch deletion protections are enabled.
3. Enable GitHub secret scanning and push protection where the account plan supports them.
4. Enable CodeQL/default setup where supported and ensure findings are treated as release blockers according to severity.
5. Keep this scorecard updated when controls materially change.
