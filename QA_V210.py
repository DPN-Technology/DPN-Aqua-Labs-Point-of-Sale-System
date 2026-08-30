from pathlib import Path
src=Path('app/modern_ui_v210.py').read_text(encoding='utf-8')
main=Path('app/main.py').read_text(encoding='utf-8')
assert tuple(map(int,Path('VERSION').read_text().strip().split('.'))) >= (2,10,0)
for needle in ["mode', '')).lower() == 'embedded_client'", '_active_page_scope', 'current.isAncestorOf(value)', "delattr(self, name)", '_v210_refresh_busy', '_v210_refresh_pending', 'max(5000, configured)', 'REMOTE FAST MODE']:
    assert needle in src, needle
assert 'apply_modern_ui_v210(Main)' in main
# v2.10.9 removed the legacy synthetic telemetry timer entirely; remote fast
# mode no longer needs to stop a timer that should not exist.
assert 'self.timer=QTimer()' not in main
assert 'random.uniform' not in main
print('PASS: v2.10 remote active-page refresh, refresh-storm coalescing, and client sync throttling checks.')
