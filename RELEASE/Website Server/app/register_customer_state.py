"""Authoritative POS customer-state helpers.

Walk-in transactions are represented by ``customer_id=None``.  The seeded
``Walk-In Customer`` database row exists only for backward compatibility and
must never be attached to a sale or loyalty account as a real customer.
"""
from __future__ import annotations

from .db import Customer, Session


def normalize_customer_id(customer_id):
    if customer_id in (None, "", 0):
        return None
    try:
        customer_id = int(customer_id)
    except (TypeError, ValueError):
        return None
    with Session() as s:
        customer = s.get(Customer, customer_id)
        if customer is None or customer.name == "Walk-In Customer":
            return None
    return customer_id


def walk_in_database_id():
    with Session() as s:
        row = s.query(Customer.id).filter(Customer.name == "Walk-In Customer").first()
        return int(row[0]) if row else None
