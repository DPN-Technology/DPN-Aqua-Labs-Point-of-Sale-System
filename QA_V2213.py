"""v2.21.3 / Android Mobile 1.8.0 centralized control regression."""
from pathlib import Path
ROOT=Path(__file__).resolve().parent
api=(ROOT/'app/mobile_api.py').read_text(encoding='utf-8')
db=(ROOT/'app/db.py').read_text(encoding='utf-8')
js=(ROOT/'mobile_web/app.js').read_text(encoding='utf-8')
ui=(ROOT/'app/modern_ui_v2108.py').read_text(encoding='utf-8')
gradle=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/build.gradle').read_text(encoding='utf-8')
main=(ROOT/'mobile_android/DPN_Aqua_Labs_Mobile/app/src/main/java/com/dpntechnology/aqualabsmobile/MainActivity.java').read_text(encoding='utf-8')
assert (ROOT/'VERSION').read_text().strip()in {'2.21.3','2.21.7'}
for token in ['login_enabled','locked','lock_message','force_logout_epoch','last_employee_name','pending_command','pending_command_epoch']:
    assert token in db, token
for token in ['mobile_device_control','FORCE_SIGN_OUT','DISABLE_LOGIN','REVOKE_PAIRING','RELOAD_APP','CLEAR_APP_CACHE','client_command_epoch']:
    assert token in api, token
for token in ['returnToLogin','returnToSetup','force_sign_out','device_locked','client_command','nativeClearCache','nativeBattery']:
    assert token in js, token
for token in ['v2213_toggle_mobile_login','v2213_revoke_mobile_pairing','v2213_force_all_mobile_signout','CLEAR MOBILE CACHE','SIGN OUT ALL MOBILE']:
    assert token in ui, token
assert (('versionCode 10800' in gradle and "versionName '1.8.0'" in gradle) or ('versionCode 10801' in gradle and "versionName '1.8.1'" in gradle) or ('versionCode 10802' in gradle and "versionName '1.8.2'" in gradle) or ('versionCode 10803' in gradle and "versionName '1.8.3'" in gradle))
for token in ['batteryPercent()','reloadApp()','clearAppCache()']:
    assert token in main, token
print('PASS: v2.21.3 Android Mobile 1.8.0 centralized session/device control regression.')
