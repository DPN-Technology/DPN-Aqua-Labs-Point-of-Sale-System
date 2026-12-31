"""DPN Aqua Labs v2.16 returns/exchanges + dual-safe cash accounting.

Accounting invariants
---------------------
* Deposit drops move physical cash OUT of a drawer into deposit custody. They
  never become operating Safe Cash and never change revenue.
* Safe Cash is the operating change fund. A Safe Cash drawer loan creates two
  equal/opposite ledger entries: Safe Cash decreases, drawer expected cash
  increases. Returning change does the reverse. Revenue is untouched.
* Cash refunds are explicit negative drawer movements. They are never inferred
  twice from a Return row once a movement exists.
* Return rows reduce net sales reporting; the original Sale remains COMPLETED
  and gains return_status PARTIAL/FULL so gross sales remains historically true.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, date
import math
import uuid

from sqlalchemy import or_, text

from .db import (
    Audit, BankDeposit, CashDrawerMovement, CashSafeDrop, CashSession,
    CashTenderAudit, CustomerAccount, DATABASE_MODE, GiftCard, LoyaltyTransaction,
    Livestock, LivestockGuaranteeClaim, Product, Return, ReturnItem,
    ReturnPaymentRecord, SafeCashCount, SafeCashTransaction, Sale, SaleItem,
    Session, StockAdjustment,
)
from .retail import calculate_sale_totals, canonical_tender, points_earned, retail_settings, tier_for_points

POSTED = "POSTED"
VOID = "VOID"
DEPOSITED = "DEPOSITED"


def _lock(query):
    return query.with_for_update() if DATABASE_MODE == "network" else query


def _lock_safe_cash(session):
    session.execute(text('INSERT INTO safe_cash_guard (id) VALUES (1) ON CONFLICT (id) DO NOTHING'))
    updated=session.execute(text('UPDATE safe_cash_guard SET id=id WHERE id=1')).rowcount
    if updated!=1:raise RuntimeError('Safe Cash guard unavailable')


def _lock_cash_terminal(session, node_id):
    node_id=str(node_id or '').strip()
    if not node_id or len(node_id)>80:raise ValueError('A valid terminal identity is required to open a cash drawer.')
    session.execute(text('INSERT INTO cash_terminal_guards (node_id) VALUES (:node_id) ON CONFLICT (node_id) DO NOTHING'),{'node_id':node_id})
    updated=session.execute(text('UPDATE cash_terminal_guards SET node_id=node_id WHERE node_id=:node_id'),{'node_id':node_id}).rowcount
    if updated!=1:raise RuntimeError('Cash terminal guard unavailable')


def _lock_open_cash_session(session, cash_session_id):
    updated=session.query(CashSession).filter(CashSession.id==cash_session_id,CashSession.status=='OPEN').update({CashSession.status:CashSession.status},synchronize_session=False)
    if updated!=1:raise ValueError('The selected cash drawer is not open.')
    drawer=session.get(CashSession,cash_session_id)
    if drawer is None:raise RuntimeError('Locked cash drawer unavailable')
    return drawer


def _finite_cash_amount(value):
    try:amount=float(value)
    except (TypeError,ValueError,OverflowError):raise ValueError('Amount must be a finite number') from None
    if not math.isfinite(amount):raise ValueError('Amount must be a finite number')
    return round(amount,2)


def _finite_ledger_total(rows, label, positive=False):
    amounts=[]
    for row in rows:
        try:amount=float(row.amount)
        except (TypeError,ValueError,OverflowError):raise ValueError(f'{label} ledger contains an invalid or non-finite amount; contact a manager') from None
        if not math.isfinite(amount) or (positive and amount<=0):raise ValueError(f'{label} ledger contains an invalid or non-finite amount; contact a manager')
        amounts.append(amount)
    total=sum(amounts)
    if not math.isfinite(total):raise ValueError(f'{label} ledger contains an invalid or non-finite amount; contact a manager')
    return round(total,2)


def safe_cash_balance(session) -> float:
    rows = session.query(SafeCashTransaction).filter(SafeCashTransaction.status == POSTED).all()
    return _finite_ledger_total(rows,'Safe Cash')


def deposit_custody_balance(session) -> float:
    rows = session.query(CashSafeDrop).filter(CashSafeDrop.status == POSTED).all()
    return _finite_ledger_total(rows,'Deposit custody',positive=True)


def drawer_movements(session, cash_session_id: int):
    return session.query(CashDrawerMovement).filter(
        CashDrawerMovement.cash_session_id == cash_session_id,
        CashDrawerMovement.status == POSTED,
    ).all()


def drawer_metrics(session, cash_session: CashSession) -> dict:
    audits = session.query(CashTenderAudit).filter(CashTenderAudit.cash_session_id == cash_session.id).all()
    cash_query = session.query(Sale).filter(
        Sale.payment_method == "Cash", Sale.status == "COMPLETED", Sale.created_at >= cash_session.opened_at
    )
    if cash_session.closed_at is not None:cash_query=cash_query.filter(Sale.created_at<=cash_session.closed_at)
    cash_sales=cash_query.all()
    sale_ids=[sale.id for sale in cash_sales]
    audited_ids={row[0] for row in session.query(CashTenderAudit.sale_id).filter(CashTenderAudit.sale_id.in_(sale_ids)).all()} if sale_ids else set()
    unassigned=[sale for sale in cash_sales if sale.id not in audited_ids]
    fallback=0.0
    if DATABASE_MODE!="network" and unassigned:
        latest=max(sale.created_at for sale in unassigned)
        overlapping=session.query(CashSession).filter(CashSession.opened_at<=latest,or_(CashSession.closed_at.is_(None),CashSession.closed_at>=cash_session.opened_at)).all()
        for sale in unassigned:
            matches=[drawer for drawer in overlapping if drawer.opened_at<=sale.created_at and (drawer.closed_at is None or drawer.closed_at>=sale.created_at)]
            if len(matches)==1 and matches[0].id==cash_session.id:fallback+=float(sale.total or 0)
    net_cash = sum(float(a.net_cash or 0) for a in audits) + fallback

    movements = drawer_movements(session, cash_session.id)
    movement_total = sum(float(x.amount or 0) for x in movements)

    # Compatibility for v2.15/legacy refund rows which predate the movement
    # ledger. New v2.16 cash returns have an explicit RETURN movement and are
    # therefore excluded here.
    legacy_cash_refunds = 0.0
    refund_query=session.query(Return).filter(Return.created_at>=cash_session.opened_at)
    if cash_session.closed_at is not None:refund_query=refund_query.filter(Return.created_at<=cash_session.closed_at)
    refunds=refund_query.all();refund_ids=[ret.id for ret in refunds]
    recorded={row[0] for row in session.query(CashDrawerMovement.reference_id).filter(CashDrawerMovement.reference_type=="RETURN",CashDrawerMovement.reference_id.in_(refund_ids),CashDrawerMovement.status==POSTED).all()} if refund_ids else set()
    unrecorded=[ret for ret in refunds if ret.id not in recorded]
    overlapping=[]
    if unrecorded:
        latest=max(ret.created_at for ret in unrecorded)
        overlapping=session.query(CashSession).filter(CashSession.opened_at<=latest,or_(CashSession.closed_at.is_(None),CashSession.closed_at>=cash_session.opened_at)).all()
    for ret in unrecorded:
        matches=[drawer for drawer in overlapping if drawer.opened_at<=ret.created_at and (drawer.closed_at is None or drawer.closed_at>=ret.created_at)]
        if len(matches)!=1 or matches[0].id!=cash_session.id:
            continue
        sale = session.get(Sale, ret.sale_id)
        method = str(getattr(ret, "refund_method", "") or "Original Tender")
        if canonical_tender(method) == "Cash" or (method == "Original Tender" and sale and canonical_tender(sale.payment_method) == "Cash"):
            legacy_cash_refunds += float(ret.amount or 0)

    # A deposit remains removed from the drawer even after it has been handed
    # to the bank. Only a VOID drop restores drawer expectation.
    drops = session.query(CashSafeDrop).filter(
        CashSafeDrop.cash_session_id == cash_session.id,
        CashSafeDrop.status != VOID,
    ).all()
    drop_total = _finite_ledger_total(drops,'Deposit drop',positive=True)
    expected = float(cash_session.opening or 0) + net_cash + movement_total - legacy_cash_refunds - drop_total

    by_type = defaultdict(float)
    for x in movements:
        by_type[str(x.movement_type or "")]+=float(x.amount or 0)
    return {
        "audits": audits,
        "net_cash": net_cash,
        "movements": movements,
        "movement_total": movement_total,
        "legacy_cash_refunds": legacy_cash_refunds,
        "cash_refund_total": abs(min(0.0, by_type.get("CASH_REFUND", 0.0))),
        "safe_cash_loan_total": max(0.0, by_type.get("SAFE_CASH_LOAN", 0.0)),
        "safe_cash_return_total": abs(min(0.0, by_type.get("SAFE_CASH_RETURN", 0.0))),
        "drops": drops,
        "drop_total": drop_total,
        "expected": round(expected, 2),
        "tender_variance": sum(float(a.variance or 0) for a in audits),
    }


def post_safe_cash_adjustment(employee_id: int, amount: float, reference: str, notes: str = "", witness: str = "") -> int:
    amount = _finite_cash_amount(amount)
    if not amount:
        raise ValueError("Safe Cash adjustment cannot be zero.")
    with Session() as s:
        _lock_safe_cash(s)
        current = safe_cash_balance(s)
        if current + amount < -0.001:
            raise ValueError(f"Safe Cash only has ${current:,.2f}; this adjustment would make it negative.")
        tx = SafeCashTransaction(employee_id=employee_id, transaction_type="ADJUSTMENT", amount=amount,
                                 reference=reference.strip(), notes=notes.strip(), witness=witness.strip(), status=POSTED)
        s.add(tx); s.flush()
        s.add(Audit(employee_id=employee_id, action="SAFE_CASH_ADJUSTMENT",
                    details=f"Safe Cash transaction #{tx.id} amount {amount:+.2f}; reference {reference}"))
        s.commit(); return tx.id


def transfer_safe_to_drawer(employee_id: int, cash_session_id: int, amount: float, reference: str = "", witness: str = "", notes: str = "") -> int:
    amount = _finite_cash_amount(amount)
    if amount <= 0:
        raise ValueError("Drawer loan amount must be greater than zero.")
    with Session() as s:
        _lock_safe_cash(s)
        cs = _lock_open_cash_session(s,cash_session_id)
        balance = safe_cash_balance(s)
        if amount > balance + 0.001:
            raise ValueError(f"Safe Cash balance is ${balance:,.2f}; it cannot loan ${amount:,.2f}.")
        tx = SafeCashTransaction(employee_id=employee_id, cash_session_id=cs.id, transaction_type="DRAWER_LOAN",
                                 amount=-amount, reference=reference.strip(), witness=witness.strip(), notes=notes.strip(), status=POSTED)
        s.add(tx); s.flush()
        move = CashDrawerMovement(cash_session_id=cs.id, employee_id=employee_id, movement_type="SAFE_CASH_LOAN",
                                  amount=amount, reference_type="SAFE_CASH_TX", reference_id=tx.id,
                                  reason="Change fund / drawer loan", notes=notes.strip(), status=POSTED)
        s.add(move); s.flush()
        s.add(Audit(employee_id=employee_id, action="SAFE_CASH_DRAWER_LOAN",
                    details=f"Safe Cash #{tx.id} -> drawer #{cs.id}: ${amount:,.2f}; drawer movement #{move.id}"))
        s.commit(); return tx.id


def return_drawer_to_safe(employee_id: int, cash_session_id: int, amount: float, reference: str = "", witness: str = "", notes: str = "") -> int:
    amount = _finite_cash_amount(amount)
    if amount <= 0:
        raise ValueError("Safe Cash return amount must be greater than zero.")
    with Session() as s:
        _lock_safe_cash(s)
        cs = _lock_open_cash_session(s,cash_session_id)
        metrics = drawer_metrics(s, cs)
        if amount > max(0.0, metrics["expected"]) + 0.001:
            raise ValueError(f"The drawer only expects ${metrics['expected']:,.2f} physical cash.")
        tx = SafeCashTransaction(employee_id=employee_id, cash_session_id=cs.id, transaction_type="DRAWER_RETURN",
                                 amount=amount, reference=reference.strip(), witness=witness.strip(), notes=notes.strip(), status=POSTED)
        s.add(tx); s.flush()
        move = CashDrawerMovement(cash_session_id=cs.id, employee_id=employee_id, movement_type="SAFE_CASH_RETURN",
                                  amount=-amount, reference_type="SAFE_CASH_TX", reference_id=tx.id,
                                  reason="Return change fund to Safe Cash", notes=notes.strip(), status=POSTED)
        s.add(move); s.flush()
        s.add(Audit(employee_id=employee_id, action="DRAWER_RETURN_SAFE_CASH",
                    details=f"Drawer #{cs.id} -> Safe Cash #{tx.id}: ${amount:,.2f}; drawer movement #{move.id}"))
        s.commit(); return tx.id


def record_safe_cash_count(employee_id: int, counted: float, notes: str = "", business_date: date | None = None) -> int:
    business_date = business_date or date.today()
    counted = _finite_cash_amount(counted)
    if counted < 0:
        raise ValueError("Safe Cash count cannot be negative.")
    with Session() as s:
        _lock_safe_cash(s)
        expected = safe_cash_balance(s)
        row = SafeCashCount(business_date=business_date.isoformat(), employee_id=employee_id,
                            expected=expected, counted=counted, variance=round(counted-expected, 2), notes=notes.strip())
        s.add(row); s.flush()
        s.add(Audit(employee_id=employee_id, action="SAFE_CASH_COUNT",
                    details=f"Safe Cash count #{row.id}: expected ${expected:,.2f}, counted ${counted:,.2f}, variance ${row.variance:+,.2f}"))
        s.commit(); return row.id


def void_safe_cash_transaction(employee_id: int, transaction_id: int, reason: str) -> None:
    if not reason.strip():
        raise ValueError("Void reason is required.")
    with Session() as s:
        _lock_safe_cash(s)
        tx = _lock(s.query(SafeCashTransaction).filter(SafeCashTransaction.id == transaction_id)).first()
        if not tx or tx.status != POSTED:
            raise ValueError("Safe Cash transaction is already void or unavailable.")
        # Make sure voiding a positive funding entry cannot drive the ledger negative.
        balance_after = safe_cash_balance(s) - float(tx.amount or 0)
        if balance_after < -0.001:
            raise ValueError("This transaction cannot be voided because later Safe Cash activity depends on those funds.")
        tx.status=VOID; tx.voided_at=datetime.now(); tx.voided_by_id=employee_id; tx.void_reason=reason.strip()
        moves=s.query(CashDrawerMovement).filter(CashDrawerMovement.reference_type=="SAFE_CASH_TX",CashDrawerMovement.reference_id==tx.id,CashDrawerMovement.status==POSTED).all()
        for m in moves:
            m.status=VOID; m.voided_at=datetime.now(); m.voided_by_id=employee_id; m.void_reason=f"Safe Cash transaction #{tx.id} voided: {reason.strip()}"
        s.add(Audit(employee_id=employee_id, action="SAFE_CASH_VOID", details=f"Voided Safe Cash #{tx.id}: {reason.strip()}")); s.commit()


def post_deposit_drop(employee_id: int, cash_session_id: int, amount: float, bag_id: str, reason: str, witness: str = "", notes: str = "") -> int:
    amount=_finite_cash_amount(amount)
    if amount <= 0: raise ValueError("Deposit drop amount must be greater than zero.")
    with Session() as s:
        cs=_lock_open_cash_session(s,cash_session_id)
        metrics=drawer_metrics(s,cs)
        if amount > max(0.0, metrics["expected"]) + 0.001:
            raise ValueError(f"The drawer only expects ${metrics['expected']:,.2f} physical cash.")
        drop=CashSafeDrop(cash_session_id=cs.id,employee_id=employee_id,amount=amount,bag_id=bag_id.strip(),reason=reason.strip() or "Deposit drop",witness=witness.strip(),notes=notes.strip(),status=POSTED)
        s.add(drop);s.flush();s.add(Audit(employee_id=employee_id,action="DEPOSIT_DROP",details=f"Deposit drop #{drop.id} drawer #{cs.id} ${amount:,.2f} bag {drop.bag_id or 'not provided'}"));s.commit();return drop.id


def void_deposit_drop(employee_id: int, drop_id: int, reason: str, audit_action: str = "DEPOSIT_DROP_VOID") -> None:
    if not reason.strip():raise ValueError('Void reason is required.')
    with Session() as s:
        drop=s.get(CashSafeDrop,drop_id)
        if not drop or drop.status!=POSTED or drop.bank_deposit_id is not None:raise ValueError('Only a POSTED drop that has not been bank-deposited can be voided.')
        changed=s.query(CashSafeDrop).filter(CashSafeDrop.id==drop_id,CashSafeDrop.status==POSTED,CashSafeDrop.bank_deposit_id.is_(None)).update({CashSafeDrop.status:VOID,CashSafeDrop.voided_at:datetime.now(),CashSafeDrop.voided_by_id:employee_id,CashSafeDrop.void_reason:reason.strip()},synchronize_session=False)
        if changed!=1:raise ValueError('Only a POSTED drop that has not been bank-deposited can be voided.')
        s.add(Audit(employee_id=employee_id,action=audit_action,details=f'Voided deposit drop #{drop_id}: {reason.strip()}'));s.commit()


def prepare_bank_deposit(employee_id:int, drop_ids:list[int], bag_id:str="", bank_reference:str="", notes:str="") -> int:
    ids=[int(x) for x in drop_ids]
    if not ids: raise ValueError("Select at least one posted deposit drop.")
    with Session() as s:
        rows=_lock(s.query(CashSafeDrop).filter(CashSafeDrop.id.in_(ids)).order_by(CashSafeDrop.id)).all()
        if len(rows)!=len(set(ids)) or any(x.status!=POSTED or x.bank_deposit_id is not None for x in rows):
            raise ValueError("Every selected drop must still be POSTED and not already deposited.")
        total=_finite_ledger_total(rows,'Deposit custody',positive=True)
        num=f"DEP-{datetime.now():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"
        dep=BankDeposit(deposit_number=num,employee_id=employee_id,amount=total,bag_id=bag_id.strip(),bank_reference=bank_reference.strip(),status=DEPOSITED,notes=notes.strip(),deposited_at=datetime.now())
        s.add(dep);s.flush()
        claimed=s.query(CashSafeDrop).filter(CashSafeDrop.id.in_(ids),CashSafeDrop.status==POSTED,CashSafeDrop.bank_deposit_id.is_(None)).update({CashSafeDrop.status:DEPOSITED,CashSafeDrop.bank_deposit_id:dep.id,CashSafeDrop.deposited_at:dep.deposited_at},synchronize_session=False)
        if claimed!=len(set(ids)):raise ValueError('Every selected drop must still be POSTED and not already deposited.')
        s.add(Audit(employee_id=employee_id,action="BANK_DEPOSIT",details=f"Bank deposit {num} ${total:,.2f} from drops {','.join('#'+str(x.id) for x in rows)}"));s.commit();return dep.id


def _returned_qty_by_sale_item(session, sale_id:int) -> dict[int,int]:
    result=defaultdict(int)
    rows=(session.query(ReturnItem).join(Return,Return.id==ReturnItem.return_id)
          .filter(Return.sale_id==sale_id,Return.status=="COMPLETED").all())
    for x in rows: result[x.sale_item_id]+=int(x.quantity or 0)
    return result


def returnable_lines(session, sale_id:int) -> list[dict]:
    sale=session.get(Sale,sale_id)
    if not sale: return []
    if sale.status=="REFUNDED" and str(getattr(sale,"return_status","") or "NONE")=="NONE": return []
    used=_returned_qty_by_sale_item(session,sale_id)
    items=session.query(SaleItem).filter_by(sale_id=sale_id).order_by(SaleItem.id).all()
    merchandise_net=sum(max(0.0,float(i.unit_price or 0)*int(i.quantity or 0)-float(i.discount or 0)) for i in items)
    out=[]
    for i in items:
        remaining=max(0,int(i.quantity or 0)-used.get(i.id,0))
        if remaining<=0: continue
        p=session.get(Product,i.product_id)
        line_net=max(0.0,float(i.unit_price or 0)*int(i.quantity or 0)-float(i.discount or 0))
        line_total=(float(sale.total or 0)*(line_net/merchandise_net)) if merchandise_net>0 else 0.0
        per_unit=(line_total/max(1,int(i.quantity or 1)))
        out.append({"sale_item_id":i.id,"product_id":i.product_id,"product":p,"sold_qty":int(i.quantity or 0),"remaining_qty":remaining,"unit_refund":per_unit,"unit_price":float(i.unit_price or 0)})
    return out


def _apply_return_items(session, ret:Return, selections:list[dict], employee_id:int) -> float:
    lines={x["sale_item_id"]:x for x in returnable_lines(session,ret.sale_id)}
    total=0.0
    for sel in selections:
        sid=int(sel["sale_item_id"]);qty=int(sel["quantity"]);disp=str(sel.get("disposition") or "RESTOCK").upper();reason=str(sel.get("reason") or ret.reason)
        line=lines.get(sid)
        if not line or qty<=0 or qty>line["remaining_qty"]: raise ValueError("A selected return quantity is no longer available. Refresh the return and try again.")
        amount=round(line["unit_refund"]*qty,2);total+=amount
        ri=ReturnItem(return_id=ret.id,sale_item_id=sid,product_id=line["product_id"],quantity=qty,unit_price=line["unit_price"],refund_amount=amount,disposition=disp,reason=reason)
        session.add(ri)
        p=_lock(session.query(Product).filter(Product.id==line["product_id"])).first()
        if p and disp=="RESTOCK":
            p.quantity=int(p.quantity or 0)+qty
            session.add(StockAdjustment(product_id=p.id,employee_id=employee_id,change=qty,reason="Customer Return - Restocked",notes=f"Return {ret.return_number}"))
        elif p:
            session.add(StockAdjustment(product_id=p.id,employee_id=employee_id,change=0,reason=f"Customer Return - {disp.title()}",notes=f"Return {ret.return_number}; {qty} unit(s) not added to sellable stock"))
    return round(total,2)


def _customer_account(session, customer_id):
    if not customer_id:return None
    row=session.query(CustomerAccount).filter_by(customer_id=customer_id).first()
    if row is None: row=CustomerAccount(customer_id=customer_id);session.add(row);session.flush()
    return row


def _apply_refund_method(session, ret:Return, employee_id:int, refund_method:str, amount:float, cash_session_id:int|None=None, external_ref:str="", gift_card_code:str=""):
    method=str(refund_method or "Original Tender")
    sale=session.get(Sale,ret.sale_id)
    if method=="Original Tender": method=str(sale.payment_method if sale else "Other")
    method=canonical_tender(method)
    if amount<=0:
        session.add(ReturnPaymentRecord(return_id=ret.id,method=method,status="NO PAYOUT",amount=0));return method
    if method=="Cash":
        if not cash_session_id: raise ValueError("A cash drawer must be open to pay a cash refund.")
        cs=_lock(session.query(CashSession).filter(CashSession.id==cash_session_id)).first()
        if not cs or cs.status!="OPEN": raise ValueError("The cash drawer closed before the refund could be posted.")
        move=CashDrawerMovement(cash_session_id=cs.id,employee_id=employee_id,movement_type="CASH_REFUND",amount=-amount,reference_type="RETURN",reference_id=ret.id,reason=f"Cash refund {ret.return_number}",status=POSTED)
        session.add(move)
    elif method=="Store Credit":
        if not ret.customer_id: raise ValueError("Store-credit refunds require a customer account on the original transaction.")
        acct=_customer_account(session,ret.customer_id);acct.store_credit=float(acct.store_credit or 0)+amount
    elif method=="Gift Card":
        code=(gift_card_code or f"RET-{uuid.uuid4().hex[:10].upper()}").strip().upper()
        card=session.query(GiftCard).filter_by(code=code).first()
        if card is None: card=GiftCard(code=code,balance=0,active=True);session.add(card);session.flush()
        card.balance=float(card.balance or 0)+amount;card.active=True; external_ref=code
    elif method=="Card" or method.upper()=="WEBSITE / ONLINE":
        if not external_ref.strip(): raise ValueError("External refunds require the processor/refund reference. Process the refund externally, then record its reference here.")
    provider="External terminal" if method=="Card" else ("External online payment" if method.upper()=="WEBSITE / ONLINE" else "DPN Aqua Labs")
    session.add(ReturnPaymentRecord(return_id=ret.id,method=method,provider=provider,status="COMPLETED",amount=amount,external_id=external_ref.strip()))
    return method


def _update_sale_return_state(session,sale_id:int):
    remaining=returnable_lines(session,sale_id)
    sale=session.get(Sale,sale_id)
    if sale: sale.return_status="PARTIAL" if remaining else "FULL"


def _adjust_loyalty_for_return(session,sale:Sale,amount:float,return_id:int|None=None,employee_id:int|None=None):
    """Reconcile loyalty against cumulative returned value without double counting.

    v2.17 stores exact points earned and redeemed on the sale. Returns:
    * reverse the proportional share of points earned by returned merchandise;
    * restore the proportional share of points the customer redeemed on that sale.

    Cumulative targets minus already-posted loyalty ledger entries make repeated
    partial returns idempotent and ensure a full return lands exactly on the
    original earn/redeem totals. Legacy sales fall back to historical earning rules.
    """
    if not sale or not sale.customer_id or float(amount or 0)<=0:return {"earned_reversed":0,"redeemed_restored":0}
    acct=_customer_account(session,sale.customer_id);settings=retail_settings(session)
    sale_total=max(0.0,float(sale.total or 0));exact_earned=max(0,int(getattr(sale,'loyalty_points_earned',0) or 0));exact_redeemed=max(0,int(getattr(sale,'loyalty_points_redeemed',0) or 0))
    # Include the current Return (already flushed with its final amount) and prior completed returns.
    session.flush();returned=sum(max(0.0,float(x.amount or 0)) for x in session.query(Return).filter(Return.sale_id==sale.id,Return.status=='COMPLETED').all())
    ratio=min(1.0,returned/sale_total) if sale_total>0 else 0.0

    prior_reversed=-sum(min(0,int(x.points_change or 0)) for x in session.query(LoyaltyTransaction).filter(LoyaltyTransaction.sale_id==sale.id,LoyaltyTransaction.transaction_type=='RETURN_REVERSAL').all())
    if exact_earned and sale_total>0:target_reversed=min(exact_earned,int(round(exact_earned*ratio)))
    else:target_reversed=prior_reversed+points_earned(amount,settings)
    to_reverse=max(0,target_reversed-prior_reversed);removed=min(int(acct.loyalty_points or 0),to_reverse)
    if removed:
        acct.loyalty_points=int(acct.loyalty_points or 0)-removed
        session.add(LoyaltyTransaction(customer_id=sale.customer_id,employee_id=employee_id,sale_id=sale.id,return_id=return_id,transaction_type='RETURN_REVERSAL',points_change=-removed,balance_after=acct.loyalty_points,dollar_value=0,reference=f'Return #{return_id}' if return_id else f'Sale #{sale.id} return',notes='Reversed points earned on returned merchandise'))

    prior_restored=sum(max(0,int(x.points_change or 0)) for x in session.query(LoyaltyTransaction).filter(LoyaltyTransaction.sale_id==sale.id,LoyaltyTransaction.transaction_type=='RETURN_REDEEM_RESTORE').all())
    target_restored=min(exact_redeemed,int(round(exact_redeemed*ratio))) if exact_redeemed and sale_total>0 else 0
    restore=max(0,target_restored-prior_restored)
    if restore:
        acct.loyalty_points=int(acct.loyalty_points or 0)+restore
        rate=max(1,int(getattr(settings,'redemption_points_per_dollar',100) or 100))
        session.add(LoyaltyTransaction(customer_id=sale.customer_id,employee_id=employee_id,sale_id=sale.id,return_id=return_id,transaction_type='RETURN_REDEEM_RESTORE',points_change=restore,balance_after=acct.loyalty_points,dollar_value=round(restore/rate,2),reference=f'Return #{return_id}' if return_id else f'Sale #{sale.id} return',notes='Restored loyalty points originally redeemed on returned merchandise'))
    acct.tier=tier_for_points(acct.loyalty_points,settings)
    return {"earned_reversed":removed,"redeemed_restored":restore}


def process_return(sale_id:int,selections:list[dict],employee_id:int,refund_method:str,reason:str,cash_session_id:int|None=None,manager_id:int|None=None,notes:str="",external_ref:str="",gift_card_code:str="",return_type:str="RETURN") -> int:
    if not selections: raise ValueError("Select at least one item and quantity to return.")
    with Session() as s:
        sale=_lock(s.query(Sale).filter(Sale.id==sale_id)).first()
        if not sale or sale.status not in {"COMPLETED","REFUNDED"}: raise ValueError("The selected sale is unavailable for return.")
        ret=Return(sale_id=sale.id,amount=0,reason=reason.strip() or "Customer return",return_number=f"RET-{datetime.now():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}",employee_id=employee_id,customer_id=sale.customer_id,return_type=return_type,refund_method=refund_method,original_payment_method=sale.payment_method,status="COMPLETED",manager_id=manager_id,notes=notes.strip())
        s.add(ret);s.flush();amount=_apply_return_items(s,ret,selections,employee_id);ret.amount=amount
        method=_apply_refund_method(s,ret,employee_id,refund_method,amount,cash_session_id,external_ref,gift_card_code)
        _adjust_loyalty_for_return(s,sale,amount,ret.id,employee_id);_update_sale_return_state(s,sale.id)
        s.add(Audit(employee_id=employee_id,action="RETURN",details=f"{ret.return_number} sale #{sale.id} ${amount:,.2f} via {method}; {reason.strip()}"));s.commit();return ret.id


def process_exchange(sale_id:int,selections:list[dict],replacements:list[dict],employee_id:int,difference_method:str,reason:str,cash_session_id:int|None=None,manager_id:int|None=None,external_ref:str="",gift_card_code:str="",notes:str="") -> tuple[int,int,float]:
    if not selections or not replacements: raise ValueError("An exchange requires returned items and at least one replacement item.")
    with Session() as s:
        sale=_lock(s.query(Sale).filter(Sale.id==sale_id)).first()
        if not sale or sale.status!="COMPLETED": raise ValueError("The selected sale is unavailable for exchange.")
        # Lock replacement stock first.
        cart={}
        for row in replacements:
            pid=int(row["product_id"]);qty=int(row["quantity"])
            p=_lock(s.query(Product).filter(Product.id==pid)).first()
            if not p or qty<=0 or int(p.quantity or 0)<qty: raise ValueError(f"Replacement stock is unavailable for product #{pid}.")
            cart[pid]={"p":p,"qty":qty}
        acct=_customer_account(s,sale.customer_id) if sale.customer_id else None
        totals=calculate_sale_totals(cart,0,retail_settings(s),bool(acct.tax_exempt) if acct else False)
        ret=Return(sale_id=sale.id,amount=0,reason=reason.strip() or "Exchange",return_number=f"EXC-{datetime.now():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}",employee_id=employee_id,customer_id=sale.customer_id,return_type="EXCHANGE",refund_method="Exchange",original_payment_method=sale.payment_method,status="COMPLETED",manager_id=manager_id,notes=notes.strip())
        s.add(ret);s.flush();credit=_apply_return_items(s,ret,selections,employee_id);ret.amount=credit
        exchange_earned=points_earned(totals.total,retail_settings(s)) if sale.customer_id else 0
        new_sale=Sale(employee_id=employee_id,customer_id=sale.customer_id,subtotal=totals.subtotal,discount=0,tax=totals.tax,total=totals.total,tendered=max(0,totals.total-credit),change_due=0,payment_method="Exchange",status="COMPLETED",return_status="NONE",loyalty_points_earned=exchange_earned,loyalty_points_redeemed=0,loyalty_discount=0)
        s.add(new_sale);s.flush()
        for pid,row in cart.items():
            p=row["p"];qty=row["qty"];p.quantity-=qty;s.add(SaleItem(sale_id=new_sale.id,product_id=pid,quantity=qty,unit_price=float(p.price or 0),discount=0))
        diff=round(float(totals.total)-credit,2)
        method=str(difference_method or "None")
        payout_amount=0.0
        if diff>0.009:
            if method=="Cash":
                if not cash_session_id: raise ValueError("Open a drawer to collect the cash exchange difference.")
                s.add(CashDrawerMovement(cash_session_id=cash_session_id,employee_id=employee_id,movement_type="EXCHANGE_CASH_IN",amount=diff,reference_type="SALE",reference_id=new_sale.id,reason=f"Exchange difference {ret.return_number}",status=POSTED))
            elif method=="Store Credit":
                if not sale.customer_id: raise ValueError("Store Credit requires a customer account.")
                if float(acct.store_credit or 0)+0.001<diff: raise ValueError("Customer store credit is insufficient for the exchange difference.")
                acct.store_credit-=diff
            elif method=="Card":
                if not external_ref.strip(): raise ValueError("Enter the approved external card payment reference for the exchange difference.")
                from .db import PaymentRecord
                s.add(PaymentRecord(sale_id=new_sale.id,provider="External terminal",status="APPROVED",amount=diff,external_id=external_ref.strip(),message="Exchange difference"))
            elif method not in {"Other","Check"}: raise ValueError("Choose how the customer is paying the exchange difference.")
            new_sale.payment_method=f"Exchange + {method}";new_sale.tendered=diff
        elif diff < -0.009:
            payout_amount=abs(diff);method=_apply_refund_method(s,ret,employee_id,method,payout_amount,cash_session_id,external_ref,gift_card_code);new_sale.payment_method=f"Exchange / {method} refund"
        else:
            s.add(ReturnPaymentRecord(return_id=ret.id,method="Even Exchange",status="NO PAYOUT",amount=0));new_sale.payment_method="Even Exchange"
        ret.exchange_sale_id=new_sale.id
        _adjust_loyalty_for_return(s,sale,credit,ret.id,employee_id)
        if acct:
            settings=retail_settings(s);acct.loyalty_points+=exchange_earned;acct.tier=tier_for_points(acct.loyalty_points,settings)
            if exchange_earned:s.add(LoyaltyTransaction(customer_id=sale.customer_id,employee_id=employee_id,sale_id=new_sale.id,transaction_type='EARN',points_change=exchange_earned,balance_after=acct.loyalty_points,reference=f'Exchange sale #{new_sale.id}',notes='Points earned on replacement merchandise'))
        _update_sale_return_state(s,sale.id)
        s.add(Audit(employee_id=employee_id,action="EXCHANGE",details=f"{ret.return_number} original sale #{sale.id}, replacement sale #{new_sale.id}, credit ${credit:,.2f}, replacement ${totals.total:,.2f}, difference ${diff:+,.2f}"));s.commit();return ret.id,new_sale.id,diff


def process_livestock_guarantee(sale_id:int,employee_id:int,amount:float,refund_method:str,reason:str,cash_session_id:int|None=None,livestock_id:int|None=None,manager_id:int|None=None,water:dict|None=None,evidence_path:str="",notes:str="",external_ref:str="",gift_card_code:str="") -> int:
    amount=round(float(amount),2);water=water or {}
    if amount<=0:raise ValueError("Guarantee amount must be greater than zero.")
    with Session() as s:
        sale=_lock(s.query(Sale).filter(Sale.id==sale_id)).first()
        if not sale or sale.status!="COMPLETED":raise ValueError("The original sale is unavailable.")
        existing=sum(float(x.amount or 0) for x in s.query(Return).filter(Return.sale_id==sale.id,Return.status=="COMPLETED").all())
        if amount>max(0,float(sale.total or 0)-existing)+0.01:raise ValueError("Guarantee credit cannot exceed the unrefunded amount of the original sale.")
        ret=Return(sale_id=sale.id,amount=amount,reason=reason.strip() or "Livestock guarantee",return_number=f"LGC-{datetime.now():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}",employee_id=employee_id,customer_id=sale.customer_id,return_type="LIVESTOCK_GUARANTEE",refund_method=refund_method,original_payment_method=sale.payment_method,status="COMPLETED",manager_id=manager_id,notes=notes.strip())
        s.add(ret);s.flush();method=_apply_refund_method(s,ret,employee_id,refund_method,amount,cash_session_id,external_ref,gift_card_code)
        claim=LivestockGuaranteeClaim(claim_number=f"LGC-{uuid.uuid4().hex[:10].upper()}",sale_id=sale.id,return_id=ret.id,livestock_id=livestock_id,customer_id=sale.customer_id,employee_id=employee_id,status="RESOLVED",resolution=method,amount=amount,reason=reason.strip(),water_temp=water.get("temp"),water_ph=water.get("ph"),ammonia_ppm=water.get("ammonia"),nitrite_ppm=water.get("nitrite"),nitrate_ppm=water.get("nitrate"),salinity=water.get("salinity"),evidence_path=evidence_path.strip(),notes=notes.strip(),resolved_at=datetime.now())
        s.add(claim)
        if livestock_id:
            live=s.get(Livestock,livestock_id)
            if live: live.disposition_reason=f"Livestock guarantee claim: {reason.strip()}";live.updated_at=datetime.now()
        _adjust_loyalty_for_return(s,sale,amount,ret.id,employee_id)
        s.add(Audit(employee_id=employee_id,action="LIVESTOCK_GUARANTEE",details=f"Claim {claim.claim_number} sale #{sale.id} ${amount:,.2f} via {method}"));s.commit();return claim.id
