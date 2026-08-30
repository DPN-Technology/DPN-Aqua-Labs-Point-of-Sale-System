from pathlib import Path
import ast,re
root=Path(__file__).resolve().parent
p=root/'app'/'modern_ui_v28.py'
s=p.read_text(encoding='utf-8')
assert '${{env:USERNAME}}' in s, 'PowerShell env expression is not escaped for Python f-string generation'
tree=ast.parse(s)
for node in ast.walk(tree):
    if isinstance(node, ast.FunctionDef) and node.name=='_make_bootstrap_script':
        bad=[]
        for sub in ast.walk(node):
            if isinstance(sub, ast.FormattedValue) and isinstance(sub.value, ast.Name) and sub.value.id=='env':
                bad.append(sub.lineno)
        assert not bad, f'bootstrap f-string still evaluates Python name env at lines {bad}'
        break
else:
    raise AssertionError('_make_bootstrap_script not found')
version=(root/'VERSION').read_text().strip(); assert tuple(map(int,version.split('.')[:3])) >= (2,9,2), version
print('PASS: v2.9.2+ Store Hub bootstrap PowerShell f-string escaping regression check.')
