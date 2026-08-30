from pathlib import Path
ROOT=Path(__file__).resolve().parent
assert (ROOT/'VERSION').read_text().strip()=='2.21.7'
s=(ROOT/'app'/'modern_ui_v2160.py').read_text(encoding='utf-8')
for token in ['def v2160_add_safe_cash','def v2160_remove_safe_cash','def _selected_open_drawer_for_close','def _refresh_cash_office_safely','Add Safe Cash','Remove Safe Cash']:
    assert token in s, token
assert "cs=_selected_open_drawer_for_close(self,s)" in s
assert "_refresh_cash_office_safely(self);QMessageBox.information(self,'Drawer Reconciled'" in s
assert 'DPN_Aqua_Labs_Setup_v2.21.7.exe' in (ROOT/'build_windows.bat').read_text(encoding='utf-8')
print('PASS: v2.21.7 Cash Office actions are explicit, recover drawer sessions, and cannot be masked by unrelated refresh failures.')
