"""v2.14 mobile API / Android platform regression checks."""
import os, json, tempfile, threading, urllib.request, urllib.error, time, gc
from pathlib import Path

with tempfile.TemporaryDirectory(prefix='dpn-v2140-') as td:
    os.environ['LOCALAPPDATA']=td
    os.environ['DPN_FORCE_LOCAL_DATABASE']='1'
    os.environ['HOME']=td
    from app.db import (init_db,Session,engine,Employee,Product,Supplier,PurchaseOrder,PurchaseItem,Tank,Reading,MaintenanceWorkOrder,StoreNode,MobileDeviceAuth,Alert)
    from app.auth import set_employee_pin
    from app.mobile_api import MobileServer,MobileHandler,open_mobile_pairing,close_mobile_pairing
    from datetime import datetime,timedelta

    init_db()
    with Session() as s:
        e=Employee(username='mobileqa',name='Mobile QA',pin='',role='Owner / Executive',active=True);set_employee_pin(e,'2468');s.add(e)
        p=Product(sku='MOB-001',barcode='0123456789012',name='Mobile Test Filter',category='Filters',cost=5,price=12.5,quantity=10,reorder_point=3,safety_stock=2,max_stock=15,active=True);s.add(p)
        sup=Supplier(name='Mobile Test Supplier',supplier_code='MTS',active=True);s.add(sup);s.flush();p.preferred_supplier_id=sup.id
        po=PurchaseOrder(supplier=sup.name,supplier_id=sup.id,po_number='PO-MOBILE-QA',status='ORDERED',total=25,subtotal=25,created_by_id=e.id,created_at=datetime.now(),updated_at=datetime.now());s.add(po);s.flush();s.add(PurchaseItem(po_id=po.id,product_id=p.id,quantity=5,received_quantity=0,unit_cost=5))
        tank=Tank(name='TANK-MOBILE-QA',location='QA',status='NORMAL',active=True);s.add(tank);s.flush();s.add(Reading(tank_id=tank.id,temperature=78.2,ph=8.1,salinity=1.025,water_level=98,orp_mv=340,ec_us_cm=53000,tds_ppm=35000,dissolved_oxygen_mg_l=7.3,flow_rate_gph=420,leak_detected=False))
        s.add(MaintenanceWorkOrder(tank_id=tank.id,tank_name=tank.name,title='QA Water Change',frequency='ONE-TIME',priority='NORMAL',due_at=datetime.now()+timedelta(days=1),status='OPEN',occurrence_key='qa-mobile-wo'))
        s.add(Alert(tank_id=tank.id,severity='WARNING',message='QA mobile alert',acknowledged=False))
        s.commit();pid=p.id;poid=po.id

    srv=MobileServer(('127.0.0.1',0),MobileHandler);port=srv.server_address[1]
    th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
    open_mobile_pairing('654321',time.time()+60,'DPN Aqua Labs QA','127.0.0.1')

    def call(path,method='GET',body=None,device=None,session=None):
        data=None if body is None else json.dumps(body).encode()
        req=urllib.request.Request(f'http://127.0.0.1:{port}{path}',data=data,method=method)
        if data:req.add_header('Content-Type','application/json')
        if device:req.add_header('Authorization','Bearer '+device)
        if session:req.add_header('X-Employee-Session',session)
        with urllib.request.urlopen(req,timeout=5) as r:return json.loads(r.read().decode())

    try:
        assert call('/api/v1/health')['ok']
        paired=call('/api/v1/pair','POST',{'pairing_code':'654321','device_id':'qa-phone','device_name':'QA Android Scanner','device_model':'QA Phone','app_version':'1.0.0'})
        device=paired['device_token'];assert paired['node_id'].startswith('MOB-')
        logged=call('/api/v1/login','POST',{'username':'mobileqa','pin':'2468'},device=device);session=logged['employee_session']
        dash=call('/api/v1/dashboard',device=device,session=session);assert dash['dashboard']['employee']['name']=='Mobile QA'
        products=call('/api/v1/products?q=0123456789012',device=device,session=session)['products'];assert products and products[0]['sku']=='MOB-001'
        adjusted=call('/api/v1/inventory/adjust','POST',{'product_id':pid,'change':2,'reason':'QA'},device,session);assert adjusted['product']['on_hand']==12
        counted=call('/api/v1/inventory/count','POST',{'product_id':pid,'counted':11},device,session);assert counted['variance']==-1
        po=call(f'/api/v1/purchase-orders/{poid}',device=device,session=session)['purchase_order'];line=po['lines'][0]
        rec=call(f'/api/v1/purchase-orders/{poid}/receive','POST',{'lines':[{'purchase_item_id':line['id'],'good':2,'damaged':1}]},device,session);assert rec['status']=='PARTIAL'
        tanks=call('/api/v1/tanks',device=device,session=session)['tanks'];assert tanks and tanks[0]['reading']['orp']==340
        wos=call('/api/v1/work-orders',device=device,session=session)['work_orders'];assert wos
        call(f"/api/v1/work-orders/{wos[0]['id']}/complete",'POST',{'notes':'QA complete'},device,session)
        call('/api/v1/customers','POST',{'name':'Mobile QA Customer','phone':'555-0100'},device,session)
        call('/api/v1/register/open-drawer','POST',{'opening':100},device,session)
        sale=call('/api/v1/register/checkout','POST',{'items':[{'product_id':pid,'quantity':1}],'payment_method':'CARD_EXTERNAL','external_id':'QA-AUTH-1'},device,session);assert sale['sale_id']>0
        close=call('/api/v1/register/close-drawer','POST',{'counted':100},device,session);assert abs(close['variance'])<0.001
        tc=call('/api/v1/timeclock',device=device,session=session)['timeclock'];assert not tc['clocked_in']
        call('/api/v1/timeclock/clock-in','POST',{},device,session);call('/api/v1/timeclock/break-start','POST',{'break_type':'Lunch'},device,session);call('/api/v1/timeclock/break-end','POST',{},device,session);call('/api/v1/timeclock/clock-out','POST',{},device,session)
        alerts=call('/api/v1/alerts',device=device,session=session)['alerts'];assert alerts and not alerts[0]['acknowledged'];call(f"/api/v1/alerts/{alerts[0]['id']}/ack",'POST',{},device,session)
        with Session() as s:
            node=s.query(StoreNode).filter(StoreNode.node_id.like('MOB-%')).first();auth=s.query(MobileDeviceAuth).filter_by(node_id=node.node_id).first()
            assert node and node.node_role=='Mobile Scanner' and auth and auth.enabled
            node.disabled=True;s.commit()
        try:
            call('/api/v1/device',device=device)
            raise AssertionError('disabled mobile terminal should be rejected')
        except urllib.error.HTTPError as ex:
            assert ex.code==401
        with Session() as s:
            node=s.query(StoreNode).filter(StoreNode.node_id.like('MOB-%')).first();node.disabled=False;s.commit()
        # Package/UI source checks.
        root=Path(__file__).resolve().parent
        for rel in ['mobile_web/index.html','mobile_web/app.js','mobile_web/manifest.webmanifest','mobile_android/BUILD_ANDROID_WINDOWS.bat','mobile_android/DPN_Aqua_Labs_Mobile/app/src/main/java/com/dpntechnology/aqualabsmobile/ScannerActivity.java','MOBILE_ANDROID_SETUP.md']:
            assert (root/rel).exists(), rel
        assert '--add-data "%CD%\\mobile_web;mobile_web"' in (root/'build_windows.bat').read_text(encoding='utf-8')
        print('PASS: v2.14 Store Hub mobile API, shared pairing, role-aware operations, native Android scanner project, and EOD-safe mobile drawer workflow.')
    finally:
        close_mobile_pairing();srv.shutdown();srv.server_close();th.join(timeout=3)
        try:
            from sqlalchemy.orm import close_all_sessions
            close_all_sessions()
        except Exception:pass
        engine.dispose(close=True);gc.collect()
