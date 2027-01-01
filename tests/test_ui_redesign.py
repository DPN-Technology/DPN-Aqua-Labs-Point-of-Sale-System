import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestRegisterOverviewRedesign(unittest.TestCase):
    def test_redesign_keeps_checkout_actions_and_cart_table_bound(self):
        source = (ROOT / "app" / "modern_ui_v23.py").read_text(encoding="utf-8")
        self.assertIn('def dashboard_v23(self):', source)
        self.assertIn('def pos_v23(self):', source)
        self.assertIn('self.pc=self.modern_table(["Item","Qty","Price","Line Total"])', source)
        self.assertIn('self.pc.setMinimumHeight(0)', source)
        self.assertIn('lambda checked=False,m=method:self.checkout_v19(m)', source)
        self.assertIn('Main.dashboard=dashboard_v23', source)

    def test_ui_smoke_runner_exists_and_covers_target_viewports(self):
        script = ROOT / "tools" / "ui_redesign_smoke.py"
        self.assertTrue(script.exists())
        source = script.read_text(encoding="utf-8")
        for viewport in [
            "(1920, 1080)", "(1600, 900)", "(1440, 900)",
            "(1366, 768)", "(1280, 720)", "(1024, 768)", "(768, 1024)",
        ]:
            self.assertIn(viewport, source)


if __name__ == "__main__":
    unittest.main()
