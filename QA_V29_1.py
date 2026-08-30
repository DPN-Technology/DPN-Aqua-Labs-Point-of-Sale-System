from pathlib import Path
import ast,re
root=Path(__file__).resolve().parent
version=(root/'VERSION').read_text().strip()
def vt(v):return tuple(int(x) for x in re.findall(r'\d+',v)[:3])
assert vt(version)>=(2,9,1), version
src=(root/'app'/'modern_ui_v29.py').read_text(encoding='utf-8')
v28=(root/'app'/'modern_ui_v28.py').read_text(encoding='utf-8')
for token in ['_postgres_services','Get-CimInstance Win32_Service','_local_pg_detection','range(5432,5441)','_launch_hub_repair_wizard','Auto-detected local port','node_role\':\'Store Hub']:
    assert token in src, token
# v2.10.9 removed the dead wizard-only PostgreSQL port helper. Legacy diagnostics
# still understand postgresql.conf, while the one-click wizard remains built-in-only.
assert '_find_existing_pg_port' not in v28
assert 'postgresql.conf' in v28
assert 'Built-in DPN Store Hub' in v28 and "target=self._worker_embedded" in v28
ast.parse(src);ast.parse(v28)
print(f'QA_V29_1 PASS — database diagnostics plus built-in Hub repair routing verified on {version}.')
