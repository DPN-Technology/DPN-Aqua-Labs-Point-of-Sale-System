"""Static startup regression audit for DPN Aqua Labs UI overlays."""
from pathlib import Path
import re, sys
root=Path(__file__).resolve().parent/'app'
files=list(root.glob('modern_ui*.py'))+[root/'main.py']
methods=set()
for p in files:
    text=p.read_text(encoding='utf-8',errors='ignore')
    methods.update(re.findall(r'^def\s+([A-Za-z_]\w*)\s*\(',text,re.M))
    methods.update(re.findall(r'Main\.([A-Za-z_]\w*)\s*=',text))
main=(root/'main.py').read_text(encoding='utf-8',errors='ignore')
methods.update(re.findall(r'^    def\s+([A-Za-z_]\w*)\s*\(',main,re.M))
missing=[]
for p in files:
    text=p.read_text(encoding='utf-8',errors='ignore')
    for m in re.finditer(r'\.connect\(self\.([A-Za-z_]\w*)\)',text):
        name=m.group(1)
        # QApplication/QDialog/QWidget inherited callbacks intentionally excluded.
        if name in {'accept','reject','close'}: continue
        if name not in methods:
            missing.append((p.name,text.count('\n',0,m.start())+1,name))
if missing:
    print('FAILED: unresolved UI callbacks:')
    for f,line,name in missing: print(f'  {f}:{line}: self.{name}')
    raise SystemExit(1)
print(f'PASS: {len(methods)} known methods; no unresolved UI callback references.')


# Cross-version compatibility guards for pages overridden by newer UI layers.
v24=(root/'modern_ui_v24.py').read_text(encoding='utf-8',errors='ignore')
v19=(root/'modern_ui_v19.py').read_text(encoding='utf-8',errors='ignore')
compat_checks={
    'v24 time-clock aliases legacy status label': 'self.v19_clock_status=self.v24_clock_status' in v24,
    'v19 time refresh guards legacy status label': "hasattr(self,'v19_clock_status')" in v19,
    'v19 time refresh does not overwrite v24 seven-column table': 'self.v19_time_entries.columnCount()==5' in v19,
}
failed=[name for name,ok in compat_checks.items() if not ok]
if failed:
    print('FAILED: cross-version UI compatibility checks:')
    for name in failed: print('  '+name)
    raise SystemExit(1)
print('PASS: cross-version time-clock compatibility checks.')

v25=(root/'modern_ui_v25.py').read_text(encoding='utf-8',errors='ignore')
db=(root/'db.py').read_text(encoding='utf-8',errors='ignore')
v25_checks={
    'cash tender audit table exists': 'class CashTenderAudit' in db,
    'break entry table exists': 'class BreakEntry' in db,
    'cash checkout records actual change': 'actual_change' in v25 and 'CashTenderAudit(' in v25,
    'cash reports render signed variance': '_signed_money' in v25 and 'v25_cash_tx' in v25,
    'cash drawer uses net cash': 'net_cash' in v25 and 'close_cash_v25' in v25,
    'time clock tracks breaks': 'v25_start_break' in v25 and 'v25_end_break' in v25,
    'v25 page mapping includes store ops': '"Cash Drawer":cash_drawer_v25' in v25 and '"Reports":reports_v25' in v25 and '"End of Day":end_of_day_v25' in v25,
}
failed=[name for name,ok in v25_checks.items() if not ok]
if failed:
    print('FAILED: v2.5 store operations checks:')
    for name in failed: print('  '+name)
    raise SystemExit(1)
print('PASS: v2.5 register, cash reconciliation and workforce checks.')

# v2.6 network architecture regression checks.
network_src=(root/'modern_ui_v26.py').read_text(encoding='utf-8')
db_src=(root/'db.py').read_text(encoding='utf-8')
# Do not require the obsolete v2.6 UI label "Store Network (PostgreSQL)".
# Newer releases use the built-in encrypted Store Hub by default while keeping
# PostgreSQL only as an optional legacy/advanced backend. Validate the durable
# multi-terminal architecture instead of a historical display string.
for token in ['StoreNode','StoreRevision','Migrate Local Data','v26_sync_tick']:
    if token not in network_src and token not in db_src:
        raise SystemExit(f'FAIL: v2.6 network requirement missing: {token}')
if not any(token in network_src for token in ['Built-in Store Hub','Store Network','Store Hub']):
    raise SystemExit('FAIL: v2.6+ network UI requirement missing: Store Hub / Store Network')
for token in ['ProductAsset','CashSessionTerminal','pool_pre_ping','postgresql+psycopg']:
    if token not in db_src:
        raise SystemExit(f'FAIL: v2.6 shared-data requirement missing: {token}')
print('PASS: v2.6 multi-terminal network architecture checks.')
