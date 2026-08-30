# DPN Aqua Labs v2.13.1

## Inventory and supply-chain lifecycle completion

- Inventory Stock Overview now includes the full rich **Edit Product** workflow plus **Inventory Profile**, **Archive / Restore**, and **Delete Unused**. The + Product action uses the current rich product editor rather than the older simple creation form.
- Permanent product deletion is history-safe: sales, purchase-order lines, receipts, inventory counts, stock adjustments, held sales, website orders, and nonzero on-hand stock block deletion.
- Unused products remove only nonhistorical product profile/image/vendor-link metadata with the product.
- Supplier Directory adds **Delete Unused**. Suppliers with purchase-order or livestock history are protected and must be disabled instead.
- Supplier Catalog adds **Unlink**, including automatic fallback to another preferred vendor link when available.
- Purchasing adds **Delete Draft** for genuinely unsubmitted DRAFT POs with no receiving history. Submitted/approved/ordered records retain their audit trail and use Cancel.
- Live Stock adds **Delete Mistaken Record** for duplicate/incorrect active intake records. Sold and Deceased disposition records remain protected.
- Destructive lifecycle actions require manager-level access and typed DELETE confirmation where permanent removal occurs.
- Inventory, Supplier, Purchasing, and Live Stock action bars are split into search/filter and action rows so management controls remain visible on common Windows display sizes.
- Removed a duplicate layout initialization in the Live Stock editor.
- Added `app/supply_chain_lifecycle.py` so lifecycle integrity rules are independently testable without loading the Qt desktop UI.
- Added `QA_V2131.py` to the verified Windows release builder.
