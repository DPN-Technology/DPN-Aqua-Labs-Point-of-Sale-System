"""Read-only register hardware diagnostics composed from existing boundaries."""
from __future__ import annotations

from datetime import datetime
from urllib.parse import urlparse

from .retail_hardware import normalize_barcode, payment_mode, scanner_status
from .register_peripherals import available_printers


def _checked_at() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _safe_bridge_detail(config: dict) -> str:
    payment = config.get("retail_hardware", {}).get("payment", {})
    raw_url = str(payment.get("bridge_url") or "").strip()
    if not raw_url:
        return "No payment bridge URL is configured."
    try:
        parsed = urlparse(raw_url)
        host = parsed.hostname or "configured host"
        port = f":{parsed.port}" if parsed.port else ""
        return f"Configured bridge: {parsed.scheme or 'unknown'}://{host}{port}"
    except Exception:
        return "Payment bridge URL is configured, but its address could not be summarized safely."


def hardware_diagnostics(config: dict, printer_names: list[str] | None = None) -> dict:
    """Return UI-safe device status. This function never tests or mutates devices."""
    config = config if isinstance(config, dict) else {}
    checked_at = _checked_at()
    printers = sorted(set(str(name).strip() for name in (printer_names if printer_names is not None else available_printers()) if str(name).strip()))

    scanner_summary, scanner_ready = scanner_status(config)
    scanner_cfg = config.get("retail_hardware", {}).get("scanner", {})
    scanner_mode = str(scanner_cfg.get("mode") or "keyboard_wedge").lower()
    scanner_status_value = "READY" if scanner_ready and scanner_mode == "keyboard_wedge" else "NOT_CONFIGURED"

    receipt_cfg = config.get("retail_hardware", {}).get("receipt", {})
    if not bool(receipt_cfg.get("auto_print", False)):
        receipt_status = "MANUAL"
        receipt_summary = "PDF-only or manual receipts"
        receipt_detail = "Automatic printing is disabled."
        receipt_action = "Enable a receipt printer only if this workstation should print automatically."
        receipt_ready = True
    else:
        receipt_printer = str(receipt_cfg.get("printer_name") or "").strip()
        if not receipt_printer:
            receipt_status = "NOT_FOUND"
            receipt_summary = "Receipt printer is not configured"
            receipt_detail = "Automatic receipt printing is enabled."
            receipt_action = "Select an installed Windows receipt printer."
            receipt_ready = False
        elif receipt_printer not in printers:
            receipt_status = "NOT_FOUND"
            receipt_summary = f"Receipt printer not found: {receipt_printer}"
            receipt_detail = "The configured printer name is absent from the local printer list."
            receipt_action = "Verify the printer name or install/reconnect the printer."
            receipt_ready = False
        else:
            receipt_status = "READY"
            receipt_summary = f"Receipt printer available: {receipt_printer}"
            receipt_detail = "The printer is present in the local operating-system printer list."
            receipt_action = "Use the explicit test-print action when a paper test is required."
            receipt_ready = True

    drawer_cfg = config.get("retail_hardware", {}).get("cash_drawer", {})
    drawer_mode = str(drawer_cfg.get("mode") or "disabled").lower()
    if drawer_mode == "disabled":
        drawer_status = "MANUAL"
        drawer_summary = "Cash drawer is manually operated"
        drawer_detail = "Automatic drawer opening is disabled."
        drawer_action = "No action required unless automatic drawer operation is desired."
        drawer_ready = True
    elif drawer_mode == "printer_escpos":
        drawer_printer = str(drawer_cfg.get("printer_name") or receipt_cfg.get("printer_name") or "").strip()
        if drawer_printer and drawer_printer in printers:
            drawer_status = "READY"
            drawer_summary = f"ESC/POS drawer printer available: {drawer_printer}"
            drawer_detail = "The configured printer is present locally."
            drawer_action = "Use the explicit drawer-test action; refresh does not pulse the drawer."
            drawer_ready = True
        else:
            drawer_status = "NOT_FOUND"
            drawer_summary = "Configured drawer printer was not found"
            drawer_detail = "The ESC/POS drawer path needs an installed Windows printer."
            drawer_action = "Select an installed printer or switch to manual drawer operation."
            drawer_ready = False
    else:
        drawer_status = "DEGRADED"
        drawer_summary = f"Unsupported drawer mode: {drawer_mode}"
        drawer_detail = "The configured mode is not supported by v1 diagnostics."
        drawer_action = "Choose manual or printer ESC/POS drawer operation."
        drawer_ready = False

    payment = config.get("retail_hardware", {}).get("payment", {})
    mode = payment_mode(config)
    if mode == "disabled":
        payment_status_value = "NOT_CONFIGURED"
        payment_summary = "Payment terminal is disabled"
        payment_detail = "Card checkout is unavailable until a payment mode is configured."
        payment_action = "Configure standalone or bridge mode only when the register should accept cards."
        payment_ready = True
    elif mode == "standalone":
        terminal_name = str(payment.get("terminal_name") or "External Card Terminal").strip()
        payment_status_value = "NOT_TESTED"
        payment_summary = f"Standalone terminal: {terminal_name}"
        payment_detail = "Configuration is present; reachability is not checked during refresh."
        payment_action = "Verify the physical terminal outside Aqua Labs diagnostic refresh."
        payment_ready = True
    elif mode == "bridge":
        payment_status_value = "NOT_TESTED"
        payment_summary = f"Payment bridge: {str(payment.get('terminal_name') or 'Configured bridge').strip()}"
        payment_detail = _safe_bridge_detail(config)
        payment_action = "No health probe is performed. Verify bridge reachability without a test authorization."
        payment_ready = True
    else:
        payment_status_value = "DEGRADED"
        payment_summary = f"Unsupported payment mode: {mode}"
        payment_detail = "The configured payment mode is not supported."
        payment_action = "Choose disabled, standalone, or bridge mode."
        payment_ready = False

    def device(device_name: str, status: str, summary: str, detail: str, next_action: str, ready: bool) -> dict:
        return {
            "device": device_name,
            "status": status,
            "summary": summary,
            "detail": detail,
            "checked_at": checked_at,
            "next_action": next_action,
            "ready": ready,
        }

    devices = [
        device("scanner", scanner_status_value, scanner_summary, "Keyboard-wedge configuration does not prove a physical scanner is connected.", "Scan a known test barcode in the scanner field.", scanner_ready),
        device("receipt_printer", receipt_status, receipt_summary, receipt_detail, receipt_action, receipt_ready),
        device("cash_drawer", drawer_status, drawer_summary, drawer_detail, drawer_action, drawer_ready),
        device("payment_terminal", payment_status_value, payment_summary, payment_detail, payment_action, payment_ready),
    ]
    required_failures = [item for item in devices if not item["ready"] and item["status"] not in {"NOT_CONFIGURED", "MANUAL", "NOT_TESTED"}]
    return {
        "checked_at": checked_at,
        "overall_status": "DEGRADED" if required_failures else "READY",
        "overall_summary": "Register hardware diagnostics have no blocking configured-device failure." if not required_failures else "One or more configured devices require attention.",
        "devices": devices,
    }


def normalized_scanner_test(value: str) -> str:
    return normalize_barcode(value)
