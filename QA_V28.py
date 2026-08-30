from pathlib import Path
import ast,re
root=Path(__file__).parent
p=root/'app'/'modern_ui_v28.py';s=p.read_text(encoding='utf-8');ast.parse(s)
needles=[
 'class HubWizard','Create DPN Store Hub','PostgreSQL.PostgreSQL.16','remoteip=localsubnet','samenet    scram-sha-256',
 'DPN Aqua Labs Store Hub Backup','pg_dump.exe','save_hub_admin_secret','_copy_local_store_to_remote','v28_create_hub',
 "'mode':'network'",'sync_interval_ms',"'is_hub':True"
]
for n in needles: assert n in s,n
sec=(root/'app'/'secrets.py').read_text(encoding='utf-8');assert 'save_hub_admin_secret' in sec and "hub_admin.secret" in sec
main=(root/'app'/'main.py').read_text(encoding='utf-8');assert 'apply_modern_ui_v28(Main)' in main

def vtuple(v):
    nums=[]
    for part in v.strip().split('.'):
        m=re.match(r'(\d+)',part)
        nums.append(int(m.group(1)) if m else 0)
    while len(nums)<3: nums.append(0)
    return tuple(nums[:3])

version=(root/'VERSION').read_text().strip()
assert vtuple(version) >= (2,8,1), f'Expected release >= 2.8.1, got {version}'
iss=(root/'installer'/'DPN_Aqua_Labs.iss').read_text(encoding='utf-8')
assert f'#define MyAppVersion "{version}"' in iss, f'Installer version does not match VERSION ({version})'
assert f'DPN_Aqua_Labs_Setup_v{version}' in iss, f'Installer output name does not match VERSION ({version})'
bat=(root/'build_windows.bat').read_text(encoding='utf-8');assert 'QA_V28.py' in bat
print(f'PASS: v2.8+ one-click Store Hub install/security/backup/migration checks on release {version}.')
