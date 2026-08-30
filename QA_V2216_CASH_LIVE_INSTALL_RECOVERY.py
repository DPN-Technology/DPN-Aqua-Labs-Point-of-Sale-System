from pathlib import Path
ROOT=Path(__file__).resolve().parent
src=(ROOT/'app'/'modern_ui_v2160.py').read_text(encoding='utf-8')
assert (ROOT/'VERSION').read_text().strip()=='2.21.7'
# Custom executive roles must be recognized by the actual cash-office authority gate.
for role in ["'ceo'","'coo'","'cfo'","'cto'","'cio'","'cso'","'csoo'","'cmo'","'cdo'","'clo'"]:
    assert role in src, role
assert "role_key.startswith('chief ')" in src
# Close Drawer must recover a drawer owned by this operator even if an obsolete node link exists.
assert "CashSession.employee_id==eid" in src
assert "if len(mine)==1:" in src
assert "if len(opens)==1:" in src
# Blank manual reference must no longer abort the transaction.
assert "Manual Safe Cash funding by" in src
assert "Enter a reference so the Safe Cash movement has an audit trail" not in src
# Actual UI buttons must route to the hardened handlers.
assert "('Add Safe Cash',self.v2160_add_safe_cash)" in src
assert "('Remove Safe Cash',self.v2160_remove_safe_cash)" in src
assert "('Close & Reconcile',self.close_cash" in src
print('PASS: v2.21.7 Cash Office live-install recovery regression.')
