"""v2.17.1 Android parity: returns + dual-fund Cash Office regression."""
import os, json, tempfile, threading, urllib.request, urllib.error, time, gc
from pathlib import Path

ROOT=Path(__file__).resolve().parent
assert (ROOT/'VERSION').read_text(encoding='utf-8').strip() in {'2.21.0','2.21.1','2.21.2','2.21.3','2.21.7'}
build=(ROOT/'build_windows.bat').read_text(encoding='utf-8')
appjs=(ROOT/'mobile_web/app.js').read_text(encoding='utf-8')
api_src=(ROOT/'app/mobile_api.py').read_text(encoding='utf-8')
gradle=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/build.gradle').read_text(encoding='utf-8')
assert 'QA_V2161.py' in build and 'DPN_Aqua_Labs_Setup_v2.21.7.exe' in build
assert ("versionName '1.8.0'" in gradle or "versionName '1.8.1'" in gradle or "versionName '1.8.2'" in gradle or "versionName '1.8.3'" in gradle)
for marker in ["['returns','Returns','returns']","['cashoffice','Cash Office','cash']",'Safe Cash → Drawer','DEPOSIT DROP','PROCESS GUARANTEE']:
    assert marker in appjs, marker
for marker in ['/api/v1/returns/sales','/api/v1/returns/history','/api/v1/cash-office','drawer_metrics(s,cs)']:
    assert marker in api_src, marker

with tempfile.TemporaryDirectory(prefix='dpn-v2161-') as td:
    os.environ['LOCALAPPDATA']=td
    os.environ['DPN_FORCE_LOCAL_DATABASE']='1'
    os.environ['HOME']=td
    from datetime import datetime
    from app.db import init_db,Session,engine,Employee,Product,Customer,RetailSetting,StoreNode,Return,CashSafeDrop,BankDeposit
    from app.auth import set_employee_pin
    from app.mobile_api import MobileServer,MobileHandler,open_mobile_pairing,close_mobile_pairing

    init_db()
    with Session() as s:
        e=Employee(username='mobile2161',name='Mobile 2161 Manager',pin='',role='Owner / Executive',active=True);set_employee_pin(e,'2468');s.add(e)
        c=Customer(name='Mobile Return Customer',phone='555-2161');s.add(c);s.flush();cid=c.id
        p=Product(sku='M2161-A',barcode='216100000001',name='Mobile Return Item',category='Dry',cost=20,price=50,quantity=10,reorder_point=2,active=True);s.add(p);s.flush();pid=p.id
        rs=s.get(RetailSetting,1)
        if rs: rs.tax_rate=0
        s.commit()

    srv=MobileServer(('127.0.0.1',0),MobileHandler);port=srv.server_address[1]
    th=threading.Thread(target=srv.serve_forever,daemon=True);th.start();open_mobile_pairing('654321',time.time()+60,'DPN Aqua Labs QA','127.0.0.1')

    def call(path,method='GET',body=None,device=None,session=None):
        data=None if body is None else json.dumps(body).encode()
        req=urllib.request.Request(f'http://127.0.0.1:{port}{path}',data=data,method=method)
        if data:req.add_header('Content-Type','application/json')
        if device:req.add_header('Authorization','Bearer '+device)
        if session:req.add_header('X-Employee-Session',session)
        try:
            with urllib.request.urlopen(req,timeout=8) as r:return json.loads(r.read().decode())
        except urllib.error.HTTPError as ex:
            payload=json.loads(ex.read().decode())
            raise AssertionError(f"HTTP {ex.code} {path}: {payload}")

    try:
        assert call('/api/v1/health')['version'] in {'1.8.0','1.8.1','1.8.2','1.8.3'}
        pair=call('/api/v1/pair','POST',{'pairing_code':'654321','device_id':'qa-v2161','device_name':'QA Mobile 1.3.0','device_model':'QA Phone','app_version':'1.6.0'})
        device=pair['device_token'];login=call('/api/v1/login','POST',{'username':'mobile2161','pin':'2468'},device=device);sess=login['employee_session']
        # Mobile operating Safe Cash starts separately from deposit custody.
        call('/api/v1/cash-office/safe-adjustment','POST',{'amount':500,'reference':'QA opening change fund'},device,sess)
        co=call('/api/v1/cash-office',device=device,session=sess)['cash_office'];assert abs(co['safe_cash']-500)<.001 and abs(co['deposit_custody'])<.001
        call('/api/v1/register/open-drawer','POST',{'opening':100},device,sess)
        call('/api/v1/cash-office/safe-to-drawer','POST',{'amount':50,'reference':'QA drawer loan'},device,sess)
        # Cash sale adds $50 to expected drawer: 100 opening + 50 safe loan + 50 sale = 200.
        sale=call('/api/v1/register/checkout','POST',{'items':[{'product_id':pid,'quantity':1}],'customer_id':cid,'payment_method':'CASH','tendered':50},device,sess);sid=sale['sale_id']
        st=call('/api/v1/register/status',device=device,session=sess);assert abs(st['drawer']['expected']-200)<.001 and abs(st['safe_cash']-450)<.001
        # Deposit drop is deposit custody, not Safe Cash.
        drop=call('/api/v1/cash-office/deposit-drop','POST',{'amount':25,'bag_id':'MOB-BAG-1','reason':'QA excess cash'},device,sess);dropid=drop['drop_id']
        st=call('/api/v1/register/status',device=device,session=sess);assert abs(st['drawer']['expected']-175)<.001 and abs(st['deposit_custody']-25)<.001 and abs(st['safe_cash']-450)<.001
        # Return the sold item to stock and pay the $50 cash refund from the same mobile drawer.
        detail=call(f'/api/v1/returns/sale/{sid}',device=device,session=sess)['sale'];line=detail['lines'][0]
        ret=call('/api/v1/returns','POST',{'sale_id':sid,'selections':[{'sale_item_id':line['sale_item_id'],'quantity':1,'disposition':'RESTOCK','reason':'QA mobile return'}],'refund_method':'Cash','reason':'QA mobile return'},device,sess)
        assert ret['return_id']>0 and abs(ret['amount']-50)<.001
        st=call('/api/v1/register/status',device=device,session=sess);assert abs(st['drawer']['expected']-125)<.001 and abs(st['drawer']['cash_refunds']-50)<.001
        # Return excess change fund to Safe Cash, then bank the deposit drop. Neither changes revenue.
        call('/api/v1/cash-office/drawer-to-safe','POST',{'amount':25,'reference':'QA return change'},device,sess)
        st=call('/api/v1/register/status',device=device,session=sess);assert abs(st['drawer']['expected']-100)<.001 and abs(st['safe_cash']-475)<.001
        dep=call('/api/v1/cash-office/bank-deposit','POST',{'drop_ids':[dropid],'bag_id':'BANK-2161','bank_reference':'QA-BANK'},device,sess);assert dep['bank_deposit_id']>0
        co=call('/api/v1/cash-office',device=device,session=sess)['cash_office'];assert abs(co['deposit_custody'])<.001 and abs(co['safe_cash']-475)<.001
        count=call('/api/v1/cash-office/safe-count','POST',{'counted':475,'notes':'QA mobile count'},device,sess);assert count['count_id']>0
        close=call('/api/v1/register/close-drawer','POST',{'counted':100},device,sess);assert abs(close['expected']-100)<.001 and abs(close['variance'])<.001 and abs(close['cash_refunds']-50)<.001
        hist=call('/api/v1/returns/history',device=device,session=sess);assert hist['returns'] and hist['returns'][0]['sale_id']==sid
        with Session() as s:
            assert s.query(Return).filter_by(sale_id=sid).count()==1
            assert s.query(CashSafeDrop).filter_by(id=dropid).first().status=='DEPOSITED'
            assert s.query(BankDeposit).count()==1
            node=s.query(StoreNode).filter(StoreNode.node_id.like('MOB-%')).first();assert node and node.app_version=='Mobile 1.6.0'
        print('PASS: v2.17.1 Android Mobile 1.2.1 returns, Safe Cash, Deposit Drops, bank deposits and v2.16-aware drawer reconciliation.')
    finally:
        close_mobile_pairing();srv.shutdown();srv.server_close();th.join(timeout=3)
        try:
            from sqlalchemy.orm import close_all_sessions
            close_all_sessions()
        except Exception:pass
        engine.dispose(close=True);gc.collect();time.sleep(.05)
