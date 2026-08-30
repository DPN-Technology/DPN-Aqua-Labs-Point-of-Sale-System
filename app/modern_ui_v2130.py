"""DPN Aqua Labs v2.14.0 — advanced supply chain, purchasing and inventory lifecycle.

This overlay keeps the v2.12 AquaNode/terminal work intact while replacing the
four retail operations pages that share stock data: Suppliers, Purchasing,
Inventory and Livestock.
"""
from __future__ import annotations
from .versioning import window_title

import logging
from datetime import datetime, timedelta

from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit, QComboBox,
    QSpinBox, QDoubleSpinBox, QCheckBox, QDialog, QFormLayout, QMessageBox,
    QTabWidget, QSplitter, QTextEdit, QTableWidget, QTableWidgetItem,
    QAbstractItemView, QHeaderView, QPushButton, QDateEdit, QFrame, QScrollArea, QInputDialog
)

from .db import (
    Session, Product, Supplier, SupplierProduct, PurchaseOrder, PurchaseItem,
    PurchaseReceipt, PurchaseReceiptItem, StockAdjustment, InventoryCount,
    Livestock, Sale, SaleItem, WebsiteOrder, WebsiteOrderItem, Audit, Tank,
    ProductMeta, ProductProfile,
)
from .ui_safety import fit_dialog_to_screen
from .modern_ui import _btn, _money, _set_item, _selected_id, _dialog_shell, _action_row, _fit_dialog_to_screen
from .supply_chain_lifecycle import (
    product_delete_dependencies as _product_delete_dependencies,
    supplier_delete_dependencies as _supplier_delete_dependencies,
    unlink_supplier_product_record as _unlink_supplier_product_record,
    delete_unused_product_record as _delete_unused_product_record,
    delete_unused_supplier_record as _delete_unused_supplier_record,
    delete_draft_po_record as _delete_draft_po_record,
)

_LOG=logging.getLogger(__name__)
OPEN_PO_STATUSES={"DRAFT","PENDING APPROVAL","APPROVED","ORDERED","PARTIAL"}
MANAGER_ROLES={"Sales Lead","Inventory Manager","Aquatics Manager","Operations Manager","Store Manager","General Manager","Owner","Owner / Executive","Manager","Admin","Administrator"}


def _dt(v):
    return v.strftime("%Y-%m-%d") if v else "—"


def _days_since(v):
    if not v:return 0
    return max(0,(datetime.now().date()-v.date()).days)


def _status_label(p,on_order=0,available=None):
    q=int(p.quantity or 0); avail=q if available is None else available
    safety=max(int(p.safety_stock or 0),int(p.reorder_point or 0))
    if not bool(getattr(p,"active",True)):return "INACTIVE"
    if avail<=0:return "OUT"
    if avail<=safety:return "CRITICAL" if avail<=max(1,int(p.safety_stock or 0)) else "LOW"
    if on_order>0 and q<=int(p.reorder_point or 0):return "ON ORDER"
    return "HEALTHY"


def _po_progress(s,poid):
    items=s.query(PurchaseItem).filter_by(po_id=poid).all()
    ordered=sum(max(0,int(x.quantity or 0)) for x in items)
    received=sum(max(0,int(x.received_quantity or 0)) for x in items)
    pct=100 if ordered<=0 and poid else int(round(received/ordered*100)) if ordered else 0
    return ordered,received,pct


def _on_order_map(s):
    out={}
    rows=s.query(PurchaseItem,PurchaseOrder).join(PurchaseOrder,PurchaseOrder.id==PurchaseItem.po_id).all()
    for item,po in rows:
        if str(po.status or "").upper() not in OPEN_PO_STATUSES:continue
        remaining=max(0,int(item.quantity or 0)-int(item.received_quantity or 0))
        out[item.product_id]=out.get(item.product_id,0)+remaining
    return out


def _sales_30_map(s):
    cutoff=datetime.now()-timedelta(days=30);out={}
    rows=s.query(SaleItem).join(Sale,Sale.id==SaleItem.sale_id).filter(Sale.created_at>=cutoff,Sale.status=="COMPLETED").all()
    for x in rows:out[x.product_id]=out.get(x.product_id,0)+int(x.quantity or 0)
    return out


def _reserved_map(s):
    out={}
    try:
        active={"NEW","CONFIRMED","PROCESSING","READY"}
        rows=s.query(WebsiteOrderItem,WebsiteOrder).join(WebsiteOrder,WebsiteOrder.id==WebsiteOrderItem.order_id).all()
        for item,order in rows:
            if str(order.status or "").upper() in active:
                out[item.product_id]=out.get(item.product_id,0)+int(item.quantity or 0)
    except Exception as exc:
        _LOG.debug("Website reservation calculation skipped",exc_info=exc)
    return out


def _supplier_name(s,sid,fallback=""):
    if sid:
        row=s.get(Supplier,sid)
        if row:return row.name
    return fallback or "Unassigned"


def _target_qty(p,sold30=0,lead_days=7):
    daily=float(sold30 or 0)/30.0
    safety=max(int(p.safety_stock or 0),int(p.reorder_point or 0))
    configured=int(p.max_stock or 0)
    dynamic=int(round(daily*max(1,int(lead_days or 7))+safety))
    return max(configured,safety*2,dynamic,1)




def _typed_delete(parent,title,subject):
    text,ok=QInputDialog.getText(parent,title,f"{subject}\n\nType DELETE to confirm permanent deletion:")
    return bool(ok and text.strip().upper()=="DELETE")


def inventory_page_v2130(self):
    w,l=self.page_shell("Inventory Command Center","Real-time availability, valuation, replenishment, locations, cycle counts and stock history")
    cards=QHBoxLayout()
    for title,caption,attr,accent in [
        ("On Hand","Physical units","v2130_inv_onhand",True),("Available","After reservations","v2130_inv_available",False),
        ("On Order","Inbound units","v2130_inv_onorder",False),("Inventory Cost","Current cost basis","v2130_inv_cost",False),
        ("At Risk","Low / out of stock","v2130_inv_risk",False)]:
        f,m=self.stat_card(title,"0",caption,accent);setattr(self,attr,m);cards.addWidget(f)
    l.addLayout(cards)
    tabs=QTabWidget();self.v2130_inventory_tabs=tabs

    stock=QWidget();sv=QVBoxLayout(stock)
    bar=QHBoxLayout();self.v2130_inv_search=QLineEdit();self.v2130_inv_search.setPlaceholderText("Search SKU, barcode, product, supplier, vendor SKU, location or bin…");self.v2130_inv_search.textChanged.connect(self.v2130_refresh_supply_chain);bar.addWidget(self.v2130_inv_search,1)
    self.v2130_inv_status=QComboBox();self.v2130_inv_status.addItems(["All Status","Healthy","Low / Critical","Out of Stock","On Order","Inactive"]);self.v2130_inv_status.currentTextChanged.connect(self.v2130_refresh_supply_chain);bar.addWidget(self.v2130_inv_status);sv.addLayout(bar)
    actions=QHBoxLayout();actions.addWidget(_btn("+ Product",self.add_product,'primary'));actions.addWidget(_btn("Edit Product",self.v2131_edit_product));actions.addWidget(_btn("Inventory Profile",self.v2130_edit_inventory_profile));actions.addWidget(_btn("Adjust Stock",self.v2130_adjust_stock));actions.addWidget(_btn("Cycle Count",self.v2130_cycle_count));actions.addStretch();actions.addWidget(_btn("Archive / Restore",self.v2131_toggle_product));actions.addWidget(_btn("Delete Unused",self.v2131_delete_product,'danger'));sv.addLayout(actions)
    self.v2130_inv_table=self.modern_table(["SKU","Product","Category","Preferred Supplier","Location / Bin","On Hand","Reserved","Available","On Order","Safety","Target","Cost","Retail","Margin","Status"]);self.v2130_inv_table.setObjectName("dense");self.v2130_inv_table.doubleClicked.connect(self.v2131_edit_product);sv.addWidget(self.v2130_inv_table,1);tabs.addTab(stock,"Stock Overview")

    repl=QWidget();rv=QVBoxLayout(repl);top=QHBoxLayout();top.addWidget(QLabel("Demand-aware replenishment uses 30-day sales, lead time, safety stock and configured max stock."));top.addStretch();top.addWidget(_btn("Open Purchasing",lambda:self.go("Purchasing"),'primary'));rv.addLayout(top)
    self.v2130_replenishment=self.modern_table(["Priority","SKU","Product","Supplier","On Hand","Reserved","On Order","30d Sold","Daily Avg","Lead Days","Safety","Target","Suggested","Est. Cost"]);rv.addWidget(self.v2130_replenishment);tabs.addTab(repl,"Replenishment")

    ledger=QWidget();lv=QVBoxLayout(ledger);lb=QHBoxLayout();lb.addWidget(QLabel("Inventory movements and receiving transactions"));lb.addStretch();lb.addWidget(_btn("Refresh",self.v2130_refresh_supply_chain));lv.addLayout(lb);self.v2130_stock_ledger=self.modern_table(["Time","SKU","Product","Change","Balance After","Reason","Employee","Notes"]);lv.addWidget(self.v2130_stock_ledger);tabs.addTab(ledger,"Stock Ledger")

    counts=QWidget();cv=QVBoxLayout(counts);cb=QHBoxLayout();cb.addWidget(QLabel("Cycle-count variance history"));cb.addStretch();cb.addWidget(_btn("Count Selected Product",self.v2130_cycle_count,'primary'));cv.addLayout(cb);self.v2130_count_history=self.modern_table(["Date","SKU","Product","Expected","Counted","Variance","Reason","Employee","Notes"]);cv.addWidget(self.v2130_count_history);tabs.addTab(counts,"Cycle Counts")
    l.addWidget(tabs,1);return w


def suppliers_page_v2130(self):
    w,l=self.page_shell("Supplier Command Center","Vendor master data, purchasing terms, product relationships, spend and delivery performance")
    cards=QHBoxLayout()
    for title,caption,attr,accent in [("Active Suppliers","Purchasing-ready","v2130_sup_active",True),("Preferred","Strategic vendors","v2130_sup_preferred",False),("Open PO Value","Committed spend","v2130_sup_open_value",False),("90-Day Spend","Received purchasing","v2130_sup_90",False),("Avg Lead Time","Configured days","v2130_sup_lead",False)]:
        f,m=self.stat_card(title,"0",caption,accent);setattr(self,attr,m);cards.addWidget(f)
    l.addLayout(cards)
    tabs=QTabWidget()
    directory=QWidget();dv=QVBoxLayout(directory);bar=QHBoxLayout();self.v2130_supplier_search=QLineEdit();self.v2130_supplier_search.setPlaceholderText("Search supplier, code, category, contact, account or email…");self.v2130_supplier_search.textChanged.connect(self.v2130_refresh_supply_chain);bar.addWidget(self.v2130_supplier_search,1);self.v2130_supplier_status=QComboBox();self.v2130_supplier_status.addItems(["Active","All","Preferred","Inactive"]);self.v2130_supplier_status.currentTextChanged.connect(self.v2130_refresh_supply_chain);bar.addWidget(self.v2130_supplier_status);dv.addLayout(bar)
    sact=QHBoxLayout();sact.addWidget(_btn("+ Supplier",self.v2130_add_supplier,'primary'));sact.addWidget(_btn("Edit",self.v2130_edit_supplier));sact.addWidget(_btn("Enable / Disable",self.v2130_toggle_supplier));sact.addStretch();sact.addWidget(_btn("Delete Unused",self.v2131_delete_supplier,'danger'));dv.addLayout(sact)
    self.v2130_suppliers=self.modern_table(["Code","Supplier","Category","Contact","Phone","Email","Terms","Lead","Min Order","Freight Free","Rating","Open POs","90d Spend","Status"]);self.v2130_suppliers.doubleClicked.connect(self.v2130_edit_supplier);dv.addWidget(self.v2130_suppliers);tabs.addTab(directory,"Directory")

    catalog=QWidget();cav=QVBoxLayout(catalog);cbar=QHBoxLayout();cbar.addWidget(QLabel("Supplier product catalog / vendor cross-reference"));cbar.addStretch();cbar.addWidget(_btn("Link Product",self.v2130_link_supplier_product,'primary'));cbar.addWidget(_btn("Edit Link",self.v2130_link_supplier_product));cbar.addWidget(_btn("Unlink",self.v2131_unlink_supplier_product,'danger'));cav.addLayout(cbar);self.v2130_supplier_products=self.modern_table(["Supplier","SKU","Product","Vendor SKU","Unit Cost","Case Pack","Minimum Qty","Lead Days","Preferred","Status"]);cav.addWidget(self.v2130_supplier_products);tabs.addTab(catalog,"Supplier Catalog")

    history=QWidget();hv=QVBoxLayout(history);self.v2130_supplier_history=self.modern_table(["PO","Supplier","Created","Expected","Status","Items","Received","Total","Vendor Ref"]);hv.addWidget(self.v2130_supplier_history);tabs.addTab(history,"Purchase History")
    l.addWidget(tabs,1);return w


def purchasing_page_v2130(self):
    w,l=self.page_shell("Purchasing Command Center","Demand planning, approvals, purchase orders, partial receiving, backorders and receiving history")
    cards=QHBoxLayout()
    for title,caption,attr,accent in [("Reorder Actions","Products needing action","v2130_po_actions",True),("Open PO Value","Unreceived commitment","v2130_po_openvalue",False),("Inbound Units","Still due","v2130_po_inbound",False),("Overdue POs","Past expected date","v2130_po_overdue",False),("30-Day Received","Actual received spend","v2130_po_received30",False)]:
        f,m=self.stat_card(title,"0",caption,accent);setattr(self,attr,m);cards.addWidget(f)
    l.addLayout(cards)
    tabs=QTabWidget()
    planner=QWidget();pv=QVBoxLayout(planner);bar=QHBoxLayout();self.v2130_po_search=QLineEdit();self.v2130_po_search.setPlaceholderText("Filter reorder planner…");self.v2130_po_search.textChanged.connect(self.v2130_refresh_supply_chain);bar.addWidget(self.v2130_po_search,1);bar.addWidget(_btn("Build Smart POs",self.v2130_build_smart_pos,'primary'));bar.addWidget(_btn("Create Manual PO",self.v2130_create_manual_po));pv.addLayout(bar);self.v2130_po_reorder=self.modern_table(["Priority","SKU","Product","Supplier","On Hand","Reserved","On Order","30d Sold","Lead","Safety","Target","Suggested","Unit Cost","Extended"]);pv.addWidget(self.v2130_po_reorder);tabs.addTab(planner,"Reorder Planner")

    orders=QWidget();ov=QVBoxLayout(orders);ob=QHBoxLayout();self.v2130_po_filter=QComboBox();self.v2130_po_filter.addItems(["Open","All","Draft","Pending Approval","Approved","Ordered","Partial","Received","Cancelled","Overdue"]);self.v2130_po_filter.currentTextChanged.connect(self.v2130_refresh_supply_chain);ob.addWidget(self.v2130_po_filter);self.v2130_po_text=QLineEdit();self.v2130_po_text.setPlaceholderText("Search PO, supplier or reference…");self.v2130_po_text.textChanged.connect(self.v2130_refresh_supply_chain);ob.addWidget(self.v2130_po_text,1);ov.addLayout(ob)
    poact=QHBoxLayout();poact.addWidget(_btn("Open / Edit",self.v2130_edit_po));poact.addWidget(_btn("Approve",self.v2130_approve_po));poact.addWidget(_btn("Mark Ordered",self.v2130_mark_ordered));poact.addWidget(_btn("Receive",self.v2130_receive_po,'primary'));poact.addStretch();poact.addWidget(_btn("Cancel",self.v2130_cancel_po));poact.addWidget(_btn("Delete Draft",self.v2131_delete_draft_po,'danger'));ov.addLayout(poact)
    self.v2130_po_table=self.modern_table(["PO","Supplier","Status","Created","Expected","Progress","Items","Subtotal","Freight","Total","Vendor Ref"]);self.v2130_po_table.doubleClicked.connect(self.v2130_edit_po);ov.addWidget(self.v2130_po_table);tabs.addTab(orders,"Purchase Orders")

    receiving=QWidget();recv=QVBoxLayout(receiving);rb=QHBoxLayout();rb.addWidget(QLabel("Receiving history is immutable; partial receipts update PO backorders automatically."));rb.addStretch();recv.addLayout(rb);self.v2130_receipts=self.modern_table(["Receipt","PO","Supplier","Received","Employee","Packing Slip","Good Units","Damaged","Value","Notes"]);recv.addWidget(self.v2130_receipts);tabs.addTab(receiving,"Receiving History")

    l.addWidget(tabs,1);return w


def livestock_page_v2130(self):
    w,l=self.page_shell("Live Stock Command Center","Specimen sourcing, intake, acclimation, quarantine, health, location, margin and disposition history")
    cards=QHBoxLayout()
    for title,caption,attr,accent in [("In Care","Active livestock","v2130_live_active",True),("Available","Sale-ready","v2130_live_available",False),("Quarantine","Isolated / observing","v2130_live_quarantine",False),("Health Attention","Needs review","v2130_live_health",False),("Retail Value","Active stock","v2130_live_value",False)]:
        f,m=self.stat_card(title,"0",caption,accent);setattr(self,attr,m);cards.addWidget(f)
    l.addLayout(cards)
    tabs=QTabWidget()
    active=QWidget();av=QVBoxLayout(active);bar=QHBoxLayout();self.v2130_live_search=QLineEdit();self.v2130_live_search.setPlaceholderText("Search tag, common name, species, supplier, tank, status or health…");self.v2130_live_search.textChanged.connect(self.v2130_refresh_supply_chain);bar.addWidget(self.v2130_live_search,1);self.v2130_live_filter=QComboBox();self.v2130_live_filter.addItems(["Active Care","All","Available","Quarantine","Health Attention","Sold / Deceased"]);self.v2130_live_filter.currentTextChanged.connect(self.v2130_refresh_supply_chain);bar.addWidget(self.v2130_live_filter);av.addLayout(bar)
    lact=QHBoxLayout();lact.addWidget(_btn("+ Intake",self.v2130_add_livestock,'primary'));lact.addWidget(_btn("Edit",self.v2130_edit_livestock));lact.addWidget(_btn("Health Check",self.v2130_health_check));lact.addWidget(_btn("Change Status",self.v2130_change_livestock_status));lact.addStretch();lact.addWidget(_btn("Delete Mistaken Record",self.v2131_delete_livestock,'danger'));av.addLayout(lact)
    self.v2130_livestock=self.modern_table(["Tag","Name","Species","Supplier","Size","Tank","Status","Health","Acclimation","Intake","Days","Qty","Cost","Price","Margin"]);self.v2130_livestock.doubleClicked.connect(self.v2130_edit_livestock);av.addWidget(self.v2130_livestock);tabs.addTab(active,"Live Stock")

    quarantine=QWidget();qv=QVBoxLayout(quarantine);qb=QHBoxLayout();qb.addWidget(QLabel("Quarantine / acclimation release queue"));qb.addStretch();qb.addWidget(_btn("Release / Update",self.v2130_edit_quarantine,'primary'));qv.addLayout(qb);self.v2130_quarantine=self.modern_table(["Tag","Livestock","Species","Tank","Health","Acclimation","Q Start","Q End","Days in Q","Release State","Supplier"]);qv.addWidget(self.v2130_quarantine);tabs.addTab(quarantine,"Quarantine & Health")

    hist=QWidget();hv=QVBoxLayout(hist);self.v2130_livestock_history=self.modern_table(["Tag","Name","Species","Supplier","Status","Acquired","Days in Care","Cost","Retail","Reason / Notes"]);hv.addWidget(self.v2130_livestock_history);tabs.addTab(hist,"Disposition History")
    l.addWidget(tabs,1);return w


def _supplier_dialog(self,sid=None):
    with Session() as s:x=s.get(Supplier,sid) if sid else None
    d,outer,f=_dialog_shell(self,"Edit Supplier" if x else "Add Supplier",680)
    code=QLineEdit(x.supplier_code if x else "");name=QLineEdit(x.name if x else "");category=QComboBox();category.setEditable(True);category.addItems(["General","Dry Goods","Aquarium Equipment","Livestock","Coral","Fish","Plants","Chemicals","Food","Service"]);category.setCurrentText(x.category if x else "General")
    contact=QLineEdit(x.contact_name if x else "");phone=QLineEdit(x.phone if x else "");email=QLineEdit(x.email if x else "");website=QLineEdit(x.website if x else "");account=QLineEdit(x.account_number if x else "")
    address=QLineEdit(x.address1 if x else "");city=QLineEdit(x.city if x else "");state=QLineEdit(x.state if x else "");postal=QLineEdit(x.postal_code if x else "")
    terms=QComboBox();terms.setEditable(True);terms.addItems(["Prepaid","COD","Net 15","Net 30","Net 45","Net 60"]);terms.setCurrentText(x.payment_terms if x else "Net 30")
    lead=QSpinBox();lead.setRange(0,365);lead.setValue(int(x.lead_time_days if x else 7));minimum=QDoubleSpinBox();minimum.setRange(0,9999999);minimum.setPrefix("$");minimum.setValue(float(x.minimum_order if x else 0));freight=QDoubleSpinBox();freight.setRange(0,9999999);freight.setPrefix("$");freight.setValue(float(x.free_freight_threshold if x else 0));rating=QSpinBox();rating.setRange(1,5);rating.setValue(int(x.rating if x else 3));preferred=QCheckBox("Preferred supplier");preferred.setChecked(bool(x.preferred if x else False));active=QCheckBox("Active / available for purchasing");active.setChecked(bool(x.active if x else True));notes=QTextEdit(x.notes if x else "");notes.setMaximumHeight(90)
    for label,widget in [("Supplier Code",code),("Supplier Name",name),("Category",category),("Primary Contact",contact),("Phone",phone),("Email",email),("Website",website),("Account #",account),("Address",address),("City",city),("State",state),("Postal Code",postal),("Payment Terms",terms),("Lead Time (days)",lead),("Minimum Order",minimum),("Free Freight At",freight),("Rating (1-5)",rating),("",preferred),("",active),("Notes",notes)]:f.addRow(label,widget)
    outer.addLayout(_action_row(_btn("Cancel",d.reject),_btn("Save Supplier",d.accept,'primary')))
    if d.exec()!=QDialog.Accepted:return
    if not name.text().strip():QMessageBox.warning(self,"Supplier","Supplier name is required.");return
    try:
        with Session() as s:
            y=s.get(Supplier,sid) if sid else Supplier();y.name=name.text().strip();y.supplier_code=code.text().strip();y.category=category.currentText().strip();y.contact_name=contact.text().strip();y.phone=phone.text().strip();y.email=email.text().strip();y.website=website.text().strip();y.account_number=account.text().strip();y.address1=address.text().strip();y.city=city.text().strip();y.state=state.text().strip();y.postal_code=postal.text().strip();y.payment_terms=terms.currentText().strip();y.lead_time_days=lead.value();y.minimum_order=minimum.value();y.free_freight_threshold=freight.value();y.rating=rating.value();y.preferred=preferred.isChecked();y.active=active.isChecked();y.notes=notes.toPlainText().strip();y.updated_at=datetime.now();s.add(y);s.flush();s.add(Audit(employee_id=self.e.id,action="SUPPLIER_EDIT" if sid else "SUPPLIER_CREATE",details=f"Supplier #{y.id} {y.name}"));s.commit()
    except Exception as exc:QMessageBox.critical(self,"Supplier",str(exc));return
    self.v2130_refresh_supply_chain()


def v2130_add_supplier(self):_supplier_dialog(self,None)
def v2130_edit_supplier(self,*_):
    sid=_selected_id(self.v2130_suppliers,0) if hasattr(self,"v2130_suppliers") else None
    if sid is None:QMessageBox.information(self,"Suppliers","Select a supplier first.");return
    _supplier_dialog(self,sid)


def v2130_toggle_supplier(self):
    sid=_selected_id(self.v2130_suppliers,0) if hasattr(self,"v2130_suppliers") else None
    if sid is None:return
    with Session() as s:
        x=s.get(Supplier,sid)
        if not x:return
        x.active=not bool(x.active);x.updated_at=datetime.now();s.add(Audit(employee_id=self.e.id,action="SUPPLIER_STATUS",details=f"Supplier #{sid} {'enabled' if x.active else 'disabled'}"));s.commit()
    self.v2130_refresh_supply_chain()


def v2130_link_supplier_product(self,*_):
    link_id=_selected_id(self.v2130_supplier_products,0) if hasattr(self,"v2130_supplier_products") else None
    # First column stores relationship ID even though visible text is supplier.
    with Session() as s:
        link=s.get(SupplierProduct,link_id) if link_id else None;suppliers=s.query(Supplier).filter_by(active=True).order_by(Supplier.name).all();products=s.query(Product).filter_by(active=True).order_by(Product.name).all()
    if not suppliers or not products:QMessageBox.warning(self,"Supplier Catalog","Add an active supplier and product first.");return
    d,outer,f=_dialog_shell(self,"Edit Supplier Product" if link else "Link Supplier Product",620);sup=QComboBox();prod=QComboBox()
    for x in suppliers:sup.addItem(x.name,x.id)
    for x in products:prod.addItem(f"{x.sku} — {x.name}",x.id)
    vendor=QLineEdit(link.supplier_sku if link else "");cost=QDoubleSpinBox();cost.setRange(0,999999);cost.setDecimals(4);cost.setPrefix("$");cost.setValue(float(link.unit_cost if link else 0));case=QSpinBox();case.setRange(1,100000);case.setValue(int(link.case_pack if link else 1));minimum=QSpinBox();minimum.setRange(1,100000);minimum.setValue(int(link.minimum_quantity if link else 1));lead=QSpinBox();lead.setRange(0,365);lead.setValue(int(link.lead_time_days if link else 0));preferred=QCheckBox("Preferred source for this product");preferred.setChecked(bool(link.preferred if link else False));active=QCheckBox("Active");active.setChecked(bool(link.active if link else True))
    if link:
        i=sup.findData(link.supplier_id);sup.setCurrentIndex(i if i>=0 else 0);i=prod.findData(link.product_id);prod.setCurrentIndex(i if i>=0 else 0)
    for label,w in [("Supplier",sup),("Product",prod),("Vendor SKU",vendor),("Unit Cost",cost),("Case Pack",case),("Minimum Qty",minimum),("Lead Days (override)",lead),("",preferred),("",active)]:f.addRow(label,w)
    outer.addLayout(_action_row(_btn("Cancel",d.reject),_btn("Save Link",d.accept,'primary')))
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:
        y=s.get(SupplierProduct,link_id) if link_id else SupplierProduct();y.supplier_id=sup.currentData();y.product_id=prod.currentData();y.supplier_sku=vendor.text().strip();y.unit_cost=cost.value();y.case_pack=case.value();y.minimum_quantity=minimum.value();y.lead_time_days=lead.value();y.preferred=preferred.isChecked();y.active=active.isChecked();y.updated_at=datetime.now();s.add(y);s.flush()
        p=s.get(Product,y.product_id)
        if p and y.preferred:
            p.preferred_supplier_id=y.supplier_id;p.vendor_sku=y.supplier_sku
            if y.unit_cost>0:p.last_cost=y.unit_cost
        s.add(Audit(employee_id=self.e.id,action="SUPPLIER_PRODUCT",details=f"Supplier-product link #{y.id}"));s.commit()
    self.v2130_refresh_supply_chain()




def v2131_edit_product(self,*_):
    pid=_selected_id(self.v2130_inv_table,0) if hasattr(self,"v2130_inv_table") else None
    if pid is None:QMessageBox.information(self,"Inventory","Select a product first.");return
    editor=getattr(self,"v24_old_edit_product",None)
    if not callable(editor):QMessageBox.warning(self,"Inventory","The full product editor is unavailable in this session.");return
    editor(pid)
    self.v2130_refresh_supply_chain()


def v2131_toggle_product(self):
    if str(getattr(self.e,"role","")) not in MANAGER_ROLES:QMessageBox.warning(self,"Access Required","Manager-level access is required for this lifecycle action.");return
    pid=_selected_id(self.v2130_inv_table,0) if hasattr(self,"v2130_inv_table") else None
    if pid is None:QMessageBox.information(self,"Inventory","Select a product first.");return
    with Session() as s:
        p=s.get(Product,pid)
        if not p:return
        p.active=not bool(p.active)
        prof=s.query(ProductProfile).filter_by(product_id=pid).first()
        if prof:prof.active=p.active
        meta=s.query(ProductMeta).filter_by(product_id=pid).first()
        if meta:meta.active=p.active
        state="restored" if p.active else "archived"
        s.add(Audit(employee_id=self.e.id,action="PRODUCT_STATUS",details=f"{p.sku} {state}"));s.commit()
    self.v2130_refresh_supply_chain()


def v2131_delete_product(self):
    if str(getattr(self.e,"role","")) not in MANAGER_ROLES:QMessageBox.warning(self,"Access Required","Manager-level access is required for this lifecycle action.");return
    pid=_selected_id(self.v2130_inv_table,0) if hasattr(self,"v2130_inv_table") else None
    if pid is None:QMessageBox.information(self,"Inventory","Select a product first.");return
    with Session() as s:
        p=s.get(Product,pid)
        if not p:return
        name=f"{p.sku} — {p.name}";deps=_product_delete_dependencies(s,pid);qty=int(p.quantity or 0)
    if qty:deps["units on hand"]=abs(qty)
    if deps:
        detail="\n".join(f"• {k}: {v}" for k,v in deps.items())
        QMessageBox.warning(self,"Delete Product",f"{name} cannot be permanently deleted because it has inventory/history that must remain intact:\n\n{detail}\n\nUse Archive / Restore to remove it from active inventory. Clear stock and dependent draft records first if this was created by mistake.")
        return
    if not _typed_delete(self,"Delete Product",f"Permanently delete {name}? This removes its profile, image and supplier links and cannot be undone."):return
    with Session() as s:
        ok,reason=_delete_unused_product_record(s,pid)
        if not ok:QMessageBox.warning(self,"Delete Product",reason);return
        s.add(Audit(employee_id=self.e.id,action="PRODUCT_DELETE",details=f"Permanently deleted product #{pid} {name}"));s.commit()
    self.v2130_refresh_supply_chain()


def v2131_delete_supplier(self):
    if str(getattr(self.e,"role","")) not in MANAGER_ROLES:QMessageBox.warning(self,"Access Required","Manager-level access is required for this lifecycle action.");return
    sid=_selected_id(self.v2130_suppliers,0) if hasattr(self,"v2130_suppliers") else None
    if sid is None:QMessageBox.information(self,"Suppliers","Select a supplier first.");return
    with Session() as s:
        supplier=s.get(Supplier,sid)
        if not supplier:return
        name=supplier.name;deps=_supplier_delete_dependencies(s,sid)
    if deps:
        detail="\n".join(f"• {k}: {v}" for k,v in deps.items())
        QMessageBox.warning(self,"Delete Supplier",f"{name} has historical records that must be preserved:\n\n{detail}\n\nUse Enable / Disable to retire this supplier instead.")
        return
    if not _typed_delete(self,"Delete Supplier",f"Permanently delete supplier {name}? Product links to this supplier will be cleared."):return
    with Session() as s:
        ok,reason=_delete_unused_supplier_record(s,sid)
        if not ok:QMessageBox.warning(self,"Delete Supplier",reason);return
        s.add(Audit(employee_id=self.e.id,action="SUPPLIER_DELETE",details=f"Permanently deleted supplier #{sid} {name}"));s.commit()
    self.v2130_refresh_supply_chain()


def v2131_unlink_supplier_product(self):
    if str(getattr(self.e,"role","")) not in MANAGER_ROLES:QMessageBox.warning(self,"Access Required","Manager-level access is required for this lifecycle action.");return
    link_id=_selected_id(self.v2130_supplier_products,0) if hasattr(self,"v2130_supplier_products") else None
    if link_id is None:QMessageBox.information(self,"Supplier Catalog","Select a supplier-product link first.");return
    with Session() as s:
        link=s.get(SupplierProduct,link_id)
        if not link:return
        supplier=s.get(Supplier,link.supplier_id);product=s.get(Product,link.product_id)
        label=f"{supplier.name if supplier else link.supplier_id} ↔ {product.sku if product else link.product_id}"
    if QMessageBox.question(self,"Unlink Supplier Product",f"Remove supplier relationship {label}?\n\nThis does not delete the supplier or product.")!=QMessageBox.Yes:return
    with Session() as s:
        if not _unlink_supplier_product_record(s,link_id):return
        s.add(Audit(employee_id=self.e.id,action="SUPPLIER_PRODUCT_UNLINK",details=f"Unlinked relationship #{link_id} {label}"));s.commit()
    self.v2130_refresh_supply_chain()


def v2131_delete_draft_po(self):
    if str(getattr(self.e,"role","")) not in MANAGER_ROLES:QMessageBox.warning(self,"Access Required","Manager-level access is required for this lifecycle action.");return
    poid=_selected_po(self)
    if poid is None:QMessageBox.information(self,"Purchasing","Select a purchase order first.");return
    with Session() as s:
        po=s.get(PurchaseOrder,poid)
        if not po:return
        label=po.po_number or f"#{po.id}";status=po.status
    if str(status or "").upper()!="DRAFT":
        QMessageBox.warning(self,"Delete Purchase Order",f"{label} is {status}. Only unsubmitted DRAFT orders can be permanently deleted. Use Cancel to preserve the audit trail for submitted orders.")
        return
    if not _typed_delete(self,"Delete Draft Purchase Order",f"Permanently delete {label} and all of its unreceived lines?"):return
    with Session() as s:
        ok,reason=_delete_draft_po_record(s,poid)
        if not ok:QMessageBox.warning(self,"Delete Purchase Order",reason);return
        s.add(Audit(employee_id=self.e.id,action="PO_DELETE_DRAFT",details=f"Permanently deleted draft {label}"));s.commit()
    self.v2130_refresh_supply_chain()


def v2131_delete_livestock(self):
    if str(getattr(self.e,"role","")) not in MANAGER_ROLES:QMessageBox.warning(self,"Access Required","Manager-level access is required for this lifecycle action.");return
    lid=_selected_id(self.v2130_livestock,0) if hasattr(self,"v2130_livestock") else None
    if lid is None and hasattr(self,"v2130_quarantine"):lid=_selected_id(self.v2130_quarantine,0)
    if lid is None:QMessageBox.information(self,"Live Stock","Select a livestock record first.");return
    with Session() as s:
        live=s.get(Livestock,lid)
        if not live:return
        label=f"{live.tag} — {live.name}";status=live.status
    if status in {"Sold","Deceased"}:
        QMessageBox.warning(self,"Delete Live Stock",f"{label} is part of disposition history ({status}) and cannot be deleted. Historical livestock records are intentionally retained.")
        return
    if not _typed_delete(self,"Delete Mistaken Live Stock Record",f"Permanently delete {label}? Use this only for duplicate or mistaken intake records."):return
    with Session() as s:
        live=s.get(Livestock,lid)
        if not live:return
        s.delete(live);s.add(Audit(employee_id=self.e.id,action="LIVESTOCK_DELETE",details=f"Deleted mistaken livestock record #{lid} {label}"));s.commit()
    self.v2130_refresh_supply_chain()


def v2130_edit_inventory_profile(self,*_):
    pid=_selected_id(self.v2130_inv_table,0) if hasattr(self,"v2130_inv_table") else None
    if pid is None:QMessageBox.information(self,"Inventory","Select a product first.");return
    with Session() as s:p=s.get(Product,pid);suppliers=s.query(Supplier).filter_by(active=True).order_by(Supplier.name).all()
    if not p:return
    d,outer,f=_dialog_shell(self,"Inventory Profile",640);title=QLabel(f"{p.sku} — {p.name}");title.setStyleSheet("font-size:16px;font-weight:800");outer.insertWidget(1,title)
    sup=QComboBox();sup.addItem("Unassigned",None)
    for x in suppliers:sup.addItem(x.name,x.id)
    idx=sup.findData(p.preferred_supplier_id);sup.setCurrentIndex(idx if idx>=0 else 0);vendor=QLineEdit(p.vendor_sku or "");loc=QLineEdit(p.stock_location or "");binx=QLineEdit(p.bin_location or "");safety=QSpinBox();safety.setRange(0,1000000);safety.setValue(int(p.safety_stock or 0));reorder=QSpinBox();reorder.setRange(0,1000000);reorder.setValue(int(p.reorder_point or 0));maxs=QSpinBox();maxs.setRange(0,1000000);maxs.setValue(int(p.max_stock or 0));avg=QDoubleSpinBox();avg.setRange(0,999999);avg.setDecimals(4);avg.setPrefix("$");avg.setValue(float(p.average_cost or p.cost or 0));last=QDoubleSpinBox();last.setRange(0,999999);last.setDecimals(4);last.setPrefix("$");last.setValue(float(p.last_cost or p.cost or 0));active=QCheckBox("Active catalog item");active.setChecked(bool(p.active))
    for label,w in [("Preferred Supplier",sup),("Vendor SKU",vendor),("Stock Location",loc),("Bin / Shelf",binx),("Safety Stock",safety),("Reorder Point",reorder),("Target / Max Stock",maxs),("Average Cost",avg),("Last Cost",last),("",active)]:f.addRow(label,w)
    outer.addLayout(_action_row(_btn("Cancel",d.reject),_btn("Save Inventory Profile",d.accept,'primary')))
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:
        y=s.get(Product,pid);y.preferred_supplier_id=sup.currentData();y.vendor_sku=vendor.text().strip();y.stock_location=loc.text().strip();y.bin_location=binx.text().strip();y.safety_stock=safety.value();y.reorder_point=reorder.value();y.max_stock=maxs.value();y.average_cost=avg.value();y.last_cost=last.value();y.active=active.isChecked();s.add(Audit(employee_id=self.e.id,action="INVENTORY_PROFILE",details=f"Updated inventory planning for {y.sku}"));s.commit()
    self.v2130_refresh_supply_chain()


def v2130_cycle_count(self):
    pid=_selected_id(self.v2130_inv_table,0) if hasattr(self,"v2130_inv_table") else None
    if pid is None:QMessageBox.information(self,"Cycle Count","Select a product from Stock Overview first.");return
    with Session() as s:p=s.get(Product,pid)
    if not p:return
    d,outer,f=_dialog_shell(self,"Cycle Count",520);expected=QLabel(str(p.quantity));counted=QSpinBox();counted.setRange(0,1000000);counted.setValue(p.quantity);reason=QComboBox();reason.addItems(["Cycle Count","Full Inventory","Receiving Verification","Damage Review","Manager Audit"]);notes=QLineEdit();f.addRow("Product",QLabel(f"{p.sku} — {p.name}"));f.addRow("System Quantity",expected);f.addRow("Counted Quantity",counted);f.addRow("Reason",reason);f.addRow("Notes",notes);outer.addLayout(_action_row(_btn("Cancel",d.reject),_btn("Post Count",d.accept,'primary')))
    if d.exec()!=QDialog.Accepted:return
    variance=counted.value()-p.quantity
    with Session() as s:
        y=s.get(Product,pid);old=y.quantity;y.quantity=counted.value();s.add(InventoryCount(product_id=pid,employee_id=self.e.id,expected_quantity=old,counted_quantity=counted.value(),variance=variance,reason=reason.currentText(),notes=notes.text().strip()))
        if variance:s.add(StockAdjustment(product_id=pid,employee_id=self.e.id,change=variance,reason="Cycle Count Adjustment",notes=f"{reason.currentText()}: {notes.text().strip()}"))
        s.add(Audit(employee_id=self.e.id,action="CYCLE_COUNT",details=f"{y.sku}: expected {old}, counted {counted.value()}, variance {variance:+d}"));s.commit()
    self.v2130_refresh_supply_chain()


def v2130_adjust_stock(self):
    pid=_selected_id(self.v2130_inv_table,0) if hasattr(self,"v2130_inv_table") else None
    if pid is None:QMessageBox.information(self,"Inventory","Select a product first.");return
    with Session() as s:p=s.get(Product,pid)
    if not p:return
    d,outer,f=_dialog_shell(self,"Adjust Inventory",540);current=QLabel(f"{p.sku} — {p.name} • Current: {p.quantity}");outer.insertWidget(1,current);change=QSpinBox();change.setRange(-100000,100000);reason=QComboBox();reason.addItems(["Receiving Correction","Damage / Loss","Store Use","Transfer In","Transfer Out","Manual Correction","Other"]);notes=QLineEdit();f.addRow("Quantity Change",change);f.addRow("Reason",reason);f.addRow("Notes",notes);outer.addLayout(_action_row(_btn("Cancel",d.reject),_btn("Apply Adjustment",d.accept,'primary')))
    if d.exec()!=QDialog.Accepted:return
    if change.value()==0:return
    if p.quantity+change.value()<0:QMessageBox.warning(self,"Inventory","This adjustment would make inventory negative.");return
    with Session() as s:
        y=s.get(Product,pid);y.quantity+=change.value();s.add(StockAdjustment(product_id=pid,employee_id=self.e.id,change=change.value(),reason=reason.currentText(),notes=notes.text().strip()));s.add(Audit(employee_id=self.e.id,action="STOCK_ADJUST",details=f"{y.sku} {change.value():+d} / {reason.currentText()}"));s.commit()
    self.v2130_refresh_supply_chain()


def _create_po(s,supplier,items,employee_id,status="DRAFT",notes=""):
    po=PurchaseOrder(supplier=supplier.name,supplier_id=supplier.id,status=status,created_by_id=employee_id,notes=notes,updated_at=datetime.now());s.add(po);s.flush();po.po_number=f"PO-{datetime.now():%Y%m%d}-{po.id:05d}"
    subtotal=0.0
    for product,qty,cost in items:
        line=PurchaseItem(po_id=po.id,product_id=product.id,quantity=int(qty),received_quantity=0,unit_cost=float(cost),vendor_sku=product.vendor_sku or "");s.add(line);subtotal+=int(qty)*float(cost)
    po.subtotal=subtotal;po.total=subtotal;s.flush();return po


def v2130_build_smart_pos(self):
    with Session() as s:
        products=s.query(Product).filter_by(active=True).all();suppliers={x.id:x for x in s.query(Supplier).filter_by(active=True).all()};onorder=_on_order_map(s);sold=_sales_30_map(s);reserved=_reserved_map(s);groups={}
        for p in products:
            sup=suppliers.get(p.preferred_supplier_id);lead=int(sup.lead_time_days if sup else 7);target=_target_qty(p,sold.get(p.id,0),lead);available=int(p.quantity or 0)-reserved.get(p.id,0);need=max(0,target-(available+onorder.get(p.id,0)))
            if need<=0:continue
            if not sup:continue
            cost=float(p.last_cost or p.cost or 0);groups.setdefault(sup.id,[]).append((p,need,cost))
        if not groups:QMessageBox.information(self,"Smart Purchasing","No reorder items have an active preferred supplier. Assign suppliers from Inventory Profile or Supplier Catalog first.");return
        summary=[];created=[]
        for sid,items in groups.items():
            sup=suppliers[sid];value=sum(q*c for _,q,c in items);summary.append(f"{sup.name}: {len(items)} items / {_money(value)}")
        if QMessageBox.question(self,"Build Smart Purchase Orders","Create one draft PO per preferred supplier?\n\n"+"\n".join(summary))!=QMessageBox.Yes:return
        for sid,items in groups.items():created.append(_create_po(s,suppliers[sid],items,self.e.id))
        s.add(Audit(employee_id=self.e.id,action="SMART_PO_BUILD",details=f"Created {len(created)} supplier POs"));s.commit();ids=[x.po_number for x in created]
    self.v2130_refresh_supply_chain();QMessageBox.information(self,"Smart Purchasing","Created:\n"+"\n".join(ids))


def v2130_create_manual_po(self):
    with Session() as s:suppliers=s.query(Supplier).filter_by(active=True).order_by(Supplier.name).all()
    if not suppliers:QMessageBox.warning(self,"Purchasing","Create an active supplier first.");return
    d,outer,f=_dialog_shell(self,"Create Purchase Order",560);sup=QComboBox()
    for x in suppliers:sup.addItem(x.name,x.id)
    expected=QDateEdit();expected.setCalendarPopup(True);expected.setDate(QDate.currentDate().addDays(7));notes=QTextEdit();notes.setMaximumHeight(80);f.addRow("Supplier",sup);f.addRow("Expected Date",expected);f.addRow("Notes",notes);outer.addLayout(_action_row(_btn("Cancel",d.reject),_btn("Create Draft PO",d.accept,'primary')))
    if d.exec()!=QDialog.Accepted:return
    with Session() as s:
        supplier=s.get(Supplier,sup.currentData());po=_create_po(s,supplier,[],self.e.id,notes=notes.toPlainText().strip());po.expected_at=datetime(expected.date().year(),expected.date().month(),expected.date().day());s.add(Audit(employee_id=self.e.id,action="PO_CREATE",details=f"Created {po.po_number} for {supplier.name}"));s.commit();poid=po.id
    self.v2130_refresh_supply_chain();self.v2130_edit_po_by_id(poid)


def v2130_edit_po(self,*_):
    poid=_selected_id(self.v2130_po_table,0) if hasattr(self,"v2130_po_table") else None
    if poid is None:QMessageBox.information(self,"Purchasing","Select a purchase order first.");return
    self.v2130_edit_po_by_id(poid)


def v2130_edit_po_by_id(self,poid):
    with Session() as s:po=s.get(PurchaseOrder,poid);suppliers=s.query(Supplier).order_by(Supplier.name).all();products=s.query(Product).filter_by(active=True).order_by(Product.name).all();items=s.query(PurchaseItem).filter_by(po_id=poid).all()
    if not po:return
    d=QDialog(self);d.setWindowTitle(f"Purchase Order — {po.po_number or '#'+str(po.id)}");d.setSizeGripEnabled(True);_fit_dialog_to_screen(d,self,1000,700);d.setStyleSheet(self.styleSheet());outer=QVBoxLayout(d)
    header=QLabel(f"{po.po_number or '#'+str(po.id)}  •  {po.supplier}  •  {po.status}");header.setStyleSheet("font-size:22px;font-weight:900");outer.addWidget(header)
    form=QGridLayout();supplier=QComboBox();
    for x in suppliers:supplier.addItem(x.name,x.id)
    idx=supplier.findData(po.supplier_id);supplier.setCurrentIndex(idx if idx>=0 else 0);expected=QDateEdit();expected.setCalendarPopup(True);expected.setDate(QDate(po.expected_at.year,po.expected_at.month,po.expected_at.day) if po.expected_at else QDate.currentDate().addDays(7));ref=QLineEdit(po.vendor_reference or "");freight=QDoubleSpinBox();freight.setRange(0,999999);freight.setPrefix("$");freight.setValue(float(po.freight or 0));tax=QDoubleSpinBox();tax.setRange(0,999999);tax.setPrefix("$");tax.setValue(float(po.tax or 0));discount=QDoubleSpinBox();discount.setRange(0,999999);discount.setPrefix("$");discount.setValue(float(po.discount or 0));notes=QLineEdit(po.notes or "")
    for col,(lab,wid) in enumerate([("Supplier",supplier),("Expected",expected),("Vendor Ref",ref),("Freight",freight),("Tax",tax),("Discount",discount)]):form.addWidget(QLabel(lab),0,col);form.addWidget(wid,1,col)
    form.addWidget(QLabel("Notes"),2,0);form.addWidget(notes,2,1,1,5);outer.addLayout(form)
    table=QTableWidget(0,8);table.setHorizontalHeaderLabels(["SKU","Product","Vendor SKU","Ordered","Received","Backorder","Unit Cost","Extended"]);table.setSelectionBehavior(QAbstractItemView.SelectRows);table.setSelectionMode(QAbstractItemView.SingleSelection);table.setEditTriggers(QAbstractItemView.NoEditTriggers);table.verticalHeader().setVisible(False);table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents);table.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch);outer.addWidget(table,1)
    def populate():
        with Session() as ss:rows=ss.query(PurchaseItem).filter_by(po_id=poid).all();table.setRowCount(len(rows))
        for r,it in enumerate(rows):
            with Session() as ss:p=ss.get(Product,it.product_id)
            vals=[p.sku if p else it.product_id,p.name if p else "Missing product",it.vendor_sku or (p.vendor_sku if p else ""),it.quantity,it.received_quantity,max(0,it.quantity-it.received_quantity),_money(it.unit_cost),_money(it.quantity*it.unit_cost)]
            for c,val in enumerate(vals):_set_item(table,r,c,val,it.id if c==0 else None)
    def recalc_po():
        with Session() as ss:
            y=ss.get(PurchaseOrder,poid);lines=ss.query(PurchaseItem).filter_by(po_id=poid).all();y.subtotal=sum(float(x.quantity or 0)*float(x.unit_cost or 0) for x in lines);y.total=max(0,float(y.subtotal or 0)+float(y.freight or 0)+float(y.tax or 0)-float(y.discount or 0));y.updated_at=datetime.now();ss.commit()
    populate();actions=QHBoxLayout()
    def add_line():
        pd,pouter,pf=_dialog_shell(d,"Add PO Line",560);combo=QComboBox();
        for p in products:combo.addItem(f"{p.sku} — {p.name}",p.id)
        qty=QSpinBox();qty.setRange(1,100000);cost=QDoubleSpinBox();cost.setRange(0,999999);cost.setDecimals(4);cost.setPrefix("$")
        def sync():
            with Session() as ss:p=ss.get(Product,combo.currentData());cost.setValue(float(p.last_cost or p.cost or 0) if p else 0)
        combo.currentIndexChanged.connect(sync);sync();pf.addRow("Product",combo);pf.addRow("Quantity",qty);pf.addRow("Unit Cost",cost);ok=QPushButton("Add Line");ok.setObjectName("primary");ok.clicked.connect(pd.accept);pouter.addWidget(ok)
        if pd.exec()!=QDialog.Accepted:return
        with Session() as ss:
            p=ss.get(Product,combo.currentData());ss.add(PurchaseItem(po_id=poid,product_id=p.id,quantity=qty.value(),received_quantity=0,unit_cost=cost.value(),vendor_sku=p.vendor_sku or ""));ss.commit()
        recalc_po();populate()
    def edit_line():
        iid=_selected_id(table,0)
        if iid is None:return
        with Session() as ss:it=ss.get(PurchaseItem,iid);p=ss.get(Product,it.product_id) if it else None
        if not it:return
        pd,pouter,pf=_dialog_shell(d,"Edit PO Line",560);qty=QSpinBox();qty.setRange(max(1,int(it.received_quantity or 0)),100000);qty.setValue(it.quantity);cost=QDoubleSpinBox();cost.setRange(0,999999);cost.setDecimals(4);cost.setPrefix("$");cost.setValue(it.unit_cost);pf.addRow("Product",QLabel(p.name if p else str(it.product_id)));pf.addRow("Quantity",qty);pf.addRow("Unit Cost",cost);ok=QPushButton("Save Line");ok.setObjectName("primary");ok.clicked.connect(pd.accept);pouter.addWidget(ok)
        if pd.exec()!=QDialog.Accepted:return
        with Session() as ss:y=ss.get(PurchaseItem,iid);y.quantity=qty.value();y.unit_cost=cost.value();ss.commit()
        recalc_po();populate()
    def remove_line():
        iid=_selected_id(table,0)
        if iid is None:return
        with Session() as ss:y=ss.get(PurchaseItem,iid)
        if y and int(y.received_quantity or 0)>0:QMessageBox.warning(d,"Purchase Order","A line with received units cannot be removed.");return
        if QMessageBox.question(d,"Remove PO Line","Remove the selected line?")!=QMessageBox.Yes:return
        with Session() as ss:y=ss.get(PurchaseItem,iid);ss.delete(y);ss.commit()
        recalc_po();populate()
    actions.addWidget(_btn("+ Add Line",add_line,'primary'));actions.addWidget(_btn("Edit Line",edit_line));actions.addWidget(_btn("Remove Line",remove_line,'danger'));actions.addStretch();outer.addLayout(actions)
    foot=QHBoxLayout();foot.addStretch();cancel=_btn("Close",d.reject);save=_btn("Save PO",d.accept,'primary');foot.addWidget(cancel);foot.addWidget(save);outer.addLayout(foot)
    if d.exec()==QDialog.Accepted:
        with Session() as s:
            y=s.get(PurchaseOrder,poid);suprow=s.get(Supplier,supplier.currentData());y.supplier_id=supplier.currentData();y.supplier=suprow.name if suprow else y.supplier;y.expected_at=datetime(expected.date().year(),expected.date().month(),expected.date().day());y.vendor_reference=ref.text().strip();y.freight=freight.value();y.tax=tax.value();y.discount=discount.value();y.notes=notes.text().strip();lines=s.query(PurchaseItem).filter_by(po_id=poid).all();y.subtotal=sum(x.quantity*x.unit_cost for x in lines);y.total=max(0,y.subtotal+y.freight+y.tax-y.discount);y.updated_at=datetime.now();s.add(Audit(employee_id=self.e.id,action="PO_EDIT",details=f"Updated {y.po_number or '#'+str(y.id)}"));s.commit()
    self.v2130_refresh_supply_chain()


def _selected_po(self):
    return _selected_id(self.v2130_po_table,0) if hasattr(self,"v2130_po_table") else None


def v2130_approve_po(self):
    poid=_selected_po(self)
    if poid is None:return
    if str(self.e.role) not in MANAGER_ROLES:QMessageBox.warning(self,"Purchasing","Manager-level access is required to approve purchase orders.");return
    with Session() as s:
        po=s.get(PurchaseOrder,poid);items=s.query(PurchaseItem).filter_by(po_id=poid).all()
        if not po or po.status in {"RECEIVED","CANCELLED"}:return
        if not items:QMessageBox.warning(self,"Purchasing","Add at least one line item before approval.");return
        po.status="APPROVED";po.approved_by_id=self.e.id;po.approved_at=datetime.now();po.updated_at=datetime.now();s.add(Audit(employee_id=self.e.id,action="PO_APPROVE",details=f"Approved {po.po_number}"));s.commit()
    self.v2130_refresh_supply_chain()


def v2130_mark_ordered(self):
    poid=_selected_po(self)
    if poid is None:return
    with Session() as s:
        po=s.get(PurchaseOrder,poid)
        if not po or po.status in {"RECEIVED","CANCELLED"}:return
        if po.status=="DRAFT":
            po.status="PENDING APPROVAL";s.add(Audit(employee_id=self.e.id,action="PO_STATUS",details=f"{po.po_number} submitted for approval"));s.commit();QMessageBox.information(self,"Purchasing","Draft PO was submitted for approval. Approve it before marking it ordered.");self.v2130_refresh_supply_chain();return
        if po.status=="PENDING APPROVAL":QMessageBox.warning(self,"Purchasing","Approve this PO before ordering.");return
        po.status="ORDERED";po.ordered_at=datetime.now();po.updated_at=datetime.now();s.add(Audit(employee_id=self.e.id,action="PO_ORDERED",details=f"Ordered {po.po_number}"));s.commit()
    self.v2130_refresh_supply_chain()


def v2130_cancel_po(self):
    poid=_selected_po(self)
    if poid is None:return
    with Session() as s:po=s.get(PurchaseOrder,poid);ordered,received,pct=_po_progress(s,poid)
    if not po or po.status=="RECEIVED":return
    if received>0:QMessageBox.warning(self,"Purchasing","A partially received PO cannot be cancelled. Close the backorder by editing ordered quantities or complete receiving.");return
    if QMessageBox.question(self,"Cancel Purchase Order",f"Cancel {po.po_number or '#'+str(poid)}?")!=QMessageBox.Yes:return
    with Session() as s:po=s.get(PurchaseOrder,poid);po.status="CANCELLED";po.updated_at=datetime.now();s.add(Audit(employee_id=self.e.id,action="PO_CANCEL",details=f"Cancelled {po.po_number}"));s.commit()
    self.v2130_refresh_supply_chain()


def v2130_receive_po(self):
    poid=_selected_po(self)
    if poid is None:QMessageBox.information(self,"Receiving","Select a purchase order first.");return
    with Session() as s:po=s.get(PurchaseOrder,poid);items=s.query(PurchaseItem).filter_by(po_id=poid).all();products={p.id:p for p in s.query(Product).all()}
    if not po or po.status in {"DRAFT","PENDING APPROVAL","CANCELLED","RECEIVED"}:QMessageBox.warning(self,"Receiving","The PO must be approved/ordered and not already closed before receiving.");return
    remaining=[x for x in items if int(x.quantity or 0)>int(x.received_quantity or 0)]
    if not remaining:QMessageBox.information(self,"Receiving","There are no remaining quantities on this PO.");return
    d=QDialog(self);d.setWindowTitle(f"Receive {po.po_number or '#'+str(poid)}");d.setSizeGripEnabled(True);_fit_dialog_to_screen(d,self,850,620);d.setStyleSheet(self.styleSheet());v=QVBoxLayout(d);v.addWidget(QLabel("Enter the quantities physically received. Unreceived quantities remain as backorders."));table=QTableWidget(len(remaining),7);table.setHorizontalHeaderLabels(["SKU","Product","Ordered","Previously Received","Remaining","Receive Now","Damaged"]);table.verticalHeader().setVisible(False);table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents);table.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch);spins=[]
    for r,it in enumerate(remaining):
        p=products.get(it.product_id);rem=max(0,it.quantity-it.received_quantity)
        for c,val in enumerate([p.sku if p else it.product_id,p.name if p else "Missing",it.quantity,it.received_quantity,rem]):table.setItem(r,c,QTableWidgetItem(str(val)))
        good=QSpinBox();good.setRange(0,rem);good.setValue(rem);bad=QSpinBox();bad.setRange(0,rem);bad.setValue(0);table.setCellWidget(r,5,good);table.setCellWidget(r,6,bad);spins.append((it.id,good,bad,rem))
    v.addWidget(table,1);form=QFormLayout();slip=QLineEdit();receipt_notes=QLineEdit();form.addRow("Packing Slip / Receipt #",slip);form.addRow("Receiving Notes",receipt_notes);v.addLayout(form);v.addLayout(_action_row(_btn("Cancel",d.reject),_btn("Post Receipt",d.accept,'primary')))
    if d.exec()!=QDialog.Accepted:return
    if sum(g.value()+b.value() for _,g,b,_ in spins)<=0:QMessageBox.warning(self,"Receiving","Enter at least one received or damaged unit.");return
    for _,g,b,rem in spins:
        if g.value()+b.value()>rem:QMessageBox.warning(self,"Receiving","Good + damaged units cannot exceed the remaining quantity.");return
    with Session() as s:
        po=s.get(PurchaseOrder,poid);receipt=PurchaseReceipt(po_id=poid,receipt_number=f"RCV-{datetime.now():%Y%m%d%H%M%S}",packing_slip=slip.text().strip(),received_by_id=self.e.id,notes=receipt_notes.text().strip());s.add(receipt);s.flush()
        for iid,good,bad,rem in spins:
            if good.value()+bad.value()<=0:continue
            it=s.get(PurchaseItem,iid);p=s.get(Product,it.product_id);total_received=good.value()+bad.value();it.received_quantity=int(it.received_quantity or 0)+total_received
            s.add(PurchaseReceiptItem(receipt_id=receipt.id,purchase_item_id=it.id,product_id=it.product_id,quantity_received=good.value(),quantity_damaged=bad.value(),unit_cost=it.unit_cost,notes=receipt_notes.text().strip()))
            if p and good.value()>0:
                old_qty=int(p.quantity or 0);old_avg=float(p.average_cost or p.cost or 0);new_qty=old_qty+good.value();p.quantity=new_qty;p.last_cost=it.unit_cost;p.cost=it.unit_cost if old_qty<=0 else p.cost;p.average_cost=((old_avg*old_qty)+(it.unit_cost*good.value()))/new_qty if new_qty>0 else it.unit_cost;p.last_received_at=datetime.now();s.add(StockAdjustment(product_id=p.id,employee_id=self.e.id,change=good.value(),reason="Purchase Order Receiving",notes=f"{po.po_number} / {receipt.receipt_number}"))
            if p and bad.value()>0:s.add(Audit(employee_id=self.e.id,action="RECEIVING_DAMAGE",details=f"{po.po_number} {p.sku}: {bad.value()} damaged"))
        ordered,received,pct=_po_progress(s,poid);po.status="RECEIVED" if received>=ordered and ordered>0 else "PARTIAL";po.received_at=datetime.now() if po.status=="RECEIVED" else None;po.updated_at=datetime.now();s.add(Audit(employee_id=self.e.id,action="PO_RECEIVE",details=f"{po.po_number} receipt {receipt.receipt_number}: {pct}% complete"));s.commit()
    self.v2130_refresh_supply_chain()


def _livestock_dialog(self,lid=None):
    with Session() as s:x=s.get(Livestock,lid) if lid else None;suppliers=s.query(Supplier).filter_by(active=True).order_by(Supplier.name).all();tanks=s.query(Tank).filter_by(active=True).order_by(Tank.name).all()

    # v2.14.0: This is intentionally NOT built with _dialog_shell().  The
    # livestock editor is much taller than the other retail dialogs and Windows
    # display scaling could push its Save button below the usable desktop.  Keep
    # the action footer fixed and scroll only the form body.
    d=QDialog(self);d.setWindowTitle("Edit Live Stock" if x else "Livestock Intake");d.setStyleSheet(self.styleSheet())
    fit_dialog_to_screen(d,self,780,760,minimum_width=360,minimum_height=360)
    outer=QVBoxLayout(d);outer.setContentsMargins(22,18,22,16);outer.setSpacing(12)
    heading=QLabel("Edit Live Stock" if x else "Livestock Intake");heading.setStyleSheet("font-size:21px;font-weight:900");outer.addWidget(heading)
    helper=QLabel("Update livestock identity, care status, quarantine, pricing and disposition. Scroll the form as needed; Save and Cancel always remain visible.");helper.setWordWrap(True);helper.setObjectName("subtitle");outer.addWidget(helper)
    scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(QFrame.NoFrame);scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    body=QWidget();f=QFormLayout(body);f.setContentsMargins(2,4,10,8);f.setSpacing(10);f.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    scroll.setWidget(body);outer.addWidget(scroll,1)
    tag=QLineEdit(x.tag if x else "");name=QLineEdit(x.name if x else "");species=QLineEdit(x.species if x else "");supplier=QComboBox();supplier.addItem("Unassigned",None)
    for srow in suppliers:supplier.addItem(srow.name,srow.id)
    if x:
        idx=supplier.findData(x.supplier_id);supplier.setCurrentIndex(idx if idx>=0 else 0)
    reference=QLineEdit(x.vendor_reference if x else "");size=QLineEdit(x.size_label if x else "");sex=QComboBox();sex.addItems(["Unknown","Male","Female","Pair","Mixed"]);sex.setCurrentText(x.sex if x else "Unknown");qty=QSpinBox();qty.setRange(1,100000);qty.setValue(int(x.quantity if x else 1));cost=QDoubleSpinBox();cost.setRange(0,999999);cost.setPrefix("$");cost.setValue(float(x.cost if x else 0));price=QDoubleSpinBox();price.setRange(0,999999);price.setPrefix("$");price.setValue(float(x.price if x else 0));tank=QComboBox();tank.setEditable(True);tank.addItems([t.name for t in tanks]);tank.setCurrentText(x.tank if x else (tanks[0].name if tanks else ""));status=QComboBox();status.addItems(["Intake","Quarantine","Available","Display","Hold","Treatment","Sold","Deceased"]);status.setCurrentText(x.status if x else "Intake");health=QComboBox();health.addItems(["GOOD","OBSERVE","TREATMENT","CRITICAL"]);health.setCurrentText(x.health_status if x else "GOOD");accl=QComboBox();accl.addItems(["PENDING","IN PROGRESS","COMPLETE","FAILED"]);accl.setCurrentText(x.acclimation_status if x else "PENDING");acquired=QDateEdit();acquired.setCalendarPopup(True);acquired.setDate(QDate(x.acquired_at.year,x.acquired_at.month,x.acquired_at.day) if x and x.acquired_at else QDate.currentDate());qstart=QDateEdit();qstart.setCalendarPopup(True);qstart.setDate(QDate(x.quarantine_start.year,x.quarantine_start.month,x.quarantine_start.day) if x and x.quarantine_start else QDate.currentDate());qend=QDateEdit();qend.setCalendarPopup(True);qend.setDate(QDate(x.quarantine_end.year,x.quarantine_end.month,x.quarantine_end.day) if x and x.quarantine_end else QDate.currentDate().addDays(14));notes=QTextEdit(x.notes if x else "");notes.setMaximumHeight(90);reason=QLineEdit(x.disposition_reason if x else "")
    for label,wid in [("Tag / Lot ID",tag),("Common Name",name),("Species",species),("Supplier",supplier),("Vendor Ref",reference),("Size",size),("Sex",sex),("Quantity",qty),("Unit Cost",cost),("Retail Price",price),("Tank / Location",tank),("Status",status),("Health",health),("Acclimation",accl),("Acquired",acquired),("Quarantine Start",qstart),("Quarantine End",qend),("Notes",notes),("Disposition Reason",reason)]:f.addRow(label,wid)
    footer=QFrame();footer.setObjectName("command");footer_layout=QHBoxLayout(footer);footer_layout.setContentsMargins(10,8,10,8);footer_layout.addWidget(QLabel("Changes are saved to the live-stock record and audit history."));footer_layout.addStretch()
    cancel_btn=_btn("Cancel",d.reject);cancel_btn.setMinimumHeight(42);save_btn=_btn("Save Live Stock",d.accept,'primary');save_btn.setMinimumHeight(42);save_btn.setMinimumWidth(150);save_btn.setDefault(True)
    footer_layout.addWidget(cancel_btn);footer_layout.addWidget(save_btn);outer.addWidget(footer)
    if d.exec()!=QDialog.Accepted:return
    if not tag.text().strip() or not name.text().strip():QMessageBox.warning(self,"Live Stock","Tag and common name are required.");return
    with Session() as s:
        y=s.get(Livestock,lid) if lid else Livestock();y.tag=tag.text().strip();y.name=name.text().strip();y.species=species.text().strip();y.supplier_id=supplier.currentData();sr=s.get(Supplier,supplier.currentData()) if supplier.currentData() else None;y.supplier_name=sr.name if sr else "";y.vendor_reference=reference.text().strip();y.size_label=size.text().strip();y.sex=sex.currentText();y.quantity=qty.value();y.cost=cost.value();y.price=price.value();y.tank=tank.currentText().strip();y.status=status.currentText();y.health_status=health.currentText();y.acclimation_status=accl.currentText();y.acquired_at=datetime(acquired.date().year(),acquired.date().month(),acquired.date().day());y.quarantine_start=datetime(qstart.date().year(),qstart.date().month(),qstart.date().day()) if status.currentText() in {"Intake","Quarantine","Treatment"} else (y.quarantine_start if lid else None);y.quarantine_end=datetime(qend.date().year(),qend.date().month(),qend.date().day()) if y.quarantine_start else None;y.notes=notes.toPlainText().strip();y.disposition_reason=reason.text().strip();y.updated_at=datetime.now();s.add(y);s.flush();s.add(Audit(employee_id=self.e.id,action="LIVESTOCK_EDIT" if lid else "LIVESTOCK_INTAKE",details=f"{y.tag} {y.name} / {y.status} / {y.health_status}"));s.commit()
    self.v2130_refresh_supply_chain()


def v2130_add_livestock(self):_livestock_dialog(self,None)
def v2130_edit_livestock(self,*_):
    lid=_selected_id(self.v2130_livestock,0) if hasattr(self,"v2130_livestock") else None
    if lid is None and hasattr(self,"v2130_quarantine"):lid=_selected_id(self.v2130_quarantine,0)
    if lid is None:QMessageBox.information(self,"Live Stock","Select a livestock record first.");return
    _livestock_dialog(self,lid)


def v2130_change_livestock_status(self):
    lid=_selected_id(self.v2130_livestock,0) if hasattr(self,"v2130_livestock") else None
    if lid is None:return
    from PySide6.QtWidgets import QInputDialog
    status,ok=QInputDialog.getItem(self,"Live Stock Status","New status:",["Intake","Quarantine","Available","Display","Hold","Treatment","Sold","Deceased"],0,False)
    if not ok:return
    reason=""
    if status in {"Sold","Deceased"}:reason,ok=QInputDialog.getText(self,"Disposition","Disposition / reason:");
    if status in {"Sold","Deceased"} and not ok:return
    with Session() as s:y=s.get(Livestock,lid);y.status=status;y.disposition_reason=reason.strip() if status in {"Sold","Deceased"} else y.disposition_reason;y.updated_at=datetime.now();s.add(Audit(employee_id=self.e.id,action="LIVESTOCK_STATUS",details=f"{y.tag} -> {status}"));s.commit()
    self.v2130_refresh_supply_chain()


def v2130_edit_quarantine(self,*_):
    lid=_selected_id(self.v2130_quarantine,0) if hasattr(self,"v2130_quarantine") else None
    if lid is None:QMessageBox.information(self,"Quarantine","Select a quarantine record first.");return
    _livestock_dialog(self,lid)


def v2130_health_check(self):
    lid=_selected_id(self.v2130_livestock,0) if hasattr(self,"v2130_livestock") else None
    if lid is None:return
    from PySide6.QtWidgets import QInputDialog
    health,ok=QInputDialog.getItem(self,"Health Check","Health status:",["GOOD","OBSERVE","TREATMENT","CRITICAL"],0,False)
    if not ok:return
    notes,ok=QInputDialog.getText(self,"Health Check","Check notes:")
    if not ok:return
    with Session() as s:y=s.get(Livestock,lid);y.health_status=health;y.last_health_check=datetime.now();y.notes=((y.notes or "")+f"\n[{datetime.now():%Y-%m-%d %H:%M}] HEALTH {health}: {notes}").strip();y.updated_at=datetime.now();s.add(Audit(employee_id=self.e.id,action="LIVESTOCK_HEALTH",details=f"{y.tag}: {health} — {notes}"));s.commit()
    self.v2130_refresh_supply_chain()


def v2130_refresh_supply_chain(self,*_):
    try:
        with Session() as s:
            products=s.query(Product).all();suppliers=s.query(Supplier).all();supmap={x.id:x for x in suppliers};onorder=_on_order_map(s);sold30=_sales_30_map(s);reserved=_reserved_map(s)
            # Inventory KPIs + overview.
            if hasattr(self,"v2130_inv_table"):
                onhand=sum(int(p.quantity or 0) for p in products if bool(p.active));res=sum(reserved.get(p.id,0) for p in products);avail=sum(max(0,int(p.quantity or 0)-reserved.get(p.id,0)) for p in products if bool(p.active));incoming=sum(onorder.values());costv=sum(float(p.average_cost or p.cost or 0)*int(p.quantity or 0) for p in products if bool(p.active));risk=0;rows=[];q=self.v2130_inv_search.text().strip().lower();flt=self.v2130_inv_status.currentText()
                for p in products:
                    supplier=supmap.get(p.preferred_supplier_id);available=int(p.quantity or 0)-reserved.get(p.id,0);status=_status_label(p,onorder.get(p.id,0),available);risk+=status in {"LOW","CRITICAL","OUT"};text=f"{p.sku} {p.barcode} {p.name} {p.category} {supplier.name if supplier else ''} {p.vendor_sku} {p.stock_location} {p.bin_location}".lower()
                    if q and q not in text:continue
                    if flt=="Healthy" and status!="HEALTHY":continue
                    if flt=="Low / Critical" and status not in {"LOW","CRITICAL"}:continue
                    if flt=="Out of Stock" and status!="OUT":continue
                    if flt=="On Order" and onorder.get(p.id,0)<=0:continue
                    if flt=="Inactive" and status!="INACTIVE":continue
                    if flt!="Inactive" and flt!="All Status" and status=="INACTIVE":continue
                    lead=int(supplier.lead_time_days if supplier else 7);target=_target_qty(p,sold30.get(p.id,0),lead);margin=((p.price-(p.average_cost or p.cost))/p.price*100) if p.price else 0
                    rows.append((p,status,[p.sku,p.name,p.category,supplier.name if supplier else "Unassigned",f"{p.stock_location or '—'} / {p.bin_location or '—'}",p.quantity,reserved.get(p.id,0),available,onorder.get(p.id,0),p.safety_stock,target,_money(p.average_cost or p.cost),_money(p.price),f"{margin:.1f}%",status]))
                self.v2130_inv_onhand.setText(str(onhand));self.v2130_inv_available.setText(str(avail));self.v2130_inv_onorder.setText(str(incoming));self.v2130_inv_cost.setText(_money(costv));self.v2130_inv_risk.setText(str(risk));self.v2130_inv_table.setRowCount(len(rows))
                for r,(p,status,vals) in enumerate(rows):
                    for c,val in enumerate(vals):_set_item(self.v2130_inv_table,r,c,val,p.id if c==0 else None)
                # Replenishment table.
                rr=[]
                for p in products:
                    if not p.active:continue
                    supplier=supmap.get(p.preferred_supplier_id);lead=int(supplier.lead_time_days if supplier else 7);target=_target_qty(p,sold30.get(p.id,0),lead);available=int(p.quantity or 0)-reserved.get(p.id,0);suggest=max(0,target-(available+onorder.get(p.id,0)))
                    if suggest<=0:continue
                    priority="CRITICAL" if available<=0 else "HIGH" if available<=max(p.safety_stock,p.reorder_point) else "NORMAL";cost=float(p.last_cost or p.cost or 0);rr.append((0 if priority=="CRITICAL" else 1 if priority=="HIGH" else 2,p,[priority,p.sku,p.name,supplier.name if supplier else "UNASSIGNED",p.quantity,reserved.get(p.id,0),onorder.get(p.id,0),sold30.get(p.id,0),f"{sold30.get(p.id,0)/30:.2f}",lead,p.safety_stock,target,suggest,_money(suggest*cost)]))
                rr.sort(key=lambda x:(x[0],-x[2][-2]));self.v2130_replenishment.setRowCount(len(rr))
                for r,(_,p,vals) in enumerate(rr):
                    for c,val in enumerate(vals):_set_item(self.v2130_replenishment,r,c,val,p.id if c==1 else None)
                # Ledger and count history.
                ledger=s.query(StockAdjustment).order_by(StockAdjustment.id.desc()).limit(500).all();self.v2130_stock_ledger.setRowCount(len(ledger));running={p.id:int(p.quantity or 0) for p in products}
                for r,x in enumerate(ledger):
                    p=s.get(Product,x.product_id);balance=running.get(x.product_id,0);employee=""
                    if x.employee_id:
                        from .db import Employee
                        er=s.get(Employee,x.employee_id);employee=er.name if er else str(x.employee_id)
                    vals=[x.created_at.strftime("%Y-%m-%d %H:%M"),p.sku if p else x.product_id,p.name if p else "Missing",f"{x.change:+d}",balance,x.reason,employee,x.notes]
                    for c,val in enumerate(vals):_set_item(self.v2130_stock_ledger,r,c,val)
                    running[x.product_id]=balance-int(x.change or 0)
                counts=s.query(InventoryCount).order_by(InventoryCount.id.desc()).limit(300).all();self.v2130_count_history.setRowCount(len(counts))
                from .db import Employee
                for r,x in enumerate(counts):
                    p=s.get(Product,x.product_id);er=s.get(Employee,x.employee_id) if x.employee_id else None;vals=[x.created_at.strftime("%Y-%m-%d %H:%M"),p.sku if p else x.product_id,p.name if p else "Missing",x.expected_quantity,x.counted_quantity,f"{x.variance:+d}",x.reason,er.name if er else "",x.notes]
                    for c,val in enumerate(vals):_set_item(self.v2130_count_history,r,c,val)

            # Supplier command center.
            if hasattr(self,"v2130_suppliers"):
                cutoff=datetime.now()-timedelta(days=90);received_pos=s.query(PurchaseOrder).filter(PurchaseOrder.status=="RECEIVED",PurchaseOrder.received_at>=cutoff).all();spend90=sum(float(x.total or 0) for x in received_pos);openpos=s.query(PurchaseOrder).filter(PurchaseOrder.status.in_(list(OPEN_PO_STATUSES))).all();openval=sum(float(x.total or 0) for x in openpos);active=[x for x in suppliers if x.active];self.v2130_sup_active.setText(str(len(active)));self.v2130_sup_preferred.setText(str(sum(bool(x.preferred) for x in active)));self.v2130_sup_open_value.setText(_money(openval));self.v2130_sup_90.setText(_money(spend90));self.v2130_sup_lead.setText(f"{(sum(x.lead_time_days for x in active)/len(active)):.1f} d" if active else "0 d")
                q=self.v2130_supplier_search.text().strip().lower();flt=self.v2130_supplier_status.currentText();rows=[]
                for x in suppliers:
                    if flt=="Active" and not x.active:continue
                    if flt=="Preferred" and not (x.active and x.preferred):continue
                    if flt=="Inactive" and x.active:continue
                    if q and q not in f"{x.supplier_code} {x.name} {x.category} {x.contact_name} {x.email} {x.account_number}".lower():continue
                    opos=[p for p in openpos if p.supplier_id==x.id or (not p.supplier_id and p.supplier==x.name)];s90=sum(float(p.total or 0) for p in received_pos if p.supplier_id==x.id or (not p.supplier_id and p.supplier==x.name));rows.append((x,[x.supplier_code or f"SUP-{x.id:04d}",x.name,x.category,x.contact_name,x.phone,x.email,x.payment_terms,f"{x.lead_time_days} d",_money(x.minimum_order),_money(x.free_freight_threshold),"★"*int(x.rating or 0),len(opos),_money(s90),"PREFERRED" if x.active and x.preferred else "ACTIVE" if x.active else "INACTIVE"]))
                self.v2130_suppliers.setRowCount(len(rows))
                for r,(x,vals) in enumerate(rows):
                    for c,val in enumerate(vals):_set_item(self.v2130_suppliers,r,c,val,x.id if c==0 else None)
                links=s.query(SupplierProduct).order_by(SupplierProduct.id.desc()).all();self.v2130_supplier_products.setRowCount(len(links))
                for r,x in enumerate(links):
                    sup=s.get(Supplier,x.supplier_id);p=s.get(Product,x.product_id);vals=[sup.name if sup else x.supplier_id,p.sku if p else x.product_id,p.name if p else "Missing",x.supplier_sku,_money(x.unit_cost),x.case_pack,x.minimum_quantity,x.lead_time_days,"YES" if x.preferred else "", "ACTIVE" if x.active else "INACTIVE"]
                    for c,val in enumerate(vals):_set_item(self.v2130_supplier_products,r,c,val,x.id if c==0 else None)
                pos=s.query(PurchaseOrder).order_by(PurchaseOrder.id.desc()).limit(400).all();self.v2130_supplier_history.setRowCount(len(pos))
                for r,po in enumerate(pos):
                    ordered,received,pct=_po_progress(s,po.id);vals=[po.po_number or f"#{po.id}",po.supplier,_dt(po.created_at),_dt(po.expected_at),po.status,len(s.query(PurchaseItem).filter_by(po_id=po.id).all()),f"{received}/{ordered}",_money(po.total),po.vendor_reference]
                    for c,val in enumerate(vals):_set_item(self.v2130_supplier_history,r,c,val,po.id if c==0 else None)

            # Purchasing planner + PO lifecycle.
            if hasattr(self,"v2130_po_reorder"):
                reorder=[];search=self.v2130_po_search.text().strip().lower()
                for p in products:
                    if not p.active:continue
                    sup=supmap.get(p.preferred_supplier_id);lead=int(sup.lead_time_days if sup else 7);target=_target_qty(p,sold30.get(p.id,0),lead);available=int(p.quantity or 0)-reserved.get(p.id,0);suggest=max(0,target-(available+onorder.get(p.id,0)))
                    if suggest<=0:continue
                    priority="CRITICAL" if available<=0 else "HIGH" if available<=max(p.safety_stock,p.reorder_point) else "NORMAL";cost=float(p.last_cost or p.cost or 0);vals=[priority,p.sku,p.name,sup.name if sup else "UNASSIGNED",p.quantity,reserved.get(p.id,0),onorder.get(p.id,0),sold30.get(p.id,0),lead,p.safety_stock,target,suggest,_money(cost),_money(cost*suggest)]
                    if search and search not in " ".join(map(str,vals)).lower():continue
                    reorder.append((0 if priority=="CRITICAL" else 1 if priority=="HIGH" else 2,p,vals))
                reorder.sort(key=lambda x:(x[0],-x[2][11]));self.v2130_po_reorder.setRowCount(len(reorder))
                for r,(_,p,vals) in enumerate(reorder):
                    for c,val in enumerate(vals):_set_item(self.v2130_po_reorder,r,c,val,p.id if c==1 else None)
                allpo=s.query(PurchaseOrder).order_by(PurchaseOrder.id.desc()).all();flt=self.v2130_po_filter.currentText();txt=self.v2130_po_text.text().strip().lower();now=datetime.now();shown=[];open_value=0;inbound=0;overdue=0
                for po in allpo:
                    ordered,received,pct=_po_progress(s,po.id);isopen=str(po.status or "").upper() in OPEN_PO_STATUSES;remaining=max(0,ordered-received)
                    if isopen:open_value+=max(0,float(po.total or 0)*(remaining/ordered if ordered else 1));inbound+=remaining
                    isover=isopen and po.expected_at and po.expected_at<now
                    if isover:overdue+=1
                    if flt=="Open" and not isopen:continue
                    if flt=="Overdue" and not isover:continue
                    if flt not in {"Open","All","Overdue"} and str(po.status or "").upper()!=flt.upper():continue
                    if txt and txt not in f"{po.po_number} {po.id} {po.supplier} {po.vendor_reference} {po.status}".lower():continue
                    shown.append((po,ordered,received,pct))
                receipts30=s.query(PurchaseReceipt).filter(PurchaseReceipt.received_at>=datetime.now()-timedelta(days=30)).all();received_value=0
                for rec in receipts30:received_value+=sum(float(i.quantity_received or 0)*float(i.unit_cost or 0) for i in s.query(PurchaseReceiptItem).filter_by(receipt_id=rec.id).all())
                self.v2130_po_actions.setText(str(len(reorder)));self.v2130_po_openvalue.setText(_money(open_value));self.v2130_po_inbound.setText(str(inbound));self.v2130_po_overdue.setText(str(overdue));self.v2130_po_received30.setText(_money(received_value));self.v2130_po_table.setRowCount(len(shown))
                for r,(po,ordered,received,pct) in enumerate(shown):
                    count=s.query(PurchaseItem).filter_by(po_id=po.id).count();progress=f"{received}/{ordered} ({pct}%)";vals=[po.po_number or f"#{po.id}",po.supplier,po.status,_dt(po.created_at),_dt(po.expected_at),progress,count,_money(po.subtotal or po.total),_money(po.freight),_money(po.total),po.vendor_reference]
                    for c,val in enumerate(vals):_set_item(self.v2130_po_table,r,c,val,po.id if c==0 else None)
                receipts=s.query(PurchaseReceipt).order_by(PurchaseReceipt.id.desc()).limit(400).all();self.v2130_receipts.setRowCount(len(receipts));from .db import Employee
                for r,rec in enumerate(receipts):
                    po=s.get(PurchaseOrder,rec.po_id);emp=s.get(Employee,rec.received_by_id) if rec.received_by_id else None;items=s.query(PurchaseReceiptItem).filter_by(receipt_id=rec.id).all();good=sum(x.quantity_received for x in items);bad=sum(x.quantity_damaged for x in items);value=sum(x.quantity_received*x.unit_cost for x in items);vals=[rec.receipt_number,po.po_number if po else rec.po_id,po.supplier if po else "",rec.received_at.strftime("%Y-%m-%d %H:%M"),emp.name if emp else "",rec.packing_slip,good,bad,_money(value),rec.notes]
                    for c,val in enumerate(vals):_set_item(self.v2130_receipts,r,c,val,rec.id if c==0 else None)

            # Livestock command center.
            if hasattr(self,"v2130_livestock"):
                livestock=s.query(Livestock).all();active_states={"Intake","Quarantine","Available","Display","Hold","Treatment"};active=[x for x in livestock if x.status in active_states];self.v2130_live_active.setText(str(sum(max(1,int(x.quantity or 1)) for x in active)));self.v2130_live_available.setText(str(sum(max(1,int(x.quantity or 1)) for x in active if x.status=="Available")));self.v2130_live_quarantine.setText(str(sum(max(1,int(x.quantity or 1)) for x in active if x.status in {"Intake","Quarantine","Treatment"})));self.v2130_live_health.setText(str(sum(max(1,int(x.quantity or 1)) for x in active if x.health_status not in {"GOOD",""})));self.v2130_live_value.setText(_money(sum(float(x.price or 0)*max(1,int(x.quantity or 1)) for x in active)))
                q=self.v2130_live_search.text().strip().lower();flt=self.v2130_live_filter.currentText();show=[]
                for x in livestock:
                    text=f"{x.tag} {x.name} {x.species} {x.supplier_name} {x.tank} {x.status} {x.health_status} {x.acclimation_status}".lower()
                    if q and q not in text:continue
                    if flt=="Active Care" and x.status not in active_states:continue
                    if flt=="Available" and x.status!="Available":continue
                    if flt=="Quarantine" and x.status not in {"Intake","Quarantine","Treatment"}:continue
                    if flt=="Health Attention" and x.health_status in {"GOOD",""}:continue
                    if flt=="Sold / Deceased" and x.status not in {"Sold","Deceased"}:continue
                    margin=((x.price-x.cost)/x.price*100) if x.price else 0;show.append((x,[x.tag,x.name,x.species,x.supplier_name or "Unassigned",x.size_label,x.tank,x.status,x.health_status,x.acclimation_status,_dt(x.acquired_at),_days_since(x.acquired_at),x.quantity,_money(x.cost),_money(x.price),f"{margin:.1f}%"]))
                self.v2130_livestock.setRowCount(len(show))
                for r,(x,vals) in enumerate(show):
                    for c,val in enumerate(vals):_set_item(self.v2130_livestock,r,c,val,x.id if c==0 else None)
                qrows=[x for x in livestock if x.status in {"Intake","Quarantine","Treatment"}];self.v2130_quarantine.setRowCount(len(qrows))
                for r,x in enumerate(qrows):
                    release="DUE" if x.quarantine_end and x.quarantine_end.date()<=datetime.now().date() else "SCHEDULED" if x.quarantine_end else "NO DATE";vals=[x.tag,x.name,x.species,x.tank,x.health_status,x.acclimation_status,_dt(x.quarantine_start),_dt(x.quarantine_end),_days_since(x.quarantine_start),release,x.supplier_name]
                    for c,val in enumerate(vals):_set_item(self.v2130_quarantine,r,c,val,x.id if c==0 else None)
                hrows=[x for x in livestock if x.status in {"Sold","Deceased"}];hrows.sort(key=lambda x:x.updated_at or datetime.min,reverse=True);self.v2130_livestock_history.setRowCount(len(hrows))
                for r,x in enumerate(hrows):
                    vals=[x.tag,x.name,x.species,x.supplier_name,x.status,_dt(x.acquired_at),_days_since(x.acquired_at),_money(x.cost),_money(x.price),x.disposition_reason or x.notes]
                    for c,val in enumerate(vals):_set_item(self.v2130_livestock_history,r,c,val,x.id if c==0 else None)
    except Exception as exc:
        _LOG.exception("v2.13 supply-chain refresh failed")
        if hasattr(self,"statusBar"):self.statusBar().showMessage(f"Supply-chain refresh error: {exc}",8000)


def page_v2130(self,n):
    if n=="Inventory":return inventory_page_v2130(self)
    if n=="Suppliers":return suppliers_page_v2130(self)
    if n=="Purchasing":return purchasing_page_v2130(self)
    if n=="Livestock":return livestock_page_v2130(self)
    return self._v2130_old_page(n)


def refresh_v2130(self,*a,**kw):
    result=self._v2130_old_refresh(*a,**kw)
    if getattr(self,"current_page","") in {"Inventory","Suppliers","Purchasing","Livestock","Dashboard"}:
        self.v2130_refresh_supply_chain()
    return result


def apply_modern_ui_v2130(Main):
    Main._v2130_old_page=Main.page;Main.page=page_v2130
    Main._v2130_old_refresh=Main.refresh;Main.refresh=refresh_v2130
    Main.v2130_refresh_supply_chain=v2130_refresh_supply_chain
    Main.v2130_add_supplier=v2130_add_supplier;Main.v2130_edit_supplier=v2130_edit_supplier;Main.v2130_toggle_supplier=v2130_toggle_supplier;Main.v2130_link_supplier_product=v2130_link_supplier_product
    Main.v2131_delete_supplier=v2131_delete_supplier;Main.v2131_unlink_supplier_product=v2131_unlink_supplier_product
    Main.v2130_edit_inventory_profile=v2130_edit_inventory_profile;Main.v2130_cycle_count=v2130_cycle_count;Main.v2130_adjust_stock=v2130_adjust_stock;Main.v2131_edit_product=v2131_edit_product;Main.v2131_toggle_product=v2131_toggle_product;Main.v2131_delete_product=v2131_delete_product
    Main.v2130_build_smart_pos=v2130_build_smart_pos;Main.v2130_create_manual_po=v2130_create_manual_po;Main.v2130_edit_po=v2130_edit_po;Main.v2130_edit_po_by_id=v2130_edit_po_by_id;Main.v2130_approve_po=v2130_approve_po;Main.v2130_mark_ordered=v2130_mark_ordered;Main.v2130_receive_po=v2130_receive_po;Main.v2130_cancel_po=v2130_cancel_po;Main.v2131_delete_draft_po=v2131_delete_draft_po
    Main.v2130_add_livestock=v2130_add_livestock;Main.v2130_edit_livestock=v2130_edit_livestock;Main.v2130_edit_quarantine=v2130_edit_quarantine;Main.v2130_change_livestock_status=v2130_change_livestock_status;Main.v2130_health_check=v2130_health_check;Main.v2131_delete_livestock=v2131_delete_livestock
    old_init=Main.__init__
    def init(self,*a,**kw):
        old_init(self,*a,**kw)
        try:
            who=str(getattr(getattr(self,"e",None),"name","") or "");self.setWindowTitle(window_title(who))
        except Exception as exc:_LOG.debug("v2.13 title update skipped",exc_info=exc)
    Main.__init__=init
