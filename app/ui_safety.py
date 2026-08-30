"""Shared screen-safe Qt dialog/layout helpers.

This module is deliberately UI-only and has no database imports so it can be
used by startup dialogs, legacy compatibility pages, and modern overlays
without creating import cycles.
"""
from __future__ import annotations

import logging
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QDialog, QFrame, QFormLayout, QLabel, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

_LOG = logging.getLogger(__name__)


def available_geometry(parent=None):
    """Return the best available work-area geometry for *parent*."""
    try:
        screen = parent.screen() if parent is not None and hasattr(parent, "screen") else None
        if screen is None and QApplication.instance() is not None:
            screen = QApplication.instance().primaryScreen()
        return screen.availableGeometry() if screen is not None else None
    except Exception as exc:
        _LOG.debug("Could not resolve available screen geometry", exc_info=exc)
        return None


def fit_dialog_to_screen(
    dialog: QDialog,
    parent=None,
    preferred_width: int = 620,
    preferred_height: int = 680,
    *,
    margin: int = 30,
    minimum_width: int = 300,
    minimum_height: int = 240,
) -> QDialog:
    """Resize a dialog so it remains reachable on scaled/small displays.

    Unlike ``setFixedSize`` this keeps the dialog resizable and never sets a
    minimum dimension larger than the monitor's usable work area.
    """
    try:
        dialog.setSizeGripEnabled(True)
    except Exception as exc:
        _LOG.debug("Dialog does not expose a size grip", exc_info=exc)

    geom = available_geometry(parent or dialog.parentWidget())
    if geom is None:
        dialog.resize(max(280, int(preferred_width)), max(220, int(preferred_height)))
        return dialog

    max_w = max(260, int(geom.width()) - max(12, int(margin)))
    max_h = max(220, int(geom.height()) - max(12, int(margin)))
    min_w = min(max_w, max(260, int(minimum_width)))
    min_h = min(max_h, max(200, int(minimum_height)))
    target_w = min(max_w, max(min_w, int(preferred_width)))
    target_h = min(max_h, max(min_h, int(preferred_height)))

    # Reset any older fixed-size constraints before applying screen-aware ones.
    dialog.setMinimumSize(min_w, min_h)
    dialog.setMaximumSize(max_w, max_h)
    dialog.resize(target_w, target_h)
    return dialog


def scrollable_form_dialog(parent, title: str, preferred_width: int = 620, preferred_height: int = 680):
    """Create a modern dialog with scrollable form body and fixed footer area.

    Returns ``(dialog, root_layout, form_layout)``. Callers append Save/Cancel
    controls to ``root_layout`` after populating the form; those controls stay
    reachable while only the form body scrolls.
    """
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    if parent is not None and hasattr(parent, "styleSheet"):
        dialog.setStyleSheet(parent.styleSheet())
    root = QVBoxLayout(dialog)
    root.setContentsMargins(18, 16, 18, 16)
    root.setSpacing(12)

    heading = QLabel(title)
    heading.setWordWrap(True)
    heading.setStyleSheet("font-size:21px;font-weight:900")
    root.addWidget(heading)

    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    scroll.setObjectName("dialogScroll")

    body = QWidget()
    body.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    form = QFormLayout(body)
    form.setSpacing(10)
    form.setContentsMargins(2, 2, 8, 8)
    form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    form.setRowWrapPolicy(QFormLayout.WrapLongRows)
    scroll.setWidget(body)
    root.addWidget(scroll, 1)

    fit_dialog_to_screen(dialog, parent, max(int(preferred_width), 560), int(preferred_height))
    dialog._dpn_scroll_area = scroll
    dialog._dpn_form_body = body
    return dialog, root, form


def make_scroll_area(widget: QWidget, *, horizontal: bool = False) -> QScrollArea:
    """Wrap an arbitrary widget in a frameless, resize-aware scroll area."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded if horizontal else Qt.ScrollBarAlwaysOff)
    area.setWidget(widget)
    return area


def scroll_layout_above_footer(root_layout, footer: QWidget, *, horizontal: bool = False) -> QScrollArea:
    """Put all existing content above *footer* into a scrollable body.

    Useful for older dialogs that were built as one long ``QVBoxLayout``. The
    footer stays pinned/reachable while the pre-existing widgets/layouts move
    into a scroll area. This lets compatibility dialogs become screen-safe
    without rewriting their business logic.
    """
    root_layout.removeWidget(footer)
    body = QWidget()
    body_layout = QVBoxLayout(body)
    body_layout.setContentsMargins(0, 0, 4, 0)
    body_layout.setSpacing(max(6, root_layout.spacing()))
    while root_layout.count():
        item = root_layout.takeAt(0)
        if item.widget() is not None:
            widget = item.widget()
            widget.setParent(body)
            # QLayoutItem does not expose stretch() in PySide6. Calling it from
            # a clicked handler raises AttributeError before the dialog can open.
            body_layout.addWidget(widget)
            alignment = item.alignment()
            if alignment:
                body_layout.setAlignment(widget, alignment)
        elif item.layout() is not None:
            body_layout.addLayout(item.layout())
        elif item.spacerItem() is not None:
            body_layout.addItem(item.spacerItem())
    area = make_scroll_area(body, horizontal=horizontal)
    root_layout.addWidget(area, 1)
    root_layout.addWidget(footer, 0)
    return area
