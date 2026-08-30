from pathlib import Path
import re
root=Path(__file__).resolve().parent
v=(root/'VERSION').read_text().strip()
parts=tuple(int(x) for x in v.split('.'))
assert parts >= (2,9,5), v
s=(root/'app'/'modern_ui_v28.py').read_text(encoding='utf-8')
# The one-click wizard must be impossible to route into PostgreSQL install logic.
server=s[s.index('    def _build_server(self):'):s.index('    def _build_protection(self):')]
run=s[s.index('    def run(self):'):s.index('    def _worker_embedded(self,opts):')]
assert 'Built-in DPN Store Hub' in server
assert 'PostgreSQL 16 (Advanced' not in server
assert 'self.engine.currentIndex()==0' not in run
assert "target=self._worker_embedded" in run
assert "target=self._worker," not in run
assert 'No PostgreSQL download or external database installer will be used' in run
# Embedded transport and launcher hooks must still exist.
assert (root/'app'/'remote_sqlite.py').exists()
launcher=(root/'launcher.py').read_text(encoding='utf-8')
assert '--hub-server' in launcher and '_ensure_builtin_hub' in launcher
print(f'PASS: v2.9.5+ built-in-only Store Hub wizard regression checks on release {v}.')
