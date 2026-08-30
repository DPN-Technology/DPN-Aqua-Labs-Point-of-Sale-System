# DPN Aqua Labs — Supply Chain Operations v2.13.1

## Operating flow
1. Create or edit vendors under **Suppliers** and define terms, lead time, order minimums and freight thresholds.
2. Link products in **Supplier Catalog**, including vendor SKU/cost/case pack. Mark the preferred source where appropriate.
3. In **Inventory → Stock Overview**, set physical location/bin, safety stock and target/max stock for each product.
4. Review **Inventory → Replenishment** or **Purchasing → Reorder Planner**. Suggested quantities include on-hand, reservations, open purchase orders, recent sales velocity, lead time and safety stock.
5. Use **Build Smart POs** to generate one draft PO per preferred supplier, or create a manual PO.
6. Add/edit PO lines, expected date, vendor reference, freight/tax/discount and notes.
7. Submit/approve and mark the PO ordered.
8. Use **Receive** when product arrives. Enter good and damaged quantities independently. Good units post to inventory; damaged units remain out of sellable on-hand stock and are retained in receiving history.
9. Partial receipts leave the remaining quantity as a backorder and keep the PO in **PARTIAL** state.
10. Use **Cycle Count** for physical inventory verification. Every variance creates a count record, stock adjustment and audit event.

## Live stock flow
1. Use **Live Stock → + Intake** when fish/coral/plants arrive.
2. Record supplier, vendor reference, cost, retail, tank/location, acclimation state and quarantine dates.
3. Use **Health Check** to record health state and notes.
4. Review **Quarantine & Health** for release dates and specimens requiring attention.
5. Move to Available/Display/Hold/Treatment as appropriate.
6. Sold and Deceased records remain in **Disposition History** with source, cost and disposition notes.


## v2.13.1 lifecycle and cleanup controls
- **Inventory → + Product / Edit Product** uses the current rich product workflow for SKU/barcode/name/category/pricing/taxable state plus merchandising metadata/images; **Inventory Profile** remains focused on supplier/location/replenishment planning.
- **Inventory → Archive / Restore** safely removes a product from active selling/replenishment while keeping every historical transaction.
- **Inventory → Delete Unused** permanently removes only a zero-stock product with no sales, purchasing, receipt, cycle-count, stock-adjustment, held-sale or website-order history. Product profile/image/supplier-link metadata is removed with it.
- **Suppliers → Delete Unused** permanently removes only suppliers without purchase-order or livestock history. Product preferences are cleared automatically.
- **Supplier Catalog → Unlink** removes a vendor cross-reference without deleting the supplier or product and automatically falls back to another preferred source when available.
- **Purchasing → Delete Draft** permanently removes only an unsubmitted DRAFT PO with no receipts or received units. Submitted/approved/ordered POs must be cancelled so the audit trail remains intact.
- **Live Stock → Delete Mistaken Record** removes duplicate/mistaken active intake records. Sold and Deceased records remain protected as disposition history.
