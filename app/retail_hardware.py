"""Register hardware integration boundary.

Barcode scanners in keyboard-wedge mode need no vendor SDK: they type the
barcode into the focused scan field and send Enter. Card data is intentionally
never collected by DPN Aqua Labs: PAN/card number, CVV, track data and EMV
payloads must remain inside the certified reader/provider environment. Integrated readers are expected to sit behind
an approved local/vendor bridge that receives only amount/reference metadata.
"""
from __future__ import annotations

from dataclasses import dataclass
import ipaddress
import json
from urllib.parse import urlparse
from urllib.request import Request, urlopen


class PaymentError(RuntimeError):
    pass


@dataclass(frozen=True)
class PaymentResult:
    approved: bool
    provider: str
    external_id: str = ""
    auth_code: str = ""
    message: str = ""


def normalize_barcode(value: str) -> str:
    # Do not strip internal spaces or leading zeroes; both can be meaningful in
    # product identifiers. Scanner suffixes are removed by normal whitespace trim.
    return str(value or "").strip()


def scanner_status(config: dict) -> tuple[str, bool]:
    scanner = config.get("retail_hardware", {}).get("scanner", {})
    mode = str(scanner.get("mode") or "keyboard_wedge").lower()
    if mode == "keyboard_wedge":
        return "SCANNER READY • USB/BLUETOOTH KEYBOARD MODE", True
    return "SCANNER NOT CONFIGURED", False


def payment_mode(config: dict) -> str:
    return str(config.get("retail_hardware", {}).get("payment", {}).get("mode") or "disabled").lower()


def payment_status(config: dict) -> tuple[str, bool]:
    payment = config.get("retail_hardware", {}).get("payment", {})
    mode = payment_mode(config)
    if mode == "standalone":
        name = str(payment.get("terminal_name") or "External Terminal")
        return f"CARD TERMINAL • {name} • STANDALONE", True
    if mode == "bridge":
        name = str(payment.get("terminal_name") or "Payment Bridge")
        return f"CARD READER • {name} • INTEGRATED", True
    return "CARD READER • NOT CONFIGURED", False


def _safe_bridge_url(url: str) -> str:
    parsed = urlparse(str(url or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise PaymentError("Payment bridge URL must be HTTP or HTTPS.")
    if parsed.scheme == "http":
        try:
            host = ipaddress.ip_address(parsed.hostname)
            loopback = host.is_loopback
        except ValueError:
            loopback = parsed.hostname.lower() in {"localhost"}
        if not loopback:
            raise PaymentError("Unencrypted HTTP payment bridges are allowed only on this workstation. Use HTTPS for network bridges.")
    return parsed.geturl()


def process_bridge_payment(amount: float, request_id: str, config: dict, api_token: str = "") -> PaymentResult:
    amount = round(float(amount), 2)
    request_id = str(request_id or "").strip()
    if amount <= 0:
        raise PaymentError("Payment amount must be greater than zero.")
    if not request_id:
        raise PaymentError("Payment request reference is required.")
    payment = config.get("retail_hardware", {}).get("payment", {})
    if payment_mode(config) != "bridge":
        raise PaymentError("An integrated payment bridge is not configured on this register.")
    url = _safe_bridge_url(str(payment.get("bridge_url") or ""))
    timeout = max(3, min(120, int(payment.get("timeout_seconds") or 30)))
    payload = json.dumps({
        "amount": amount,
        "currency": str(payment.get("currency") or "USD"),
        "reference": str(request_id),
        "terminal": str(payment.get("terminal_name") or ""),
    }).encode("utf-8")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if api_token:
        headers["Authorization"] = f"Bearer {api_token}"
    req = Request(url, data=payload, headers=headers, method="POST")
    try:
        with urlopen(req, timeout=timeout) as response:
            raw = response.read(1024 * 1024)
    except Exception as exc:
        raise PaymentError(f"Payment terminal connection failed: {exc}") from exc
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise PaymentError("Payment bridge returned an invalid response.") from exc
    if not isinstance(data, dict):
        raise PaymentError("Payment bridge returned an invalid response.")
    result = PaymentResult(
        approved=bool(data.get("approved")),
        provider=str(data.get("provider") or "Payment Bridge"),
        external_id=str(data.get("transaction_id") or data.get("external_id") or "").strip(),
        auth_code=str(data.get("auth_code") or "").strip(),
        message=str(data.get("message") or ("Approved" if data.get("approved") else "Declined")),
    )
    if result.approved and not result.external_id:
        raise PaymentError("Payment bridge reported approval without a transaction ID; the sale was not completed.")
    return result
