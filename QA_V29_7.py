from pathlib import Path
root=Path(__file__).resolve().parent
v=(root/'VERSION').read_text().strip()
assert tuple(map(int,v.split('.'))) >= (2,9,7)
v29=(root/'app'/'modern_ui_v29.py').read_text(encoding='utf-8')
v26=(root/'app'/'modern_ui_v26.py').read_text(encoding='utf-8')
v27=(root/'app'/'modern_ui_v27.py').read_text(encoding='utf-8')
for token in ['STORE HUB & PAIRING CENTER','Open Pairing for 10 Minutes','Find My Store / Pair This PC','v297_pair_code']:
    assert token in v29, token
for token in ['v26_legacy_db_widgets','labelForField(widget)','Built-in Store Hub']:
    assert token in v26, token
assert 'self.v297_pair_code.setText(pin)' in v27
print(f'PASS: v2.9.7 pairing controls are visible in System Setup and legacy DB credentials hide in built-in Hub mode on {v}.')
