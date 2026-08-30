# DPN Aqua Labs v2.13.0.1

## Live Stock editor display-scaling fix

- Rebuilt the Live Stock intake/edit dialog as a resizable window.
- The livestock fields now live in a vertical scroll area.
- Save and Cancel are in a fixed footer and remain visible while the form scrolls.
- Added a sensible minimum dialog size and screen-aware initial sizing for Windows display scaling.
- Save Live Stock is the default action button.
- Added QA_V2130_1.py so the Windows builder rejects releases that remove the scrollable body or fixed action footer.
