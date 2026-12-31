import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class WebsiteOrderSecurityTests(unittest.TestCase):
    def test_guest_order_cannot_modify_or_impersonate_existing_customer(self):
        script = """
import asyncio
from fastapi import HTTPException
from starlette.requests import Request as StarletteRequest
from website.app import (app, create_order, home, shop, product_page, cart, checkout, api_catalog,
                         order_status, admin_login, admin_login_post, admin_dashboard,
                         admin_inventory, admin_orders, admin_settings, WebSession)
from app.db import Customer, CustomerProfile, Product, ProductProfile, WebsiteOrder, WebsiteOrderItem, WebsiteSetting

with WebSession() as session:
    customer = Customer(name='Original', email='customer@example.invalid', phone='555-0101')
    session.add(customer)
    session.flush()
    customer_id = customer.id
    session.add(CustomerProfile(customer_id=customer_id, address1='Original address'))
    product = Product(sku='SKU-1', barcode='BAR-1', name='Test product', category='Test', price=10, quantity=5)
    session.add(product)
    session.commit()
    product_id = product.id

class Request:
    def __init__(self, contact):
        self.contact = contact

    async def json(self):
        return {'items': [{'product_id': product_id, 'quantity': 1}],
                'customer': {'name': 'Different name', 'address1': 'Different address', **self.contact}}

results = [asyncio.run(create_order(Request(contact))) for contact in (
    {'email': 'customer@example.invalid', 'phone': '555-9999'},
    {'email': 'different@example.invalid', 'phone': '555-0101'},
)]

class RepeatedProductRequest:
    def __init__(self, second_quantity):
        self.second_quantity = second_quantity

    async def json(self):
        return {'items': [{'product_id': product_id, 'quantity': 1},
                          {'product_id': product_id, 'quantity': self.second_quantity}],
                'customer': {'name': 'Guest', 'email': 'guest@example.invalid'}}

try:
    asyncio.run(create_order(RepeatedProductRequest(3)))
    raise AssertionError('Expected insufficient-stock rejection')
except HTTPException as error:
    assert error.status_code == 409

repeated = asyncio.run(create_order(RepeatedProductRequest(2)))
with WebSession() as session:
    customer = session.get(Customer, customer_id)
    profile = session.query(CustomerProfile).filter_by(customer_id=customer_id).one()
    assert (customer.name, customer.email, customer.phone) == ('Original', 'customer@example.invalid', '555-0101')
    assert profile.address1 == 'Original address'
    for result in results:
        order = session.query(WebsiteOrder).filter_by(order_number=result['order_number']).one()
        assert order.customer_id != customer_id
        assert order.customer_name == 'Different name'
    repeated_order = session.query(WebsiteOrder).filter_by(order_number=repeated['order_number']).one()
    line = session.query(WebsiteOrderItem).filter_by(order_id=repeated_order.id).one()
    assert line.quantity == 3
    assert repeated_order.subtotal == 30
    assert session.get(Product, product_id).quantity == 0

with WebSession() as session:
    taxable = Product(sku='TAXABLE', barcode='TAXABLE', name='Taxable', category='Test', price=10, quantity=1, taxable=True)
    exempt = Product(sku='EXEMPT', barcode='EXEMPT', name='Exempt', category='Test', price=20, quantity=2, taxable=False)
    session.add_all([taxable, exempt])
    session.get(WebsiteSetting, 1).tax_rate = 6
    session.commit()
    taxable_id, exempt_id = taxable.id, exempt.id

class TaxRequest:
    def __init__(self, items):
        self.items = items

    async def json(self):
        return {'items': self.items, 'customer': {'name': 'Tax test', 'email': 'tax@example.invalid'}}

mixed = asyncio.run(create_order(TaxRequest([{'product_id': taxable_id}, {'product_id': exempt_id}])))
exempt_only = asyncio.run(create_order(TaxRequest([{'product_id': exempt_id}])))
with WebSession() as session:
    mixed_order = session.query(WebsiteOrder).filter_by(order_number=mixed['order_number']).one()
    exempt_order = session.query(WebsiteOrder).filter_by(order_number=exempt_only['order_number']).one()
    assert (mixed_order.subtotal, mixed_order.tax, mixed_order.total) == (30, 0.6, 30.6)
    assert (exempt_order.subtotal, exempt_order.tax, exempt_order.total) == (20, 0, 20)
    validation_product = Product(sku='VALIDATION', barcode='VALIDATION', name='Validation', category='Test', price=5, quantity=5)
    unavailable_product = Product(sku='UNAVAILABLE', barcode='UNAVAILABLE', name='Unavailable', category='Test', price=5, quantity=0)
    session.add_all([validation_product, unavailable_product])
    session.commit()
    validation_id = validation_product.id
    unavailable_id = unavailable_product.id
    original_orders = session.query(WebsiteOrder).count()
    original_customers = session.query(Customer).count()

for invalid_quantity in (0, -1, 1.5, True, 'invalid'):
    try:
        asyncio.run(create_order(TaxRequest([{'product_id': validation_id, 'quantity': invalid_quantity}])))
        raise AssertionError('Expected invalid quantity rejection')
    except HTTPException as error:
        assert error.status_code == 400

try:
    asyncio.run(create_order(TaxRequest([{'product_id': validation_id}, {'product_id': unavailable_id}])))
    raise AssertionError('Expected insufficient-stock rejection')
except HTTPException as error:
    assert error.status_code == 409

with WebSession() as session:
    assert session.get(Product, validation_id).quantity == 5
    assert session.query(WebsiteOrder).count() == original_orders
    assert session.query(Customer).count() == original_customers
    settings = session.get(WebsiteSetting, 1)
    settings.pickup_enabled = False
    settings.shipping_enabled = False
    session.commit()

class FulfillmentRequest:
    def __init__(self, fulfillment):
        self.fulfillment = fulfillment

    async def json(self):
        return {'items': [{'product_id': validation_id}], 'fulfillment': self.fulfillment,
                'customer': {'name': 'Fulfillment test', 'email': 'fulfillment@example.invalid'}}

for method, status_code in (('SHIPPING', 409), ('STORE_PICKUP', 409), ('UNKNOWN', 400)):
    try:
        asyncio.run(create_order(FulfillmentRequest(method)))
        raise AssertionError('Expected fulfillment rejection')
    except HTTPException as error:
        assert error.status_code == status_code

with WebSession() as session:
    assert session.get(Product, validation_id).quantity == 5
    assert session.query(WebsiteOrder).count() == original_orders
    assert session.query(Customer).count() == original_customers

disabled_request = StarletteRequest({'type': 'http', 'method': 'GET', 'path': '/checkout', 'headers': [],
                                     'app': app, 'router': app.router, 'server': ('testserver', 80),
                                     'scheme': 'http', 'root_path': '', 'session': {}})
disabled_checkout = checkout(disabled_request).body.decode()
assert 'value="STORE_PICKUP"' not in disabled_checkout
assert 'value="SHIPPING"' not in disabled_checkout
assert 'Online ordering is temporarily unavailable.' in disabled_checkout
assert 'type="submit" disabled' in disabled_checkout

with WebSession() as session:
    session.get(WebsiteSetting, 1).pickup_enabled = True
    session.commit()

assert asyncio.run(create_order(FulfillmentRequest('STORE_PICKUP')))['ok']

request = StarletteRequest({'type': 'http', 'method': 'GET', 'path': '/', 'headers': [],
                            'app': app, 'router': app.router, 'server': ('testserver', 80),
                            'scheme': 'http', 'root_path': '', 'session': {'admin': True}})
with WebSession() as session:
    inactive = Product(sku='INACTIVE', barcode='INACTIVE', name='Inactive', category='Test', price=5, quantity=2, active=False)
    no_profile = Product(sku='NO-PROFILE', barcode='NO-PROFILE', name='Inactive without profile', category='Test', price=5, quantity=2, active=False)
    hidden = Product(sku='HIDDEN', barcode='HIDDEN', name='Hidden online', category='Test', price=5, quantity=2, active=True)
    session.add_all([inactive, no_profile, hidden])
    session.flush()
    hidden_ids = [inactive.id, no_profile.id, hidden.id]
    session.add_all([ProductProfile(product_id=inactive.id, active=True), ProductProfile(product_id=hidden.id, active=False)])
    session.commit()

catalog_ids = [product['id'] for product in api_catalog()['products']]
assert product_id in catalog_ids
for hidden_id in hidden_ids:
    assert hidden_id not in catalog_ids
    try:
        product_page(request, hidden_id)
        raise AssertionError('Expected inactive product page rejection')
    except HTTPException as error:
        assert error.status_code == 404
    try:
        asyncio.run(create_order(TaxRequest([{'product_id': hidden_id}])))
        raise AssertionError('Expected inactive product order rejection')
    except HTTPException as error:
        assert error.status_code == 409

pages = [home(request), shop(request), product_page(request, product_id), cart(request),
         checkout(request), order_status(request, results[0]['order_number']),
         admin_login(request), admin_dashboard(request), admin_inventory(request),
         admin_orders(request), admin_settings(request)]
assert all(page.status_code == 200 for page in pages)
assert admin_login_post(request, 'wrong-password').status_code == 401
assert 'Subtotal (before tax)' in cart(request).body.decode()
assert 'Subtotal (before tax)' in checkout(request).body.decode()
confirmation = order_status(request, mixed['order_number']).body.decode()
assert '$0.60' in confirmation and '$30.60' in confirmation
"""
        self._run_isolated(script)

    def test_concurrent_orders_cannot_reserve_the_same_unit(self):
        script = """
import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from fastapi import HTTPException
from sqlalchemy import event
from website.app import ENGINE, WebSession, create_order
from app.db import Product, WebsiteOrder, WebsiteSetting

with WebSession() as session:
    product = Product(sku='LAST', barcode='LAST', name='Last item', category='Test', price=10, quantity=1)
    session.add_all([product, WebsiteSetting(id=1, online_orders_enabled=True, pickup_enabled=True)])
    session.commit()
    product_id = product.id

barrier = threading.Barrier(2)

@event.listens_for(ENGINE, 'after_cursor_execute')
def synchronize_stock_reads(connection, cursor, statement, parameters, context, executemany):
    query = statement.lower()
    if threading.current_thread().name.startswith('order-race') and 'from products' in query and 'where products.id' in query:
        barrier.wait(timeout=10)

class Request:
    async def json(self):
        return {'items': [{'product_id': product_id, 'quantity': 1}],
                'customer': {'name': 'Guest', 'email': 'guest@example.invalid'}}

def submit():
    try:
        asyncio.run(create_order(Request()))
        return 'created'
    except HTTPException as error:
        return error.status_code

with ThreadPoolExecutor(max_workers=2, thread_name_prefix='order-race') as pool:
    futures = [pool.submit(submit) for _ in range(2)]
    results = [future.result(timeout=30) for future in futures]

assert results.count('created') == 1 and results.count(409) == 1, results
with WebSession() as session:
    assert session.query(WebsiteOrder).count() == 1
    assert session.get(Product, product_id).quantity == 0
"""
        self._run_isolated(script)

    def test_order_idempotency_replays_and_rejects_changed_payload(self):
        script = """
import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from fastapi import HTTPException
from website.app import WebSession, create_order
from app.db import Product, WebsiteOrder, WebsiteSetting

with WebSession() as session:
    first = Product(sku='IDEM-1', barcode='IDEM-1', name='First', category='Test', price=10, quantity=5)
    second = Product(sku='IDEM-2', barcode='IDEM-2', name='Second', category='Test', price=15, quantity=5)
    session.add_all([first, second, WebsiteSetting(id=1, online_orders_enabled=True, pickup_enabled=True)])
    session.commit()
    first_id, second_id = first.id, second.id

class Request:
    def __init__(self, key, product_id, quantity=1):
        self.headers = {'Idempotency-Key': key}
        self.product_id = product_id
        self.quantity = quantity

    async def json(self):
        return {'items': [{'product_id': self.product_id, 'quantity': self.quantity}],
                'customer': {'name': 'Guest', 'email': 'guest@example.invalid'}}

first_request = Request('a' * 32, first_id)
created = asyncio.run(create_order(first_request))
replayed = asyncio.run(create_order(first_request))
assert created == replayed
try:
    asyncio.run(create_order(Request('a' * 32, first_id, 2)))
    raise AssertionError('Expected key reuse conflict')
except HTTPException as error:
    assert error.status_code == 409

class ChangedRequest:
    def __init__(self, data):
        self.headers = {'Idempotency-Key': 'a' * 32}
        self.data = data

    async def json(self):
        return self.data

for changed in (
    {'items': [], 'customer': {'name': 'Guest', 'email': 'guest@example.invalid'}},
    {'items': [{'product_id': first_id}], 'customer': {'name': '', 'email': 'guest@example.invalid'}},
    {'items': [{'product_id': first_id}], 'customer': {'name': 'Guest', 'email': 'guest@example.invalid'}, 'fulfillment': 'INVALID'},
):
    try:
        asyncio.run(create_order(ChangedRequest(changed)))
        raise AssertionError('Expected key reuse conflict before validation')
    except HTTPException as error:
        assert error.status_code == 409
try:
    asyncio.run(create_order(Request('invalid', first_id)))
    raise AssertionError('Expected invalid key rejection')
except HTTPException as error:
    assert error.status_code == 400

barrier = threading.Barrier(2)
def submit():
    barrier.wait(timeout=10)
    return asyncio.run(create_order(Request('b' * 32, second_id)))
with ThreadPoolExecutor(max_workers=2) as pool:
    futures = [pool.submit(submit) for _ in range(2)]
    concurrent = [future.result(timeout=30) for future in futures]
assert concurrent[0] == concurrent[1]
try:
    asyncio.run(create_order(Request('c' * 32, first_id, 10)))
    raise AssertionError('Expected insufficient-stock rejection')
except HTTPException as error:
    assert error.status_code == 409
after_failure = asyncio.run(create_order(Request('c' * 32, first_id, 1)))
assert after_failure['ok']
with WebSession() as session:
    assert session.query(WebsiteOrder).count() == 3
    assert session.get(Product, first_id).quantity == 3
    assert session.get(Product, second_id).quantity == 4
"""
        self._run_isolated(script)

    def test_existing_database_gains_submission_table_without_losing_orders(self):
        script = """
import os
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
from app.db import Base, WebsiteOrder, WebsiteOrderSubmission

engine = create_engine(os.environ['DPN_DATABASE_URL'])
old_tables = [table for table in Base.metadata.sorted_tables if table.name != WebsiteOrderSubmission.__tablename__]
Base.metadata.create_all(engine, tables=old_tables)
session_factory = sessionmaker(bind=engine, expire_on_commit=False)
with session_factory() as session:
    session.add(WebsiteOrder(order_number='EXISTING', status='NEW', payment_status='PENDING', subtotal=10, tax=0, total=10))
    session.commit()
assert WebsiteOrderSubmission.__tablename__ not in inspect(engine).get_table_names()

import website.app as website
Base.metadata.create_all(website.ENGINE)
assert WebsiteOrderSubmission.__tablename__ in inspect(website.ENGINE).get_table_names()
with website.WebSession() as session:
    order = session.query(WebsiteOrder).filter_by(order_number='EXISTING').one()
    assert order.status == 'NEW' and order.total == 10
"""
        self._run_isolated(script)

    def test_inventory_reservation_over_store_hub_transport(self):
        script = """
import asyncio
import threading
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import website.app as website
from app.db import Product, WebsiteOrder, WebsiteSetting
from app.remote_sqlite import RemoteConnection, StoreHubServer, generate_key

with website.WebSession() as session:
    product = Product(sku='HUB', barcode='HUB', name='Hub item', category='Test', price=10, quantity=1)
    session.add_all([product, WebsiteSetting(id=1, online_orders_enabled=True, pickup_enabled=True)])
    session.commit()
    product_id = product.id

key = generate_key()
server = StoreHubServer(('127.0.0.1', 0), website.ENGINE.url.database, key)
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()
port = server.server_address[1]
remote_engine = create_engine('sqlite://', creator=lambda: RemoteConnection('127.0.0.1', port, key))
website.WebSession = sessionmaker(bind=remote_engine, expire_on_commit=False)

class Request:
    def __init__(self, key):
        self.headers = {'Idempotency-Key': key}

    async def json(self):
        return {'items': [{'product_id': product_id}],
                'customer': {'name': 'Guest', 'email': 'guest@example.invalid'}}

try:
    created = asyncio.run(website.create_order(Request('c' * 32)))
    assert created['ok']
    assert asyncio.run(website.create_order(Request('c' * 32))) == created
    try:
        asyncio.run(website.create_order(Request('d' * 32)))
        raise AssertionError('Expected insufficient-stock rejection')
    except HTTPException as error:
        assert error.status_code == 409
    with website.WebSession() as session:
        assert session.query(WebsiteOrder).count() == 1
        assert session.get(Product, product_id).quantity == 0
finally:
    remote_engine.dispose()
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)
"""
        self._run_isolated(script)

    def _run_isolated(self, script):
        with tempfile.TemporaryDirectory() as temporary:
            env = {key: value for key, value in os.environ.items() if not key.startswith("DPN_")}
            env.update({
                "LOCALAPPDATA": temporary,
                "APPDATA": temporary,
                "DPN_FORCE_LOCAL_DATABASE": "1",
                "DPN_DATABASE_URL": "sqlite:///" + (Path(temporary) / "website.db").as_posix(),
                "DPN_WEB_ADMIN_PASSWORD": "temporary-test-password",
                "PYTHONDONTWRITEBYTECODE": "1",
            })
            result = subprocess.run(
                [sys.executable, "-c", script], cwd=ROOT, env=env,
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()