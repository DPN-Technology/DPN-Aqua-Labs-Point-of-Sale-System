from pathlib import Path
import ast,re
root=Path(__file__).resolve().parent
version=(root/'VERSION').read_text().strip()
def vt(v):return tuple(int(x) for x in re.findall(r'\d+',v)[:3])
assert vt(version)>=(2,9,4),version
remote=(root/'app'/'remote_sqlite.py').read_text(encoding='utf-8')
db=(root/'app'/'db.py').read_text(encoding='utf-8')
v27=(root/'app'/'modern_ui_v27.py').read_text(encoding='utf-8')
v28=(root/'app'/'modern_ui_v28.py').read_text(encoding='utf-8')
v29=(root/'app'/'modern_ui_v29.py').read_text(encoding='utf-8')
launcher=(root/'launcher.py').read_text(encoding='utf-8')
for src in [remote,db,v27,v28,v29,launcher]:ast.parse(src)
for token in ['class RemoteConnection','class StoreHubServer','Fernet','PRAGMA journal_mode=WAL','test_connection']:
 assert token in remote,token
for token in ["embedded_hub","embedded_client","RemoteConnection"]:assert token in db,token
for token in ["Built-in DPN Store Hub","_worker_embedded"]:assert token in v28,token
assert ("No PostgreSQL download is required" in v28) or ("No PostgreSQL download or external database installer will be used" in v28)
assert "'mode':'embedded_client'" in v27
assert '--hub-server' in launcher
assert "PostgreSQL: NOT REQUIRED" in v29
print(f'QA_V29_4 PASS — self-contained encrypted built-in Store Hub architecture on {version}.')
# Runtime transport smoke test against an isolated temporary Hub database.
import tempfile,threading,time
from sqlalchemy import create_engine,text
from app.remote_sqlite import generate_key,start_server_thread,RemoteConnection,test_connection
with tempfile.TemporaryDirectory() as td:
    dbpath=Path(td)/'hub.db';key=generate_key();port=47994
    th=start_server_thread(dbpath,key,'127.0.0.1',port)
    assert test_connection('127.0.0.1',port,key)['ok']
    eng=create_engine('sqlite://',creator=lambda:RemoteConnection('127.0.0.1',port,key),future=True)
    with eng.begin() as c:
        c.exec_driver_sql('CREATE TABLE t (id INTEGER PRIMARY KEY, name TEXT, payload BLOB)')
        c.exec_driver_sql('INSERT INTO t(name,payload) VALUES (?,?)',('alpha',b'\x00\xffDPN'))
    with eng.connect() as c:
        row=c.exec_driver_sql('SELECT name,payload FROM t').first();assert row[0]=='alpha' and row[1]==b'\x00\xffDPN'
    eng.dispose()
print('QA_V29_4 RUNTIME PASS — encrypted remote transaction/blob transport works.')
