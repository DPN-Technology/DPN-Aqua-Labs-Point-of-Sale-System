"""Shared retail business rules.

Keep tax and loyalty calculations in one place so every register and Store Hub
client applies identical rules. Hardware-specific behavior lives separately in
``retail_hardware``.
"""
from __future__ import annotations

from dataclasses import dataclass

CASH_TENDER_LABELS = ("CASH", "CASH AT PICKUP")
CARD_TENDER_LABELS = ("CARD", "CARD_EXTERNAL", "CARD AT PICKUP")
EXTERNAL_PAYMENT_LABELS = CARD_TENDER_LABELS + ("WEBSITE / ONLINE",)


def canonical_tender(value):
    label = str(value or "").strip()
    if label.upper() in CASH_TENDER_LABELS:
        return "Cash"
    if label.upper() in CARD_TENDER_LABELS:
        return "Card"
    return label


@dataclass(frozen=True)
class SaleTotals:
    subtotal: float
    discount: float
    taxable_subtotal: float
    tax: float
    total: float


def positive_quantity(value):
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError("Quantity must be a positive whole number")
    try:
        quantity = int(value)
    except ValueError:
        raise ValueError("Quantity must be a positive whole number") from None
    if quantity < 1:
        raise ValueError("Quantity must be a positive whole number")
    return quantity


def retail_settings(session):
    from .db import RetailSetting

    row = session.get(RetailSetting, 1)
    if row is None:
        row = RetailSetting(id=1)
        session.add(row)
        session.flush()
    return row


def calculate_sale_totals(cart, discount_pct: float, settings, tax_exempt: bool = False, fixed_discount: float = 0.0) -> SaleTotals:
    """Calculate one authoritative sale total for desktop, Hub and mobile.

    ``fixed_discount`` is used by loyalty redemption. It is applied after the
    percentage sale discount and proportionally reduces the taxable base, so
    Windows and Android produce the same totals for mixed taxable/non-taxable carts.
    """
    subtotal = sum(float(item["p"].price or 0) * int(item["qty"]) for item in cart.values())
    discount_pct = max(0.0, min(100.0, float(discount_pct or 0)))
    percent_discount = subtotal * discount_pct / 100.0
    remaining = max(0.0, subtotal - percent_discount)
    fixed_discount = max(0.0, min(remaining, float(fixed_discount or 0.0)))
    discount = percent_discount + fixed_discount

    taxable_before_discount = sum(
        float(item["p"].price or 0) * int(item["qty"])
        for item in cart.values()
        if bool(getattr(item["p"], "taxable", True))
    )
    if subtotal > 0:
        taxable_after_discount = taxable_before_discount * max(0.0, (subtotal - discount) / subtotal)
    else:
        taxable_after_discount = 0.0
    tax_rate = max(0.0, float(getattr(settings, "tax_rate", 0.0) or 0.0))
    tax = 0.0 if tax_exempt else taxable_after_discount * tax_rate
    total = max(0.0, subtotal - discount + tax)
    return SaleTotals(subtotal, discount, taxable_after_discount, tax, total)


def points_earned(total: float, settings) -> int:
    if not bool(getattr(settings, "loyalty_enabled", True)):
        return 0
    rate = max(0.0, float(getattr(settings, "points_per_dollar", 1.0) or 0.0))
    return max(0, int(float(total or 0) * rate))


def tier_for_points(points: int, settings) -> str:
    points = max(0, int(points or 0))
    platinum = max(0, int(getattr(settings, "platinum_points", 5000) or 0))
    gold = max(0, int(getattr(settings, "gold_points", 2000) or 0))
    silver = max(0, int(getattr(settings, "silver_points", 500) or 0))
    if platinum and points >= platinum:
        return "Platinum"
    if gold and points >= gold:
        return "Gold"
    if silver and points >= silver:
        return "Silver"
    return "Member"


def redemption_value(points: int, settings) -> float:
    if not bool(getattr(settings, "loyalty_enabled", True)) or not bool(getattr(settings, "redemption_enabled", True)):
        return 0.0
    rate=max(1,int(getattr(settings,"redemption_points_per_dollar",100) or 100))
    return max(0.0,float(max(0,int(points or 0)))/rate)


def normalize_redemption(requested_points: int, available_points: int, eligible_amount: float, settings) -> tuple[int,float]:
    """Return a safe point count and dollar discount for a sale.

    Redemption never exceeds the customer's balance, the configured maximum
    percentage of eligible merchandise, or the sale amount itself.
    """
    if not bool(getattr(settings,"loyalty_enabled",True)) or not bool(getattr(settings,"redemption_enabled",True)):
        return 0,0.0
    available=max(0,int(available_points or 0));requested=max(0,min(int(requested_points or 0),available))
    minimum=max(0,int(getattr(settings,"minimum_redemption_points",100) or 0))
    if requested < minimum:return 0,0.0
    rate=max(1,int(getattr(settings,"redemption_points_per_dollar",100) or 100))
    max_pct=max(0.0,min(100.0,float(getattr(settings,"max_redemption_percent",100.0) or 0.0)))
    cap=max(0.0,float(eligible_amount or 0.0))*max_pct/100.0
    max_points=min(available,int(cap*rate+1e-9))
    if max_points < minimum:return 0,0.0
    used=min(requested,max_points)
    value=min(cap,used/rate)
    return used,round(value,2)
