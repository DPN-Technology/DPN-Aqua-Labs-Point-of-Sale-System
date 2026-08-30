"""v2.13.1 regression: history-safe inventory/supplier/PO lifecycle controls."""
from __future__ import annotations

import os
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
assert (ROOT / "VERSION").read_text(encoding="utf-8").strip() in {"2.21.0","2.21.1","2.21.2","2.21.3","2.21.7"}
ui = (ROOT / "app" / "modern_ui_v2130.py").read_text(encoding="utf-8")
svc = (ROOT / "app" / "supply_chain_lifecycle.py").read_text(encoding="utf-8")
build = (ROOT / "build_windows.bat").read_text(encoding="utf-8")

for marker in [
    "Edit Product", "Archive / Restore", "Delete Unused", "Unlink", "Delete Draft", "Delete Mistaken Record",
    "v2131_edit_product", "v2131_delete_product", "v2131_delete_supplier", "v2131_unlink_supplier_product",
    "v2131_delete_draft_po", "v2131_delete_livestock", "Manager-level access is required",
]:
    assert marker in ui, marker
for marker in [
    "product_delete_dependencies", "supplier_delete_dependencies", "delete_unused_product_record",
    "delete_unused_supplier_record", "delete_draft_po_record", "unlink_supplier_product_record",
    "website orders", "held sales", "receipts", "cycle counts", "stock adjustments",
]:
    assert marker in svc, marker
assert "self.add_product" in ui and "self.add_product_v18" not in ui[ui.index("def inventory_page_v2130"):ui.index("def suppliers_page_v2130")]
assert "doubleClicked.connect(self.v2131_edit_product)" in ui
assert "QA_V2131.py" in build
assert "DPN_Aqua_Labs_Setup_v2.21.7.exe" in build
# Sold/deceased disposition history must stay protected.
assert 'if status in {"Sold","Deceased"}' in ui

with tempfile.TemporaryDirectory(prefix="dpn-v2131-") as td:
    os.environ["LOCALAPPDATA"] = td
    os.environ["DPN_FORCE_LOCAL_DATABASE"] = "1"
    from sqlalchemy.orm import close_all_sessions
    from app.db import (
        init_db, Session, engine, Employee, Product, Supplier, SupplierProduct,
        PurchaseOrder, PurchaseItem, Sale, SaleItem, ProductMeta, ProductProfile,
        ProductAsset, Livestock,
    )
    from app.supply_chain_lifecycle import (
        product_delete_dependencies, supplier_delete_dependencies,
        unlink_supplier_product_record, delete_unused_product_record,
        delete_unused_supplier_record, delete_draft_po_record,
    )

    try:
        init_db()
        with Session() as s:
            emp = Employee(username="qa-life", name="QA Lifecycle", role="Inventory Manager", active=True)
            s.add(emp)
            sup1 = Supplier(name="QA Supplier One", active=True, preferred=True)
            sup2 = Supplier(name="QA Supplier Two", active=True)
            s.add_all([sup1, sup2]); s.flush()

            # Unused product has only removable metadata and supplier links.
            unused = Product(sku="QA-DEL-1", barcode="QADEL1", name="Unused Product", category="QA", quantity=0, active=True, preferred_supplier_id=sup1.id, vendor_sku="ONE")
            s.add(unused); s.flush()
            s.add(ProductMeta(product_id=unused.id, supplier_id=sup1.id, active=True))
            s.add(ProductProfile(product_id=unused.id, active=True))
            s.add(ProductAsset(product_id=unused.id, filename="qa.png"))
            l1 = SupplierProduct(supplier_id=sup1.id, product_id=unused.id, supplier_sku="ONE", unit_cost=10, preferred=True, active=True, updated_at=datetime.now())
            l2 = SupplierProduct(supplier_id=sup2.id, product_id=unused.id, supplier_sku="TWO", unit_cost=9, preferred=True, active=True, updated_at=datetime.now())
            s.add_all([l1, l2]); s.commit()
            unused_id=unused.id; sup1_id=sup1.id; sup2_id=sup2.id; l1_id=l1.id

        # Removing the current preferred supplier link falls back to another preferred source.
        with Session() as s:
            assert unlink_supplier_product_record(s, l1_id) is True
            s.commit()
        with Session() as s:
            p=s.get(Product,unused_id)
            assert p.preferred_supplier_id==sup2_id and p.vendor_sku=="TWO" and p.last_cost==9

        # A truly unused zero-stock product can be purged along with nonhistorical metadata.
        with Session() as s:
            ok,reason=delete_unused_product_record(s,unused_id)
            assert ok,reason
            s.commit()
        with Session() as s:
            assert s.get(Product,unused_id) is None
            assert s.query(SupplierProduct).filter_by(product_id=unused_id).count()==0
            assert s.query(ProductMeta).filter_by(product_id=unused_id).count()==0
            assert s.query(ProductProfile).filter_by(product_id=unused_id).count()==0
            assert s.query(ProductAsset).filter_by(product_id=unused_id).count()==0

        # Sales history protects a product from hard deletion.
        with Session() as s:
            protected=Product(sku="QA-HIST-1",barcode="QAHIST1",name="Historical Product",category="QA",quantity=0,active=True)
            s.add(protected);s.flush()
            sale=Sale(employee_id=emp.id,subtotal=5,total=5,tendered=5,change_due=0,payment_method="Cash",status="COMPLETED")
            s.add(sale);s.flush();s.add(SaleItem(sale_id=sale.id,product_id=protected.id,quantity=1,unit_price=5,discount=0));s.commit();protected_id=protected.id
        with Session() as s:
            deps=product_delete_dependencies(s,protected_id);assert deps.get("sales")==1
            ok,reason=delete_unused_product_record(s,protected_id);assert not ok and "sales" in reason
            s.rollback()

        # Supplier with purchasing history is protected.
        with Session() as s:
            hist_sup=Supplier(name="QA Historical Supplier",active=True);s.add(hist_sup);s.flush()
            po=PurchaseOrder(supplier=hist_sup.name,supplier_id=hist_sup.id,po_number="PO-HISTORY",status="CANCELLED",total=0);s.add(po);s.commit();hist_sup_id=hist_sup.id
        with Session() as s:
            assert supplier_delete_dependencies(s,hist_sup_id).get("purchase orders")==1
            ok,reason=delete_unused_supplier_record(s,hist_sup_id);assert not ok and "purchase orders" in reason;s.rollback()

        # Unused supplier deletion clears product preference safely.
        with Session() as s:
            clean_sup=Supplier(name="QA Unused Supplier",active=True);s.add(clean_sup);s.flush()
            p=Product(sku="QA-PREF-1",barcode="QAPREF1",name="Preference Product",category="QA",quantity=0,active=True,preferred_supplier_id=clean_sup.id,vendor_sku="OLD")
            s.add(p);s.flush();clean_sup_id=clean_sup.id;pref_pid=p.id;s.commit()
        with Session() as s:
            ok,reason=delete_unused_supplier_record(s,clean_sup_id);assert ok,reason;s.commit()
        with Session() as s:
            assert s.get(Supplier,clean_sup_id) is None
            p=s.get(Product,pref_pid);assert p.preferred_supplier_id is None and p.vendor_sku==""

        # Draft PO can be deleted with its unreceived lines; approved PO is protected.
        with Session() as s:
            sup=s.get(Supplier,sup2_id)
            product=Product(sku="QA-PO-1",barcode="QAPO1",name="PO Product",category="QA",quantity=0,active=True);s.add(product);s.flush()
            draft=PurchaseOrder(supplier=sup.name,supplier_id=sup.id,po_number="PO-DRAFT-QA",status="DRAFT");s.add(draft);s.flush();s.add(PurchaseItem(po_id=draft.id,product_id=product.id,quantity=5,received_quantity=0,unit_cost=3));
            approved=PurchaseOrder(supplier=sup.name,supplier_id=sup.id,po_number="PO-APPROVED-QA",status="APPROVED");s.add(approved);s.flush();s.add(PurchaseItem(po_id=approved.id,product_id=product.id,quantity=2,received_quantity=0,unit_cost=3));s.commit();draft_id=draft.id;approved_id=approved.id
        with Session() as s:
            ok,reason=delete_draft_po_record(s,draft_id);assert ok,reason;s.commit()
        with Session() as s:
            assert s.get(PurchaseOrder,draft_id) is None and s.query(PurchaseItem).filter_by(po_id=draft_id).count()==0
            ok,reason=delete_draft_po_record(s,approved_id);assert not ok and "DRAFT" in reason;s.rollback()

        # Historical livestock status itself remains available for the UI protection rule.
        with Session() as s:
            live=Livestock(tag="QA-SOLD-1",name="Historical Fish",species="QA",cost=1,price=2,tank="A",status="Sold",quantity=1)
            s.add(live);s.commit();assert s.get(Livestock,live.id).status=="Sold"
    finally:
        close_all_sessions();engine.dispose(close=True)
        import gc,time;gc.collect();time.sleep(0.05)

print("PASS: v2.13.1 history-safe inventory/supplier/catalog/PO/livestock lifecycle controls.")
