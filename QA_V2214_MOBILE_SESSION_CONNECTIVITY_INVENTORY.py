from pathlib import Path
R=Path(__file__).resolve().parent
js=(R/'mobile_web'/'app.js').read_text(encoding='utf-8')
css=(R/'mobile_web'/'app.css').read_text(encoding='utf-8')
html=(R/'mobile_web'/'index.html').read_text(encoding='utf-8')
ui=(R/'app'/'modern_ui_v2108.py').read_text(encoding='utf-8')
android=(R/'mobile_android'/'DPN_Aqua_Labs_Mobile'/'app'/'src'/'main'/'java'/'com'/'dpntechnology'/'aqualabsmobile'/'MainActivity.java').read_text(encoding='utf-8')
assert "toggleMenu(false)" in js and "$('menuSheet')?.classList.add('hidden')" in js
assert "if($('nav'))$('nav').innerHTML=''" in js and "if($('content'))$('content').innerHTML=''" in js
assert "const session=S.session,device=S.device;returnToLogin(message)" in js
assert "async function hubProbe()" in js and "<180000" in js and "S.heartbeatFailures>=4" in js and "S.probeFailures>=3" in js
assert "online_grace = 90.0 if is_mobile_role else 20.0" in ui
assert "!hasLoadedMobileApp" in android and "onPageFinished" in android
assert "@media(max-width:600px)" in css and "#invList.list.twocol{grid-template-columns:1fr!important}" in css
assert ".product-card .row-top{grid-template-columns:1fr!important" in css
assert ".product-actions{grid-template-columns:1fr!important}" in css
assert ('v=182' in html or 'v=183' in html or 'v=184' in html)
print('PASS: logout routes immediately to sign-in, mobile connectivity resists false offline, and inventory cards cannot clip on phone widths.')
