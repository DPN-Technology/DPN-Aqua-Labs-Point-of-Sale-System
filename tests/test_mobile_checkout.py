import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


class MobileCheckoutTests(unittest.TestCase):
    @unittest.skipUnless(NODE, "Node.js is required for the mobile checkout JavaScript regression")
    def test_mobile_checkout_script_reuses_key_after_uncertain_result(self):
        script = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(process.argv[1], 'utf8');
const start = source.indexOf('async function checkout('), end = source.indexOf('\nfunction isManager(', start);
assert.ok(start >= 0 && end > start);
const checkout = source.slice(start, end);
const values = new Map(), requests = [];
const sessionStorage = {getItem:key=>values.get(key)||null,setItem:(key,value)=>values.set(key,value),removeItem:key=>values.delete(key)};
const localStorage = {removeItem(){}};
const warning = {textContent:'',classList:{remove(){}}};
let save, sheetTitle, attempts = 0;
const sandbox = {
    S:{cart:[{product_id:1,name:'Test',price:10,quantity:1}]},sessionStorage,localStorage,
    crypto:require('node:crypto').webcrypto,
    $:id=>id==='checkoutOutcomeError'?warning:({value:id==='checkoutRef'?'test-reference':'10'}),
    registerQuote:async()=>({total:10,checkout_idempotency:true}),openActionSheet:(title,html,callback)=>{sheetTitle=title;save=callback;},
    finiteNumber:Number,closeActionSheet(){},toast(){},go(){},
    api:async(path,options)=>{requests.push(JSON.parse(options.body));attempts++;if(attempts===1)throw new Error('timeout');return {sale_id:1,total:10};},
};
vm.runInNewContext(checkout,sandbox);
(async()=>{
    await sandbox.checkout('CARD_EXTERNAL');
    try {await save();assert.fail('Expected uncertain result');} catch(error) {assert.match(error.message,/verify/i);}
    assert.match(warning.textContent,/verify sale history/i);
    const key=requests[0].idempotency_key;
    assert.ok(key);
    assert.equal(sessionStorage.getItem('dpnMobileCheckoutKey'),key);
    await save();
    assert.equal(requests[1].idempotency_key,key);
    assert.equal(sessionStorage.getItem('dpnMobileCheckoutKey'),null);
    assert.equal(sandbox.S.cart.length,0);

    sandbox.S.cart=[{product_id:1,name:'Test',price:10,quantity:1}];
    attempts=0;
    await sandbox.checkout('CARD_EXTERNAL');
    try {await save();assert.fail('Expected uncertain result');} catch(error) {assert.match(error.message,/verify/i);}
    await sandbox.checkout('CARD_EXTERNAL');
    assert.match(sheetTitle,/previous checkout/i);
    assert.equal(attempts,1);
    assert.ok(sessionStorage.getItem('dpnMobileCheckoutKey'));
    await save();
    assert.equal(sessionStorage.getItem('dpnMobileCheckoutKey'),null);
    assert.equal(sandbox.S.cart.length,0);

    sandbox.S.cart=[{product_id:1,name:'Test',price:10,quantity:1}];
    sandbox.registerQuote=async()=>({total:10});
    sheetTitle='';
    await sandbox.checkout('CARD_EXTERNAL');
    assert.equal(sheetTitle,'');
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        assert NODE is not None
        result = subprocess.run(
            [NODE, "-e", script, str(ROOT / "mobile_web" / "app.js")],
            cwd=ROOT, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_unexpected_api_errors_do_not_expose_internal_details(self):
        script = """
from unittest.mock import patch
from app import mobile_api

secret = 'PRIVATE_DATABASE_DETAIL'
class Handler:
    headers = {}
    def _route(self): return '/api/v1/example', {}
    def _error(self, status, message): return status, message
    def _get_api(self, *args): raise RuntimeError(secret)
    def _post_api(self, *args): raise RuntimeError(secret)

with patch.object(mobile_api, '_device_from_header', return_value={'node_id':'test'}), \\
     patch.object(mobile_api, '_employee_session', return_value={'id':1}), \\
     patch.object(mobile_api, '_json_body', return_value={}), \\
     patch.object(mobile_api._LOG, 'error') as log:
    responses = [mobile_api.MobileHandler.do_GET(Handler()), mobile_api.MobileHandler.do_POST(Handler())]

assert all(status == 500 and secret not in message and 'verify' in message.lower() for status, message in responses)
assert log.call_count == 2 and secret not in str(log.call_args_list)
"""
        self._run_isolated(script)

    def test_mobile_cash_rejects_invalid_numeric_inputs(self):
        script = """
from app.db import CashSession, CashSessionTerminal, CashTenderAudit, Employee, Product, Sale, Session, init_db
from app.mobile_api import MobileHandler

init_db()
with Session() as session:
    employee = Employee(username='qa', name='QA', role='Cashier')
    product = Product(sku='NUMERIC', barcode='NUMERIC', name='Test', category='Test', price=10, quantity=5)
    session.add_all([employee, product])
    session.commit()
    employee_id, product_id = employee.id, product.id

class Handler:
    def _need(self, employee, permission): assert permission in {'cash','pos'}
    def _send(self, status, body): return status, body

handler = Handler()
device = {'node_id':'qa-terminal','name':'QA Terminal'}
employee = {'id':employee_id,'role':'Cashier'}
def reject(path, body, word):
    try:
        MobileHandler._post_api(handler, path, body, device, employee)
        raise AssertionError('Expected invalid numeric rejection')
    except ValueError as error:
        assert word in str(error).lower(), str(error)

for value in (float('nan'),float('inf'),float('-inf')):
    reject('/api/v1/register/open-drawer', {'opening':value}, 'finite')
reject('/api/v1/register/open-drawer', {'opening':-1}, 'negative')
with Session() as session:
    assert session.query(CashSession).count() == 0
    drawer = CashSession(employee_id=employee_id, opening=100, status='OPEN')
    session.add(drawer)
    session.flush()
    session.add(CashSessionTerminal(cash_session_id=drawer.id, node_id=device['node_id'], node_name=device['name']))
    session.commit()
    drawer_id = drawer.id

for value in (float('nan'),float('inf'),float('-inf')):
    reject('/api/v1/register/close-drawer', {'counted':value}, 'finite')
    body = {'items':[{'product_id':product_id}], 'payment_method':'CASH', 'tendered':value}
    reject('/api/v1/register/checkout', body, 'finite')
    for path in ('/api/v1/register/quote','/api/v1/register/checkout'):
        reject(path, {'items':[{'product_id':product_id}], 'payment_method':'CASH', 'discount_pct':value}, 'finite')
reject('/api/v1/register/close-drawer', {'counted':-1}, 'negative')
with Session() as session:
    assert session.get(CashSession,drawer_id).status == 'OPEN'
    assert session.query(Sale).count() == 0
    assert session.query(CashTenderAudit).count() == 0
    assert session.get(Product,product_id).quantity == 5
"""
        self._run_isolated(script)

    def test_mobile_terminal_cannot_open_two_drawers_concurrently(self):
        script = """
import threading
from concurrent.futures import ThreadPoolExecutor
from sqlalchemy import event
from app.db import CashSession, CashSessionTerminal, Employee, Session, engine, init_db
from app.mobile_api import MobileHandler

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
    if 'from cash_sessions' in query and 'join cash_session_terminals' in query:
        if thread_state.role == 'first':
            first_read.set()
            second_read.wait(timeout=2)
        else:
            second_read.set()

class Handler:
    def _need(self, employee, permission): assert permission == 'cash'
    def _send(self, status, body): return status, body

def open_drawer(role):
    thread_state.role = role
    if role == 'second': assert first_read.wait(timeout=10)
    try:
        MobileHandler._post_api(Handler(), '/api/v1/register/open-drawer', {'opening':100},
                                {'node_id':'qa-terminal','name':'QA Terminal'}, {'id':employee_id,'role':'Cashier'})
        return 'opened'
    except ValueError:
        return 'already open'

with ThreadPoolExecutor(max_workers=2) as pool:
    futures = [pool.submit(open_drawer, role) for role in ('first','second')]
    results = [future.result(timeout=30) for future in futures]
assert results.count('opened') == 1 and results.count('already open') == 1, results
with Session() as session:
    assert session.query(CashSession).filter_by(status='OPEN').count() == 1
    assert session.query(CashSessionTerminal).filter_by(node_id='qa-terminal').count() == 1
event.remove(engine, 'after_cursor_execute', synchronize_open_checks)
other = {'node_id':'other-terminal','name':'Other Terminal'}
assert MobileHandler._post_api(Handler(), '/api/v1/register/open-drawer', {'opening':50}, other,
                               {'id':employee_id,'role':'Cashier'})[0] == 200
with Session() as session:
    original = session.query(CashSession).join(CashSessionTerminal).filter(CashSessionTerminal.node_id=='qa-terminal').one()
    original.status = 'CLOSED'
    session.commit()
assert MobileHandler._post_api(Handler(), '/api/v1/register/open-drawer', {'opening':100},
                               {'node_id':'qa-terminal','name':'QA Terminal'}, {'id':employee_id,'role':'Cashier'})[0] == 200
with Session() as session:
    assert session.query(CashSession).filter_by(status='OPEN').count() == 2
    assert session.query(CashSessionTerminal).filter_by(node_id='qa-terminal').count() == 2
"""
        self._run_isolated(script)

    def test_existing_database_gains_terminal_guard_without_rewriting_drawers(self):
        script = """
from sqlalchemy import inspect
from app.db import Base, CashSession, CashSessionTerminal, CashTerminalGuard, Employee, Session, engine, init_db
from app.mobile_api import MobileHandler

old_tables = [table for table in Base.metadata.sorted_tables if table.name != CashTerminalGuard.__tablename__]
Base.metadata.create_all(engine, tables=old_tables)
with Session() as session:
    employee = Employee(username='qa', name='QA', role='Cashier')
    session.add(employee)
    session.flush()
    drawer = CashSession(employee_id=employee.id, opening=100, status='OPEN')
    session.add(drawer)
    session.flush()
    session.add(CashSessionTerminal(cash_session_id=drawer.id, node_id='qa-terminal', node_name='QA Terminal'))
    session.commit()
    employee_id, drawer_id = employee.id, drawer.id
assert CashTerminalGuard.__tablename__ not in inspect(engine).get_table_names()
init_db()
assert CashTerminalGuard.__tablename__ in inspect(engine).get_table_names()

class Handler:
    def _need(self, employee, permission): assert permission == 'cash'
    def _send(self, status, body): return status, body
try:
    MobileHandler._post_api(Handler(), '/api/v1/register/open-drawer', {'opening':100},
                            {'node_id':'qa-terminal','name':'QA Terminal'}, {'id':employee_id,'role':'Cashier'})
    raise AssertionError('Expected existing drawer rejection')
except ValueError as error:
    assert 'already' in str(error)
with Session() as session:
    assert session.query(CashSession).count() == 1
    assert session.get(CashSession,drawer_id).opening == 100
"""
        self._run_isolated(script)

    def test_mobile_drawer_open_guard_over_store_hub_transport(self):
        script = """
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from app.db import DB, CashSession, CashSessionTerminal, Employee, Session, init_db
from app import mobile_api
from app.remote_sqlite import RemoteConnection, StoreHubServer, generate_key

init_db()
with Session() as session:
    employee = Employee(username='qa', name='QA', role='Cashier')
    session.add(employee)
    session.commit()
    employee_id = employee.id

key = generate_key()
server = StoreHubServer(('127.0.0.1', 0), DB, key)
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()
port = server.server_address[1]
remote_engine = create_engine('sqlite://', creator=lambda: RemoteConnection('127.0.0.1', port, key))
remote_session = sessionmaker(bind=remote_engine, expire_on_commit=False)
first_read, second_read = threading.Event(), threading.Event()
thread_state = threading.local()
@event.listens_for(remote_engine, 'after_cursor_execute')
def synchronize_open_checks(connection, cursor, statement, parameters, context, executemany):
    query = statement.lower()
    if 'from cash_sessions' in query and 'join cash_session_terminals' in query:
        if thread_state.role == 'first':
            first_read.set()
            second_read.wait(timeout=2)
        else:
            second_read.set()

class Handler:
    def _need(self, employee, permission): assert permission == 'cash'
    def _send(self, status, body): return status, body
def open_drawer(role):
    thread_state.role = role
    if role == 'second': assert first_read.wait(timeout=10)
    try:
        mobile_api.MobileHandler._post_api(Handler(), '/api/v1/register/open-drawer', {'opening':100},
                                           {'node_id':'qa-terminal','name':'QA Terminal'}, {'id':employee_id,'role':'Cashier'})
        return 'opened'
    except ValueError:
        return 'already open'

try:
    with patch.object(mobile_api, 'Session', remote_session):
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(open_drawer, role) for role in ('first','second')]
            results = [future.result(timeout=30) for future in futures]
    assert results.count('opened') == 1 and results.count('already open') == 1, results
    with Session() as session:
        assert session.query(CashSession).filter_by(status='OPEN').count() == 1
        assert session.query(CashSessionTerminal).filter_by(node_id='qa-terminal').count() == 1
finally:
    remote_engine.dispose()
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)
"""
        self._run_isolated(script)

    def test_mobile_cash_checkout_locks_the_open_drawer(self):
        script = """
from unittest.mock import patch
from app.db import CashSession, CashSessionTerminal, Employee, Product, Session, init_db
from app import mobile_api

init_db()
with Session() as session:
    employee = Employee(username='cashier', name='Cashier', role='Cashier')
    product = Product(sku='CASH', barcode='CASH', name='Cash item', category='Test', price=10, quantity=5)
    session.add_all([employee, product])
    session.flush()
    employee_id = employee.id
    product_id = product.id
    drawer = CashSession(employee_id=employee_id, opening=100, status='OPEN')
    session.add(drawer)
    session.flush()
    session.add(CashSessionTerminal(cash_session_id=drawer.id, node_id='qa-terminal', node_name='QA Terminal'))
    session.commit()

class Handler:
    def _need(self, employee, permission): assert permission == 'pos'
    def _send(self, status, body): return status, body

locked=[]
original=mobile_api._lock_open_cash_session
def tracking_lock(session, drawer_id):
    locked.append(drawer_id)
    return original(session, drawer_id)

with patch.object(mobile_api, '_lock_open_cash_session', side_effect=tracking_lock):
    response=mobile_api.MobileHandler._post_api(Handler(), '/api/v1/register/checkout',
        {'items':[{'product_id':product_id,'quantity':1}],'payment_method':'CASH','tendered':100},
        {'node_id':'qa-terminal','name':'QA Terminal'}, {'id':employee_id,'role':'Cashier'})
    assert response[0] == 200

assert locked, 'Cash checkout did not lock the open drawer'
"""
        self._run_isolated(script)

    def test_repeated_product_lines_match_sale_and_inventory(self):
        script = """
from app.db import Employee, Product, Sale, SaleItem, Session, init_db
from app.mobile_api import MobileHandler

init_db()
with Session() as session:
    employee = Employee(username='test', name='Test', role='Cashier')
    product = Product(sku='MOBILE', barcode='MOBILE', name='Mobile product', category='Test', price=10, quantity=5)
    session.add_all([employee, product])
    session.commit()
    employee_id, product_id = employee.id, product.id

class Handler:
    def _need(self, employee, permission):
        assert permission == 'pos'

    def _send(self, status, body):
        return status, body

handler = Handler()
device = {'node_id': 'test-device', 'name': 'Test device'}
employee = {'id': employee_id, 'role': 'Cashier'}
items = [{'product_id': product_id, 'quantity': 1}, {'product_id': product_id, 'quantity': 2}]
status, quote = MobileHandler._post_api(handler, '/api/v1/register/quote', {'items': items}, device, employee)
assert status == 200 and quote['quote']['subtotal'] == 30 and quote['quote']['checkout_idempotency'] is True

for invalid_quantity in (0, -1, 1.5, True, 'invalid'):
    invalid_body = {'items': [{'product_id': product_id, 'quantity': invalid_quantity}],
                    'payment_method': 'CARD_EXTERNAL', 'external_id': 'test-reference'}
    for path in ('/api/v1/register/quote', '/api/v1/register/checkout'):
        try:
            MobileHandler._post_api(handler, path, invalid_body, device, employee)
            raise AssertionError('Expected invalid-quantity rejection')
        except ValueError as error:
            assert 'quantity' in str(error).lower()
with Session() as session:
    assert session.query(Sale).count() == 0
    assert session.get(Product, product_id).quantity == 5

try:
    MobileHandler._post_api(handler, '/api/v1/register/checkout',
                            {'items': items, 'payment_method': 'CARD_EXTERNAL'}, device, employee)
    raise AssertionError('Expected missing-reference rejection')
except ValueError as error:
    assert 'reference' in str(error).lower()
with Session() as session:
    assert session.query(Sale).count() == 0
    assert session.get(Product, product_id).quantity == 5

body = {'items': items, 'payment_method': 'CARD_EXTERNAL', 'external_id': 'test-reference'}
status, result = MobileHandler._post_api(handler, '/api/v1/register/checkout', body, device, employee)
assert status == 200 and result['subtotal'] == 30
with Session() as session:
    sale = session.get(Sale, result['sale_id'])
    lines = session.query(SaleItem).filter_by(sale_id=sale.id).all()
    assert sale.subtotal == 30 and sum(line.quantity for line in lines) == 3
    assert session.get(Product, product_id).quantity == 2

for path in ('/api/v1/register/quote', '/api/v1/register/checkout'):
    try:
        MobileHandler._post_api(handler, path, body, device, employee)
        raise AssertionError('Expected insufficient-stock rejection')
    except ValueError as error:
        assert 'Not enough stock' in str(error)
with Session() as session:
    assert session.query(Sale).count() == 1
    assert session.get(Product, product_id).quantity == 2
"""
        self._run_isolated(script)

    def test_concurrent_mobile_sales_cannot_sell_the_same_unit(self):
        script = """
import threading
from concurrent.futures import ThreadPoolExecutor
from sqlalchemy import event
from app.db import Employee, Product, Sale, Session, engine, init_db
from app.mobile_api import MobileHandler

init_db()
with Session() as session:
    employee = Employee(username='test', name='Test', role='Cashier')
    product = Product(sku='LAST', barcode='LAST', name='Last item', category='Test', price=10, quantity=1)
    session.add_all([employee, product])
    session.commit()
    employee_id, product_id = employee.id, product.id

barrier = threading.Barrier(2)

@event.listens_for(engine, 'after_cursor_execute')
def synchronize_stock_reads(connection, cursor, statement, parameters, context, executemany):
    query = statement.lower()
    if threading.current_thread().name.startswith('mobile-race') and 'from products' in query and 'where products.id' in query:
        barrier.wait(timeout=10)

class Handler:
    def _need(self, employee, permission):
        assert permission == 'pos'

    def _send(self, status, body):
        return status, body

def checkout():
    try:
        body = {'items': [{'product_id': product_id, 'quantity': 1}],
                'payment_method': 'CARD_EXTERNAL', 'external_id': 'test-reference'}
        MobileHandler._post_api(Handler(), '/api/v1/register/checkout', body,
                                {'node_id': 'test-device', 'name': 'Test device'},
                                {'id': employee_id, 'role': 'Cashier'})
        return 'created'
    except ValueError as error:
        assert 'Not enough stock' in str(error)
        return 'unavailable'

with ThreadPoolExecutor(max_workers=2, thread_name_prefix='mobile-race') as pool:
    futures = [pool.submit(checkout) for _ in range(2)]
    results = [future.result(timeout=30) for future in futures]

assert results.count('created') == 1 and results.count('unavailable') == 1, results
with Session() as session:
    assert session.query(Sale).count() == 1
    assert session.get(Product, product_id).quantity == 0
"""
        self._run_isolated(script)

    def test_mobile_checkout_retries_create_one_sale(self):
        script = """
import threading
from concurrent.futures import ThreadPoolExecutor
from app.db import CashSession, CashSessionTerminal, CashTenderAudit, Employee, Product, Sale, Session, init_db
from app.mobile_api import MobileHandler

init_db()
with Session() as session:
    employee = Employee(username='test', name='Test', role='Cashier')
    other_employee = Employee(username='other', name='Other', role='Cashier')
    product = Product(sku='RETRY', barcode='RETRY', name='Retry item', category='Test', price=10, quantity=5)
    session.add_all([employee, other_employee, product])
    session.commit()
    employee_id, other_employee_id, product_id = employee.id, other_employee.id, product.id

class Handler:
    def _need(self, employee, permission): assert permission == 'pos'
    def _send(self, status, body): return status, body

device = {'node_id':'test-device','name':'Test device'}
employee = {'id':employee_id,'role':'Cashier'}
def body(key, quantity=1, reference='test-reference'):
    return {'items':[{'product_id':product_id,'quantity':quantity}], 'payment_method':'CARD_EXTERNAL',
            'external_id':reference, 'idempotency_key':key}
def checkout(request):
    return MobileHandler._post_api(Handler(), '/api/v1/register/checkout', request, device, employee)

request = body('a' * 32)
first = checkout(request)
assert checkout(request) == first
for other_device, other_employee in (({'node_id':'other-device','name':'Other'}, employee),
                                     (device, {'id':other_employee_id,'role':'Cashier'})):
    try:
        MobileHandler._post_api(Handler(), '/api/v1/register/checkout', request, other_device, other_employee)
        raise AssertionError('Expected scoped key conflict')
    except ValueError as error:
        assert 'already used' in str(error)
try:
    checkout(body('a' * 32, 2))
    raise AssertionError('Expected key reuse conflict')
except ValueError as error:
    assert 'already used' in str(error)
try:
    checkout(body('b' * 32, reference=''))
    raise AssertionError('Expected missing-reference rejection')
except ValueError as error:
    assert 'reference' in str(error).lower()
assert checkout(body('b' * 32))[0] == 200

barrier = threading.Barrier(2)
def concurrent():
    barrier.wait(timeout=10)
    return checkout(body('c' * 32))
with ThreadPoolExecutor(max_workers=2) as pool:
    futures = [pool.submit(concurrent) for _ in range(2)]
    results = [future.result(timeout=30) for future in futures]
assert results[0] == results[1]
with Session() as session:
    assert session.query(Sale).count() == 3
    assert session.get(Product, product_id).quantity == 2
    drawer = CashSession(employee_id=employee_id, opening=100, status='OPEN')
    session.add(drawer)
    session.flush()
    session.add(CashSessionTerminal(cash_session_id=drawer.id, node_id=device['node_id'], node_name=device['name']))
    session.commit()

cash = {'items':[{'product_id':product_id}], 'payment_method':'CASH', 'tendered':20, 'idempotency_key':'d' * 32}
cash_sale = checkout(cash)
assert checkout(cash) == cash_sale
with Session() as session:
    assert session.query(Sale).count() == 4
    assert session.query(CashTenderAudit).count() == 1
    assert session.get(Product, product_id).quantity == 1
"""
        self._run_isolated(script)

    def test_existing_database_gains_mobile_submission_table(self):
        script = """
from sqlalchemy import inspect
from app.db import Base, MobileCheckoutSubmission, Sale, Session, engine, init_db

old_tables = [table for table in Base.metadata.sorted_tables if table.name != MobileCheckoutSubmission.__tablename__]
Base.metadata.create_all(engine, tables=old_tables)
with Session() as session:
    session.add(Sale(subtotal=10, tax=0, total=10, payment_method='Other'))
    session.commit()
assert MobileCheckoutSubmission.__tablename__ not in inspect(engine).get_table_names()
init_db()
assert MobileCheckoutSubmission.__tablename__ in inspect(engine).get_table_names()
with Session() as session:
    assert session.query(Sale).count() == 1 and session.query(Sale).one().total == 10
"""
        self._run_isolated(script)

    def test_mobile_retry_over_store_hub_transport(self):
        script = """
import threading
from unittest.mock import patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.db import DB, Employee, Product, Sale, Session, init_db
from app import mobile_api
from app.remote_sqlite import RemoteConnection, StoreHubServer, generate_key

init_db()
with Session() as session:
    employee = Employee(username='test', name='Test', role='Cashier')
    product = Product(sku='HUB', barcode='HUB', name='Hub item', category='Test', price=10, quantity=2)
    session.add_all([employee, product])
    session.commit()
    employee_id, product_id = employee.id, product.id

key = generate_key()
server = StoreHubServer(('127.0.0.1', 0), DB, key)
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()
port = server.server_address[1]
remote_engine = create_engine('sqlite://', creator=lambda: RemoteConnection('127.0.0.1', port, key))

class Handler:
    def _need(self, employee, permission): assert permission == 'pos'
    def _send(self, status, body): return status, body

body = {'items':[{'product_id':product_id}], 'payment_method':'CARD_EXTERNAL',
        'external_id':'test-reference', 'idempotency_key':'e' * 32}
device = {'node_id':'test-device','name':'Test device'}
employee = {'id':employee_id,'role':'Cashier'}
try:
    with patch.object(mobile_api, 'Session', sessionmaker(bind=remote_engine, expire_on_commit=False)):
        first = mobile_api.MobileHandler._post_api(Handler(), '/api/v1/register/checkout', body, device, employee)
        replay = mobile_api.MobileHandler._post_api(Handler(), '/api/v1/register/checkout', body, device, employee)
        assert first == replay and first[0] == 200
    with Session() as session:
        assert session.query(Sale).count() == 1
        assert session.get(Product, product_id).quantity == 1
finally:
    remote_engine.dispose()
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)
"""
        self._run_isolated(script)

    def test_authenticated_mobile_http_retry_returns_original_sale(self):
        script = """
import json
import threading
import time
import urllib.request
from app.auth import set_employee_pin
from app.db import Employee, Product, Sale, Session, init_db
from app.mobile_api import MobileHandler, MobileServer, close_mobile_pairing, open_mobile_pairing

init_db()
with Session() as session:
    employee = Employee(username='qa', name='QA', role='Owner / Executive', active=True)
    set_employee_pin(employee, '2468')
    product = Product(sku='HTTP', barcode='HTTP', name='HTTP test item', category='Test', price=10, quantity=2)
    session.add_all([employee, product])
    session.commit()
    product_id = product.id

server = MobileServer(('127.0.0.1', 0), MobileHandler)
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()
base = f'http://127.0.0.1:{server.server_address[1]}'
open_mobile_pairing('246810', time.time()+60, 'QA Store', '127.0.0.1')

def post(path, body, device=None, employee=None, discard=False):
    request = urllib.request.Request(base+path, data=json.dumps(body).encode(), method='POST')
    request.add_header('Content-Type','application/json')
    if device: request.add_header('Authorization','Bearer '+device)
    if employee: request.add_header('X-Employee-Session',employee)
    with urllib.request.urlopen(request, timeout=10) as response:
        if discard:
            assert response.status == 200
            return None
        return json.loads(response.read().decode())

try:
    paired = post('/api/v1/pair', {'pairing_code':'246810','device_id':'qa-retry','device_name':'QA Mobile','device_model':'QA','app_version':'1.8.3'})
    device = paired['device_token']
    employee = post('/api/v1/login', {'username':'qa','pin':'2468'}, device)['employee_session']
    body = {'items':[{'product_id':product_id}], 'payment_method':'CARD_EXTERNAL',
            'external_id':'test-reference', 'idempotency_key':'f' * 32}
    post('/api/v1/register/checkout', body, device, employee, discard=True)
    replay = post('/api/v1/register/checkout', body, device, employee)
    assert replay['ok'] and replay['total'] == 10.6
    with Session() as session:
        assert session.query(Sale).count() == 1
        assert session.query(Sale).one().id == replay['sale_id']
        assert session.get(Product, product_id).quantity == 1
finally:
    close_mobile_pairing()
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)
"""
        self._run_isolated(script)

    def test_desktop_mobile_and_website_cannot_reserve_the_same_unit(self):
        script = """
import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch
from fastapi import HTTPException
from sqlalchemy import event
from app.db import Employee, Product, Sale, Session, WebsiteOrder, WebsiteSetting, engine, init_db
from app import modern_ui_v25 as register
from app.mobile_api import MobileHandler
from website.app import create_order

init_db()
with Session() as session:
    employee = Employee(username='test', name='Test', role='Cashier')
    product = Product(sku='CROSS', barcode='CROSS', name='Last item', category='Test', price=10, quantity=1)
    session.add_all([employee, product, WebsiteSetting(id=1, online_orders_enabled=True, pickup_enabled=True)])
    session.commit()
    employee_id, product_id = employee.id, product.id

barrier = threading.Barrier(3)
thread_state = threading.local()

@event.listens_for(engine, 'after_cursor_execute')
def synchronize_stock_reads(connection, cursor, statement, parameters, context, executemany):
    query = statement.lower()
    if getattr(thread_state, 'kind', '') in ('mobile', 'website') and 'from products' in query and 'where products.id' in query:
        barrier.wait(timeout=10)

class Handler:
    def _need(self, employee, permission):
        assert permission == 'pos'

    def _send(self, status, body):
        return status, body

class Request:
    async def json(self):
        return {'items': [{'product_id': product_id}],
                'customer': {'name': 'Guest', 'email': 'guest@example.invalid'}}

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

original_lock = register._lock_product
def synchronized_lock(session, product_id):
    product = original_lock(session, product_id)
    if not getattr(thread_state, 'waited', False):
        thread_state.waited = True
        barrier.wait(timeout=10)
    return product

def desktop():
    thread_state.kind = 'desktop'
    window = Register()
    register.checkout_v25(window, 'Other')
    return 'unavailable' if window.cart else 'created'

def mobile():
    thread_state.kind = 'mobile'
    try:
        body = {'items': [{'product_id': product_id}], 'payment_method': 'CARD_EXTERNAL', 'external_id': 'test-reference'}
        MobileHandler._post_api(Handler(), '/api/v1/register/checkout', body,
                                {'node_id': 'test-device', 'name': 'Test device'},
                                {'id': employee_id, 'role': 'Cashier'})
        return 'created'
    except ValueError as error:
        assert 'Not enough stock' in str(error)
        return 'unavailable'

def website():
    thread_state.kind = 'website'
    try:
        asyncio.run(create_order(Request()))
        return 'created'
    except HTTPException as error:
        assert error.status_code == 409
        return 'unavailable'

with patch.object(register, '_lock_product', synchronized_lock), \\
     patch.object(register.QMessageBox, 'question', return_value=register.QMessageBox.Yes), \\
     patch.object(register.QMessageBox, 'critical'), \\
     patch.object(register.QMessageBox, 'information'):
    with ThreadPoolExecutor(max_workers=3, thread_name_prefix='cross-race') as pool:
        futures = [pool.submit(desktop), pool.submit(mobile), pool.submit(website)]
        results = [future.result(timeout=30) for future in futures]

assert results.count('created') == 1 and results.count('unavailable') == 2, results
with Session() as session:
    assert session.query(Sale).count() + session.query(WebsiteOrder).count() == 1
    assert session.get(Product, product_id).quantity == 0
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
                "PYTHONDONTWRITEBYTECODE": "1",
            })
            result = subprocess.run(
                [sys.executable, "-c", script], cwd=ROOT, env=env,
                capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()