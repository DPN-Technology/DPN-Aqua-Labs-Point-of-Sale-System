# DPN Aqua Labs v2.11.3 — Live Store Network Root-Cause Fix

- Fixed the legacy **Live Store Network** table that no longer had an active terminal-row renderer.
- Legacy and current network pages now consume the same authoritative Store Hub presence registry.
- Added a final routing layer so **Store Network** always opens Terminal Command Center.
- The built-in Hub now gets a permanent terminal ID before the Hub server starts.
- Existing local fallback remains active if the Hub is temporarily degraded.
