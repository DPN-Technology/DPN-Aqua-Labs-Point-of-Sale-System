# DPN Aqua Labs POS v2.21.7

Cash Office live-install recovery release.

- Recognizes CEO, COO, CFO, CTO, CIO, CSO, CSOO, CMO, CDO, CLO, Chief Officer titles, Owner, Executive and Administrator as Cash Office management authority.
- Close & Reconcile recovers an OPEN drawer owned by the signed-in employee even when the drawer is still linked to an obsolete terminal/node identity after reinstall or re-pairing.
- A single unambiguous OPEN drawer can always be reconciled; managers can select another OPEN drawer when multiple terminals are active.
- Add/Remove Safe Cash no longer silently aborts when Reference is blank; an audited automatic reference is generated.
- Runtime, installer, presence and Terminal Command Center version fallbacks synchronized to 2.21.7.
- Added QA_V2216_CASH_LIVE_INSTALL_RECOVERY.py to the verified Windows build chain.
