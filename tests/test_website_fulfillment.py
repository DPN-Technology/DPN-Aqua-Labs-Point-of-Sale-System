import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class WebsiteFulfillmentTests(unittest.TestCase):
    def test_concurrent_fulfillment_has_one_outcome(self):
        script = """
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch
from sqlalchemy import event
from app.db import Employee, Product, Sale, Session, WebsiteOrder, WebsiteOrderItem, engine, init_db
from app import modern_ui_v29 as orders

init_db()
with Session() as session:
    employee = Employee(username='test', name='Test', role='Cashier')
    session.add(employee)
    session.flush()
    employee_id = employee.id
    cases = []
    for number in range(7):
        product = Product(sku=f'SKU-{number}', barcode=f'BAR-{number}', name='Reserved item',
                          category='Test', price=10, quantity=0)
        order = WebsiteOrder(order_number=f'TEST-{number}', status='NEW', payment_status='PENDING',
                             subtotal=10, tax=0, total=10)
        session.add_all([product, order])
        session.flush()
        session.add(WebsiteOrderItem(order_id=order.id, product_id=999999 if number == 6 else product.id, product_name=product.name,
                                     sku=product.sku, quantity=1, unit_price=10, line_total=10))
        cases.append((order.id, product.id))
    session.commit()

current = {'barrier': None, 'failure': None}
@event.listens_for(engine, 'after_cursor_execute')
def synchronize_order_reads(connection, cursor, statement, parameters, context, executemany):
    query = statement.lower()
    if threading.current_thread().name.startswith('fulfillment-race') and 'from website_orders' in query and 'where website_orders.id' in query:
        current['barrier'].wait(timeout=10)

@event.listens_for(engine, 'before_cursor_execute')
def fail_selected_write(connection, cursor, statement, parameters, context, executemany):
    query = statement.lower().lstrip()
    if current['failure'] == 'sale' and query.startswith('insert into sales'):
        raise RuntimeError('simulated sale write failure')
    if current['failure'] == 'stock' and query.startswith('update products'):
        raise RuntimeError('simulated stock write failure')

class Window:
    def __init__(self, order_id):
        self.order_id = order_id
        self.e = SimpleNamespace(id=employee_id)
    def refresh(self): pass

def race(order_id, actions):
    current['barrier'] = threading.Barrier(2)
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix='fulfillment-race') as pool:
        futures = [pool.submit(action, Window(order_id)) for action in actions]
        for future in futures:
            future.result(timeout=30)

errors = []
with patch.object(orders, '_selected_order_id', side_effect=lambda window: window.order_id), \\
     patch.object(orders, 'refresh_online_orders_v29'), \\
     patch.object(orders, 'show_online_order_v29'), \\
     patch.object(orders.QInputDialog, 'getItem', return_value=('Other', True)), \\
     patch.object(orders.QMessageBox, 'question', return_value=orders.QMessageBox.Yes), \\
     patch.object(orders.QMessageBox, 'information'), \\
    patch.object(orders.QMessageBox, 'warning'), \\
    patch.object(orders.QMessageBox, 'critical', side_effect=lambda *args: errors.append(args)):
    race(cases[0][0], [orders.complete_online_order_v29, orders.complete_online_order_v29])
    race(cases[1][0], [orders.cancel_online_order_v29, orders.cancel_online_order_v29])
    race(cases[2][0], [orders.complete_online_order_v29, orders.cancel_online_order_v29])
    current['failure'] = 'sale'
    orders.complete_online_order_v29(Window(cases[3][0]))
    current['failure'] = 'stock'
    orders.cancel_online_order_v29(Window(cases[4][0]))
    current['failure'] = None
    race(cases[5][0], [orders.complete_online_order_v29,
                        lambda window: orders.set_online_order_status_v29(window, 'READY')])
    orders.cancel_online_order_v29(Window(cases[6][0]))

assert len(errors) == 3
assert all('verify' in args[2].lower() for args in errors)

with Session() as session:
    completed = session.get(WebsiteOrder, cases[0][0])
    assert completed.status == 'COMPLETED' and completed.sale_id is not None
    assert session.query(Sale).filter_by(id=completed.sale_id).count() == 1
    assert session.get(Product, cases[0][1]).quantity == 0
    cancelled = session.get(WebsiteOrder, cases[1][0])
    assert cancelled.status == 'CANCELLED' and cancelled.sale_id is None
    assert session.get(Product, cases[1][1]).quantity == 1
    mixed = session.get(WebsiteOrder, cases[2][0])
    if mixed.status == 'COMPLETED':
        assert mixed.sale_id is not None and session.get(Product, cases[2][1]).quantity == 0
    else:
        assert mixed.status == 'CANCELLED' and mixed.sale_id is None
        assert session.get(Product, cases[2][1]).quantity == 1
    ready_race = session.get(WebsiteOrder, cases[5][0])
    assert ready_race.status == 'COMPLETED' and ready_race.sale_id is not None
    assert session.get(Product, cases[5][1]).quantity == 0
    assert session.query(Sale).count() == (3 if mixed.status == 'COMPLETED' else 2)
    for order_id, product_id in cases[3:5] + cases[6:7]:
        order = session.get(WebsiteOrder, order_id)
        assert order.status == 'NEW' and order.payment_status == 'PENDING' and order.sale_id is None
        assert session.get(Product, product_id).quantity == 0
"""
        self._run_isolated(script)

    def test_fulfillment_over_store_hub_transport(self):
        script = """
import threading
from types import SimpleNamespace
from unittest.mock import patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.db import DB, Employee, Product, Sale, Session, WebsiteOrder, WebsiteOrderItem, init_db
from app import modern_ui_v29 as orders
from app.remote_sqlite import RemoteConnection, StoreHubServer, generate_key

init_db()
with Session() as session:
    employee = Employee(username='test', name='Test', role='Cashier')
    session.add(employee)
    session.flush()
    employee_id = employee.id
    cases = []
    for number in range(2):
        product = Product(sku=f'HUB-{number}', barcode=f'HUB-{number}', name='Reserved', category='Test', price=10, quantity=0)
        order = WebsiteOrder(order_number=f'HUB-{number}', status='NEW', payment_status='PENDING', subtotal=10, tax=0, total=10)
        session.add_all([product, order])
        session.flush()
        session.add(WebsiteOrderItem(order_id=order.id, product_id=product.id, product_name=product.name,
                                     sku=product.sku, quantity=1, unit_price=10, line_total=10))
        cases.append((order.id, product.id))
    session.commit()

key = generate_key()
server = StoreHubServer(('127.0.0.1', 0), DB, key)
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()
port = server.server_address[1]
remote_engine = create_engine('sqlite://', creator=lambda: RemoteConnection('127.0.0.1', port, key))

class Window:
    def __init__(self, order_id):
        self.order_id = order_id
        self.e = SimpleNamespace(id=employee_id)
    def refresh(self): pass

try:
    with patch.object(orders, 'Session', sessionmaker(bind=remote_engine, expire_on_commit=False)), \\
         patch.object(orders, '_selected_order_id', side_effect=lambda window: window.order_id), \\
         patch.object(orders, 'refresh_online_orders_v29'), \\
         patch.object(orders, 'show_online_order_v29'), \\
         patch.object(orders.QInputDialog, 'getItem', return_value=('Other', True)), \\
         patch.object(orders.QMessageBox, 'question', return_value=orders.QMessageBox.Yes), \\
         patch.object(orders.QMessageBox, 'information'), \\
         patch.object(orders.QMessageBox, 'warning'), \\
         patch.object(orders.QMessageBox, 'critical') as critical:
        orders.complete_online_order_v29(Window(cases[0][0]))
        orders.cancel_online_order_v29(Window(cases[1][0]))
        assert not critical.called
    with Session() as session:
        completed = session.get(WebsiteOrder, cases[0][0])
        cancelled = session.get(WebsiteOrder, cases[1][0])
        assert completed.status == 'COMPLETED' and completed.sale_id is not None
        assert cancelled.status == 'CANCELLED' and cancelled.sale_id is None
        assert session.get(Product, cases[0][1]).quantity == 0
        assert session.get(Product, cases[1][1]).quantity == 1
        assert session.query(Sale).count() == 1
finally:
    remote_engine.dispose()
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)
"""
        self._run_isolated(script)

    def test_pickup_payment_requires_drawer_or_terminal_reference(self):
        script = """
from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import patch
from sqlalchemy import event
from app.db import CashSession, CashTenderAudit, Employee, PaymentRecord, Product, Sale, Session, WebsiteOrder, WebsiteOrderItem, engine, init_db
from app import modern_ui_v29 as orders

init_db()
with Session() as session:
    employee = Employee(username='qa', name='QA', role='Cashier')
    session.add(employee)
    session.flush()
    employee_id = employee.id
    cases = []
    for number in range(7):
        product = Product(sku=f'PAY-{number}', barcode=f'PAY-{number}', name='Reserved', category='Test', price=10, quantity=0)
        order = WebsiteOrder(order_number=f'PAY-{number}', status='NEW', payment_status='PENDING', subtotal=10, tax=0, total=10)
        session.add_all([product, order])
        session.flush()
        session.add(WebsiteOrderItem(order_id=order.id, product_id=product.id, product_name=product.name,
                                     sku=product.sku, quantity=1, unit_price=10, line_total=10))
        cases.append(order.id)
    session.commit()

class Window:
    def __init__(self, order_id, role='Cashier'):
        self.order_id = order_id
        self.e = SimpleNamespace(id=employee_id, role=role)
        self.config = {'network':{}}
    def refresh(self): pass

approval = SimpleNamespace(approved=True, provider='QA terminal', external_id='QA-REFERENCE', auth_code='', message='')
with patch.object(orders, '_selected_order_id', side_effect=lambda window: window.order_id), \\
     patch.object(orders, 'refresh_online_orders_v29'), \\
     patch.object(orders, 'show_online_order_v29'), \\
     patch.object(orders.QMessageBox, 'information'), \\
     patch.object(orders.QMessageBox, 'warning') as warning, \\
     patch.object(orders.QMessageBox, 'critical'), \\
     patch.object(orders.QMessageBox, 'question', return_value=orders.QMessageBox.Yes), \\
     patch.object(orders.QInputDialog, 'getItem', return_value=('Cash at Pickup', True)), \\
     patch.object(orders.QInputDialog, 'getDouble', side_effect=[(20.0, True), (10.0, True)]):
    orders.complete_online_order_v29(Window(cases[0]))
    with Session() as session:
        assert session.get(WebsiteOrder, cases[0]).status == 'NEW'
        assert session.query(Sale).count() == 0
        drawer = CashSession(employee_id=employee_id, opening=100, status='OPEN')
        session.add(drawer)
        session.commit()
        drawer_id = drawer.id
    assert warning.called
    orders.complete_online_order_v29(Window(cases[0]))

with patch.object(orders, '_selected_order_id', side_effect=lambda window: window.order_id), \\
     patch.object(orders, 'refresh_online_orders_v29'), \\
     patch.object(orders.QMessageBox, 'information'), \\
     patch.object(orders.QMessageBox, 'warning'), \\
     patch.object(orders.QMessageBox, 'critical'), \\
     patch.object(orders.QInputDialog, 'getItem', return_value=('Card at Pickup', True)), \\
     patch.object(orders, '_standalone_card_payment', return_value=None, create=True) as terminal:
    orders.complete_online_order_v29(Window(cases[1]))
    with Session() as session:
        assert session.get(WebsiteOrder, cases[1]).status == 'NEW'
    terminal.return_value = approval
    orders.complete_online_order_v29(Window(cases[1]))

with patch.object(orders, '_selected_order_id', side_effect=lambda window: window.order_id), \\
     patch.object(orders, 'refresh_online_orders_v29'), \\
     patch.object(orders.QMessageBox, 'information'), \\
     patch.object(orders.QMessageBox, 'warning'), \\
     patch.object(orders.QMessageBox, 'critical'), \\
     patch.object(orders.QInputDialog, 'getItem', return_value=('Website / Online', True)), \\
     patch.object(orders.QInputDialog, 'getText', side_effect=[('', True), ('ONLINE-REFERENCE', True)]):
    orders.complete_online_order_v29(Window(cases[2]))
    with Session() as session:
        assert session.get(WebsiteOrder, cases[2]).status == 'NEW'
    orders.complete_online_order_v29(Window(cases[2]))

def fail_sale(connection, cursor, statement, parameters, context, executemany):
    if statement.lower().lstrip().startswith('insert into sales'):
        raise RuntimeError('simulated sale write failure')
event.listen(engine, 'before_cursor_execute', fail_sale)
try:
    with patch.object(orders, '_selected_order_id', side_effect=lambda window: window.order_id), \\
         patch.object(orders.QMessageBox, 'critical') as critical, \\
         patch.object(orders.QMessageBox, 'warning'), \\
         patch.object(orders.QInputDialog, 'getItem', return_value=('Card at Pickup', True)), \\
         patch.object(orders, '_standalone_card_payment', return_value=approval):
        orders.complete_online_order_v29(Window(cases[3]))
        assert critical.called and 'Do NOT charge' in critical.call_args.args[2]
        assert 'QA-REFERENCE' in critical.call_args.args[2]
    with patch.object(orders, '_selected_order_id', side_effect=lambda window: window.order_id), \\
         patch.object(orders.QMessageBox, 'critical') as critical, \\
         patch.object(orders.QMessageBox, 'warning'), \\
         patch.object(orders.QInputDialog, 'getItem', return_value=('Cash at Pickup', True)), \\
         patch.object(orders.QInputDialog, 'getDouble', side_effect=[(20.0, True), (10.0, True)]):
        orders.complete_online_order_v29(Window(cases[4]))
        assert critical.called and 'verify' in critical.call_args.args[2].lower()
finally:
    event.remove(engine, 'before_cursor_execute', fail_sale)

with patch.object(orders, '_selected_order_id', side_effect=lambda window: window.order_id), \\
     patch.object(orders, 'refresh_online_orders_v29'), \\
     patch.object(orders.QMessageBox, 'critical'), \\
     patch.object(orders.QMessageBox, 'information'), \\
     patch.object(orders.QMessageBox, 'warning') as warning, \\
     patch.object(orders.QMessageBox, 'question', return_value=orders.QMessageBox.Yes), \\
     patch.object(orders.QInputDialog, 'getItem', return_value=('Cash at Pickup', True)), \\
     patch.object(orders.QInputDialog, 'getDouble', side_effect=[(20.0, True), (4.0, True), (20.0, True), (4.0, True)]):
    orders.complete_online_order_v29(Window(cases[5]))
    with Session() as session: assert session.get(WebsiteOrder, cases[5]).status == 'NEW'
    assert warning.called
    orders.complete_online_order_v29(Window(cases[5], 'Manager'))

with patch.object(orders, '_selected_order_id', side_effect=lambda window: window.order_id), \\
     patch.object(orders, 'refresh_online_orders_v29'), \\
     patch.object(orders.QMessageBox, 'critical'), \\
     patch.object(orders.QMessageBox, 'information'), \\
     patch.object(orders.QMessageBox, 'warning'), \\
     patch.object(orders.QMessageBox, 'question', side_effect=[orders.QMessageBox.No, orders.QMessageBox.Yes]), \\
     patch.object(orders.QInputDialog, 'getItem', return_value=('Other', True)):
    orders.complete_online_order_v29(Window(cases[6]))
    with Session() as session: assert session.get(WebsiteOrder, cases[6]).status == 'NEW'
    orders.complete_online_order_v29(Window(cases[6]))

with Session() as session:
    cash_order, card_order, online_order = [session.get(WebsiteOrder, order_id) for order_id in cases[:3]]
    assert cash_order.status == card_order.status == online_order.status == 'COMPLETED'
    assert all(session.get(WebsiteOrder, order_id).status == 'NEW' for order_id in cases[3:5])
    cash = session.query(CashTenderAudit).filter_by(sale_id=cash_order.sale_id).one()
    assert (cash.cash_session_id, cash.tendered, cash.actual_change, cash.net_cash, cash.variance) == (drawer_id, 20, 10, 10, 0)
    payment = session.query(PaymentRecord).filter_by(sale_id=card_order.sale_id).one()
    assert payment.status == 'APPROVED' and payment.external_id == 'QA-REFERENCE'
    online_payment = session.query(PaymentRecord).filter_by(sale_id=online_order.sale_id).one()
    assert online_payment.status == 'APPROVED' and online_payment.external_id == 'ONLINE-REFERENCE'
    variance_order = session.get(WebsiteOrder, cases[5])
    variance = session.query(CashTenderAudit).filter_by(sale_id=variance_order.sale_id).one()
    assert variance.net_cash == 16 and variance.variance == 6
    assert session.get(WebsiteOrder, cases[6]).status == 'COMPLETED'
    drawer = session.get(CashSession, drawer_id)
    drawer.status = 'CLOSED'
    drawer.expected = drawer.closing = 126
    drawer.variance = 0
    drawer.closed_at = datetime.now()
    session.commit()

from app.end_of_day import build_readiness
readiness = build_readiness(date.today())
assert readiness['unassigned_cash_sales'] == 0
assert readiness['unsettled_card_payments'] == 0
assert readiness['can_close'], readiness['blockers']
"""
        self._run_isolated(script)

    def test_manager_can_reconcile_missing_external_payment_reference(self):
        script = """
from types import SimpleNamespace
from unittest.mock import patch
from app.db import Audit, Employee, PaymentRecord, Sale, Session, WebsiteOrder, init_db
from app import modern_ui_v29 as orders

init_db()
with Session() as session:
    manager = Employee(username='manager', name='Manager', role='Manager')
    cashier = Employee(username='cashier', name='Cashier', role='Cashier')
    sale = Sale(payment_method='Card at Pickup', status='COMPLETED', subtotal=10, tax=0, total=10)
    existing_sale = Sale(payment_method='Website / Online', status='COMPLETED', subtotal=20, tax=0, total=20)
    session.add_all([manager, cashier, sale, existing_sale])
    session.flush()
    order = WebsiteOrder(order_number='LEGACY-CARD', status='COMPLETED', payment_status='PAID', sale_id=sale.id, subtotal=10, tax=0, total=10)
    existing_order = WebsiteOrder(order_number='LEGACY-ONLINE', status='COMPLETED', payment_status='PAID', sale_id=existing_sale.id, subtotal=20, tax=0, total=20)
    session.add_all([order, existing_order, PaymentRecord(sale_id=existing_sale.id, provider='Existing', status='DECLINED', external_id='OLD')])
    session.commit()
    manager_id, cashier_id, order_id, existing_id, sale_id = manager.id, cashier.id, order.id, existing_order.id, sale.id

class Window:
    def __init__(self, order_id, employee_id, role):
        self.order_id = order_id
        self.e = SimpleNamespace(id=employee_id, role=role)
    def refresh(self): pass

with patch.object(orders, '_selected_order_id', side_effect=lambda window: window.order_id), \\
     patch.object(orders, 'refresh_online_orders_v29'), \\
     patch.object(orders, 'show_online_order_v29'), \\
     patch.object(orders.QMessageBox, 'information'), \\
     patch.object(orders.QMessageBox, 'warning'), \\
     patch.object(orders.QMessageBox, 'critical'), \\
     patch.object(orders.QMessageBox, 'question', return_value=orders.QMessageBox.Yes), \\
     patch.object(orders.QInputDialog, 'getText', return_value=('QA-REFERENCE', True)) as prompt:
    orders.record_online_payment_reference_v29(Window(order_id, cashier_id, 'Cashier'))
    assert not prompt.called
    with Session() as session: assert session.query(PaymentRecord).filter_by(sale_id=sale_id).count() == 0
    orders.record_online_payment_reference_v29(Window(order_id, manager_id, 'Manager'))
    from datetime import date
    from app.end_of_day import build_readiness
    assert build_readiness(date.today())['unsettled_card_payments'] == 1
    orders.record_online_payment_reference_v29(Window(order_id, manager_id, 'Manager'))
    orders.record_online_payment_reference_v29(Window(existing_id, manager_id, 'Manager'))

with Session() as session:
    records = session.query(PaymentRecord).filter_by(sale_id=sale_id).all()
    assert len(records) == 1 and records[0].status == 'APPROVED' and records[0].external_id == 'QA-REFERENCE'
    existing = session.query(PaymentRecord).filter_by(provider='Existing').one()
    assert existing.status == 'DECLINED' and existing.external_id == 'OLD'
    assert session.query(Audit).filter_by(employee_id=manager_id, action='WEBSITE_PAYMENT_REFERENCE_RECORDED').count() == 1
    assert session.query(Sale).count() == 2
"""
        self._run_isolated(script)

    def test_reconciliation_control_is_manager_only(self):
        script = """
from types import SimpleNamespace
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QPushButton, QTableWidget, QVBoxLayout, QWidget
from app import modern_ui_v29 as orders

app = QApplication([])
class Window(QWidget):
    def __init__(self, role):
        super().__init__()
        self.e = SimpleNamespace(role=role)
    def page_shell(self, title, subtitle):
        page = QWidget()
        return page, QVBoxLayout(page)
    def modern_table(self, headers):
        table = QTableWidget()
        table.setColumnCount(len(headers))
        return table

with patch.object(orders, 'refresh_online_orders_v29'):
    manager_page = orders.online_orders_v29(Window('Manager'))
    cashier_page = orders.online_orders_v29(Window('Cashier'))

def reference_buttons(page):
    return [button for button in page.findChildren(QPushButton) if button.text() == 'Record External Payment Reference']
assert len(reference_buttons(manager_page)) == 1
assert not reference_buttons(cashier_page)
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
                capture_output=True, text=True, timeout=90,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()