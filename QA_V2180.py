"""v2.18.0 Android/mobile UI accessibility, branding and cache regression."""
from pathlib import Path
import re
ROOT=Path(__file__).resolve().parent
assert (ROOT/'VERSION').read_text(encoding='utf-8').strip() in {'2.21.0','2.21.1','2.21.2','2.21.3','2.21.7'}
html=(ROOT/'mobile_web/index.html').read_text(encoding='utf-8')
css=(ROOT/'mobile_web/app.css').read_text(encoding='utf-8')
js=(ROOT/'mobile_web/app.js').read_text(encoding='utf-8')
sw=(ROOT/'mobile_web/service-worker.js').read_text(encoding='utf-8')
manifest=(ROOT/'mobile_web/manifest.webmanifest').read_text(encoding='utf-8')
main=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/src/main/java/com/dpntechnology/aqualabsmobile/MainActivity.java').read_text(encoding='utf-8')
scanner=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/src/main/java/com/dpntechnology/aqualabsmobile/ScannerActivity.java').read_text(encoding='utf-8')
gradle=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/build.gradle').read_text(encoding='utf-8')
manifest_android=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/src/main/AndroidManifest.xml').read_text(encoding='utf-8')
build=(ROOT/'build_windows.bat').read_text(encoding='utf-8')
verres=(ROOT/'installer/windows_version_info.txt').read_text(encoding='utf-8')
assert 'DPN_Aqua_Labs_Setup_v2.21.7.exe' in build
assert 'QA_V2180.py' in build
assert 'filevers=(2, 21, 7, 0)' in verres and 'prodvers=(2, 21, 7, 0)' in verres
assert 'menuSheet' in html and 'menuGrid' in html and 'nav' in html
assert ('/mobile/icons/icon-192.png?v=180' in html or '/mobile/icons/icon-192.png?v=181' in html or '/mobile/icons/icon-192.png?v=182' in html or '/mobile/icons/icon-192.png?v=183' in html or '/mobile/icons/icon-192.png?v=184' in html)
assert '--purple:#8b5cf6' in css.lower()
assert 'grid-template-columns:repeat(5' in css.replace(' ','')
assert '@media(max-width:470px)' in css.replace(' ','')
assert 'overflow-y:auto' in css.replace(' ','')
assert 'env(safe-area-inset-bottom)' in css
assert 'function preferredNav()' in js and 'localStorage.dpnBottomNav' in js
assert "toggleMenu(true)" in js and "menuGrid" in js
assert ("app_version:'1.8.0'" in js or "app_version:'1.8.1'" in js or "app_version:'1.8.2'" in js or "app_version:'1.8.3'" in js)
assert ("MOBILE TERMINAL • 1.8.0" in js or "MOBILE TERMINAL • 1.8.1" in js or "MOBILE TERMINAL • 1.8.2" in js or "MOBILE TERMINAL • 1.8.3" in js)
assert "nativeHubSetup" in js
assert ("dpn-aqua-mobile-v1-8-0" in sw or "dpn-aqua-mobile-v1-8-0-hf1" in sw or "dpn-aqua-mobile-v1-8-1" in sw or "dpn-aqua-mobile-v1-8-2" in sw or "dpn-aqua-mobile-v1-8-3" in sw) and 'skipWaiting' in sw and 'clients.claim' in sw
assert '"theme_color":"#12091f"' in manifest
assert '@JavascriptInterface public void configureHub()' in main
assert 'setTextZoom(100)' in main and 'CHANGE HUB CONNECTION' in main
assert 'FLASHLIGHT' in scanner and 'dpn_aqua_labs_logo' in scanner
assert ((("versionCode 10800" in gradle and "versionName '1.8.0'" in gradle) or ("versionCode 10801" in gradle and "versionName '1.8.1'" in gradle) or ("versionCode 10802" in gradle and "versionName '1.8.2'" in gradle) or ("versionCode 10803" in gradle and "versionName '1.8.3'" in gradle))) or ("versionCode 10801" in gradle and "versionName '1.8.1'" in gradle) or ("versionCode 10802" in gradle and "versionName '1.8.2'" in gradle) or ("versionCode 10803" in gradle and "versionName '1.8.3'" in gradle)
assert 'android:icon="@mipmap/ic_launcher"' in manifest_android
assert (ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/src/main/res/drawable-nodpi/dpn_aqua_labs_logo.png').exists()
print('PASS: v2.18.0 Mobile 1.3.0 branded black/purple responsive navigation, safe-area layout, native Hub controls, scanner upgrades and cache invalidation are wired.')
