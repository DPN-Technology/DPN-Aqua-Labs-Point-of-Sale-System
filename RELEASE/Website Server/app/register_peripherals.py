"""Register peripherals for DPN Aqua Labs.

Provides Windows receipt printing, ESC/POS cash-drawer kick pulses and a
customer-facing second-screen display. Hardware failures are intentionally
reported back to the register without invalidating an already-recorded sale.
"""
from __future__ import annotations

import ctypes
import html
import logging
import os
from pathlib import Path
from ctypes import wintypes

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap, QTextDocument
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo
from PySide6.QtWidgets import QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget

_LOG = logging.getLogger(__name__)


def available_printers() -> list[str]:
    try:
        return list(QPrinterInfo.availablePrinterNames())
    except Exception:
        return []


def _configured_printer(config: dict, section: str) -> str:
    cfg = config.get("retail_hardware", {}).get(section, {})
    name = str(cfg.get("printer_name") or "").strip()
    if name:
        return name
    try:
        info = QPrinterInfo.defaultPrinter()
        return info.printerName() if info and not info.isNull() else ""
    except Exception:
        return ""


def receipt_hardware_status(config: dict) -> tuple[str, bool]:
    cfg = config.get("retail_hardware", {}).get("receipt", {})
    if not bool(cfg.get("auto_print", False)):
        return "RECEIPT • PDF ONLY", True
    printer = _configured_printer(config, "receipt")
    if not printer:
        return "RECEIPT PRINTER • NOT FOUND", False
    return f"RECEIPT • {printer}", True


def drawer_hardware_status(config: dict) -> tuple[str, bool]:
    cfg = config.get("retail_hardware", {}).get("cash_drawer", {})
    mode = str(cfg.get("mode") or "disabled").lower()
    if mode == "disabled":
        return "CASH DRAWER • MANUAL", True
    if mode == "printer_escpos":
        printer = _configured_printer(config, "cash_drawer") or _configured_printer(config, "receipt")
        return (f"CASH DRAWER • {printer}" if printer else "CASH DRAWER • PRINTER NOT FOUND", bool(printer))
    return "CASH DRAWER • UNKNOWN MODE", False


def _send_raw_windows_printer(printer_name: str, payload: bytes, document_name: str = "DPN Aqua Labs Drawer Kick") -> None:
    if os.name != "nt":
        raise RuntimeError("Raw cash-drawer pulses are supported on Windows register builds.")
    printer_name = str(printer_name or "").strip()
    if not printer_name:
        raise RuntimeError("No Windows printer is configured for the cash drawer.")

    winspool = ctypes.WinDLL("winspool.drv")

    class DOC_INFO_1W(ctypes.Structure):
        _fields_ = [("pDocName", wintypes.LPWSTR), ("pOutputFile", wintypes.LPWSTR), ("pDatatype", wintypes.LPWSTR)]

    OpenPrinterW = winspool.OpenPrinterW
    OpenPrinterW.argtypes = [wintypes.LPWSTR, ctypes.POINTER(wintypes.HANDLE), ctypes.c_void_p]
    OpenPrinterW.restype = wintypes.BOOL
    ClosePrinter = winspool.ClosePrinter
    ClosePrinter.argtypes = [wintypes.HANDLE]
    StartDocPrinterW = winspool.StartDocPrinterW
    StartDocPrinterW.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(DOC_INFO_1W)]
    StartDocPrinterW.restype = wintypes.DWORD
    EndDocPrinter = winspool.EndDocPrinter
    StartPagePrinter = winspool.StartPagePrinter
    EndPagePrinter = winspool.EndPagePrinter
    WritePrinter = winspool.WritePrinter
    WritePrinter.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    WritePrinter.restype = wintypes.BOOL

    handle = wintypes.HANDLE()
    if not OpenPrinterW(printer_name, ctypes.byref(handle), None):
        raise ctypes.WinError()
    try:
        doc = DOC_INFO_1W(document_name, None, "RAW")
        job = StartDocPrinterW(handle, 1, ctypes.byref(doc))
        if not job:
            raise ctypes.WinError()
        try:
            if not StartPagePrinter(handle):
                raise ctypes.WinError()
            try:
                buf = ctypes.create_string_buffer(payload)
                written = wintypes.DWORD()
                if not WritePrinter(handle, buf, len(payload), ctypes.byref(written)):
                    raise ctypes.WinError()
                if written.value != len(payload):
                    raise RuntimeError(f"Printer accepted only {written.value} of {len(payload)} drawer-kick bytes.")
            finally:
                EndPagePrinter(handle)
        finally:
            EndDocPrinter(handle)
    finally:
        ClosePrinter(handle)


def kick_cash_drawer(config: dict) -> tuple[bool, str]:
    cfg = config.get("retail_hardware", {}).get("cash_drawer", {})
    mode = str(cfg.get("mode") or "disabled").lower()
    if mode == "disabled" or not bool(cfg.get("auto_open_on_cash", True)):
        return True, "Cash drawer is configured for manual operation."
    if mode != "printer_escpos":
        return False, f"Unsupported cash drawer mode: {mode}"
    printer = _configured_printer(config, "cash_drawer") or _configured_printer(config, "receipt")
    pin = int(cfg.get("kick_pin") or 0)
    on_ms = max(20, min(255 * 2, int(cfg.get("pulse_on_ms") or 100)))
    off_ms = max(20, min(255 * 2, int(cfg.get("pulse_off_ms") or 250)))
    # ESC p m t1 t2, t units are 2 ms on common Epson-compatible printers.
    payload = bytes([0x1B, 0x70, 0x01 if pin else 0x00, min(255, on_ms // 2), min(255, off_ms // 2)])
    try:
        _send_raw_windows_printer(printer, payload)
        return True, f"Drawer pulse sent through {printer}."
    except Exception as exc:
        _LOG.exception("Cash drawer kick failed")
        return False, str(exc)


def print_receipt_html(config: dict, html_text: str) -> tuple[bool, str]:
    cfg = config.get("retail_hardware", {}).get("receipt", {})
    if not bool(cfg.get("auto_print", False)):
        return True, "Automatic receipt printing is disabled."
    printer_name = _configured_printer(config, "receipt")
    if not printer_name:
        return False, "No Windows receipt printer is configured."
    try:
        printer = QPrinter(QPrinter.HighResolution)
        printer.setPrinterName(printer_name)
        printer.setDocName("DPN Aqua Labs Receipt")
        doc = QTextDocument()
        doc.setHtml(html_text)
        printer_fn = getattr(doc, 'print_', None) or getattr(doc, 'print', None)
        if printer_fn is None:
            return False, 'Qt receipt renderer does not expose a print function.'
        printer_fn(printer)
        return True, f"Receipt sent to {printer_name}."
    except Exception as exc:
        _LOG.exception("Receipt printing failed")
        return False, str(exc)


def receipt_html(sale, employee_name: str, customer_name: str, items: list[dict], loyalty_line: str, config: dict) -> str:
    logo = Path(__file__).resolve().parents[1] / "assets" / "dpn_aqua_labs_logo.png"
    logo_uri = logo.as_uri() if logo.exists() else ""
    facility = html.escape(str(config.get("facility_name") or "DPN Aqua Labs"))
    rows = "".join(
        f"<tr><td>{int(x['quantity'])} × {html.escape(str(x['name']))}</td><td style='text-align:right'>${float(x['line_total']):,.2f}</td></tr>"
        for x in items
    )
    customer = html.escape(customer_name or "Walk-In Customer")
    loyalty = f"<div>{html.escape(loyalty_line)}</div>" if loyalty_line else ""
    image = f"<img src='{logo_uri}' style='max-width:150px;max-height:60px'>" if logo_uri else ""
    return f"""
    <html><body style='font-family:Segoe UI,Arial,sans-serif;font-size:10pt;margin:3mm'>
      <div style='text-align:center'>{image}<div style='font-size:15pt;font-weight:700'>{facility}</div></div>
      <hr>
      <div>Receipt #{sale.id}</div><div>{sale.created_at:%Y-%m-%d %H:%M:%S}</div>
      <div>Cashier: {html.escape(employee_name or 'System')}</div><div>Customer: {customer}</div>
      <hr><table width='100%' cellspacing='2'>{rows}</table><hr>
      <table width='100%'><tr><td>Subtotal</td><td style='text-align:right'>${sale.subtotal:,.2f}</td></tr>
      {f"<tr><td>Sale Discount</td><td style='text-align:right'>-${max(0.0,float(sale.discount or 0)-float(getattr(sale,'loyalty_discount',0) or 0)):,.2f}</td></tr>" if max(0.0,float(sale.discount or 0)-float(getattr(sale,'loyalty_discount',0) or 0)) > .004 else ''}
      {f"<tr><td>Loyalty Reward</td><td style='text-align:right'>-${float(getattr(sale,'loyalty_discount',0) or 0):,.2f}</td></tr>" if float(getattr(sale,'loyalty_discount',0) or 0) > .004 else ''}
      <tr><td>Tax</td><td style='text-align:right'>${sale.tax:,.2f}</td></tr>
      <tr><td style='font-weight:700;font-size:13pt'>TOTAL</td><td style='text-align:right;font-weight:700;font-size:13pt'>${sale.total:,.2f}</td></tr></table>
      <div>Payment: {html.escape(str(sale.payment_method))}</div>
      {f'<div>Tendered: ${sale.tendered:,.2f}</div><div>Change: ${sale.change_due:,.2f}</div>' if sale.payment_method == 'Cash' else ''}
      {loyalty}<hr><div style='text-align:center'>Thank you for shopping DPN Aqua Labs</div>
    </body></html>"""


class CustomerDisplayWindow(QWidget):
    """Second-monitor cart display owned by the register window."""
    def __init__(self, parent=None):
        super().__init__(None)
        self.setWindowTitle("DPN Aqua Labs — Customer Display")
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self.setStyleSheet("QWidget{background:#07070B;color:#F5F3FF;font-family:'Segoe UI'} QFrame{background:#101016;border:1px solid #292934;border-radius:16px} QTableWidget{background:#0C0C12;color:white;border:0;font-size:16px} QHeaderView::section{background:#171722;color:#C4B5FD;padding:10px;border:0;font-weight:700} QLabel#big{font-size:42px;font-weight:900;color:#C4A7FF} QLabel#brand{font-size:28px;font-weight:900} QLabel#muted{color:#A1A1AA;font-size:15px}")
        root = QVBoxLayout(self); root.setContentsMargins(28, 24, 28, 24); root.setSpacing(18)
        header = QHBoxLayout()
        logo = QLabel(); logo_path = Path(__file__).resolve().parents[1]/"assets"/"dpn_aqua_labs_logo.png"
        if logo_path.exists():
            pm = QPixmap(str(logo_path)).scaled(120, 70, Qt.KeepAspectRatio, Qt.SmoothTransformation); logo.setPixmap(pm)
        header.addWidget(logo)
        brand = QLabel("DPN AQUA LABS"); brand.setObjectName("brand"); header.addWidget(brand); header.addStretch()
        self.customer = QLabel("WALK-IN CUSTOMER"); self.customer.setObjectName("muted"); header.addWidget(self.customer)
        root.addLayout(header)
        self.message = QLabel("Welcome to DPN Aqua Labs"); self.message.setObjectName("muted"); root.addWidget(self.message)
        self.table = QTableWidget(0, 4); self.table.setHorizontalHeaderLabels(["Item","Qty","Price","Total"]); self.table.horizontalHeader().setStretchLastSection(True); self.table.setEditTriggers(QTableWidget.NoEditTriggers); self.table.verticalHeader().setVisible(False); root.addWidget(self.table,1)
        totals = QFrame(); grid = QGridLayout(totals)
        self.sub = QLabel("$0.00"); self.discount = QLabel("$0.00"); self.tax = QLabel("$0.00"); self.total = QLabel("$0.00"); self.total.setObjectName("big")
        for row,(label,widget) in enumerate([("Subtotal",self.sub),("Discount",self.discount),("Tax",self.tax),("TOTAL",self.total)]):
            grid.addWidget(QLabel(label),row,0); grid.addWidget(widget,row,1,Qt.AlignRight)
        root.addWidget(totals)
        self.loyalty = QLabel("Loyalty available when a customer is selected"); self.loyalty.setObjectName("muted"); root.addWidget(self.loyalty)
        self._reset_timer = QTimer(self); self._reset_timer.setSingleShot(True); self._reset_timer.timeout.connect(self.reset_idle)

    def reset_idle(self):
        self.message.setText("Welcome to DPN Aqua Labs")
        self.customer.setText("WALK-IN CUSTOMER")
        self.loyalty.setText("Ask about DPN Aqua Labs loyalty rewards")
        self.table.setRowCount(0)
        for w in [self.sub,self.discount,self.tax,self.total]: w.setText("$0.00")

    def update_sale(self, cart: dict, subtotal: float, discount: float, tax: float, total: float, customer: str, loyalty: str = ""):
        self._reset_timer.stop(); self.message.setText("Your current purchase"); self.customer.setText((customer or "Walk-In Customer").upper()); self.loyalty.setText(loyalty or "Walk-In transaction")
        rows = list(cart.values()); self.table.setRowCount(len(rows))
        for r,item in enumerate(rows):
            p=item.get("p"); qty=int(item.get("qty") or 0); price=float(getattr(p,"price",0) or 0); values=[getattr(p,"name","Item"),qty,f"${price:,.2f}",f"${price*qty:,.2f}"]
            for c,val in enumerate(values): self.table.setItem(r,c,QTableWidgetItem(str(val)))
        self.sub.setText(f"${subtotal:,.2f}"); self.discount.setText(f"-${discount:,.2f}"); self.tax.setText(f"${tax:,.2f}"); self.total.setText(f"${total:,.2f}")

    def sale_complete(self, total: float, change: float = 0.0):
        self.message.setText("Thank you for shopping DPN Aqua Labs")
        self.total.setText(f"${total:,.2f}")
        if change > 0: self.loyalty.setText(f"Change due: ${change:,.2f}")
        self._reset_timer.start(8000)


def ensure_customer_display(owner) -> CustomerDisplayWindow | None:
    cfg = owner.config.get("retail_hardware", {}).get("customer_display", {})
    enabled = bool(cfg.get("enabled", False))
    win = getattr(owner, "_v2150_customer_display", None)
    if not enabled:
        if win:
            win.hide()
        return None
    if win is None:
        win = CustomerDisplayWindow(owner); owner._v2150_customer_display = win
    app = QApplication.instance(); screens = app.screens() if app else []
    idx = int(cfg.get("screen_index") or 1)
    if screens:
        idx = max(0, min(idx, len(screens)-1)); win.setGeometry(screens[idx].geometry())
    win.showFullScreen(); win.raise_(); return win
