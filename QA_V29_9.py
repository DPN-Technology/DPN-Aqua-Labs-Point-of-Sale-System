from pathlib import Path
import sqlite3, tempfile, time, socket

root=Path(__file__).resolve().parent
version=(root/'VERSION').read_text().strip()
assert tuple(map(int,version.split('.'))) >= (2,9,9), f'Expected 2.9.9+, got {version!r}'
source=(root/'app'/'remote_sqlite.py').read_text(encoding='utf-8',errors='replace')
dbsource=(root/'app'/'db.py').read_text(encoding='utf-8',errors='replace')
assert 'while True:' in source and 'persistent' in source.lower(), 'persistent Hub request loop missing'
assert 'TCP_NODELAY' in source and 'SO_KEEPALIVE' in source, 'low-latency socket tuning missing'
assert 'self._sock=_open_socket' in source, 'RemoteConnection does not retain a socket'
assert 'self.connection._rpc_persistent' in source, 'cursor queries are not using persistent RPC'
assert '_engine_kwargs["pool_pre_ping"]=False' in dbsource, 'remote Session pre-ping chatter is still enabled'

from app import remote_sqlite as r
p=Path(tempfile.mkdtemp())/'perf.db'
c=sqlite3.connect(p); c.execute('create table q(id integer primary key, value text)')
c.executemany('insert into q(value) values(?)',[(str(i),) for i in range(50)]); c.commit(); c.close()
key=r.generate_key()
probe=socket.socket(socket.AF_INET,socket.SOCK_STREAM); probe.bind(('127.0.0.1',0)); port=probe.getsockname()[1]; probe.close()
r.start_server_thread(p,key,host='127.0.0.1',port=port)
orig=r._open_socket; count={'n':0}
def counted(*a,**kw):
    count['n']+=1
    return orig(*a,**kw)
r._open_socket=counted
rc=r.RemoteConnection('127.0.0.1',port,key); cur=rc.cursor(); t0=time.perf_counter()
for i in range(100):
    cur.execute('select value from q where id=?',(i%50+1,))
    assert cur.fetchone()[0] == str(i%50)
elapsed=time.perf_counter()-t0
rc.close()
assert count['n']==1, f'100 SQL statements opened {count["n"]} sockets instead of 1'
assert elapsed < 2.0, f'local persistent transport benchmark unexpectedly slow: {elapsed:.3f}s'
print(f'PASS: v2.9.9 persistent Store Hub transport: 100 queries, 1 TCP connection, {elapsed*1000:.1f} ms local benchmark.')
