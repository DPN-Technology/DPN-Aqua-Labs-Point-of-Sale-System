"""v2.11.3 regression: one authoritative terminal registry reaches every UI."""
from pathlib import Path
import tempfile, sqlite3, socket, time
from app.remote_sqlite import generate_key, get_terminal_presence, send_terminal_heartbeat, start_server_thread
root=Path(__file__).resolve().parent
assert (root/'VERSION').read_text().strip().startswith(('2.11.','2.12.','2.13.','2.14.','2.15.','2.16.','2.17.','2.18.','2.19.','2.20.','2.21.'))
launcher=(root/'launcher.py').read_text(encoding='utf-8')
v27=(root/'app'/'modern_ui_v27.py').read_text(encoding='utf-8')
main=(root/'app'/'main.py').read_text(encoding='utf-8')
v2113=(root/'app'/'modern_ui_v2113.py').read_text(encoding='utf-8')
assert 'HUB-{safe}-' in launcher
assert 'v27_refresh_live_network' in v27 and '_presence_snapshot' in v27
assert 'apply_modern_ui_v2113(Main)' in main
assert 'if name=="Store Network"' in v2113 and 'network_center_v2108' in v2113
with tempfile.TemporaryDirectory(prefix='dpn-v2113-') as td:
    db=Path(td)/'hub.db'
    con=sqlite3.connect(db)
    con.execute("CREATE TABLE store_nodes (id INTEGER PRIMARY KEY AUTOINCREMENT,node_id VARCHAR(80) UNIQUE NOT NULL,node_name VARCHAR(160) DEFAULT '',node_role VARCHAR(80) DEFAULT '',computer_name VARCHAR(160) DEFAULT '',ip_address VARCHAR(80) DEFAULT '',location VARCHAR(160) DEFAULT '',notes TEXT DEFAULT '',app_version VARCHAR(30) DEFAULT '',last_user VARCHAR(160) DEFAULT '',state VARCHAR(40) DEFAULT 'SIGNED OUT',locked BOOLEAN DEFAULT 0,locked_by VARCHAR(160) DEFAULT '',locked_since_epoch FLOAT DEFAULT 0,signed_in_since_epoch FLOAT DEFAULT 0,disabled BOOLEAN DEFAULT 0,latency_ms FLOAT,sort_order INTEGER DEFAULT 0,last_seen DATETIME,active BOOLEAN DEFAULT 1)")
    con.commit();con.close()
    probe=socket.socket();probe.bind(('127.0.0.1',0));port=probe.getsockname()[1];probe.close()
    key=generate_key();thread=start_server_thread(db,key,'127.0.0.1',port,hub_identity={'node_id':'HUB-QA-2113','node_name':'QA Hub','node_role':'Store Hub','computer_name':'QA-HUB'});assert thread.is_alive();time.sleep(.1)
    send_terminal_heartbeat('127.0.0.1',port,key,{'node_id':'TERM-QA-2113','node_name':'Register 1','node_role':'Register','computer_name':'QA-REG','app_version':'2.11.3','last_user':'QA','state':'ACTIVE','active':True},timeout=2)
    result=get_terminal_presence('127.0.0.1',port,key,timeout=2);ids={r.get('node_id') for r in result.get('terminals',[])}
    assert {'HUB-QA-2113','TERM-QA-2113'}.issubset(ids),result
print('PASS: v2.11.3 Hub identity + registry + legacy/current Store Network UI wiring.')
