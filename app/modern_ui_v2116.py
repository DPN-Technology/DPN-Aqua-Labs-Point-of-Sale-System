"""v2.11.6 — force the cached Store Network page to the advanced admin console.

Older overlays create Store Network during Main.build() and cache that QWidget in
self.pages. Changing Main.page later cannot replace an already-created page. This
final repair layer validates the cached page after startup and replaces it if it
is not the v2.11.x Terminal Command Center.
"""
from __future__ import annotations
from .versioning import window_title
import logging
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QScrollArea
from .modern_ui_v2108 import network_center_v2108, v2108_refresh_command_center

_LOG = logging.getLogger(__name__)


def _wrap_page(self, widget):
    scroll=QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    scroll.setWidget(widget)
    return scroll


def force_terminal_admin_page_v2116(self):
    """Replace any legacy cached Store Network QWidget with the current console."""
    try:
        current=getattr(self, 'pages', {}).get('Store Network')
        # network_center_v2108 assigns v2108_terminals while constructing.  If
        # it already exists and the cached page is valid, leave it alone.
        if current is not None and hasattr(self, 'v2108_terminals'):
            return False

        new_page=_wrap_page(self, network_center_v2108(self))
        stack=getattr(self, 'stack', None)
        if stack is None:
            return False

        old_page=getattr(self, 'pages', {}).get('Store Network')
        if old_page is not None:
            try:
                stack.removeWidget(old_page)
                old_page.setParent(None)
                old_page.deleteLater()
            except Exception as exc:
                _LOG.debug('Could not remove legacy Store Network page cleanly', exc_info=exc)

        self.pages['Store Network']=new_page
        stack.addWidget(new_page)
        # Disable the obsolete v2.7 table refresh path.  The old widget may have
        # been deleted and retaining its QTableWidget reference can cause stale
        # refreshes to target an invalid Qt object.
        self.v26_nodes=None
        try:
            btn=self.nav_buttons.get('Store Network')
            if btn:
                btn.setText('Terminal Command Center')
                btn.setToolTip('Advanced terminal editing, remote control, lifecycle and diagnostics')
        except Exception:
            pass
        return True
    except Exception as exc:
        _LOG.error('v2.11.6 Store Network page replacement failed: %s', exc, exc_info=exc)
        return False


def page_v2116(self, name):
    if name == 'Store Network':
        # This path is used when callers explicitly ask for a new page object.
        return network_center_v2108(self)
    return self._v2116_old_page(name)


def refresh_v2116(self, *a, **kw):
    result=self._v2116_old_refresh(*a, **kw)
    if getattr(self, 'current_page', '') == 'Store Network' and hasattr(self, 'v2108_terminals'):
        v2108_refresh_command_center(self)
    return result


def apply_modern_ui_v2116(Main):
    Main._v2116_old_page=Main.page
    Main.page=page_v2116
    Main._v2116_old_refresh=Main.refresh
    Main.refresh=refresh_v2116
    Main.force_terminal_admin_page_v2116=force_terminal_admin_page_v2116
    old_init=Main.__init__
    def init(self, *a, **kw):
        old_init(self, *a, **kw)
        try:
            who=str(getattr(getattr(self, 'e', None), 'name', '') or '')
            self.setWindowTitle(window_title(who))
        except Exception:
            pass
        replaced=force_terminal_admin_page_v2116(self)
        # Ensure controls are populated immediately after replacement.
        QTimer.singleShot(0, lambda: v2108_refresh_command_center(self) if hasattr(self, 'v2108_terminals') else None)
    Main.__init__=init
