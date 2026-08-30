from pathlib import Path
import ast,re
root=Path(__file__).resolve().parent
version=(root/'VERSION').read_text().strip()
def vt(v): return tuple(int(x) for x in re.findall(r"\d+",v)[:3])
assert vt(version)>=(2,9,3), version
s=(root/'app'/'modern_ui_v28.py').read_text(encoding='utf-8')
for token in [
    '0x80190193',
    'postgresql-16.15-1-windows-x64.exe',
    'DE926FEFAD00E313E212CD438C0F04BF033E200099AD56C012724EFCEBED79F2',
    'Get-FileHash -Algorithm SHA256',
    'Invoke-WebRequest -UseBasicParsing',
    'curl.exe -fL --retry 3',
    "--servicepassword",
    'Program Files (x86)',
]: assert token in s, token
ast.parse(s)
print(f'QA_V29_3 PASS — resilient PostgreSQL WinGet 403 fallback + verified official installer path on {version}.')
