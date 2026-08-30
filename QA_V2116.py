"""v2.11.6 regression: stale Hub/terminal cleanup + active Hub protection."""
from __future__ import annotations
import socket, sqlite3, tempfile, time
from pathlib import Path
from app.remote_sqlite import generate_key, get_terminal_presence, send_terminal_heartbeat, start_server_thread, forget_terminal

root=Path(__file__).resolve().parent
assert (root/'VERSION').read_text(encoding='utf-8').strip().startswith(('2.11.','2.12.','2.13.','2.14.','2.15.','2.16.','2.17.','2.18.','2.19.','2.20.','2.21.'))
ui=(root/'app'/'modern_ui_v2108.py').read_text(encoding='utf-8')
for marker in [
    'DELETE OLD / STALE', 'def v2108_delete_terminal_now', 'def _delete_terminal_everywhere',
    '_is_current_workstation', '_terminal_is_stale', 'self.v2108_show_retired.setChecked(True)',
    'Store Hub still reports this terminal after deletion'
]:
    assert marker in ui, marker
remote=(root/'app'/'remote_sqlite.py').read_text(encoding='utf-8')
for marker in ['active_hub_id', '"protected":True', '"deleted":False', 'forget_terminal_registry(node_id)']:
    assert marker in remote, marker
main=(root/'app'/'main.py').read_text(encoding='utf-8')
assert 'from .modern_ui_v2116 import apply_modern_ui_v2116' in main
assert main.rfind('apply_modern_ui_v2116(Main)') > main.rfind('apply_modern_ui_v2113(Main)')

with tempfile.TemporaryDirectory(prefix='dpn-v2116-') as td:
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
    con.commit(); con.close()
    probe=socket.socket(); probe.bind(('127.0.0.1',0)); port=probe.getsockname()[1]; probe.close()
    key=generate_key()
    thread=start_server_thread(db,key,'127.0.0.1',port,hub_identity={
        'node_id':'HUB-CURRENT-2116','node_name':'Current QA Hub','node_role':'Store Hub','computer_name':'QA-HUB-CURRENT'
    })
    assert thread.is_alive(); time.sleep(.15)

    # Historical/stale Hub records are deletable even though their role is Store Hub.
    old_hub={'node_id':'HUB-OLD-2116','node_name':'Old Hub','node_role':'Store Hub','computer_name':'OLD-HUB','app_version':'2.11.5','last_user':'','state':'SIGNED OUT','disabled':False,'active':True}
    send_terminal_heartbeat('127.0.0.1',port,key,old_hub,timeout=2)
    assert 'HUB-OLD-2116' in {x['node_id'] for x in get_terminal_presence('127.0.0.1',port,key,timeout=2,include_retired=True)['terminals']}
    result=forget_terminal('127.0.0.1',port,key,'HUB-OLD-2116',timeout=2)
    assert result.get('protected') is False and result.get('deleted') is True
    assert 'HUB-OLD-2116' not in {x['node_id'] for x in get_terminal_presence('127.0.0.1',port,key,timeout=2,include_retired=True)['terminals']}

    # Ordinary stale terminal records are deletable directly too.
    old_terminal={'node_id':'TERM-OLD-2116','node_name':'Old Register','node_role':'Register','computer_name':'OLD-REG','app_version':'2.11.5','last_user':'','state':'SIGNED OUT','disabled':False,'active':True}
    send_terminal_heartbeat('127.0.0.1',port,key,old_terminal,timeout=2)
    result=forget_terminal('127.0.0.1',port,key,'TERM-OLD-2116',timeout=2)
    assert result.get('protected') is False and result.get('deleted') is True
    assert 'TERM-OLD-2116' not in {x['node_id'] for x in get_terminal_presence('127.0.0.1',port,key,timeout=2,include_retired=True)['terminals']}

    # The Hub process that is actually serving the store remains protected.
    protected=forget_terminal('127.0.0.1',port,key,'HUB-CURRENT-2116',timeout=2)
    assert protected.get('protected') is True and protected.get('deleted') is False
    ids={x['node_id'] for x in get_terminal_presence('127.0.0.1',port,key,timeout=2,include_retired=True)['terminals']}
    assert 'HUB-CURRENT-2116' in ids

print('PASS: v2.11.6 stale Hub/terminal delete + active Hub protection.')
