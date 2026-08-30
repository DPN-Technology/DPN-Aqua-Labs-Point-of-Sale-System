from pathlib import Path
root=Path(__file__).resolve().parent
ver=(root/'VERSION').read_text(encoding='utf-8').strip()
assert tuple(map(int,ver.split('.')[:3])) >= (2,10,6), ver
overlay=(root/'app'/'modern_ui_v2106.py').read_text(encoding='utf-8')
main=(root/'app'/'main.py').read_text(encoding='utf-8')
for token in [
    'class TerminalPinLockDialog',
    'Qt.ApplicationModal',
    'UNLOCK TERMINAL',
    'MANAGER OVERRIDE',
    'SALES LEAD OR ABOVE',
    '_MANAGER_OVERRIDE_ROLES',
    '"Sales Lead"',
    'func.lower(Employee.username)',
    'verify_employee_pin',
    'TERMINAL_LOCK_OVERRIDE',
    'TERMINAL_UNLOCK',
    'btn.clicked.disconnect()',
    'btn.clicked.connect(self.lock_terminal)',
    'QKeySequence("Ctrl+L")',
    'dlg.exec()',
]:
    assert token in overlay, token
assert 'apply_modern_ui_v2106(Main)' in main
# Explicitly guard against reverting to the v2.10.5 full-screen lock behavior.
assert 'showFullScreen()' not in overlay
print('PASS: v2.10.6+ compact terminal PIN lock, forced callback wiring, and Sales Lead+ manager override.')
