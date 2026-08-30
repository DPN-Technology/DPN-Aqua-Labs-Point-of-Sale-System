"""History-safe lifecycle operations for DPN Aqua Labs supply-chain records.

This module deliberately contains no Qt/UI code so Windows release QA can verify
archive/delete behavior without loading the desktop runtime.
"""
from __future__ import annotations

from .db import (
    Product, Supplier, SupplierProduct, PurchaseOrder, PurchaseItem,
    PurchaseReceipt, PurchaseReceiptItem, StockAdjustment, InventoryCount,
    Livestock, SaleItem, WebsiteOrderItem, HeldSaleItem, ProductMeta,
    ProductProfile, ProductAsset,
)


def product_delete_dependencies(session, product_id: int) -> dict[str, int]:
    checks = [
        ("sales", SaleItem),
        ("purchase-order lines", PurchaseItem),
        ("receipts", PurchaseReceiptItem),
        ("cycle counts", InventoryCount),
        ("stock adjustments", StockAdjustment),
        ("held sales", HeldSaleItem),
        ("website orders", WebsiteOrderItem),
    ]
    found: dict[str, int] = {}
    for label, model in checks:
        count = session.query(model).filter_by(product_id=product_id).count()
        if count:
            found[label] = count
    return found


def supplier_delete_dependencies(session, supplier_id: int) -> dict[str, int]:
    found: dict[str, int] = {}
    po_count = session.query(PurchaseOrder).filter_by(supplier_id=supplier_id).count()
    livestock_count = session.query(Livestock).filter_by(supplier_id=supplier_id).count()
    if po_count:
        found["purchase orders"] = po_count
    if livestock_count:
        found["livestock records"] = livestock_count
    return found


def unlink_supplier_product_record(session, link_id: int) -> bool:
    link = session.get(SupplierProduct, link_id)
    if not link:
        return False
    product_id = link.product_id
    supplier_id = link.supplier_id
    session.delete(link)
    session.flush()

    product = session.get(Product, product_id)
    if product and product.preferred_supplier_id == supplier_id:
        alternate = (
            session.query(SupplierProduct)
            .filter(
                SupplierProduct.product_id == product_id,
                SupplierProduct.active == True,  # noqa: E712 - SQLAlchemy expression
                SupplierProduct.preferred == True,  # noqa: E712 - SQLAlchemy expression
            )
            .order_by(SupplierProduct.updated_at.desc())
            .first()
        )
        if alternate:
            product.preferred_supplier_id = alternate.supplier_id
            product.vendor_sku = alternate.supplier_sku or ""
            if float(alternate.unit_cost or 0) > 0:
                product.last_cost = float(alternate.unit_cost)
        else:
            product.preferred_supplier_id = None
            product.vendor_sku = ""
    return True


def delete_unused_product_record(session, product_id: int) -> tuple[bool, str]:
    product = session.get(Product, product_id)
    if not product:
        return False, "Product no longer exists."

    dependencies = product_delete_dependencies(session, product_id)
    if int(product.quantity or 0) != 0:
        dependencies["units on hand"] = abs(int(product.quantity or 0))
    if dependencies:
        return False, ", ".join(f"{key}: {value}" for key, value in dependencies.items())

    session.query(SupplierProduct).filter_by(product_id=product_id).delete(synchronize_session=False)
    session.query(ProductMeta).filter_by(product_id=product_id).delete(synchronize_session=False)
    session.query(ProductProfile).filter_by(product_id=product_id).delete(synchronize_session=False)
    session.query(ProductAsset).filter_by(product_id=product_id).delete(synchronize_session=False)
    session.delete(product)
    return True, ""


def delete_unused_supplier_record(session, supplier_id: int) -> tuple[bool, str]:
    supplier = session.get(Supplier, supplier_id)
    if not supplier:
        return False, "Supplier no longer exists."

    dependencies = supplier_delete_dependencies(session, supplier_id)
    if dependencies:
        return False, ", ".join(f"{key}: {value}" for key, value in dependencies.items())

    for product in session.query(Product).filter_by(preferred_supplier_id=supplier_id).all():
        product.preferred_supplier_id = None
        product.vendor_sku = ""
    for metadata in session.query(ProductMeta).filter_by(supplier_id=supplier_id).all():
        metadata.supplier_id = None
    session.query(SupplierProduct).filter_by(supplier_id=supplier_id).delete(synchronize_session=False)
    session.delete(supplier)
    return True, ""


def delete_draft_po_record(session, po_id: int) -> tuple[bool, str]:
    purchase_order = session.get(PurchaseOrder, po_id)
    if not purchase_order:
        return False, "Purchase order no longer exists."
    if str(purchase_order.status or "").upper() != "DRAFT":
        return False, "Only unsubmitted DRAFT purchase orders can be permanently deleted. Use Cancel for submitted/approved/ordered orders."
    if session.query(PurchaseReceipt).filter_by(po_id=po_id).count():
        return False, "This purchase order has receiving history and cannot be deleted."
    lines = session.query(PurchaseItem).filter_by(po_id=po_id).all()
    if any(int(line.received_quantity or 0) > 0 for line in lines):
        return False, "This purchase order has received units and cannot be deleted."
    session.query(PurchaseItem).filter_by(po_id=po_id).delete(synchronize_session=False)
    session.delete(purchase_order)
    return True, ""
