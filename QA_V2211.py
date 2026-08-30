"""v2.21.1 final launcher fill + responsive/mobile inventory regression."""
from pathlib import Path
ROOT=Path(__file__).resolve().parent
assert (ROOT/'VERSION').read_text().strip() in {'2.21.1','2.21.2','2.21.3','2.21.7'}
fg=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/src/main/res/drawable/ic_launcher_foreground.xml').read_text(encoding='utf-8')
gradle=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/build.gradle').read_text(encoding='utf-8')
api=(ROOT/'app/mobile_api.py').read_text(encoding='utf-8')
js=(ROOT/'mobile_web/app.js').read_text(encoding='utf-8')
css=(ROOT/'mobile_web/app.css').read_text(encoding='utf-8')
idx=(ROOT/'mobile_web/index.html').read_text(encoding='utf-8')
sw=(ROOT/'mobile_web/service-worker.js').read_text(encoding='utf-8')
safety=(ROOT/'app/ui_safety.py').read_text(encoding='utf-8')
supply=(ROOT/'app/modern_ui_v2130.py').read_text(encoding='utf-8')
assert 'android:left=' not in fg and 'android:right=' not in fg and 'android:gravity="fill"' in fg
assert '@drawable/dpn_aqua_labs_logo' in fg
assert ((("versionCode 10800" in gradle and "versionName '1.8.0'" in gradle) or ("versionCode 10801" in gradle and "versionName '1.8.1'" in gradle) or ("versionCode 10802" in gradle and "versionName '1.8.2'" in gradle) or ("versionCode 10803" in gradle and "versionName '1.8.3'" in gradle))) or ("versionCode 10801" in gradle and "versionName '1.8.1'" in gradle) or ("versionCode 10802" in gradle and "versionName '1.8.2'" in gradle) or ("versionCode 10803" in gradle and "versionName '1.8.3'" in gradle)
assert ('MOBILE_APP_VERSION = "1.8.0"' in api or 'MOBILE_APP_VERSION = "1.8.1"' in api or 'MOBILE_APP_VERSION = "1.8.2"' in api or 'MOBILE_APP_VERSION = "1.8.3"' in api)
assert ('dpn-aqua-mobile-v1-8-0' in sw or 'dpn-aqua-mobile-v1-8-0-hf1' in sw or 'dpn-aqua-mobile-v1-8-1' in sw or 'dpn-aqua-mobile-v1-8-2' in sw or 'dpn-aqua-mobile-v1-8-3' in sw) and ('?v=180' in idx or '?v=181' in idx or '?v=182' in idx or '?v=183' in idx or '?v=184' in idx)
assert 'if "set_quantity" in b:' in api and 'new=int(value);change=new-current' in api
assert "if(mode==='set')body.set_quantity=value" in js
assert 'Zero is valid.' in js
assert 'overflow-y:auto' in css and '.action-sheet #actionBody' in css
assert 'WrapLongRows' in safety and 'dialog._dpn_scroll_area' in safety
assert '_dialog_shell(self,"Edit Supplier" if x else "Add Supplier",680)' in supply
assert 'fit_dialog_to_screen(d,self,780,760' in supply
print('PASS: v2.21.1 full-fill Android launcher, mobile zero-inventory, responsive dialog and cache/version regression.')
