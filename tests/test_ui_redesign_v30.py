import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestRegisterOverviewV230(unittest.TestCase):
    def test_v230_overlay_is_loaded_after_legacy_ui_layers(self):
        source = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
        self.assertIn("from .modern_ui_v30 import apply_modern_ui_v30", source)
        self.assertIn("apply_modern_ui_v30(Main)", source)
        self.assertGreater(
            source.index("apply_modern_ui_v30(Main)"),
            source.index("apply_modern_ui_v2170(Main)"),
        )

    def test_register_uses_compact_fixed_workspace_and_preserves_handlers(self):
        source = (ROOT / "app" / "modern_ui_v30.py").read_text(encoding="utf-8")
        self.assertIn("def pos_v30(self):", source)
        self.assertIn("QSplitter(Qt.Horizontal)", source)
        self.assertIn("self.pc = _table(", source)
        self.assertIn("self.total = QLabel", source)
        self.assertIn("self.checkout_v19(m)", source)
        self.assertIn("self.register_scan_or_search", source)
        self.assertIn("self.v23_product_table.setColumnHidden(5, True)", source)
        self.assertIn("def page_v30(self, name):", source)

    def test_overview_uses_live_database_data_and_replaces_placeholder_metrics(self):
        source = (ROOT / "app" / "modern_ui_v30.py").read_text(encoding="utf-8")
        self.assertIn("def dashboard_v30(self):", source)
        self.assertIn("def refresh_v30(self):", source)
        self.assertIn("session.query(Sale)", source)
        self.assertIn("session.query(Product)", source)
        self.assertIn("session.query(Alert)", source)
        self.assertIn("self.recent_sales.setRowCount", source)
        self.assertIn("self.v19_tasks.setRowCount", source)

    def test_existing_ui_smoke_runner_remains_compatible(self):
        source = (ROOT / "tools" / "ui_redesign_smoke.py").read_text(encoding="utf-8")
        for token in ["getattr(window, \"search\"", "getattr(window, \"pc\"", "getattr(window, \"total\"", "window.v23_product_table"]:
            self.assertIn(token, source)


if __name__ == "__main__":
    unittest.main()
