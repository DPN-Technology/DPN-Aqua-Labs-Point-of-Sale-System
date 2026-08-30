from pathlib import Path
import re

root=Path(__file__).resolve().parent
ver=(root/'VERSION').read_text(encoding='utf-8').strip()
assert tuple(map(int,ver.split('.')[:3])) >= (2,10,9), ver

main=(root/'app'/'main.py').read_text(encoding='utf-8')
db=(root/'app'/'db.py').read_text(encoding='utf-8')
hardware=(root/'app'/'hardware.py').read_text(encoding='utf-8')
v19=(root/'app'/'modern_ui_v19.py').read_text(encoding='utf-8')
v23=(root/'app'/'modern_ui_v23.py').read_text(encoding='utf-8')
v25=(root/'app'/'modern_ui_v25.py').read_text(encoding='utf-8')
retail=(root/'app'/'retail.py').read_text(encoding='utf-8')
retail_hw=(root/'app'/'retail_hardware.py').read_text(encoding='utf-8')
launcher=(root/'launcher.py').read_text(encoding='utf-8')
auth=(root/'app'/'auth.py').read_text(encoding='utf-8')
build=(root/'build_windows.bat').read_text(encoding='utf-8')
integration=(root/'tools'/'integration_test.py').read_text(encoding='utf-8')

# Runtime simulation/demo-data generation is gone.
combined='\n'.join([main,hardware,db])
for bad in ['class Simulator','self.sim=','def simulate_all','def simulate_critical','random.uniform','Simulate All Tanks','Simulate Critical Event']:
    assert bad not in combined, bad
for removed in ['tools/hil_simulator.py','tools/hil_report.py','tests/test_hil.py','docs/HIL_SCENARIOS.md','app/notifications.py','app/permissions.py']:
    assert not (root/removed).exists(), removed
assert 'tools\\hil_simulator.py' not in build

# Fresh databases do not create fake business/aquarium records or default logins.
init_block=db[db.index('def init_db'):db.index('# v1.8 retail workflow extensions')]
for bad in ['Employee(','Product(','Livestock(','Tank(','Device(','Reading(','Alert(','AutomationRule(']:
    assert bad not in init_block, bad
for bad in ['1234','2222','1111','Yellow Tang','QT-01','DISPLAY-01','REEF-01']:
    assert bad not in init_block, bad
assert 'FirstRunAdmin' in main and 'FIRST_RUN_OWNER_CREATE' in launcher


# Employee PINs are hashed; direct plaintext PIN database comparisons are gone.
for token in ['pbkdf2_hmac','verify_employee_pin','set_employee_pin','employee_uses_legacy_pin']:
    assert token in auth, token
assert 'pin_hash:Mapped[str]' in db
for source in [main,v19,v23,v25,(root/'app'/'modern_ui_v2106.py').read_text(encoding='utf-8'),(root/'app'/'modern_ui_v2108.py').read_text(encoding='utf-8')]:
    assert 'Employee.pin == ' not in source

# Shared editable retail rules and customer value controls.
for token in ['class RetailSetting','class PaymentRecord']:
    assert token in db, token
for token in ['calculate_sale_totals','points_earned','tier_for_points']:
    assert token in retail, token
for token in ['Edit Loyalty / Credit','Program Settings','Customer Credit Limit','Store Credit Balance','tax exempt','RETAIL_SETTINGS_EDIT','CUSTOMER_VALUE_EDIT']:
    assert token in v19, token

# Modern register/scanner/card-reader integration boundary.
for token in ['register_scan_or_search','F6','F9','F10','CARD TERMINAL','Hardware Setup','v2109_scanner_status','v2109_payment_status','Barcode']:
    assert token in v23, token
for token in ['edit_retail_hardware_settings','Integrated Payment Bridge API','Standalone External Card Terminal','PaymentRecord','CARD_PAYMENT','payment_mode(self.config)']:
    assert token in v25, token
for token in ['process_bridge_payment','PaymentResult','Authorization','Bearer','PAN/card number, CVV','https','approval without a transaction ID']:
    assert token in retail_hw, token
assert 'Charge $' not in v25

# Critical configuration cleanup: first-run setup must merge, not replace the
# existing paired-terminal/Store-Hub/hardware configuration document.
assert 'self.config=d.values()' not in main
assert 'self.config["facility_name"]' in main and 'self.config["mqtt"]' in main

# Performance cleanup: avoid per-row profile/account queries in the main modern
# product/customer/loyalty list refreshes.
assert 'profiles={x.product_id:x for x in s.query(ProductProfile).all()}' in v23
assert 'profiles={x.customer_id:x for x in s.query(CustomerProfile).all()}' in v23
assert 'spend_by_customer={}' in v19

# Regression tooling must be isolated from the operational database.
assert 'sqlite:///:memory:' in integration
assert 'integration test high temperature' not in integration
assert 'from app.hardware import Simulator' not in integration
assert 'QA_V2109.py' in build
assert r'tools\code_audit.py' in build
assert 'Fernet(key).encrypt' in (root/'app'/'backups.py').read_text(encoding='utf-8')

print('PASS: v2.10.9 production cleanup, clean first-run data, editable retail rules, modern scanner register and real card-reader integration boundary.')
