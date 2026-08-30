"""v2.21.0 responsive desktop dialog + Mobile 1.6 exact inventory regression."""
import os, json, tempfile, threading, urllib.request, urllib.error, time, gc
from pathlib import Path
ROOT=Path(__file__).resolve().parent
assert (ROOT/'VERSION').read_text(encoding='utf-8').strip() in {'2.21.0','2.21.1','2.21.2','2.21.3','2.21.7'}
build=(ROOT/'build_windows.bat').read_text(encoding='utf-8')
modern=(ROOT/'app/modern_ui.py').read_text(encoding='utf-8')
safety=(ROOT/'app/ui_safety.py').read_text(encoding='utf-8')
supply=(ROOT/'app/modern_ui_v2130.py').read_text(encoding='utf-8')
merch=(ROOT/'app/modern_ui_v23.py').read_text(encoding='utf-8')
hardware=(ROOT/'app/modern_ui_v2150.py').read_text(encoding='utf-8')
returns=(ROOT/'app/modern_ui_v2160.py').read_text(encoding='utf-8')
team=(ROOT/'app/modern_ui_v22.py').read_text(encoding='utf-8')
ops=(ROOT/'app/modern_ui_v2110.py').read_text(encoding='utf-8')
aquanode=(ROOT/'app/modern_ui_v2120.py').read_text(encoding='utf-8')
legacy_register=(ROOT/'app/modern_ui_v25.py').read_text(encoding='utf-8')
mobile=(ROOT/'mobile_web/app.js').read_text(encoding='utf-8')
index=(ROOT/'mobile_web/index.html').read_text(encoding='utf-8')
css=(ROOT/'mobile_web/app.css').read_text(encoding='utf-8')
api=(ROOT/'app/mobile_api.py').read_text(encoding='utf-8')
sw=(ROOT/'mobile_web/service-worker.js').read_text(encoding='utf-8')
gradle=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/build.gradle').read_text(encoding='utf-8')
assert 'QA_V2190.py' in build and 'QA_V2200.py' in build and 'DPN_Aqua_Labs_Setup_v2.21.7.exe' in build
for marker in ['QScrollArea','fit_dialog_to_screen','WrapLongRows','root.addWidget(scroll, 1)','dialog._dpn_scroll_area = scroll']:
    assert marker in safety, marker
assert '_scrollable_form_dialog_shared' in modern
assert '_dialog_shell(self,"Edit Supplier" if x else "Add Supplier",680)' in supply
assert '_scroll_tab(core)' in merch and '_scroll_tab(contact)' in merch
assert "tabs.addTab(_scroll_tab(dr),'Cash Drawer & Deposit Drops')" in hardware
assert "_dialog_shell(self,'Livestock Guarantee Claim',680)" in returns
assert '_dialog_shell(self,"Add Customer Aquarium",700)' in merch
assert '_dialog_shell(self,"Add Customer Interaction",620)' in merch
assert '_dialog_shell(self,"Edit Team Member" if employee else "Create Team Member",620)' in team
assert '_dialog_shell(self,"Request Punch Correction",620)' in ops and '_dialog_shell(self,"Edit Alert",600)' in ops
assert '_dialog_shell(self,f"Calibrate {d.name}",600)' in aquanode
assert "_dialog_shell(self,'Register Hardware & Payment Integration',680)" in legacy_register
for marker in ['id="actionModal"','id="actionSave"']:
    assert marker in index, marker
for marker in ['Set On-Hand To','Adjust By (+/−)','body.set_quantity=value','wholeNumber(','Inventory updated •','optionalNumber(','Live Stock Intake','Count Safe Cash','debounce(inventorySearch)','document.hidden']:
    assert marker in mobile, marker
assert '"set_quantity" in b' in api and 'new=int(value);change=new-current' in api
assert '.action-sheet-footer' in css and '.form-grid' in css
assert ('dpn-aqua-mobile-v1-8-0' in sw or 'dpn-aqua-mobile-v1-8-0-hf1' in sw or 'dpn-aqua-mobile-v1-8-1' in sw or 'dpn-aqua-mobile-v1-8-2' in sw or 'dpn-aqua-mobile-v1-8-3' in sw)
assert ((("versionCode 10800" in gradle and "versionName '1.8.0'" in gradle) or ("versionCode 10801" in gradle and "versionName '1.8.1'" in gradle) or ("versionCode 10802" in gradle and "versionName '1.8.2'" in gradle) or ("versionCode 10803" in gradle and "versionName '1.8.3'" in gradle))) or ("versionCode 10801" in gradle and "versionName '1.8.1'" in gradle) or ("versionCode 10802" in gradle and "versionName '1.8.2'" in gradle) or ("versionCode 10803" in gradle and "versionName '1.8.3'" in gradle)

with tempfile.TemporaryDirectory(prefix='dpn-v2200-') as td:
    os.environ['LOCALAPPDATA']=td;os.environ['DPN_FORCE_LOCAL_DATABASE']='1';os.environ['HOME']=td
    from app.db import init_db,Session,engine,Employee,Product,StockAdjustment,InventoryCount
    from app.auth import set_employee_pin
    from app.mobile_api import MobileServer,MobileHandler,open_mobile_pairing,close_mobile_pairing
    init_db()
    with Session() as s:
        e=Employee(username='inventory2200',name='Inventory QA',pin='',role='Owner / Executive',active=True);set_employee_pin(e,'2200');s.add(e)
        p=Product(sku='ZERO-2200',barcode='220000000001',name='Zero Quantity Test',category='QA',cost=1,price=2,quantity=7,reorder_point=1,taxable=True,active=True);s.add(p);s.commit();pid=p.id
    srv=MobileServer(('127.0.0.1',0),MobileHandler);port=srv.server_address[1]
    th=threading.Thread(target=srv.serve_forever,daemon=True);th.start();open_mobile_pairing('220000',time.time()+60,'DPN Aqua Labs QA','127.0.0.1')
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
        pair=call('/api/v1/pair','POST',{'pairing_code':'220000','device_id':'qa-v2200','device_name':'QA Mobile 1.6','device_model':'QA Phone','app_version':'1.6.0'})
        dev=pair['device_token'];login=call('/api/v1/login','POST',{'username':'inventory2200','pin':'2200'},device=dev);sess=login['employee_session']
        r=call('/api/v1/inventory/adjust','POST',{'product_id':pid,'set_quantity':0,'reason':'QA exact zero','notes':'Must support zero'},dev,sess)
        assert r['changed'] is True and r['previous_quantity']==7 and r['new_quantity']==0 and r['change']==-7
        with Session() as s:
            assert s.get(Product,pid).quantity==0
            rows=s.query(StockAdjustment).filter_by(product_id=pid).all();assert len(rows)==1 and rows[0].change==-7
        r=call('/api/v1/inventory/adjust','POST',{'product_id':pid,'set_quantity':0,'reason':'QA no-op zero'},dev,sess)
        assert r['changed'] is False and r['new_quantity']==0
        with Session() as s: assert s.query(StockAdjustment).filter_by(product_id=pid).count()==1
        r=call('/api/v1/inventory/adjust','POST',{'product_id':pid,'change':3,'reason':'QA add three'},dev,sess)
        assert r['new_quantity']==3 and r['change']==3
        r=call('/api/v1/inventory/count','POST',{'product_id':pid,'counted':0,'reason':'QA zero count','notes':'Physical count zero'},dev,sess)
        assert r['variance']==-3 and r['product']['on_hand']==0
        with Session() as s:
            assert s.get(Product,pid).quantity==0
            cnt=s.query(InventoryCount).filter_by(product_id=pid).order_by(InventoryCount.id.desc()).first();assert cnt and cnt.counted_quantity==0 and cnt.variance==-3
        print('PASS: v2.21.0 responsive form-dialog framework and Mobile 1.6 exact-zero inventory adjustment/cycle-count behavior are active.')
    finally:
        close_mobile_pairing();srv.shutdown();srv.server_close();th.join(timeout=3)
        try:
            from sqlalchemy.orm import close_all_sessions;close_all_sessions()
        except Exception:pass
        engine.dispose(close=True);gc.collect();time.sleep(.05)
