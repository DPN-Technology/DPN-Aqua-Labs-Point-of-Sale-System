import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class CashIntegrityTests(unittest.TestCase):
    def test_concurrent_safe_withdrawals_cannot_overdraw(self):
        script = """
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from app.db import CashDrawerMovement, CashSession, Employee, SafeCashCount, Session, init_db
from app import returns_cash_office as cash

init_db()
with Session() as session:
    manager = Employee(username='qa', name='QA', role='Manager')
    session.add(manager)
    session.commit()
    manager_id = manager.id
cash.post_safe_cash_adjustment(manager_id, 100, 'QA opening')

first_read = threading.Event()
second_read = threading.Event()
thread_state = threading.local()
original_balance = cash.safe_cash_balance

def synchronized_balance(session):
    balance = original_balance(session)
    if thread_state.role == 'first':
        first_read.set()
        second_read.wait(timeout=2)
    else:
        second_read.set()
    return balance

def withdraw(role):
    thread_state.role = role
    if role == 'second':
        assert first_read.wait(timeout=10)
    try:
        cash.post_safe_cash_adjustment(manager_id, -80, 'QA withdrawal')
        return 'posted'
    except ValueError:
        return 'insufficient'

with patch.object(cash, 'safe_cash_balance', synchronized_balance):
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(withdraw, role) for role in ('first', 'second')]
        results = [future.result(timeout=30) for future in futures]

assert results.count('posted') == 1 and results.count('insufficient') == 1, results
with Session() as session:
    assert cash.safe_cash_balance(session) == 20
    drawer = CashSession(employee_id=manager_id, opening=0, status='OPEN')
    session.add(drawer)
    session.commit()
    drawer_id = drawer.id

cash.post_safe_cash_adjustment(manager_id, 80, 'QA replenishment')
first_read.clear()
second_read.clear()
def transfer():
    thread_state.role = 'second'
    assert first_read.wait(timeout=10)
    try:
        cash.transfer_safe_to_drawer(manager_id, drawer_id, 80, 'QA transfer')
        return 'posted'
    except ValueError:
        return 'insufficient'

with patch.object(cash, 'safe_cash_balance', synchronized_balance):
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(withdraw, 'first'), pool.submit(transfer)]
        results = [future.result(timeout=30) for future in futures]
assert results.count('posted') == 1 and results.count('insufficient') == 1, results
with Session() as session:
    assert cash.safe_cash_balance(session) == 20
    assert session.query(CashDrawerMovement).count() == 0

cash.post_safe_cash_adjustment(manager_id, 80, 'QA replenishment')
first_read.clear()
second_read.clear()
def count():
    thread_state.role = 'second'
    assert first_read.wait(timeout=10)
    return cash.record_safe_cash_count(manager_id, 20, 'QA count')

with patch.object(cash, 'safe_cash_balance', synchronized_balance):
    with ThreadPoolExecutor(max_workers=2) as pool:
        withdrawal = pool.submit(withdraw, 'first')
        count_future = pool.submit(count)
        assert withdrawal.result(timeout=30) == 'posted'
        count_id = count_future.result(timeout=30)
with Session() as session:
    count_record = session.get(SafeCashCount, count_id)
    assert count_record.expected == 20 and count_record.variance == 0
    assert cash.safe_cash_balance(session) == 20

replenishment_id = cash.post_safe_cash_adjustment(manager_id, 80, 'QA replenishment')
first_read.clear()
second_read.clear()
def void_replenishment():
    thread_state.role = 'second'
    assert first_read.wait(timeout=10)
    try:
        cash.void_safe_cash_transaction(manager_id, replenishment_id, 'QA void')
        return 'posted'
    except ValueError:
        return 'insufficient'

with patch.object(cash, 'safe_cash_balance', synchronized_balance):
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(withdraw, 'first'), pool.submit(void_replenishment)]
        results = [future.result(timeout=30) for future in futures]
assert results.count('posted') == 1 and results.count('insufficient') == 1, results
with Session() as session:
    assert cash.safe_cash_balance(session) == 20
"""
        self._run_isolated(script)

    def test_concurrent_bank_deposits_cannot_reuse_same_drop(self):
        script = """
import threading
from concurrent.futures import ThreadPoolExecutor
from sqlalchemy import event
from app.db import BankDeposit, CashSafeDrop, CashSession, Employee, Session, engine, init_db
from app.returns_cash_office import post_deposit_drop, prepare_bank_deposit

init_db()
with Session() as session:
    manager = Employee(username='qa', name='QA', role='Manager')
    session.add(manager)
    session.flush()
    drawer = CashSession(employee_id=manager.id, opening=100, status='OPEN')
    session.add(drawer)
    session.commit()
    manager_id, drawer_id = manager.id, drawer.id
drop_id = post_deposit_drop(manager_id, drawer_id, 50, 'QA-BAG', 'QA drop')

barrier = threading.Barrier(2)
@event.listens_for(engine, 'after_cursor_execute')
def synchronize_drop_reads(connection, cursor, statement, parameters, context, executemany):
    query = statement.lower()
    if threading.current_thread().name.startswith('deposit-race') and 'from cash_safe_drops' in query and 'where cash_safe_drops.id in' in query:
        barrier.wait(timeout=10)

def deposit():
    try:
        prepare_bank_deposit(manager_id, [drop_id], 'QA-BANK')
        return 'posted'
    except ValueError:
        return 'unavailable'

with ThreadPoolExecutor(max_workers=2, thread_name_prefix='deposit-race') as pool:
    futures = [pool.submit(deposit) for _ in range(2)]
    results = [future.result(timeout=30) for future in futures]
assert results.count('posted') == 1 and results.count('unavailable') == 1, results
with Session() as session:
    deposit_record = session.query(BankDeposit).one()
    drop = session.get(CashSafeDrop, drop_id)
    assert drop.status == 'DEPOSITED' and drop.bank_deposit_id == deposit_record.id
    assert deposit_record.amount == 50

first_drop = post_deposit_drop(manager_id, drawer_id, 20, 'QA-FIRST', 'QA drop')
second_drop = post_deposit_drop(manager_id, drawer_id, 30, 'QA-SECOND', 'QA drop')
def deposit_group(ids):
    try:
        prepare_bank_deposit(manager_id, ids, 'QA-BANK')
        return 'posted'
    except ValueError:
        return 'unavailable'
with ThreadPoolExecutor(max_workers=2, thread_name_prefix='deposit-race') as pool:
    futures = [pool.submit(deposit_group, ids) for ids in ([first_drop, second_drop], [second_drop])]
    results = [future.result(timeout=30) for future in futures]
assert results.count('posted') == 1 and results.count('unavailable') == 1, results
with Session() as session:
    first, second = session.get(CashSafeDrop, first_drop), session.get(CashSafeDrop, second_drop)
    deposit_record = session.get(BankDeposit, second.bank_deposit_id)
    assert session.query(BankDeposit).count() == 2
    assert second.status == 'DEPOSITED'
    if first.status == 'DEPOSITED':
        assert first.bank_deposit_id == second.bank_deposit_id and deposit_record.amount == 50
    else:
        assert first.status == 'POSTED' and first.bank_deposit_id is None and deposit_record.amount == 30
    inconsistent = CashSafeDrop(cash_session_id=drawer_id, employee_id=manager_id, amount=1, status='POSTED', bank_deposit_id=deposit_record.id)
    session.add(inconsistent)
    session.commit()
    inconsistent_id = inconsistent.id
try:
    prepare_bank_deposit(manager_id, [inconsistent_id], 'QA-BANK')
    raise AssertionError('Expected inconsistent-drop rejection')
except ValueError:
    pass
with Session() as session:
    assert session.query(BankDeposit).count() == 2
    assert session.get(CashSafeDrop, inconsistent_id).status == 'POSTED'
"""
        self._run_isolated(script)

    def test_concurrent_drops_cannot_overdraw_drawer(self):
        script = """
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from app.db import CashSafeDrop, CashSession, Employee, Session, init_db
from app import returns_cash_office as cash

init_db()
with Session() as session:
    manager = Employee(username='qa', name='QA', role='Manager')
    session.add(manager)
    session.flush()
    drawer = CashSession(employee_id=manager.id, opening=100, status='OPEN')
    session.add(drawer)
    session.commit()
    manager_id, drawer_id = manager.id, drawer.id

first_read, second_read = threading.Event(), threading.Event()
thread_state = threading.local()
original_metrics = cash.drawer_metrics
def synchronized_metrics(session, drawer):
    result = original_metrics(session, drawer)
    if thread_state.role == 'first':
        first_read.set()
        second_read.wait(timeout=2)
    else:
        second_read.set()
    return result
def drop(role):
    thread_state.role = role
    if role == 'second': assert first_read.wait(timeout=10)
    try:
        cash.post_deposit_drop(manager_id, drawer_id, 80, 'QA-BAG', 'QA drop')
        return 'posted'
    except ValueError:
        return 'insufficient'
with patch.object(cash, 'drawer_metrics', synchronized_metrics):
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(drop, role) for role in ('first','second')]
        results = [future.result(timeout=30) for future in futures]
assert results.count('posted') == 1 and results.count('insufficient') == 1, results
with Session() as session:
    assert session.query(CashSafeDrop).count() == 1
    assert cash.drawer_metrics(session, session.get(CashSession, drawer_id))['expected'] == 20
    drawer = CashSession(employee_id=manager_id, opening=100, status='OPEN')
    session.add(drawer)
    session.commit()
    drawer_id = drawer.id

first_read.clear()
second_read.clear()
def return_to_safe():
    thread_state.role = 'second'
    assert first_read.wait(timeout=10)
    try:
        cash.return_drawer_to_safe(manager_id, drawer_id, 80, 'QA return')
        return 'posted'
    except ValueError:
        return 'insufficient'
with patch.object(cash, 'drawer_metrics', synchronized_metrics):
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(drop, 'first'), pool.submit(return_to_safe)]
        results = [future.result(timeout=30) for future in futures]
assert results.count('posted') == 1 and results.count('insufficient') == 1, results
with Session() as session:
    assert session.query(CashSafeDrop).count() == 2
    assert cash.drawer_metrics(session, session.get(CashSession, drawer_id))['expected'] == 20
    assert cash.safe_cash_balance(session) == 0
"""
        self._run_isolated(script)

    def test_mobile_drawer_close_serializes_with_deposit_drop(self):
        script = """
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from app.db import CashSafeDrop, CashSession, CashSessionTerminal, Employee, Session, init_db
from app import mobile_api, returns_cash_office as cash

init_db()
with Session() as session:
    manager = Employee(username='qa', name='QA', role='Manager')
    session.add(manager)
    session.flush()
    drawer = CashSession(employee_id=manager.id, opening=100, status='OPEN')
    session.add(drawer)
    session.flush()
    session.add(CashSessionTerminal(cash_session_id=drawer.id, node_id='qa-terminal', node_name='QA Terminal'))
    session.commit()
    manager_id, drawer_id = manager.id, drawer.id

first_read, second_read = threading.Event(), threading.Event()
thread_state = threading.local()
original_metrics = cash.drawer_metrics
def synchronized_metrics(session, drawer):
    result = original_metrics(session, drawer)
    if thread_state.role == 'close':
        first_read.set()
        second_read.wait(timeout=2)
    else:
        second_read.set()
    return result

class Handler:
    def _need(self, employee, permission): assert permission == 'cash'
    def _send(self, status, body): return status, body

def close():
    thread_state.role = 'close'
    return mobile_api.MobileHandler._post_api(Handler(), '/api/v1/register/close-drawer', {'counted':100},
                                               {'node_id':'qa-terminal','name':'QA Terminal'}, {'id':manager_id,'role':'Manager'})
def drop():
    thread_state.role = 'drop'
    assert first_read.wait(timeout=10)
    try:
        cash.post_deposit_drop(manager_id, drawer_id, 80, 'QA-BAG', 'QA drop')
        return 'posted'
    except ValueError:
        return 'closed'

with patch.object(cash, 'drawer_metrics', synchronized_metrics), \\
     patch.object(mobile_api, 'drawer_metrics', synchronized_metrics):
    with ThreadPoolExecutor(max_workers=2) as pool:
        close_future = pool.submit(close)
        drop_future = pool.submit(drop)
        assert close_future.result(timeout=30)[0] == 200
        assert drop_future.result(timeout=30) == 'closed'
with Session() as session:
    drawer = session.get(CashSession, drawer_id)
    assert drawer.status == 'CLOSED' and drawer.expected == 100 and drawer.closing == 100
    assert session.query(CashSafeDrop).count() == 0
"""
        self._run_isolated(script)

    def test_desktop_drawer_close_serializes_with_deposit_drop(self):
        script = """
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QDialog, QWidget
from app.db import CashSafeDrop, CashSession, Employee, Session, init_db
from app import modern_ui_v2160 as ui, returns_cash_office as cash

init_db()
with Session() as session:
    manager = Employee(username='qa', name='QA', role='Manager')
    session.add(manager)
    session.flush()
    drawer = CashSession(employee_id=manager.id, opening=100, status='OPEN')
    session.add(drawer)
    session.commit()
    manager_id, drawer_id = manager.id, drawer.id

app = QApplication([])
class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.e = SimpleNamespace(id=manager_id, role='Manager')
        self.config = {}
    def refresh(self): pass

first_read, second_read = threading.Event(), threading.Event()
thread_state = threading.local()
original_metrics = cash.drawer_metrics
def synchronized_metrics(session, drawer):
    result = original_metrics(session, drawer)
    if getattr(thread_state,'role','') == 'close':
        thread_state.reads = getattr(thread_state,'reads',0)+1
        if thread_state.reads == 2:
            first_read.set()
            second_read.wait(timeout=2)
    else:
        second_read.set()
    return result
def drop():
    thread_state.role = 'drop'
    assert first_read.wait(timeout=10)
    try:
        cash.post_deposit_drop(manager_id, drawer_id, 80, 'QA-BAG', 'QA drop')
        return 'posted'
    except ValueError:
        return 'closed'

window = Window()
thread_state.role = 'close'
with patch.object(ui, '_selected_open_drawer_for_close', side_effect=lambda window,session: session.get(CashSession,drawer_id)), \\
     patch.object(ui, '_refresh_cash_office_safely'), \\
     patch.object(ui.QDialog, 'exec', return_value=QDialog.Accepted), \\
     patch.object(ui.QMessageBox, 'critical'), \\
     patch.object(ui.QMessageBox, 'information'), \\
     patch.object(cash, 'drawer_metrics', synchronized_metrics), \\
     patch.object(ui, 'drawer_metrics', synchronized_metrics):
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(drop)
        ui.close_cash_v2160(window)
        assert future.result(timeout=30) == 'closed'
with Session() as session:
    drawer = session.get(CashSession, drawer_id)
    assert drawer.status == 'CLOSED' and drawer.expected == 100 and drawer.closing == 100
    assert session.query(CashSafeDrop).count() == 0
"""
        self._run_isolated(script)

    def test_deposited_drop_cannot_be_voided_by_stale_terminal(self):
        script = """
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch
from app.db import BankDeposit, CashSafeDrop, CashSession, Employee, Session, init_db
from app import modern_ui_v2160 as ui
from app.returns_cash_office import post_deposit_drop, prepare_bank_deposit, void_deposit_drop

init_db()
with Session() as session:
    manager = Employee(username='qa', name='QA', role='Manager')
    session.add(manager)
    session.flush()
    drawer = CashSession(employee_id=manager.id, opening=100, status='OPEN')
    session.add(drawer)
    session.commit()
    manager_id, drawer_id = manager.id, drawer.id
drop_id = post_deposit_drop(manager_id, drawer_id, 50, 'QA-BAG', 'QA drop')

class Window:
    e = SimpleNamespace(id=manager_id, role='Manager')
    v2160_drops = object()
    def refresh(self): pass

loaded, deposited = threading.Event(), threading.Event()
original_get = Session.class_.get
def delayed_get(session, entity, ident, *args, **kwargs):
    result = original_get(session, entity, ident, *args, **kwargs)
    if entity is CashSafeDrop and threading.current_thread().name.startswith('void-race'):
        loaded.set()
        assert deposited.wait(timeout=10)
    return result

def deposit():
    assert loaded.wait(timeout=10)
    try: return prepare_bank_deposit(manager_id, [drop_id], 'QA-BANK')
    finally: deposited.set()

with patch.object(Session.class_, 'get', delayed_get), \\
     patch.object(ui, '_selected_id', return_value=drop_id), \\
     patch.object(ui.QInputDialog, 'getText', return_value=('QA reason', True)), \\
     patch.object(ui.QMessageBox, 'warning'), \\
     patch.object(ui.QMessageBox, 'information'), \\
     patch.object(ui.QMessageBox, 'critical'):
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix='void-race') as pool, \\
         ThreadPoolExecutor(max_workers=1, thread_name_prefix='deposit-race') as other:
        void_future = pool.submit(ui.v2160_void_deposit_drop, Window())
        deposit_future = other.submit(deposit)
        deposit_id = deposit_future.result(timeout=30)
        void_future.result(timeout=30)

with Session() as session:
    drop = session.get(CashSafeDrop, drop_id)
    assert drop.status == 'DEPOSITED' and drop.bank_deposit_id == deposit_id
    assert session.query(BankDeposit).count() == 1

voided_id = post_deposit_drop(manager_id, drawer_id, 20, 'QA-VOID', 'QA drop')
void_deposit_drop(manager_id, voided_id, 'QA correction')
try:
    prepare_bank_deposit(manager_id, [voided_id], 'QA-BANK')
    raise AssertionError('Expected voided-drop rejection')
except ValueError as error:
    assert 'POSTED' in str(error)
with Session() as session:
    assert session.get(CashSafeDrop, voided_id).status == 'VOID'
    assert session.query(BankDeposit).count() == 1
"""
        self._run_isolated(script)

    def test_safe_cash_guard_rolls_back_after_write_failure(self):
        script = """
from sqlalchemy import event
from app.db import Employee, SafeCashTransaction, Session, engine, init_db
from app.returns_cash_office import post_safe_cash_adjustment, safe_cash_balance

init_db()
with Session() as session:
    manager = Employee(username='qa', name='QA', role='Manager')
    session.add(manager)
    session.commit()
    manager_id = manager.id
post_safe_cash_adjustment(manager_id, 100, 'QA opening')

def fail_audit(connection, cursor, statement, parameters, context, executemany):
    if statement.lower().lstrip().startswith('insert into audit '):
        raise RuntimeError('simulated audit failure')

event.listen(engine, 'before_cursor_execute', fail_audit)
try:
    try:
        post_safe_cash_adjustment(manager_id, -80, 'QA failed withdrawal')
        raise AssertionError('Expected audit failure')
    except RuntimeError as error:
        assert 'simulated audit failure' in str(error)
finally:
    event.remove(engine, 'before_cursor_execute', fail_audit)
with Session() as session:
    assert safe_cash_balance(session) == 100
    assert session.query(SafeCashTransaction).count() == 1
post_safe_cash_adjustment(manager_id, -80, 'QA retry')
with Session() as session:
    assert safe_cash_balance(session) == 20
    assert session.query(SafeCashTransaction).count() == 2
"""
        self._run_isolated(script)

    def test_existing_database_gains_safe_cash_guard_without_ledger_changes(self):
        script = """
from sqlalchemy import inspect
from app.db import Base, Employee, SafeCashGuard, SafeCashTransaction, Session, engine, init_db
from app.returns_cash_office import post_safe_cash_adjustment, safe_cash_balance

old_tables = [table for table in Base.metadata.sorted_tables if table.name != SafeCashGuard.__tablename__]
Base.metadata.create_all(engine, tables=old_tables)
with Session() as session:
    manager = Employee(username='qa', name='QA', role='Manager')
    session.add(manager)
    session.flush()
    session.add(SafeCashTransaction(employee_id=manager.id, amount=100, status='POSTED'))
    session.commit()
    manager_id = manager.id
assert SafeCashGuard.__tablename__ not in inspect(engine).get_table_names()
init_db()
assert SafeCashGuard.__tablename__ in inspect(engine).get_table_names()
with Session() as session:
    assert safe_cash_balance(session) == 100 and session.query(SafeCashTransaction).count() == 1
post_safe_cash_adjustment(manager_id, -20, 'QA withdrawal')
with Session() as session:
    assert safe_cash_balance(session) == 80 and session.query(SafeCashTransaction).count() == 2
"""
        self._run_isolated(script)

    def test_revision_listener_preserves_normal_and_skipped_updates(self):
        script = """
from app.db import Employee, Session, StoreRevision, init_db

init_db()
with Session() as session:
    initial = session.get(StoreRevision, 1).revision
    session.add(Employee(username='qa-one', name='QA One', role='Cashier'))
    session.commit()
with Session() as session:
    updated = session.get(StoreRevision, 1).revision
    assert updated == initial + 1
    session.info['skip_revision'] = True
    session.add(Employee(username='qa-two', name='QA Two', role='Cashier'))
    session.commit()
with Session() as session:
    assert session.get(StoreRevision, 1).revision == updated
    assert session.query(Employee).count() == 2
"""
        self._run_isolated(script)

    def test_safe_cash_guard_over_store_hub_transport(self):
        script = """
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.db import DB, Employee, Session, init_db
from app import returns_cash_office as cash
from app.remote_sqlite import RemoteConnection, StoreHubServer, generate_key

init_db()
with Session() as session:
    manager = Employee(username='qa', name='QA', role='Manager')
    session.add(manager)
    session.commit()
    manager_id = manager.id

key = generate_key()
server = StoreHubServer(('127.0.0.1', 0), DB, key)
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()
port = server.server_address[1]
remote_engine = create_engine('sqlite://', creator=lambda: RemoteConnection('127.0.0.1', port, key))
remote_session = sessionmaker(bind=remote_engine, expire_on_commit=False)
first_read, second_read = threading.Event(), threading.Event()
thread_state = threading.local()
original_balance = cash.safe_cash_balance

def synchronized_balance(session):
    balance = original_balance(session)
    if thread_state.role == 'first':
        first_read.set()
        second_read.wait(timeout=2)
    else:
        second_read.set()
    return balance

def withdraw(role):
    thread_state.role = role
    if role == 'second': assert first_read.wait(timeout=10)
    try:
        cash.post_safe_cash_adjustment(manager_id, -80, 'QA withdrawal')
        return 'posted'
    except ValueError:
        return 'insufficient'

try:
    with patch.object(cash, 'Session', remote_session):
        cash.post_safe_cash_adjustment(manager_id, 100, 'QA opening')
        with patch.object(cash, 'safe_cash_balance', synchronized_balance):
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(withdraw, role) for role in ('first','second')]
                results = [future.result(timeout=30) for future in futures]
        assert results.count('posted') == 1 and results.count('insufficient') == 1, results
        with remote_session() as session: assert cash.safe_cash_balance(session) == 20
finally:
    remote_engine.dispose()
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)
"""
        self._run_isolated(script)

    def test_drawer_and_deposit_guards_over_store_hub_transport(self):
        script = """
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.db import DB, BankDeposit, CashSafeDrop, CashSession, Employee, Session, init_db
from app import returns_cash_office as cash
from app.remote_sqlite import RemoteConnection, StoreHubServer, generate_key

init_db()
with Session() as session:
    manager = Employee(username='qa', name='QA', role='Manager')
    session.add(manager)
    session.flush()
    drawer = CashSession(employee_id=manager.id, opening=100, status='OPEN')
    session.add(drawer)
    session.commit()
    manager_id, drawer_id = manager.id, drawer.id

key = generate_key()
server = StoreHubServer(('127.0.0.1', 0), DB, key)
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()
port = server.server_address[1]
remote_engine = create_engine('sqlite://', creator=lambda: RemoteConnection('127.0.0.1', port, key))
remote_session = sessionmaker(bind=remote_engine, expire_on_commit=False)
first_read, second_read = threading.Event(), threading.Event()
thread_state = threading.local()
original_metrics = cash.drawer_metrics

def synchronized_metrics(session, drawer):
    result = original_metrics(session, drawer)
    if thread_state.role == 'first':
        first_read.set()
        second_read.wait(timeout=2)
    else:
        second_read.set()
    return result

def drop(role):
    thread_state.role = role
    if role == 'second': assert first_read.wait(timeout=10)
    try:
        return cash.post_deposit_drop(manager_id, drawer_id, 80, 'QA-BAG', 'QA drop')
    except ValueError:
        return None

try:
    with patch.object(cash, 'Session', remote_session):
        with patch.object(cash, 'drawer_metrics', synchronized_metrics):
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(drop, role) for role in ('first','second')]
                results = [future.result(timeout=30) for future in futures]
        posted = [result for result in results if result is not None]
        assert len(posted) == 1, results
        deposit_id = cash.prepare_bank_deposit(manager_id, posted, 'QA-BANK')
        try:
            cash.void_deposit_drop(manager_id, posted[0], 'QA void')
            raise AssertionError('Expected deposited-drop rejection')
        except ValueError as error:
            assert 'POSTED' in str(error)
        with remote_session() as session:
            assert session.query(BankDeposit).count() == 1
            assert session.get(CashSafeDrop, posted[0]).bank_deposit_id == deposit_id
            assert cash.drawer_metrics(session, session.get(CashSession, drawer_id))['expected'] == 20
finally:
    remote_engine.dispose()
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)
"""
        self._run_isolated(script)

    def test_safe_cash_rejects_nonfinite_amounts(self):
        script = """
from app.db import CashDrawerMovement, CashSafeDrop, CashSession, Employee, SafeCashCount, SafeCashTransaction, Session, init_db
from app import returns_cash_office as cash

init_db()
with Session() as session:
    manager = Employee(username='qa', name='QA', role='Manager')
    session.add(manager)
    session.flush()
    drawer = CashSession(employee_id=manager.id, opening=100, status='OPEN')
    session.add(drawer)
    session.commit()
    manager_id, drawer_id = manager.id, drawer.id
cash.post_safe_cash_adjustment(manager_id, 100, 'QA opening')

operations = (
    lambda amount: cash.post_safe_cash_adjustment(manager_id, amount, 'QA invalid'),
    lambda amount: cash.transfer_safe_to_drawer(manager_id, drawer_id, amount, 'QA invalid'),
    lambda amount: cash.return_drawer_to_safe(manager_id, drawer_id, amount, 'QA invalid'),
    lambda amount: cash.record_safe_cash_count(manager_id, amount, 'QA invalid'),
    lambda amount: cash.post_deposit_drop(manager_id, drawer_id, amount, 'QA-BAG', 'QA invalid'),
)
for operation in operations:
    for amount in (float('nan'), float('inf'), float('-inf')):
        try:
            operation(amount)
            raise AssertionError('Expected non-finite amount rejection')
        except ValueError as error:
            assert 'finite' in str(error).lower()
with Session() as session:
    assert cash.safe_cash_balance(session) == 100
    assert session.query(SafeCashTransaction).count() == 1
    assert session.query(SafeCashCount).count() == 0
    assert session.query(CashDrawerMovement).count() == 0
    assert session.query(CashSafeDrop).count() == 0
"""
        self._run_isolated(script)

    def test_nonfinite_legacy_deposit_drop_fails_closed(self):
        script = """
from app.db import BankDeposit, CashSafeDrop, CashSession, Employee, Session, init_db
from app import returns_cash_office as cash

init_db()
with Session() as session:
    manager = Employee(username='qa', name='QA', role='Manager')
    session.add(manager)
    session.flush()
    drawer = CashSession(employee_id=manager.id, opening=100, status='OPEN')
    session.add(drawer)
    session.flush()
    drop = CashSafeDrop(cash_session_id=drawer.id, employee_id=manager.id, amount=float('inf'), status='POSTED')
    session.add(drop)
    session.commit()
    manager_id, drop_id = manager.id, drop.id
try:
    cash.prepare_bank_deposit(manager_id, [drop_id], 'QA-BANK')
    raise AssertionError('Expected invalid deposit rejection')
except ValueError as error:
    assert 'finite' in str(error).lower()
with Session() as session:
    try:
        cash.deposit_custody_balance(session)
        raise AssertionError('Expected invalid custody ledger rejection')
    except ValueError as error:
        assert 'finite' in str(error).lower()
    assert session.query(BankDeposit).count() == 0
    assert session.get(CashSafeDrop, drop_id).status == 'POSTED'
"""
        self._run_isolated(script)

    def test_nonfinite_legacy_safe_ledger_fails_closed(self):
        script = """
from app.db import Employee, SafeCashTransaction, Session, init_db
from app import returns_cash_office as cash

init_db()
with Session() as session:
    manager = Employee(username='qa', name='QA', role='Manager')
    session.add(manager)
    session.flush()
    session.add(SafeCashTransaction(employee_id=manager.id, amount=float('inf'), status='POSTED'))
    session.commit()
    manager_id = manager.id
try:
    cash.post_safe_cash_adjustment(manager_id, -1, 'QA withdrawal')
    raise AssertionError('Expected invalid ledger rejection')
except ValueError as error:
    assert 'finite' in str(error).lower()
with Session() as session:
    assert session.query(SafeCashTransaction).count() == 1
    assert session.query(SafeCashTransaction).one().amount == float('inf')
"""
        self._run_isolated(script)

    def test_mobile_and_pickup_tenders_are_end_of_day_blockers(self):
        script = """
from datetime import date
from app.db import Sale, Session, init_db
from app.end_of_day import build_readiness

init_db()
with Session() as session:
    for method in ('Cash', 'CASH', 'Cash at Pickup', 'Card', 'CARD_EXTERNAL', 'Card at Pickup', 'Website / Online'):
        session.add(Sale(payment_method=method, status='COMPLETED', subtotal=10, tax=0, total=10))
    session.commit()

readiness = build_readiness(date.today())
assert readiness['unassigned_cash_sales'] == 3, readiness['unassigned_cash_sales']
assert readiness['unsettled_card_payments'] == 4, readiness['unsettled_card_payments']
assert {'cash_sales_assigned', 'card_settled'} <= {item['key'] for item in readiness['blockers']}
"""
        self._run_isolated(script)

    def test_nonzero_safe_requires_count_before_end_of_day(self):
        script = """
from datetime import date
from app.db import Employee, Session, init_db
from app.end_of_day import build_readiness
from app.returns_cash_office import post_safe_cash_adjustment, record_safe_cash_count, void_safe_cash_transaction

init_db()
with Session() as session:
    manager = Employee(username='qa', name='QA', role='Manager')
    session.add(manager)
    session.commit()
    manager_id = manager.id
post_safe_cash_adjustment(manager_id, 100, 'QA opening')
readiness = build_readiness(date.today())
assert not readiness['can_close']
assert any(item['key'] == 'safe_cash_count' for item in readiness['blockers'])
record_safe_cash_count(manager_id, 100, 'QA count')
assert build_readiness(date.today())['can_close']
post_safe_cash_adjustment(manager_id, -10, 'QA change')
readiness = build_readiness(date.today())
assert any(item['key'] == 'safe_cash_count' for item in readiness['blockers'])
record_safe_cash_count(manager_id, 90, 'QA recount')
assert build_readiness(date.today())['can_close']
transaction_id = post_safe_cash_adjustment(manager_id, 10, 'QA adjustment')
void_safe_cash_transaction(manager_id, transaction_id, 'QA correction')
assert any(item['key'] == 'safe_cash_count' for item in build_readiness(date.today())['blockers'])
record_safe_cash_count(manager_id, 90, 'QA final count')
assert build_readiness(date.today())['can_close']
"""
        self._run_isolated(script)

    def test_initialized_zero_balance_safe_still_requires_count(self):
        script = """
from datetime import date
from app.db import Employee, Session, init_db
from app.end_of_day import build_readiness
from app.returns_cash_office import post_safe_cash_adjustment, record_safe_cash_count

init_db()
with Session() as session:
    manager = Employee(username='qa', name='QA', role='Manager')
    session.add(manager)
    session.commit()
    manager_id = manager.id
post_safe_cash_adjustment(manager_id, 100, 'QA opening')
post_safe_cash_adjustment(manager_id, -100, 'QA removal')
readiness = build_readiness(date.today())
assert any(item['key'] == 'safe_cash_count' for item in readiness['blockers'])
record_safe_cash_count(manager_id, 0, 'QA count')
assert build_readiness(date.today())['can_close']
"""
        self._run_isolated(script)

    def test_closed_drawer_without_close_timestamp_blocks_end_of_day(self):
        script = """
from datetime import date
from app.db import CashSession, Employee, Session, init_db
from app.end_of_day import build_readiness

init_db()
with Session() as session:
    employee = Employee(username='qa', name='QA', role='Cashier')
    session.add(employee)
    session.flush()
    drawer = CashSession(employee_id=employee.id, opening=100, status='CLOSED',
                         expected=100, closing=100, variance=0, closed_at=None)
    session.add(drawer)
    session.commit()
    drawer_id = drawer.id

readiness = build_readiness(date.today())
assert not readiness['can_close']
assert any(item['key'] == 'drawers_reconciled' for item in readiness['blockers'])
assert not next(item for item in readiness['drawers'] if item['cash_session_id'] == drawer_id)['reconciled']
"""
        self._run_isolated(script)

    def test_original_tender_refunds_enforce_cash_and_card_safeguards(self):
        script = """
from app.db import CashDrawerMovement, CashSession, Employee, Return, ReturnPaymentRecord, Sale, Session, init_db
from app.returns_cash_office import _apply_refund_method

init_db()
with Session() as session:
    employee = Employee(username='qa', name='QA', role='Manager')
    session.add(employee)
    session.flush()
    drawer = CashSession(employee_id=employee.id, opening=100, status='OPEN')
    session.add(drawer)
    session.flush()
    for method in ('Cash', 'CASH', 'Cash at Pickup'):
        sale = Sale(payment_method=method, status='COMPLETED', subtotal=10, tax=0, total=10)
        session.add(sale)
        session.flush()
        refund = Return(sale_id=sale.id, amount=10, reason='QA')
        session.add(refund)
        session.flush()
        try:
            _apply_refund_method(session, refund, employee.id, 'Original Tender', 10)
            raise AssertionError('Expected open-drawer requirement for ' + method)
        except ValueError as error:
            assert 'drawer' in str(error).lower()
        assert _apply_refund_method(session, refund, employee.id, 'Original Tender', 10, drawer.id) == 'Cash'
    for method in ('Card', 'CARD_EXTERNAL', 'Card at Pickup'):
        sale = Sale(payment_method=method, status='COMPLETED', subtotal=10, tax=0, total=10)
        session.add(sale)
        session.flush()
        refund = Return(sale_id=sale.id, amount=10, reason='QA')
        session.add(refund)
        session.flush()
        try:
            _apply_refund_method(session, refund, employee.id, 'Original Tender', 10)
            raise AssertionError('Expected external-reference requirement for ' + method)
        except ValueError as error:
            assert 'reference' in str(error).lower()
        assert _apply_refund_method(session, refund, employee.id, 'Original Tender', 10, external_ref='QA-REFUND') == 'Card'
    sale = Sale(payment_method='Website / Online', status='COMPLETED', subtotal=10, tax=0, total=10)
    session.add(sale)
    session.flush()
    refund = Return(sale_id=sale.id, amount=10, reason='QA')
    session.add(refund)
    session.flush()
    try:
        _apply_refund_method(session, refund, employee.id, 'Original Tender', 10)
        raise AssertionError('Expected external-reference requirement for online payment')
    except ValueError as error:
        assert 'reference' in str(error).lower()
    assert _apply_refund_method(session, refund, employee.id, 'Original Tender', 10, external_ref='QA-ONLINE-REFUND') == 'Website / Online'
    session.flush()
    assert session.query(CashDrawerMovement).count() == 3
    assert session.query(ReturnPaymentRecord).filter_by(method='Card', provider='External terminal').count() == 3
    assert session.query(ReturnPaymentRecord).filter_by(method='Website / Online', provider='External online payment').count() == 1
"""
        self._run_isolated(script)

    def test_closeout_metrics_include_mobile_and_pickup_tenders(self):
        script = """
from datetime import date
from app.db import Sale, Session, init_db
from app.end_of_day import day_bounds
from app.modern_ui_v2110 import _day_metrics

init_db()
with Session() as session:
    for method in ('Cash', 'CASH', 'Cash at Pickup', 'Card', 'CARD_EXTERNAL', 'Card at Pickup', 'Other'):
        session.add(Sale(payment_method=method, status='COMPLETED', subtotal=10, tax=0, total=10))
    session.commit()
with Session() as session:
    metrics = _day_metrics(session, *day_bounds(date.today()))
    assert metrics['methods']['Cash'] == 30
    assert metrics['methods']['Card'] == 30
    assert metrics['methods']['Other'] == 10
    assert metrics['gross'] == 70
"""
        self._run_isolated(script)

    def test_drawer_metrics_do_not_count_other_drawers_or_later_sales(self):
        script = """
from datetime import datetime, timedelta
from app.db import CashSession, CashTenderAudit, Employee, Return, Sale, Session, init_db
from app.returns_cash_office import drawer_metrics

init_db()
now = datetime.now()
with Session() as session:
    employee = Employee(username='qa', name='QA', role='Cashier')
    session.add(employee)
    session.flush()
    first = CashSession(employee_id=employee.id, opening=100, status='CLOSED', opened_at=now-timedelta(hours=1), closed_at=now)
    second = CashSession(employee_id=employee.id, opening=50, status='CLOSED', opened_at=now-timedelta(hours=1), closed_at=now)
    earlier = CashSession(employee_id=employee.id, opening=70, status='CLOSED', opened_at=now-timedelta(hours=3), closed_at=now-timedelta(hours=2))
    first_sale = Sale(payment_method='Cash', status='COMPLETED', subtotal=20, tax=0, total=20, created_at=now-timedelta(minutes=30))
    second_sale = Sale(payment_method='Cash', status='COMPLETED', subtotal=30, tax=0, total=30, created_at=now-timedelta(minutes=20))
    later_sale = Sale(payment_method='Cash', status='COMPLETED', subtotal=40, tax=0, total=40, created_at=now+timedelta(minutes=1))
    ambiguous_sale = Sale(payment_method='Cash', status='COMPLETED', subtotal=7, tax=0, total=7, created_at=now-timedelta(minutes=15))
    legacy_sale = Sale(payment_method='Cash', status='COMPLETED', subtotal=8, tax=0, total=8, created_at=now-timedelta(hours=2, minutes=30))
    session.add_all([first, second, earlier, first_sale, second_sale, later_sale, ambiguous_sale, legacy_sale])
    session.flush()
    session.add_all([
        CashTenderAudit(sale_id=first_sale.id, cash_session_id=first.id, employee_id=employee.id, amount_due=20, tendered=20, net_cash=20),
        CashTenderAudit(sale_id=second_sale.id, cash_session_id=second.id, employee_id=employee.id, amount_due=30, tendered=30, net_cash=30),
        Return(sale_id=legacy_sale.id, amount=2, reason='QA', refund_method='Cash', created_at=now-timedelta(hours=2, minutes=10)),
        Return(sale_id=ambiguous_sale.id, amount=3, reason='QA', refund_method='Cash', created_at=now-timedelta(minutes=5)),
    ])
    session.commit()
    first_id, second_id, earlier_id = first.id, second.id, earlier.id

with Session() as session:
    first_metrics = drawer_metrics(session, session.get(CashSession, first_id))
    second_metrics = drawer_metrics(session, session.get(CashSession, second_id))
    assert first_metrics['net_cash'] == 20 and first_metrics['expected'] == 120, first_metrics
    assert second_metrics['net_cash'] == 30 and second_metrics['expected'] == 80, second_metrics
    earlier_metrics = drawer_metrics(session, session.get(CashSession, earlier_id))
    assert earlier_metrics['net_cash'] == 8 and earlier_metrics['expected'] == 76, earlier_metrics
"""
        self._run_isolated(script)

    def test_cash_refund_movement_only_reduces_its_own_drawer(self):
        script = """
from datetime import datetime, timedelta
from app.db import CashDrawerMovement, CashSession, CashTenderAudit, Employee, Return, Sale, Session, init_db
from app.returns_cash_office import drawer_metrics

init_db()
now = datetime.now()
with Session() as session:
    employee = Employee(username='qa', name='QA', role='Cashier')
    session.add(employee)
    session.flush()
    first = CashSession(employee_id=employee.id, opening=100, status='CLOSED', opened_at=now-timedelta(hours=1), closed_at=now)
    second = CashSession(employee_id=employee.id, opening=50, status='CLOSED', opened_at=now-timedelta(hours=1), closed_at=now)
    sale = Sale(payment_method='CASH', status='COMPLETED', subtotal=20, tax=0, total=20, created_at=now-timedelta(minutes=30))
    session.add_all([first, second, sale])
    session.flush()
    refund = Return(sale_id=sale.id, amount=5, reason='QA', refund_method='Cash', created_at=now-timedelta(minutes=10))
    session.add(refund)
    session.flush()
    session.add(CashTenderAudit(sale_id=sale.id, cash_session_id=first.id, employee_id=employee.id, amount_due=20, tendered=20, net_cash=20))
    session.add(CashDrawerMovement(cash_session_id=first.id, employee_id=employee.id, movement_type='CASH_REFUND', amount=-5,
                                   reference_type='RETURN', reference_id=refund.id, reason='QA', status='POSTED'))
    session.commit()
    first_id, second_id = first.id, second.id

with Session() as session:
    first_metrics = drawer_metrics(session, session.get(CashSession, first_id))
    second_metrics = drawer_metrics(session, session.get(CashSession, second_id))
    assert first_metrics['expected'] == 115, first_metrics
    assert second_metrics['expected'] == 50, second_metrics
"""
        self._run_isolated(script)

    def test_concurrent_end_of_day_posts_only_one_closeout(self):
        script = """
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from sqlalchemy import event
from app.db import Audit, Employee, EndOfDay, EndOfDayDetail, Session, engine, init_db
from app import modern_ui_v2110 as eod_ui

init_db()
with Session() as session:
    manager = Employee(username='qa', name='QA', role='Manager')
    session.add(manager)
    session.commit()
    manager_id = manager.id

barrier = threading.Barrier(2)
@event.listens_for(engine, 'after_cursor_execute')
def synchronize_readiness(connection, cursor, statement, parameters, context, executemany):
    query = statement.lower()
    if threading.current_thread().name.startswith('eod-race') and 'from end_of_day ' in query and 'where end_of_day.business_date' in query:
        barrier.wait(timeout=10)

class Notes:
    def toPlainText(self): return 'QA'
    def clear(self): pass
class Acknowledgment:
    def isChecked(self): return True
    def setChecked(self, value): pass
class Window:
    def __init__(self):
        self.e = SimpleNamespace(id=manager_id, role='Manager')
        self.v2110_eod_notes = Notes()
        self.v2110_eod_warning_ack = Acknowledgment()
    def v2110_refresh_eod(self): pass
    def refresh(self): pass

with patch.object(eod_ui, '_default_eod_report_path', return_value=Path('qa-only.pdf')), \\
     patch.object(eod_ui, 'export_end_of_day_pdf'), \\
     patch.object(eod_ui.QMessageBox, 'critical'), \\
     patch.object(eod_ui.QMessageBox, 'warning'), \\
     patch.object(eod_ui.QMessageBox, 'information'):
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix='eod-race') as pool:
        futures = [pool.submit(eod_ui.v2110_post_eod, Window()) for _ in range(2)]
        for future in futures:
            future.result(timeout=30)

with Session() as session:
    assert session.query(EndOfDay).count() == 1
    assert session.query(EndOfDayDetail).count() == 1
    assert session.query(Audit).filter_by(action='END_OF_DAY_POST').count() == 1
"""
        self._run_isolated(script)

    def test_store_revision_changes_when_closeout_data_mutates(self):
        script = """
from datetime import date
from app.db import Employee, Product, Session, init_db
from app.end_of_day import build_readiness

init_db()
with Session() as session:
    employee = Employee(username='qa', name='QA', role='Manager')
    product = Product(sku='EOD', barcode='EOD', name='EOD item', category='Test', price=10, quantity=1)
    session.add_all([employee, product])
    session.commit()

initial = build_readiness(date.today())
with Session() as session:
    product = session.query(Product).filter_by(sku='EOD').one()
    product.quantity = 0
    session.commit()
changed = build_readiness(date.today())

assert initial['store_revision'] != changed['store_revision']
"""
        self._run_isolated(script)

    def test_failed_end_of_day_post_rolls_back_claim_and_can_retry(self):
        script = """
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from sqlalchemy import event
from app.db import Employee, EndOfDay, EndOfDayPostClaim, Session, engine, init_db
from app import modern_ui_v2110 as eod_ui

init_db()
with Session() as session:
    manager = Employee(username='qa', name='QA', role='Manager')
    session.add(manager)
    session.commit()
    manager_id = manager.id

def fail_closeout(connection, cursor, statement, parameters, context, executemany):
    if statement.lower().lstrip().startswith('insert into end_of_day ('):
        raise RuntimeError('simulated closeout failure')

class Notes:
    def toPlainText(self): return 'QA'
    def clear(self): pass
class Acknowledgment:
    def isChecked(self): return True
    def setChecked(self, value): pass
class Window:
    def __init__(self):
        self.e = SimpleNamespace(id=manager_id, role='Manager')
        self.v2110_eod_notes = Notes()
        self.v2110_eod_warning_ack = Acknowledgment()
    def v2110_refresh_eod(self): pass
    def refresh(self): pass

event.listen(engine, 'before_cursor_execute', fail_closeout)
with patch.object(eod_ui, '_default_eod_report_path', return_value=Path('qa-only.pdf')), \\
     patch.object(eod_ui, 'export_end_of_day_pdf'), \\
     patch.object(eod_ui.QMessageBox, 'critical') as critical, \\
     patch.object(eod_ui.QMessageBox, 'warning'), \\
     patch.object(eod_ui.QMessageBox, 'information'):
    eod_ui.v2110_post_eod(Window())
    assert critical.called and 'verify' in critical.call_args.args[2].lower()
    with Session() as session:
        assert session.query(EndOfDay).count() == 0
        assert session.query(EndOfDayPostClaim).count() == 0
    event.remove(engine, 'before_cursor_execute', fail_closeout)
    eod_ui.v2110_post_eod(Window())
with Session() as session:
    closeout = session.query(EndOfDay).one()
    assert session.query(EndOfDayPostClaim).one().end_of_day_id == closeout.id
"""
        self._run_isolated(script)

    def test_existing_database_gains_closeout_claim_without_rewriting_history(self):
        script = """
from sqlalchemy import inspect
from app.db import Base, EndOfDay, EndOfDayPostClaim, Session, engine, init_db
from app.end_of_day import build_readiness

old_tables = [table for table in Base.metadata.sorted_tables if table.name != EndOfDayPostClaim.__tablename__]
Base.metadata.create_all(engine, tables=old_tables)
with Session() as session:
    session.add(EndOfDay(business_date='2020-01-01', gross_sales=42))
    session.commit()
assert EndOfDayPostClaim.__tablename__ not in inspect(engine).get_table_names()
init_db()
assert EndOfDayPostClaim.__tablename__ in inspect(engine).get_table_names()
with Session() as session:
    assert session.query(EndOfDay).one().gross_sales == 42
assert any(item['key'] == 'already_closed' for item in build_readiness('2020-01-01')['blockers'])
"""
        self._run_isolated(script)

    def test_end_of_day_claim_over_store_hub_transport(self):
        script = """
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.db import DB, Employee, EndOfDay, EndOfDayPostClaim, Session, init_db
from app import end_of_day as rules, modern_ui_v2110 as eod_ui
from app.remote_sqlite import RemoteConnection, StoreHubServer, generate_key

init_db()
with Session() as session:
    manager = Employee(username='qa', name='QA', role='Manager')
    session.add(manager)
    session.commit()
    manager_id = manager.id

key = generate_key()
server = StoreHubServer(('127.0.0.1', 0), DB, key)
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()
port = server.server_address[1]
remote_engine = create_engine('sqlite://', creator=lambda: RemoteConnection('127.0.0.1', port, key))
remote_session = sessionmaker(bind=remote_engine, expire_on_commit=False)

class Notes:
    def toPlainText(self): return 'QA'
    def clear(self): pass
class Acknowledgment:
    def isChecked(self): return True
    def setChecked(self, value): pass
class Window:
    def __init__(self):
        self.e = SimpleNamespace(id=manager_id, role='Manager')
        self.v2110_eod_notes = Notes()
        self.v2110_eod_warning_ack = Acknowledgment()
    def v2110_refresh_eod(self): pass
    def refresh(self): pass

try:
    with patch.object(eod_ui, 'Session', remote_session), \\
         patch.object(rules, 'Session', remote_session), \\
         patch.object(eod_ui, '_default_eod_report_path', return_value=Path('qa-only.pdf')), \\
         patch.object(eod_ui, 'export_end_of_day_pdf'), \\
         patch.object(eod_ui.QMessageBox, 'critical') as critical, \\
         patch.object(eod_ui.QMessageBox, 'warning'), \\
         patch.object(eod_ui.QMessageBox, 'information'):
        eod_ui.v2110_post_eod(Window())
        assert not critical.called
        eod_ui.v2110_post_eod(Window())
    with Session() as session:
        closeout = session.query(EndOfDay).one()
        assert session.query(EndOfDayPostClaim).one().end_of_day_id == closeout.id
finally:
    remote_engine.dispose()
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)
"""
        self._run_isolated(script)

    def test_desktop_original_cash_return_passes_drawer_for_mobile_tenders(self):
        script = """
from types import SimpleNamespace
from unittest.mock import patch
from app.db import Return, Sale, Session, init_db
from app import modern_ui_v2160 as returns_ui

init_db()
with Session() as session:
    sale = Sale(payment_method='CASH', status='COMPLETED', subtotal=10, tax=0, total=10)
    session.add(sale)
    session.flush()
    refund = Return(sale_id=sale.id, amount=10, reason='QA', refund_method='Original Tender')
    session.add(refund)
    session.commit()
    sale_id, refund_id = sale.id, refund.id

class Window:
    def __init__(self):
        self.e = SimpleNamespace(id=1, role='Cashier')
        self.config = {}
    def refresh(self): pass

with patch.object(returns_ui, '_selected_id', return_value=sale_id), \\
     patch.object(returns_ui, '_open_drawer_id', return_value=77), \\
     patch.object(returns_ui, '_return_receipt', return_value=None), \\
     patch.object(returns_ui, 'kick_cash_drawer') as kick, \\
     patch.object(returns_ui, 'process_return', return_value=refund_id) as process, \\
     patch.object(returns_ui.QMessageBox, 'information'), \\
     patch.object(returns_ui.QMessageBox, 'critical'):
    for method in ('Cash', 'CASH', 'Cash at Pickup', 'Card', 'CARD_EXTERNAL'):
        data = {'sale':SimpleNamespace(payment_method=method), 'method':'Original Tender',
                'selections':[], 'reason':'QA', 'notes':'', 'external_ref':'', 'gift_card_code':'', 'estimated':10}
        with patch.object(returns_ui, '_return_selection_dialog', return_value=data):
            returns_ui.v2160_return_items(Window())
        expected = 77 if method in ('Cash', 'CASH', 'Cash at Pickup') else None
        assert process.call_args.kwargs['cash_session_id'] == expected, method
    assert kick.call_count == 3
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