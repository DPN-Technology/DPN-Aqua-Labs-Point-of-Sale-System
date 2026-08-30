"""Production-safe integration smoke test.

This test never touches the configured Store Hub/local database and never
creates synthetic aquarium events. It uses a private in-memory database to
verify schema/bootstrap behavior and core retail rules.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import app.db as db
from app.retail import calculate_sale_totals, points_earned, tier_for_points
from app.retail_hardware import normalize_barcode, PaymentError, _safe_bridge_url


def run():
    test_engine = create_engine("sqlite:///:memory:", future=True)
    TestSession = sessionmaker(bind=test_engine, expire_on_commit=False)

    original_engine, original_session = db.engine, db.Session
    try:
        db.engine, db.Session = test_engine, TestSession
        db.init_db()
        with TestSession() as s:
            # Fresh production databases contain required system rows only.
            assert s.query(db.Employee).count() == 0
            assert s.query(db.Product).count() == 0
            assert s.query(db.Livestock).count() == 0
            assert s.query(db.Tank).count() == 0
            assert s.query(db.Device).count() == 0
            assert s.query(db.Reading).count() == 0
            assert s.query(db.Alert).count() == 0
            assert s.query(db.AutomationRule).count() == 0
            assert s.query(db.Customer).filter_by(name="Walk-In Customer").count() == 1
            settings = s.get(db.RetailSetting, 1)
            assert settings is not None

            taxable = db.Product(sku="QA-1", barcode="000123", name="Taxable", category="QA", price=10, taxable=True)
            exempt = db.Product(sku="QA-2", barcode="000124", name="Non-taxable", category="QA", price=5, taxable=False)
            cart = {1: {"p": taxable, "qty": 2}, 2: {"p": exempt, "qty": 1}}
            totals = calculate_sale_totals(cart, 0, settings, tax_exempt=False)
            assert round(totals.subtotal, 2) == 25.00
            assert round(totals.taxable_subtotal, 2) == 20.00
            assert round(totals.tax, 2) == round(20.00 * settings.tax_rate, 2)
            assert points_earned(100, settings) >= 0
            assert tier_for_points(0, settings) == "Member"

        assert normalize_barcode(" 000123\r\n") == "000123"
        assert _safe_bridge_url("http://127.0.0.1:47830/payment").startswith("http://127.0.0.1")
        try:
            _safe_bridge_url("http://192.168.1.10/payment")
        except PaymentError:
            pass
        else:
            raise AssertionError("Plain HTTP payment bridge was accepted over the network")
    finally:
        db.engine, db.Session = original_engine, original_session
        test_engine.dispose()

    print("DPN Aqua Labs production-safe integration test: PASS")
    print("Fresh database: no demo employees/products/tanks/devices")
    print("Retail rules: shared tax/loyalty engine PASS")
    print("Scanner/payment boundary: PASS")


if __name__ == "__main__":
    run()
