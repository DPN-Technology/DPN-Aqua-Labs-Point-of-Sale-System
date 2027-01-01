"""DPN Aqua Labs v2.30 — compact Register and refined Overview.

This final UI overlay replaces the crowded v2.5 Register wrapper and the
older Overview layout while preserving the established transaction handlers,
data models, and refresh chain.
"""
from __future__ import annotations

import logging
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDoubleSpinBox, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy, QSplitter,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from .db import Alert, Customer, Product, Sale, Session
from .modern_ui import _money, _set_item
from .retail_hardware import payment_status, scanner_status

_LOG = logging.getLogger(__name__)


class _V30ResponsivePage(QWidget):
    def __init__(self, resize_callback=None):
        super().__init__()
        self._v30_resize_callback = resize_callback

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._v30_resize_callback:
            QTimer.singleShot(0, lambda: self._v30_resize_callback(self.width(), self.height()))


V30_STYLE = r"""
QFrame#v30Header { background:#11101A; border:1px solid #302641; border-radius:10px; }
QFrame#v30Surface { background:#101117; border:1px solid #292B36; border-radius:10px; }
QFrame#v30Inset { background:#0B0D13; border:1px solid #252834; border-radius:8px; }
QFrame#v30Total { background:#1A1228; border:1px solid #65469A; border-radius:9px; }
QFrame#v30Metric { background:#11131B; border:1px solid #2B2D3A; border-radius:10px; }
QLabel#v30PageTitle { color:#F5F3FF; font-size:19px; font-weight:900; }
QLabel#v30MetricValue { color:#F5F3FF; font-size:25px; font-weight:950; }
QLabel#v30MetricAccent { color:#D9C3FF; font-size:25px; font-weight:950; }
QLabel#v30TotalValue { color:#E4D2FF; font-size:31px; font-weight:950; }
QLabel#v30Muted { color:#A1A1AA; font-size:11px; }
QLabel#v30Eyebrow { color:#B99AFB; font-size:10px; font-weight:900; letter-spacing:1px; }
QLineEdit#v30Search { min-height:37px; max-height:37px; font-size:14px; padding:0 11px; border-radius:8px; }
QComboBox#v30Filter { min-height:32px; max-height:32px; padding:0 9px; }
QPushButton#v30Action { min-height:34px; max-height:34px; padding:0 12px; }
QPushButton#v30Pay { min-height:43px; max-height:43px; font-size:12px; font-weight:900; }
QPushButton#v30PayPrimary { min-height:43px; max-height:43px; font-size:12px; font-weight:950; background:#8B5CF6; color:white; border:0; border-radius:8px; }
QPushButton#v30PayPrimary:hover { background:#9D72FF; }
QTableWidget#v30Products, QTableWidget#v30Cart, QTableWidget#v30Activity, QTableWidget#v30Tasks {
    font-size:12px; border-radius:8px; padding:0;
}
QTableWidget#v30Products::item, QTableWidget#v30Cart::item { padding:4px 6px; }
QHeaderView::section { padding:6px 7px; }
"""


def _button(text, callback, primary=False, danger=False):
    button = QPushButton(text)
    button.setObjectName("v30PayPrimary" if primary else ("danger" if danger else "v30Action"))
    button.clicked.connect(callback)
    return button


def _table(table, object_name, row_height=31):
    table.setObjectName(object_name)
    table.setAlternatingRowColors(True)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(row_height)
    table.horizontalHeader().setStretchLastSection(True)
    table.setWordWrap(False)
    table.setShowGrid(False)
    table.setMinimumHeight(0)
    table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
    return table


def _panel(title, subtitle=""):
    frame = QFrame()
    frame.setObjectName("v30Surface")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(9, 8, 9, 9)
    layout.setSpacing(6)
    heading = QHBoxLayout()
    name = QLabel(title)
    name.setStyleSheet("font-size:13px;font-weight:900;color:#F4F0FF")
    heading.addWidget(name)
    heading.addStretch()
    if subtitle:
        hint = QLabel(subtitle)
        hint.setObjectName("v30Muted")
        heading.addWidget(hint)
    layout.addLayout(heading)
    return frame, layout


def pos_v30(self):
    """Build a compact, viewport-first POS workspace using existing handlers."""
    page = _V30ResponsivePage()
    root = QVBoxLayout(page)
    root.setContentsMargins(8, 7, 8, 8)
    root.setSpacing(7)

    header = QFrame()
    header.setObjectName("v30Header")
    hh = QHBoxLayout(header)
    hh.setContentsMargins(11, 6, 11, 6)
    hh.setSpacing(7)
    title_box = QVBoxLayout()
    title_box.setSpacing(0)
    title = QLabel("REGISTER")
    title.setObjectName("v30PageTitle")
    title_box.addWidget(title)
    sub = QLabel("Fast checkout · scan, search and sell")
    sub.setObjectName("v30Muted")
    title_box.addWidget(sub)
    hh.addLayout(title_box)
    hh.addSpacing(10)

    self.v19_drawer_badge = QLabel("DRAWER: CHECKING")
    self.v19_drawer_badge.setObjectName("v23Badge")
    hh.addWidget(self.v19_drawer_badge)
    self.held_badge = QLabel("0 HELD")
    self.held_badge.setObjectName("v23Badge")
    hh.addWidget(self.held_badge)
    hh.addStretch()
    operator = QLabel(f"{self.e.name} · {self.e.role}")
    operator.setObjectName("v30Muted")
    hh.addWidget(operator)
    for label, callback, danger in [
        ("Recall", self.recall_sale, False),
        ("Hold", self.hold_sale, False),
        ("Clear", self.clear_sale, True),
    ]:
        hh.addWidget(_button(label, callback, danger=danger))
    root.addWidget(header)

    workspace = QWidget()
    workspace_layout = QHBoxLayout(workspace)
    workspace_layout.setContentsMargins(0, 0, 0, 0)
    workspace_layout.setSpacing(5)

    # Catalog side: search and filters remain fixed while only results scroll.
    catalog, catalog_layout = _panel("PRODUCT CATALOG", "Double-click a row to add")
    search_row = QHBoxLayout()
    self.search = QLineEdit()
    self.search.setObjectName("v30Search")
    self.search.setPlaceholderText("Scan barcode or search product / SKU…")
    self.search.setClearButtonEnabled(True)
    self.search.returnPressed.connect(self.register_scan_or_search)
    self._v30_search_timer = QTimer(page)
    self._v30_search_timer.setSingleShot(True)
    self._v30_search_timer.setInterval(160)
    self._v30_search_timer.timeout.connect(self.refresh_v23_products)
    self.search.textChanged.connect(lambda *_: self._v30_search_timer.start())
    search_row.addWidget(self.search, 1)
    search_row.addWidget(_button("ADD ITEM", self.v23_add_selected, primary=True))
    catalog_layout.addLayout(search_row)

    filter_row = QHBoxLayout()
    self.pos_category = QComboBox()
    self.pos_category.setObjectName("v30Filter")
    self.pos_category.addItem("All Categories")
    self.pos_category.currentTextChanged.connect(self.refresh_v23_products)
    filter_row.addWidget(self.pos_category, 1)
    self.pos_stock = QComboBox()
    self.pos_stock.setObjectName("v30Filter")
    self.pos_stock.addItems(["All Inventory", "In Stock", "Low Stock", "Out of Stock", "Featured"])
    self.pos_stock.currentTextChanged.connect(self.refresh_v23_products)
    filter_row.addWidget(self.pos_stock, 1)
    self.v23_product_count = QLabel("0 products")
    self.v23_product_count.setObjectName("v30Muted")
    filter_row.addWidget(self.v23_product_count)
    catalog_layout.addLayout(filter_row)

    self.v23_product_table = _table(
        self.modern_table(["SKU", "Product", "Category", "Price", "On Hand", "Barcode"]),
        "v30Products",
        32,
    )
    self.v23_product_table.doubleClicked.connect(lambda *_: self.v23_add_selected())
    self.v23_product_table.setColumnHidden(5, True)
    for column, width in {0:78, 1:230, 2:118, 3:78, 4:72}.items():
        self.v23_product_table.setColumnWidth(column, width)
    self.pos_products = self.v23_product_table
    catalog_layout.addWidget(self.v23_product_table, 1)

    product_footer = QHBoxLayout()
    self.v2109_scan_feedback = QLabel("Scanner ready · F6 focuses search")
    self.v2109_scan_feedback.setObjectName("v30Muted")
    product_footer.addWidget(self.v2109_scan_feedback, 1)
    scanner_text, scanner_ok = scanner_status(self.config)
    self.v2109_scanner_status = QLabel(scanner_text)
    self.v2109_scanner_status.setObjectName("v23Good" if scanner_ok else "v23Warn")
    product_footer.addWidget(self.v2109_scanner_status)
    payment_text, payment_ok = payment_status(self.config)
    self.v2109_payment_status = QLabel(payment_text)
    self.v2109_payment_status.setObjectName("v23Good" if payment_ok else "v23Warn")
    product_footer.addWidget(self.v2109_payment_status)
    catalog_layout.addLayout(product_footer)
    workspace_layout.addWidget(catalog, 3)

    # Cart side: only the line-item region scrolls; totals and tender actions stay put.
    sale, sale_layout = _panel("CURRENT SALE", "Cart and payment")
    customer_row = QHBoxLayout()
    self.customer = QComboBox()
    self.customer.setMinimumHeight(32)
    self.customer.currentIndexChanged.connect(self.v23_customer_changed)
    customer_row.addWidget(self.customer, 1)
    self.v19_customer_summary = QLabel("Walk-in customer")
    self.v19_customer_summary.setObjectName("v30Muted")
    customer_row.addWidget(self.v19_customer_summary)
    customer_row.addWidget(_button("＋ Customer", self.add_customer))
    sale_layout.addLayout(customer_row)

    self.pc = _table(
        self.modern_table(["Item", "Qty", "Price", "Line Total"]),
        "v30Cart",
        32,
    )
    self.pc.setMinimumHeight(0)
    sale_layout.addWidget(self.pc, 1)
    for column, width in {0:190, 1:48, 2:72, 3:86}.items():
        self.pc.setColumnWidth(column, width)

    cart_actions = QHBoxLayout()
    cart_actions.addWidget(_button("− Qty", lambda: self.change_cart_qty(-1)))
    cart_actions.addWidget(_button("+ Qty", lambda: self.change_cart_qty(1)))
    cart_actions.addWidget(_button("Remove", self.remove_cart_item, danger=True))
    cart_actions.addStretch()
    self.cart_count = QLabel("0 items")
    self.cart_count.setObjectName("v23Badge")
    cart_actions.addWidget(self.cart_count)
    sale_layout.addLayout(cart_actions)

    totals = QFrame()
    totals.setObjectName("v30Total")
    tv = QVBoxLayout(totals)
    tv.setContentsMargins(10, 7, 10, 7)
    tv.setSpacing(3)
    discount_row = QHBoxLayout()
    discount_label = QLabel("Discount")
    discount_row.addWidget(discount_label)
    self.disc = QDoubleSpinBox()
    self.disc.setRange(0, 100)
    self.disc.setSuffix("%")
    self.disc.setMaximumWidth(82)
    self.disc.valueChanged.connect(self.render_v19)
    discount_row.addWidget(self.disc)
    discount_row.addStretch()
    tv.addLayout(discount_row)

    summary = QGridLayout()
    summary.setContentsMargins(0, 0, 0, 0)
    summary.setHorizontalSpacing(12)
    summary.setVerticalSpacing(1)
    for row, label_text, attr in [
        (0, "Subtotal", "pos_sub"),
        (1, "Discount", "pos_discount"),
        (2, "Tax", "pos_tax"),
    ]:
        summary.addWidget(QLabel(label_text), row, 0)
        label = QLabel("$0.00")
        label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        setattr(self, attr, label)
        summary.addWidget(label, row, 1)
    total_label = QLabel("TOTAL")
    total_label.setStyleSheet("font-weight:950;color:#E9D5FF")
    summary.addWidget(total_label, 3, 0)
    self.total = QLabel("$0.00")
    self.total.setObjectName("v30TotalValue")
    self.total.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    summary.addWidget(self.total, 3, 1)
    tv.addLayout(summary)
    sale_layout.addWidget(totals)

    payments = QGridLayout()
    payments.setSpacing(5)
    for index, (caption, method) in enumerate([
        ("CASH · F9", "Cash"),
        ("CARD · F10", "Card"),
        ("STORE CREDIT", "Store Credit"),
        ("GIFT / OTHER", None),
    ]):
        button = QPushButton(caption)
        button.setObjectName("v30PayPrimary" if index == 0 else "v30Pay")
        button.clicked.connect(lambda checked=False, m=method: self.checkout_v19(m))
        payments.addWidget(button, index // 2, index % 2)
    sale_layout.addLayout(payments)

    sale.setMinimumWidth(300)
    sale.setMaximumWidth(800)
    workspace_layout.addWidget(sale, 2)
    def resize_pos(width, height):
        compact_width = max(420, min(1500, int(width * 0.38)))
        sale.setMaximumWidth(compact_width)

    page._v30_resize_callback = resize_pos
    self._v30_resize_pos = lambda: resize_pos(page.width(), page.height())
    resize_pos(page.width(), page.height())
    root.addWidget(workspace, 1)

    self._v30_scan_shortcut = QShortcut(QKeySequence("F6"), page)
    self._v30_scan_shortcut.activated.connect(self.search.setFocus)
    self._v30_cash_shortcut = QShortcut(QKeySequence("F9"), page)
    self._v30_cash_shortcut.activated.connect(lambda: self.checkout_v19("Cash"))
    self._v30_card_shortcut = QShortcut(QKeySequence("F10"), page)
    self._v30_card_shortcut.activated.connect(lambda: self.checkout_v19("Card"))
    self.search.setFocus()
    return page


def dashboard_v30(self):
    """A cleaner Overview with live metrics and focused operational tables."""
    page = _V30ResponsivePage()
    root = QVBoxLayout(page)
    root.setContentsMargins(10, 8, 10, 9)
    root.setSpacing(9)

    hero = QFrame()
    hero.setObjectName("v30Header")
    hh = QHBoxLayout(hero)
    hh.setContentsMargins(15, 10, 15, 10)
    copy = QVBoxLayout()
    copy.setSpacing(1)
    title = QLabel("OVERVIEW")
    title.setObjectName("v30PageTitle")
    copy.addWidget(title)
    subtitle = QLabel("A clear view of sales, inventory and store operations.")
    subtitle.setObjectName("v30Muted")
    copy.addWidget(subtitle)
    hh.addLayout(copy, 1)
    self.v19_business_state = QLabel("STORE STATUS · CHECKING")
    self.v19_business_state.setObjectName("v23Badge")
    hh.addWidget(self.v19_business_state)
    self.v30_refresh_label = QLabel("UPDATED · CHECKING")
    self.v30_refresh_label.setObjectName("v30Muted")
    hh.addWidget(self.v30_refresh_label)
    refresh_button = _button("Refresh", lambda: refresh_v30(self))
    hh.addWidget(refresh_button)
    hh.addWidget(_button("New Sale", lambda: self.go("POS"), primary=True))
    hh.addWidget(_button("Receive Stock", lambda: self.go("Purchasing")))
    root.addWidget(hero)

    metrics = QGridLayout()
    metrics.setContentsMargins(0, 0, 0, 0)
    metrics.setHorizontalSpacing(8)
    metrics.setVerticalSpacing(8)
    v30_metric_cards = []
    specs = [
        ("TODAY'S REVENUE", "—", "Completed sales", "m1", True),
        ("AVERAGE TICKET", "—", "Completed sales average", "v30_avg_ticket", False),
        ("TRANSACTIONS", "—", "Completed today", "v19_avg_ticket", False),
        ("UNITS ON HAND", "—", "Across inventory", "m2", False),
        ("LOW STOCK", "—", "At or below reorder point", "m3", False),
        ("OPEN ALERTS", "—", "Needs attention", "m4", False),
    ]
    for index, (caption, initial, note, attr, accent) in enumerate(specs):
        card = QFrame()
        card.setObjectName("v30Metric")
        box = QVBoxLayout(card)
        box.setContentsMargins(13, 10, 13, 10)
        box.setSpacing(3)
        eyebrow = QLabel(caption)
        eyebrow.setObjectName("v30Eyebrow")
        box.addWidget(eyebrow)
        value = QLabel(initial)
        value.setObjectName("v30MetricAccent" if accent else "v30MetricValue")
        box.addWidget(value)
        detail = QLabel(note)
        detail.setObjectName("v30Muted")
        box.addWidget(detail)
        metrics.addWidget(card, 0, index)
        setattr(self, attr, value)
        v30_metric_cards.append(card)
    # Older refresh overlays still maintain this compatibility field.
    self.v19_open_orders = QLabel("0")
    self.v19_open_orders.hide()
    root.addLayout(metrics)

    def resize_overview(width, height):
        columns = 6 if width >= 1200 else (3 if width >= 760 else 2)
        for index, card in enumerate(v30_metric_cards):
            metrics.removeWidget(card)
            metrics.addWidget(card, index // columns, index % columns)

    page._v30_resize_callback = resize_overview
    self._v30_resize_overview = lambda: resize_overview(page.width(), page.height())
    resize_overview(page.width(), page.height())

    lower = QSplitter(Qt.Horizontal)
    lower.setChildrenCollapsible(False)
    activity, activity_layout = _panel("RECENT TRANSACTIONS", "Latest completed sales")
    self.recent_sales = _table(
        self.modern_table(["Sale", "Time", "Customer", "Payment", "Total"]),
        "v30Activity",
        34,
    )
    activity_layout.addWidget(self.recent_sales, 1)
    lower.addWidget(activity)

    attention, attention_layout = _panel("INVENTORY & ALERTS", "Items requiring attention")
    self.v19_tasks = _table(
        self.modern_table(["Priority", "Area", "Item / Alert", "Status"]),
        "v30Tasks",
        34,
    )
    attention_layout.addWidget(self.v19_tasks, 1)
    self.v19_tasks.doubleClicked.connect(_open_v30_task)
    lower.addWidget(attention)
    lower.setStretchFactor(0, 3)
    lower.setStretchFactor(1, 2)
    lower.setSizes([780, 520])
    root.addWidget(lower, 1)

    status = QFrame()
    status.setObjectName("v30Inset")
    status_row = QHBoxLayout(status)
    status_row.setContentsMargins(11, 6, 11, 6)
    self.health = QLabel("AQUARIUM FACILITY · STATUS UNAVAILABLE")
    self.health.setObjectName("v30Muted")
    status_row.addWidget(self.health)
    status_row.addStretch()
    status_row.addWidget(_button("Open Tank Control", lambda: self.go("Tank Control")))
    root.addWidget(status)
    return page


def _open_v30_task(self, *_):
    table = getattr(self, "v19_tasks", None)
    if table is None:
        return
    row = table.currentRow()
    if row < 0:
        return
    area_item = table.item(row, 1)
    area = area_item.text().strip().lower() if area_item else ""
    if area == "inventory":
        self.go("Inventory")
    elif area == "aquarium":
        self.go("Tank Control")


def refresh_v30(self):
    """Refresh dashboard values from the same live database used by the POS."""
    self._v30_old_refresh()
    if not hasattr(self, "recent_sales"):
        return
    try:
        now = datetime.now()
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        with Session() as session:
            today_sales = (
                session.query(Sale)
                .filter(Sale.created_at >= day_start, Sale.status == "COMPLETED")
                .order_by(Sale.created_at.desc())
                .all()
            )
            products = session.query(Product).all()
            alerts = session.query(Alert).filter_by(acknowledged=False).order_by(Alert.created_at.desc()).all()

            revenue = sum(float(sale.total or 0) for sale in today_sales)
            units = sum(int(product.quantity or 0) for product in products)
            low_stock = [p for p in products if int(p.quantity or 0) <= int(p.reorder_point or 0)]
            average_ticket = revenue / len(today_sales) if today_sales else 0
            self.m1.setText(_money(revenue))
            self.v30_avg_ticket.setText(_money(average_ticket))
            self.v19_avg_ticket.setText(str(len(today_sales)))
            self.m2.setText(f"{units:,}")
            self.m3.setText(str(len(low_stock)))
            self.m4.setText(str(len(alerts)))
            self.v19_business_state.setText("STORE STATUS · ATTENTION" if alerts else "STORE STATUS · CLEAR")

            self.recent_sales.setRowCount(min(len(today_sales), 30))
            for row, sale in enumerate(today_sales[:30]):
                customer = session.get(Customer, sale.customer_id) if sale.customer_id else None
                values = [
                    f"#{sale.id}",
                    sale.created_at.strftime("%I:%M %p") if sale.created_at else "—",
                    customer.name if customer else "Walk-in",
                    sale.payment_method or "—",
                    _money(sale.total),
                ]
                for col, value in enumerate(values):
                    _set_item(self.recent_sales, row, col, value, sale.id if col == 0 else None)

            task_rows = []
            for product in low_stock[:100]:
                priority = "OUT" if int(product.quantity or 0) <= 0 else "LOW"
                task_rows.append((priority, "Inventory", product.name, f"{product.quantity} / {product.reorder_point}"))
            for alert in alerts[:100]:
                task_rows.append((str(alert.severity or "ALERT").upper(), "Aquarium", alert.message, "UNACKNOWLEDGED"))
            task_rows.sort(key=lambda item: 0 if item[0] in {"CRITICAL", "OUT"} else (1 if item[0] in {"WARNING", "LOW"} else 2))
            self.v19_tasks.setRowCount(min(len(task_rows), 100))
            for row, values in enumerate(task_rows[:100]):
                for col, value in enumerate(values):
                    _set_item(self.v19_tasks, row, col, value)
            if not task_rows:
                self.v19_tasks.setRowCount(1)
                _set_item(self.v19_tasks, 0, 0, "CLEAR")
                _set_item(self.v19_tasks, 0, 1, "Operations")
                _set_item(self.v19_tasks, 0, 2, "No inventory or aquarium alerts")
                _set_item(self.v19_tasks, 0, 3, "All clear")
            self.health.setText(
                f"AQUARIUM FACILITY · {len(alerts)} OPEN ALERT(S)"
                if alerts else "AQUARIUM FACILITY · NO OPEN ALERTS"
            )
            if hasattr(self, "v30_refresh_label"):
                self.v30_refresh_label.setText(datetime.now().strftime("UPDATED · %I:%M:%S %p"))
    except Exception:
        _LOG.exception("Overview v2.30 refresh failed")


def page_v30(self, name):
    if name == "POS":
        page = pos_v30(self)
        try:
            from .modern_ui_v2170 import _upgrade_pos
            _upgrade_pos(self, page)
        except Exception:
            _LOG.exception("Could not apply existing customer and loyalty upgrade to v2.30 POS")
        return page
    if name == "Dashboard":
        return dashboard_v30(self)
    return self._v30_old_page(name)


def apply_modern_ui_v30(Main):
    module = __import__(Main.__module__, fromlist=["STYLE"])
    if V30_STYLE not in module.STYLE:
        module.STYLE += V30_STYLE
    Main._v30_old_page = Main.page
    Main._v30_old_refresh = Main.refresh
    Main.page = page_v30
    Main.refresh = refresh_v30

    _v30_old_go = getattr(Main, "go", None)

    def go_v30(self, name):
        if _v30_old_go:
            _v30_old_go(self, name)
        if name == "POS":
            pos_page = self.pages.get("POS")

            def enforce_pos_orientation():
                if not pos_page:
                    return
                splits = pos_page.findChildren(QSplitter)
                if not splits:
                    return
                workspace = splits[0]
                if pos_page.width() < 1000:
                    workspace.setMaximumWidth(pos_page.width())
                    left_width = max(320, int(pos_page.width() * 0.51))
                    right_width = max(300, pos_page.width() - left_width)
                    workspace.setOrientation(Qt.Horizontal)
                    workspace.setSizes([left_width, right_width])
                else:
                    workspace.setMaximumWidth(16777215)
                    workspace.setOrientation(Qt.Horizontal)
                    workspace.setSizes([int(pos_page.width() * 0.62), int(pos_page.width() * 0.38)])

            enforce_pos_orientation()
            for delay in (20, 100):
                QTimer.singleShot(delay, enforce_pos_orientation)
        callback = getattr(self, "_v30_resize_pos", None) if name == "POS" else getattr(self, "_v30_resize_overview", None)
        if callback:
            QTimer.singleShot(0, callback)

    Main.go = go_v30

    _v30_old_resize_event = getattr(Main, "resizeEvent", None)

    def resize_event_v30(self, event):
        if _v30_old_resize_event:
            _v30_old_resize_event(self, event)
        callback = getattr(self, "_v30_resize_pos", None) if getattr(self, "current_page", "") == "POS" else getattr(self, "_v30_resize_overview", None)
        if callback:
            QTimer.singleShot(0, callback)

    Main.resizeEvent = resize_event_v30
