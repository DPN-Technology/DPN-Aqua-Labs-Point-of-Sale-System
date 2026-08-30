"""v2.16 regression: controlled returns/exchanges/guarantees + dual-safe Cash Office."""
from __future__ import annotations

import os
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parent
assert (ROOT/'VERSION').read_text(encoding='utf-8').strip() in {'2.21.0','2.21.1','2.21.2','2.21.3','2.21.7'}
build=(ROOT/'build_windows.bat').read_text(encoding='utf-8')
main=(ROOT/'app/main.py').read_text(encoding='utf-8')
ui=(ROOT/'app/modern_ui_v2160.py').read_text(encoding='utf-8')
svc=(ROOT/'app/returns_cash_office.py').read_text(encoding='utf-8')
dbtxt=(ROOT/'app/db.py').read_text(encoding='utf-8')
eodtxt=(ROOT/'app/end_of_day.py').read_text(encoding='utf-8')
pdf=(ROOT/'app/pdf_reports.py').read_text(encoding='utf-8')
assert 'QA_V2160.py' in build
assert 'DPN_Aqua_Labs_Setup_v2.21.7.exe' in build
assert 'apply_modern_ui_v2160(Main)' in main
assert main.rfind('apply_modern_ui_v2160(Main)') > main.rfind('apply_modern_ui_v2150(Main)')
for marker in ['ReturnItem','ReturnPaymentRecord','LivestockGuaranteeClaim','CashDrawerMovement','SafeCashTransaction','SafeCashCount','BankDeposit']:
    assert f'class {marker}' in dbtxt, marker
for marker in ['Deposit Drop','Safe Cash → Drawer','Drawer → Safe Cash','Prepare Bank Deposit','Return Selected Items','Exchange Selected Items','Livestock Guarantee']:
    assert marker in ui, marker
for marker in ['deposit_custody_balance','safe_cash_balance','drawer_metrics','process_return','process_exchange','process_livestock_guarantee']:
    assert f'def {marker}' in svc, marker
assert 'safe_cash_expected' in eodtxt and 'deposit_custody_total' in eodtxt
assert 'Operating Safe Cash Ledger' in pdf and 'Deposit Drop Reconciliation' in pdf

with tempfile.TemporaryDirectory(prefix='dpn-v2160-') as td:
    os.environ['LOCALAPPDATA']=td
    os.environ['DPN_FORCE_LOCAL_DATABASE']='1'
    from sqlalchemy.orm import close_all_sessions
    from app.db import (
        init_db,Session,engine,Employee,Product,Customer,CustomerAccount,RetailSetting,
        Sale,SaleItem,PaymentRecord,CashSession,CashSessionTerminal,CashTenderAudit,CashSafeDrop,
        SafeCashTransaction,CashDrawerMovement,Return,ReturnItem,BankDeposit,
        LivestockGuaranteeClaim,
    )
    from app.returns_cash_office import (
        safe_cash_balance,deposit_custody_balance,drawer_metrics,post_safe_cash_adjustment,
        transfer_safe_to_drawer,post_deposit_drop,process_return,return_drawer_to_safe,
        prepare_bank_deposit,record_safe_cash_count,process_exchange,process_livestock_guarantee,
        returnable_lines,
    )
    from app.end_of_day import build_readiness,readiness_json
    try:
        init_db();now=datetime.now()
        with Session() as s:
            settings=s.get(RetailSetting,1);settings.tax_rate=0;settings.points_per_dollar=1
            emp=Employee(username='qa2160',name='QA Manager',role='Manager',active=True);s.add(emp);s.flush();eid=emp.id
            cust=Customer(name='Return Customer',phone='555-0100');s.add(cust);s.flush();cid=cust.id;s.add(CustomerAccount(customer_id=cid,loyalty_points=200,store_credit=0,tier='Member'))
            p1=Product(sku='RET-A',barcode='RET-A',name='Return Item A',category='Dry',cost=20,price=50,quantity=8,reorder_point=1,taxable=True)
            p2=Product(sku='RET-B',barcode='RET-B',name='Return Item B',category='Dry',cost=40,price=100,quantity=5,reorder_point=1,taxable=True)
            p3=Product(sku='RET-C',barcode='RET-C',name='Exchange Replacement',category='Dry',cost=25,price=60,quantity=5,reorder_point=1,taxable=True)
            s.add_all([p1,p2,p3]);s.flush();p1id,p2id,p3id=p1.id,p2.id,p3.id
            cs=CashSession(employee_id=eid,opening=100,status='OPEN',opened_at=now-timedelta(minutes=30));s.add(cs);s.flush();csid=cs.id;s.add(CashSessionTerminal(cash_session_id=csid,node_id='QA-REG',node_name='QA Register'))
            sale=Sale(employee_id=eid,customer_id=cid,subtotal=200,discount=0,tax=0,total=200,tendered=200,change_due=0,payment_method='Cash',status='COMPLETED',created_at=now-timedelta(minutes=20));s.add(sale);s.flush();sid=sale.id
            s.add_all([SaleItem(sale_id=sid,product_id=p1id,quantity=2,unit_price=50,discount=0),SaleItem(sale_id=sid,product_id=p2id,quantity=1,unit_price=100,discount=0)])
            s.add(CashTenderAudit(sale_id=sid,cash_session_id=csid,employee_id=eid,amount_due=200,tendered=200,expected_change=0,actual_change=0,net_cash=200,variance=0,created_at=now-timedelta(minutes=20)))
            sale2=Sale(employee_id=eid,customer_id=cid,subtotal=80,discount=0,tax=0,total=80,tendered=80,change_due=0,payment_method='Card',status='COMPLETED',created_at=now-timedelta(minutes=10));s.add(sale2);s.flush();sid2=sale2.id;s.add(SaleItem(sale_id=sid2,product_id=p2id,quantity=1,unit_price=80,discount=0));s.add(PaymentRecord(sale_id=sid2,provider='QA External Terminal',status='APPROVED',amount=80,request_id='QA-2160-CARD',external_id='QA-APPROVAL-2160',auth_code='QA'));s.commit()

        # Operating Safe Cash starts at $500 and is separate from deposit custody.
        post_safe_cash_adjustment(eid,500,'Opening change fund','QA seed')
        with Session() as s: assert abs(safe_cash_balance(s)-500)<.001 and abs(deposit_custody_balance(s))<.001
        transfer_safe_to_drawer(eid,csid,100,'Change order')
        with Session() as s:
            cs=s.get(CashSession,csid);m=drawer_metrics(s,cs)
            assert abs(safe_cash_balance(s)-400)<.001
            assert abs(m['expected']-400)<.001  # 100 opening + 200 sale + 100 safe loan
        dropid=post_deposit_drop(eid,csid,100,'DEP-QA','Excess drawer cash')
        with Session() as s:
            cs=s.get(CashSession,csid);m=drawer_metrics(s,cs)
            assert abs(m['expected']-300)<.001
            assert abs(deposit_custody_balance(s)-100)<.001
            assert abs(safe_cash_balance(s)-400)<.001  # deposit drops never feed operating Safe Cash

        # Partial cash return: one $50 unit is restored to sellable stock and drawer expectation drops once.
        with Session() as s: lines=returnable_lines(s,sid);line_a=next(x for x in lines if x['product_id']==p1id);before_qty=s.get(Product,p1id).quantity
        rid=process_return(sid,[{'sale_item_id':line_a['sale_item_id'],'quantity':1,'disposition':'RESTOCK','reason':'QA partial'}],eid,'Cash','QA partial return',cash_session_id=csid,manager_id=eid)
        with Session() as s:
            ret=s.get(Return,rid);assert abs(ret.amount-50)<.001
            assert s.get(Product,p1id).quantity==before_qty+1
            assert s.get(Sale,sid).return_status=='PARTIAL'
            m=drawer_metrics(s,s.get(CashSession,csid));assert abs(m['expected']-250)<.001
            assert s.query(CashDrawerMovement).filter_by(reference_type='RETURN',reference_id=rid,movement_type='CASH_REFUND',status='POSTED').count()==1

        # Return $50 of change fund from the drawer to Safe Cash: opposite balanced ledgers.
        return_drawer_to_safe(eid,csid,50,'End shift change')
        with Session() as s:
            assert abs(safe_cash_balance(s)-450)<.001
            assert abs(drawer_metrics(s,s.get(CashSession,csid))['expected']-200)<.001

        # Deposit drops become a bank deposit; they leave custody but remain removed from the drawer.
        depid=prepare_bank_deposit(eid,[dropid],'BANK-BAG-1','QA-DEP')
        with Session() as s:
            assert s.get(BankDeposit,depid).status=='DEPOSITED'
            assert abs(deposit_custody_balance(s))<.001
            assert abs(drawer_metrics(s,s.get(CashSession,csid))['expected']-200)<.001

        # Exchange remaining $50 item for a $60 item, collecting a $10 cash difference.
        with Session() as s: line_a2=next(x for x in returnable_lines(s,sid) if x['product_id']==p1id)
        exrid,newsid,diff=process_exchange(sid,[{'sale_item_id':line_a2['sale_item_id'],'quantity':1,'disposition':'RESTOCK','reason':'QA exchange'}],[{'product_id':p3id,'quantity':1}],eid,'Cash','QA exchange',cash_session_id=csid,manager_id=eid)
        assert abs(diff-10)<.001
        with Session() as s:
            assert s.get(Return,exrid).exchange_sale_id==newsid
            assert s.get(Sale,sid).return_status=='PARTIAL'  # $100 line remains returnable
            assert s.query(CashDrawerMovement).filter_by(reference_type='SALE',reference_id=newsid,movement_type='EXCHANGE_CASH_IN',status='POSTED').count()==1
            assert abs(drawer_metrics(s,s.get(CashSession,csid))['expected']-210)<.001

        # Livestock guarantee can resolve to store credit without touching drawer cash.
        claimid=process_livestock_guarantee(sid2,eid,20,'Store Credit','QA livestock guarantee',manager_id=eid,water={'temp':78,'ph':8.2,'ammonia':0,'nitrite':0,'nitrate':5,'salinity':1.025})
        with Session() as s:
            assert s.get(LivestockGuaranteeClaim,claimid).status=='RESOLVED'
            assert abs(s.query(CustomerAccount).filter_by(customer_id=cid).first().store_credit-20)<.001
            assert abs(drawer_metrics(s,s.get(CashSession,csid))['expected']-210)<.001

        countid=record_safe_cash_count(eid,450,'QA count')
        with Session() as s:
            cs=s.get(CashSession,csid);m=drawer_metrics(s,cs);cs.expected=m['expected'];cs.closing=m['expected'];cs.variance=0;cs.status='CLOSED';cs.closed_at=datetime.now();s.commit()
        ready=build_readiness(date.today())
        assert ready['can_close'],ready['blockers']
        assert abs(ready['safe_cash_expected']-450)<.001
        assert abs(ready['safe_cash_counted']-450)<.001
        assert abs(ready['safe_cash_variance'])<.001
        assert abs(ready['deposit_custody_total'])<.001
        assert ready['safe_cash_count_id']==countid
        assert 'safe_cash_expected' in readiness_json(ready) and 'deposit_custody_total' in readiness_json(ready)
    finally:
        close_all_sessions();engine.dispose(close=True)
        import gc,time
        gc.collect();time.sleep(.05)

print('PASS: v2.16 partial returns, exchanges, livestock guarantees, deposit custody, operating Safe Cash, drawer movements and EOD reconciliation.')
