"""v2.21.0 full A-to-Z desktop/mobile UI, logo and runtime cleanup regression."""
from pathlib import Path
ROOT=Path(__file__).resolve().parent
assert (ROOT/'VERSION').read_text().strip() in {'2.21.0','2.21.1','2.21.2','2.21.3','2.21.7'}
build=(ROOT/'build_windows.bat').read_text(encoding='utf-8')
safety=(ROOT/'app/ui_safety.py').read_text(encoding='utf-8')
modern=(ROOT/'app/modern_ui.py').read_text(encoding='utf-8')
supply=(ROOT/'app/modern_ui_v2130.py').read_text(encoding='utf-8')
shell=(ROOT/'app/modern_ui_v21.py').read_text(encoding='utf-8')
main=(ROOT/'app/main.py').read_text(encoding='utf-8')
api=(ROOT/'app/mobile_api.py').read_text(encoding='utf-8')
js=(ROOT/'mobile_web/app.js').read_text(encoding='utf-8')
css=(ROOT/'mobile_web/app.css').read_text(encoding='utf-8')
idx=(ROOT/'mobile_web/index.html').read_text(encoding='utf-8')
manifest=(ROOT/'mobile_web/manifest.webmanifest').read_text(encoding='utf-8')
sw=(ROOT/'mobile_web/service-worker.js').read_text(encoding='utf-8')
am=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/src/main/AndroidManifest.xml').read_text(encoding='utf-8')
gradle=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/build.gradle').read_text(encoding='utf-8')
activity=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/src/main/java/com/dpntechnology/aqualabsmobile/MainActivity.java').read_text(encoding='utf-8')
scanner=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/src/main/java/com/dpntechnology/aqualabsmobile/ScannerActivity.java').read_text(encoding='utf-8')
fg=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/src/main/res/drawable/ic_launcher_foreground.xml').read_text(encoding='utf-8')
assert 'QA_V2200.py' in build and 'QA_V2210.py' in build and 'DPN_Aqua_Labs_Setup_v2.21.7.exe' in build
for x in ['scrollable_form_dialog','fit_dialog_to_screen','WrapLongRows','dialog._dpn_scroll_area']:
    assert x in safety,x
assert '_scrollable_form_dialog_shared' in modern
assert '_dialog_shell(self,"Edit Supplier" if x else "Add Supplier",680)' in supply
assert 'fit_dialog_to_screen(d,self,780,760' in supply and 'setMinimumSize(640,500)' not in supply
assert 'legacy.stop()' in shell
for x in ['SetupWizard','fit_dialog_to_screen','make_scroll_area']:
    assert x in main,x
# Android launcher/logo: adaptive resource, dark background, existing artwork, no legacy drawable launcher.
assert 'android:icon="@mipmap/ic_launcher"' in am and 'android:roundIcon="@mipmap/ic_launcher_round"' in am
assert '@drawable/dpn_aqua_labs_logo' in fg and '-8dp' not in fg
assert (ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/src/main/res/mipmap-anydpi-v26/ic_launcher.xml').exists()
assert (ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/src/main/res/drawable/ic_stat_dpn.xml').exists()
assert 'R.drawable.ic_stat_dpn' in activity
assert 'purpose":"any maskable"' in manifest and ('?v=180' in idx or '?v=181' in idx or '?v=182' in idx or '?v=183' in idx or '?v=184' in idx)
assert 'object-fit:cover' in css and '.action-sheet #actionBody' in css and 'overflow-y:auto' in css
# Mobile interaction/runtime hardening.
assert 'prompt(' not in js and 'confirm(' not in js
for x in ['AbortController','request timed out','save.disabled=true','receivePO','returnLineFields','PROCESS EXCHANGE','PROCESS GUARANTEE','POST BANK DEPOSIT']:
    assert x in js,x
assert 'onPause()' in activity and 'pauseTimers()' in activity and 'onDestroy()' in activity and 'web.destroy()' in activity
assert 'setOverScrollMode(View.OVER_SCROLL_NEVER)' in activity and 'WebView.setWebContentsDebuggingEnabled(false)' in activity
assert 'catch(Exception ignored)' not in activity and 'catch(Exception ignored)' not in scanner
assert 'b["tendered"] if "tendered" in b' in api
assert ('MOBILE_APP_VERSION = "1.8.0"' in api or 'MOBILE_APP_VERSION = "1.8.1"' in api or 'MOBILE_APP_VERSION = "1.8.2"' in api or 'MOBILE_APP_VERSION = "1.8.3"' in api)
assert ('dpn-aqua-mobile-v1-8-0' in sw or 'dpn-aqua-mobile-v1-8-0-hf1' in sw or 'dpn-aqua-mobile-v1-8-1' in sw or 'dpn-aqua-mobile-v1-8-2' in sw or 'dpn-aqua-mobile-v1-8-3' in sw)
assert ((("versionCode 10800" in gradle and "versionName '1.8.0'" in gradle) or ("versionCode 10801" in gradle and "versionName '1.8.1'" in gradle) or ("versionCode 10802" in gradle and "versionName '1.8.2'" in gradle) or ("versionCode 10803" in gradle and "versionName '1.8.3'" in gradle))) or ("versionCode 10801" in gradle and "versionName '1.8.1'" in gradle) or ("versionCode 10802" in gradle and "versionName '1.8.2'" in gradle) or ("versionCode 10803" in gradle and "versionName '1.8.3'" in gradle)
print('PASS: v2.21.0 A-to-Z responsive dialog, adaptive Android logo, mobile workflow and runtime cleanup is active.')
