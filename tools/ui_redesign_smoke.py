import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("DPN_FORCE_LOCAL_DATABASE", "1")

from PySide6.QtWidgets import QApplication, QSplitter
from PySide6.QtTest import QTest

local_dir = Path(tempfile.mkdtemp(prefix="dpn-ui-redesign-"))
os.environ["LOCALAPPDATA"] = str(local_dir)

from app.db import Employee, Product, Session, init_db
from app.auth import set_employee_pin
from app.config import load, save

config = load()
config["setup_complete"] = True
save(config)
init_db()

with Session() as session:
    employee = session.query(Employee).filter_by(username="ui_smoke_owner").first()
    if employee is None:
        employee = Employee(name="UI Smoke Owner", username="ui_smoke_owner", role="Owner / Executive", active=True)
        session.add(employee)
        session.flush()
        set_employee_pin(employee, "1234")
        session.commit()

    if session.query(Product).count() == 0:
        session.add_all([
            Product(sku="FISH-001", barcode="100000000001", name="Neon Tetra", category="Freshwater Fish", cost=1.25, price=3.49, quantity=40, reorder_point=10, taxable=True),
            Product(sku="PLANT-001", barcode="100000000002", name="Java Fern", category="Aquatic Plants", cost=4.00, price=8.99, quantity=18, reorder_point=5, taxable=True),
            Product(sku="FIL-001", barcode="100000000003", name="Aquarium Filter", category="Filtration", cost=22.00, price=39.99, quantity=12, reorder_point=3, taxable=True),
        ])
        session.commit()

app = QApplication.instance() or QApplication([])
from app.main import Main

with Session() as session:
    employee = session.query(Employee).filter_by(username="ui_smoke_owner").first()
    employee_id = employee.id
    employee_name = employee.name
    employee_role = employee.role

from types import SimpleNamespace
employee = SimpleNamespace(id=employee_id, name=employee_name, role=employee_role)

viewports = [
    (1920, 1080),
    (1600, 900),
    (1440, 900),
    (1366, 768),
    (1280, 720),
    (1024, 768),
    (768, 1024),
    (2560, 1440),
    (3840, 2160),
]

output_dir = Path(os.environ.get("UI_SMOKE_OUTPUT", local_dir / "screenshots"))
output_dir.mkdir(parents=True, exist_ok=True)
failures = []

for width, height in viewports:
    window = Main(employee)
    window.resize(width, height)
    window.show()
    app.processEvents()

    window.go("POS")
    app.processEvents()
    resize_pos = getattr(window, "_v30_resize_pos", None)
    if resize_pos:
        resize_pos()
    app.processEvents()
    QTest.qWait(130)
    pos = window.pages["POS"]
    search = getattr(window, "search", None)
    cart = getattr(window, "pc", None)
    total = getattr(window, "total", None)

    pos_visible = pos.isVisible() and pos.rect().height() > 0
    search_visible = bool(search and search.isVisible())
    cart_visible = bool(cart and cart.isVisible())
    total_visible = bool(total and total.isVisible())
    pos_page = pos.geometry()
    total_geometry = total.geometry() if total else None
    within_page = bool(total_geometry and pos_page.top() <= total_geometry.bottom() <= pos_page.bottom())
    within_width = bool(total_geometry and pos_page.left() <= total_geometry.left() <= pos_page.right() and pos_page.left() <= total_geometry.right() <= pos_page.right())

    page_rect = (pos_page.left(), pos_page.top(), pos_page.right(), pos_page.bottom())
    total_rect = (total_geometry.left(), total_geometry.top(), total_geometry.right(), total_geometry.bottom()) if total_geometry else None
    splits = pos.findChildren(QSplitter)
    split_state = [(split.orientation(), split.sizes()) for split in splits]
    print(f"POS {width}x{height}: visible={pos_visible} search={search_visible} cart={cart_visible} total={total_visible} totalWithinPage={within_page} totalWithinWidth={within_width} pageRect={page_rect} totalRect={total_rect} splits={split_state}")
    if not (pos_visible and search_visible and cart_visible and total_visible and within_page and within_width):
        failures.append(f"POS {width}x{height}")
    window.grab().save(str(output_dir / f"pos-{width}x{height}.png"))

    if width == 1366:
        window.search.clear()
        window.refresh_v23_products()
        window.v23_product_table.selectRow(0)
        for _ in range(3):
            window.v23_add_selected()
        app.processEvents()
        if getattr(window, "pc", None).rowCount() != 1:
            failures.append("POS duplicate add did not consolidate one line")
        window.change_cart_qty(1)
        app.processEvents()
        if window.pc.rowCount() > 0:
            window.pc.selectRow(0)
        window.remove_cart_item()
        app.processEvents()
        if window.cart:
            failures.append("POS remove item workflow")

    window.go("Dashboard")
    app.processEvents()
    dashboard = window.pages["Dashboard"]
    m1 = getattr(window, "m1", None)
    recent = getattr(window, "recent_sales", None)
    overview_ok = dashboard.isVisible() and bool(m1 and m1.isVisible()) and bool(recent and recent.isVisible())
    print(f"OVERVIEW {width}x{height}: visible={overview_ok}")
    if not overview_ok:
        failures.append(f"OVERVIEW {width}x{height}")
    window.grab().save(str(output_dir / f"overview-{width}x{height}.png"))
    window.close()
    window.deleteLater()
    app.processEvents()

print(f"UI smoke screenshots: {output_dir}")
if failures:
    print("UI smoke failures:", ", ".join(failures), file=sys.stderr)
    raise SystemExit(1)
