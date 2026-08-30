"""v2.11.6 regression: visible cached Store Network page + terminal lifecycle."""
from __future__ import annotations
import socket, sqlite3, tempfile, time
from pathlib import Path
from app.remote_sqlite import (
    generate_key, get_terminal_presence, send_terminal_heartbeat, start_server_thread,
    update_terminal_registry, forget_terminal,
)
root=Path(__file__).resolve().parent
assert (root/'VERSION').read_text(encoding='utf-8').strip().startswith(('2.11.','2.12.','2.13.','2.14.','2.15.','2.16.','2.17.','2.18.','2.19.','2.20.','2.21.'))

# Root-cause guard: v2.7 directly constructs Store Network during build(). It
# must delegate to the advanced console; page routing alone is insufficient.
v27=(root/'app'/'modern_ui_v27.py').read_text(encoding='utf-8')
block=v27[v27.index('def network_center_v27'):v27.index('def page_v27')]
assert 'network_center_v2108' in block
assert 'return network_center_v2108(self)' in block

# Final post-init repair remains as a belt-and-suspenders guard for upgraded
# overlay chains that may already have cached a legacy QWidget. v2.11.6
# superseded the original v2.11.5 repair layer and is the authoritative hook.
v2116=(root/'app'/'modern_ui_v2116.py').read_text(encoding='utf-8')
for marker in ["stack.removeWidget(old_page)", "self.pages['Store Network']=new_page", 'self.v26_nodes=None', 'network_center_v2108(self)']:
    assert marker in v2116, marker
main=(root/'app'/'main.py').read_text(encoding='utf-8')
assert main.rfind('apply_modern_ui_v2116(Main)') > main.rfind('apply_modern_ui_v2113(Main)')

ui=(root/'app'/'modern_ui_v2108.py').read_text(encoding='utf-8')
for marker in ['ADVANCED TERMINAL ADMINISTRATION','EDIT SELECTED','SAVE TERMINAL SETTINGS','Asset Tag','Department','Station / Lane','Assigned To','Retire / Remove','Restore Retired','Permanent Purge','Show Retired','Selected Terminal Administration History']:
    assert marker in ui, marker

# Backend lifecycle still works against a live encrypted Hub.
with tempfile.TemporaryDirectory(prefix='dpn-v2115-') as td:
    db=Path(td)/'hub.db'
    con=sqlite3.connect(db)
    con.execute("""CREATE TABLE store_nodes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,node_id VARCHAR(80) UNIQUE NOT NULL,
        node_name VARCHAR(160) DEFAULT '',node_role VARCHAR(80) DEFAULT '',computer_name VARCHAR(160) DEFAULT '',
        ip_address VARCHAR(80) DEFAULT '',location VARCHAR(160) DEFAULT '',department VARCHAR(120) DEFAULT '',
        asset_tag VARCHAR(80) DEFAULT '',station VARCHAR(120) DEFAULT '',assigned_to VARCHAR(160) DEFAULT '',notes TEXT DEFAULT '',
        app_version VARCHAR(30) DEFAULT '',last_user VARCHAR(160) DEFAULT '',state VARCHAR(40) DEFAULT 'SIGNED OUT',
        locked BOOLEAN DEFAULT 0,locked_by VARCHAR(160) DEFAULT '',locked_since_epoch FLOAT DEFAULT 0,
        signed_in_since_epoch FLOAT DEFAULT 0,disabled BOOLEAN DEFAULT 0,latency_ms FLOAT,sort_order INTEGER DEFAULT 0,
        retired BOOLEAN DEFAULT 0,retired_at DATETIME,retired_by VARCHAR(160) DEFAULT '',last_seen DATETIME,active BOOLEAN DEFAULT 1)""")
    con.commit();con.close()
    probe=socket.socket();probe.bind(('127.0.0.1',0));port=probe.getsockname()[1];probe.close()
    key=generate_key();thread=start_server_thread(db,key,'127.0.0.1',port,hub_identity={'node_id':'HUB-QA-2115','node_name':'QA Hub','node_role':'Store Hub','computer_name':'QA-HUB'});assert thread.is_alive();time.sleep(.1)
    terminal={'node_id':'TERM-QA-2115','node_name':'Front Register','node_role':'Register','computer_name':'QA-REG','app_version':'2.11.6','last_user':'QA','state':'ACTIVE','disabled':False,'active':True}
    hb=send_terminal_heartbeat('127.0.0.1',port,key,terminal,timeout=2);assert not hb.get('retired')
    update_terminal_registry('127.0.0.1',port,key,'TERM-QA-2115',{'node_name':'Front Register 01','location':'Front Counter','department':'Retail','asset_tag':'DPN-POS-001','station':'Lane 1','assigned_to':'Front End','sort_order':20,'notes':'Card reader + scanner'},timeout=2)
    rows=get_terminal_presence('127.0.0.1',port,key,timeout=2)['terminals']; row=next(x for x in rows if x['node_id']=='TERM-QA-2115')
    assert row['node_name']=='Front Register 01' and row['asset_tag']=='DPN-POS-001' and row['department']=='Retail'
    update_terminal_registry('127.0.0.1',port,key,'TERM-QA-2115',{'retired':True,'retired_at':'2026-08-28 11:20:00','retired_by':'QA Manager'},timeout=2)
    assert 'TERM-QA-2115' not in {x['node_id'] for x in get_terminal_presence('127.0.0.1',port,key,timeout=2)['terminals']}
    assert send_terminal_heartbeat('127.0.0.1',port,key,terminal,timeout=2).get('retired') is True
    update_terminal_registry('127.0.0.1',port,key,'TERM-QA-2115',{'retired':False,'retired_at':None,'retired_by':''},timeout=2)
    assert 'TERM-QA-2115' in {x['node_id'] for x in get_terminal_presence('127.0.0.1',port,key,timeout=2)['terminals']}
    update_terminal_registry('127.0.0.1',port,key,'TERM-QA-2115',{'retired':True},timeout=2)
    forget_terminal('127.0.0.1',port,key,'TERM-QA-2115',timeout=2)
    assert 'TERM-QA-2115' not in {x['node_id'] for x in get_terminal_presence('127.0.0.1',port,key,timeout=2,include_retired=True)['terminals']}
print('PASS: v2.11.6 visible advanced Store Network page + terminal lifecycle.')
