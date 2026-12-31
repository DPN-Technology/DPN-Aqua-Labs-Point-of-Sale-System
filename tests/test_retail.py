import unittest
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.retail import calculate_sale_totals, points_earned, tier_for_points, positive_quantity
from app.retail_hardware import normalize_barcode, PaymentError, _safe_bridge_url, process_bridge_payment
from app.register_hardware_diagnostics import hardware_diagnostics, normalized_scanner_test


class TestRetailRules(unittest.TestCase):
    def setUp(self):
        self.settings = SimpleNamespace(
            tax_rate=0.06,
            loyalty_enabled=True,
            points_per_dollar=2.0,
            silver_points=500,
            gold_points=2000,
            platinum_points=5000,
        )

    def test_tax_only_taxable_products(self):
        taxed = SimpleNamespace(price=10.0, taxable=True)
        untaxed = SimpleNamespace(price=5.0, taxable=False)
        totals = calculate_sale_totals({1:{"p":taxed,"qty":2},2:{"p":untaxed,"qty":1}}, 10, self.settings)
        self.assertAlmostEqual(totals.subtotal, 25.0)
        self.assertAlmostEqual(totals.discount, 2.5)
        self.assertAlmostEqual(totals.taxable_subtotal, 18.0)
        self.assertAlmostEqual(totals.tax, 1.08)
        self.assertAlmostEqual(totals.total, 23.58)

    def test_quantity_requires_a_positive_integer(self):
        self.assertEqual(positive_quantity(3), 3)
        self.assertEqual(positive_quantity(' 3 '), 3)
        for value in (0, -1, 1.5, True, None, 'invalid'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                positive_quantity(value)

    def test_tax_exempt(self):
        product = SimpleNamespace(price=100.0, taxable=True)
        totals = calculate_sale_totals({1:{"p":product,"qty":1}}, 0, self.settings, tax_exempt=True)
        self.assertEqual(totals.tax, 0)
        self.assertEqual(totals.total, 100)

    def test_loyalty_rules(self):
        self.assertEqual(points_earned(12.75, self.settings), 25)
        self.assertEqual(tier_for_points(0, self.settings), "Member")
        self.assertEqual(tier_for_points(500, self.settings), "Silver")
        self.assertEqual(tier_for_points(2000, self.settings), "Gold")
        self.assertEqual(tier_for_points(5000, self.settings), "Platinum")

    def test_scanner_preserves_leading_zeroes(self):
        self.assertEqual(normalize_barcode(" 0012345\r\n"), "0012345")

    def test_hardware_diagnostics_manual_defaults_are_optional(self):
        report = hardware_diagnostics({}, printer_names=[])
        devices = {item["device"]: item for item in report["devices"]}
        self.assertEqual(report["overall_status"], "READY")
        self.assertEqual(devices["scanner"]["status"], "READY")
        self.assertEqual(devices["receipt_printer"]["status"], "MANUAL")
        self.assertEqual(devices["cash_drawer"]["status"], "MANUAL")
        self.assertEqual(devices["payment_terminal"]["status"], "NOT_CONFIGURED")

    def test_hardware_diagnostics_refresh_has_no_physical_side_effects(self):
        config = {"retail_hardware": {"cash_drawer": {"mode": "printer_escpos", "printer_name": "Mock Drawer Printer", "auto_open_on_cash": True}}}
        report = hardware_diagnostics(config, printer_names=["Mock Drawer Printer"])
        drawer = next(item for item in report["devices"] if item["device"] == "cash_drawer")
        self.assertEqual(drawer["status"], "READY")
        self.assertIn("refresh does not pulse", drawer["next_action"])

    def test_hardware_diagnostics_flags_unsupported_drawer_mode(self):
        config = {"retail_hardware": {"cash_drawer": {"mode": "vendor_unknown"}}}
        report = hardware_diagnostics(config, printer_names=[])
        drawer = next(item for item in report["devices"] if item["device"] == "cash_drawer")
        self.assertEqual(drawer["status"], "DEGRADED")
        self.assertEqual(report["overall_status"], "DEGRADED")

    def test_hardware_diagnostics_finds_missing_configured_printer(self):
        config = {"retail_hardware": {"receipt": {"auto_print": True, "printer_name": "Missing Receipt"}}}
        report = hardware_diagnostics(config, printer_names=["Other Printer"])
        receipt = next(item for item in report["devices"] if item["device"] == "receipt_printer")
        self.assertEqual(receipt["status"], "NOT_FOUND")
        self.assertEqual(report["overall_status"], "DEGRADED")

    def test_hardware_diagnostics_bridge_is_not_contacted_or_exposed(self):
        config = {"retail_hardware": {"payment": {"mode": "bridge", "terminal_name": "Front Reader", "bridge_url": "https://reader.example.invalid/pay?api_token=secret", "api_token": "secret-token"}}}
        report = hardware_diagnostics(config, printer_names=[])
        payment = next(item for item in report["devices"] if item["device"] == "payment_terminal")
        rendered = json.dumps(report)
        self.assertEqual(payment["status"], "NOT_TESTED")
        self.assertNotIn("secret", rendered.lower())
        self.assertEqual(normalized_scanner_test(" 0012345 "), "0012345")


    def test_payment_bridge_round_trip_contains_no_card_data(self):
        captured = {}
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length=int(self.headers.get("Content-Length","0")); body=self.rfile.read(length)
                captured.update(json.loads(body.decode("utf-8")))
                response=json.dumps({"approved":True,"provider":"QA Bridge","transaction_id":"TX-123","auth_code":"A1"}).encode("utf-8")
                self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(response)));self.end_headers();self.wfile.write(response)
            def log_message(self,*_):
                return
        server=HTTPServer(("127.0.0.1",0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            cfg={"retail_hardware":{"payment":{"mode":"bridge","bridge_url":f"http://127.0.0.1:{server.server_port}/payment","timeout_seconds":3,"terminal_name":"QA Reader","currency":"USD"}}}
            result=process_bridge_payment(12.34,"REF-1",cfg,"secret")
            self.assertTrue(result.approved);self.assertEqual(result.external_id,"TX-123")
            self.assertEqual(set(captured),{"amount","currency","reference","terminal"})
            self.assertNotIn("card", " ".join(captured).lower())
        finally:
            server.shutdown();server.server_close()


    def test_approved_bridge_requires_transaction_id(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length=int(self.headers.get("Content-Length","0"));self.rfile.read(length)
                response=json.dumps({"approved":True,"provider":"Broken Bridge"}).encode("utf-8")
                self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(response)));self.end_headers();self.wfile.write(response)
            def log_message(self,*_):
                return
        server=HTTPServer(("127.0.0.1",0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            cfg={"retail_hardware":{"payment":{"mode":"bridge","bridge_url":f"http://127.0.0.1:{server.server_port}/payment","timeout_seconds":3}}}
            with self.assertRaises(PaymentError):
                process_bridge_payment(10.0,"REF-2",cfg)
        finally:
            server.shutdown();server.server_close()

    def test_network_bridge_requires_https(self):
        self.assertEqual(_safe_bridge_url("http://localhost:47830/payment"), "http://localhost:47830/payment")
        with self.assertRaises(PaymentError):
            _safe_bridge_url("http://10.0.0.15/payment")
        self.assertEqual(_safe_bridge_url("https://10.0.0.15/payment"), "https://10.0.0.15/payment")


if __name__ == "__main__":
    unittest.main()
