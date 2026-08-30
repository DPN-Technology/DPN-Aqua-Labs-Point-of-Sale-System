from pathlib import Path
ROOT=Path(__file__).resolve().parent
ui=(ROOT/'app'/'ui_safety.py').read_text(encoding='utf-8')
cash=(ROOT/'app'/'modern_ui_v2160.py').read_text(encoding='utf-8')
vi=(ROOT/'installer'/'windows_version_info.txt').read_text(encoding='utf-8')
assert (ROOT/'VERSION').read_text().strip()=='2.21.7'
assert 'item.stretch()' not in ui
assert 'body_layout.addWidget(widget)' in ui and 'body_layout.addLayout(item.layout())' in ui
for handler in ['v2160_add_safe_cash','v2160_remove_safe_cash','close_cash_v2160']:
    assert f'def {handler}' in cash
assert cash.count('scroll_layout_above_footer(') >= 8
assert 'filevers=(2, 21, 7, 0)' in vi and 'prodvers=(2, 21, 7, 0)' in vi
print('PASS: v2.21.7 removes the PySide6 QLayoutItem.stretch runtime crash from Cash Office dialogs.')
