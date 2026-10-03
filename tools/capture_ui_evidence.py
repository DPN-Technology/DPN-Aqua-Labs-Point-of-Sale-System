"""Generate repository-native DPN Aqua Labs desktop UI evidence.

This script opens the actual PySide6 Main window from the checked-out source,
uses an isolated temporary local database, seeds clearly synthetic demo records,
and captures selected screens. It does not connect to production services.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

# Isolate every mutable application path before importing DPN modules.
EVIDENCE_HOME = Path(tempfile.mkdtemp(prefix="dpn-aqua-ui-evidence-"))
os.environ["HOME"] = str(EVIDENCE_HOME)
os.environ["LOCALAPPDATA"] = str(EVIDENCE_HOME)
os.environ["DPN_FORCE_LOCAL_DATABASE"] = "1"

config_dir = EVIDENCE_HOME / ".dpn_aqua_labs"
config_dir.mkdir(parents=True, exist_ok=True)
(config_dir / "config.json").write_text(
    json.dumps(
        {
            "facility_name": "DPN Aqua Labs — UI Evidence Capture",
            "setup_complete": True,
            "network": {
                "mode": "local",
                "host": "127.0.0.1",
                "port": 5432,
                "database": "dpn_aqua_labs",
                "username": "dpn_aqua",
                "password": "",
                "sslmode": "prefer",
                "node_id": "EVIDENCE-CAPTURE",
                "node_name": "UI Evidence Workstation",
                "node_role": "Store Hub",
            },
            "mqtt": {
                "host": "127.0.0.1",
                "port": 1883,
                "tls": False,
                "username": "",
                "password": "",
            },
        },
        indent=2,
    ),
    encoding="utf-8",
)

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.db import (
    Customer,
    Employee,
    Livestock,
    Product,
    Reading,
    Session,
    Tank,
    init_db,
)

OUT = Path("docs/evidence")
OUT.mkdir(parents=True, exist_ok=True)


def seed_demo_state() -> Employee:
    init_db()
    with Session() as session:
        employee = Employee(
            username="evidence",
            name="DPN UI Evidence",
            pin="",
            role="Owner / Executive",
            active=True,
        )
        session.add(employee)
        session.flush()

        session.add_all(
            [
                Product(
                    sku="AQUA-REEF-SALT",
                    barcode="100000000001",
                    name="Premium Reef Salt",
                    category="Aquarium Supplies",
                    cost=24.00,
                    price=44.99,
                    quantity=18,
                    reorder_point=6,
                    taxable=True,
                ),
                Product(
                    sku="AQUA-CORAL-FOOD",
                    barcode="100000000002",
                    name="Coral Nutrition Blend",
                    category="Food & Supplements",
                    cost=8.25,
                    price=17.99,
                    quantity=27,
                    reorder_point=8,
                    taxable=True,
                ),
                Product(
                    sku="AQUA-TEST-KIT",
                    barcode="100000000003",
                    name="Marine Water Test Kit",
                    category="Water Testing",
                    cost=19.50,
                    price=34.99,
                    quantity=9,
                    reorder_point=5,
                    taxable=True,
                ),
                Customer(
                    name="Evidence Demo Customer",
                    phone="555-0100",
                    email="demo@example.invalid",
                    notes="Synthetic UI evidence record.",
                ),
                Livestock(
                    tag="DEMO-001",
                    name="Blue Tang",
                    species="Paracanthurus hepatus",
                    cost=42.00,
                    price=89.99,
                    tank="Display Reef 01",
                    status="AVAILABLE",
                    health_status="GOOD",
                    quantity=1,
                    notes="Synthetic UI evidence record.",
                ),
            ]
        )

        tank = Tank(
            name="Display Reef 01",
            location="Main Showroom",
            status="NORMAL",
            tank_type="Display Reef",
            capacity_gallons=180,
            lighting="LED Reef Array",
            filtration="Sump + Protein Skimmer",
            notes="Synthetic UI evidence record.",
        )
        session.add(tank)
        session.flush()
        session.add(
            Reading(
                tank_id=tank.id,
                temperature=78.2,
                ph=8.15,
                salinity=1.025,
                water_level=98.0,
                orp_mv=385.0,
                dissolved_oxygen_mg_l=7.4,
                flow_rate_gph=1420.0,
                source="EVIDENCE",
                notes="Synthetic UI evidence reading.",
                created_at=datetime.now(),
            )
        )

        session.commit()
        return employee


def capture(window, app, page: str, filename: str) -> None:
    window.go(page)
    app.processEvents()
    QTest.qWait(850)
    app.processEvents()
    pixmap = window.grab()
    target = OUT / filename
    if not pixmap.save(str(target), "PNG"):
        raise RuntimeError(f"Could not save screenshot: {target}")
    print(f"captured {page}: {target} ({target.stat().st_size} bytes)")


def main() -> int:
    employee = seed_demo_state()

    # Import after demo configuration/database isolation is established.
    from app.main import Main

    app = QApplication.instance() or QApplication([])
    window = Main(employee)
    window.resize(1500, 920)
    window.show()
    app.processEvents()
    QTest.qWait(1000)

    captures = [
        ("Dashboard", "aqua-desktop-dashboard.png"),
        ("POS", "aqua-desktop-pos-register.png"),
        ("Store Network", "aqua-desktop-store-network.png"),
    ]
    for page, filename in captures:
        capture(window, app, page, filename)

    window.close()
    app.processEvents()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
