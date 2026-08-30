"""v2.21.2 / Android Mobile 1.7.0 advanced usability regression."""
from pathlib import Path
ROOT=Path(__file__).resolve().parent
idx=(ROOT/'mobile_web/index.html').read_text()
js=(ROOT/'mobile_web/app.js').read_text()
css=(ROOT/'mobile_web/app.css').read_text()
gradle=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/build.gradle').read_text()
api=(ROOT/'app/mobile_api.py').read_text()
sw=(ROOT/'mobile_web/service-worker.js').read_text()
assert (ROOT/'VERSION').read_text().strip() in {'2.21.2','2.21.3','2.21.7'}
assert 'menuSearch' in idx and 'customizeNavBtn' in idx and 'hubStatusText' in idx
assert 'function preferredNav()' in js and 'function toggleNavPin(id)' in js and 'function filterMenu(q)' in js
assert "localStorage.dpnBottomNav" in js
assert 'function inventoryFilter(kind,btn)' in js and 'data-stock=' in js and 'result-count' in js
assert 'stock-strip' in css and 'menu-tools' in css and '.hub-status' in css and '.loading-state' in css
assert ((("versionCode 10800" in gradle and "versionName '1.8.0'" in gradle) or ("versionCode 10801" in gradle and "versionName '1.8.1'" in gradle) or ("versionCode 10802" in gradle and "versionName '1.8.2'" in gradle) or ("versionCode 10803" in gradle and "versionName '1.8.3'" in gradle))) or ("versionCode 10801" in gradle and "versionName '1.8.1'" in gradle) or ("versionCode 10802" in gradle and "versionName '1.8.2'" in gradle) or ("versionCode 10803" in gradle and "versionName '1.8.3'" in gradle)
assert ('MOBILE_APP_VERSION = "1.8.0"' in api or 'MOBILE_APP_VERSION = "1.8.1"' in api or 'MOBILE_APP_VERSION = "1.8.2"' in api or 'MOBILE_APP_VERSION = "1.8.3"' in api)
assert ('dpn-aqua-mobile-v1-8-0' in sw or 'dpn-aqua-mobile-v1-8-0-hf1' in sw or 'dpn-aqua-mobile-v1-8-1' in sw or 'dpn-aqua-mobile-v1-8-2' in sw or 'dpn-aqua-mobile-v1-8-3' in sw) and ('?v=180' in idx or '?v=181' in idx or '?v=182' in idx or '?v=183' in idx or '?v=184' in idx)
assert 'android:gravity="fill"' in (ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/src/main/res/drawable/ic_launcher_foreground.xml').read_text()
print('PASS: v2.21.2 Android Mobile 1.7.0 navigation, inventory UX, responsive UI, launcher, and cache regression.')
