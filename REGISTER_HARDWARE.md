# DPN Aqua Labs v2.10.9 — Register Hardware

## Barcode scanners

The fastest supported configuration is a standard USB or Bluetooth scanner configured as a **keyboard wedge / HID keyboard**. Place the cursor in the Register scan field (or press **F6**) and scan. **F9** starts Cash checkout and **F10** starts Card Terminal checkout. After a completed sale, the Register automatically returns focus to the scan field. Most scanners append Enter automatically; an exact Barcode or SKU match is added to the cart.

No COM port, special driver, or vendor SDK is required for keyboard-wedge scanners. Configure prefix/suffix behavior on the scanner itself according to its manufacturer manual.

## Card terminals

Open **Register → Hardware Setup** as a Sales Lead or higher.

- **Disabled:** safest default; the Card button cannot complete a sale.
- **Standalone External Card Terminal:** process the card on the physical provider terminal, then enter its approved transaction/reference ID in DPN Aqua Labs.
- **Integrated Payment Bridge API:** configure a local/vendor service URL and optional protected API token. The call runs off the GUI thread so the register stays responsive while waiting for the terminal.

The bridge request includes only amount, currency, DPN transaction reference, and terminal name. Raw cardholder data must stay inside the certified reader/provider environment.

For a bridge on another computer, use HTTPS. Plain HTTP is accepted only for localhost/loopback development or a local provider service.

## Provider integration contract

POST JSON request:

```json
{
  "amount": 12.34,
  "currency": "USD",
  "reference": "DPN-...",
  "terminal": "Front Counter Reader"
}
```

Expected JSON response (an approved response **must** include `transaction_id`):

```json
{
  "approved": true,
  "provider": "Provider Name",
  "transaction_id": "provider-reference",
  "auth_code": "optional",
  "message": "Approved"
}
```

A real provider implementation must follow that provider's SDK/API, security requirements, device certification, refund/cancel rules, and PCI scope.

## v2.15.0 — Receipt Printer, Cash Drawer, Safe Drops & Customer Display

Open **System Setup / Register Hardware** on each Windows register. Hardware is configured per workstation so different lanes may use different printers, drawers and customer displays.

### Receipt printer
- Choose any installed Windows receipt printer from **Receipt Printer**.
- Enable **Automatically print a receipt after every completed sale** when desired.
- Aqua Labs stores a PDF copy of each generated receipt under the application data `receipts` folder.
- Receipts include the DPN Aqua Labs logo, receipt number/time, cashier, customer or Walk-In, line items, subtotal, discount, tax, total, payment method, cash tender/change and loyalty balance when applicable.

### Cash drawer
The supported default integration is a cash drawer connected to the receipt printer's drawer port (commonly an RJ11/RJ12-style connector). Select **Open through receipt printer drawer port** and choose the printer that physically controls the drawer.

Aqua Labs sends the standard ESC/POS drawer-kick command after a completed **Cash** transaction. Use **TEST CASH DRAWER** before enabling automatic opening. Drawer Pin 2 (`m=0`) is the common default; some printer/drawer combinations use Drawer Pin 5 (`m=1`).

Do not connect a cash drawer directly to an arbitrary PC telephone/Ethernet jack. Follow the printer/drawer manufacturer's electrical and cable requirements.

### Safe drops
Set:
- **Safe-drop warning threshold** — maximum desired physical cash before the register shows `SAFE DROP DUE`.
- **Minimum drawer float** — cash that should remain in the drawer after a drop.

A posted safe drop is not a refund and does not reduce revenue. It reduces the cash expected to remain physically in the drawer and remains part of End-of-Day cash accountability. Use a unique bag/envelope ID and witness when store procedure requires it.

### Customer-facing display
Enable **customer-facing second screen** and select the Windows monitor assigned to the customer. The display mirrors cart items, subtotal, discount, tax, total, selected customer/Walk-In state, loyalty summary and transaction-complete/change-due information.

For a dedicated customer display, configure Windows to **Extend these displays** rather than Duplicate/Mirror.


## v2.16 Cash Office terminology

**Deposit Drop** and **Safe Cash** are intentionally different.

- Deposit Drop: excess register cash removed for eventual bank deposit. It moves from Drawer Cash to Deposit Custody.
- Safe Cash: operating bills/coins used to keep drawers supplied with change. It moves between the Safe Cash fund and individual drawers.

The configured **Minimum Drawer Float** now drives the Safe Cash replenishment warning. When expected physical cash falls below this amount and Safe Cash is available, the register shows `SAFE CASH NEEDED` and the transfer dialog recommends the amount required to restore the float.

The configured **Deposit-drop warning threshold** is the upper drawer-cash target. When a drawer exceeds it, the register shows `DEPOSIT DROP DUE`.
