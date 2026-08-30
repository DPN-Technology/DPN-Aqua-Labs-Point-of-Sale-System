from pathlib import Path
root=Path(__file__).resolve().parent
v=(root/'VERSION').read_text().strip()
parts=tuple(int(x) for x in v.split('.'))
assert parts >= (2,9,6), v
ui=(root/'app'/'modern_ui_v26.py').read_text(encoding='utf-8')
ui29=(root/'app'/'modern_ui_v29.py').read_text(encoding='utf-8')
db=(root/'app'/'db.py').read_text(encoding='utf-8')
remote=(root/'app'/'remote_sqlite.py').read_text(encoding='utf-8')
# Current releases must recognize the built-in Hub and must retain its remote transport.
assert 'Built-in Store Hub' in ui or 'Built-in Store Hub' in ui29
assert 'RemoteSQLite' in remote or 'remote_sqlite' in db or 'remote_sqlite' in ui29
# 47822 is the Store Hub port and must not be hard-coded as a PostgreSQL default.
assert '47822' in (ui+ui29+remote)
# Legacy PostgreSQL support may exist, but built-in Hub routing must exist independently.
assert 'embedded_hub' in (ui+ui29+db) or 'paired_hub' in (ui+ui29+db)
print(f'PASS: v2.9.6+ built-in Store Hub engine routing checks on release {v}.')
