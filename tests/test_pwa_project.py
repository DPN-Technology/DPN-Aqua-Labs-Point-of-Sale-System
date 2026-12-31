import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PWA = ROOT / "mobile_web"


class PWAProjectTests(unittest.TestCase):
    def test_manifest_points_to_existing_icons_and_scope(self):
        manifest = json.loads((PWA / "manifest.webmanifest").read_text(encoding="utf-8"))
        self.assertEqual(manifest["start_url"], "/mobile/")
        self.assertEqual(manifest["scope"], "/mobile/")
        self.assertEqual(manifest["display"], "standalone")
        for icon in manifest["icons"]:
            relative = icon["src"].split("?", 1)[0].removeprefix("/mobile/")
            self.assertTrue((PWA / relative).is_file(), icon["src"])

    def test_service_worker_uses_cache_revision_and_bypasses_api(self):
        source = (PWA / "service-worker.js").read_text(encoding="utf-8")
        self.assertIn("const C=", source)
        self.assertIn("if(e.request.url.includes('/api/'))return", source)
        self.assertIn("/mobile/app.js", source)

    def test_index_and_manifest_are_linked(self):
        html = (PWA / "index.html").read_text(encoding="utf-8")
        self.assertIn('rel="manifest"', html)
        self.assertIn('/mobile/manifest.webmanifest', html)
        self.assertIn('name="theme-color"', html)


if __name__ == "__main__":
    unittest.main()
