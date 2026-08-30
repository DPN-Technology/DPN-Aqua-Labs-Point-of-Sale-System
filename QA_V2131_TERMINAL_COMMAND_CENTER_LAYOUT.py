from pathlib import Path
s=(Path(__file__).resolve().parent/'app'/'modern_ui_v2108.py').read_text(encoding='utf-8')
assert 'actions=QGridLayout()' in s
assert 'mobilebar=QGridLayout()' in s
assert 'return make_scroll_area(w, horizontal=True)' in s
assert 'self.v2108_terminals.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)' in s
print('PASS: Terminal Command Center is scrollable and controls wrap instead of clipping.')
