import json
import unittest
from unittest.mock import patch

from website import app as website_app


class _FailingEngine:
    def connect(self):
        raise RuntimeError("database socket path /srv/private/store-db unavailable")


class WebsiteHealthSecurityTests(unittest.TestCase):
    def test_health_failure_does_not_expose_internal_database_error(self):
        with patch.object(website_app, "ENGINE", _FailingEngine()):
            with self.assertLogs(website_app._LOG, level="WARNING") as logs:
                response = website_app.health()

        self.assertEqual(response.status_code, 503)
        payload = json.loads(response.body)
        self.assertEqual(payload, {"ok": False, "error": "Service unavailable"})
        self.assertNotIn("/srv/private/store-db", response.body.decode("utf-8"))
        self.assertTrue(any("/srv/private/store-db" in line for line in logs.output))


if __name__ == "__main__":
    unittest.main()
