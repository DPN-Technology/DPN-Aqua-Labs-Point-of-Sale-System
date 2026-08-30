from pathlib import Path
ROOT=Path(__file__).resolve().parent
p=(ROOT/'app'/'presence.py').read_text(); ui=(ROOT/'app'/'modern_ui_v2108.py').read_text(); api=(ROOT/'app'/'mobile_api.py').read_text(); js=(ROOT/'mobile_web'/'app.js').read_text(); css=(ROOT/'mobile_web'/'app.css').read_text()
assert 'BUILTIN_APP_VERSION = "2.21.7"' in p and 'runtime_app_version()' in p
assert 'db_seen_epoch > float(item.get("last_seen_epoch") or 0)' in ui
assert ('expected_version = "Mobile 1.8.0" if is_mobile else local_version' in ui or 'expected_version = "Mobile 1.8.1" if is_mobile else local_version' in ui or 'expected_version = "Mobile 1.8.2" if is_mobile else local_version' in ui or 'expected_version = "Mobile 1.8.3" if is_mobile else local_version' in ui)
assert 'auth.last_seen=now_dt' in api and 'n.app_version="Mobile "+reported_version' in api
assert 'lastHubSuccess:0,heartbeatFailures:0' in js and (('recentlyWorking=Date.now()-Number(S.lastHubSuccess||0)<45000' in js) or ('recentlyWorking=Date.now()-Number(S.lastHubSuccess||0)<90000' in js and 'async function hubProbe()' in js) or ('recentlyWorking=Date.now()-Number(S.lastHubSuccess||0)<180000' in js and 'async function hubProbe()' in js))
assert ("app_version:'1.8.0'" in js or "app_version:'1.8.1'" in js or "app_version:'1.8.2'" in js or "app_version:'1.8.3'" in js)
assert 'narrow Android inventory + global overflow hardening' in css and '@media(max-width:360px)' in css
print('PASS: Windows version health, mobile live connectivity, and narrow-screen mobile layout hotfix present.')
