"""v2.17.1 register customer-state / full refresh regression.

Prevents the hidden compatibility combo from forcing the first real customer
when a transaction is supposed to remain Walk-In.
"""
import os, tempfile, gc, time
from pathlib import Path

ROOT=Path(__file__).resolve().parent
assert (ROOT/'VERSION').read_text(encoding='utf-8').strip() in {'2.21.0','2.21.1','2.21.2','2.21.3','2.21.7'}
build=(ROOT/'build_windows.bat').read_text(encoding='utf-8')
desktop=(ROOT/'app/modern_ui_v2170.py').read_text(encoding='utf-8')
legacy=(ROOT/'app/modern_ui_v2150.py').read_text(encoding='utf-8')
mobile=(ROOT/'mobile_web/app.js').read_text(encoding='utf-8')
assert 'QA_V2171.py' in build and 'DPN_Aqua_Labs_Setup_v2.21.7.exe' in build
for marker in [
    '_v2170_customer_id', '_v2170_customer_state_initialized',
    'load_pos_customers_v2171', "combo.addItem('Walk-In Customer',None)",
    '_mirror_hidden_customer(self,_current_customer_id(self))',
    '_set_hidden_customer(self,cid)',
    'Main.load_pos_customers=load_pos_customers_v2171',
]: assert marker in desktop, marker
assert 'max(0,combo.findData(None))' not in desktop
assert "if getattr(self,'_v2170_pos_upgraded',False):" in legacy
for marker in ["localStorage.removeItem('dpnCartCustomer')","localStorage.removeItem('dpnRedeemPoints')"]:
    assert marker in mobile

with tempfile.TemporaryDirectory(prefix='dpn-v2171-') as td:
    os.environ['LOCALAPPDATA']=td;os.environ['DPN_FORCE_LOCAL_DATABASE']='1';os.environ['HOME']=td
    from app.db import init_db,Session,engine,Customer
    from app.register_customer_state import normalize_customer_id,walk_in_database_id
    init_db()
    wid=walk_in_database_id();assert wid is not None
    assert normalize_customer_id(None) is None
    assert normalize_customer_id(wid) is None
    with Session() as s:
        c=Customer(name='Real Customer 2171',phone='555-2171');s.add(c);s.commit();cid=c.id
    assert normalize_customer_id(cid)==cid
    with Session() as s:
        s.delete(s.get(Customer,cid));s.commit()
    assert normalize_customer_id(cid) is None
    try:
        from sqlalchemy.orm import close_all_sessions;close_all_sessions()
    except Exception:pass
    engine.dispose(close=True);gc.collect();time.sleep(.05)
print('PASS: v2.17.1 authoritative Walk-In customer state survives refresh/reload compatibility paths and mobile login starts clean.')
