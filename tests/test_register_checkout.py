import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class RegisterCheckoutTests(unittest.TestCase):
    def test_concurrent_desktop_drawer_open_creates_one_session(self):
        script = """
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch
from sqlalchemy import event
from app.db import CashSession, Employee, Session, engine, init_db
from app import modern_ui_v25 as register

init_db()
with Session() as session:
    employee = Employee(username='qa', name='QA', role='Cashier')
    session.add(employee)
    session.commit()
    employee_id = employee.id

first_read, second_read = threading.Event(), threading.Event()
thread_state = threading.local()
@event.listens_for(engine, 'after_cursor_execute')
def synchronize_open_checks(connection, cursor, statement, parameters, context, executemany):
    query = statement.lower()
    if getattr(thread_state,'role',None) and 'from cash_sessions' in query and 'where cash_sessions.status' in query and not getattr(thread_state,'waited',False):
        thread_state.waited = True
        if thread_state.role == 'first':
            first_read.set()
            second_read.wait(timeout=2)
        else:
            second_read.set()

class Window:
    def __init__(self):
        self.e = SimpleNamespace(id=employee_id, role='Cashier')
        self.config = {'network':{'node_id':'qa-terminal','node_name':'QA Terminal'}}
    def refresh(self): pass

def open_drawer(role):
    thread_state.role = role
    if role == 'second': assert first_read.wait(timeout=10)
    register.open_cash_v25(Window())

with patch.object(register.QInputDialog, 'getDouble', return_value=(100.0,True)), \\
     patch.object(register.QMessageBox, 'information'), \\
     patch.object(register.QMessageBox, 'warning'), \\
     patch.object(register.QMessageBox, 'critical'):
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(open_drawer, role) for role in ('first','second')]
        for future in futures: future.result(timeout=30)
with Session() as session:
    assert session.query(CashSession).filter_by(status='OPEN').count() == 1
"""
        self._run_isolated(script)

    def test_concurrent_register_sales_cannot_sell_the_same_unit(self):
        script = """
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch
from app.db import Employee, Product, Sale, Session, init_db
from app import modern_ui_v25 as register

init_db()
with Session() as session:
    employee = Employee(username='test', name='Test', role='Cashier')
    product = Product(sku='LAST', barcode='LAST', name='Last item', category='Test', price=10, quantity=1)
    session.add_all([employee, product])
    session.commit()
    employee_id, product_id = employee.id, product.id

class Discount:
    def value(self): return 0
    def setValue(self, value): pass

class Register:
    def __init__(self):
        product = SimpleNamespace(id=product_id, name='Last item', price=10, taxable=True)
        self.cart = {product_id: {'p': product, 'qty': 1}}
        self.disc = Discount()
        self.e = SimpleNamespace(id=employee_id)
    def make_receipt(self, sale): pass
    def render_v19(self): pass
    def refresh(self): pass

barrier = threading.Barrier(2)
thread_state = threading.local()
original_lock = register._lock_product

def synchronized_lock(session, product_id):
    product = original_lock(session, product_id)
    if not getattr(thread_state, 'waited', False):
        thread_state.waited = True
        barrier.wait(timeout=10)
    return product

errors = []
with patch.object(register, '_lock_product', synchronized_lock), \\
     patch.object(register.QMessageBox, 'question', return_value=register.QMessageBox.Yes), \\
     patch.object(register.QMessageBox, 'critical', side_effect=lambda *args: errors.append(args)), \\
     patch.object(register.QMessageBox, 'information'):
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(register.checkout_v25, Register(), 'Other') for _ in range(2)]
        for future in futures:
            future.result(timeout=30)

with Session() as session:
    assert session.query(Sale).count() == 1
    assert session.get(Product, product_id).quantity == 0
assert len(errors) == 1
"""
        self._run_isolated(script)

    def test_desktop_cash_checkout_locks_the_open_drawer(self):
        script = """
from types import SimpleNamespace
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QDialog, QWidget
from app.db import CashSession, CashSessionTerminal, Employee, Product, Session, init_db
from app import modern_ui_v25 as register

app = QApplication.instance() or QApplication([])
init_db()
with Session() as session:
    employee = Employee(username='cashier', name='Cashier', role='Cashier')
    product = Product(sku='DESK-CASH', barcode='DESK-CASH', name='Cash item', category='Test', price=10, quantity=5, taxable=True)
    session.add_all([employee, product])
    session.flush()
    employee_id = employee.id
    product_id = product.id
    drawer = CashSession(employee_id=employee_id, opening=100, status='OPEN')
    session.add(drawer)
    session.flush()
    session.add(CashSessionTerminal(cash_session_id=drawer.id, node_id='qa-terminal', node_name='QA Terminal'))
    drawer_id = drawer.id
    session.commit()

class Discount:
    def value(self): return 0
    def setValue(self, value): pass

class Register(QWidget):
    def __init__(self):
        super().__init__()
        self.cart = {product_id: {'p': SimpleNamespace(id=product_id, name='Cash item', price=10, taxable=True), 'qty': 1}}
        self.disc = Discount()
        self.e = SimpleNamespace(id=employee_id, role='Cashier')
        self.config = {'network': {'node_id': 'qa-terminal', 'node_name': 'QA Terminal'}}
    def make_receipt(self, sale): pass
    def render_v19(self): pass
    def refresh(self): pass

locked=[]
original=register._lock_open_cash_session
def tracking_lock(session, drawer_id):
    locked.append(drawer_id)
    return original(session, drawer_id)

with patch.object(register, '_open_cash_session_for_terminal', return_value=SimpleNamespace(id=drawer_id)), \\
     patch.object(register, '_lock_open_cash_session', side_effect=tracking_lock), \\
     patch.object(register.QDialog, 'exec', return_value=QDialog.Accepted), \\
     patch.object(register.QMessageBox, 'information'), \\
     patch.object(register.QMessageBox, 'question', return_value=register.QMessageBox.Yes), \\
     patch.object(register.QMessageBox, 'critical'), \\
     patch('app.register_peripherals.kick_cash_drawer', return_value=(True, '')):
    register.checkout_v25(Register(), 'Cash')

assert locked == [drawer_id], locked
"""
        self._run_isolated(script)

    def test_approved_card_recording_failure_warns_against_recharging(self):
        script = """
from types import SimpleNamespace
from unittest.mock import patch
from app.db import Employee, Product, Sale, Session, init_db
from app import modern_ui_v25 as register

init_db()
with Session() as session:
    employee = Employee(username='test', name='Test', role='Cashier')
    product = Product(sku='CARD', barcode='CARD', name='Card item', category='Test', price=10, quantity=1)
    session.add_all([employee, product])
    session.commit()
    employee_id, product_id = employee.id, product.id

class Discount:
    def value(self): return 0

window = SimpleNamespace(cart={product_id: {'p': SimpleNamespace(id=product_id, name='Card item', price=10, taxable=True), 'qty': 1}},
                         disc=Discount(), e=SimpleNamespace(id=employee_id), config={})
approval = SimpleNamespace(approved=True, external_id='test-approval', provider='Mock bridge', auth_code='', message='')
with patch.object(register, 'payment_mode', return_value='bridge'), \\
     patch.object(register, '_run_bridge_payment', return_value=approval), \\
     patch.object(register, '_lock_product', return_value=SimpleNamespace(quantity=0)), \\
     patch.object(register.QMessageBox, 'critical') as critical:
    register.checkout_v25(window, 'Card')

message = critical.call_args.args[2]
assert 'APPROVED' in message and 'Do NOT charge' in message and 'test-approval' in message
with Session() as session:
    assert session.query(Sale).count() == 0
    assert session.get(Product, product_id).quantity == 1
"""
        self._run_isolated(script)

    def _run_isolated(self, script):
        with tempfile.TemporaryDirectory() as temporary:
            env = {key: value for key, value in os.environ.items() if not key.startswith("DPN_")}
            env.update({
                "LOCALAPPDATA": temporary,
                "APPDATA": temporary,
                "USERPROFILE": temporary,
                "HOME": temporary,
                "DPN_FORCE_LOCAL_DATABASE": "1",
                "QT_QPA_PLATFORM": "offscreen",
                "PYTHONDONTWRITEBYTECODE": "1",
            })
            result = subprocess.run(
                [sys.executable, "-c", script], cwd=ROOT, env=env,
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()