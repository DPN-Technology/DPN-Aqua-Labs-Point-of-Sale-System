"""v2.13.1 regression: live-stock editor remains usable at Windows display scaling."""
from pathlib import Path
ROOT=Path(__file__).resolve().parent
assert (ROOT/'VERSION').read_text(encoding='utf-8').strip() in {'2.21.0','2.21.1','2.21.2','2.21.3','2.21.7'}
ui=(ROOT/'app'/'modern_ui_v2130.py').read_text(encoding='utf-8')
for marker in ['QScrollArea','scroll.setWidgetResizable(True)','outer.addWidget(scroll,1)','footer_layout','Save Live Stock','save_btn.setDefault(True)','fit_dialog_to_screen(d,self,780,760','d.setSizeGripEnabled(True)']:
    assert marker in ui, marker
# The Save footer must be outside/after the scroll body, so it cannot scroll off-screen.
assert ui.index('outer.addWidget(scroll,1)', ui.index('def _livestock_dialog')) < ui.index('outer.addWidget(footer)', ui.index('def _livestock_dialog'))
build=(ROOT/'build_windows.bat').read_text(encoding='utf-8')
assert 'QA_V2130_1.py' in build
assert 'DPN_Aqua_Labs_Setup_v2.21.7.exe' in build
print('PASS: v2.13.1 scrollable Live Stock editor with fixed Save/Cancel footer.')
