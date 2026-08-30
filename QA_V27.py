from pathlib import Path
import ast,re
root=Path(__file__).parent
p=root/'app'/'modern_ui_v27.py'
s=p.read_text(encoding='utf-8')
ast.parse(s)
for needle in ['PAIR_PORT=47821','def v27_discover','def v27_join_selected','def v27_enable_pairing','Fernet','Store Network Center','Open Pairing for 10 Minutes','Find My Store']:
    assert needle in s, needle
main=(root/'app'/'main.py').read_text(encoding='utf-8')
assert 'apply_modern_ui_v27(Main)' in main
assert '("Store Network","Store Network")' in main
assert tuple(map(int,(root/'VERSION').read_text().strip().split('.'))) >= (2,7,0)
iss=(root/'installer'/'DPN_Aqua_Labs.iss').read_text(encoding='utf-8')
assert '#define MyAppVersion' in iss
assert 'DPN_Aqua_Labs_Setup_v' in iss
print('PASS: v2.7 Store Mesh discovery/pairing/version checks.')
