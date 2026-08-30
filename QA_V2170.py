"""v2.17.1 loyalty/register integrity regression.

Covers Walk-In-first desktop wiring, auditable redemption/earning, mixed-tax mobile
quotes, mobile loyalty checkout, exact sale loyalty fields, and return reversal.
"""
import os, json, tempfile, threading, urllib.request, urllib.error, time, gc
from pathlib import Path

ROOT=Path(__file__).resolve().parent
assert (ROOT/'VERSION').read_text(encoding='utf-8').strip() in {'2.21.0','2.21.1','2.21.2','2.21.3','2.21.7'}
build=(ROOT/'build_windows.bat').read_text(encoding='utf-8')
desktop=(ROOT/'app/modern_ui_v2170.py').read_text(encoding='utf-8')
checkout=(ROOT/'app/modern_ui_v25.py').read_text(encoding='utf-8')
returns=(ROOT/'app/returns_cash_office.py').read_text(encoding='utf-8')
mobile=(ROOT/'mobile_web/app.js').read_text(encoding='utf-8')
api_src=(ROOT/'app/mobile_api.py').read_text(encoding='utf-8')
receipt=(ROOT/'app/modern_ui_v2150.py').read_text(encoding='utf-8')+(ROOT/'app/register_peripherals.py').read_text(encoding='utf-8')
gradle=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/build.gradle').read_text(encoding='utf-8')
assert 'QA_V2170.py' in build and 'DPN_Aqua_Labs_Setup_v2.21.7.exe' in build
assert ("versionName '1.8.0'" in gradle or "versionName '1.8.1'" in gradle or "versionName '1.8.2'" in gradle or "versionName '1.8.3'" in gradle)
for marker in ['WALK-IN CUSTOMER','SEARCH CUSTOMER','Redeem Points','_set_hidden_customer(self,None)','Loyalty Activity','USE WALK-IN']:
    assert marker in desktop, marker
for marker in ['loyalty_points_earned=earned_points','loyalty_points_redeemed=redeemed_points','LoyaltyTransaction',"transaction_type='REDEEM'","transaction_type='EARN'"]:
    assert marker in checkout, marker
for marker in ['RETURN_REVERSAL','RETURN_REDEEM_RESTORE','loyalty_points_earned']:
    assert marker in returns, marker
for marker in ['registerQuote()','mobileRedeem()','redeem_points:Number(localStorage.dpnRedeemPoints||0)','COMPLETE CASH SALE','walkInCustomer()']:
    assert marker in mobile, marker
for marker in ['/api/v1/register/quote','normalize_redemption','loyalty_points_redeemed=redeemed_points']:
    assert marker in api_src, marker
for marker in ['Loyalty Reward','earned {earned:,}','redeemed {redeemed:,}']:
    assert marker in receipt, marker

with tempfile.TemporaryDirectory(prefix='dpn-v2170-') as td:
    os.environ['LOCALAPPDATA']=td;os.environ['DPN_FORCE_LOCAL_DATABASE']='1';os.environ['HOME']=td
    from app.db import init_db,Session,engine,Employee,Product,Customer,CustomerAccount,RetailSetting,Sale,LoyaltyTransaction,Return
    from app.auth import set_employee_pin
    from app.mobile_api import MobileServer,MobileHandler,open_mobile_pairing,close_mobile_pairing
    from app.returns_cash_office import process_return,returnable_lines

    init_db()
    with Session() as s:
        e=Employee(username='loyalty2170',name='Loyalty QA',pin='',role='Owner / Executive',active=True);set_employee_pin(e,'2468');s.add(e);s.flush();eid=e.id
        c=Customer(name='Loyalty Test Customer',phone='555-2170',email='loyalty@example.test');s.add(c);s.flush();cid=c.id
        s.add(CustomerAccount(customer_id=cid,loyalty_points=500,store_credit=12.5,tier='Silver',tax_exempt=False))
        p1=Product(sku='L2170-T',barcode='217000000001',name='Taxable Item',category='Dry',cost=20,price=100,quantity=10,reorder_point=1,taxable=True,active=True);s.add(p1)
        p2=Product(sku='L2170-N',barcode='217000000002',name='Non Taxable Item',category='Dry',cost=10,price=50,quantity=10,reorder_point=1,taxable=False,active=True);s.add(p2);s.flush();p1id,p2id=p1.id,p2.id
        rs=s.get(RetailSetting,1)
        if rs is None:
            rs=RetailSetting(id=1);s.add(rs)
        rs.tax_rate=.06;rs.loyalty_enabled=True;rs.points_per_dollar=1.0;rs.redemption_enabled=True;rs.redemption_points_per_dollar=100;rs.minimum_redemption_points=100;rs.max_redemption_percent=100.0
        s.commit()

    srv=MobileServer(('127.0.0.1',0),MobileHandler);port=srv.server_address[1]
    th=threading.Thread(target=srv.serve_forever,daemon=True);th.start();open_mobile_pairing('217000',time.time()+60,'DPN Aqua Labs QA','127.0.0.1')
    def call(path,method='GET',body=None,device=None,session=None):
        data=None if body is None else json.dumps(body).encode();req=urllib.request.Request(f'http://127.0.0.1:{port}{path}',data=data,method=method)
        if data:req.add_header('Content-Type','application/json')
        if device:req.add_header('Authorization','Bearer '+device)
        if session:req.add_header('X-Employee-Session',session)
        try:
            with urllib.request.urlopen(req,timeout=8) as r:return json.loads(r.read().decode())
        except urllib.error.HTTPError as ex:
            raise AssertionError(f"HTTP {ex.code} {path}: {json.loads(ex.read().decode())}")
    try:
        assert call('/api/v1/health')['version'] in {'1.8.0','1.8.1','1.8.2','1.8.3'}
        pair=call('/api/v1/pair','POST',{'pairing_code':'217000','device_id':'qa-v2170','device_name':'QA Loyalty Mobile','device_model':'QA Phone','app_version':'1.6.0'})
        dev=pair['device_token'];login=call('/api/v1/login','POST',{'username':'loyalty2170','pin':'2468'},device=dev);sess=login['employee_session']
        cust=call(f'/api/v1/customers?id={cid}',device=dev,session=sess);assert cust['customers'][0]['loyalty_points']==500 and cust['customers'][0]['loyalty_value']==5.0
        items=[{'product_id':p1id,'quantity':1},{'product_id':p2id,'quantity':1}]
        quote=call('/api/v1/register/quote','POST',{'items':items,'customer_id':cid,'redeem_points':500},dev,sess)['quote']
        assert quote['subtotal']==150.0 and quote['loyalty_redeemed']==500 and quote['loyalty_discount']==5.0
        # Mixed tax must not tax the non-taxable item; a $5 proportional reward leaves taxable base 96.67 -> $5.80 tax.
        assert abs(quote['tax']-5.8)<.011 and abs(quote['total']-150.8)<.011
        sale=call('/api/v1/register/checkout','POST',{'items':items,'customer_id':cid,'redeem_points':500,'payment_method':'CARD_EXTERNAL','external_id':'QA-AUTH-2170'},dev,sess)
        assert sale['loyalty_redeemed']==500 and sale['loyalty_earned']==150 and sale['loyalty_balance']==150
        sid=sale['sale_id']
        with Session() as s:
            dbsale=s.get(Sale,sid);assert dbsale.loyalty_points_earned==150 and dbsale.loyalty_points_redeemed==500 and abs(dbsale.loyalty_discount-5)<.001
            ledger=s.query(LoyaltyTransaction).filter_by(sale_id=sid).order_by(LoyaltyTransaction.id).all();assert [x.transaction_type for x in ledger]==['REDEEM','EARN'] and [x.points_change for x in ledger]==[-500,150]
        # Partial return reverses points actually earned by this sale and writes an auditable ledger row.
        with Session() as s:
            line=returnable_lines(s,sid)[0]
        rid=process_return(sid,[{'sale_item_id':line['sale_item_id'],'quantity':1,'disposition':'RESTOCK','reason':'QA'}],eid,'Store Credit','QA return')
        with Session() as s:
            rev=s.query(LoyaltyTransaction).filter_by(return_id=rid,transaction_type='RETURN_REVERSAL').first();restore=s.query(LoyaltyTransaction).filter_by(return_id=rid,transaction_type='RETURN_REDEEM_RESTORE').first();assert rev and rev.points_change<0 and restore and restore.points_change>0
            acct=s.query(CustomerAccount).filter_by(customer_id=cid).first();assert acct.loyalty_points==150+rev.points_change+restore.points_change
            assert s.get(Return,rid) is not None
        print('PASS: v2.17.1 Walk-In-first customer lookup, desktop/mobile loyalty redemption + earning, mixed-tax quote parity, receipts and auditable return reversal.')
    finally:
        close_mobile_pairing();srv.shutdown();srv.server_close();th.join(timeout=3)
        try:
            from sqlalchemy.orm import close_all_sessions;close_all_sessions()
        except Exception:pass
        engine.dispose(close=True);gc.collect();time.sleep(.05)
