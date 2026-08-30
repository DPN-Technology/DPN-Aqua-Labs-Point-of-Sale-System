from pathlib import Path
ROOT=Path(__file__).resolve().parent
js=(ROOT/'mobile_web'/'app.js').read_text(encoding='utf-8')
rs=(ROOT/'app'/'remote_sqlite.py').read_text(encoding='utf-8')
ui=(ROOT/'app'/'modern_ui_v2108.py').read_text(encoding='utf-8')
sw=(ROOT/'mobile_web'/'service-worker.js').read_text(encoding='utf-8')
idx=(ROOT/'mobile_web'/'index.html').read_text(encoding='utf-8')
assert 'item["last_seen_epoch"]=dt.timestamp()' in rs
assert '.replace(tzinfo=datetime.timezone.utc).timestamp()' not in rs
assert 'const r=await fetch(path' in js and 'setHubState(true);const j=await r.json()' in js
assert 'quietFor<180000' in js and 'heartbeatFailures>=4' in js and 'probeFailures>=3' in js
assert "app_version:'1.8.3'" in js
assert 'expected_version = "Mobile 1.8.3"' in ui
assert 'dpn-aqua-mobile-v1-8-3' in sw and '?v=184' in sw and '?v=184' in idx
print('PASS: mobile 1.8.3 connectivity status uses real Hub responses and local timestamps correctly.')
