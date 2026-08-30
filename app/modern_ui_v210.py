"""Active-page refresh controller.

The historical UI is composed from several compatible feature overlays. All
pages are constructed up-front, so an unrestricted legacy refresh can see and
reload widgets for the entire application. v2.10.9 applies the proven
active-page scoping strategy to every workstation, not only remote Store Hub
clients, and coalesces coincident refresh requests. Hidden pages refresh when
the operator navigates to them.
"""
from __future__ import annotations
import logging
from contextlib import contextmanager
from PySide6.QtWidgets import QWidget



_LOG = logging.getLogger(__name__)
def _is_remote_client(self) -> bool:
    try:
        return str(self.config.get('network', {}).get('mode', '')).lower() == 'embedded_client'
    except Exception:
        return False


@contextmanager
def _active_page_scope(self):
    """Hide widgets belonging to non-current pages during legacy refresh.

    The old refresh stack is heavily guarded with hasattr(self, '<widget>').
    Temporarily removing only QWidget attributes that are not descendants of
    the current page makes those guards work as an efficient lazy-refresh
    mechanism without rewriting years of stable POS business logic.
    """
    page_name = getattr(self, 'current_page', None)
    pages = getattr(self, 'pages', {}) or {}
    current = pages.get(page_name)
    if current is None:
        yield
        return

    # Structural widgets are used by shell/navigation code and should stay.
    keep_names = {
        'stack', 'centralWidget', 'v26_sync_badge', 'v20_alert_btn', 'v20_system',
        'v21_alert_btn', 'v21_system', 'global_search', 'clock'
    }
    hidden = {}
    try:
        for name, value in list(getattr(self, '__dict__', {}).items()):
            if name in keep_names or not isinstance(value, QWidget):
                continue
            try:
                on_current = (value is current) or current.isAncestorOf(value)
            except Exception:
                on_current = False
            if not on_current:
                hidden[name] = value
                try:
                    delattr(self, name)
                except Exception:
                    hidden.pop(name, None)
        yield
    finally:
        for name, value in hidden.items():
            try:
                setattr(self, name, value)
            except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)


def refresh_v210(self, *args, **kwargs):
    # Every workstation uses active-page lazy refresh. The old local/Hub path
    # refreshed nearly every pre-built page and performed unnecessary queries.
    if getattr(self, '_v210_refresh_busy', False):
        self._v210_refresh_pending = True
        return
    self._v210_refresh_busy = True
    try:
        with _active_page_scope(self):
            return self._v210_old_refresh(*args, **kwargs)
    finally:
        self._v210_refresh_busy = False
        # One coalesced follow-up is enough; never build an unbounded refresh queue.
        pending = bool(getattr(self, '_v210_refresh_pending', False))
        self._v210_refresh_pending = False
        if pending:
            try:
                from PySide6.QtCore import QTimer
                QTimer.singleShot(100, lambda: self.refresh())
            except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)


def apply_modern_ui_v210(Main):
    Main._v210_old_refresh = Main.refresh
    Main.refresh = refresh_v210
    old_init = Main.__init__

    def init(self, *a, **kw):
        old_init(self, *a, **kw)
        self._v210_refresh_busy = False
        self._v210_refresh_pending = False
        if _is_remote_client(self):
            # v2.6 used 1.2-2.0 second polling. On a remote GUI thread that can
            # repeatedly interrupt user input. Five seconds still gives quick
            # cross-terminal awareness while removing refresh pressure.
            try:
                if hasattr(self, 'v26_sync_timer'):
                    configured = int(self.config.get('network', {}).get('sync_interval_ms', 5000) or 5000)
                    self.v26_sync_timer.setInterval(max(5000, configured))
            except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)
            try:
                if hasattr(self, 'v26_sync_badge'):
                    self.v26_sync_badge.setText('REMOTE FAST MODE')
                    self.v26_sync_badge.setToolTip('Connected to DPN Store Hub • active-page refresh optimization enabled')
            except Exception as exc: _LOG.debug("Optional operation failed", exc_info=exc)

    Main.__init__ = init
