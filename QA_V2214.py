from pathlib import Path
ROOT=Path(__file__).resolve().parent
assert (ROOT/'VERSION').read_text().strip()=='2.21.7'
v24=(ROOT/'app'/'modern_ui_v24.py').read_text()
v25=(ROOT/'app'/'modern_ui_v25.py').read_text()
v2160=(ROOT/'app'/'modern_ui_v2160.py').read_text()
main=(ROOT/'app'/'main.py').read_text()
versioning=(ROOT/'app'/'versioning.py').read_text()
api=(ROOT/'app'/'mobile_api.py').read_text()
js=(ROOT/'mobile_web'/'app.js').read_text()
gradle=(ROOT/'mobile_android'/'DPN_Aqua_Labs_Mobile'/'app'/'build.gradle').read_text()
build=(ROOT/'build_windows.bat').read_text()
assert '"Administrator"' in v24 and '"Owner"' in v24
assert "('Open Drawer',self.open_cash,'primary')" in v2160
assert 'legacy sessions' in v25 and 'CashSessionTerminal' in v25
assert 'window_title' in versioning and '_v2214_init' in main
assert 'v2.18.0 — {who}' not in (ROOT/'app'/'modern_ui_v2130.py').read_text()
assert 'MOBILE_APP_VERSION = "1.8.3"' in api
assert "app_version:'1.8.3'" in js
assert "versionCode 10803" in gradle and "versionName '1.8.3'" in gradle
assert 'DPN_Aqua_Labs_Setup_v2.21.7.exe' in build
print('PASS: v2.21.7 cash controls, dynamic version title, mobile role compatibility, and release identity regression.')
