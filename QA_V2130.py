"""v2.13.1 regression: unified supplier, purchasing, inventory and live-stock operations."""
from __future__ import annotations

import os, tempfile
from datetime import datetime, timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parent
assert (ROOT/'VERSION').read_text(encoding='utf-8').strip() in {'2.21.0','2.21.1','2.21.2','2.21.3','2.21.7'}
ui=(ROOT/'app'/'modern_ui_v2130.py').read_text(encoding='utf-8')
dbtxt=(ROOT/'app'/'db.py').read_text(encoding='utf-8')
main=(ROOT/'app'/'main.py').read_text(encoding='utf-8')
build=(ROOT/'build_windows.bat').read_text(encoding='utf-8')

for marker in [
    'Inventory Command Center','Supplier Command Center','Purchasing Command Center','Live Stock Command Center',
    'Stock Overview','Replenishment','Cycle Counts','Supplier Catalog','Receiving History','Quarantine & Health',
    'Build Smart POs','Receive','PENDING APPROVAL','PARTIAL','Cycle Count Adjustment'
]: assert marker in ui, marker
for marker in [
    'preferred_supplier_id','safety_stock','max_stock','stock_location','bin_location','average_cost','last_received_at',
    'supplier_code','payment_terms','lead_time_days','minimum_order','free_freight_threshold','preferred',
    'received_quantity','expected_at','approved_by_id','PurchaseReceipt','PurchaseReceiptItem','SupplierProduct','InventoryCount',
    'quarantine_start','quarantine_end','health_status','acclimation_status','supplier_name'
]: assert marker in dbtxt, marker
assert 'apply_modern_ui_v2130(Main)' in main
assert main.rfind('apply_modern_ui_v2130(Main)') > main.rfind('apply_modern_ui_v2120(Main)')
assert 'QA_V2130.py' in build
assert 'DPN_Aqua_Labs_Setup_v2.21.7.exe' in build

with tempfile.TemporaryDirectory(prefix='dpn-v2130-') as td:
    os.environ['LOCALAPPDATA']=td
    os.environ['DPN_FORCE_LOCAL_DATABASE']='1'
    from sqlalchemy.orm import close_all_sessions
    from app.db import (
        init_db, Session, engine, Employee, Product, Supplier, SupplierProduct, PurchaseOrder, PurchaseItem,
        PurchaseReceipt, PurchaseReceiptItem, StockAdjustment, InventoryCount, Livestock, Sale, SaleItem
    )
    try:
        init_db()
        with Session() as s:
            emp=Employee(username='qa-manager',name='QA Manager',role='Inventory Manager',active=True);s.add(emp)
            sup=Supplier(name='QA Aquatics Supply',supplier_code='QAS',category='Aquarium Equipment',contact_name='Vendor Rep',payment_terms='Net 30',lead_time_days=5,minimum_order=100,free_freight_threshold=500,rating=5,preferred=True,active=True);s.add(sup);s.flush()
            p=Product(sku='QA-100',barcode='QA100',name='QA Reef Salt',category='Salt',cost=20,price=39.99,quantity=2,reorder_point=5,preferred_supplier_id=sup.id,vendor_sku='V-QA100',stock_location='Aisle 2',bin_location='B4',safety_stock=4,max_stock=20,average_cost=19,last_cost=18,active=True);s.add(p);s.flush()
            link=SupplierProduct(supplier_id=sup.id,product_id=p.id,supplier_sku='V-QA100',unit_cost=18,case_pack=4,minimum_quantity=4,lead_time_days=5,preferred=True,active=True);s.add(link)
            # 30-day demand data exists for replenishment calculations.
            sale=Sale(employee_id=emp.id,subtotal=120,tax=0,total=120,tendered=120,change_due=0,payment_method='Card',status='COMPLETED',created_at=datetime.now()-timedelta(days=3));s.add(sale);s.flush();s.add(SaleItem(sale_id=sale.id,product_id=p.id,quantity=6,unit_price=20,discount=0));s.commit();pid=p.id;sid=sup.id;eid=emp.id

        with Session() as s:
            p=s.get(Product,pid);sup=s.get(Supplier,sid)
            assert p.preferred_supplier_id==sid and p.stock_location=='Aisle 2' and p.safety_stock==4 and p.max_stock==20
            assert sup.lead_time_days==5 and sup.preferred is True and sup.rating==5
            assert s.query(SupplierProduct).filter_by(product_id=pid,supplier_id=sid).count()==1
            po=PurchaseOrder(supplier=sup.name,supplier_id=sid,po_number='PO-QA-0001',status='ORDERED',subtotal=216,total=216,expected_at=datetime.now()+timedelta(days=5),created_by_id=eid,approved_by_id=eid,approved_at=datetime.now(),ordered_at=datetime.now(),created_at=datetime.now(),updated_at=datetime.now());s.add(po);s.flush();item=PurchaseItem(po_id=po.id,product_id=pid,quantity=12,received_quantity=0,unit_cost=18,vendor_sku='V-QA100');s.add(item);s.commit();poid=po.id;iid=item.id

        # First receipt is partial: inventory rises only by good units and PO remains PARTIAL.
        with Session() as s:
            po=s.get(PurchaseOrder,poid);item=s.get(PurchaseItem,iid);p=s.get(Product,pid);receipt=PurchaseReceipt(po_id=poid,receipt_number='RCV-QA-1',packing_slip='PS-1',received_by_id=eid,received_at=datetime.now());s.add(receipt);s.flush();s.add(PurchaseReceiptItem(receipt_id=receipt.id,purchase_item_id=iid,product_id=pid,quantity_received=7,quantity_damaged=1,unit_cost=18));item.received_quantity=8;p.quantity+=7;p.last_cost=18;p.last_received_at=datetime.now();s.add(StockAdjustment(product_id=pid,employee_id=eid,change=7,reason='Purchase Order Receiving',notes='QA partial'));po.status='PARTIAL';s.commit()
        with Session() as s:
            p=s.get(Product,pid);po=s.get(PurchaseOrder,poid);item=s.get(PurchaseItem,iid)
            assert p.quantity==9 and item.received_quantity==8 and po.status=='PARTIAL' and item.quantity-item.received_quantity==4
            assert s.query(PurchaseReceiptItem).filter_by(product_id=pid).one().quantity_damaged==1

        # Cycle count records immutable variance and updates the physical on-hand value.
        with Session() as s:
            p=s.get(Product,pid);expected=p.quantity;counted=8;variance=counted-expected;p.quantity=counted;s.add(InventoryCount(product_id=pid,employee_id=eid,expected_quantity=expected,counted_quantity=counted,variance=variance,reason='Cycle Count',notes='QA'));s.add(StockAdjustment(product_id=pid,employee_id=eid,change=variance,reason='Cycle Count Adjustment',notes='QA'));s.commit()
        with Session() as s:
            assert s.get(Product,pid).quantity==8
            cnt=s.query(InventoryCount).filter_by(product_id=pid).one();assert cnt.expected_quantity==9 and cnt.counted_quantity==8 and cnt.variance==-1

        # Live stock retains vendor/intake/quarantine/health data.
        with Session() as s:
            live=Livestock(tag='QA-FISH-001',name='Royal Gramma',species='Gramma loreto',cost=18,price=39.99,tank='QT-1',status='Quarantine',supplier_id=sid,supplier_name='QA Aquatics Supply',vendor_reference='INV-99',acquired_at=datetime.now()-timedelta(days=4),quarantine_start=datetime.now()-timedelta(days=4),quarantine_end=datetime.now()+timedelta(days=10),health_status='OBSERVE',acclimation_status='COMPLETE',size_label='Medium',sex='Unknown',quantity=1,notes='QA intake');s.add(live);s.commit();lid=live.id
        with Session() as s:
            live=s.get(Livestock,lid);assert live.supplier_id==sid and live.health_status=='OBSERVE' and live.quarantine_end is not None and live.quantity==1
    finally:
        close_all_sessions();engine.dispose(close=True)
        import gc,time;gc.collect();time.sleep(0.05)

print('PASS: v2.13.1 advanced suppliers, purchasing, inventory and live-stock operations.')
