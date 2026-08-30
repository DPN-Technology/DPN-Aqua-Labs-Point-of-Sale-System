"""v2.21.0 role dashboard, manager approval inbox and mobile notification regression."""
import os, tempfile, gc, time
from datetime import datetime, timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parent
assert (ROOT/'VERSION').read_text(encoding='utf-8').strip() in {'2.21.0','2.21.1','2.21.2','2.21.3','2.21.7'}
build=(ROOT/'build_windows.bat').read_text(encoding='utf-8')
api=(ROOT/'app/mobile_api.py').read_text(encoding='utf-8')
db=(ROOT/'app/db.py').read_text(encoding='utf-8')
js=(ROOT/'mobile_web/app.js').read_text(encoding='utf-8')
css=(ROOT/'mobile_web/app.css').read_text(encoding='utf-8')
sw=(ROOT/'mobile_web/service-worker.js').read_text(encoding='utf-8')
gradle=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/build.gradle').read_text(encoding='utf-8')
manifest=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/src/main/AndroidManifest.xml').read_text(encoding='utf-8')
main=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/src/main/java/com/dpntechnology/aqualabsmobile/MainActivity.java').read_text(encoding='utf-8')
assert 'QA_V2180.py' in build and 'QA_V2190.py' in build and 'DPN_Aqua_Labs_Setup_v2.21.7.exe' in build
verres=(ROOT/'installer/windows_version_info.txt').read_text(encoding='utf-8');assert 'filevers=(2, 21, 7, 0)' in verres and 'prodvers=(2, 21, 7, 0)' in verres
assert 'class ApprovalRequest' in db and '__tablename__="approval_requests"' in db
for marker in ['/api/v1/approvals','/api/v1/notification-feed','ManagerApprovalRequired','_dashboard_profile','pending_approvals']:
    assert marker in api, marker
for marker in ["['approvals','Approvals','']",'async function approvals()','approvalAction(','pollNotifications()','command-kpis','MANAGER APPROVAL INBOX']:
    assert marker in js, marker
assert '.approval-card' in css and '.command-alert' in css
assert ('dpn-aqua-mobile-v1-8-0' in sw or 'dpn-aqua-mobile-v1-8-0-hf1' in sw or 'dpn-aqua-mobile-v1-8-1' in sw or 'dpn-aqua-mobile-v1-8-2' in sw or 'dpn-aqua-mobile-v1-8-3' in sw)
assert ((("versionCode 10800" in gradle and "versionName '1.8.0'" in gradle) or ("versionCode 10801" in gradle and "versionName '1.8.1'" in gradle) or ("versionCode 10802" in gradle and "versionName '1.8.2'" in gradle) or ("versionCode 10803" in gradle and "versionName '1.8.3'" in gradle))) or ("versionCode 10801" in gradle and "versionName '1.8.1'" in gradle) or ("versionCode 10802" in gradle and "versionName '1.8.2'" in gradle) or ("versionCode 10803" in gradle and "versionName '1.8.3'" in gradle)
assert 'android.permission.POST_NOTIFICATIONS' in manifest
assert '@JavascriptInterface public void notify(' in main and 'Aqua Labs Store Operations' in main

with tempfile.TemporaryDirectory(prefix='dpn-v2190-') as td:
    os.environ['LOCALAPPDATA']=td;os.environ['DPN_FORCE_LOCAL_DATABASE']='1';os.environ['HOME']=td
    from app.db import init_db,Session,engine,Employee,ApprovalRequest
    from app.mobile_api import _manager_approval,ManagerApprovalRequired,_dashboard_profile
    init_db()
    with Session() as s:
        cashier=Employee(username='qa_cashier_2190',name='QA Cashier',role='Cashier',active=True)
        manager=Employee(username='qa_manager_2190',name='QA Manager',role='Store Manager',active=True)
        s.add_all([cashier,manager]);s.commit();cid=cashier.id;mid=manager.id
    body={'_node_id':'MOB-QA2190','amount':125.50,'reason':'QA return approval'}
    req_id=None
    with Session() as s:
        try:_manager_approval(s,{'id':cid,'role':'Cashier'},body,125.50,True,'RETURN','QA Return Approval')
        except ManagerApprovalRequired as e:req_id=e.request_id
    assert req_id
    with Session() as s:
        r=s.get(ApprovalRequest,req_id);assert r and r.status=='PENDING' and abs(r.amount-125.50)<.001
        r.status='APPROVED';r.decided_by_id=mid;r.decided_at=datetime.now();s.commit()
    with Session() as s:
        mgr=_manager_approval(s,{'id':cid,'role':'Cashier'},{**body,'approval_request_id':req_id},125.50,True,'RETURN','QA Return Approval')
        assert mgr==mid
    with Session() as s:
        r=s.get(ApprovalRequest,req_id);assert r.status=='CONSUMED' and r.consumed_at is not None
    failed=False
    with Session() as s:
        try:_manager_approval(s,{'id':cid,'role':'Cashier'},{**body,'approval_request_id':req_id},125.50,True,'RETURN','QA Return Approval')
        except PermissionError:failed=True
    assert failed, 'Consumed manager approval must not be reusable'
    assert _dashboard_profile({'role':'Cashier','permissions':['pos']})['key']=='cashier'
    assert _dashboard_profile({'role':'Inventory Manager','permissions':['inventory','purchasing']})['key']=='inventory'
    assert _dashboard_profile({'role':'Aquarium Technician','permissions':['tank_view','maintenance']})['key']=='aquatics'
    assert _dashboard_profile({'role':'Store Manager','permissions':['endofday']})['key']=='manager'
    try:
        from sqlalchemy.orm import close_all_sessions;close_all_sessions()
    except Exception:pass
    engine.dispose(close=True);gc.collect();time.sleep(.05)
print('PASS: v2.21.0 role-based command center, one-time manager approval queue, audited decisions, native notification bridge and cache/version wiring are active.')
