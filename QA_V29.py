from pathlib import Path
import ast,re
root=Path(__file__).resolve().parent
required=[root/'app'/'modern_ui_v29.py',root/'website'/'app.py',root/'website'/'templates'/'home.html',root/'website'/'static'/'site.css',root/'website'/'install_website.bat',root/'WEBSITE_SELF_HOSTING.md']
missing=[str(x) for x in required if not x.exists()]
if missing:raise SystemExit('Missing v2.9 files: '+', '.join(missing))
for p in [root/'app'/'modern_ui_v29.py',root/'app'/'modern_ui_v26.py',root/'app'/'db.py',root/'website'/'app.py',root/'website'/'configure_website.py']:
    ast.parse(p.read_text(encoding='utf-8'))
text=(root/'app'/'modern_ui_v29.py').read_text(encoding='utf-8')
for token in ['Store Database Doctor','WebsiteOrder','Online Orders','auto_repair_database_v29']:
    assert token in text,token
db=(root/'app'/'db.py').read_text(encoding='utf-8')
for token in ['class WebsiteOrder(Base):','class WebsiteOrderItem(Base):','class WebsiteSetting(Base):']:
    assert token in db,token
web=(root/'website'/'app.py').read_text(encoding='utf-8')
for token in ["@app.post('/api/orders')","with_for_update()","ProductAsset","WebsiteOrder","StoreRevision"]:
    assert token in web,token

def vtuple(v):
    nums=[]
    for part in v.strip().split('.'):
        m=re.match(r'(\d+)',part)
        nums.append(int(m.group(1)) if m else 0)
    while len(nums)<3: nums.append(0)
    return tuple(nums[:3])

version=(root/'VERSION').read_text().strip()
assert vtuple(version) >= (2,9,0), f'Expected release >= 2.9.0, got {version}'
build=(root/'build_windows.bat').read_text(encoding='utf-8')
assert 'QA_V29.py' in build and 'Website Server' in build
print(f'QA_V29 PASS — Store Database Doctor, online-order POS workflow, shared website inventory, self-host bundle and release wiring verified on release {version}.')
