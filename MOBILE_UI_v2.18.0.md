# DPN Aqua Labs Mobile 1.3.0 UI

## Navigation
The fixed bottom rail contains Home, Scanner, Inventory, Register (when permitted), and More. More exposes every other permitted module in a scrollable sheet. This prevents modules from being clipped off-screen.

## Responsive behavior
All app pages reserve space for Android safe areas and the bottom rail. Toolbars collapse to one column on narrow devices; action grids and record rows reflow; modal sheets have independent scrolling; tables remain horizontally scrollable inside their own container.

## Branding
The official DPN Aqua Labs logo is used as the Android launcher icon and throughout pairing, login, header, Hub setup, connection error, and scanner views. The primary UI palette is black with purple/violet accents.

## Updating
Mobile 1.3.0 uses a new service-worker cache and immediate activation. After upgrading the Hub, reopening/reloading the app should fetch the new shell. If Android WebView itself has been left open across an upgrade, fully close and reopen DPN Aqua Labs Mobile once.
